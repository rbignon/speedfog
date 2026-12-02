using System.Text.Json;
using FogModWrapper.Models;

namespace FogModWrapper;

/// <summary>
/// Loads and parses the graph.json format from Python.
/// </summary>
public static class GraphLoader
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        ReadCommentHandling = JsonCommentHandling.Skip
    };

    /// <summary>
    /// Load graph data from a JSON file.
    /// </summary>
    /// <param name="path">Path to graph.json</param>
    /// <returns>Parsed GraphData</returns>
    /// <exception cref="FileNotFoundException">If the file doesn't exist</exception>
    /// <exception cref="JsonException">If JSON parsing fails</exception>
    public static GraphData Load(string path)
    {
        if (!File.Exists(path))
        {
            throw new FileNotFoundException($"Graph file not found: {path}");
        }

        var json = File.ReadAllText(path);
        var data = Parse(json);

        Console.WriteLine($"Loaded graph: seed={data.Seed}, {data.Connections.Count} connections, {data.AreaTiers.Count} area tiers");

        return data;
    }

    /// <summary>
    /// Parse graph data from a JSON string.
    /// </summary>
    /// <param name="json">JSON string to parse</param>
    /// <returns>Parsed GraphData</returns>
    /// <exception cref="JsonException">If JSON parsing fails</exception>
    public static GraphData Parse(string json)
    {
        var data = JsonSerializer.Deserialize<GraphData>(json, JsonOptions);

        if (data == null)
        {
            throw new JsonException("Failed to parse graph JSON: result was null");
        }

        // Validate version
        if (data.Version != "3.0" && data.Version != "4.0" && data.Version != "4.1" && data.Version != "4.2" && data.Version != "4.3" && data.Version != "4.4" && data.Version != "4.5" && data.Version != "4.6" && data.Version != "4.7" && data.Version != "4.8" && data.Version != "4.9" && data.Version != "4.10" && data.Version != "4.11" && data.Version != "4.12" && data.Version != "4.13" && data.Version != "4.14" && data.Version != "4.15" && data.Version != "4.16" && data.Version != "4.17" && data.Version != "4.18" && data.Version != "4.19" && data.Version != "4.20")
        {
            Console.WriteLine($"Warning: Expected graph.json version 3.0, 4.0, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 4.12, 4.13, 4.14, 4.15, 4.16, 4.17, 4.18, 4.19, or 4.20, got {data.Version}");
        }

        return data;
    }
}
