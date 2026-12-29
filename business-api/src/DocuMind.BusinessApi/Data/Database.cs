using Npgsql;

namespace DocuMind.BusinessApi.Data;

public sealed class Database(NpgsqlDataSource source)
{
    /// <summary>
    /// Runs <paramref name="work"/> in one transaction as <paramref name="userId"/>. The identity that
    /// row-level security reads is local to the transaction, so a pooled connection cannot keep it.
    /// </summary>
    public async Task<T> InTransaction<T>(Guid userId, Func<DbSession, Task<T>> work, CancellationToken cancellation)
    {
        await using var connection = await source.OpenConnectionAsync(cancellation);
        await using var transaction = await connection.BeginTransactionAsync(cancellation);
        var session = new DbSession(connection, userId, cancellation);
        await session.Execute("SELECT set_config('app.user_id', $1, true)", userId.ToString());
        var result = await work(session);
        await transaction.CommitAsync(CancellationToken.None);
        return result;
    }

    public Task InTransaction(Guid userId, Func<DbSession, Task> work, CancellationToken cancellation) =>
        InTransaction(userId, async session => { await work(session); return 0; }, cancellation);

    /// <summary>
    /// Ready only when the login role is subject to row-level security. A superuser or BYPASSRLS
    /// role would work and silently ignore every policy.
    /// </summary>
    public async Task<bool> IsReady(CancellationToken cancellation)
    {
        try
        {
            await using var command = source.CreateCommand(
                "SELECT NOT (rolsuper OR rolbypassrls) FROM pg_roles WHERE rolname = current_user");
            command.CommandTimeout = 3;
            return await command.ExecuteScalarAsync(cancellation) is true;
        }
        catch (Exception error) when (error is NpgsqlException or TimeoutException)
        {
            return false;
        }
    }
}

/// <summary>An open transaction with the caller's identity applied. Parameters are positional ($1, $2, ...).</summary>
public sealed class DbSession(NpgsqlConnection connection, Guid userId, CancellationToken cancellation)
{
    public Guid UserId => userId;

    public async Task<int> Execute(string sql, params object?[] parameters)
    {
        await using var command = Command(sql, parameters);
        return await command.ExecuteNonQueryAsync(cancellation);
    }

    public async Task<T?> Scalar<T>(string sql, params object?[] parameters)
    {
        await using var command = Command(sql, parameters);
        return await command.ExecuteScalarAsync(cancellation) is T value ? value : default;
    }

    public async Task<List<T>> Query<T>(string sql, Func<NpgsqlDataReader, T> map, params object?[] parameters)
    {
        var rows = new List<T>();
        await foreach (var row in Stream(sql, map, parameters))
            rows.Add(row);
        return rows;
    }

    public async IAsyncEnumerable<T> Stream<T>(string sql, Func<NpgsqlDataReader, T> map, params object?[] parameters)
    {
        await using var command = Command(sql, parameters);
        await using var reader = await command.ExecuteReaderAsync(cancellation);
        while (await reader.ReadAsync(cancellation))
            yield return map(reader);
    }

    private NpgsqlCommand Command(string sql, object?[] parameters)
    {
        var command = new NpgsqlCommand(sql, connection);
        foreach (var value in parameters)
            command.Parameters.Add(new NpgsqlParameter { Value = value ?? DBNull.Value });
        return command;
    }
}

public static class ReaderExtensions
{
    public static T? Optional<T>(this NpgsqlDataReader reader, int column) =>
        reader.IsDBNull(column) ? default : reader.GetFieldValue<T>(column);
}
