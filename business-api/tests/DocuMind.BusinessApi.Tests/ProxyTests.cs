using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace DocuMind.BusinessApi.Tests;

public sealed class ProxyTests(ApiFixture fixture)
{
    private static async Task<JsonWebToken> InternalToken(Received received)
    {
        var raw = Assert.Single(received.Headers["X-Internal-Token"]);
        var result = await new JsonWebTokenHandler().ValidateTokenAsync(raw, new TokenValidationParameters
        {
            ValidIssuer = "documind-business-api",
            ValidAudience = "documind-ai-service",
            ValidAlgorithms = ["HS256"],
            IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(ApiFixture.InternalKey)),
        });
        Assert.True(result.IsValid, result.Exception?.Message);
        return new JsonWebToken(raw);
    }

    [Fact]
    public async Task Internal_and_forwarding_headers_from_the_browser_are_replaced()
    {
        var user = await fixture.User();
        var marker = Guid.NewGuid().ToString("N");
        using var client = fixture.ClientFor(user);
        using var request = new HttpRequestMessage(HttpMethod.Get, $"/api/v1/query/history?marker={marker}");
        foreach (var name in new[] { "X-Internal-Token", "x_internal_token", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto",
                     "X-Forwarded-Prefix", "X-Original-URL", "Forwarded", "X-Real-IP", "True-Client-IP", "Cookie", "Origin", "traceparent" })
            request.Headers.TryAddWithoutValidation(name, "forged");
        request.Headers.Add("X-Correlation-ID", "browser-chosen-id");
        using var response = await client.SendAsync(request, TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);

        var received = fixture.AiService.Requests.Single(r => r.Query.Contains(marker));
        Assert.DoesNotContain(received.Headers, header => header.Value.Contains("forged"));
        Assert.Equal(["127.0.0.1"], received.Headers["X-Real-IP"]);
        Assert.Equal(client.DefaultRequestHeaders.Authorization!.ToString(), Assert.Single(received.Headers["Authorization"]));
        Assert.Equal(["browser-chosen-id"], received.Headers["X-Correlation-ID"]);

        var token = await InternalToken(received);
        Assert.Equal(user.ToString(), token.Subject);
        Assert.Equal("browser-chosen-id", token.GetClaim("cid").Value);
        Assert.Equal(60, (token.ValidTo - token.IssuedAt).TotalSeconds);

        // Nothing from the upstream's own headers survives where this service decides.
        Assert.Equal(["browser-chosen-id"], response.Headers.GetValues("X-Correlation-ID"));
        Assert.Equal("no-store", response.Headers.CacheControl!.ToString());
        Assert.False(response.Headers.Contains("Server"));
    }

    [Fact]
    public async Task Sign_in_is_anonymous_and_a_stale_token_is_not_forwarded()
    {
        using var client = fixture.ClientFor(null);
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", "stale");
        foreach (var action in new[] { "register", "login", "refresh", "logout" })
        {
            await client.PostAsJsonAsync($"/api/v1/auth/{action}", new { email = "a@example.com" }).Expect(HttpStatusCode.OK);
            var received = fixture.AiService.Last($"/auth/{action}");
            Assert.Equal("anonymous", (await InternalToken(received)).Subject);
            Assert.False(received.Headers.ContainsKey("Authorization"));
            Assert.True(received.BodyLength > 0);
        }
        await client.GetAsync("/api/v1/auth/me").Expect(HttpStatusCode.Unauthorized);

        var user = await fixture.User();
        using var signedIn = fixture.ClientFor(user);
        await signedIn.GetAsync("/api/v1/auth/me").Expect(HttpStatusCode.OK);
        Assert.Equal(user.ToString(), (await InternalToken(fixture.AiService.Last("/auth/me"))).Subject);
    }

    [Theory]
    [InlineData("GET", "/api/v1/documents", "/api/v1/documents/")]
    [InlineData("GET", "/api/v1/documents/", "/api/v1/documents/")]
    [InlineData("POST", "/api/v1/query", "/api/v1/query/")]
    [InlineData("POST", "/api/v1/query/multi", "/api/v1/query/multi")]
    [InlineData("GET", "/api/v1/analytics/me", "/api/v1/analytics/me")]
    [InlineData("GET", "/api/v1/system/status", "/api/v1/system/status")]
    [InlineData("GET", "/api/v1/evaluations/latest", "/api/v1/evaluations/latest")]
    public async Task Known_paths_need_a_user_and_reach_the_path_fastapi_registers(string method, string path, string upstream)
    {
        var marker = Guid.NewGuid().ToString("N");
        using var anonymous = fixture.ClientFor(null);
        await anonymous.SendAsync(new HttpRequestMessage(new HttpMethod(method), path), TestContext.Current.CancellationToken).Expect(HttpStatusCode.Unauthorized);
        using var client = fixture.ClientFor(await fixture.User());
        await client.SendAsync(new HttpRequestMessage(new HttpMethod(method), $"{path}?marker={marker}"), TestContext.Current.CancellationToken).Expect(HttpStatusCode.OK);
        Assert.Equal(upstream, fixture.AiService.Requests.Single(request => request.Query.Contains(marker)).Path);
    }

    [Theory]
    [InlineData("GET", "/api/v1/unknown")]
    [InlineData("POST", "/api/v1/auth/demo")]
    [InlineData("GET", "/api/v1/auth/login")]
    [InlineData("PUT", "/api/v1/documents/upload")]
    [InlineData("GET", "/api/v1/documents/not-a-uuid")]
    [InlineData("GET", "/api/v1/documents/00000000-0000-0000-0000-000000000000/internal")]
    [InlineData("GET", "/api/v1/query/history/extra")]
    [InlineData("GET", "/api/v1/query/%2e%2e/%2e%2e/%2e%2e/docs")]
    [InlineData("GET", "/api/v1/query%2Fhistory")]
    [InlineData("GET", "/api/v1/analytics//me")]
    [InlineData("GET", "/api/docs")]
    [InlineData("GET", "/openapi.json")]
    public async Task Unknown_paths_and_methods_are_not_forwarded(string method, string path)
    {
        var before = fixture.AiService.Requests.Count(request => request.Query.Contains("unknown-path"));
        using var client = fixture.ClientFor(await fixture.User());
        var address = new Uri(client.BaseAddress + path[1..] + "?unknown-path", new UriCreationOptions { DangerousDisablePathAndQueryCanonicalization = true });
        await client.SendAsync(new HttpRequestMessage(new HttpMethod(method), address), TestContext.Current.CancellationToken).Expect(HttpStatusCode.NotFound);
        Assert.Equal(before, fixture.AiService.Requests.Count(request => request.Query.Contains("unknown-path")));
    }

    [Fact]
    public async Task Dot_segments_are_resolved_before_the_permission_check()
    {
        var hidden = await fixture.Document(await fixture.User(), null);
        using var client = fixture.ClientFor(await fixture.User());
        var address = new Uri($"{client.BaseAddress}api/v1/query/%2e%2e/documents/{hidden}", new UriCreationOptions { DangerousDisablePathAndQueryCanonicalization = true });
        await client.GetAsync(address).Expect(HttpStatusCode.NotFound);
        Assert.False(fixture.AiService.Saw(hidden.ToString()));
    }

    [Fact]
    public async Task Upstream_errors_pass_through()
    {
        var user = await fixture.User();
        var document = await fixture.Document(user, null);
        using var client = fixture.ClientFor(user);
        var body = await client.GetAsync($"/api/v1/documents/{document}/analysis").Expect(HttpStatusCode.Conflict);
        Assert.Equal("upstream says no", body.GetProperty("detail").GetString());
    }

    [Fact]
    public async Task A_missing_upstream_is_a_502_with_the_common_shape()
    {
        await using var host = new ApiHost(new Uri("http://127.0.0.1:1"));
        using var client = fixture.ClientFor(await fixture.User(), host);
        await client.GetAsync("/api/v1/system/status").Expect(HttpStatusCode.BadGateway);
        await client.GetAsync("/health").Expect(HttpStatusCode.OK);
        using var ready = await client.GetAsync("/ready", TestContext.Current.CancellationToken);
        Assert.Equal(HttpStatusCode.ServiceUnavailable, ready.StatusCode);
        Assert.Equal("""{"status":"degraded","database":true,"ai_service":false}""", await ready.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
    }

    [Fact]
    public async Task Twenty_megabyte_uploads_arrive_intact_and_larger_ones_are_refused()
    {
        using var client = fixture.ClientFor(await fixture.User());
        var content = RandomNumberGenerator.GetBytes(20 * 1024 * 1024);
        foreach (var chunked in new[] { false, true })
        {
            using var request = Upload(new ByteArrayContent(content), chunked);
            await client.SendAsync(request, TestContext.Current.CancellationToken).Expect(HttpStatusCode.OK);
            var received = fixture.AiService.Last("/documents/upload");
            Assert.Equal(content.Length, received.BodyLength);
            Assert.Equal(Convert.ToHexString(SHA256.HashData(content)), received.BodyHash);
        }
        foreach (var chunked in new[] { false, true })
        {
            using var request = Upload(new ByteArrayContent(new byte[22 * 1024 * 1024]), chunked);
            await client.SendAsync(request, TestContext.Current.CancellationToken).Expect(HttpStatusCode.RequestEntityTooLarge);
        }
        // Other routes have a much smaller limit.
        await client.PostAsync("/api/v1/query", new ByteArrayContent(new byte[2 * 1024 * 1024])).Expect(HttpStatusCode.RequestEntityTooLarge);

        static HttpRequestMessage Upload(HttpContent body, bool chunked)
        {
            body.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
            var request = new HttpRequestMessage(HttpMethod.Post, "/api/v1/documents/upload") { Content = body };
            request.Headers.TransferEncodingChunked = chunked;
            request.Headers.ExpectContinue = true;
            return request;
        }
    }

    [Fact]
    public async Task Responses_stream_without_waiting_for_the_end()
    {
        var user = await fixture.User();
        var document = await fixture.Document(user, null);
        using var client = fixture.ClientFor(user);
        using var response = await client.GetAsync($"/api/v1/documents/{document}/file", HttpCompletionOption.ResponseHeadersRead, TestContext.Current.CancellationToken);
        await using var stream = await response.Content.ReadAsStreamAsync(TestContext.Current.CancellationToken);
        var buffer = new byte[64];
        var read = await stream.ReadAsync(buffer, TestContext.Current.CancellationToken).AsTask().WaitAsync(TimeSpan.FromSeconds(10), TestContext.Current.CancellationToken);
        Assert.Equal("first", Encoding.UTF8.GetString(buffer, 0, read));
        fixture.AiService.ReleaseStream.Release();
        Assert.Equal("second", await new StreamReader(stream).ReadToEndAsync(TestContext.Current.CancellationToken));
    }

    [Fact]
    public async Task Websockets_are_authorized_by_the_token_in_the_query()
    {
        var world = await fixture.World();
        var document = await fixture.Document(world.Member, world.Organization);
        var token = ApiFixture.Token(world.Member.ToString());
        using var socket = new ClientWebSocket();
        await socket.ConnectAsync(Address(token), TestContext.Current.CancellationToken);
        await socket.SendAsync("hello"u8.ToArray(), WebSocketMessageType.Text, true, TestContext.Current.CancellationToken);
        var buffer = new byte[64];
        var message = await socket.ReceiveAsync(buffer, TestContext.Current.CancellationToken);
        Assert.Equal("hello", Encoding.UTF8.GetString(buffer, 0, message.Count));

        var received = fixture.AiService.Last($"/ws/documents/{document}");
        Assert.Equal(world.Member.ToString(), (await InternalToken(received)).Subject);
        Assert.DoesNotContain(fixture.Api.Logs, line => line.Contains(token));

        Assert.Equal(HttpStatusCode.Unauthorized, await Refusal(""));
        Assert.Equal(HttpStatusCode.Unauthorized, await Refusal("bad"));
        Assert.Equal(HttpStatusCode.Unauthorized, await Refusal(token + "&token=" + token));
        Assert.Equal(HttpStatusCode.NotFound, await Refusal(ApiFixture.Token(world.Owner.ToString())));

        Uri Address(string value) =>
            new UriBuilder(fixture.Api.Address) { Scheme = "ws", Path = $"/api/v1/ws/documents/{document}", Query = "token=" + value }.Uri;

        async Task<HttpStatusCode> Refusal(string value)
        {
            using var refused = new ClientWebSocket();
            refused.Options.CollectHttpResponseDetails = true;
            await Assert.ThrowsAsync<WebSocketException>(() => refused.ConnectAsync(Address(value), TestContext.Current.CancellationToken));
            return refused.HttpStatusCode;
        }
    }
}
