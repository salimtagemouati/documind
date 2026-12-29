using System.Net.Sockets;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Diagnostics;
using Npgsql;

namespace DocuMind.BusinessApi.Http;

public sealed record ErrorResponse(string Detail);

/// <summary>An expected refusal. Thrown inside a transaction, it also rolls the transaction back.</summary>
public sealed class ApiException(int status, string detail, AuditEntry? denied = null) : Exception(detail)
{
    public int Status => status;

    /// <summary>Recorded in its own transaction, because the refused change is rolled back.</summary>
    public AuditEntry? Denied => denied;

    public static ApiException NotFound(string what, AuditEntry? denied = null) =>
        new(StatusCodes.Status404NotFound, $"{what} not found", denied);

    public static ApiException Forbidden(string detail, AuditEntry denied) => new(StatusCodes.Status403Forbidden, detail, denied);
    public static ApiException Conflict(string detail) => new(StatusCodes.Status409Conflict, detail);
    public static ApiException Invalid(string detail) => new(StatusCodes.Status422UnprocessableEntity, detail);
}

public sealed class ErrorHandler(Database database, ILogger<ErrorHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext context, Exception exception, CancellationToken cancellation)
    {
        if (context.RequestAborted.IsCancellationRequested)
        {
            context.Response.StatusCode = StatusCodes.Status499ClientClosedRequest;
            return true;
        }
        var (status, detail) = exception switch
        {
            ApiException refusal => (refusal.Status, refusal.Message),
            BadHttpRequestException { StatusCode: 413 } => (413, StatusCodeErrors.Detail(413)),
            BadHttpRequestException bad => (bad.StatusCode, StatusCodeErrors.Detail(bad.StatusCode)),
            // Something referenced was deleted, or created, between a check and this write.
            PostgresException { SqlState: PostgresErrorCodes.ForeignKeyViolation or PostgresErrorCodes.UniqueViolation } =>
                (409, "The data changed at the same time. Reload and try again."),
            PostgresException => (500, "An internal error occurred"),
            NpgsqlException or SocketException or TimeoutException => (503, "Database unavailable"),
            _ => (500, "An internal error occurred"),
        };
        // Type, SQL state and stack only: exception messages can quote user data.
        if (status >= 500)
            logger.LogError("Request failed: {ErrorType} {SqlState} {Stack}", exception.GetType().Name,
                (exception as PostgresException)?.SqlState, exception.StackTrace);
        if (exception is ApiException { Denied: { } entry })
            await database.InTransaction(context.UserId(), session => session.Record(context, entry), cancellation);
        context.Response.StatusCode = status;
        await context.Response.WriteAsJsonAsync(new ErrorResponse(detail), cancellation);
        return true;
    }
}

public static class StatusCodeErrors
{
    public static string Detail(int status) => status switch
    {
        400 => "Invalid request",
        401 => "Not authenticated",
        403 => "Insufficient permission",
        404 => "Not found",
        413 => "Request body is too large",
        415 => "Unsupported media type",
        429 => "Too many requests. Try again shortly.",
        502 or 503 => "AI service unavailable",
        504 => "AI service timed out",
        _ => "Request failed",
    };

    /// <summary>Gives errors without a body, such as those from the framework, the same shape as the rest.</summary>
    public static Task Write(StatusCodeContext context)
    {
        var response = context.HttpContext.Response;
        return response.WriteAsJsonAsync(new ErrorResponse(Detail(response.StatusCode)));
    }
}
