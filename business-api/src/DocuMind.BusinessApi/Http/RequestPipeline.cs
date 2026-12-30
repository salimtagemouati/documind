using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text.RegularExpressions;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Security;

namespace DocuMind.BusinessApi.Http;

public static partial class CorrelationId
{
    public const string Header = "X-Correlation-ID";
    private static readonly object ItemKey = new();

    [GeneratedRegex(@"^[A-Za-z0-9-]{8,64}\z")]
    private static partial Regex Accepted();

    public static string Of(HttpContext context) => (string)context.Items[ItemKey]!;

    public static void Assign(HttpContext context)
    {
        var supplied = context.Request.Headers[Header];
        context.Items[ItemKey] = supplied.Count == 1 && Accepted().IsMatch(supplied[0]!) ? supplied[0]! : Guid.NewGuid().ToString();
    }
}

public static class ClientAddress
{
    /// <summary>
    /// The address in the header that the deployment's own proxy always overwrites, when one is
    /// configured and valid; otherwise the socket peer.
    /// </summary>
    public static void Assign(HttpContext context, AppSettings settings)
    {
        if (settings.TrustedClientIpHeader is not { } header || context.Request.Headers[header] is not [{ } value])
            return;
        // TryParse also accepts shorthand such as "1"; an IPv4 address must be written out in full.
        if (IPAddress.TryParse(value, out var address)
            && (address.AddressFamily == AddressFamily.InterNetworkV6 || address.ToString() == value))
            context.Connection.RemoteIpAddress = address;
    }

    public static IPAddress? Of(HttpContext context) =>
        context.Connection.RemoteIpAddress is { IsIPv4MappedToIPv6: true } mapped
            ? mapped.MapToIPv4()
            : context.Connection.RemoteIpAddress;
}

public sealed class RequestPipeline(RequestDelegate next, AppSettings settings, ILogger<RequestPipeline> logger)
{
    /// <summary>Correlation ID, client address, response headers and one log line without IDs, query or body.</summary>
    public async Task InvokeAsync(HttpContext context)
    {
        CorrelationId.Assign(context);
        ClientAddress.Assign(context, settings);
        // Set when the response starts, so these replace whatever the AI service sent.
        context.Response.OnStarting(() =>
        {
            var headers = context.Response.Headers;
            headers[CorrelationId.Header] = CorrelationId.Of(context);
            headers.XContentTypeOptions = "nosniff";
            headers.XFrameOptions = "DENY";
            headers.ContentSecurityPolicy = "default-src 'none'; frame-ancestors 'none'";
            headers["Referrer-Policy"] = "no-referrer";
            headers["Cross-Origin-Resource-Policy"] = "same-origin";
            headers.CacheControl = "no-store";
            return Task.CompletedTask;
        });

        using var scope = logger.BeginScope(new Dictionary<string, object> { ["correlation_id"] = CorrelationId.Of(context) });
        var started = Stopwatch.GetTimestamp();
        try
        {
            await next(context);
        }
        finally
        {
            var route = (context.GetEndpoint() as RouteEndpoint)?.RoutePattern.RawText ?? "unmatched";
            if (route is not ("/health" or "/ready"))
                logger.LogInformation("Request {Method} {Route} {Status} {ElapsedMs} {UserId}", context.Request.Method, route,
                    context.Response.StatusCode, (long)Stopwatch.GetElapsedTime(started).TotalMilliseconds,
                    context.User.FindUserId());
        }
    }
}
