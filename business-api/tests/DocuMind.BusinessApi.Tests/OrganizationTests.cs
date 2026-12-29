using System.Net;
using System.Net.Http.Json;
using DocuMind.BusinessApi.Data;
using Microsoft.Extensions.DependencyInjection;
using Npgsql;

namespace DocuMind.BusinessApi.Tests;

public sealed class OrganizationTests(ApiFixture fixture)
{
    private const string Roles = "owner admin member auditor outsider anonymous";

    /// <summary>Every organization endpoint against every role. Each cell runs on fresh data.</summary>
    [Theory]
    [InlineData("GET", "/members", "200 200 200 200 404 401")]
    [InlineData("POST", "/members", "201 201 403 403 404 401")]
    [InlineData("PATCH", "/members/{target}", "200 200 403 403 404 401")]
    [InlineData("DELETE", "/members/{target}", "204 204 403 403 404 401")]
    [InlineData("GET", "/groups", "200 200 200 200 404 401")]
    [InlineData("POST", "/groups", "201 201 403 403 404 401")]
    [InlineData("DELETE", "/groups/{group}", "204 204 403 403 404 401")]
    [InlineData("GET", "/groups/{group}/members", "200 200 200 200 404 401")]
    [InlineData("POST", "/groups/{group}/members", "201 201 403 403 404 401")]
    [InlineData("DELETE", "/groups/{group}/members/{target}", "204 204 403 403 404 401")]
    [InlineData("GET", "/audit-events", "200 200 403 200 404 401")]
    [InlineData("GET", "/audit-events.csv", "200 200 403 200 404 401")]
    public async Task Roles_decide_who_may_do_what(string method, string path, string expected)
    {
        foreach (var (role, status) in Roles.Split(' ').Zip(expected.Split(' ')))
        {
            var world = await fixture.World();
            var target = await fixture.User();
            await fixture.AddMember(world.Organization, target, "member");
            var group = await fixture.Group(world.Organization, target);
            var newcomer = await fixture.User();
            object body = path switch
            {
                "/members" => new { email = $"{newcomer:N}@example.com", role = "member" },
                "/groups" => new { name = "Finance" },
                "/groups/{group}/members" => new { user_id = world.Member },
                _ => new { role = "auditor" },
            };
            using var client = fixture.ClientFor(world.As(role));
            using var request = new HttpRequestMessage(new HttpMethod(method),
                world.Path + path.Replace("{target}", target.ToString()).Replace("{group}", group.ToString()));
            if (method is "POST" or "PATCH")
                request.Content = JsonContent.Create(body);
            using var response = await client.SendAsync(request, TestContext.Current.CancellationToken);
            Assert.True(status == ((int)response.StatusCode).ToString(),
                $"{role} {method} {path}: expected {status}, got {(int)response.StatusCode}");
        }
    }

    [Fact]
    public async Task Creating_an_organization_makes_the_creator_its_owner()
    {
        using var client = fixture.ClientFor(await fixture.User());
        var created = await client.PostAsJsonAsync("/api/v1/organizations", new { name = "  Atelier Meridian  " }).Expect(HttpStatusCode.Created);
        Assert.Equal("Atelier Meridian", created.GetProperty("name").GetString());
        Assert.Equal("owner", created.GetProperty("role").GetString());

        var listed = await client.GetAsync("/api/v1/organizations").Expect(HttpStatusCode.OK);
        Assert.Equal(created.GetProperty("id").GetGuid(), Assert.Single(listed.EnumerateArray()).GetProperty("id").GetGuid());
        Assert.Equal(1L, await Events(created.GetProperty("id").GetGuid(), "organization.create"));
    }

    [Theory]
    [InlineData("/api/v1/organizations", """{"name":"   "}""", 422)]
    [InlineData("/api/v1/organizations", """{}""", 422)]
    [InlineData("/api/v1/organizations", """{"name":""", 400)]
    [InlineData("{org}/members", """{"email":"a@example.com","role":"superuser"}""", 422)]
    [InlineData("{org}/members", """{"email":"nobody@example.com","role":"member"}""", 422)]
    [InlineData("{org}/groups", """{"name":""}""", 422)]
    [InlineData("{org}/groups/{group}/members", """{}""", 422)]
    public async Task Invalid_bodies_get_the_common_error_shape(string path, string body, int status)
    {
        var world = await fixture.World();
        path = path.Replace("{org}", world.Path).Replace("{group}", (await fixture.Group(world.Organization)).ToString());
        using var client = fixture.ClientFor(world.Owner);
        await client.PostAsync(path, new StringContent(body, null, "application/json")).Expect((HttpStatusCode)status);
    }

    [Fact]
    public async Task Members_are_listed_and_added_once()
    {
        var world = await fixture.World();
        var email = $"new-{Guid.NewGuid():N}@example.com";
        var user = await fixture.User(email, name: null);
        using var client = fixture.ClientFor(world.Admin);
        var added = await client.PostAsJsonAsync(world.Path + "/members", new { email, role = "member" }).Expect(HttpStatusCode.Created);
        Assert.Equal(user, added.GetProperty("user_id").GetGuid());
        await client.PostAsJsonAsync(world.Path + "/members", new { email, role = "admin" }).Expect(HttpStatusCode.Conflict);

        var members = await client.GetAsync(world.Path + "/members").Expect(HttpStatusCode.OK);
        var row = members.EnumerateArray().Single(member => member.GetProperty("user_id").GetGuid() == user);
        Assert.Equal((email, "member"), (row.GetProperty("email").GetString(), row.GetProperty("role").GetString()));
        Assert.Equal(1L, await Events(world.Organization, "member.add"));
    }

    [Fact]
    public async Task Inactive_accounts_cannot_be_added()
    {
        var world = await fixture.World();
        var email = $"gone-{Guid.NewGuid():N}@example.com";
        await fixture.User(email, active: false);
        using var client = fixture.ClientFor(world.Owner);
        await client.PostAsJsonAsync(world.Path + "/members", new { email, role = "member" }).Expect(HttpStatusCode.UnprocessableEntity);
    }

    [Fact]
    public async Task Admins_cannot_create_change_or_remove_owners()
    {
        var world = await fixture.World();
        var newcomer = await fixture.User();
        using var admin = fixture.ClientFor(world.Admin);
        await admin.PostAsJsonAsync(world.Path + "/members", new { email = $"{newcomer:N}@example.com", role = "owner" }).Expect(HttpStatusCode.Forbidden);
        await admin.PatchAsJsonAsync($"{world.Path}/members/{world.Member}", new { role = "owner" }).Expect(HttpStatusCode.Forbidden);
        await admin.PatchAsJsonAsync($"{world.Path}/members/{world.Admin}", new { role = "owner" }).Expect(HttpStatusCode.Forbidden);
        await admin.PatchAsJsonAsync($"{world.Path}/members/{world.Owner}", new { role = "member" }).Expect(HttpStatusCode.Forbidden);
        await admin.DeleteAsync($"{world.Path}/members/{world.Owner}").Expect(HttpStatusCode.Forbidden);
        Assert.Equal(5L, await Events(world.Organization, "access.denied"));

        using var owner = fixture.ClientFor(world.Owner);
        await owner.PatchAsJsonAsync($"{world.Path}/members/{world.Admin}", new { role = "owner" }).Expect(HttpStatusCode.OK);
    }

    [Fact]
    public async Task The_last_active_owner_stays()
    {
        var world = await fixture.World();
        using var client = fixture.ClientFor(world.Owner);
        await client.PatchAsJsonAsync($"{world.Path}/members/{world.Owner}", new { role = "admin" }).Expect(HttpStatusCode.Conflict);
        await client.DeleteAsync($"{world.Path}/members/{world.Owner}").Expect(HttpStatusCode.Conflict);

        // A deactivated second owner cannot run the organization, so it does not count.
        var inactive = await fixture.User(active: false);
        await fixture.AddMember(world.Organization, inactive, "owner");
        await client.DeleteAsync($"{world.Path}/members/{world.Owner}").Expect(HttpStatusCode.Conflict);

        await client.PatchAsJsonAsync($"{world.Path}/members/{world.Admin}", new { role = "owner" }).Expect(HttpStatusCode.OK);
        await client.DeleteAsync($"{world.Path}/members/{world.Owner}").Expect(HttpStatusCode.NoContent);
        await client.GetAsync(world.Path + "/members").Expect(HttpStatusCode.NotFound);
        Assert.Equal(1L, await Events(world.Organization, "member.remove"));
    }

    [Fact]
    public async Task Removing_a_member_removes_access_but_keeps_their_documents()
    {
        var world = await fixture.World();
        var others = await fixture.Document(world.Owner, world.Organization);
        var owned = await fixture.Document(world.Member, world.Organization);
        await fixture.GrantUser(others, world.Member, "manage");
        await fixture.GrantUser(owned, world.Auditor, "query");
        var group = await fixture.Group(world.Organization, world.Member);

        // The same person's access in another organization is not touched.
        var elsewhere = await fixture.World();
        await fixture.AddMember(elsewhere.Organization, world.Member, "member");
        await fixture.Group(elsewhere.Organization, world.Member);
        await fixture.GrantUser(await fixture.Document(elsewhere.Owner, elsewhere.Organization), world.Member, "read");

        // An admin without any right on the documents does the removal.
        using var admin = fixture.ClientFor(world.Admin);
        await admin.DeleteAsync($"{world.Path}/members/{world.Member}").Expect(HttpStatusCode.NoContent);

        Assert.Equal(1L, await fixture.Sql<long>("SELECT count(*) FROM group_memberships WHERE user_id = $1", world.Member));
        Assert.Equal(1L, await fixture.Sql<long>("SELECT count(*) FROM document_permissions WHERE grantee_user_id = $1", world.Member));
        Assert.Equal(world.Member, await fixture.Sql<Guid>("SELECT user_id FROM documents WHERE id = $1 AND organization_id = $2",
            owned, world.Organization));
        Assert.False(await Can(world.Member, owned, "read"));
        Assert.True(await Can(world.Auditor, owned, "query"));
        Assert.Equal("""{"role": "member", "groups_left": 1, "grants_revoked": 1}""", await fixture.Sql<string>(
            "SELECT detail::text FROM audit_events WHERE organization_id = $1 AND action = 'member.remove'", world.Organization));

        // Adding the person again gives back their own document and nothing else.
        await admin.PostAsJsonAsync(world.Path + "/members", new { email = $"{world.Member:N}@example.com", role = "member" }).Expect(HttpStatusCode.Created);
        Assert.True(await Can(world.Member, owned, "share"));
        Assert.False(await Can(world.Member, others, "read"));
        Assert.Equal(0L, await fixture.Sql<long>("SELECT count(*) FROM group_memberships WHERE group_id = $1", group));
    }

    [Fact]
    public async Task Groups_are_created_filled_and_deleted_with_their_grants()
    {
        var world = await fixture.World();
        using var client = fixture.ClientFor(world.Admin);
        var group = (await client.PostAsJsonAsync(world.Path + "/groups", new { name = "HR" }).Expect(HttpStatusCode.Created)).GetProperty("id").GetGuid();
        await client.PostAsJsonAsync(world.Path + "/groups", new { name = "HR" }).Expect(HttpStatusCode.Conflict);
        await client.PostAsJsonAsync($"{world.Path}/groups/{group}/members", new { user_id = world.Member }).Expect(HttpStatusCode.Created);
        await client.PostAsJsonAsync($"{world.Path}/groups/{group}/members", new { user_id = world.Member }).Expect(HttpStatusCode.Conflict);
        await client.PostAsJsonAsync($"{world.Path}/groups/{group}/members", new { user_id = world.Outsider }).Expect(HttpStatusCode.UnprocessableEntity);

        var listed = await client.GetAsync(world.Path + "/groups").Expect(HttpStatusCode.OK);
        Assert.Equal(1, Assert.Single(listed.EnumerateArray()).GetProperty("member_count").GetInt32());

        var document = await fixture.Document(world.Owner, world.Organization);
        await fixture.Sql<object>("INSERT INTO document_permissions (document_id, grantee_group_id, permission) VALUES ($1, $2, 'read')", document, group);
        Assert.True(await Can(world.Member, document, "read"));
        await client.DeleteAsync($"{world.Path}/groups/{group}").Expect(HttpStatusCode.NoContent);
        Assert.False(await Can(world.Member, document, "read"));
        await client.DeleteAsync($"{world.Path}/groups/{group}").Expect(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task A_group_of_another_organization_is_not_found_through_ones_own()
    {
        var world = await fixture.World();
        var other = await fixture.World();
        var foreign = await fixture.Group(other.Organization, other.Member);
        using var client = fixture.ClientFor(world.Owner);
        await client.GetAsync($"{world.Path}/groups/{foreign}/members").Expect(HttpStatusCode.NotFound);
        await client.PostAsJsonAsync($"{world.Path}/groups/{foreign}/members", new { user_id = world.Member }).Expect(HttpStatusCode.NotFound);
        await client.DeleteAsync($"{world.Path}/groups/{foreign}/members/{other.Member}").Expect(HttpStatusCode.NotFound);
        await client.DeleteAsync($"{world.Path}/groups/{foreign}").Expect(HttpStatusCode.NotFound);
        await client.DeleteAsync($"{world.Path}/members/{other.Member}").Expect(HttpStatusCode.NotFound);
        Assert.Equal(1L, await fixture.Sql<long>("SELECT count(*) FROM group_memberships WHERE group_id = $1", foreign));
    }

    [Fact]
    public async Task Two_owners_leaving_at_once_never_leave_the_organization_without_one()
    {
        for (var round = 0; round < 10; round++)
        {
            var world = await fixture.World();
            await fixture.Sql<object>("UPDATE organization_memberships SET role = 'owner' WHERE organization_id = $1 AND user_id = $2",
                world.Organization, world.Admin);
            using var first = fixture.ClientFor(world.Owner);
            using var second = fixture.ClientFor(world.Admin);
            var responses = await Task.WhenAll(
                first.DeleteAsync($"{world.Path}/members/{world.Owner}", TestContext.Current.CancellationToken),
                second.PatchAsJsonAsync($"{world.Path}/members/{world.Admin}", new { role = "member" }, TestContext.Current.CancellationToken));
            Assert.Equal([true, false], responses.Select(response => response.IsSuccessStatusCode).OrderDescending());
            Assert.Contains(responses, response => response.StatusCode == HttpStatusCode.Conflict);
            Assert.Equal(1L, await fixture.Sql<long>(
                "SELECT count(*) FROM organization_memberships WHERE organization_id = $1 AND role = 'owner'", world.Organization));
        }
    }

    [Fact]
    public async Task Simultaneous_additions_of_one_person_create_one_membership()
    {
        var world = await fixture.World();
        using var client = fixture.ClientFor(world.Owner);
        var body = new { email = $"{world.Outsider:N}@example.com", role = "member" };
        var responses = await Task.WhenAll(Enumerable.Range(0, 8)
            .Select(_ => client.PostAsJsonAsync(world.Path + "/members", body, TestContext.Current.CancellationToken)));
        Assert.Single(responses, response => response.StatusCode == HttpStatusCode.Created);
        Assert.Equal(7, responses.Count(response => response.StatusCode == HttpStatusCode.Conflict));
        Assert.Equal(1L, await Events(world.Organization, "member.add"));
    }

    [Fact]
    public async Task Granting_or_grouping_someone_who_is_leaving_leaves_nothing_behind()
    {
        for (var round = 0; round < 10; round++)
        {
            var world = await fixture.World();
            var document = await fixture.Document(world.Owner, world.Organization);
            var group = await fixture.Group(world.Organization);
            using var owner = fixture.ClientFor(world.Owner);
            using var admin = fixture.ClientFor(world.Admin);
            var cancellation = TestContext.Current.CancellationToken;
            var responses = await Task.WhenAll(
                owner.PostAsJsonAsync($"/api/v1/documents/{document}/permissions",
                    new { grantee_type = "user", grantee_id = world.Member, permissions = new[] { "read", "query" } }, cancellation),
                owner.PostAsJsonAsync($"{world.Path}/groups/{group}/members", new { user_id = world.Member }, cancellation),
                admin.DeleteAsync($"{world.Path}/members/{world.Member}", cancellation));
            Assert.All(responses[..2], response => Assert.True(response.StatusCode is HttpStatusCode.Created or HttpStatusCode.UnprocessableEntity,
                response.StatusCode.ToString()));
            Assert.Equal(HttpStatusCode.NoContent, responses[2].StatusCode);
            Assert.Equal(0L, await fixture.Sql<long>("SELECT count(*) FROM document_permissions WHERE grantee_user_id = $1", world.Member));
            Assert.Equal(0L, await fixture.Sql<long>("SELECT count(*) FROM group_memberships WHERE user_id = $1", world.Member));
        }
    }

    [Fact]
    public async Task An_identity_does_not_stay_on_a_pooled_connection()
    {
        var world = await fixture.World();
        await using var source = NpgsqlDataSource.Create(ApiFixture.ApiConnection + ";Maximum Pool Size=1;No Reset On Close=true");
        var database = new Database(source);
        const string count = "SELECT count(*) FROM organizations";
        Assert.Equal(1L, await database.InTransaction(world.Owner, session => session.Scalar<long>(count), TestContext.Current.CancellationToken));
        await using var command = source.CreateCommand(count);
        Assert.Equal(0L, await command.ExecuteScalarAsync(TestContext.Current.CancellationToken));
        Assert.Equal(0L, await database.InTransaction(world.Outsider, session => session.Scalar<long>(count), TestContext.Current.CancellationToken));
    }

    [Fact]
    public async Task Concurrent_users_on_shared_connections_see_only_their_own_organizations()
    {
        await using var host = new ApiHost(fixture.AiService.Address,
            new() { ["BUSINESS_DATABASE_URL"] = ApiFixture.ApiConnection + ";Maximum Pool Size=2" });
        var worlds = await Task.WhenAll(fixture.World(), fixture.World(), fixture.World());
        await Parallel.ForEachAsync(Enumerable.Range(0, 60), TestContext.Current.CancellationToken, async (index, cancellation) =>
        {
            var world = worlds[index % worlds.Length];
            using var client = fixture.ClientFor(world.Member, host);
            var listed = await client.GetAsync("/api/v1/organizations", cancellation).Expect(HttpStatusCode.OK);
            Assert.Equal(world.Organization, Assert.Single(listed.EnumerateArray()).GetProperty("id").GetGuid());
        });
    }

    private Task<long> Events(Guid organization, string action) =>
        fixture.Sql<long>("SELECT count(*) FROM audit_events WHERE organization_id = $1 AND action = $2", organization, action);

    private Task<bool> Can(Guid user, Guid document, string permission) =>
        fixture.Sql<bool>("SELECT has_document_permission($1, $2, $3)", user, document, permission);
}
