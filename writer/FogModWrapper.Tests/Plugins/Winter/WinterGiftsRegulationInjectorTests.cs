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

    /// <summary>The goods template and the SpEffect templates the shipped catalogue clones from,
    /// with the vanilla endurance of each.</summary>
    private static (PARAM goods, PARAM sp) Templates()
    {
        var goods = BuildParamFromDef("EquipParamGoods", 250);
        var sp = BuildParamFromDef("SpEffect", 10600);
        AddRowFromTemplate(sp, 3269);
        var wine = AddRowFromTemplate(sp, 350200);
        wine["effectEndurance"].Value = -1f;
        wine["motionInterval"].Value = 1f;
        wine["iconId"].Value = 20211;
        return (goods, sp);
    }

    private static (PARAM goods, PARAM sp) Apply(WinterGiftsCatalog catalog)
    {
        var (goods, sp) = Templates();
        WinterGiftsRegulationInjector.Apply(goods, sp, catalog);
        return (goods, sp);
    }

    private static (PARAM goods, PARAM sp) ApplyShipped() =>
        Apply(WinterGiftsCatalog.Load(ShippedCatalogPath()));

    private const string Header = """
        [icon]
        id = 60415
        png = "winter_icon_gift.png"

        [goods]
        id_base = 1450900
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
    public void Apply_writes_one_goods_and_one_marker_per_gift()
    {
        var (goods, sp) = ApplyShipped();
        for (int k = 0; k < 13; k++)
        {
            var row = goods[1450900 + k]!;
            Assert.NotNull(row);
            Assert.Equal((ushort)60415, row["iconId"].Value);
            Assert.Equal(1450950 + k, row["refId_default"].Value);
            Assert.Equal((byte)2, row["refCategory"].Value);
            Assert.Equal((byte)1, row["isConsume"].Value);
            Assert.Equal((byte)1, row["isAutoEquip"].Value);
            Assert.Equal((byte)1, row["isOnlyOne"].Value);
            Assert.Equal((short)1, row["maxNum"].Value);
            Assert.Equal(1f, sp[1450950 + k]!["effectEndurance"].Value);
        }
        Assert.Null(goods[1450913]);
    }

    [Fact]
    public void Apply_gives_zone_effects_a_two_second_endurance()
    {
        var (_, sp) = ApplyShipped();
        Assert.Equal(2f, sp[1451002]!["effectEndurance"].Value);   // warm_wool
        Assert.Equal(2f, sp[1451003]!["effectEndurance"].Value);   // mulled wine, template had -1
    }

    [Fact]
    public void Apply_gives_timed_effects_their_duration()
    {
        var (_, sp) = Apply(One("20", "{ id = 1451001, template = 10600, fields = { soulRate = 2.0 } }"));
        Assert.Equal(20f, sp[1451001]!["effectEndurance"].Value);
    }

    [Fact]
    public void Apply_leaves_instant_effects_endurance_to_the_template()
    {
        var (goods, sp) = Templates();
        sp[3269]!["effectEndurance"].Value = 0f;
        WinterGiftsRegulationInjector.Apply(goods, sp, WinterGiftsCatalog.Load(ShippedCatalogPath()));
        Assert.Equal(0f, sp[1451007]!["effectEndurance"].Value);   // candy_cane
        Assert.Equal(10000, sp[1451007]!["soul"].Value);
    }

    [Fact]
    public void Apply_writes_the_catalogue_fields()
    {
        var (_, sp) = ApplyShipped();
        Assert.Equal(0.35f, sp[1451008]!["equipWeightChangeRate"].Value);   // big_sweater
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
