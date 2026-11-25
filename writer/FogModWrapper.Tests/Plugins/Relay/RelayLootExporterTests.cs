using System.Text.Json;
using FogModWrapper.Models;
using FogModWrapper.Plugins.Relay;
using SoulsFormats;
using Xunit;
using static FogModWrapper.Tests.ParamTestHelper;

namespace FogModWrapper.Tests.Plugins.Relay;

public class RelayLootExporterTests
{
    private const int Sanctuary = 11050850;

    /// <summary>An ItemLotParam_map holding one slot per tuple: the slot's
    /// category, item id and count, and the row's getItemFlagId. Each slot
    /// gets the drop weight of a vanilla single-item row (1000). Tuples
    /// naming the same row fill several slots of it.</summary>
    private static PARAM Lots(params (int row, int slot, int cat, int id, int num, uint flag)[] slots)
    {
        var param = BuildParamFromDef("ItemLotParam", slots[0].row, "ItemLotParam_map");
        foreach (var (rowId, slot, cat, id, num, flag) in slots)
        {
            var row = param[rowId] ?? AddRowFromTemplate(param, rowId);
            row[$"lotItemCategory0{slot}"].Value = cat;
            row[$"lotItemId0{slot}"].Value = id;
            row[$"lotItemNum0{slot}"].Value = (byte)num;
            row[$"lotItemBasePoint0{slot}"].Value = (ushort)1000;
            row["getItemFlagId"].Value = flag;
        }
        return param;
    }

    /// <summary>A GameAreaParam with one row per tuple, its
    /// bonusSoul_single set to the runes.</summary>
    private static PARAM Area(params (int row, int runes)[] rows)
    {
        var param = BuildParamFromDef("GameAreaParam", rows[0].row);
        foreach (var (rowId, runes) in rows)
            (param[rowId] ?? AddRowFromTemplate(param, rowId))["bonusSoul_single"].Value = (uint)runes;
        return param;
    }

    /// <summary>An EquipParamCustomWeapon with one row per tuple.</summary>
    private static PARAM CustomWeapons(params (int row, int baseWep, int gem)[] rows)
    {
        var param = BuildParamFromDef("EquipParamCustomWeapon", rows[0].row);
        foreach (var (rowId, baseWep, gem) in rows)
        {
            var row = param[rowId] ?? AddRowFromTemplate(param, rowId);
            row["baseWepId"].Value = baseWep;
            row["gemId"].Value = gem;
        }
        return param;
    }

    private static Dictionary<int, BossLots> Table(params (int flag, int[] lots)[] entries) =>
        entries.ToDictionary(e => e.flag, e => new BossLots(e.lots, null));

    /// <summary><see cref="RelayLootExporter.Build"/>, without custom
    /// weapons nor flags raised at game start unless a test needs
    /// them.</summary>
    private static IReadOnlyList<LootEntry> Build(
        IReadOnlyCollection<int> flags, IReadOnlyDictionary<int, BossLots> table, PARAM lots, PARAM area,
        Action<string> report, PARAM? customWeapons = null, IReadOnlySet<int>? startRaised = null) =>
        RelayLootExporter.Build(
            flags, table, lots, area, customWeapons, startRaised ?? new HashSet<int>(), report);

    /// <summary>One boss whose lot 10000 chains <paramref name="rows"/> rows,
    /// each giving a goods, with a pickup flag of its own or one shared by
    /// all.</summary>
    private static IReadOnlyList<LootEntry> BuildChain(int rows, bool flagPerRow) =>
        Build(new[] { Sanctuary }, Table((Sanctuary, new[] { 10000 })),
            Lots(Enumerable.Range(0, rows)
                .Select(i => (10000 + i, 1, 1, 2919, 1, (uint)(flagPerRow ? 600000 + i : 600000)))
                .ToArray()),
            Area((Sanctuary, 13000)), _ => { });

    [Fact]
    public void Build_ReadsRunesItemsAndPickupFlagsOfABoss()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10061, 1, cat: 1, id: 2011020, num: 1, flag: 65420));
        var area = Area((Sanctuary, 13000));
        var table = new Dictionary<int, BossLots> { [Sanctuary] = new(new[] { 10060 }, null) };
        var warnings = new List<string>();
        var entry = Assert.Single(Build(new[] { Sanctuary }, table, lots, area, warnings.Add));
        Assert.Equal(Sanctuary, entry.Flag);
        Assert.Equal(13000, entry.Runes);
        Assert.Equal(SpeedFogIds.RelayRuneSpEffectBase, entry.RuneSpEffect);
        Assert.Equal(SpeedFogIds.RelayLootFlagBase, entry.ReceivedFlag);
        Assert.Equal(new[] { 65420, 510060 }, entry.PickupFlags.OrderBy(f => f));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_NumbersEntriesInAscendingFlagOrder()
    {
        // The middle boss pays no runes: it gets no SpEffect, and the next
        // entry keeps the id of its own index.
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 0));
        var area = Area((31090800, 2000), (Sanctuary, 13000), (21000850, 0));
        var table = Table((31090800, new int[0]), (Sanctuary, new int[0]), (21000850, new int[0]));
        var warnings = new List<string>();
        var entries = Build(new[] { 31090800, Sanctuary, 21000850 }, table, lots, area, warnings.Add);
        Assert.Equal(new[] { Sanctuary, 21000850, 31090800 }, entries.Select(e => e.Flag));
        Assert.Equal(
            new[] { SpeedFogIds.RelayLootFlagBase, SpeedFogIds.RelayLootFlagBase + 1, SpeedFogIds.RelayLootFlagBase + 2 },
            entries.Select(e => e.ReceivedFlag));
        Assert.Equal(
            new int?[] { SpeedFogIds.RelayRuneSpEffectBase, null, SpeedFogIds.RelayRuneSpEffectBase + 2 },
            entries.Select(e => e.RuneSpEffect));
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_StopsAChainAtTheFirstMissingRow()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 0),
                        (10061, 1, cat: 4, id: 8160, num: 1, flag: 0),
                        (10063, 1, cat: 1, id: 2011020, num: 1, flag: 0));
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, area, warnings.Add));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x20000000u | 8160, 1) }, entry.Items);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ReadsARowListedAndChainedOnce()
    {
        // The table lists every row of a chain: 10061 is both listed and
        // reached from 10060.
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10061, 1, cat: 1, id: 2011020, num: 1, flag: 65420));
        var area = Area((Sanctuary, 13000));
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060, 10061 })), lots, area, _ => { }));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Equal(2, entry.PickupFlags.Count);
    }

    [Fact]
    public void Build_AListedLotWithoutARowIsSkippedWithoutAWarning()
    {
        // The item randomizer rewrites a location's rows from the first one
        // upward, so a location given fewer items has a shorter chain.
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060));
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060, 10061, 10062 })), lots, area, warnings.Add));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1) }, entry.Items);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ABossWhoseListedLotsAllLackARowKeepsItsRunesAndWarns()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10070, 10080 })), lots, Area((Sanctuary, 13000)),
            warnings.Add));
        Assert.Equal(13000, entry.Runes);
        Assert.Empty(entry.Items);
        Assert.Empty(entry.PickupFlags);
        var warning = Assert.Single(warnings);
        Assert.Contains(Sanctuary.ToString(), warning);
        Assert.Contains("10070", warning);
    }

    [Fact]
    public void Build_TwoBossesListingTheSameLotBothGiveItAndThePickupFlagIsReported()
    {
        // Margit and Morgott share a lot; they are never in the same run,
        // but each entry is built from its own list. Should they meet, the
        // shared pickup flag could not tell which of them the game paid.
        var lots = Lots((10000, 1, cat: 1, id: 8105, num: 1, flag: 60500),
                        (10040, 1, cat: 4, id: 1001, num: 1, flag: 0));
        var area = Area((10000850, 1200), (11000800, 12000));
        var table = Table((10000850, new[] { 10000 }), (11000800, new[] { 10000, 10040 }));
        var warnings = new List<string>();
        var entries = Build(new[] { 10000850, 11000800 }, table, lots, area, warnings.Add);
        Assert.Equal(new[] { new LootItem(0x40000000u | 8105, 1) }, entries[0].Items);
        Assert.Equal(new[] { new LootItem(0x40000000u | 8105, 1), new LootItem(0x20000000u | 1001, 1) }, entries[1].Items);
        Assert.Equal(new[] { 60500 }, entries[0].PickupFlags);
        Assert.Equal(new[] { 60500 }, entries[1].PickupFlags);
        var warning = Assert.Single(warnings);
        Assert.Contains("60500", warning);
        Assert.Contains("10000850", warning);
        Assert.Contains("11000800", warning);
    }

    [Fact]
    public void Build_PickupFlagsOfDistinctBossesAreNotReported()
    {
        var lots = Lots((10000, 1, cat: 1, id: 8105, num: 1, flag: 60500),
                        (10040, 1, cat: 4, id: 1001, num: 1, flag: 60510));
        var area = Area((10000850, 1200), (11000800, 12000));
        var table = Table((10000850, new[] { 10000 }), (11000800, new[] { 10040 }));
        var warnings = new List<string>();
        Build(new[] { 10000850, 11000800 }, table, lots, area, warnings.Add);
        Assert.Empty(warnings);
    }

    /// <summary>A boss whose lot 10060 chains three rows: an accessory, a
    /// Rune Arc (the swap of a whetblade granted at start) under the row
    /// flag <paramref name="rowFlag"/> and the slot flag
    /// <paramref name="slotFlag"/>, and a goods.</summary>
    private static PARAM LotsWithASwappedWhetblade(uint rowFlag, uint slotFlag)
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10061, 1, cat: 1, id: 190, num: 1, flag: rowFlag),
                        (10062, 1, cat: 1, id: 2011020, num: 1, flag: 65420));
        lots[10061]!["getItemFlagId01"].Value = slotFlag;
        return lots;
    }

    [Theory]
    [InlineData(65610u, 0u)]      // the row's flag
    [InlineData(0u, 65610u)]      // the flag of the slot it gives
    public void Build_ARowCarryingAFlagRaisedAtStartIsLeftOut(uint rowFlag, uint slotFlag)
    {
        // The seed raises 65610 at start with the Iron Whetblade: the game
        // never awards the row, and its flag being up proves nothing.
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), LotsWithASwappedWhetblade(rowFlag, slotFlag),
            Area((Sanctuary, 13000)), warnings.Add, startRaised: new HashSet<int> { 65610, 60110 }));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Equal(new[] { 65420, 510060 }, entry.PickupFlags.OrderBy(f => f));
        var line = Assert.Single(warnings);
        Assert.Contains(Sanctuary.ToString(), line);
        Assert.Contains("10061", line);
        Assert.Contains("65610", line);
    }

    [Fact]
    public void Build_ARowWhoseFlagIsNotRaisedAtStartIsKept()
    {
        // Another whetblade's flag is raised at start: this row's is not.
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), LotsWithASwappedWhetblade(65610u, 0u),
            Area((Sanctuary, 13000)), warnings.Add, startRaised: new HashSet<int> { 65640 }));
        Assert.Equal(3, entry.Items.Count);
        Assert.Equal(new[] { 65420, 65610, 510060 }, entry.PickupFlags.OrderBy(f => f));
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ARowThatDrawsAmongSeveralItemsGivesItsFirstAndWarns()
    {
        // Slot 1 is empty: the first item is the one of slot 2. The flag of
        // a slot that is not exported is no pickup flag.
        var lots = Lots((10060, 2, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10060, 5, cat: 1, id: 2011020, num: 3, flag: 510060));
        lots[10060]!["getItemFlagId02"].Value = 510062u;
        lots[10060]!["getItemFlagId05"].Value = 510065u;
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, area, warnings.Add));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1) }, entry.Items);
        Assert.Equal(new[] { 510060, 510062 }, entry.PickupFlags.OrderBy(f => f));
        Assert.Contains("10060", Assert.Single(warnings));
    }

    [Fact]
    public void Build_ASlotOfWeightZeroIsNeverDrawn()
    {
        // Slot 1 has an item but a weight of 0: the row always gives slot
        // 2's item, without a warning, and slot 1's flag is no pickup flag.
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10060, 2, cat: 1, id: 2011020, num: 3, flag: 510060));
        lots[10060]!["lotItemBasePoint01"].Value = (ushort)0;
        lots[10060]!["getItemFlagId01"].Value = 510061u;
        lots[10060]!["getItemFlagId02"].Value = 510062u;
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, Area((Sanctuary, 13000)), warnings.Add));
        Assert.Equal(new[] { new LootItem(0x40000000u | 2011020, 3) }, entry.Items);
        Assert.Equal(new[] { 510060, 510062 }, entry.PickupFlags.OrderBy(f => f));
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ARowWhoseSlotsAllWeighZeroGivesNothing()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
                        (10061, 1, cat: 1, id: 2011020, num: 1, flag: 65420));
        lots[10060]!["lotItemBasePoint01"].Value = (ushort)0;
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, Area((Sanctuary, 13000)), warnings.Add));
        Assert.Equal(new[] { new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ACountOfZeroGivesOneItem()
    {
        var lots = Lots((10060, 1, cat: 1, id: 2011020, num: 0, flag: 0),
                        (10061, 1, cat: 1, id: 2919, num: 5, flag: 0));
        var area = Area((Sanctuary, 13000));
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, area, _ => { }));
        Assert.Equal(new[] { 1, 5 }, entry.Items.Select(i => i.Qty));
    }

    /// <summary>A boss whose chain gives an accessory, the custom weapon
    /// 4407062 (two of it), then a goods.</summary>
    private static PARAM LotsWithACustomWeapon() =>
        Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060),
             (10061, 1, cat: 6, id: 4407062, num: 2, flag: 0),
             (10062, 1, cat: 1, id: 2011020, num: 1, flag: 65420));

    [Fact]
    public void Build_ACustomWeaponGivesOneItemCarryingItsAshOfWar()
    {
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), LotsWithACustomWeapon(),
            Area((Sanctuary, 13000)), warnings.Add, CustomWeapons((4407062, 4070000, 10300))));
        Assert.Equal(new[]
        {
            new LootItem(0x20000000u | 4012, 1),
            new LootItem(4070000u, 2, 10300),
            new LootItem(0x40000000u | 2011020, 1),
        }, entry.Items);
        Assert.Empty(warnings);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-1)]
    public void Build_ACustomWeaponWithoutAnAshOfWarGivesItsWeaponAlone(int gem)
    {
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), LotsWithACustomWeapon(),
            Area((Sanctuary, 13000)), warnings.Add, CustomWeapons((4407062, 4070000, gem))));
        Assert.Equal(new[]
        {
            new LootItem(0x20000000u | 4012, 1),
            new LootItem(4070000u, 2),
            new LootItem(0x40000000u | 2011020, 1),
        }, entry.Items);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ACustomWeaponCountsOneItemAgainstTheWireLimit()
    {
        BossLotsOfCustomWeapons(RelayBossLoot.MaxItems, out var entry);
        Assert.Equal(RelayBossLoot.MaxItems, entry.Items.Count);
        Assert.All(entry.Items, i => Assert.Equal(10300, i.Gem));
        Assert.Throws<InvalidDataException>(() => BossLotsOfCustomWeapons(RelayBossLoot.MaxItems + 1, out _));
    }

    private static void BossLotsOfCustomWeapons(int count, out LootEntry entry)
    {
        var lots = Lots(Enumerable.Range(0, count).Select(i => (10000 + i, 1, 6, 4400000 + i, 1, (uint)600000)).ToArray());
        var weapons = CustomWeapons(Enumerable.Range(0, count).Select(i => (4400000 + i, 4070000, 10300)).ToArray());
        entry = Assert.Single(Build(new[] { Sanctuary }, Table((Sanctuary, new[] { 10000 })), lots,
            Area((Sanctuary, 13000)), _ => { }, weapons));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void Build_ACustomWeaponWithoutARowIsSkippedWithAWarningAndTheRestKept(bool withParam)
    {
        // The param holds another custom weapon, or is unavailable.
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), LotsWithACustomWeapon(),
            Area((Sanctuary, 13000)), warnings.Add,
            withParam ? CustomWeapons((4409058, 4090000, 10300)) : null));
        Assert.Equal(new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Contains("10061", Assert.Single(warnings));
    }

    [Fact]
    public void Build_AnUnknownCategoryIsSkippedWithAWarningAndTheRestKept()
    {
        var lots = Lots((10060, 1, cat: 7, id: 4012, num: 1, flag: 510060),
                        (10061, 1, cat: 1, id: 2011020, num: 1, flag: 65420));
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, area, warnings.Add));
        Assert.Equal(new[] { new LootItem(0x40000000u | 2011020, 1) }, entry.Items);
        Assert.Contains("10060", Assert.Single(warnings));
    }

    [Fact]
    public void Build_AnEntryOfMoreItemsThanTheWireCarriesThrows()
    {
        Assert.Equal(RelayBossLoot.MaxItems, Assert.Single(BuildChain(RelayBossLoot.MaxItems, flagPerRow: false)).Items.Count);
        var ex = Assert.Throws<InvalidDataException>(() => BuildChain(RelayBossLoot.MaxItems + 1, flagPerRow: false));
        Assert.Contains(Sanctuary.ToString(), ex.Message);
        Assert.Contains(RelayBossLoot.MaxItems.ToString(), ex.Message);
    }

    [Fact]
    public void Build_AnEntryOfMorePickupFlagsThanTheWireCarriesThrows()
    {
        Assert.Equal(RelayBossLoot.MaxPickupFlags,
            Assert.Single(BuildChain(RelayBossLoot.MaxPickupFlags, flagPerRow: true)).PickupFlags.Count);
        var ex = Assert.Throws<InvalidDataException>(() => BuildChain(RelayBossLoot.MaxPickupFlags + 1, flagPerRow: true));
        Assert.Contains(Sanctuary.ToString(), ex.Message);
        Assert.Contains(RelayBossLoot.MaxPickupFlags.ToString(), ex.Message);
    }

    [Theory]
    [InlineData(1, 2011020, 0x40000000u | 2011020)]   // goods
    [InlineData(2, 9000000, 9000000u)]                  // weapon
    [InlineData(3, 1930000, 0x10000000u | 1930000)]   // protector
    [InlineData(4, 4012, 0x20000000u | 4012)]         // accessory
    [InlineData(5, 10000, 0x80000000u | 10000)]       // gem
    public void EncodeItem_PutsTheCategoryInTheTopNibble(int category, int id, uint expected)
    {
        Assert.Equal(expected, RelayBossLoot.EncodeItem(category, id));
    }

    [Theory]
    [InlineData(6, 1000000)]        // custom weapon: read from its param row
    [InlineData(0, 4012)]
    [InlineData(7, 4012)]
    [InlineData(2, -1)]
    [InlineData(2, 0x10000000)]     // would spill into the category nibble
    public void EncodeItem_RefusesWhatTheIdCannotCarry(int category, int id)
    {
        Assert.Null(RelayBossLoot.EncodeItem(category, id));
    }

    [Fact]
    public void Build_ABossWithoutARuneRowHasNoSpEffectAndWarns()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 0));
        var area = Area((21000850, 50000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots, area, warnings.Add));
        Assert.Equal(0, entry.Runes);
        Assert.Null(entry.RuneSpEffect);
        Assert.Single(entry.Items);
        Assert.Contains(Sanctuary.ToString(), Assert.Single(warnings));
    }

    [Fact]
    public void Build_ARuneRowOverrideIsRead()
    {
        // Radahn's defeat flag has a GameAreaParam row of the wrong area
        // here, to tell which one is read.
        const int radahn = 1252380800;
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 0));
        var area = Area((radahn, 1), (1052380800, 70000));
        var table = new Dictionary<int, BossLots> { [radahn] = new(new int[0], 1052380800) };
        var warnings = new List<string>();
        var entry = Assert.Single(Build(new[] { radahn }, table, lots, area, warnings.Add));
        Assert.Equal(70000, entry.Runes);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_ABossAbsentFromTheTableKeepsItsRunesAndWarns()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060));
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((21000850, new[] { 10060 })), lots, area, warnings.Add));
        Assert.Equal(13000, entry.Runes);
        Assert.Equal(SpeedFogIds.RelayRuneSpEffectBase, entry.RuneSpEffect);
        Assert.Empty(entry.Items);
        Assert.Empty(entry.PickupFlags);
        Assert.Contains(Sanctuary.ToString(), Assert.Single(warnings));
    }

    [Fact]
    public void Build_ABossWhoseTableEntryHasNoLotsGivesItsRunesWithoutAWarning()
    {
        // The table lists the bosses whose defeat awards no lot with an
        // empty list: it knows them, nothing to warn about.
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 510060));
        var area = Area((Sanctuary, 13000));
        var warnings = new List<string>();
        var entry = Assert.Single(Build(
            new[] { Sanctuary }, Table((Sanctuary, new int[0])), lots, area, warnings.Add));
        Assert.Equal(13000, entry.Runes);
        Assert.Equal(SpeedFogIds.RelayRuneSpEffectBase, entry.RuneSpEffect);
        Assert.Empty(entry.Items);
        Assert.Empty(entry.PickupFlags);
        Assert.Empty(warnings);
    }

    [Fact]
    public void Build_MoreBossesThanLootFlagsThrows()
    {
        var lots = Lots((10060, 1, cat: 4, id: 4012, num: 1, flag: 0));
        var area = Area((1, 0));
        var table = new Dictionary<int, BossLots>();
        var full = Enumerable.Range(1, SpeedFogIds.RelayLootFlagCount).ToArray();
        Assert.Equal(full.Length, Build(full, table, lots, area, _ => { }).Count);
        var over = Enumerable.Range(1, SpeedFogIds.RelayLootFlagCount + 1).ToArray();
        var ex = Assert.Throws<InvalidDataException>(() => Build(over, table, lots, area, _ => { }));
        Assert.Contains($" {over.Length} bosses", ex.Message);
        Assert.Contains($" {full.Length} loot entries", ex.Message);
    }

    [Fact]
    public void BossFlags_SkipsTheFinalBossAndAFlagTwoNodesCarry()
    {
        // The racing server cannot tell which of two arenas sharing a flag
        // was cleared, so it never counts that flag as a boss kill.
        var graph = new GraphData
        {
            FinishBossDefeatFlag = 11000850,
            Nodes = new Dictionary<string, GraphNode>
            {
                ["leyndell2_sanctuary_1ffc"] = new() { Type = "major_boss", DefeatFlag = Sanctuary },
                ["stormveil_godrick_3e1a"] = new() { Type = "major_boss", DefeatFlag = 10000800 },
                ["shadowkeep_boss_77e7"] = new() { Type = "major_boss", DefeatFlag = 21000850 },
                ["shadowkeep_boss_copy"] = new() { Type = "boss_arena", DefeatFlag = 21000850 },
                ["enirilim_radahn_e1df"] = new() { Type = "final_boss", DefeatFlag = 20010800 },
                ["leyndell_sanctuary_d3e5"] = new() { Type = "major_boss", DefeatFlag = 11000850 },
                ["stormveil"] = new() { Type = "legacy_dungeon" },
                ["limgrave_tunnels"] = new() { Type = "mini_dungeon", DefeatFlag = 0 },
            },
        };
        Assert.Equal(new[] { 10000800, Sanctuary }, RelayLootExporter.BossFlags(graph).OrderBy(f => f));
    }

    private static LootEntry Entry(int flag, int runes, int? runeSpEffect, int received,
        int[]? pickups = null, LootItem[]? items = null) =>
        new(flag, runes, runeSpEffect, received, pickups ?? new int[0], items ?? new LootItem[0]);

    [Fact]
    public void AddRuneRows_ClonesTheGoldenRuneWithTheBossRunes()
    {
        // Row 10600 stands for any other row: the clone must come from 3269.
        var sp = BuildParamFromDef("SpEffect", 10600, "SpEffectParam");
        sp[10600]!["effectEndurance"].Value = 30f;
        AddRowFromTemplate(sp, 3269)["effectEndurance"].Value = 0.1f;
        int before = sp.Rows.Count;
        RelayLootExporter.AddRuneRows(sp, new[]
        {
            Entry(Sanctuary, 13000, SpeedFogIds.RelayRuneSpEffectBase, SpeedFogIds.RelayLootFlagBase),
            Entry(21000850, 0, null, SpeedFogIds.RelayLootFlagBase + 1),
        });
        var row = sp[SpeedFogIds.RelayRuneSpEffectBase]!;
        Assert.Equal(13000, row["soul"].Value);
        Assert.Equal(0.1f, row["effectEndurance"].Value);
        Assert.Equal(before + 1, sp.Rows.Count);
    }

    [Fact]
    public void AddRuneRows_AnIdAlreadyPresentThrows()
    {
        var sp = BuildParamFromDef("SpEffect", 3269, "SpEffectParam");
        AddRowFromTemplate(sp, SpeedFogIds.RelayRuneSpEffectBase);
        var ex = Assert.Throws<InvalidDataException>(() => RelayLootExporter.AddRuneRows(sp, new[]
        {
            Entry(Sanctuary, 13000, SpeedFogIds.RelayRuneSpEffectBase, SpeedFogIds.RelayLootFlagBase),
        }));
        Assert.Contains(SpeedFogIds.RelayRuneSpEffectBase.ToString(), ex.Message);
    }

    [Fact]
    public void Write_ProducesTheLootObjectOfTheGraph()
    {
        using var dir = new TempDir();
        var path = Path.Combine(dir.Path, "relay_loot.json");
        RelayLootExporter.Write(path, new[]
        {
            Entry(Sanctuary, 13000, SpeedFogIds.RelayRuneSpEffectBase, SpeedFogIds.RelayLootFlagBase,
                new[] { 510060, 65420 },
                new[] { new LootItem(0x20000000u | 4012, 1), new LootItem(0x80000000u | 10000, 2) }),
            Entry(21000850, 0, null, SpeedFogIds.RelayLootFlagBase + 1),
        });

        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        Assert.Equal(new[] { "11050850", "21000850" }, root.EnumerateObject().Select(p => p.Name));

        var entry = root.GetProperty("11050850");
        Assert.Equal(
            new[] { "items", "pickup_flags", "received_flag", "rune_speffect", "runes" },
            entry.EnumerateObject().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal));
        Assert.Equal(13000, entry.GetProperty("runes").GetInt32());
        Assert.Equal(SpeedFogIds.RelayRuneSpEffectBase, entry.GetProperty("rune_speffect").GetInt32());
        Assert.Equal(SpeedFogIds.RelayLootFlagBase, entry.GetProperty("received_flag").GetInt32());
        Assert.Equal(new[] { 510060, 65420 }, entry.GetProperty("pickup_flags").EnumerateArray().Select(e => e.GetInt32()));
        var items = entry.GetProperty("items").EnumerateArray().ToArray();
        Assert.Equal(2, items.Length);
        Assert.Equal(new[] { "id", "qty" }, items[1].EnumerateObject().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal));
        Assert.Equal(0x20000000u | 4012, items[0].GetProperty("id").GetUInt32());
        Assert.Equal(0x80000000u | 10000, items[1].GetProperty("id").GetUInt32());
        Assert.Equal(2, items[1].GetProperty("qty").GetInt32());

        Assert.Equal(JsonValueKind.Null, root.GetProperty("21000850").GetProperty("rune_speffect").ValueKind);
    }

    [Fact]
    public void Write_GivesTheGemKeyOnACustomWeaponOnly()
    {
        using var dir = new TempDir();
        var path = Path.Combine(dir.Path, "relay_loot.json");
        var lots = Lots((10060, 1, cat: 6, id: 4407062, num: 1, flag: 0),
                        (10061, 1, cat: 2, id: 9000000, num: 1, flag: 0),
                        (10062, 1, cat: 5, id: 10000, num: 1, flag: 0));
        var entries = Build(new[] { Sanctuary }, Table((Sanctuary, new[] { 10060 })), lots,
            Area((Sanctuary, 13000)), _ => { }, CustomWeapons((4407062, 4070000, 10300)));
        RelayLootExporter.Write(path, entries);

        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var items = doc.RootElement.GetProperty(Sanctuary.ToString()).GetProperty("items").EnumerateArray().ToArray();
        Assert.Equal(3, items.Length);
        Assert.Equal(new[] { "gem", "id", "qty" }, items[0].EnumerateObject().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal));
        Assert.Equal(4070000u, items[0].GetProperty("id").GetUInt32());
        Assert.Equal(10300, items[0].GetProperty("gem").GetInt32());
        Assert.Equal(new[] { "id", "qty" }, items[1].EnumerateObject().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal));
        Assert.Equal(new[] { "id", "qty" }, items[2].EnumerateObject().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal));
        Assert.Equal(0x80000000u | 10000, items[2].GetProperty("id").GetUInt32());
    }

    [Fact]
    public void Table_ReadsLotsAndTheRuneRowOverride()
    {
        var table = RelayBossLootTable.Parse("""
            {
              "11050850": { "lots": [10060, 10061] },
              "1252380800": { "lots": [], "rune_row": 1052380800 }
            }
            """);
        Assert.Equal(new[] { 10060, 10061 }, table[Sanctuary].Lots);
        Assert.Null(table[Sanctuary].RuneRow);
        Assert.Empty(table[1252380800].Lots);
        Assert.Equal(1052380800, table[1252380800].RuneRow);
    }

    [Theory]
    [InlineData("""{ "boss": { "lots": [] } }""")]
    [InlineData("""{ "11050850": { } }""")]
    [InlineData("""{ "11050850": { "lots": ["10060"] } }""")]
    [InlineData("""{ "11050850": { "lots": [], "rune": 1 } }""")]
    [InlineData("""{ "11050850": { "lots": [] }, "11050850": { "lots": [10060] } }""")]
    [InlineData("""[]""")]
    public void Table_RejectsAMalformedEntry(string json)
    {
        Assert.Throws<InvalidDataException>(() => RelayBossLootTable.Parse(json));
    }

    [Fact]
    public void Table_TheShippedTableLoads()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null && !File.Exists(Path.Combine(dir.FullName, "data", "plugins", "relay_boss_loot.json")))
            dir = dir.Parent;
        Assert.NotNull(dir);
        Assert.NotEmpty(RelayBossLootTable.Load(Path.Combine(dir!.FullName, "data", "plugins", "relay_boss_loot.json")));
    }
}
