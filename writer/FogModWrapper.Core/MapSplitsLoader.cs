using System.Globalization;
using Tomlyn;
using Tomlyn.Model;

namespace FogModWrapper;

public sealed record SplitZone(
    string Name, string Map, string DisplayName, List<string> Tags,
    string SplitFrom, List<string> Cols, List<string> Enemies);

/// <param name="Sfx">Mist SFX of a non-grey gate's showsfx init; null for
/// MapSplitsInjector.WhiteFogSfx. Its size must fit the doorway
/// (docs/map-splits.md, "Mist size").</param>
public sealed record SplitFog(
    string Name, string Map, int Id, string Text, string MakeFrom,
    string ASideArea, string ASideText, string BSideArea, string BSideText,
    int? Sfx = null);

public sealed record SplitBarrier(string Name, string Map, int Id, string MakeFrom);

public sealed record SplitArrival(
    string Zone, int Id, string Text, string SideText, string Spawn, string ExitWarp);

public sealed record MapSplits(List<SplitZone> Zones, List<SplitFog> Fogs)
{
    public List<SplitArrival> Arrivals { get; init; } = new();
    public List<SplitBarrier> Barriers { get; init; } = new();
    public static MapSplits Empty { get; } = new(new List<SplitZone>(), new List<SplitFog>());
}

/// <summary>
/// Loads data/map_splits.toml: synthetic zones and fog gates splitting
/// oversized maps. Consumed by MapSplitsInjector before Graph.Construct.
/// Python's tools/generate_clusters.py reads the same file for cluster
/// generation; both sides must stay in sync (docs/map-splits.md).
/// </summary>
public static class MapSplitsLoader
{
    /// <summary>
    /// FogRando's grey boundary-wall models (GameDataWriterE mfogModels).
    /// FogMod's MakeFrom path sets AssetSfxParamRelativeID = 0 on them, so
    /// their mist is the model's own AssetModelSfxParam row (99230000 to
    /// 99232000), never a showsfx init.
    /// </summary>
    public static readonly IReadOnlySet<string> GreyFogModels =
        new HashSet<string> { "AEG099_230", "AEG099_231", "AEG099_232" };

    /// <summary>
    /// The golden mist SFX whose size was measured (docs/map-splits.md,
    /// "Mist size"): 3 (5 x 7 m), 4 (7.5 x 17 m), 5 (12 x 12 m, the default),
    /// 16 (8 x 13 m). A [[fogs]] 'sfx' must be one of them: any other id may
    /// draw nothing, which only shows in game.
    /// </summary>
    public static readonly IReadOnlySet<int> MeasuredMistSfx = new HashSet<int> { 3, 4, 5, 16 };

    public static MapSplits Load(string path)
    {
        if (!File.Exists(path))
        {
            Console.WriteLine($"Map splits: no map_splits.toml at {path}, skipping");
            return MapSplits.Empty;
        }
        return Parse(File.ReadAllText(path));
    }

    public static MapSplits Parse(string toml)
    {
        var root = Toml.ToModel(toml);
        var zones = new List<SplitZone>();
        if (root.TryGetValue("zones", out var zonesObj))
        {
            if (zonesObj is not TomlTableArray zoneEntries)
                throw new InvalidDataException("map_splits.toml: zones must be an array of tables");
            foreach (var entry in zoneEntries)
            {
                zones.Add(new SplitZone(
                    RequireString(entry, "name"),
                    RequireString(entry, "map"),
                    RequireString(entry, "display_name"),
                    ReadStringList(entry, "tags"),
                    RequireString(entry, "split_from"),
                    ReadStringList(entry, "cols"),
                    ReadStringList(entry, "enemies")));
            }
        }
        var fogs = new List<SplitFog>();
        if (root.TryGetValue("fogs", out var fogsObj))
        {
            if (fogsObj is not TomlTableArray fogEntries)
                throw new InvalidDataException("map_splits.toml: fogs must be an array of tables");
            foreach (var entry in fogEntries)
            {
                var (asideArea, asideText) = ReadSide(entry, "aside");
                var (bsideArea, bsideText) = ReadSide(entry, "bside");
                if (!entry.TryGetValue("id", out var idObj) || idObj is not long id)
                    throw new InvalidDataException("map_splits.toml: [[fogs]] entry missing integer 'id'");
                var name = RequireString(entry, "name");
                var makeFrom = RequireString(entry, "make_from");
                fogs.Add(new SplitFog(
                    name,
                    RequireString(entry, "map"),
                    checked((int)id),
                    RequireString(entry, "text"),
                    makeFrom,
                    asideArea, asideText, bsideArea, bsideText,
                    ReadSfx(entry, name, makeFrom)));
            }
        }
        var splits = new MapSplits(zones, fogs);
        if (root.TryGetValue("barriers", out var barriersObj))
        {
            if (barriersObj is not TomlTableArray barrierEntries)
                throw new InvalidDataException("map_splits.toml: barriers must be an array of tables");
            foreach (var entry in barrierEntries)
            {
                var name = RequireString(entry, "name");
                var makeFrom = RequireString(entry, "make_from");
                if (!GreyFogModels.Contains(makeFrom.Split(' ')[0]))
                    throw new InvalidDataException($"map_splits.toml: barrier '{name}' must use a grey fog model");
                if (!entry.TryGetValue("id", out var idObj) || idObj is not long id || id is <= 0 or > int.MaxValue)
                    throw new InvalidDataException($"map_splits.toml: barrier '{name}' needs a positive integer ID");
                splits.Barriers.Add(new SplitBarrier(name, RequireString(entry, "map"), (int)id, makeFrom));
            }
        }
        if (root.TryGetValue("arrivals", out var arrivalsObj))
        {
            if (arrivalsObj is not TomlTableArray arrivalEntries)
                throw new InvalidDataException("map_splits.toml: arrivals must be an array of tables");
            foreach (var entry in arrivalEntries)
            {
                var zone = RequireString(entry, "zone");
                if (!entry.TryGetValue("id", out var idObj) || idObj is not long id || id is <= 0 or > int.MaxValue)
                    throw new InvalidDataException($"map_splits.toml: arrival for '{zone}' needs a positive integer ID");
                var spawn = RequireString(entry, "spawn");
                var coordinates = spawn.Split(' ');
                if (coordinates.Length != 4 || coordinates.Any(value =>
                        !float.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var number)
                        || !float.IsFinite(number)))
                    throw new InvalidDataException($"map_splits.toml: arrival for '{zone}' needs 'spawn' in X Y Z yaw format");
                splits.Arrivals.Add(new SplitArrival(zone, (int)id, RequireString(entry, "text"),
                    RequireString(entry, "side_text"), spawn, RequireString(entry, "exit_warp")));
            }
        }
        return splits;
    }

    private static string RequireString(TomlTable entry, string key)
    {
        if (!entry.TryGetValue(key, out var obj) || obj is not string s || string.IsNullOrEmpty(s))
            throw new InvalidDataException($"map_splits.toml: entry missing or non-string '{key}'");
        return s;
    }

    private static List<string> ReadStringList(TomlTable entry, string key)
    {
        var result = new List<string>();
        if (!entry.TryGetValue(key, out var obj))
            return result;
        if (obj is not TomlArray arr)
            throw new InvalidDataException($"map_splits.toml: '{key}' must be an array");
        foreach (var item in arr)
        {
            if (item is not string s)
                throw new InvalidDataException($"map_splits.toml: '{key}' must contain strings");
            result.Add(s);
        }
        return result;
    }

    private static int? ReadSfx(TomlTable entry, string name, string makeFrom)
    {
        if (!entry.TryGetValue("sfx", out var obj))
            return null;
        if (obj is not long sfx || !MeasuredMistSfx.Contains((int)Math.Clamp(sfx, 0, int.MaxValue)))
            throw new InvalidDataException(
                $"map_splits.toml: [[fogs]] '{name}' 'sfx' must be one of "
                + $"{string.Join(", ", MeasuredMistSfx.Order())} (docs/map-splits.md, \"Mist size\")");
        var model = makeFrom.Split(' ')[0];
        if (GreyFogModels.Contains(model))
            throw new InvalidDataException(
                $"map_splits.toml: [[fogs]] '{name}' 'sfx' set on grey model {model}, whose mist comes from the model");
        return (int)sfx;
    }

    private static (string Area, string Text) ReadSide(TomlTable entry, string key)
    {
        if (!entry.TryGetValue(key, out var obj) || obj is not TomlTable side)
            throw new InvalidDataException($"map_splits.toml: [[fogs]] entry missing '{key}' table");
        return (RequireString(side, "area"), RequireString(side, "text"));
    }
}
