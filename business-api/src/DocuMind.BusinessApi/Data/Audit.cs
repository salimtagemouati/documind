using System.Text.Json;
using DocuMind.BusinessApi.Http;

namespace DocuMind.BusinessApi.Data;

/// <summary>One audit row. Detail holds roles, permissions, IDs and counts, never names, emails or content.</summary>
public sealed record AuditEntry(
    string Action,
    Guid? OrganizationId,
    string ResourceType,
    object? ResourceId,
    object? Detail = null,
    string Outcome = "success");

public static class Audit
{
    public static Task Record(this DbSession session, HttpContext context, AuditEntry entry) =>
        session.Execute(
            """
            INSERT INTO audit_events (id, organization_id, actor_user_id, action, resource_type, resource_id, outcome,
                                      correlation_id, detail)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb)
            """,
            Guid.NewGuid(), entry.OrganizationId, session.UserId, entry.Action, entry.ResourceType,
            entry.ResourceId?.ToString(), entry.Outcome, CorrelationId.Of(context),
            entry.Detail is null ? null : JsonSerializer.Serialize(entry.Detail));
}
