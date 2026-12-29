using System.Security.Claims;
using System.Text;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Data;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.IdentityModel.Tokens;

namespace DocuMind.BusinessApi.Security;

/// <summary>Marks an endpoint whose bearer token arrives as <c>?token=</c>.</summary>
public sealed class QueryTokenMetadata;

public static class UserTokens
{
    private const string DemoEmail = "demo@documind.app";

    public static Guid? FindUserId(this ClaimsPrincipal user) =>
        user.Identity?.IsAuthenticated == true && Guid.TryParseExact(user.FindFirst("sub")?.Value, "D", out var id) ? id : null;

    public static Guid UserId(this HttpContext context) =>
        context.User.FindUserId() ?? throw new InvalidOperationException("The endpoint requires an authenticated user");

    /// <summary>Validates the access tokens that FastAPI issues. This service never issues one.</summary>
    public static void Configure(JwtBearerOptions options, AppSettings settings)
    {
        options.MapInboundClaims = false;
        options.IncludeErrorDetails = false;
        options.TokenValidationParameters = new TokenValidationParameters
        {
            ValidAlgorithms = [SecurityAlgorithms.HmacSha256],
            IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(settings.SecretKey)),
            ValidateIssuerSigningKey = true,
            RequireSignedTokens = true,
            RequireExpirationTime = true,
            ValidateLifetime = true,
            ClockSkew = TimeSpan.FromSeconds(30),
            // FastAPI sets neither claim.
            ValidateIssuer = false,
            ValidateAudience = false,
            NameClaimType = "sub",
        };
        options.Events = new JwtBearerEvents { OnMessageReceived = ReadWebSocketToken, OnTokenValidated = CheckAccount };
    }

    // Browsers cannot set headers on a WebSocket, so FastAPI reads the token from the query there.
    // The gateway must judge the same token that FastAPI will.
    private static Task ReadWebSocketToken(MessageReceivedContext context)
    {
        if (context.HttpContext.GetEndpoint()?.Metadata.GetMetadata<QueryTokenMetadata>() is null)
            return Task.CompletedTask;
        if (context.Request.Query["token"] is [{ Length: > 0 } token])
            context.Token = token;
        else
            context.NoResult();
        return Task.CompletedTask;
    }

    private static async Task CheckAccount(TokenValidatedContext context)
    {
        var principal = context.Principal!;
        var demo = principal.FindFirst("is_demo")?.Value;
        if (principal.FindUserId() is not { } userId
            || principal.FindFirst("type")?.Value != "access"
            || (demo is not null && !demo.Equals("false", StringComparison.OrdinalIgnoreCase)))
        {
            context.Fail("Unacceptable token");
            return;
        }
        var database = context.HttpContext.RequestServices.GetRequiredService<Database>();
        var email = await database.InTransaction(userId,
            session => session.Scalar<string>("SELECT email::text FROM users WHERE id = $1 AND is_active", userId),
            context.HttpContext.RequestAborted);
        if (email is null || email.Equals(DemoEmail, StringComparison.OrdinalIgnoreCase))
            context.Fail("Account unavailable");
    }
}
