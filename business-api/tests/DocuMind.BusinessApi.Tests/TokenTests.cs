using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using Microsoft.IdentityModel.Tokens;

namespace DocuMind.BusinessApi.Tests;

public sealed class TokenTests(ApiFixture fixture)
{
    private async Task<HttpStatusCode> StatusFor(string? token)
    {
        using var client = fixture.ClientFor(null);
        if (token is not null)
            client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        using var response = await client.GetAsync("/api/v1/organizations", TestContext.Current.CancellationToken);
        if (response.StatusCode == HttpStatusCode.Unauthorized)
        {
            Assert.Equal("""{"detail":"Not authenticated"}""", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
            Assert.Equal("Bearer", response.Headers.WwwAuthenticate.ToString());
        }
        return response.StatusCode;
    }

    [Fact]
    public async Task A_valid_access_token_of_an_active_user_is_accepted() =>
        Assert.Equal(HttpStatusCode.OK, await StatusFor(ApiFixture.Token((await fixture.User()).ToString())));

    [Fact]
    public async Task Small_clock_differences_are_tolerated_and_larger_ones_are_not()
    {
        var user = (await fixture.User()).ToString();
        var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        Assert.Equal(HttpStatusCode.OK, await StatusFor(ApiFixture.Token(user, new() { ["exp"] = now - 10 })));
        Assert.Equal(HttpStatusCode.Unauthorized, await StatusFor(ApiFixture.Token(user, new() { ["exp"] = now - 60 })));
    }

    [Fact]
    public async Task Unacceptable_tokens_are_refused()
    {
        var user = (await fixture.User()).ToString();
        var valid = ApiFixture.Token(user);
        var parts = valid.Split('.');
        var none = Base64UrlEncoder.Encode("""{"alg":"none","typ":"JWT"}""") + "." + parts[1] + ".";
        var cases = new Dictionary<string, string?>
        {
            ["missing"] = null,
            ["garbage"] = "not-a-token",
            ["wrong key"] = ApiFixture.Token(user, credentials: new(new ECDsaSecurityKey(ECDsa.Create(ECCurve.NamedCurves.nistP256)), SecurityAlgorithms.EcdsaSha256)),
            ["alg none"] = none,
            ["public key text as HMAC secret"] = Hmac(Encoding.UTF8.GetBytes(ApiFixture.PublicKey)),
            ["public key bytes as HMAC secret"] = Hmac(Convert.FromBase64String(ApiFixture.PublicKey)),
            ["internal key as HMAC secret"] = Hmac(Encoding.UTF8.GetBytes(ApiFixture.InternalKey)),
            ["no issuer"] = ApiFixture.Token(user, new() { ["iss"] = null }),
            ["other issuer"] = ApiFixture.Token(user, new() { ["iss"] = "documind-business-api" }),
            ["no audience"] = ApiFixture.Token(user, new() { ["aud"] = null }),
            ["other audience"] = ApiFixture.Token(user, new() { ["aud"] = "documind-ai-service" }),
            ["changed payload"] = parts[0] + "." + Base64UrlEncoder.Encode($$"""{"sub":"{{Guid.NewGuid()}}","type":"access","exp":9999999999}""") + "." + parts[2],
            ["refresh token"] = ApiFixture.Token(user, new() { ["type"] = "refresh" }),
            ["no type"] = ApiFixture.Token(user, new() { ["type"] = null }),
            ["no expiry"] = ApiFixture.Token(user, new() { ["exp"] = null }),
            ["no subject"] = ApiFixture.Token(user, new() { ["sub"] = null }),
            ["subject is not a UUID"] = ApiFixture.Token("demo"),
            ["subject is not a canonical UUID"] = ApiFixture.Token(Guid.Parse(user).ToString("N")),
            ["demo claim"] = ApiFixture.Token(user, new() { ["is_demo"] = true }),
            ["demo claim as text"] = ApiFixture.Token(user, new() { ["is_demo"] = "yes" }),
            ["unknown user"] = ApiFixture.Token(Guid.NewGuid().ToString()),
            ["inactive user"] = ApiFixture.Token((await fixture.User(active: false)).ToString()),
            ["demo account"] = ApiFixture.Token((await fixture.User("Demo@documind.app")).ToString()),
        };
        foreach (var (name, token) in cases)
            Assert.True(await StatusFor(token) == HttpStatusCode.Unauthorized, name);

        string Hmac(byte[] key) => ApiFixture.Token(user, credentials: new(new SymmetricSecurityKey(key), SecurityAlgorithms.HmacSha256));
    }

    [Fact]
    public async Task Deactivation_takes_effect_on_the_next_request()
    {
        var user = await fixture.User();
        using var client = fixture.ClientFor(user);
        await client.GetAsync("/api/v1/organizations").Expect(HttpStatusCode.OK);
        await fixture.Sql<object>("UPDATE users SET is_active = false WHERE id = $1", user);
        await client.GetAsync("/api/v1/organizations").Expect(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task A_token_in_the_query_is_ignored_outside_websocket_routes()
    {
        using var client = fixture.ClientFor(null);
        await client.GetAsync($"/api/v1/organizations?token={ApiFixture.Token((await fixture.User()).ToString())}")
            .Expect(HttpStatusCode.Unauthorized);
    }
}
