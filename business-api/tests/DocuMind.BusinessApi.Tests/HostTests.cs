using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;

namespace DocuMind.BusinessApi.Tests;

public sealed class HostTests(ApiFixture fixture)
{
    private static readonly Dictionary<string, string?> LowLimits = new()
    {
        ["RATE_LIMIT_PER_MINUTE"] = "6",
        ["RATE_LIMIT_AUTH_PER_MINUTE"] = "2",
        ["RATE_LIMIT_QUERY_PER_MINUTE"] = "2",
        ["TRUSTED_CLIENT_IP_HEADER"] = "X-Real-IP",
    };

    private static async Task<int> Send(HttpClient client, HttpMethod method, string path, string address)
    {
        using var request = new HttpRequestMessage(method, path);
        request.Headers.Add("X-Real-IP", address);
        using var response = await client.SendAsync(request, TestContext.Current.CancellationToken);
        if (response.StatusCode == HttpStatusCode.TooManyRequests)
        {
            Assert.InRange(response.Headers.RetryAfter!.Delta!.Value.TotalSeconds, 1, 60);
            Assert.Contains("detail", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
        }
        return (int)response.StatusCode;
    }

    [Theory]
    [InlineData("/api/v1/auth/login")]
    [InlineData("/api/v1/query")]
    public async Task Sign_in_and_questions_have_a_stricter_limit_per_address(string path)
    {
        await using var host = new ApiHost(fixture.AiService.Address, LowLimits);
        using var client = fixture.ClientFor(await fixture.User(), host);
        var statuses = new List<int>();
        for (var i = 0; i < 3; i++)
            statuses.Add(await Post("192.0.2.1"));
        Assert.Equal([200, 200, 429], statuses);
        Assert.Equal(200, await Post("192.0.2.2"));

        Task<int> Post(string address) => Send(client, HttpMethod.Post, path, address);
    }

    [Fact]
    public async Task Each_user_has_a_limit_of_their_own()
    {
        await using var host = new ApiHost(fixture.AiService.Address, LowLimits);
        using var first = fixture.ClientFor(await fixture.User(), host);
        using var second = fixture.ClientFor(await fixture.User(), host);
        for (var i = 0; i < 6; i++)
            Assert.Equal(200, await Send(first, HttpMethod.Get, "/api/v1/organizations", $"192.0.2.{i}"));
        Assert.Equal(429, await Send(first, HttpMethod.Get, "/api/v1/organizations", "192.0.2.99"));
        Assert.Equal(200, await Send(second, HttpMethod.Get, "/api/v1/organizations", "192.0.2.99"));
        Assert.Equal(200, await Send(first, HttpMethod.Get, "/health", "192.0.2.99"));
    }

    [Fact]
    public async Task The_client_address_is_taken_from_the_header_only_when_configured_and_valid()
    {
        await using var trusting = new ApiHost(fixture.AiService.Address, new() { ["TRUSTED_CLIENT_IP_HEADER"] = "X-Real-IP" });
        var user = await fixture.User();
        Assert.Equal("192.0.2.7", await Forwarded(trusting, "192.0.2.7"));
        Assert.Equal("2001:db8::1", await Forwarded(trusting, "2001:db8::1"));
        foreach (var invalid in new[] { "1", "192.0.2.7, 10.0.0.1", "unknown", "0x7f.1" })
            Assert.Equal("127.0.0.1", await Forwarded(trusting, invalid));
        Assert.Equal("127.0.0.1", await Forwarded(fixture.Api, "192.0.2.7"));

        async Task<string> Forwarded(ApiHost host, string address)
        {
            var marker = Guid.NewGuid().ToString("N");
            using var client = fixture.ClientFor(user, host);
            using var request = new HttpRequestMessage(HttpMethod.Get, $"/api/v1/system/status?marker={marker}");
            request.Headers.TryAddWithoutValidation("X-Real-IP", address);
            await client.SendAsync(request, TestContext.Current.CancellationToken).Expect(HttpStatusCode.OK);
            return Assert.Single(fixture.AiService.Requests.Single(r => r.Query.Contains(marker)).Headers["X-Real-IP"]);
        }
    }

    [Theory]
    [InlineData("abc-12345", true)]
    [InlineData("short", false)]
    [InlineData("has spaces in it", false)]
    [InlineData("semi;colon;semi", false)]
    [InlineData("0123456789012345678901234567890123456789012345678901234567890123456789", false)]
    public async Task Correlation_ids_are_kept_only_when_well_formed(string supplied, bool kept)
    {
        using var client = fixture.ClientFor(null);
        using var request = new HttpRequestMessage(HttpMethod.Get, "/health");
        request.Headers.TryAddWithoutValidation("X-Correlation-ID", supplied);
        using var response = await client.SendAsync(request, TestContext.Current.CancellationToken);
        var returned = Assert.Single(response.Headers.GetValues("X-Correlation-ID"));
        Assert.Equal(kept, returned == supplied);
        Assert.Matches("^[A-Za-z0-9-]{8,64}$", returned);
    }

    [Fact]
    public async Task Every_response_has_the_security_headers()
    {
        using var client = fixture.ClientFor(null);
        foreach (var path in new[] { "/health", "/api/v1/organizations", "/nowhere" })
        {
            using var response = await client.GetAsync(path, TestContext.Current.CancellationToken);
            Assert.Equal("nosniff", Assert.Single(response.Headers.GetValues("X-Content-Type-Options")));
            Assert.Equal("DENY", Assert.Single(response.Headers.GetValues("X-Frame-Options")));
            Assert.Contains("default-src 'none'", Assert.Single(response.Headers.GetValues("Content-Security-Policy")));
            Assert.Equal("no-referrer", Assert.Single(response.Headers.GetValues("Referrer-Policy")));
            Assert.False(response.Headers.Contains("Server"));
        }
    }

    [Fact]
    public async Task Only_allowed_origins_get_cors_headers()
    {
        using var client = fixture.ClientFor(null);
        Assert.Equal("http://localhost:5173", await AllowedFor("http://localhost:5173"));
        Assert.Null(await AllowedFor("http://evil.example.com"));

        async Task<string?> AllowedFor(string origin)
        {
            using var request = new HttpRequestMessage(HttpMethod.Options, "/api/v1/organizations");
            request.Headers.Add("Origin", origin);
            request.Headers.Add("Access-Control-Request-Method", "GET");
            using var response = await client.SendAsync(request, TestContext.Current.CancellationToken);
            return response.Headers.TryGetValues("Access-Control-Allow-Origin", out var values) ? values.Single() : null;
        }
    }

    [Fact]
    public async Task Logs_hold_no_tokens_emails_names_or_queries()
    {
        var world = await fixture.World();
        var token = ApiFixture.Token(world.Owner.ToString());
        using var client = fixture.ClientFor(null);
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        await client.PostAsJsonAsync(world.Path + "/members", new { email = $"{world.Outsider:N}@example.com", role = "member" }).Expect(HttpStatusCode.Created);
        await client.PostAsJsonAsync(world.Path + "/groups", new { name = "Quiet name" }).Expect(HttpStatusCode.Created);
        await client.PostAsJsonAsync("/api/v1/query?note=quiet-query", new { question = "quiet question" }).Expect(HttpStatusCode.OK);
        await client.PostAsync(world.Path + "/groups", new StringContent("{quiet body", null, "application/json")).Expect(HttpStatusCode.BadRequest);
        Assert.Contains(fixture.Api.Logs, line => line.Contains("/api/v1/query") && line.Contains(world.Owner.ToString()));
        foreach (var secret in new[] { token, $"{world.Outsider:N}@example.com", "Quiet name", "quiet", ApiFixture.InternalKey, ApiFixture.SecretKey })
            Assert.DoesNotContain(fixture.Api.Logs, line => line.Contains(secret));
    }

    [Fact]
    public async Task Openapi_describes_the_contract_in_snake_case()
    {
        using var client = fixture.ClientFor(null);
        var document = await client.GetAsync("/openapi/v1.json").Expect(HttpStatusCode.OK);
        var paths = document.GetProperty("paths").EnumerateObject().Select(path => path.Name).ToList();
        Assert.Contains("/api/v1/organizations/{organizationId}/audit-events.csv", paths);
        Assert.Contains("/api/v1/documents/{documentId}/permissions/{grantId}", paths);
        Assert.Contains("grantee_type", document.GetProperty("components").GetProperty("schemas").ToString());

        await using var production = new ApiHost(fixture.AiService.Address, new() { ["environment"] = "Production" });
        using var productionClient = fixture.ClientFor(null, production);
        await productionClient.GetAsync("/openapi/v1.json").Expect(HttpStatusCode.NotFound);
    }

    [Fact]
    public async Task Readiness_requires_a_role_that_obeys_row_level_security()
    {
        using var client = fixture.ClientFor(null);
        await client.GetAsync("/ready").Expect(HttpStatusCode.OK);
        await using var host = new ApiHost(fixture.AiService.Address,
            new() { ["BUSINESS_DATABASE_URL"] = ApiFixture.Variable("TEST_ADMIN_DATABASE") });
        using var superuser = fixture.ClientFor(null, host);
        using var response = await superuser.GetAsync("/ready", TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
    }

    [Fact]
    public async Task A_lost_database_is_a_503_and_not_a_refusal()
    {
        await using var host = new ApiHost(fixture.AiService.Address,
            new() { ["BUSINESS_DATABASE_URL"] = "Host=127.0.0.1;Port=1;Username=documind_api;Password=x;Timeout=2" });
        using var client = fixture.ClientFor(Guid.NewGuid(), host);
        await client.GetAsync("/api/v1/organizations").Expect(HttpStatusCode.ServiceUnavailable);
    }
}
