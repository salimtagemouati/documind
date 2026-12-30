using System.Text;
using DocuMind.BusinessApi.Configuration;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace DocuMind.BusinessApi.Security;

/// <summary>Proves to FastAPI that a request came through this service. It grants no access by itself.</summary>
public sealed class InternalTokens(AppSettings settings, TimeProvider clock)
{
    public const string Header = "X-Internal-Token";
    public const string AnonymousSubject = "anonymous";

    private readonly JsonWebTokenHandler _handler = new() { SetDefaultTimesOnTokenCreation = false };
    private readonly SigningCredentials _credentials = new(
        new SymmetricSecurityKey(Encoding.UTF8.GetBytes(settings.InternalServiceKey)), SecurityAlgorithms.HmacSha256);

    public string Create(Guid? userId, string correlationId)
    {
        var now = clock.GetUtcNow().UtcDateTime;
        return _handler.CreateToken(new SecurityTokenDescriptor
        {
            Issuer = "documind-business-api",
            Audience = "documind-ai-service",
            IssuedAt = now,
            Expires = now.AddSeconds(60),
            Claims = new Dictionary<string, object>
            {
                ["sub"] = userId?.ToString() ?? AnonymousSubject,
                ["cid"] = correlationId,
            },
            SigningCredentials = _credentials,
        });
    }
}
