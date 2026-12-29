using System.Diagnostics;
using System.Net;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Yarp.ReverseProxy.Forwarder;

namespace DocuMind.BusinessApi.Proxy;

/// <summary>
/// Every path that may reach FastAPI. A path that is not listed is answered 404 here. The upstream
/// path is built from this table, not from the request, so encoded or odd paths cannot get through.
/// </summary>
public static class AiServiceRoutes
{
    private const long UploadLimit = 21 * 1024 * 1024; // 20 MB file plus multipart framing

    public static void MapAiService(this IEndpointRouteBuilder api)
    {
        foreach (var action in new[] { "register", "login", "refresh", "logout" })
            Map(api, "POST", $"/auth/{action}").AllowAnonymous().RequireRateLimiting(RateLimiting.Auth);
        // /auth/demo is absent on purpose: this service rejects demo tokens.
        Map(api, "GET", "/auth/me");

        Map(api, "GET", "/documents", "/documents/");
        // FastAPI checks the caller's role in the organization_id form field, which is inside the body.
        Map(api, "POST", "/documents/upload").WithMetadata(new RequestSizeLimitAttribute(UploadLimit));
        MapDocument(api, "GET", "/documents/{documentId:guid}", "read");
        MapDocument(api, "GET", "/documents/{documentId:guid}/analysis", "read");
        MapDocument(api, "GET", "/documents/{documentId:guid}/file", "read");
        MapDocument(api, "POST", "/documents/{documentId:guid}/retry", "manage");
        MapDocument(api, "DELETE", "/documents/{documentId:guid}", "delete");
        MapDocument(api, "GET", "/ws/documents/{documentId:guid}", "read").WithMetadata(new QueryTokenMetadata());

        // The document IDs of a question are in the body. The gateway does not parse it: that would mean
        // buffering every question, and two parsers that disagree about one body are a way around a check.
        // FastAPI reads the IDs, checks `query` on each before retrieval and again before it answers.
        Map(api, "POST", "/query", "/query/").RequireRateLimiting(RateLimiting.Query);
        Map(api, "POST", "/query/multi").RequireRateLimiting(RateLimiting.Query);
        Map(api, "GET", "/query/history");

        Map(api, "GET", "/analytics/eval");
        Map(api, "GET", "/analytics/me");
        Map(api, "GET", "/analytics/admin");
        Map(api, "GET", "/system/status");
        Map(api, "GET", "/evaluations/latest");
    }

    private static IEndpointConventionBuilder MapDocument(IEndpointRouteBuilder api, string method, string path, string permission) =>
        Map(api, method, path).RequireAuthorization(Policies.Document(permission));

    /// <param name="upstreamPath">The exact path FastAPI registers, when a trailing slash makes it differ.</param>
    private static IEndpointConventionBuilder Map(IEndpointRouteBuilder api, string method, string path, string? upstreamPath = null) =>
        api.MapMethods(path, [method], (HttpContext context, AiServiceForwarder forwarder) =>
            {
                var target = upstreamPath ?? path;
                if (context.GetRouteValue("documentId") is string id)
                    target = target.Replace("{documentId:guid}", Guid.Parse(id).ToString());
                return forwarder.Forward(context, "/api/v1" + target);
            })
            .ExcludeFromDescription();
}

public sealed class AiServiceForwarder(IHttpForwarder forwarder, InternalTokens tokens, AppSettings settings,
    ILogger<AiServiceForwarder> logger) : IDisposable
{
    // Longer than FastAPI's own limit for a queued local model, which should answer first.
    private static readonly ForwarderRequestConfig Limits = new() { ActivityTimeout = TimeSpan.FromMinutes(5) };

    private readonly HttpMessageInvoker _client = new(new SocketsHttpHandler
    {
        UseProxy = false,
        UseCookies = false,
        AllowAutoRedirect = false,
        AutomaticDecompression = DecompressionMethods.None,
        ActivityHeadersPropagator = DistributedContextPropagator.CreateNoOutputPropagator(),
        ConnectTimeout = TimeSpan.FromSeconds(5),
    });

    public async Task Forward(HttpContext context, string path)
    {
        var anonymous = context.GetEndpoint()?.Metadata.GetMetadata<IAllowAnonymous>() is not null;
        var error = await forwarder.SendAsync(context, settings.AiServiceUrl.ToString(), _client, Limits,
            new AiServiceTransformer(path, anonymous ? null : context.UserId(), tokens));
        if (error is not ForwarderError.None && !context.RequestAborted.IsCancellationRequested)
            logger.LogWarning("Forwarding failed: {ForwarderError}", error.ToString());
    }

    public void Dispose() => _client.Dispose();
}

internal sealed class AiServiceTransformer(string path, Guid? userId, InternalTokens tokens) : HttpTransformer
{
    // An allow-list, so that a forwarding or internal header in any spelling is dropped.
    private static readonly HashSet<string> Forwarded = new(StringComparer.OrdinalIgnoreCase)
    {
        "Accept", "Accept-Language", "Authorization", "Connection", "If-Match", "If-Modified-Since", "If-None-Match",
        "If-Range", "Range", "Sec-WebSocket-Extensions", "Sec-WebSocket-Key", "Sec-WebSocket-Protocol",
        "Sec-WebSocket-Version", "Transfer-Encoding", "Upgrade", "User-Agent",
    };

    public override async ValueTask TransformRequestAsync(HttpContext context, HttpRequestMessage request,
        string destinationPrefix, CancellationToken cancellation)
    {
        await base.TransformRequestAsync(context, request, destinationPrefix, cancellation);
        foreach (var name in request.Headers.NonValidated.Select(header => header.Key).ToArray())
        {
            if (!Forwarded.Contains(name))
                request.Headers.Remove(name);
        }
        // Sign-in routes have no user yet. A stale token sent along must not contradict "anonymous".
        if (userId is null)
            request.Headers.Remove("Authorization");

        request.RequestUri = RequestUtilities.MakeDestinationAddress(destinationPrefix, path, context.Request.QueryString);
        request.Headers.TryAddWithoutValidation(InternalTokens.Header, tokens.Create(userId, CorrelationId.Of(context)));
        request.Headers.TryAddWithoutValidation(CorrelationId.Header, CorrelationId.Of(context));
        if (ClientAddress.Of(context) is { } address)
            request.Headers.TryAddWithoutValidation("X-Real-IP", address.ToString());
    }

    public override async ValueTask<bool> TransformResponseAsync(HttpContext context, HttpResponseMessage? response,
        CancellationToken cancellation)
    {
        var copyBody = await base.TransformResponseAsync(context, response, cancellation);
        context.Response.Headers.Remove("Server");
        return copyBody;
    }
}
