using FogModWrapper.Plugins.Halloween;
using FogModWrapper.Plugins.RaceItems;
using SoulsFormats;
using Xunit;
using static FogModWrapper.Tests.ParamTestHelper;

namespace FogModWrapper.Tests.Plugins.RaceItems;

public class RaceItemsRegulationInjectorTests
{
    private static string ShippedCatalogPath()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "data", "plugins", "race_items.toml");
            if (File.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }
        throw new FileNotFoundException("data/plugins/race_items.toml not found above " + AppContext.BaseDirectory);
    }

    // The vanilla rows the impacts clone. The one-tear Ruptured Crystal Tear
    // explosion: the SpEffect that fires it, its BehaviorParam_PC row and its
    // Bullet row, which applies 511085 (300 HP) to its shooter. The tear's hit
    // on its own drinker: the SpEffect 511086 (the 300 HP, fired by 511085's
    // cycle), its behavior, its unseen bullet and its attack, which hits only
    // its shooter, launching them (dmgLevel 9).
    private const int TearExplosionSpEffect = 511081;
    private const int TearExplosionBehavior = 2201;
    private const int TearExplosionBullet = 11101600;
    private const int TearShooterSpEffect = 511085;
    private const int TearSelfHitSpEffect = 511086;
    private const int TearSelfHitBehavior = 2203;
    private const int TearSelfHitBullet = 11101790;
    private const int TearSelfHitAttack = 11101701;

    /// <summary>The SpEffect templates the shipped catalog clones from.</summary>
    private static PARAM SpEffectTemplates()
    {
        var sp = BuildParamFromDef("SpEffect", 10600);
        AddRowFromTemplate(sp, 3269);
        AddRowFromTemplate(sp, 3370);
        var tear = AddRowFromTemplate(sp, TearExplosionSpEffect);
        tear["behaviorId"].Value = TearExplosionBehavior;
        tear["vfxId"].Value = 5807;
        var selfHit = AddRowFromTemplate(sp, TearSelfHitSpEffect);
        selfHit["behaviorId"].Value = TearSelfHitBehavior;
        selfHit["changeHpPoint"].Value = 300;
        return sp;
    }

    /// <summary>The tear's BehaviorParam_PC, Bullet and AtkParam_Pc rows, with
    /// the vanilla cells the clones keep or must override.</summary>
    private static (PARAM behavior, PARAM bullet, PARAM attack) ImpactSources()
    {
        var behavior = BuildParamFromDef("BehaviorParam", TearExplosionBehavior, "BehaviorParam_PC");
        behavior[TearExplosionBehavior]!["refType"].Value = (byte)1;
        behavior[TearExplosionBehavior]!["refId"].Value = TearExplosionBullet;
        var selfHitBehavior = AddRowFromTemplate(behavior, TearSelfHitBehavior);
        selfHitBehavior["refType"].Value = (byte)1;
        selfHitBehavior["refId"].Value = TearSelfHitBullet;

        var bullet = BuildParamFromDef("BulletParam", TearExplosionBullet, "Bullet");
        bullet[TearExplosionBullet]!["atkId_Bullet"].Value = TearExplosionBullet;
        bullet[TearExplosionBullet]!["spEffectIDForShooter"].Value = TearShooterSpEffect;
        bullet[TearExplosionBullet]!["hitRadiusMax"].Value = 2f;
        var selfHitBullet = AddRowFromTemplate(bullet, TearSelfHitBullet);
        selfHitBullet["atkId_Bullet"].Value = TearSelfHitAttack;
        selfHitBullet["spEffectIDForShooter"].Value = -1;

        var attack = BuildParamFromDef("AtkParam", TearSelfHitAttack, "AtkParam_Pc");
        var selfHit = attack[TearSelfHitAttack]!;
        selfHit["selfTarget"].Value = (byte)1;
        selfHit["opposeTarget"].Value = (byte)0;
        selfHit["dmgLevel"].Value = (byte)9;
        selfHit["atkSuperArmor"].Value = 30f;
        return (behavior, bullet, attack);
    }

    /// <summary>Applies <paramref name="catalog"/> (the shipped one by default)
    /// with every source param it clones from.</summary>
    private static (PARAM behavior, PARAM bullet, PARAM attack) ApplyShipped(
        PARAM goods, PARAM sp, RaceItemsCatalog? catalog = null)
    {
        var (npc, think) = HunterSources();
        var (behavior, bullet, attack) = ImpactSources();
        RaceItemsRegulationInjector.Apply(
            goods, sp, catalog ?? RaceItemsCatalog.Load(ShippedCatalogPath()), npc, think,
            behavior, bullet, attack);
        return (behavior, bullet, attack);
    }

    private static (PARAM goods, PARAM sp) Inject()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = SpEffectTemplates();
        ApplyShipped(goods, sp);
        return (goods, sp);
    }

    [Fact]
    public void Race_item_goods_is_usable_and_auto_equipped()
    {
        var (goods, sp) = Inject();
        var row = goods[1450801]!;
        Assert.Equal((byte)0, row["goodsType"].Value);
        Assert.Equal(-1, row["replaceItemId"].Value);
        Assert.Equal((byte)2, row["refCategory"].Value);
        Assert.Equal(1450801, row["refId_default"].Value);
        Assert.Equal((byte)1, row["isAutoEquip"].Value);
        Assert.Equal((byte)1, row["isConsume"].Value);
        Assert.Equal((ushort)60396, row["iconId"].Value);
        Assert.Equal((short)1, row["maxNum"].Value);
        Assert.Equal((byte)0, row["isDrop"].Value);
        // Its neutral marker, which the use event waits on.
        Assert.Equal(1f, sp[1450801]!["effectEndurance"].Value);
    }

    [Fact]
    public void Goods_row_drops_the_physick_supply_and_tutorial_fields()
    {
        // The template carries the Physick's grace refill and tutorial popup.
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var template = goods[250]!;
        template["isFullSuppleItem"].Value = (byte)1;
        template["suppleType"].Value = (byte)3;
        template["itemGetTutorialFlagId"].Value = 710590u;
        var sp = SpEffectTemplates();
        ApplyShipped(goods, sp);

        foreach (var id in new[] { 1450800, 1450801 })
        {
            var row = goods[id]!;
            Assert.Equal((byte)0, row["isFullSuppleItem"].Value);
            Assert.Equal((byte)0, row["suppleType"].Value);
            Assert.Equal(0u, row["itemGetTutorialFlagId"].Value);
        }
    }

    [Fact]
    public void Unknown_field_names_the_field_the_row_and_the_param()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        var catalog = new RaceItemsCatalog(
            new[]
            {
                new RaceItemGoods("x", "i", 60385, "X", "i", "c", 1450850, 1050290150, 1050290250,
                    new RaceItemRow(1450850, 10600, new Dictionary<string, double> { ["noSuchField"] = 1 })),
            },
            Array.Empty<RaceItem>());
        var ex = Assert.Throws<InvalidDataException>(() => RaceItemsRegulationInjector.Apply(goods, sp, catalog));
        Assert.Contains("noSuchField", ex.Message);
        Assert.Contains("1450850", ex.Message);
        Assert.Contains("SpEffectParam", ex.Message);
    }

    /// <summary>A catalog of one usable goods and one item "x" whose effect
    /// sets <paramref name="field"/>.</summary>
    private static RaceItemsCatalog CatalogWithEffectField(string field, double value) => new(
        new[]
        {
            new RaceItemGoods("g", "i", 60385, "G", "i", "c", 1450801, 1050290101, 1050290201,
                new RaceItemRow(1450801, 10600, new Dictionary<string, double>())),
        },
        new[]
        {
            new RaceItem("x", "g", "i", 60385, "X",
                new RaceItemRow(1450820, 10600, new Dictionary<string, double> { [field] = value })),
        });

    [Theory]
    [InlineData(154.5, "is an integer")]   // would be rounded to 154
    [InlineData(0.35, "is an integer")]    // would be written as 0
    [InlineData(70000, "does not fit")]    // stateInfo is a u16
    [InlineData(-1, "does not fit")]
    public void A_value_an_integer_cell_cannot_hold_is_rejected_and_names_the_item(double value, string reason)
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        var ex = Assert.Throws<InvalidDataException>(() =>
            RaceItemsRegulationInjector.Apply(goods, sp, CatalogWithEffectField("stateInfo", value)));
        Assert.Contains(reason, ex.Message);
        Assert.Contains("item 'x' effect", ex.Message);
        Assert.Contains("stateInfo", ex.Message);
    }

    [Fact]
    public void RaceItems_still_reject_an_unknown_field_with_their_prefix()
    {
        var ex = Assert.Throws<InvalidDataException>(() =>
            RaceItemsRegulationInjector.Apply(
                BuildParamFromDef("EquipParamGoods", 250), BuildParamFromDef("SpEffect", 10600),
                CatalogWithEffectField("nope", 1)));
        Assert.StartsWith("race_items: item 'x' effect: unknown field 'nope' on SpEffectParam row 1450820", ex.Message);
    }

    [Theory]
    [InlineData(1e300)]                     // finite, but Infinity once cast to a float
    [InlineData(double.PositiveInfinity)]
    [InlineData(double.NaN)]
    public void A_value_a_float_cell_cannot_hold_is_rejected(double value)
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        var ex = Assert.Throws<InvalidDataException>(() =>
            RaceItemsRegulationInjector.Apply(goods, sp, CatalogWithEffectField("maxHpRate", value)));
        Assert.Contains("does not fit", ex.Message);
        Assert.Contains("item 'x' effect", ex.Message);
    }

    [Fact]
    public void Fractions_stay_allowed_on_float_cells_and_whole_numbers_on_integer_ones()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        RaceItemsRegulationInjector.Apply(goods, sp, CatalogWithEffectField("maxHpRate", 0.5));
        Assert.Equal(0.5f, sp[1450820]!["maxHpRate"].Value);

        sp = BuildParamFromDef("SpEffect", 10600);
        RaceItemsRegulationInjector.Apply(
            BuildParamFromDef("EquipParamGoods", 250), sp, CatalogWithEffectField("stateInfo", 154));
        Assert.Equal((ushort)154, sp[1450820]!["stateInfo"].Value);
    }

    [Fact]
    public void Shield_is_passive()
    {
        var (goods, sp) = Inject();
        var row = goods[1450800]!;
        Assert.Equal((byte)0, row["isAutoEquip"].Value);
        Assert.Equal((byte)0, row["isConsume"].Value);
        Assert.Equal(-1, row["refId_default"].Value);
        Assert.Equal((ushort)60385, row["iconId"].Value);
        Assert.Null(sp[1450800]);
    }

    [Fact]
    public void Item_effect_rows_carry_their_fields()
    {
        var (_, sp) = Inject();
        Assert.Equal(102360, sp[1450826]!["cycleOccurrenceSpEffectId"].Value);
        Assert.Equal(15f, sp[1450826]!["effectEndurance"].Value);
        Assert.Equal(0.5f, sp[1450826]!["motionInterval"].Value);
        Assert.Equal(20000, sp[1450822]!["soul"].Value);
        Assert.Equal(0.5f, sp[1450829]!["maxHpRate"].Value);
        Assert.Equal(15f, sp[1450829]!["effectEndurance"].Value);
        Assert.Equal(99999, sp[1450832]!["poizonAttackPower"].Value);
        Assert.Equal(4101, sp[1450830]!["cycleOccurrenceSpEffectId"].Value);
        Assert.Equal(15f, sp[1450830]!["effectEndurance"].Value);
    }

    [Fact]
    public void No_goods_row_per_item()
    {
        // Two goods carry every item: no row (nor marker) for the v1 per-item
        // goods ids.
        var (goods, sp) = Inject();
        for (int id = 1450802; id <= 1450812; id++)
        {
            Assert.Null(goods[id]);
            Assert.Null(sp[id]);
        }
    }

    [Fact]
    public void Inject_twice_pins_second_call_behavior()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = SpEffectTemplates();
        var catalog = RaceItemsCatalog.Load(ShippedCatalogPath());
        ApplyShipped(goods, sp, catalog);
        // GameEditor.AddRow refuses an existing id: the plugin runs once per build.
        Assert.Throws<ArgumentException>(() => ApplyShipped(goods, sp, catalog));
    }

    // --- An explosion: the effect fires a BehaviorParam_PC row, which fires a Bullet row ---

    private static readonly RaceItemGoods UsableGoods =
        new("g", "i", 60385, "G", "i", "c", 1450801, 1050290101, 1050290201,
            new RaceItemRow(1450801, 10600, new Dictionary<string, double>()));

    /// <summary>One item "x" whose impact fires the tear's explosion, its
    /// attack carrying <paramref name="attackFields"/>.</summary>
    private static RaceItemsCatalog ImpactCatalog(Dictionary<string, double> attackFields) => new(
        new[] { UsableGoods },
        new[]
        {
            new RaceItem("x", "g", "i", 60385, "X", null,
                Impact: new RaceItemRow(1450855, TearExplosionSpEffect, new Dictionary<string, double> { ["behaviorId"] = 1450855 }),
                Behavior: new RaceItemRow(1450855, TearExplosionBehavior, new Dictionary<string, double> { ["refId"] = 1450855 }),
                Bullet: new RaceItemRow(1450855, TearExplosionBullet,
                    new Dictionary<string, double> { ["spEffectIDForShooter"] = -1, ["atkId_Bullet"] = 1450855 }),
                Attack: new RaceItemRow(1450855, TearSelfHitAttack, attackFields)),
        });

    [Fact]
    public void Impact_rows_are_cloned_into_their_own_params()
    {
        var sp = SpEffectTemplates();
        var (behavior, bullet, attack) = ImpactSources();
        RaceItemsRegulationInjector.Apply(
            BuildParamFromDef("EquipParamGoods", 250), sp,
            ImpactCatalog(new Dictionary<string, double> { ["dmgLevel"] = 3, ["atkSuperArmor"] = 200 }),
            behavior: behavior, bullet: bullet, attack: attack);

        Assert.Equal(1450855, sp[1450855]!["behaviorId"].Value);
        Assert.Equal(5807, sp[1450855]!["vfxId"].Value);
        Assert.Equal(1450855, behavior[1450855]!["refId"].Value);
        Assert.Equal((byte)1, behavior[1450855]!["refType"].Value);
        Assert.Equal(-1, bullet[1450855]!["spEffectIDForShooter"].Value);
        Assert.Equal(1450855, bullet[1450855]!["atkId_Bullet"].Value);
        Assert.Equal(2f, bullet[1450855]!["hitRadiusMax"].Value);
        Assert.Equal((byte)3, attack[1450855]!["dmgLevel"].Value);
        Assert.Equal(200f, attack[1450855]!["atkSuperArmor"].Value);
        Assert.Equal((byte)1, attack[1450855]!["selfTarget"].Value);
        Assert.Equal((byte)0, attack[1450855]!["opposeTarget"].Value);
        // The vanilla tear keeps hurting and launching whoever drinks it.
        Assert.Equal(TearShooterSpEffect, bullet[TearExplosionBullet]!["spEffectIDForShooter"].Value);
        Assert.Equal((byte)9, attack[TearSelfHitAttack]!["dmgLevel"].Value);
    }

    [Fact]
    public void An_impact_chain_without_its_params_fails_loudly()
    {
        Assert.Throws<ArgumentException>(() => RaceItemsRegulationInjector.Apply(
            BuildParamFromDef("EquipParamGoods", 250), SpEffectTemplates(),
            ImpactCatalog(new Dictionary<string, double>())));
    }

    [Fact]
    public void An_unknown_attack_field_names_the_item_and_the_param()
    {
        var (behavior, bullet, attack) = ImpactSources();
        var ex = Assert.Throws<InvalidDataException>(() => RaceItemsRegulationInjector.Apply(
            BuildParamFromDef("EquipParamGoods", 250), SpEffectTemplates(),
            ImpactCatalog(new Dictionary<string, double> { ["nope"] = 1 }),
            behavior: behavior, bullet: bullet, attack: attack));
        Assert.StartsWith("race_items: item 'x' attack: unknown field 'nope' on AtkParam_Pc row 1450855", ex.Message);
    }

    /// <summary>dmgLevel values that keep the character in place (none, small,
    /// medium, large, minimum): the others push, launch or fling it, and near
    /// a ledge the fall could kill.</summary>
    private static readonly int[] InPlaceDamageLevels = { 0, 1, 2, 3, 8 };

    [Fact]
    public void Shipped_impacts_neither_hurt_nor_throw_their_victim()
    {
        // The racing mod applies the item's damage curve, which never kills:
        // what an impact fires must not hurt its victim on top of it, nor
        // throw them off a ledge.
        var catalog = RaceItemsCatalog.Load(ShippedCatalogPath());
        var sp = SpEffectTemplates();
        var (behavior, bullet, attack) = ApplyShipped(BuildParamFromDef("EquipParamGoods", 250), sp, catalog);
        var impacts = catalog.Items.Where(i => i.Impact != null).ToList();
        Assert.NotEmpty(impacts);
        foreach (var item in impacts)
        {
            var impact = sp[item.Impact!.Id]!;
            Assert.True((int)impact["changeHpPoint"].Value <= 0, item.Key);
            var behaviorRow = behavior[(int)impact["behaviorId"].Value]!;
            var bulletRow = bullet[(int)behaviorRow["refId"].Value]!;
            Assert.NotEqual(TearShooterSpEffect, bulletRow["spEffectIDForShooter"].Value);
            var attackRow = attack[(int)bulletRow["atkId_Bullet"].Value]!;
            Assert.Contains((int)(byte)attackRow["dmgLevel"].Value, InPlaceDamageLevels);
            // The victim is a player: a level of its own would override it.
            var vsPlayer = (int)(sbyte)attackRow["dmgLevel_vsPlayer"].Value;
            Assert.True(vsPlayer == 0 || InPlaceDamageLevels.Contains(vsPlayer), item.Key);
            // It hits its victim alone, nobody around.
            Assert.Equal((byte)0, attackRow["opposeTarget"].Value);
            Assert.Equal((byte)0, attackRow["friendlyTarget"].Value);
        }
    }

    // --- The Hunter's rows (Margit cloned once per enemy tier) ---

    private const int HunterSourceNpc = 21300014;
    private const int HunterSourceThink = 21300000;

    /// <summary>NpcParam and NpcThinkParam fixtures holding Margit's rows; the
    /// source carries what a seed's randomizers may have left on it.</summary>
    private static (PARAM npc, PARAM think) HunterSources(int backhome = 9999, int eye = 60)
    {
        var npc = BuildParamFromDef("NpcParam", HunterSourceNpc);
        var src = npc[HunterSourceNpc]!;
        src["spEffectID3"].Value = 7030;   // his own tier 3 scaling
        src["spEffectID4"].Value = 5402;   // a resident SpEffect that must stay
        src["getSoul"].Value = 5000u;
        src["isSoulGetByBoss"].Value = (byte)1;
        foreach (var f in new[] { "itemLotId_enemy", "itemLotId_map", "sleepCollectorItemLotId_enemy", "sleepCollectorItemLotId_map" })
            src[f].Value = 12345;
        src["behaviorVariationId"].Value = 21300;
        src["teamType"].Value = (byte)7;

        var think = BuildParamFromDef("NpcThinkParam", HunterSourceThink);
        var t = think[HunterSourceThink]!;
        foreach (var f in new[] { "maxBackhomeDist", "backhomeDist", "backhomeBattleDist" })
            t[f].Value = (ushort)backhome;
        t["eye_dist"].Value = (ushort)eye;
        t["BattleStartDist"].Value = (ushort)10;
        return (npc, think);
    }

    private static RaceItemsCatalog WithHunter(RaceItemHunter? hunter) =>
        new(Array.Empty<RaceItemGoods>(), Array.Empty<RaceItem>(), hunter);

    private static readonly RaceItemHunter Hunter = new(2130, HunterSourceNpc, HunterSourceThink, 1450850, 1450850);

    private static void ApplyHunter(PARAM npc, PARAM think, RaceItemHunter? hunter) =>
        RaceItemsRegulationInjector.Apply(
            BuildParamFromDef("EquipParamGoods", 250), BuildParamFromDef("SpEffect", 10600),
            WithHunter(hunter), npc, think);

    [Fact]
    public void Hunter_rows_carry_one_tier_each()
    {
        var (npc, think) = HunterSources();
        ApplyHunter(npc, think, Hunter);

        Assert.Equal(34, npc.Rows.Count(r => r.ID >= 1450850 && r.ID <= 1450899));
        var expected = new Dictionary<int, int> { [1] = 7010, [20] = 7200, [21] = 20007000, [34] = 20007130 };
        for (int tier = 1; tier <= 34; tier++)
        {
            var row = npc[1450850 + tier - 1]!;
            var scaling = Enumerable.Range(0, 32)
                .Select(i => (int)row[$"spEffectID{i}"].Value)
                .Where(v => (v >= 7000 && v <= 7200) || (v >= 20007000 && v <= 20007130))
                .ToList();
            Assert.Equal(new[] { AmbientSpawnInjector.AreaScalingSpEffect(tier) }, scaling);
            if (expected.TryGetValue(tier, out var want))
                Assert.Equal(want, scaling[0]);
            Assert.Equal(5402, row["spEffectID4"].Value); // resident SpEffects stay

            Assert.Equal(0u, row["getSoul"].Value);
            Assert.Equal((byte)0, row["isSoulGetByBoss"].Value);
            Assert.Equal(-1, row["itemLotId_enemy"].Value);
            Assert.Equal(-1, row["itemLotId_map"].Value);
            Assert.Equal(-1, row["sleepCollectorItemLotId_enemy"].Value);
            Assert.Equal(-1, row["sleepCollectorItemLotId_map"].Value);
            Assert.Equal(21300, row["behaviorVariationId"].Value);
            Assert.Equal((byte)7, row["teamType"].Value);
        }
        // The source row is not touched.
        Assert.Equal(5000u, npc[HunterSourceNpc]!["getSoul"].Value);
        Assert.Equal(7030, npc[HunterSourceNpc]!["spEffectID3"].Value);
    }

    [Fact]
    public void Hunter_think_never_goes_home()
    {
        // The enemy randomizer capped the source row.
        var (npc, think) = HunterSources(backhome: 200, eye: 100);
        ApplyHunter(npc, think, Hunter);

        var row = think[1450850]!;
        foreach (var f in new[] { "maxBackhomeDist", "backhomeDist", "backhomeBattleDist" })
            Assert.Equal((ushort)9999, row[f].Value);
        Assert.Equal((ushort)60, row["eye_dist"].Value);
        Assert.Equal((ushort)10, row["BattleStartDist"].Value);
        Assert.Equal((ushort)200, think[HunterSourceThink]!["maxBackhomeDist"].Value);
    }

    [Fact]
    public void A_catalog_without_hunter_adds_no_npc_row()
    {
        var (npc, think) = HunterSources();
        ApplyHunter(npc, think, null);
        Assert.Single(npc.Rows);
        Assert.Single(think.Rows);
    }

    [Fact]
    public void Hunter_with_a_missing_source_row_fails_loudly()
    {
        var npc = BuildParamFromDef("NpcParam", 21300099);
        var think = BuildParamFromDef("NpcThinkParam", HunterSourceThink);
        Assert.ThrowsAny<Exception>(() => ApplyHunter(npc, think, Hunter));
    }

    [Fact]
    public void Shipped_catalog_hunter_lands_on_the_reserved_rows()
    {
        var catalog = RaceItemsCatalog.Load(ShippedCatalogPath());
        Assert.Equal(1450850, catalog.Hunter!.NpcParamBase);
        Assert.Equal(1450850, catalog.Hunter.ThinkParam);
    }

    /// <summary>The item lot the talisman lots clone, with the vanilla values that matter.</summary>
    private static PARAM LotTemplates()
    {
        var lots = BuildParamFromDef("ItemLotParam", 50000);
        var bell = lots[50000]!;
        bell["lotItemId01"].Value = 9100;
        bell["lotItemCategory01"].Value = 1;
        bell["lotItemBasePoint01"].Value = (ushort)1000;
        bell["getItemFlagId"].Value = 550000u;
        bell["lotItemNum01"].Value = (byte)1;
        return lots;
    }

    private static readonly IReadOnlyList<RaceItemTalisman> TwoTalismans = new[]
    {
        RaceItemTalisman.Numbered(0, 1000, "Crimson Amber Medallion"),
        RaceItemTalisman.Numbered(1, 8240, "Talisman of All Crucibles"),
    };

    [Fact]
    public void Each_talisman_gets_a_flagless_lot_awarding_it_with_the_next_id_empty()
    {
        var lots = LotTemplates();
        RaceItemsRegulationInjector.AddTalismanLots(lots, TwoTalismans);

        foreach (var (lotId, talisman) in new[] { (1451100, 1000), (1451102, 8240) })
        {
            var lot = lots[lotId]!;
            Assert.Equal(talisman, lot["lotItemId01"].Value);
            Assert.Equal(4, lot["lotItemCategory01"].Value); // a talisman
            Assert.Equal((byte)1, lot["lotItemNum01"].Value);
            Assert.Equal((ushort)1000, lot["lotItemBasePoint01"].Value);
            // The template's flag would make the lot a one-shot: a second
            // theft of the same talisman would give nothing.
            Assert.Equal(0u, lot["getItemFlagId"].Value);
            Assert.Equal(0u, lot["getItemFlagId01"].Value);
            Assert.Null(lots[lotId + 1]);
        }
    }

    [Fact]
    public void A_row_after_a_talisman_lot_fails_loudly()
    {
        var lots = LotTemplates();
        AddRowFromTemplate(lots, 1451103);

        var ex = Assert.Throws<InvalidOperationException>(
            () => RaceItemsRegulationInjector.AddTalismanLots(lots, TwoTalismans));
        Assert.Contains("1451103", ex.Message);
        Assert.StartsWith("race_items:", ex.Message);
    }
}
