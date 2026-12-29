using System.Text.Json;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Endpoints;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Proxy;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authorization;
using Npgsql;
using OpenTelemetry.Metrics;
using OpenTelemetry.Trace;

// The runtime image has no shell or curl, so the container health check runs this same program.
if (args is ["--healthcheck"])
    return await HealthEndpoints.Probe();

// After an unhandled exception the runtime aborts itself. In a container it is process 1, for which the
// kernel ignores that signal, and it then spins forever instead of stopping.
AppDomain.CurrentDomain.UnhandledException += (_, crash) =>
{
    var error = crash.ExceptionObject as Exception;
    Console.Error.WriteLine($"Fatal: {error?.GetType().Name}: {error?.Message}");
    Environment.Exit(1);
};

var builder = WebApplication.CreateBuilder(args);
var settings = AppSettings.Load(builder.Configuration);

builder.Logging.ClearProviders();
builder.Logging.AddJsonConsole(options =>
{
    options.IncludeScopes = true;
    options.UseUtcTimestamp = true;
    options.TimestampFormat = "yyyy-MM-ddTHH:mm:ss.fffZ";
});
// Framework and proxy messages at Information contain full URLs, and a WebSocket URL carries a token.
builder.Logging.AddFilter("Microsoft", LogLevel.Warning);
builder.Logging.AddFilter("Microsoft.Hosting.Lifetime", LogLevel.Information);
builder.Logging.AddFilter("Npgsql", LogLevel.Warning);
builder.Logging.AddFilter("System.Net.Http", LogLevel.Warning);
builder.Logging.AddFilter("Yarp", LogLevel.Error);

builder.WebHost.ConfigureKestrel(options =>
{
    options.AddServerHeader = false;
    options.Limits.MaxRequestBodySize = 1024 * 1024; // the upload route raises its own limit
});

builder.Services.AddSingleton(settings);
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(_ => NpgsqlDataSource.Create(settings.DatabaseConnectionString));
builder.Services.AddSingleton<Database>();
builder.Services.AddSingleton<InternalTokens>();
builder.Services.AddSingleton<AiServiceForwarder>();
builder.Services.AddHttpForwarder();
builder.Services.AddHttpClient(HealthEndpoints.AiService, client =>
{
    client.BaseAddress = settings.AiServiceUrl;
    client.Timeout = TimeSpan.FromSeconds(3);
});

builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options => UserTokens.Configure(options, settings));
builder.Services.AddAuthorization(Policies.Add);
builder.Services.AddSingleton<IAuthorizationHandler, OrganizationRoleHandler>();
builder.Services.AddSingleton<IAuthorizationHandler, DocumentPermissionHandler>();
builder.Services.AddSingleton<IAuthorizationMiddlewareResultHandler, RefusalResponder>();

builder.Services.AddApiRateLimits(settings.RateLimits);
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddCors(options => options.AddDefaultPolicy(policy => policy
    .WithOrigins(settings.AllowedOrigins)
    .WithMethods("GET", "POST", "PATCH", "DELETE")
    .WithHeaders("Authorization", "Content-Type", CorrelationId.Header)
    .WithExposedHeaders(CorrelationId.Header, "Content-Disposition", "Retry-After")));
builder.Services.ConfigureHttpJsonOptions(options =>
{
    options.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower;
});
builder.Services.AddOpenApi();

// Off unless an endpoint is configured; nothing is exported by default.
if (settings.OtlpEndpoint is { } collector)
{
    builder.Services.AddOpenTelemetry()
        .WithTracing(tracing => tracing.AddAspNetCoreInstrumentation().AddOtlpExporter(options => options.Endpoint = collector))
        .WithMetrics(metrics => metrics.AddAspNetCoreInstrumentation().AddOtlpExporter(options => options.Endpoint = collector));
}

var app = builder.Build();

app.UseMiddleware<RequestPipeline>();
app.UseExceptionHandler(_ => { });
app.UseStatusCodePages(StatusCodeErrors.Write);
app.UseRouting();
app.UseCors();
app.UseAuthentication();
app.UseRateLimiter();
app.UseAuthorization();

app.MapHealth();
if (!app.Environment.IsProduction())
    app.MapOpenApi().AllowAnonymous();

var api = app.MapGroup("/api/v1");
api.MapOrganizations();
api.MapGroups();
api.MapDocumentPermissions();
api.MapAuditEvents();
api.MapAiService();
// The explicit pattern also covers names with a dot, which the default one leaves out.
app.MapFallback("{*path}", () => Results.NotFound()).AllowAnonymous();

await app.RunAsync();
return 0;

public partial class Program;
