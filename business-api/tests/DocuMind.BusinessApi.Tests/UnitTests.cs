using System.Security.Cryptography;
using System.Text;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Endpoints;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.Extensions.Configuration;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace DocuMind.BusinessApi.Tests;

public sealed class UnitTests
{
    private static readonly Dictionary<string, string?> Valid = new()
    {
        ["JWT_PUBLIC_KEY"] = PublicKey(ECCurve.NamedCurves.nistP256),
        ["INTERNAL_SERVICE_KEY"] = new string('b', 32),
        ["BUSINESS_DATABASE_URL"] = "Host=db;Username=documind_api;Password=hidden-password",
        ["AI_SERVICE_URL"] = "http://ai-service:8080",
    };

    private static string PublicKey(ECCurve curve)
    {
        using var key = ECDsa.Create(curve);
        return Convert.ToBase64String(key.ExportSubjectPublicKeyInfo());
    }

    private static AppSettings Load(params (string Name, string? Value)[] changes)
    {
        var values = new Dictionary<string, string?>(Valid);
        foreach (var (name, value) in changes)
            values[name] = value;
        return AppSettings.Load(new ConfigurationBuilder().AddInMemoryCollection(values).Build());
    }

    [Fact]
    public void Complete_settings_load_with_safe_defaults()
    {
        var settings = Load(("ALLOWED_ORIGINS", """["http://localhost:5173","https://docs.example.com"]"""));
        Assert.Equal(["http://localhost:5173", "https://docs.example.com"], settings.AllowedOrigins);
        Assert.Null(settings.OtlpEndpoint);
        Assert.Null(settings.TrustedClientIpHeader);
        Assert.Contains("Include Error Detail=False", settings.DatabaseConnectionString);
    }

    [Theory]
    [InlineData("JWT_PUBLIC_KEY", null)]
    [InlineData("JWT_PUBLIC_KEY", "short-value")]
    [InlineData("JWT_PUBLIC_KEY", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")]
    [InlineData("INTERNAL_SERVICE_KEY", null)]
    [InlineData("INTERNAL_SERVICE_KEY", "short-value")]
    [InlineData("INTERNAL_SERVICE_KEY", "                                                ")]
    [InlineData("BUSINESS_DATABASE_URL", null)]
    [InlineData("BUSINESS_DATABASE_URL", "postgresql://user:hidden-password@db/documind")]
    [InlineData("AI_SERVICE_URL", null)]
    [InlineData("AI_SERVICE_URL", "ftp://ai-service")]
    [InlineData("AI_SERVICE_URL", "http://user:hidden-password@ai-service")]
    [InlineData("ALLOWED_ORIGINS", "*")]
    [InlineData("ALLOWED_ORIGINS", "http://localhost:5173/path")]
    [InlineData("ALLOWED_ORIGINS", "[oops")]
    [InlineData("TRUSTED_CLIENT_IP_HEADER", "X Real IP")]
    [InlineData("RATE_LIMIT_PER_MINUTE", "0")]
    [InlineData("OTEL_EXPORTER_OTLP_ENDPOINT", "collector")]
    public void Unsafe_settings_stop_startup_without_printing_the_value(string name, string? value)
    {
        var error = Assert.Throws<InvalidOperationException>(() => Load((name, value)));
        Assert.Contains(name, error.Message);
        Assert.DoesNotContain("hidden-password", error.Message);
        Assert.DoesNotContain("short-value", error.Message);
        Assert.DoesNotContain("aaaaaaaa", error.Message);
    }

    [Fact]
    public void Only_a_p256_public_key_is_accepted()
    {
        using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        foreach (var value in new[] { Convert.ToBase64String(key.ExportPkcs8PrivateKey()), PublicKey(ECCurve.NamedCurves.nistP384) })
        {
            var error = Assert.Throws<InvalidOperationException>(() => Load(("JWT_PUBLIC_KEY", value)));
            Assert.Contains("JWT_PUBLIC_KEY", error.Message);
            Assert.DoesNotContain(value, error.Message);
        }
    }

    [Fact]
    public async Task Internal_token_has_exactly_the_contract_claims()
    {
        var settings = Load();
        var user = Guid.NewGuid();
        var tokens = new InternalTokens(settings, TimeProvider.System);
        var token = new JsonWebToken(tokens.Create(user, "abcdefgh-1234"));

        Assert.Equal(["aud", "cid", "exp", "iat", "iss", "sub"], token.Claims.Select(claim => claim.Type).Order());
        Assert.Equal("HS256", token.Alg);
        Assert.Equal(user.ToString(), token.Subject);
        Assert.Equal("abcdefgh-1234", token.GetClaim("cid").Value);
        Assert.Equal(60, (token.ValidTo - token.IssuedAt).TotalSeconds);
        Assert.InRange(token.IssuedAt, DateTime.UtcNow.AddSeconds(-5), DateTime.UtcNow.AddSeconds(1));
        Assert.Equal("anonymous", new JsonWebToken(tokens.Create(null, "abcdefgh-1234")).Subject);

        Assert.True((await Validate(settings.InternalServiceKey)).IsValid);
        Assert.False((await Validate(new string('c', 32))).IsValid);

        Task<TokenValidationResult> Validate(string key) => new JsonWebTokenHandler().ValidateTokenAsync(token.EncodedToken,
            new TokenValidationParameters
            {
                ValidIssuer = "documind-business-api",
                ValidAudience = "documind-ai-service",
                IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(key)),
            });
    }

    [Theory]
    [InlineData("=1+1", "\"'=1+1\"")]
    [InlineData("+1", "\"'+1\"")]
    [InlineData("-1", "\"'-1\"")]
    [InlineData("@SUM(A1)", "\"'@SUM(A1)\"")]
    [InlineData("\t=1", "\"'\t=1\"")]
    [InlineData("\r=1", "\"'\r=1\"")]
    [InlineData("\n=1", "\"'\n=1\"")]
    [InlineData("=HYPERLINK(\"http://x\",\"y\")", "\"'=HYPERLINK(\"\"http://x\"\",\"\"y\"\")\"")]
    [InlineData("a,b\r\nc", "\"a,b\r\nc\"")]
    [InlineData("plain", "\"plain\"")]
    [InlineData("", "\"\"")]
    [InlineData(null, "\"\"")]
    public void Csv_cells_are_quoted_and_cannot_be_formulas(string? value, string expected) => Assert.Equal(expected, Csv.Cell(value));

    [Fact]
    public void Audit_cursor_survives_a_round_trip_at_database_precision()
    {
        var cursor = new AuditCursor(new DateTimeOffset(2026, 3, 4, 5, 6, 7, TimeSpan.Zero).AddTicks(1234560), Guid.NewGuid());
        Assert.Equal(cursor, AuditCursor.Decode(cursor.Encode()));
    }

    [Theory]
    [InlineData("x")]
    [InlineData("%%%")]
    [InlineData("bm90LWEtY3Vyc29y")]
    [InlineData("OTk5OTk5OTk5OTk5OTk5OTk5OTk5OS54")]
    [InlineData("LTUuMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA")]
    public void Malformed_cursors_are_refused(string value) =>
        Assert.Equal(422, Assert.Throws<ApiException>(() => AuditCursor.Decode(value)).Status);

    [Fact]
    public void Audit_dates_are_utc_and_an_end_date_includes_its_day()
    {
        var search = AuditSearch.Parse(Guid.NewGuid(), new AuditFilters(null, null, null, "2026-03-01", "2026-03-02"));
        Assert.Equal(new DateTimeOffset(2026, 3, 1, 0, 0, 0, TimeSpan.Zero), search.From);
        Assert.Equal(new DateTimeOffset(2026, 3, 3, 0, 0, 0, TimeSpan.Zero), search.Before);
        var exact = AuditSearch.Parse(Guid.NewGuid(), new AuditFilters(null, null, null, null, "2026-03-02T12:00:00+02:00"));
        Assert.Equal(new DateTimeOffset(2026, 3, 2, 10, 0, 0, TimeSpan.Zero), exact.Before);
    }
}
