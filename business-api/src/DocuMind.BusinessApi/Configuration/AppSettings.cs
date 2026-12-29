using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.IdentityModel.Tokens;
using Npgsql;

namespace DocuMind.BusinessApi.Configuration;

public sealed record RateLimits(int PerUser, int AuthPerAddress, int QueryPerAddress);

/// <summary>Validated once at startup. A problem names the variable and never prints its value.</summary>
public sealed record AppSettings(
    ECDsaSecurityKey UserTokenKey,
    string InternalServiceKey,
    string DatabaseConnectionString,
    Uri AiServiceUrl,
    string[] AllowedOrigins,
    string? TrustedClientIpHeader,
    RateLimits RateLimits,
    Uri? OtlpEndpoint)
{
    private const int MinimumKeyLength = 32;

    public static AppSettings Load(IConfiguration configuration)
    {
        var errors = new List<string>();

        var settings = new AppSettings(
            PublicKey("JWT_PUBLIC_KEY"),
            Key("INTERNAL_SERVICE_KEY"),
            Database(),
            Url("AI_SERVICE_URL", required: true) ?? new Uri("http://invalid"),
            Origins(),
            HeaderName("TRUSTED_CLIENT_IP_HEADER"),
            new RateLimits(
                Limit("RATE_LIMIT_PER_MINUTE", 300),
                Limit("RATE_LIMIT_AUTH_PER_MINUTE", 30),
                Limit("RATE_LIMIT_QUERY_PER_MINUTE", 30)),
            Url("OTEL_EXPORTER_OTLP_ENDPOINT", required: false));

        return errors.Count == 0
            ? settings
            : throw new InvalidOperationException("Invalid configuration: " + string.Join("; ", errors));

        // Only the public half is accepted, so a private key pasted here by mistake stops the service.
        ECDsaSecurityKey PublicKey(string name)
        {
            var key = ECDsa.Create();
            try
            {
                var bytes = Convert.FromBase64String(configuration[name] ?? "");
                key.ImportSubjectPublicKeyInfo(bytes, out var read);
                if (read == bytes.Length && key.ExportParameters(false).Curve.Oid.Value == ECCurve.NamedCurves.nistP256.Oid.Value)
                    return new ECDsaSecurityKey(key);
            }
            catch (Exception error) when (error is FormatException or CryptographicException)
            {
                // Reported below, without the value.
            }
            errors.Add($"{name} must be a P-256 public key in base64");
            return new ECDsaSecurityKey(key);
        }

        string Key(string name)
        {
            var value = configuration[name] ?? "";
            if (value.Trim().Length < MinimumKeyLength)
                errors.Add($"{name} must have at least {MinimumKeyLength} characters");
            return value;
        }

        string Database()
        {
            try
            {
                var builder = new NpgsqlConnectionStringBuilder(configuration["BUSINESS_DATABASE_URL"]);
                if (string.IsNullOrEmpty(builder.Host) || string.IsNullOrEmpty(builder.Username))
                    throw new ArgumentException("incomplete");
                // Server error details can quote row values, which must not reach the logs.
                builder.IncludeErrorDetail = false;
                builder.PersistSecurityInfo = false;
                builder.ApplicationName = "documind-business-api";
                return builder.ConnectionString;
            }
            catch (Exception error) when (error is ArgumentException or FormatException)
            {
                errors.Add("BUSINESS_DATABASE_URL must be an Npgsql connection string with Host and Username");
                return "";
            }
        }

        Uri? Url(string name, bool required)
        {
            var value = configuration[name];
            if (string.IsNullOrWhiteSpace(value) && !required)
                return null;
            if (Uri.TryCreate(value, UriKind.Absolute, out var url) && url.Scheme is "http" or "https"
                && url is { UserInfo: "", PathAndQuery: "/", Fragment: "" })
                return url;
            errors.Add($"{name} must be an http(s) origin without credentials or a path");
            return null;
        }

        string? HeaderName(string name)
        {
            var value = configuration[name];
            if (string.IsNullOrWhiteSpace(value))
                return null;
            if (!value.All(c => char.IsAsciiLetterOrDigit(c) || c == '-'))
                errors.Add($"{name} must be a header name");
            return value;
        }

        // Comma-separated or a JSON array, as FastAPI accepts for the same variable.
        string[] Origins()
        {
            const string name = "ALLOWED_ORIGINS";
            var value = configuration[name]?.Trim() ?? "";
            string[] origins;
            try
            {
                origins = value.StartsWith('[')
                    ? JsonSerializer.Deserialize<string[]>(value) ?? []
                    : value.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            }
            catch (JsonException)
            {
                origins = ["invalid"];
            }
            if (!origins.All(origin => Uri.TryCreate(origin, UriKind.Absolute, out var url)
                    && url.Scheme is "http" or "https" && url.GetLeftPart(UriPartial.Authority) == origin))
                errors.Add($"{name} must list exact http(s) origins");
            return origins;
        }

        int Limit(string name, int fallback)
        {
            var value = configuration[name];
            if (string.IsNullOrWhiteSpace(value))
                return fallback;
            if (int.TryParse(value, out var limit) && limit > 0)
                return limit;
            errors.Add($"{name} must be a positive integer");
            return fallback;
        }
    }
}
