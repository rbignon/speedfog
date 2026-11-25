using System.Globalization;
using System.Text.Json;

namespace FogModWrapper.Plugins.Relay;

/// <summary>What a boss gives, as listed by data/plugins/relay_boss_loot.json:
/// the ItemLotParam_map rows its defeat awards (<see cref="Lots"/>, empty for
/// a boss that awards none), and the GameAreaParam row its runes are read
/// from when it is not the row of its defeat flag (<see cref="RuneRow"/>).</summary>
public sealed record BossLots(IReadOnlyList<int> Lots, int? RuneRow);

/// <summary>One item of a boss's loot: <see cref="Id"/> as
/// <see cref="RelayBossLoot.EncodeItem"/> encodes it, <see cref="Qty"/>
/// copies, and for a weapon that comes with an ash of war the
/// <see cref="Gem"/> mounted on it (the raw EquipParamGem row id, null
/// when there is none).</summary>
public sealed record LootItem(uint Id, int Qty, int? Gem = null);

/// <summary>The loot of one boss, keyed by its defeat flag
/// <see cref="Flag"/>: the runes it pays and the SpEffect row that pays them
/// (null when it pays none), the flag set once the loot is received, the
/// acquisition flags of its lot rows, and its items.</summary>
public sealed record LootEntry(
    int Flag, int Runes, int? RuneSpEffect, int ReceivedFlag,
    IReadOnlyList<int> PickupFlags, IReadOnlyList<LootItem> Items);

/// <summary>The encoding of a lot item for the racing mod, which gives a
/// boss's loot to the teammates of the runner who killed it.</summary>
public static class RelayBossLoot
{
    /// <summary>The most items and pickup flags one entry may carry on the
    /// wire to the racing mod.</summary>
    public const int MaxItems = 64;
    public const int MaxPickupFlags = 16;

    // ItemLotParam lotItemCategory values (the item randomizer's LotItemTypes).
    private const int LotGoods = 1;
    private const int LotWeapon = 2;
    private const int LotProtector = 3;
    private const int LotAccessory = 4;
    private const int LotGem = 5;

    /// <summary>A weapon with an ash of war: its lot item id is an
    /// EquipParamCustomWeapon row, given by
    /// <see cref="EncodeCustomWeapon"/>.</summary>
    public const int LotCustomWeapon = 6;

    /// <summary>The item of an EquipParamCustomWeapon row: its base weapon
    /// as a weapon, and its ash of war as the raw EquipParamGem row id (null
    /// when <paramref name="gemId"/> is 0 or below). Null when the base
    /// weapon cannot be encoded.</summary>
    public static (uint Id, int? Gem)? EncodeCustomWeapon(int baseWepId, int gemId)
    {
        if (EncodeItem(LotWeapon, baseWepId) is not uint weapon)
            return null;
        return (weapon, gemId > 0 ? gemId : null);
    }

    /// <summary>The item id the racing mod's give function takes: the param
    /// id with the item type in its top nibble. Null for a category it cannot
    /// carry (6, a custom weapon, see <see cref="EncodeCustomWeapon"/>, or
    /// any unknown value) and for an id that does not fit below the
    /// nibble.</summary>
    public static uint? EncodeItem(int lotCategory, int itemId)
    {
        if (itemId is < 0 or >= 0x10000000)
            return null;
        uint id = (uint)itemId;
        return lotCategory switch
        {
            LotGoods => 0x40000000u | id,
            LotWeapon => id,
            LotProtector => 0x10000000u | id,
            LotAccessory => 0x20000000u | id,
            LotGem => 0x80000000u | id,
            _ => null,
        };
    }
}

/// <summary>
/// Loads data/plugins/relay_boss_loot.json: an object keyed by a boss's
/// defeat flag as a decimal string, each value <c>{ "lots": [int, ...] }</c>
/// with an optional <c>"rune_row": int</c>. Any other shape or key is
/// rejected.
/// </summary>
public static class RelayBossLootTable
{
    private const string Prefix = "relay:";

    public static IReadOnlyDictionary<int, BossLots> Load(string path) =>
        Parse(File.ReadAllText(path));

    public static IReadOnlyDictionary<int, BossLots> Parse(string json)
    {
        using var doc = JsonDocument.Parse(json);
        if (doc.RootElement.ValueKind != JsonValueKind.Object)
            throw new InvalidDataException($"{Prefix} the boss loot table must be a JSON object");
        var table = new Dictionary<int, BossLots>();
        foreach (var entry in doc.RootElement.EnumerateObject())
        {
            if (!int.TryParse(entry.Name, NumberStyles.None, CultureInfo.InvariantCulture, out int flag))
                throw new InvalidDataException($"{Prefix} boss loot key '{entry.Name}' is no defeat flag");
            if (entry.Value.ValueKind != JsonValueKind.Object)
                throw new InvalidDataException($"{Prefix} boss loot {flag} must be an object");
            int[]? lots = null;
            int? runeRow = null;
            foreach (var field in entry.Value.EnumerateObject())
            {
                switch (field.Name)
                {
                    case "lots":
                        if (field.Value.ValueKind != JsonValueKind.Array)
                            throw new InvalidDataException($"{Prefix} boss loot {flag}: 'lots' must be an array");
                        lots = field.Value.EnumerateArray().Select(e => Int(e, flag, "lots")).ToArray();
                        break;
                    case "rune_row":
                        runeRow = Int(field.Value, flag, "rune_row");
                        break;
                    default:
                        throw new InvalidDataException($"{Prefix} boss loot {flag}: unknown key '{field.Name}'");
                }
            }
            var lotsOf = new BossLots(
                lots ?? throw new InvalidDataException($"{Prefix} boss loot {flag} has no 'lots'"), runeRow);
            if (!table.TryAdd(flag, lotsOf))
                throw new InvalidDataException($"{Prefix} boss loot {flag} is listed twice");
        }
        return table;
    }

    private static int Int(JsonElement value, int flag, string key) =>
        value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out int n)
            ? n
            : throw new InvalidDataException($"{Prefix} boss loot {flag}: '{key}' holds a value that is no integer");
}
