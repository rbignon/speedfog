using System.Text.Json;
using FogModWrapper.Plugins.Relay;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Relay;

public class RelayMusicExporterTests
{
    private const int Base = SpeedFogIds.RelayMusicFlagBase;

    [Fact]
    public void Write_ProducesTheMusicObjectOfTheContract()
    {
        // Two themes, three bosses: two share the first theme, one of them
        // with two heat-up flags; the third has none. The table holds the
        // bosses out of order, and their string order is not the numeric one.
        using var dir = new TempDir();
        var path = Path.Combine(dir.Path, "relay_music.json");
        RelayMusicExporter.Write(path, new RelayMusic(
            new[]
            {
                new MusicTheme(212000, Base, HeatOnly: false, Heat1: true, Heat2: true),
                new MusicTheme(941000, Base + 1, HeatOnly: false, Heat1: false, Heat2: false),
            },
            new Dictionary<int, MusicBoss>
            {
                [2050480800] = new(Base, new[] { 2050482802, 2050482803 }),
                [34130800] = new(Base + 1, new int[0]),
                [10000800] = new(Base, new[] { 10002802 }),
            }));

        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        Assert.Equal(new[] { "heat_flags", "bosses" }, root.EnumerateObject().Select(p => p.Name));
        Assert.Equal(new[] { 1050292900, 1050292901 },
            root.GetProperty("heat_flags").EnumerateArray().Select(e => e.GetInt32()));

        var bosses = root.GetProperty("bosses");
        Assert.Equal(new[] { "10000800", "34130800", "2050480800" },
            bosses.EnumerateObject().Select(p => p.Name));
        Assert.All(bosses.EnumerateObject(), b => Assert.Equal(
            new[] { "flag", "heat_up_flags" }, b.Value.EnumerateObject().Select(p => p.Name)));

        int[] HeatUp(string key) =>
            bosses.GetProperty(key).GetProperty("heat_up_flags").EnumerateArray().Select(e => e.GetInt32()).ToArray();
        Assert.Equal(Base, bosses.GetProperty("10000800").GetProperty("flag").GetInt32());
        Assert.Equal(new[] { 10002802 }, HeatUp("10000800"));
        Assert.Equal(Base + 1, bosses.GetProperty("34130800").GetProperty("flag").GetInt32());
        Assert.Empty(HeatUp("34130800"));
        Assert.Equal(Base, bosses.GetProperty("2050480800").GetProperty("flag").GetInt32());
        Assert.Equal(new[] { 2050482802, 2050482803 }, HeatUp("2050480800"));
    }
}
