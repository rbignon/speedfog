using FogModWrapper.Plugins.Winter;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Winter;

public class WinterGiftsPlanTests
{
    private const string Toml = """
        [icon]
        id = 60415
        png = "winter_icon_gift.png"

        [goods]
        id_base = 1450900
        name = "Gift"
        info = "info"
        caption = "caption"

        [[gift]]
        key = "coal"
        name = "Coal"
        kind = "malus"
        weight = 10
        duration = "zone"
        reveal = "reveal coal"
        effect = { id = 1451001, template = 10600, fields = { soulRate = 2.0 } }

        [[gift]]
        key = "warm_wool"
        name = "Warm Wool"
        kind = "bonus"
        weight = 10
        duration = "zone"
        reveal = "reveal wool"
        effect = { id = 1451002, template = 10600, fields = { soulRate = 2.0 } }
        """;

    private static readonly WinterGiftsCatalog Catalog = WinterGiftsCatalog.Parse(Toml);
    private const int Base = SpeedFogIds.WinterGiftArrivalFlagBase;

    private static Dictionary<string, string> Events(params int[] flags) =>
        flags.ToDictionary(f => f.ToString(), _ => "cluster");

    private static Dictionary<string, string> Gifts(params (int Flag, string Key)[] gifts) =>
        gifts.ToDictionary(g => g.Flag.ToString(), g => g.Key);

    [Fact]
    public void Build_gives_one_arrival_per_region_in_zone_flag_order()
    {
        var regions = new Dictionary<int, List<int>>
        {
            [7] = new() { 1050294001 },
            [3] = new() { 1050294000 },
        };

        var plan = WinterGiftsPlan.Build(regions, Events(1050294000, 1050294001),
            Gifts((1050294000, "coal"), (1050294001, "warm_wool")), Catalog);

        Assert.Equal(
            new[]
            {
                new GiftArrival(3, Base, Catalog.ByKey("coal")),
                new GiftArrival(7, Base + 1, Catalog.ByKey("warm_wool")),
            },
            plan);
        // The delivered flag follows the arrival flag's index.
        Assert.Equal(SpeedFogIds.WinterGiftDeliveredFlagBase, plan[0].DeliveredFlag);
        Assert.Equal(SpeedFogIds.WinterGiftDeliveredFlagBase + 1, plan[1].DeliveredFlag);
    }

    [Fact]
    public void Build_gives_a_shared_entrance_one_arrival()
    {
        var regions = new Dictionary<int, List<int>> { [5] = new() { 1050294000, 1050294001 } };

        var plan = WinterGiftsPlan.Build(regions, Events(1050294000, 1050294001),
            Gifts((1050294000, "coal"), (1050294001, "coal")), Catalog);

        Assert.Single(plan);
        Assert.Equal(new GiftArrival(5, Base, Catalog.ByKey("coal")), plan[0]);
    }

    [Fact]
    public void BuildPlan_fails_when_a_shared_entrance_carries_two_keys()
    {
        var regions = new Dictionary<int, List<int>> { [5] = new() { 1050294000, 1050294001 } };

        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsPlan.Build(
            regions, Events(1050294000, 1050294001),
            Gifts((1050294000, "coal"), (1050294001, "warm_wool")), Catalog));

        Assert.Contains("winter: entrance region 5 carries gifts 'coal' and 'warm_wool'", ex.Message);
    }

    [Fact]
    public void BuildPlan_fails_on_a_flag_without_a_gift()
    {
        var regions = new Dictionary<int, List<int>> { [5] = new() { 1050294000 } };

        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsPlan.Build(
            regions, Events(1050294000), Gifts((1050294009, "coal")), Catalog));

        Assert.Contains("winter: connection flag 1050294000 has no gift in graph.json winter_gifts", ex.Message);
    }

    [Fact]
    public void BuildPlan_fails_without_a_block()
    {
        var regions = new Dictionary<int, List<int>> { [5] = new() { 1050294000 } };

        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsPlan.Build(
            regions, Events(1050294000), null, Catalog));

        Assert.Contains("winter: gifts enabled but graph.json has no winter_gifts block", ex.Message);
    }

    [Fact]
    public void BuildPlan_fails_on_an_unknown_key()
    {
        var regions = new Dictionary<int, List<int>> { [5] = new() { 1050294000 } };

        Assert.Throws<InvalidDataException>(() => WinterGiftsPlan.Build(
            regions, Events(1050294000), Gifts((1050294000, "nope")), Catalog));
    }

    [Fact]
    public void BuildPlan_fails_beyond_the_arrival_slots()
    {
        var regions = new Dictionary<int, List<int>>();
        var events = new Dictionary<string, string>();
        var gifts = new Dictionary<string, string>();
        for (int i = 0; i < SpeedFogIds.WinterGiftArrivalFlagCount + 1; i++)
        {
            int flag = 1050294000 + i;
            regions[1000 + i] = new() { flag };
            events[flag.ToString()] = "cluster";
            gifts[flag.ToString()] = "coal";
        }

        var ex = Assert.Throws<InvalidDataException>(() => WinterGiftsPlan.Build(regions, events, gifts, Catalog));

        Assert.Contains("400", ex.Message);
    }

    [Fact]
    public void AddArrivalFlags_appends_after_the_zone_flags()
    {
        var regions = new Dictionary<int, List<int>> { [3] = new() { 1050294000 } };
        var plan = new[] { new GiftArrival(3, Base, Catalog.ByKey("coal")) };

        WinterGiftsPlan.AddArrivalFlags(regions, plan);

        Assert.Equal(new[] { 1050294000, Base }, regions[3]);
    }

    [Fact]
    public void Build_ignores_flags_other_plugins_appended()
    {
        var regions = new Dictionary<int, List<int>> { [3] = new() { 1050294000, 1050290020 } };

        var plan = WinterGiftsPlan.Build(regions, Events(1050294000),
            Gifts((1050294000, "coal")), Catalog);

        Assert.Single(plan);
    }

    [Fact]
    public void Build_gives_each_side_of_an_alternate_entrance_its_arrival()
    {
        var regions = new Dictionary<int, List<int>>
        {
            [3] = new() { 1050294000 },
            [9] = new() { 1050294000 },
        };

        var plan = WinterGiftsPlan.Build(regions, Events(1050294000),
            Gifts((1050294000, "coal")), Catalog);

        Assert.Equal(2, plan.Count);
        Assert.Equal(new[] { 3, 9 }, plan.Select(a => a.Region));
        Assert.All(plan, a => Assert.Equal("coal", a.Gift.Key));
    }
}
