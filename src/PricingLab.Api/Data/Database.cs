using System.Data.Common;
using Microsoft.Data.Sqlite;

namespace PricingLab.Api.Data;

/// <summary>Owns the SQLite file: opens connections, applies the schema, seeds sample data.</summary>
public sealed class Database(string filePath)
{
    public string FilePath { get; } = filePath;

    public DbConnection Open()
    {
        var connection = new SqliteConnection($"Data Source={FilePath}");
        connection.Open();
        return connection;
    }

    public void Initialize()
    {
        var schema = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "schema.sql"));

        using var connection = Open();
        using (var create = connection.Command(schema))
            create.ExecuteNonQuery();

        using var count = connection.Command("SELECT COUNT(*) FROM customers");
        if (Convert.ToInt64(count.ExecuteScalar()) == 0)
            SampleData.Insert(connection);
    }
}

internal static class DbExtensions
{
    public static DbCommand Command(
        this DbConnection connection,
        string sql,
        params (string Name, object? Value)[] parameters)
    {
        var command = connection.CreateCommand();
        command.CommandText = sql;

        foreach (var (name, value) in parameters)
        {
            var parameter = command.CreateParameter();
            parameter.ParameterName = name;
            parameter.Value = value ?? DBNull.Value;
            command.Parameters.Add(parameter);
        }

        return command;
    }
}
