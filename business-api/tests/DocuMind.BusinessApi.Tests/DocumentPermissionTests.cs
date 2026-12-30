using System.Net;
using System.Net.Http.Json;

namespace DocuMind.BusinessApi.Tests;

public sealed class DocumentPermissionTests(ApiFixture fixture)
{
    private static readonly string[] All = ["read", "query", "manage", "delete", "share"];

    private static string Permissions(Guid document) => $"/api/v1/documents/{document}/permissions";

    private static object User(Guid user, params string[] permissions) => new { grantee_type = "user", grantee_id = user, permissions };

    /// <summary>What each single grant opens through the gateway. The stub answers 409 for /analysis.</summary>
    [Theory]
    [InlineData(null, "404 404 404 404 404")]
    [InlineData("read", "200 409 403 403 403")]
    [InlineData("query", "200 409 403 403 403")]
    [InlineData("manage", "200 409 200 403 403")]
    [InlineData("delete", "200 409 403 200 403")]
    [InlineData("share", "200 409 403 403 200")]
    [InlineData("owner", "200 409 200 200 200")]
    public async Task Each_permission_opens_only_its_own_calls(string? permission, string expected)
    {
        var world = await fixture.World();
        var document = await fixture.Document(permission == "owner" ? world.Member : world.Owner, world.Organization);
        if (permission is not (null or "owner"))
            await fixture.GrantUser(document, world.Member, permission);
        using var client = fixture.ClientFor(world.Member);
        var path = $"/api/v1/documents/{document}";
        var statuses = new List<int>();
        foreach (var (method, target) in new[] { ("GET", path), ("GET", path + "/analysis"), ("POST", path + "/retry"), ("DELETE", path), ("GET", path + "/permissions") })
        {
            using var response = await client.SendAsync(new HttpRequestMessage(new HttpMethod(method), target), TestContext.Current.CancellationToken);
            statuses.Add((int)response.StatusCode);
        }
        Assert.Equal(expected, string.Join(' ', statuses));
    }

    [Theory]
    [InlineData("owner")]
    [InlineData("admin")]
    [InlineData("auditor")]
    [InlineData("outsider")]
    public async Task A_role_alone_opens_no_document(string role)
    {
        var world = await fixture.World();
        var document = await fixture.Document(world.Member, world.Organization);
        using var client = fixture.ClientFor(world.As(role));
        await client.GetAsync($"/api/v1/documents/{document}").Expect(HttpStatusCode.NotFound);
        await client.GetAsync(Permissions(document)).Expect(HttpStatusCode.NotFound);
        await client.PostAsJsonAsync(Permissions(document), User(world.Admin, "read")).Expect(HttpStatusCode.NotFound);
        Assert.False(fixture.AiService.Saw(document.ToString()));
    }

    [Fact]
    public async Task An_unreadable_document_looks_exactly_like_a_missing_one()
    {
        var world = await fixture.World();
        var hidden = await fixture.Document(world.Owner, world.Organization);
        var missing = Guid.NewGuid();
        using var client = fixture.ClientFor(world.Outsider);
        client.DefaultRequestHeaders.Add("X-Correlation-ID", "same-id-for-both");
        Assert.Equal(await Everything(missing), await Everything(hidden));

        // Only the audit log knows the difference.
        const string filed = "SELECT count(*) FROM audit_events WHERE resource_id = $1 AND action = 'access.denied' AND organization_id IS NOT DISTINCT FROM $2";
        Assert.Equal(1L, await fixture.Sql<long>(filed, hidden.ToString(), world.Organization));
        Assert.Equal(1L, await fixture.Sql<long>(filed.Replace("$2", "NULL"), missing.ToString()));
        Assert.DoesNotContain(fixture.Api.Logs, line => line.Contains(world.Organization.ToString()));

        async Task<string> Everything(Guid document)
        {
            using var response = await client.GetAsync($"/api/v1/documents/{document}", TestContext.Current.CancellationToken);
            var headers = response.Headers.Concat(response.Content.Headers).Where(header => header.Key != "Date")
                .Select(header => $"{header.Key}: {string.Join(',', header.Value)}");
            return $"{response.StatusCode}\n{string.Join('\n', headers)}\n{await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken)}";
        }
    }

    [Fact]
    public async Task Personal_documents_belong_to_their_owner_and_cannot_be_shared()
    {
        var world = await fixture.World();
        var document = await fixture.Document(world.Member, null);
        using var client = fixture.ClientFor(world.Member);
        var access = await client.GetAsync(Permissions(document)).Expect(HttpStatusCode.OK);
        Assert.False(access.GetProperty("can_share").GetBoolean());
        await client.PostAsJsonAsync(Permissions(document), User(world.Owner, "read")).Expect(HttpStatusCode.UnprocessableEntity);
        using var other = fixture.ClientFor(world.Owner);
        await other.GetAsync($"/api/v1/documents/{document}").Expect(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task The_owner_grants_and_revokes_for_people_and_groups()
    {
        var world = await fixture.World();
        var document = await fixture.Document(world.Member, world.Organization);
        var group = await fixture.Group(world.Organization, world.Auditor);
        using var client = fixture.ClientFor(world.Member);

        var access = await client.PostAsJsonAsync(Permissions(document), User(world.Admin, "query", "share", "query")).Expect(HttpStatusCode.Created);
        Assert.Equal(["query", "share"], access.GetProperty("grants").EnumerateArray().Select(g => g.GetProperty("permission").GetString()).Order());
        // The same grant again changes nothing and is not another event.
        await client.PostAsJsonAsync(Permissions(document), User(world.Admin, "query")).Expect(HttpStatusCode.Created);
        await client.PostAsJsonAsync(Permissions(document), new { grantee_type = "group", grantee_id = group, permissions = new[] { "read" } }).Expect(HttpStatusCode.Created);

        access = await client.GetAsync(Permissions(document)).Expect(HttpStatusCode.OK);
        Assert.True(access.GetProperty("can_share").GetBoolean());
        Assert.Equal($"{world.Member:N}@example.com", access.GetProperty("owner").GetProperty("email").GetString());
        var grants = access.GetProperty("grants").EnumerateArray().ToList();
        Assert.Equal(3, grants.Count);
        var toGroup = grants.Single(grant => grant.GetProperty("grantee_type").GetString() == "group");
        Assert.Equal((group, $"group {group:N}"), (toGroup.GetProperty("grantee_id").GetGuid(), toGroup.GetProperty("grantee_name").GetString()));

        using var auditor = fixture.ClientFor(world.Auditor);
        await auditor.GetAsync($"/api/v1/documents/{document}").Expect(HttpStatusCode.OK);
        await client.DeleteAsync($"{Permissions(document)}/{toGroup.GetProperty("id").GetGuid()}").Expect(HttpStatusCode.NoContent);
        await auditor.GetAsync($"/api/v1/documents/{document}").Expect(HttpStatusCode.NotFound);
        await client.DeleteAsync($"{Permissions(document)}/{toGroup.GetProperty("id").GetGuid()}").Expect(HttpStatusCode.NotFound);

        Assert.Equal("permission.grant,permission.grant,permission.revoke", await fixture.Sql<string>(
            "SELECT string_agg(action, ',' ORDER BY action) FROM audit_events WHERE resource_id = $1 AND outcome = 'success'", document.ToString()));
    }

    [Fact]
    public async Task Someone_with_share_passes_on_only_what_they_hold()
    {
        foreach (var held in All)
        {
            var world = await fixture.World();
            var document = await fixture.Document(world.Owner, world.Organization);
            await fixture.GrantUser(document, world.Member, "share");
            if (held != "share")
                await fixture.GrantUser(document, world.Member, held);
            using var client = fixture.ClientFor(world.Member);
            foreach (var wanted in All)
            {
                var allowed = wanted == held || wanted is "read" or "share" || (wanted == "query" && held == "manage");
                await client.PostAsJsonAsync(Permissions(document), User(world.Auditor, wanted))
                    .Expect(allowed ? HttpStatusCode.Created : HttpStatusCode.Forbidden);
            }
            // A refused permission takes the whole request with it.
            if (held != "delete")
            {
                await client.PostAsJsonAsync(Permissions(document), User(world.Admin, "read", "delete")).Expect(HttpStatusCode.Forbidden);
                Assert.Equal(0L, await fixture.Sql<long>("SELECT count(*) FROM document_permissions WHERE grantee_user_id = $1", world.Admin));
            }
        }
    }

    [Fact]
    public async Task Grantees_must_belong_to_the_organization_and_grants_to_the_document()
    {
        var world = await fixture.World();
        var other = await fixture.World();
        var document = await fixture.Document(world.Owner, world.Organization);
        var second = await fixture.Document(world.Owner, world.Organization);
        await fixture.GrantUser(second, world.Member, "read");
        var grant = await fixture.Sql<Guid>("SELECT id FROM document_permissions WHERE document_id = $1", second);
        using var client = fixture.ClientFor(world.Owner);
        await client.PostAsJsonAsync(Permissions(document), User(other.Member, "read")).Expect(HttpStatusCode.UnprocessableEntity);
        await client.PostAsJsonAsync(Permissions(document),
            new { grantee_type = "group", grantee_id = await fixture.Group(other.Organization), permissions = new[] { "read" } }).Expect(HttpStatusCode.UnprocessableEntity);
        await client.PostAsJsonAsync(Permissions(document), User(world.Member)).Expect(HttpStatusCode.UnprocessableEntity);
        await client.PostAsJsonAsync(Permissions(document), User(world.Member, "admin")).Expect(HttpStatusCode.UnprocessableEntity);
        await client.DeleteAsync($"{Permissions(document)}/{grant}").Expect(HttpStatusCode.NotFound);
        Assert.Equal(1L, await fixture.Sql<long>("SELECT count(*) FROM document_permissions WHERE id = $1", grant));
    }

    [Fact]
    public async Task Someone_can_give_up_their_own_share_permission()
    {
        var world = await fixture.World();
        var document = await fixture.Document(world.Owner, world.Organization);
        await fixture.GrantUser(document, world.Member, "share");
        var grant = await fixture.Sql<Guid>("SELECT id FROM document_permissions WHERE document_id = $1", document);
        using var client = fixture.ClientFor(world.Member);
        await client.DeleteAsync($"{Permissions(document)}/{grant}").Expect(HttpStatusCode.NoContent);
        await client.GetAsync(Permissions(document)).Expect(HttpStatusCode.NotFound);
    }
}
