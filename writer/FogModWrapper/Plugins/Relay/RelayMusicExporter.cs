using System.Globalization;
using System.Text.Json;

namespace FogModWrapper.Plugins.Relay;

/// <summary>
/// Writes the boss music table of a relay seed to &lt;seed dir&gt;/relay_music.json,
/// which the generator merges into graph.json's relay block as <c>music</c>.
/// </summary>
public static class RelayMusicExporter
{
    /// <summary>Writes one JSON object: <c>heat_flags</c>, the two shared
    /// heat flags in order, then <c>bosses</c>, keyed by defeat flag (decimal
    /// string, ascending), each value holding <c>flag</c>, the music flag of
    /// its theme, and <c>heat_up_flags</c>, the game's flags of its
    /// movements (an empty list when it has none).</summary>
    public static void Write(string path, RelayMusic music)
    {
        using var stream = File.Create(path);
        using var json = new Utf8JsonWriter(stream, new JsonWriterOptions { Indented = true });
        json.WriteStartObject();
        json.WriteStartArray("heat_flags");
        json.WriteNumberValue(SpeedFogIds.RelayMusicHeatFlag1);
        json.WriteNumberValue(SpeedFogIds.RelayMusicHeatFlag2);
        json.WriteEndArray();
        json.WriteStartObject("bosses");
        foreach (var (flag, boss) in music.Bosses.OrderBy(b => b.Key))
        {
            json.WriteStartObject(flag.ToString(CultureInfo.InvariantCulture));
            json.WriteNumber("flag", boss.Flag);
            json.WriteStartArray("heat_up_flags");
            foreach (int heatUp in boss.HeatUpFlags)
                json.WriteNumberValue(heatUp);
            json.WriteEndArray();
            json.WriteEndObject();
        }
        json.WriteEndObject();
        json.WriteEndObject();
    }
}
