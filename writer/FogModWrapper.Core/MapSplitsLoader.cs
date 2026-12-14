using System.Globalization;
using Tomlyn;
using Tomlyn.Model;

namespace FogModWrapper;

public sealed record SplitZone(
    string Name, string Map, string DisplayName, List<string> Tags,
    string SplitFrom, List<string> Cols, List<string> Enemies)
{
    public List<string> AdditionalMaps { get; init; } = new();
    public int? OpenFog { get; init; }
    public IEnumerable<string> Maps => AdditionalMaps.Prepend(Map);
}

/// <param name="Sfx">Mist SFX of a non-grey gate's showsfx init; null for
/// MapSplitsInjector.WhiteFogSfx. Its size must fit the doorway
/// (docs/map-splits.md, "Mist size").</param>
public sealed record SplitFog(
    string Name, string Map, int Id, string Text, string MakeFrom,
    string ASideArea, string ASideText, string BSideArea, string BSideText,
    int? Sfx = null);

/// <summary>A [[barriers]] entry: a grey fog wall with collision and no
/// graph role (docs/map-splits.md, "`[[barriers]]`").</summary>
public sealed record SplitBarrier(string Name, string Map, int Id, string MakeFrom);

/// <summary>A [[arrivals]] entry: a gateless arrival into a split zone,
/// spawning at <paramref name="Spawn"/> ("X Y Z yaw", map-local), that takes
/// over the open source of the existing unique warp <paramref name="ExitWarp"/>
/// (docs/map-splits.md, "`[[arrivals]]`").</summary>
public sealed record SplitArrival(
    string Zone, int Id, string Text, string SideText, string Spawn, string ExitWarp);

public sealed record SplitWaygate(
    string Zone, string Map, int Id, string Text, string MakeFrom, string ExitText, string ArrivalText);

public sealed record MapSplits(List<SplitZone> Zones, List<SplitFog> Fogs)
{
    public List<SplitBarrier> Barriers { get; init; } = new();
    public List<SplitArrival> Arrivals { get; init; } = new();
    public List<SplitWaygate> Waygates { get; init; } = new();

    /// <summary>A new empty supplement on each call, so no caller can add to
    /// a shared instance.</summary>
    public static MapSplits Empty => new(new List<SplitZone>(), new List<SplitFog>());
}

/// <summary>
/// Loads data/map_splits.toml: synthetic zones, fog gates, barriers and
/// arrivals splitting oversized maps. Consumed by MapSplitsInjector before
/// Graph.Construct. Python's tools/generate_clusters.py reads and validates
/// the same file for cluster generation (and tools/extract_fog_data.py its
/// arrivals); both sides must stay in sync (docs/map-splits.md).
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
                    ReadStringList(entry, "enemies"))
                {
                    AdditionalMaps = ReadStringList(entry, "additional_maps"),
                    OpenFog = entry.ContainsKey("open_fog") ? ReadEntityId(entry, "zone", "open_fog") : null,
                });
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
        var barriers = new List<SplitBarrier>();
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
                barriers.Add(new SplitBarrier(name, RequireString(entry, "map"),
                    ReadEntityId(entry, $"barrier '{name}'"), makeFrom));
            }
        }
        var arrivals = new List<SplitArrival>();
        if (root.TryGetValue("arrivals", out var arrivalsObj))
        {
            if (arrivalsObj is not TomlTableArray arrivalEntries)
                throw new InvalidDataException("map_splits.toml: arrivals must be an array of tables");
            foreach (var entry in arrivalEntries)
            {
                var zone = RequireString(entry, "zone");
                var id = ReadEntityId(entry, $"arrival for '{zone}'");
                var spawn = RequireString(entry, "spawn");
                var coordinates = spawn.Split(' ');
                if (coordinates.Length != 4 || coordinates.Any(value =>
                        !float.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var number)
                        || !float.IsFinite(number)))
                    throw new InvalidDataException($"map_splits.toml: arrival for '{zone}' needs 'spawn' in X Y Z yaw format");
                arrivals.Add(new SplitArrival(zone, id, RequireString(entry, "text"),
                    RequireString(entry, "side_text"), spawn, RequireString(entry, "exit_warp")));
            }
        }
        var waygates = new List<SplitWaygate>();
        if (root.TryGetValue("waygates", out var waygatesObj))
        {
            if (waygatesObj is not TomlTableArray waygateEntries)
                throw new InvalidDataException("map_splits.toml: waygates must be an array of tables");
            foreach (var entry in waygateEntries)
            {
                var zone = RequireString(entry, "zone");
                var makeFrom = RequireString(entry, "make_from");
                var tokens = makeFrom.Split(' ');
                if (tokens.Length != 6 || tokens[0] != "AEG099_510" || tokens[1].Length == 0 ||
                    tokens.Skip(2).Any(value => !float.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture,
                        out var number) || !float.IsFinite(number)))
                    throw new InvalidDataException($"map_splits.toml: waygate for '{zone}' needs 'make_from' in AEG099_510 donor X Y Z yaw format");
                waygates.Add(new SplitWaygate(zone, RequireString(entry, "map"),
                    ReadEntityId(entry, $"waygate for '{zone}'"), RequireString(entry, "text"), makeFrom,
                    RequireString(entry, "exit_text"), RequireString(entry, "arrival_text")));
            }
        }
        return new MapSplits(zones, fogs) { Barriers = barriers, Arrivals = arrivals, Waygates = waygates };
    }

    /// <summary>A positive int32 'id' (MSB entity id of a barrier, warp id of
    /// an arrival); Python's _require_entity_id applies the same range.</summary>
    private static int ReadEntityId(TomlTable entry, string label, string key = "id")
    {
        if (!entry.TryGetValue(key, out var obj) || obj is not long id || id is <= 0 or > int.MaxValue)
            throw new InvalidDataException($"map_splits.toml: {label} needs a positive integer ID for '{key}'");
        return (int)id;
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
