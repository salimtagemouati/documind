using System.Net;
using System.Net.Sockets;
using System.Threading.RateLimiting;
using DocuMind.BusinessApi.Configuration;
using DocuMind.BusinessApi.Security;

namespace DocuMind.BusinessApi.Http;

public static class RateLimiting
{
    public const string Auth = "auth";
    public const string Query = "query";

    public static IServiceCollection AddApiRateLimits(this IServiceCollection services, RateLimits limits) =>
        services.AddRateLimiter(options =>
        {
            options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
            options.OnRejected = (context, _) =>
            {
                if (context.Lease.TryGetMetadata(MetadataName.RetryAfter, out var delay))
                    context.HttpContext.Response.Headers.RetryAfter = ((int)Math.Ceiling(delay.TotalSeconds)).ToString();
                return ValueTask.CompletedTask;
            };
            options.GlobalLimiter = PartitionedRateLimiter.Create<HttpContext, string>(context =>
                PerMinute(context.User.FindUserId() is { } user ? $"user:{user}" : $"address:{Address(context)}", limits.PerUser));
            options.AddPolicy(Auth, context => PerMinute(Address(context), limits.AuthPerAddress));
            options.AddPolicy(Query, context => PerMinute(Address(context), limits.QueryPerAddress));
        });

    private static RateLimitPartition<string> PerMinute(string key, int permits) =>
        RateLimitPartition.GetFixedWindowLimiter(key, _ => new FixedWindowRateLimiterOptions
        {
            PermitLimit = permits,
            Window = TimeSpan.FromMinutes(1),
        });

    /// <summary>One IPv6 host usually controls a whole /64, so that is the unit that is limited.</summary>
    private static string Address(HttpContext context)
    {
        var address = ClientAddress.Of(context);
        if (address is not { AddressFamily: AddressFamily.InterNetworkV6 })
            return address?.ToString() ?? "unknown";
        var bytes = address.GetAddressBytes();
        Array.Clear(bytes, 8, 8);
        return new IPAddress(bytes).ToString();
    }
}
