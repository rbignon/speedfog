using Xunit;

namespace FogModWrapper.Tests.Core;

public class MapSplitsLoaderTests
{
    private const string Sample = """
        [[zones]]
        name = "upper"
        map = "m99_00_00_00"
        display_name = "Upper Half"
        tags = ["dlc"]
        split_from = "lower"
        cols = ["h004400", "h004500"]

        [[fogs]]
        name = "AEG099_002_9900"
        map = "m99_00_00_00"
        id = 990001
        text = "Split gate"
        make_from = "AEG099_002 AEG099_002_9000 1.0 2.0 3.0 90.0"
        aside = { area = "lower", text = "going up" }
        bside = { area = "upper", text = "arriving up" }
        """;

    [Fact]
    public void Parse_ReadsZonesAndFogs()
    {
        var splits = MapSplitsLoader.Parse(Sample);
        var zone = Assert.Single(splits.Zones);
        Assert.Equal("upper", zone.Name);
        Assert.Equal("lower", zone.SplitFrom);
        Assert.Equal(new[] { "h004400", "h004500" }, zone.Cols);
        var fog = Assert.Single(splits.Fogs);
        Assert.Equal(990001, fog.Id);
        Assert.Equal("lower", fog.ASideArea);
        Assert.Equal("arriving up", fog.BSideText);
        Assert.StartsWith("AEG099_002 ", fog.MakeFrom);
    }

    [Fact]
    public void Load_MissingFile_ReturnsEmpty()
    {
        var splits = MapSplitsLoader.Load("/nonexistent/map_splits.toml");
        Assert.Empty(splits.Zones);
        Assert.Empty(splits.Fogs);
        Assert.Empty(splits.Barriers);
        Assert.Empty(splits.Arrivals);
    }

    [Fact]
    public void Empty_ReturnsAFreshInstance()
    {
        MapSplits.Empty.Arrivals.Add(new SplitArrival("z", 1, "t", "s", "0 0 0 0", "w"));
        Assert.Empty(MapSplits.Empty.Arrivals);
    }

    [Fact]
    public void Parse_MissingRequiredKey_Throws()
    {
        Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse("""
            [[fogs]]
            name = "X"
            """));
    }

    [Fact]
    public void Parse_ReadsEnemies()
    {
        var splits = MapSplitsLoader.Parse("""
            [[zones]]
            name = "upper"
            map = "m99_00_00_00"
            display_name = "Upper Half"
            split_from = "lower"
            enemies = ["c5651_9000", "c5980_9001"]
            """);
        Assert.Equal(new List<string> { "c5651_9000", "c5980_9001" }, splits.Zones[0].Enemies);
    }

    [Fact]
    public void Parse_MissingEnemies_DefaultsEmpty()
    {
        var splits = MapSplitsLoader.Parse("""
            [[zones]]
            name = "upper"
            map = "m99_00_00_00"
            display_name = "Upper Half"
            split_from = "lower"
            """);
        Assert.Empty(splits.Zones[0].Enemies);
    }

    [Fact]
    public void Parse_EnemiesWrongShape_Throws()
    {
        Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse("""
            [[zones]]
            name = "upper"
            map = "m99_00_00_00"
            display_name = "Upper Half"
            split_from = "lower"
            enemies = [12]
            """));
    }

    private static string FogWithSfx(string model, string sfx) => $$"""
        [[fogs]]
        name = "AEG099_002_9900"
        map = "m99_00_00_00"
        id = 990001
        text = "Split gate"
        make_from = "{{model}} AEG099_002_9000 1.0 2.0 3.0 90.0"
        sfx = {{sfx}}
        aside = { area = "lower", text = "going up" }
        bside = { area = "upper", text = "arriving up" }
        """;

    [Fact]
    public void Parse_ReadsOptionalSfx()
    {
        Assert.Equal(3, MapSplitsLoader.Parse(FogWithSfx("AEG099_002", "3")).Fogs[0].Sfx);
        Assert.Null(MapSplitsLoader.Parse(Sample).Fogs[0].Sfx);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("-3")]
    [InlineData("\"3\"")]
    [InlineData("33")] // not a measured mist: a typo would leave the gate invisible
    public void Parse_SfxNotMeasuredMist_Throws(string sfx)
    {
        Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(FogWithSfx("AEG099_002", sfx)));
    }

    [Fact]
    public void Parse_SfxOnGreyModel_Throws()
    {
        // A grey gate's mist comes from its model (AssetModelSfxParam), not
        // from a showsfx init: an sfx there would be silently ignored.
        Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(FogWithSfx("AEG099_230", "3")));
    }

    private static string Barrier(string model = "AEG099_230", string id = "990010") => $$"""
        [[barriers]]
        name = "AEG099_230_9900"
        map = "m99_00_00_00"
        id = {{id}}
        make_from = "{{model}} AEG099_002_9000 1.0 2.0 3.0 0"
        """;

    [Fact]
    public void Parse_ReadsBarriers()
    {
        var barrier = Assert.Single(MapSplitsLoader.Parse(Barrier()).Barriers);
        Assert.Equal(new SplitBarrier("AEG099_230_9900", "m99_00_00_00", 990010,
            "AEG099_230 AEG099_002_9000 1.0 2.0 3.0 0"), barrier);
    }

    [Fact]
    public void Parse_BarrierWithGoldenModel_Throws()
    {
        // A barrier is a plain wall: only the grey models carry their own mist
        // and collision without a showsfx init.
        var ex = Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(Barrier(model: "AEG099_002")));
        Assert.Contains("grey fog model", ex.Message);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("-1")]
    [InlineData("2147483648")]
    [InlineData("\"990010\"")]
    public void Parse_BarrierBadId_Throws(string id)
    {
        var ex = Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(Barrier(id: id)));
        Assert.Contains("positive integer ID", ex.Message);
    }

    private static string Arrival(string spawn = "1.5 2.5 3.5 -90.0", string id = "990020") => $$"""
        [[arrivals]]
        zone = "upper"
        id = {{id}}
        text = "Arrival in Upper Half"
        side_text = "arriving in Upper Half"
        spawn = "{{spawn}}"
        exit_warp = "990030"
        """;

    [Fact]
    public void Parse_ReadsArrivals()
    {
        var arrival = Assert.Single(MapSplitsLoader.Parse(Arrival()).Arrivals);
        Assert.Equal(new SplitArrival("upper", 990020, "Arrival in Upper Half",
            "arriving in Upper Half", "1.5 2.5 3.5 -90.0", "990030"), arrival);
    }

    [Theory]
    [InlineData("1 2 3")]
    [InlineData("1 2 3 4 5")]
    [InlineData("1 2 3 x")]
    [InlineData("1 2 3 NaN")]
    [InlineData("1  2 3 4")] // a double space leaves an empty token, as in Python's split(" ")
    [InlineData("1e39 0 0 0")] // beyond float32: parsed as infinity
    public void Parse_ArrivalBadSpawn_Throws(string spawn)
    {
        var ex = Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(Arrival(spawn: spawn)));
        Assert.Contains("X Y Z yaw", ex.Message);
    }

    /// <summary>Forms tools/generate_clusters.py's _parse_spawn accepts too.</summary>
    [Fact]
    public void Parse_ArrivalSpawnSignsAndExponents_Accepted()
    {
        var splits = MapSplitsLoader.Parse(Arrival(spawn: "+1 .5 -2. 1.5e2"));
        Assert.Equal("+1 .5 -2. 1.5e2", Assert.Single(splits.Arrivals).Spawn);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("2147483648")]
    public void Parse_ArrivalBadId_Throws(string id)
    {
        var ex = Assert.Throws<InvalidDataException>(() => MapSplitsLoader.Parse(Arrival(id: id)));
        Assert.Contains("positive integer ID", ex.Message);
    }
}
