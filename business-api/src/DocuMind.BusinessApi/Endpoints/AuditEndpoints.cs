using System.Buffers.Text;
using System.Globalization;
using System.Text;
using System.Text.Json;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Mvc;
using Npgsql;

namespace DocuMind.BusinessApi.Endpoints;

public sealed record AuditEventResponse(Guid Id, DateTimeOffset OccurredAt, Guid? ActorUserId, string Action, string? ResourceType,
    string? ResourceId, string Outcome, string? CorrelationId, string? Provider, string? Model, int? LatencyMs,
    string? ErrorCategory, JsonElement? Detail);
public sealed record AuditPageResponse(IReadOnlyList<AuditEventResponse> Items, string? NextCursor);

/// <summary>Bound as text, so that a malformed value gets this API's error shape.</summary>
public sealed record AuditFilters(
    [property: FromQuery(Name = "action")] string? Action,
    [property: FromQuery(Name = "actor_user_id")] string? ActorUserId,
    [property: FromQuery(Name = "outcome")] string? Outcome,
    [property: FromQuery(Name = "from")] string? From,
    [property: FromQuery(Name = "to")] string? To);

public static class AuditEndpoints
{
    public const int ExportLimit = 10_000;

    public static void MapAuditEvents(this IEndpointRouteBuilder api)
    {
        var audit = api.MapGroup("/organizations/{organizationId:guid}").WithTags("Audit").RequireAuthorization(Policies.AuditReader);
        audit.MapGet("/audit-events", List).ProducesError(403).ProducesError(404).ProducesError(422);
        audit.MapGet("/audit-events.csv", Export).Produces(200, contentType: "text/csv")
            .ProducesError(403).ProducesError(404).ProducesError(422);
    }

    private static Task<AuditPageResponse> List(Guid organizationId, [AsParameters] AuditFilters filters, string? cursor, string? limit,
        HttpContext context, Database database, CancellationToken cancellation)
    {
        var size = 50;
        if (!string.IsNullOrEmpty(limit) && (!int.TryParse(limit, CultureInfo.InvariantCulture, out size) || size is < 1 or > 200))
            throw ApiException.Invalid("limit must be between 1 and 200");
        var position = string.IsNullOrEmpty(cursor) ? null : AuditCursor.Decode(cursor);
        var search = AuditSearch.Parse(organizationId, filters);
        return database.InTransaction(context.UserId(), async session =>
        {
            var rows = await session.Query(AuditSearch.Sql, Read, search.Parameters(position, size + 1));
            var more = rows.Count > size;
            if (more)
                rows.RemoveAt(size);
            return new AuditPageResponse(rows, more ? new AuditCursor(rows[^1].OccurredAt, rows[^1].Id).Encode() : null);
        }, cancellation);
    }

    private static async Task Export(Guid organizationId, [AsParameters] AuditFilters filters, HttpContext context, Database database,
        CancellationToken cancellation)
    {
        var search = AuditSearch.Parse(organizationId, filters);
        // Committed before the first byte, so a reader cannot take the data and abort the record of it.
        await database.InTransaction(context.UserId(), session =>
            session.Record(context, new AuditEntry("audit.export", organizationId, "organization", organizationId)), cancellation);

        await database.InTransaction(context.UserId(), async session =>
        {
            var response = context.Response;
            response.ContentType = "text/csv; charset=utf-8";
            response.Headers.ContentDisposition = "attachment; filename=\"audit-events.csv\"";
            await using var writer = new StreamWriter(response.Body, new UTF8Encoding(false), leaveOpen: true) { NewLine = "\r\n" };
            await writer.WriteLineAsync(Csv.Row("id", "occurred_at", "actor_user_id", "action", "resource_type", "resource_id", "outcome",
                "correlation_id", "provider", "model", "latency_ms", "error_category", "detail"));
            await foreach (var row in session.Stream(AuditSearch.Sql, Read, search.Parameters(null, ExportLimit)))
                await writer.WriteLineAsync(Csv.Row(row.Id.ToString(), row.OccurredAt.ToString("O", CultureInfo.InvariantCulture),
                    row.ActorUserId?.ToString(), row.Action, row.ResourceType, row.ResourceId, row.Outcome, row.CorrelationId,
                    row.Provider, row.Model, row.LatencyMs?.ToString(CultureInfo.InvariantCulture), row.ErrorCategory,
                    row.Detail?.GetRawText()));
        }, cancellation);
    }

    private static AuditEventResponse Read(NpgsqlDataReader row) => new(
        row.GetGuid(0), row.GetFieldValue<DateTimeOffset>(1), row.Optional<Guid?>(2), row.GetString(3), row.Optional<string>(4),
        row.Optional<string>(5), row.GetString(6), row.Optional<string>(7), row.Optional<string>(8), row.Optional<string>(9),
        row.Optional<int?>(10), row.Optional<string>(11),
        row.Optional<string>(12) is { } json ? JsonDocument.Parse(json).RootElement : null);
}

internal sealed record AuditSearch(Guid OrganizationId, string? Action, Guid? Actor, string? Outcome, DateTimeOffset? From, DateTimeOffset? Before)
{
    public const string Sql =
        """
        SELECT id, occurred_at, actor_user_id, action, resource_type, resource_id, outcome, correlation_id, provider, model,
               latency_ms, error_category, detail::text
        FROM audit_events
        WHERE organization_id = $1
          AND ($2::text IS NULL OR action = $2) AND ($3::uuid IS NULL OR actor_user_id = $3)
          AND ($4::text IS NULL OR outcome = $4)
          AND ($5::timestamptz IS NULL OR occurred_at >= $5) AND ($6::timestamptz IS NULL OR occurred_at < $6)
          AND ($7::timestamptz IS NULL OR (occurred_at, id) < ($7, $8::uuid))
        ORDER BY occurred_at DESC, id DESC LIMIT $9
        """;

    public object?[] Parameters(AuditCursor? after, int limit) =>
        [OrganizationId, Action, Actor, Outcome, From, Before, after?.OccurredAt, after?.Id, limit];

    public static AuditSearch Parse(Guid organizationId, AuditFilters filters)
    {
        Guid? actor = null;
        if (!string.IsNullOrEmpty(filters.ActorUserId))
            actor = Guid.TryParse(filters.ActorUserId, out var id) ? id : throw ApiException.Invalid("actor_user_id must be a UUID");
        var outcome = string.IsNullOrEmpty(filters.Outcome) ? null : filters.Outcome;
        if (outcome is not (null or "success" or "denied" or "failure"))
            throw ApiException.Invalid("outcome must be success, denied or failure");
        var action = string.IsNullOrEmpty(filters.Action) ? null : filters.Action;
        return new AuditSearch(organizationId, action, actor, outcome, Time("from", filters.From, 0), Time("to", filters.To, 1));
    }

    // A plain date is UTC. As the end of a range it includes that whole day; a full timestamp is exclusive.
    private static DateTimeOffset? Time(string name, string? value, int daysForDate)
    {
        if (string.IsNullOrEmpty(value))
            return null;
        if (DateOnly.TryParseExact(value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)
            && date < DateOnly.MaxValue)
            return new DateTimeOffset(date.AddDays(daysForDate).ToDateTime(TimeOnly.MinValue), TimeSpan.Zero);
        if (DateTimeOffset.TryParse(value, CultureInfo.InvariantCulture,
                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var time))
            return time;
        throw ApiException.Invalid($"{name} must be an ISO 8601 date or time");
    }
}

/// <summary>The last row of a page. Opaque to clients, and only a position: every page is authorized again.</summary>
internal sealed record AuditCursor(DateTimeOffset OccurredAt, Guid Id)
{
    public string Encode() => Base64Url.EncodeToString(Encoding.UTF8.GetBytes($"{OccurredAt.UtcTicks}.{Id:N}"));

    public static AuditCursor Decode(string value)
    {
        try
        {
            var parts = Encoding.UTF8.GetString(Base64Url.DecodeFromChars(value)).Split('.');
            return new AuditCursor(new DateTimeOffset(long.Parse(parts[0], CultureInfo.InvariantCulture), TimeSpan.Zero),
                Guid.ParseExact(parts[1], "N"));
        }
        catch (Exception error) when (error is FormatException or ArgumentException or OverflowException or IndexOutOfRangeException)
        {
            throw ApiException.Invalid("cursor is invalid");
        }
    }
}

internal static class Csv
{
    public static string Row(params string?[] cells) => string.Join(',', cells.Select(Cell));

    /// <summary>Always quoted. A leading apostrophe stops a spreadsheet from running the cell as a formula.</summary>
    public static string Cell(string? value)
    {
        if (string.IsNullOrEmpty(value))
            return "\"\"";
        var text = value[0] is '=' or '+' or '-' or '@' or '\t' or '\r' or '\n' ? "'" + value : value;
        return "\"" + text.Replace("\"", "\"\"") + "\"";
    }
}
