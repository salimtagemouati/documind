using System.Net;
using System.Text.Json;
using Npgsql;

namespace DocuMind.BusinessApi.Tests;

public sealed class AuditTests(ApiFixture fixture)
{
    private Task Insert(Guid organization, int count, string action = "query.ask") => fixture.Sql<object>(
        """
        INSERT INTO audit_events (organization_id, actor_user_id, action, outcome, occurred_at)
        SELECT $1, NULL, $2, 'success', '2026-02-01T00:00:00Z'::timestamptz + (n / 3) * interval '1 second' FROM generate_series(1, $3) n
        """, organization, action, count);

    [Fact]
    public async Task Pages_cover_every_event_once_even_with_equal_timestamps()
    {
        var world = await fixture.World();
        await Insert(world.Organization, 25);
        await Insert((await fixture.World()).Organization, 5);
        using var client = fixture.ClientFor(world.Auditor);
        var seen = new List<Guid>();
        var times = new List<DateTimeOffset>();
        string? cursor = null;
        do
        {
            var page = await client.GetAsync($"{world.Path}/audit-events?limit=7{(cursor is null ? "" : "&cursor=" + cursor)}").Expect(HttpStatusCode.OK);
            Assert.InRange(page.GetProperty("items").GetArrayLength(), 1, 7);
            seen.AddRange(page.GetProperty("items").EnumerateArray().Select(item => item.GetProperty("id").GetGuid()));
            times.AddRange(page.GetProperty("items").EnumerateArray().Select(item => item.GetProperty("occurred_at").GetDateTimeOffset()));
            cursor = page.GetProperty("next_cursor").GetString();
        } while (cursor is not null);
        Assert.Equal(25, seen.Count);
        Assert.Equal(25, seen.Distinct().Count());
        Assert.Equal(times.OrderDescending(), times);
    }

    [Fact]
    public async Task Filters_narrow_the_list()
    {
        var world = await fixture.World();
        await Insert(world.Organization, 3);
        await fixture.Sql<object>(
            """
            INSERT INTO audit_events (organization_id, actor_user_id, action, outcome, occurred_at, detail)
            VALUES ($1, $2, 'member.add', 'denied', '2026-03-05T12:00:00Z', '{"role":"member"}')
            """, world.Organization, world.Admin);
        using var client = fixture.ClientFor(world.Owner);
        foreach (var filter in new[] { "action=member.add", $"actor_user_id={world.Admin}", "outcome=denied", "from=2026-03-05&to=2026-03-05", "from=2026-03-05T11:59:59Z&to=2026-03-05T12:00:01Z" })
        {
            var item = Assert.Single((await client.GetAsync($"{world.Path}/audit-events?{filter}").Expect(HttpStatusCode.OK)).GetProperty("items").EnumerateArray());
            Assert.Equal("member.add", item.GetProperty("action").GetString());
            Assert.Equal("member", item.GetProperty("detail").GetProperty("role").GetString());
        }
        var none = await client.GetAsync($"{world.Path}/audit-events?to=2026-01-01").Expect(HttpStatusCode.OK);
        Assert.Equal(0, none.GetProperty("items").GetArrayLength());
        Assert.Equal(JsonValueKind.Null, none.GetProperty("next_cursor").ValueKind);
        foreach (var bad in new[] { "limit=0", "limit=201", "limit=x", "cursor=x", "outcome=maybe", "actor_user_id=1", "from=yesterday" })
            await client.GetAsync($"{world.Path}/audit-events?{bad}").Expect(HttpStatusCode.UnprocessableEntity);
    }

    [Fact]
    public async Task Csv_neutralises_formulas_and_records_the_export()
    {
        var world = await fixture.World();
        await fixture.Sql<object>(
            """
            INSERT INTO audit_events (organization_id, action, outcome, resource_id, model, error_category)
            VALUES ($1, '=cmd|calc', 'failure', '@x', '+1,"2"', E'\t-1')
            """, world.Organization);
        using var client = fixture.ClientFor(world.Auditor);
        using var response = await client.GetAsync($"{world.Path}/audit-events.csv?outcome=failure", TestContext.Current.CancellationToken);
        Assert.Equal("text/csv", response.Content.Headers.ContentType?.MediaType);
        Assert.Equal("attachment", response.Content.Headers.ContentDisposition?.DispositionType);
        var lines = (await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken)).Split("\r\n");
        Assert.Equal(3, lines.Length); // header, one row, end of file
        Assert.StartsWith("\"id\",\"occurred_at\"", lines[0]);
        Assert.Contains(",\"'=cmd|calc\",", lines[1]);
        Assert.Contains(",\"'@x\",", lines[1]);
        Assert.Contains(",\"'+1,\"\"2\"\"\",", lines[1]);
        Assert.Contains(",\"'\t-1\",", lines[1]);
        Assert.Equal(1L, await fixture.Sql<long>("SELECT count(*) FROM audit_events WHERE organization_id = $1 AND action = 'audit.export' AND actor_user_id = $2",
            world.Organization, world.Auditor));
    }

    [Fact]
    public async Task Csv_stops_at_ten_thousand_rows()
    {
        var world = await fixture.World();
        await Insert(world.Organization, 10_050);
        using var client = fixture.ClientFor(world.Owner);
        var csv = await client.GetStringAsync($"{world.Path}/audit-events.csv?action=query.ask", TestContext.Current.CancellationToken);
        Assert.Equal(10_001, csv.Split("\r\n", StringSplitOptions.RemoveEmptyEntries).Length);
    }

    [Fact]
    public async Task The_service_role_cannot_change_history_or_write_in_anothers_name()
    {
        var world = await fixture.World();
        await Insert(world.Organization, 1);
        await using var api = NpgsqlDataSource.Create(ApiFixture.ApiConnection);
        foreach (var sql in new[] { "UPDATE audit_events SET action = 'x'", "DELETE FROM audit_events", "TRUNCATE audit_events",
                     "SELECT hashed_password FROM users", "SELECT original_filename FROM documents",
                     $"INSERT INTO audit_events (actor_user_id, action, outcome) VALUES ('{world.Owner}', 'x', 'success')" })
        {
            await using var command = api.CreateCommand(sql);
            var error = await Assert.ThrowsAsync<PostgresException>(() => command.ExecuteNonQueryAsync(TestContext.Current.CancellationToken));
            Assert.Equal(PostgresErrorCodes.InsufficientPrivilege, error.SqlState);
        }
    }

    [Fact]
    public async Task Refusals_are_recorded_for_the_organization()
    {
        var world = await fixture.World();
        using var client = fixture.ClientFor(world.Member);
        client.DefaultRequestHeaders.Add("X-Correlation-ID", "refusal-under-test");
        await client.GetAsync(world.Path + "/audit-events").Expect(HttpStatusCode.Forbidden);
        Assert.Equal("denied refusal-under-test", await fixture.Sql<string>(
            "SELECT outcome || ' ' || correlation_id FROM audit_events WHERE organization_id = $1 AND action = 'access.denied' AND actor_user_id = $2",
            world.Organization, world.Member));
    }
}
