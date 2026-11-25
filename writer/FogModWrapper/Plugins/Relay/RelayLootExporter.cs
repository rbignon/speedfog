using System.Globalization;
using System.Text.Json;
using FogModWrapper.Models;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Relay;

/// <summary>
/// The loot of each boss of a relay seed, what a teammate of the runner who
/// kills it receives: its runes (GameAreaParam <c>bonusSoul_single</c>, paid
/// by a SpEffect row cloned from the Golden Rune's) and the items of the
/// ItemLotParam_map rows its defeat awards, read from the final regulation
/// (after the item randomizer and UniqueItemNeutralizer) and written to
/// &lt;seed dir&gt;/relay_loot.json, which the generator merges into
/// graph.json's relay block.
/// </summary>
public static class RelayLootExporter
{
    /// <summary>SpEffectParam row every rune row is cloned from: Golden Rune
    /// [1], whose effect pays its <c>soul</c> once.</summary>
    private const int GoldenRuneSpEffect = 3269;

    private const int LotSlotCount = 8;

    /// <summary>The defeat flags of the graph's bosses whose loot is shared,
    /// the kills the racing server counts: every node with a defeat flag but
    /// the final boss (by type, and by
    /// <see cref="GraphData.FinishBossDefeatFlag"/>), less a flag two of
    /// those nodes carry (it cannot tell which arena was cleared).</summary>
    public static IReadOnlyCollection<int> BossFlags(GraphData graph) =>
        graph.Nodes.Values
            .Where(n => n.DefeatFlag is > 0 && n.Type != "final_boss")
            .Select(n => n.DefeatFlag!.Value)
            .Where(f => f != graph.FinishBossDefeatFlag)
            .GroupBy(f => f)
            .Where(g => g.Count() == 1)
            .Select(g => g.Key)
            .ToList();

    /// <summary>
    /// One entry per flag of <paramref name="bossFlags"/>, in ascending flag
    /// order: entry i is received under flag
    /// <see cref="SpeedFogIds.RelayLootFlagBase"/> + i and, when it pays
    /// runes, by SpEffect <see cref="SpeedFogIds.RelayRuneSpEffectBase"/> + i.
    /// Its runes are <c>bonusSoul_single</c> of the GameAreaParam row of the
    /// table's rune row, else of the flag. Its items come from the table's
    /// lots: each lot row and the rows at the following ids up to the first
    /// missing one (the game awards that chain), each row once. A lot without
    /// a row is skipped: the item randomizer rewrites a location's rows from
    /// the first one upward, so fewer items make a shorter chain. A row draws
    /// one of its slots by weight: it gives the item of its first slot with
    /// an item, a category and a drop weight above 0 (a row with several
    /// draws one of them in game; one with none gives nothing); a custom
    /// weapon gives the weapon of its <paramref name="customWeapons"/> row,
    /// then its ash of war when it has one. A row whose own flag or whose
    /// given slot's flag is in <paramref name="startRaisedFlags"/>, flags the
    /// seed raises at game start, is left out, item and flags: the game never
    /// awards it, and its flag being up says nothing about the boss.
    /// What the entry cannot carry, or leaves out, is told through
    /// <paramref name="report"/>, one line each: a flag the table does not
    /// know (runes only), lots none of which has a row (runes only), a
    /// missing rune row (no runes), a row drawing among several items, an
    /// item the give function cannot take (a custom weapon without a row
    /// among them), a row left out for a flag raised at start, and a pickup
    /// flag two entries share (it cannot tell which boss the game paid).
    /// An entry over the wire's limits (<see cref="RelayBossLoot.MaxItems"/>,
    /// <see cref="RelayBossLoot.MaxPickupFlags"/>) is an error.
    /// </summary>
    public static IReadOnlyList<LootEntry> Build(
        IReadOnlyCollection<int> bossFlags, IReadOnlyDictionary<int, BossLots> table,
        PARAM lots, PARAM gameArea, PARAM? customWeapons, IReadOnlySet<int> startRaisedFlags,
        Action<string> report)
    {
        var flags = bossFlags.Distinct().Order().ToList();
        int capacity = Math.Min(SpeedFogIds.RelayLootFlagCount, SpeedFogIds.RelayRuneSpEffectCount);
        if (flags.Count > capacity)
            throw new InvalidDataException(
                $"relay: {flags.Count} bosses to share, more than the {capacity} loot entries");

        var lotRows = RowsById(lots);
        var areaRows = RowsById(gameArea);
        var customRows = customWeapons == null ? new Dictionary<int, PARAM.Row>() : RowsById(customWeapons);
        var entries = new List<LootEntry>(flags.Count);
        for (int i = 0; i < flags.Count; i++)
        {
            int flag = flags[i];
            if (!table.TryGetValue(flag, out var bossLots))
                report($"boss {flag} is not in the boss loot table: its runes only");

            int runeRow = bossLots?.RuneRow ?? flag;
            int runes = 0;
            if (areaRows.TryGetValue(runeRow, out var area))
                runes = Convert.ToInt32(area["bonusSoul_single"].Value);
            else
                report($"boss {flag}: no GameAreaParam row {runeRow}, no runes");

            var items = new List<LootItem>();
            var pickupFlags = new List<int>();
            if (bossLots != null)
                ReadLots(flag, bossLots.Lots, lotRows, customRows, startRaisedFlags, items, pickupFlags, report);
            if (items.Count > RelayBossLoot.MaxItems)
                throw new InvalidDataException(
                    $"relay: boss {flag} gives {items.Count} items, more than the {RelayBossLoot.MaxItems} of an entry");
            if (pickupFlags.Count > RelayBossLoot.MaxPickupFlags)
                throw new InvalidDataException(
                    $"relay: boss {flag} has {pickupFlags.Count} pickup flags, "
                    + $"more than the {RelayBossLoot.MaxPickupFlags} of an entry");

            entries.Add(new LootEntry(
                flag, runes,
                runes > 0 ? SpeedFogIds.RelayRuneSpEffectBase + i : null,
                SpeedFogIds.RelayLootFlagBase + i,
                pickupFlags, items));
        }

        // A pickup flag in two entries cannot tell which boss the game paid.
        var holders = new Dictionary<int, int>();
        foreach (var entry in entries)
        {
            foreach (int pickup in entry.PickupFlags)
            {
                if (!holders.TryAdd(pickup, entry.Flag))
                    report($"pickup flag {pickup} is in the loot of both boss {holders[pickup]} "
                        + $"and boss {entry.Flag}: it cannot tell which of them the game paid");
            }
        }
        return entries;
    }

    private static void ReadLots(
        int flag, IReadOnlyList<int> lots, IReadOnlyDictionary<int, PARAM.Row> rows,
        IReadOnlyDictionary<int, PARAM.Row> customWeapons, IReadOnlySet<int> startRaisedFlags,
        List<LootItem> items, List<int> pickupFlags, Action<string> report)
    {
        void AddPickupFlag(int pickup)
        {
            if (pickup != 0 && !pickupFlags.Contains(pickup))
                pickupFlags.Add(pickup);
        }

        if (lots.Count > 0 && !lots.Any(rows.ContainsKey))
            report($"boss {flag}: none of its lots ({string.Join(", ", lots)}) has an "
                + "ItemLotParam_map row: its runes only");

        var read = new HashSet<int>();
        foreach (int lot in lots)
        {
            for (int id = lot; rows.TryGetValue(id, out var row); id++)
            {
                if (!read.Add(id))
                    continue;

                // The game draws one slot by its weight: a slot of weight 0
                // is never drawn.
                var slots = new List<int>();
                for (int slot = 1; slot <= LotSlotCount; slot++)
                {
                    if (Convert.ToInt32(row[$"lotItemId0{slot}"].Value) != 0
                        && Convert.ToInt32(row[$"lotItemCategory0{slot}"].Value) != 0
                        && Convert.ToInt32(row[$"lotItemBasePoint0{slot}"].Value) > 0)
                        slots.Add(slot);
                }
                int rowFlag = Convert.ToInt32(row["getItemFlagId"].Value);
                int slotFlag = slots.Count > 0 ? Convert.ToInt32(row[$"getItemFlagId0{slots[0]}"].Value) : 0;

                // A flag the seed raises at game start is up before the boss
                // dies: the game never awards the row, and the flag says
                // nothing about whether it paid the boss.
                int raised = startRaisedFlags.Contains(rowFlag) ? rowFlag
                    : startRaisedFlags.Contains(slotFlag) ? slotFlag
                    : 0;
                if (raised != 0)
                {
                    report($"boss {flag}: ItemLotParam_map[{id}] left out, its flag {raised} is raised "
                        + "at game start with a starting item, so the game never awards it");
                    continue;
                }

                AddPickupFlag(rowFlag);
                if (slots.Count == 0)
                    continue;
                int first = slots[0];
                if (slots.Count > 1)
                    report($"boss {flag}: ItemLotParam_map[{id}] draws among {slots.Count} items, "
                        + $"only the one of slot {first} is given");

                int category = Convert.ToInt32(row[$"lotItemCategory0{first}"].Value);
                int itemId = Convert.ToInt32(row[$"lotItemId0{first}"].Value);
                (uint Id, int? Gem)? encoded;
                if (category == RelayBossLoot.LotCustomWeapon)
                {
                    if (!customWeapons.TryGetValue(itemId, out var custom))
                    {
                        report($"boss {flag}: ItemLotParam_map[{id}] slot {first}: custom weapon {itemId} "
                            + "has no EquipParamCustomWeapon row, skipped");
                        continue;
                    }
                    encoded = RelayBossLoot.EncodeCustomWeapon(
                        Convert.ToInt32(custom["baseWepId"].Value), Convert.ToInt32(custom["gemId"].Value));
                }
                else
                {
                    encoded = RelayBossLoot.EncodeItem(category, itemId) is uint one ? (one, null) : null;
                }
                if (encoded == null)
                {
                    report($"boss {flag}: ItemLotParam_map[{id}] slot {first}: item {itemId} "
                        + $"of category {category} cannot be given, skipped");
                    continue;
                }
                int qty = Math.Max(1, Convert.ToInt32(row[$"lotItemNum0{first}"].Value));
                items.Add(new LootItem(encoded.Value.Id, qty, encoded.Value.Gem));
                AddPickupFlag(slotFlag);
            }
        }
    }

    private static Dictionary<int, PARAM.Row> RowsById(PARAM param)
    {
        var rows = new Dictionary<int, PARAM.Row>();
        foreach (var row in param.Rows)
            rows.TryAdd(row.ID, row);
        return rows;
    }

    /// <summary>One SpEffectParam row per entry that pays runes, at its
    /// <see cref="LootEntry.RuneSpEffect"/>: the Golden Rune's row with
    /// <c>soul</c> set to the entry's runes. An id already present is an
    /// error, not a row to overwrite.</summary>
    public static void AddRuneRows(PARAM spEffect, IReadOnlyList<LootEntry> entries)
    {
        foreach (var entry in entries)
        {
            if (entry.RuneSpEffect is not int id)
                continue;
            if (spEffect[id] != null)
                throw new InvalidDataException($"relay: SpEffectParam row {id} already exists");
            var row = GameEditor.AddRow(spEffect, id, GoldenRuneSpEffect);
            row["soul"].Value = entry.Runes;
        }
    }

    /// <summary>Writes the entries as one JSON object keyed by flag (decimal
    /// string), each value holding <c>runes</c>, <c>rune_speffect</c> (null
    /// when none), <c>received_flag</c>, <c>pickup_flags</c> and
    /// <c>items</c> (<c>id</c>, <c>qty</c>, and <c>gem</c> on a weapon with an
    /// ash of war only).</summary>
    public static void Write(string path, IReadOnlyList<LootEntry> entries)
    {
        using var stream = File.Create(path);
        using var json = new Utf8JsonWriter(stream, new JsonWriterOptions { Indented = true });
        json.WriteStartObject();
        foreach (var entry in entries)
        {
            json.WriteStartObject(entry.Flag.ToString(CultureInfo.InvariantCulture));
            json.WriteNumber("runes", entry.Runes);
            if (entry.RuneSpEffect is int sp)
                json.WriteNumber("rune_speffect", sp);
            else
                json.WriteNull("rune_speffect");
            json.WriteNumber("received_flag", entry.ReceivedFlag);
            json.WriteStartArray("pickup_flags");
            foreach (int pickup in entry.PickupFlags)
                json.WriteNumberValue(pickup);
            json.WriteEndArray();
            json.WriteStartArray("items");
            foreach (var item in entry.Items)
            {
                json.WriteStartObject();
                json.WriteNumber("id", item.Id);
                json.WriteNumber("qty", item.Qty);
                if (item.Gem is int gem)
                    json.WriteNumber("gem", gem);
                json.WriteEndObject();
            }
            json.WriteEndArray();
            json.WriteEndObject();
        }
        json.WriteEndObject();
    }
}
