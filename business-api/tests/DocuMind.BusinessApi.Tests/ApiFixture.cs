using System.Collections.Concurrent;
using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;
using Npgsql;

[assembly: AssemblyFixture(typeof(DocuMind.BusinessApi.Tests.ApiFixture))]

namespace DocuMind.BusinessApi.Tests;

/// <summary>The real service on Kestrel, a real PostgreSQL with every migration, and a stub in place of FastAPI.</summary>
public sealed class ApiFixture : IAsyncLifetime
{
    // The service only gets the public half. FastAPI, which signs the tokens, is played by this class.
    private static readonly ECDsa SigningKey = ECDsa.Create(ECCurve.NamedCurves.nistP256);
    public static readonly string PublicKey = Convert.ToBase64String(SigningKey.ExportSubjectPublicKeyInfo());
    public static readonly string InternalKey = Guid.NewGuid().ToString("N") + Guid.NewGuid().ToString("N");

    public static string ApiConnection => Variable("TEST_API_DATABASE");

    public StubAiService AiService { get; } = new();
    public NpgsqlDataSource Admin { get; } = NpgsqlDataSource.Create(Variable("TEST_ADMIN_DATABASE"));
    public ApiHost Api { get; private set; } = null!;

    public async ValueTask InitializeAsync()
    {
        await AiService.Start();
        Api = new ApiHost(AiService.Address);
    }

    public async ValueTask DisposeAsync()
    {
        await Api.DisposeAsync();
        await AiService.DisposeAsync();
        await Admin.DisposeAsync();
    }

    public static string Variable(string name) => Environment.GetEnvironmentVariable(name)
        ?? throw new InvalidOperationException($"{name} is not set. Run business-api/test.sh");

    public static string Token(string subject, Dictionary<string, object?>? overrides = null, SigningCredentials? credentials = null)
    {
        var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var claims = new Dictionary<string, object?> { ["sub"] = subject, ["type"] = "access", ["iat"] = now, ["exp"] = now + 600,
            ["role"] = "user", ["iss"] = "documind", ["aud"] = "documind-api" };
        foreach (var (name, value) in overrides ?? [])
        {
            if (value is null)
                claims.Remove(name);
            else
                claims[name] = value;
        }
        return new JsonWebTokenHandler { SetDefaultTimesOnTokenCreation = false }.CreateToken(JsonSerializer.Serialize(claims),
            credentials ?? new SigningCredentials(new ECDsaSecurityKey(SigningKey), SecurityAlgorithms.EcdsaSha256));
    }

    public HttpClient ClientFor(Guid? user, ApiHost? host = null)
    {
        var client = new HttpClient { BaseAddress = (host ?? Api).Address };
        if (user is { } id)
            client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", Token(id.ToString()));
        return client;
    }

    public async Task<T?> Sql<T>(string sql, params object?[] parameters)
    {
        await using var command = Admin.CreateCommand(sql);
        foreach (var value in parameters)
            command.Parameters.Add(new NpgsqlParameter { Value = value ?? DBNull.Value });
        return await command.ExecuteScalarAsync(TestContext.Current.CancellationToken) is T result ? result : default;
    }

    public async Task<Guid> User(string? email = null, bool active = true, string? name = "Test Person")
    {
        var id = Guid.NewGuid();
        await Sql<object>("INSERT INTO users (id, email, hashed_password, full_name, is_active) VALUES ($1, $2, 'unused', $3, $4)",
            id, email ?? $"{id:N}@example.com", name, active);
        return id;
    }

    public async Task<Guid> Document(Guid owner, Guid? organization)
    {
        var id = Guid.NewGuid();
        await Sql<object>(
            """
            INSERT INTO documents (id, user_id, organization_id, filename, original_filename, file_type, file_size_bytes, storage_path)
            VALUES ($1, $2, $3, 'secret-name.txt', 'secret-name.txt', 'txt', 1, 'unused')
            """, id, owner, organization);
        return id;
    }

    public Task AddMember(Guid organization, Guid user, string role) => Sql<object>(
        "INSERT INTO organization_memberships (organization_id, user_id, role) VALUES ($1, $2, $3)", organization, user, role);

    public async Task<Guid> Group(Guid organization, params Guid[] members)
    {
        var id = Guid.NewGuid();
        await Sql<object>("INSERT INTO groups (id, organization_id, name) VALUES ($1, $2, $3)", id, organization, $"group {id:N}");
        foreach (var member in members)
            await Sql<object>("INSERT INTO group_memberships (group_id, user_id) VALUES ($1, $2)", id, member);
        return id;
    }

    public Task GrantUser(Guid document, Guid user, string permission) => Sql<object>(
        "INSERT INTO document_permissions (document_id, grantee_user_id, permission) VALUES ($1, $2, $3)", document, user, permission);

    public async Task<World> World()
    {
        var organization = Guid.NewGuid();
        await Sql<object>("INSERT INTO organizations (id, name) VALUES ($1, 'Test Org')", organization);
        var world = new World(organization, await User(), await User(), await User(), await User(), await User());
        await AddMember(organization, world.Owner, "owner");
        await AddMember(organization, world.Admin, "admin");
        await AddMember(organization, world.Member, "member");
        await AddMember(organization, world.Auditor, "auditor");
        return world;
    }
}

/// <summary>One organization with a person in each role, and an outsider.</summary>
public sealed record World(Guid Organization, Guid Owner, Guid Admin, Guid Member, Guid Auditor, Guid Outsider)
{
    public string Path => $"/api/v1/organizations/{Organization}";

    public Guid? As(string role) => role switch
    {
        "owner" => Owner,
        "admin" => Admin,
        "member" => Member,
        "auditor" => Auditor,
        "outsider" => Outsider,
        "anonymous" => null,
        _ => throw new ArgumentOutOfRangeException(nameof(role)),
    };
}

public sealed class ApiHost : WebApplicationFactory<Program>
{
    private readonly Dictionary<string, string?> _settings;

    public ApiHost(Uri aiService, Dictionary<string, string?>? overrides = null)
    {
        _settings = new Dictionary<string, string?>
        {
            ["JWT_PUBLIC_KEY"] = ApiFixture.PublicKey,
            ["INTERNAL_SERVICE_KEY"] = ApiFixture.InternalKey,
            ["BUSINESS_DATABASE_URL"] = ApiFixture.ApiConnection,
            ["AI_SERVICE_URL"] = aiService.ToString(),
            ["ALLOWED_ORIGINS"] = "http://localhost:5173",
            ["RATE_LIMIT_PER_MINUTE"] = "100000",
            ["RATE_LIMIT_AUTH_PER_MINUTE"] = "100000",
            ["RATE_LIMIT_QUERY_PER_MINUTE"] = "100000",
        };
        foreach (var (name, value) in overrides ?? [])
            _settings[name] = value;
        UseKestrel(0);
        StartServer();
    }

    public ConcurrentQueue<string> Logs { get; } = new();
    public Uri Address => new(Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>()!.Addresses.First());

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        foreach (var (name, value) in _settings)
            builder.UseSetting(name, value);
        builder.ConfigureLogging(logging => logging.ClearProviders().AddProvider(new Recorder(Logs)));
    }

    private sealed class Recorder(ConcurrentQueue<string> logs) : ILoggerProvider, ILogger
    {
        public ILogger CreateLogger(string category) => this;
        public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;
        public bool IsEnabled(LogLevel level) => true;
        public void Log<TState>(LogLevel level, EventId id, TState state, Exception? exception, Func<TState, Exception?, string> format) =>
            logs.Enqueue($"{level} {format(state, exception)} {exception}");
        public void Dispose() { }
    }
}

public static class HttpAssertions
{
    public static async Task<JsonElement> Expect(this Task<HttpResponseMessage> request, HttpStatusCode status)
    {
        using var response = await request;
        var body = await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken);
        Assert.True(status == response.StatusCode, $"Expected {(int)status}, got {(int)response.StatusCode}: {body}");
        if ((int)status >= 400)
            Assert.False(string.IsNullOrEmpty(JsonDocument.Parse(body).RootElement.GetProperty("detail").GetString()));
        return body.Length > 0 && response.Content.Headers.ContentType?.MediaType == "application/json"
            ? JsonDocument.Parse(body).RootElement
            : default;
    }
}
