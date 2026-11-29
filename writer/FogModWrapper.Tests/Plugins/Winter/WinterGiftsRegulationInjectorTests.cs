using FogModWrapper.Plugins.Winter;
using SoulsFormats;
using Xunit;
using static FogModWrapper.Tests.ParamTestHelper;

namespace FogModWrapper.Tests.Plugins.Winter;

public class WinterGiftsRegulationInjectorTests
{
    private static string ShippedCatalogPath()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "data", "plugins", "winter_gifts.toml");
            if (File.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }
        throw new FileNotFoundException("data/plugins/winter_gifts.toml not found above " + AppContext.BaseDirectory);
    }

    /// <summary>The goods, item lot and SpEffect templates the shipped catalogue clones from,
    /// with the vanilla values that matter.</summary>
    private static (PARAM goods, PARAM sp, PARAM lots) Templates()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        AddRowFromTemplate(sp, 3269);
        var wine = AddRowFromTemplate(sp, 350200);
        wine["effectEndurance"].Value = -1f;
        wine["motionInterval"].Value = 1f;
        wine["iconId"].Value = 20211;
        var tear = AddRowFromTemplate(sp, 511078);   // second Ruptured Crystal Tear
        tear["effectEndurance"].Value = 0.2f;
        tear["replaceSpEffectId"].Value = 511079;
        var lots = BuildParamFromDef("ItemLotParam", 50000);
        var bell = lots[50000]!;
        bell["lotItemId01"].Value = 9100;
        bell["lotItemCategory01"].Value = 1;
        bell["lotItemBasePoint01"].Value = (ushort)1000;
        bell["getItemFlagId"].Value = 550000u;
        bell["lotItemNum01"].Value = (byte)1;
        return (goods, sp, lots);
    }

    private static (PARAM goods, PARAM sp, PARAM lots) Apply(WinterGiftsCatalog catalog)
    {
        var (goods, sp, lots) = Templates();
        WinterGiftsRegulationInjector.Apply(goods, sp, lots, catalog);
        return (goods, sp, lots);
    }

    private static (PARAM goods, PARAM sp, PARAM lots) ApplyShipped() =>
        Apply(WinterGiftsCatalog.Load(ShippedCatalogPath()));

    private const string Header = """
        [icon]
        id = 60415
        png = "winter_icon_gift.png"

        [goods]
        id = 1450900
        name = "Gift"
        info = "info"
        caption = "caption"

        """;

    private static WinterGiftsCatalog One(string duration, string effect) => WinterGiftsCatalog.Parse(Header + $"""
        [[gift]]
        key = "x"
        name = "X"
        kind = "bonus"
        weight = 10
        duration = {duration}
        reveal = "reveal"
        effect = {effect}
        """);

    [Fact]
    public void Apply_writes_one_goods_and_one_marker_for_every_gift()
    {
        var (goods, sp, _) = ApplyShipped();
        // One inventory entry whatever the kind: the wrapped flags carry it.
        Assert.Equal(2, goods.Rows.Count);
        var row = goods[1450900]!;
        Assert.Equal((ushort)60415, row["iconId"].Value);
        Assert.Equal(1450950, row["refId_default"].Value);
        Assert.Equal((byte)2, row["refCategory"].Value);
        Assert.Equal((byte)1, row["isConsume"].Value);
        Assert.Equal((byte)1, row["isAutoEquip"].Value);
        Assert.Equal((byte)1, row["isOnlyOne"].Value);
        Assert.Equal((short)1, row["maxNum"].Value);
        // The pickup dialog on every gift, not on the first one only (2, the template's).
        Assert.Equal((byte)1, row["showDialogCondType"].Value);
        Assert.Equal((byte)1, row["showLogCondType"].Value);
        Assert.Equal(1f, sp[1450950]!["effectEndurance"].Value);
        Assert.Null(sp[1450951]);
    }

    [Fact]
    public void Apply_writes_a_flagless_item_lot_awarding_the_goods()
    {
        var (_, _, lots) = ApplyShipped();
        var lot = lots[1450900]!;
        Assert.Equal(1450900, lot["lotItemId01"].Value);
        Assert.Equal(1, lot["lotItemCategory01"].Value);
        Assert.Equal((byte)1, lot["lotItemNum01"].Value);
        Assert.Equal((ushort)1000, lot["lotItemBasePoint01"].Value);
        // The template's flag would make the lot a one-shot.
        Assert.Equal(0u, lot["getItemFlagId"].Value);
        Assert.Equal(0u, lot["getItemFlagId01"].Value);
        Assert.Null(lots[1450901]);
    }

    [Fact]
    public void Apply_refuses_a_row_after_the_item_lot()
    {
        var (goods, sp, lots) = Templates();
        AddRowFromTemplate(lots, 1450901);
        var ex = Assert.Throws<InvalidOperationException>(() => WinterGiftsRegulationInjector.Apply(
            goods, sp, lots, WinterGiftsCatalog.Load(ShippedCatalogPath())));
        Assert.Contains("1450901", ex.Message);
        Assert.StartsWith("winter_gifts:", ex.Message);
    }

    [Fact]
    public void Apply_makes_zone_effects_permanent()
    {
        // Applied once and cleared at the next fog: a short effect the loop
        // re-applies makes the HP and stamina bars flicker.
        var (_, sp, _) = ApplyShipped();
        Assert.Equal(-1f, sp[1451002]!["effectEndurance"].Value);   // warm_wool
        Assert.Equal(-1f, sp[1451009]!["effectEndurance"].Value);   // hangover
    }

    [Fact]
    public void Apply_gives_timed_effects_their_duration()
    {
        var (_, sp, _) = Apply(One("20", "{ id = 1451001, template = 10600, fields = { soulRate = 2.0 } }"));
        Assert.Equal(20f, sp[1451001]!["effectEndurance"].Value);
    }

    [Fact]
    public void Apply_leaves_instant_effects_endurance_to_the_template()
    {
        var (goods, sp, lots) = Templates();
        sp[3269]!["effectEndurance"].Value = 0f;
        WinterGiftsRegulationInjector.Apply(goods, sp, lots, WinterGiftsCatalog.Load(ShippedCatalogPath()));
        Assert.Equal(0f, sp[1451007]!["effectEndurance"].Value);   // candy_cane
        Assert.Equal(10000, sp[1451007]!["soul"].Value);
        // The firecracker's fuse is the tear's chain: its first link must end
        // on the template's schedule (a zone duration would stretch it to 2 s
        // and the zone loop would re-apply it) and lead to the next one.
        var firecracker = sp[1451011]!;
        Assert.Equal(0.2f, firecracker["effectEndurance"].Value);
        Assert.Equal(511079, firecracker["replaceSpEffectId"].Value);
    }

    [Fact]
    public void Apply_writes_the_catalogue_fields()
    {
        var (_, sp, _) = ApplyShipped();
        Assert.Equal(2.0f, sp[1451005]!["equipWeightChangeRate"].Value);   // seven_league_boots
    }

    [Fact]
    public void Inject_rejects_an_unknown_field()
    {
        var ex = Assert.Throws<InvalidDataException>(() =>
            Apply(One("\"zone\"", "{ id = 1451001, template = 10600, fields = { nope = 1 } }")));
        Assert.Contains("'nope'", ex.Message);
        Assert.StartsWith("winter_gifts:", ex.Message);
    }

    [Fact]
    public void Inject_rejects_a_fraction_on_an_integer_cell()
    {
        var ex = Assert.Throws<InvalidDataException>(() =>
            Apply(One("\"zone\"", "{ id = 1451001, template = 10600, fields = { staminaRecoverChangeSpeed = 1.5 } }")));
        Assert.Contains("is an integer", ex.Message);
        Assert.Contains("staminaRecoverChangeSpeed", ex.Message);
    }
}
