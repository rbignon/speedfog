using Tomlyn;
using Tomlyn.Model;

namespace FogModWrapper.Plugins.RaceItems;

/// <summary>A talisman the Talisman Thief can take: its EquipParamAccessory
/// id, English name, saved removal flag (the victim loses it), saved give flag
/// and ItemLotParam_map row (the thief gets it, with the pickup popup).</summary>
public sealed record RaceItemTalisman(int Id, string Name, int RemoveFlag, int GiveFlag, int ItemLot)
{
    /// <summary>Talisman <paramref name="n"/> of the table (from 0): its
    /// flags and item lot follow from its index.</summary>
    public static RaceItemTalisman Numbered(int n, int id, string name) => new(
        id, name,
        SpeedFogIds.RaceItemTalismanRemoveFlagBase + n,
        SpeedFogIds.RaceItemTalismanGiveFlagBase + n,
        SpeedFogIds.RaceItemTalismanItemLotBase + 2 * n);
}

/// <summary>
/// The talisman table of the race items (data/plugins/race_items_talismans.toml,
/// a [[talisman]] array of { id, name }). Ids are strictly ascending, and
/// talisman n (from 0, in file order) gets the removal flag
/// <see cref="SpeedFogIds.RaceItemTalismanRemoveFlagBase"/> + n, the give flag
/// <see cref="SpeedFogIds.RaceItemTalismanGiveFlagBase"/> + n and the item lot
/// <see cref="SpeedFogIds.RaceItemTalismanItemLotBase"/> + 2n. The file is
/// optional, as it is for the Python loader: without it the table is empty
/// (graph.json exports no talisman, the Talisman Thief has nothing to take).
/// </summary>
public static class RaceItemTalismans
{
    private const string Prefix = "race_items talismans:";

    public static IReadOnlyList<RaceItemTalisman> Load(string path)
    {
        if (!File.Exists(path))
        {
            Console.WriteLine($"{Prefix} {path} not found, no talisman removal or gift events");
            return Array.Empty<RaceItemTalisman>();
        }
        var talismans = Parse(File.ReadAllText(path));
        Console.WriteLine($"{Prefix} loaded {talismans.Count} talismans from {path}");
        return talismans;
    }

    public static IReadOnlyList<RaceItemTalisman> Parse(string toml)
    {
        if (Toml.ToModel(toml) is not TomlTable root)
            throw new InvalidDataException($"{Prefix} top-level TOML must be a table");
        TomlHelpers.CheckKeys(root, "top level", Prefix, "talisman");
        var entries = TomlHelpers.Tables(root, "talisman", Prefix);
        if (entries.Count > SpeedFogIds.RaceItemTalismanRemoveFlagCount)
            throw new InvalidDataException(
                $"{Prefix} {entries.Count} talismans, more than the "
                + $"{SpeedFogIds.RaceItemTalismanRemoveFlagCount} reserved flags");

        var talismans = new List<RaceItemTalisman>();
        foreach (var entry in entries)
        {
            TomlHelpers.CheckKeys(entry, "talisman", Prefix, "id", "name");
            int id = TomlHelpers.ToInt(entry, "id", Prefix);
            string name = TomlHelpers.ToString(entry, "name", Prefix);
            if (id <= 0)
                throw new InvalidDataException($"{Prefix} talisman id {id} must be positive");
            if (name.Length == 0)
                throw new InvalidDataException($"{Prefix} talisman {id}: empty name");
            if (talismans.Count > 0 && id <= talismans[^1].Id)
                throw new InvalidDataException(
                    $"{Prefix} talisman {id} after {talismans[^1].Id}: ids must be strictly ascending");
            talismans.Add(RaceItemTalisman.Numbered(talismans.Count, id, name));
        }
        return talismans;
    }
}
