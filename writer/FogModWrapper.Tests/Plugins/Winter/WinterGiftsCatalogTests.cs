using FogModWrapper.Plugins.Winter;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Winter;

public class WinterGiftsCatalogTests
{
    private const string Header = """
        [icon]
        id = 60415
        png = "winter_icon_gift.png"

        [goods]
        id = 1450900
        name = "Gift"
        info = "info"
        caption = "caption"
        fr_name = "Cadeau"
        fr_info = "info fr"
        fr_caption = "caption fr"

        """;

    private static string Gift(
        string key = "coal", string kind = "malus", string duration = "\"zone\"",
        string extraLines = "", string effect = "effect = { id = 1451001, template = 10600, fields = { soulRate = 2.0 } }") =>
        $"""
        [[gift]]
        key = "{key}"
        name = "Name {key}"
        fr_name = "Nom {key}"
        kind = "{kind}"
        weight = 10
        duration = {duration}
        reveal = "reveal {key}"
        fr_reveal = "reveal fr {key}"
        {extraLines}
        {effect}

        """;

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

    [Fact]
    public void Shipped_catalog_has_twelve_gifts_with_derived_ids()
    {
        var c = WinterGiftsCatalog.Load(ShippedCatalogPath());
        Assert.Equal(12, c.Gifts.Count);
        Assert.Equal(60415, c.IconId);
        Assert.Equal("winter_icon_gift.png", c.IconPng);
        Assert.Equal(1050298500, c.Gifts[0].ActiveFlag);
        Assert.Equal(1050298550, c.Gifts[0].WrappedFlag);
        Assert.Equal(1450900, c.Gifts[0].RevealTextId);
        Assert.True(c.ByKey("christmas_night").IsDarkness);
        Assert.Equal(GiftDurationKind.Instant, c.ByKey("candy_cane").Duration.Kind);
        Assert.Equal(GiftDurationKind.Zone, c.ByKey("warm_wool").Duration.Kind);
        Assert.Equal("Cadeau", c.Goods.NameFr);
        Assert.Equal(1050298551, c.Gifts[1].WrappedFlag);
        Assert.Equal(1450901, c.Gifts[1].RevealTextId);
        Assert.All(c.Gifts.Select((g, i) => (g, i)), t => Assert.Equal(t.i, t.g.Index));
    }

    [Fact]
    public void Parse_reads_a_timed_duration()
    {
        var c = WinterGiftsCatalog.Parse(Header + Gift(duration: "20"));
        Assert.Equal(GiftDurationKind.Timed, c.Gifts[0].Duration.Kind);
        Assert.Equal(20, c.Gifts[0].Duration.Seconds);
        Assert.Equal(1451001, c.Gifts[0].Effect!.Id);
        Assert.Equal(2.0, c.Gifts[0].Effect!.Fields["soulRate"]);
    }

    [Theory]
    [InlineData("\"forever\"")]
    [InlineData("-1")]
    public void Parse_rejects_a_bad_duration(string d)
    {
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(Header + Gift(duration: d)));
        Assert.Contains("duration", ex.Message);
    }

    [Fact]
    public void Parse_rejects_duplicate_keys()
    {
        var toml = Header + Gift() + Gift(effect: "effect = { id = 1451002, template = 10600 }");
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("duplicate gift key 'coal'", ex.Message);
    }

    [Fact]
    public void Parse_rejects_an_unknown_kind()
    {
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(Header + Gift(kind: "weird")));
        Assert.Contains("kind", ex.Message);
    }

    [Fact]
    public void Parse_rejects_an_unknown_extra()
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsCatalog.Parse(Header + Gift(extraLines: "extra = \"snow\"")));
        Assert.Contains("extra", ex.Message);
    }

    [Fact]
    public void Parse_accepts_a_darkness_gift_lasting_the_zone_without_effect()
    {
        var c = WinterGiftsCatalog.Parse(Header + Gift(extraLines: "extra = \"darkness\"", effect: ""));
        Assert.True(c.Gifts[0].IsDarkness);
    }

    [Theory]
    [InlineData("\"instant\"")]
    [InlineData("20")]
    public void Parse_rejects_a_darkness_gift_not_lasting_the_zone(string duration)
    {
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(
            Header + Gift(duration: duration, extraLines: "extra = \"darkness\"", effect: "")));
        Assert.Contains("darkness", ex.Message);
        Assert.Contains("zone", ex.Message);
    }

    [Fact]
    public void Parse_rejects_a_darkness_gift_with_an_effect()
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsCatalog.Parse(Header + Gift(extraLines: "extra = \"darkness\"")));
        Assert.Contains("darkness", ex.Message);
        Assert.Contains("effect", ex.Message);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-1)]
    public void Parse_rejects_a_non_positive_effect_template(int template)
    {
        // GameEditor.AddRow skips the copy for a negative template and writes a default row.
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(
            Header + Gift(effect: $"effect = {{ id = 1451001, template = {template} }}")));
        Assert.Contains("template", ex.Message);
    }

    [Fact]
    public void Load_rejects_an_effect_outside_the_range()
    {
        var toml = Header + Gift(effect: "effect = { id = 1450999, template = 10600 }");
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("1451000-1451099", ex.Message);
    }

    [Fact]
    public void Parse_rejects_a_duplicate_effect_id()
    {
        var toml = Header + Gift() + Gift(key: "b");
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("duplicate effect id 1451001", ex.Message);
    }

    [Fact]
    public void Load_rejects_more_than_fifty_gifts()
    {
        var sb = new System.Text.StringBuilder(Header);
        for (int i = 0; i < 51; i++)
            sb.Append(Gift(key: $"g{i}", effect: ""));
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(sb.ToString()));
        Assert.Contains("at most 50", ex.Message);
    }

    [Fact]
    public void Parse_rejects_a_goods_id_other_than_the_reserved_one()
    {
        var toml = (Header + Gift()).Replace("[goods]\nid = 1450900", "[goods]\nid = 1450901");
        Assert.NotEqual(Header + Gift(), toml);
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("[goods]: id 1450901", ex.Message);
    }

    [Fact]
    public void Parse_rejects_an_icon_id_other_than_the_reserved_one()
    {
        // 60407, the first id, sat in the race items' reserved icon range.
        var toml = (Header + Gift()).Replace("id = 60415", "id = 60407");
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("must be 60415", ex.Message);
    }

    [Fact]
    public void Parse_rejects_an_unknown_key()
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsCatalog.Parse(Header + Gift(extraLines: "colour = 1")));
        Assert.Contains("unknown key 'colour'", ex.Message);
    }

    [Fact]
    public void Parse_accepts_a_clusters_list()
    {
        // The Python draw reads it; the C# side only has to let it through.
        var c = WinterGiftsCatalog.Parse(
            Header + Gift(extraLines: "clusters = [\"boss_arena\", \"final_boss\"]"));
        Assert.Single(c.Gifts);
    }

    [Theory]
    [InlineData("clusters = []")]
    [InlineData("clusters = [\"dungeon\"]")]
    [InlineData("clusters = \"boss_arena\"")]
    [InlineData("clusters = [1]")]
    public void Parse_rejects_bad_clusters(string line)
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsCatalog.Parse(Header + Gift(extraLines: line)));
        Assert.Contains("gift 'coal': clusters", ex.Message);
    }

    [Fact]
    public void Parse_accepts_a_catalogue_without_french_texts()
    {
        var toml = string.Join("\n", (Header + Gift()).Split('\n').Where(l => !l.TrimStart().StartsWith("fr_")));
        var c = WinterGiftsCatalog.Parse(toml);
        Assert.Null(c.Gifts[0].NameFr);
        Assert.Null(c.Gifts[0].RevealFr);
        Assert.Null(c.Goods.NameFr);
    }

    [Theory]
    [InlineData("fr_name = \"Cadeau\"")]
    [InlineData("fr_name = \"Nom coal\"")]
    public void Parse_rejects_an_empty_french_text(string line)
    {
        var toml = (Header + Gift()).Replace(line, "fr_name = \"\"");
        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsCatalog.Parse(toml));
        Assert.Contains("fr_name", ex.Message);
    }

    [Fact]
    public void ByKey_throws_on_an_unknown_key()
    {
        var c = WinterGiftsCatalog.Parse(Header + Gift());
        var ex = Assert.Throws<InvalidDataException>(() => c.ByKey("x"));
        Assert.Equal("winter_gifts: unknown gift 'x'", ex.Message);
    }
}
