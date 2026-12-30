using DocuMind.BusinessApi.Data;

namespace DocuMind.BusinessApi.Endpoints;

public sealed record HealthResponse(string Status);
public sealed record ReadyResponse(string Status, bool Database, bool AiService);

public static class HealthEndpoints
{
    public const string AiService = "ai-service-health";

    public static void MapHealth(this IEndpointRouteBuilder app)
    {
        app.MapGet("/health", () => new HealthResponse("healthy")).AllowAnonymous().DisableRateLimiting();

        app.MapGet("/ready", async (Database database, IHttpClientFactory clients, CancellationToken cancellation) =>
        {
            var databaseReady = database.IsReady(cancellation);
            var aiServiceReady = IsUp(clients.CreateClient(AiService), cancellation);
            var body = new ReadyResponse("ready", await databaseReady, await aiServiceReady);
            return body is { Database: true, AiService: true }
                ? Results.Ok(body)
                : Results.Json(body with { Status = "degraded" }, statusCode: StatusCodes.Status503ServiceUnavailable);
        }).AllowAnonymous().DisableRateLimiting();
    }

    private static async Task<bool> IsUp(HttpClient client, CancellationToken cancellation)
    {
        try
        {
            using var response = await client.GetAsync("/health", cancellation);
            return response.IsSuccessStatusCode;
        }
        catch (Exception error) when (error is HttpRequestException or TaskCanceledException)
        {
            return false;
        }
    }

    /// <summary>Exit code for the container health check: 0 when the local server answers.</summary>
    public static async Task<int> Probe()
    {
        var port = Environment.GetEnvironmentVariable("ASPNETCORE_HTTP_PORTS")?.Split(';')[0] ?? "8080";
        using var client = new HttpClient { BaseAddress = new Uri($"http://127.0.0.1:{port}"), Timeout = TimeSpan.FromSeconds(3) };
        return await IsUp(client, CancellationToken.None) ? 0 : 1;
    }
}
