using System.Collections.Concurrent;
using System.Net.WebSockets;
using System.Security.Cryptography;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Logging;

namespace DocuMind.BusinessApi.Tests;

public sealed record Received(string Method, string Path, string Query, Dictionary<string, string[]> Headers, long BodyLength, string BodyHash);

/// <summary>Stands in for FastAPI: records what arrives, and can stream and echo WebSocket messages.</summary>
public sealed class StubAiService : IAsyncDisposable
{
    private WebApplication _app = null!;

    public ConcurrentQueue<Received> Requests { get; } = new();
    public SemaphoreSlim ReleaseStream { get; } = new(0);
    public Uri Address => new(_app.Urls.First());

    public Received Last(string pathPart) => Requests.Last(request => request.Path.Contains(pathPart));
    public bool Saw(string pathPart) => Requests.Any(request => request.Path.Contains(pathPart));

    public async Task Start()
    {
        var builder = WebApplication.CreateBuilder();
        builder.Logging.ClearProviders();
        builder.WebHost.UseUrls("http://127.0.0.1:0").ConfigureKestrel(options => options.Limits.MaxRequestBodySize = null);
        _app = builder.Build();
        _app.UseWebSockets();
        _app.Run(Handle);
        await _app.StartAsync();
    }

    private async Task Handle(HttpContext context)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        var buffer = new byte[81920];
        long length = 0;
        if (!context.WebSockets.IsWebSocketRequest)
        {
            int read;
            while ((read = await context.Request.Body.ReadAsync(buffer)) > 0)
            {
                hash.AppendData(buffer, 0, read);
                length += read;
            }
        }
        Requests.Enqueue(new Received(context.Request.Method, context.Request.Path, context.Request.QueryString.Value ?? "",
            context.Request.Headers.ToDictionary(h => h.Key, h => h.Value.Select(v => v ?? "").ToArray(), StringComparer.OrdinalIgnoreCase),
            length, Convert.ToHexString(hash.GetHashAndReset())));

        if (context.WebSockets.IsWebSocketRequest)
        {
            using var socket = await context.WebSockets.AcceptWebSocketAsync();
            var message = await socket.ReceiveAsync(buffer, context.RequestAborted);
            await socket.SendAsync(buffer.AsMemory(0, message.Count), WebSocketMessageType.Text, true, context.RequestAborted);
            await socket.CloseAsync(WebSocketCloseStatus.NormalClosure, "done", context.RequestAborted);
            return;
        }
        context.Response.Headers["X-Correlation-ID"] = "from-upstream";
        context.Response.Headers.Server = "uvicorn";
        context.Response.Headers["Cache-Control"] = "public";
        if (context.Request.Path.Value!.EndsWith("/file"))
        {
            context.Response.ContentType = "application/pdf";
            await context.Response.WriteAsync("first");
            await context.Response.Body.FlushAsync();
            await ReleaseStream.WaitAsync(context.RequestAborted);
            await context.Response.WriteAsync("second");
            return;
        }
        if (context.Request.Path.Value.EndsWith("/analysis"))
        {
            context.Response.StatusCode = 409;
            await context.Response.WriteAsJsonAsync(new { detail = "upstream says no" });
            return;
        }
        await context.Response.WriteAsJsonAsync(new { ok = true });
    }

    public async ValueTask DisposeAsync()
    {
        await _app.StopAsync();
        await _app.DisposeAsync();
    }
}
