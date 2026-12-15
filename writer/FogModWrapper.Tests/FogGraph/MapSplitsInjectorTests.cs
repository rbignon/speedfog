using FogMod;
using FogModWrapper.FogGraph;
using SoulsFormats;
using Xunit;

namespace FogModWrapper.Tests.FogGraph;

public class MapSplitsInjectorTests
{
    private static MapSplits MakeSplits(List<string>? cols = null, List<string>? enemies = null) => new(
        new List<SplitZone>
        {
            new("upper", "m99_00_00_00", "Upper Half", new List<string> { "dlc" },
                "lower", cols ?? new List<string>(), enemies ?? new List<string>()),
        },
        new List<SplitFog>
        {
            new("AEG099_002_9900", "m99_00_00_00", 990001, "Split gate",
                "AEG099_002 AEG099_002_9000 1.0 2.0 3.0 90.0",
                "lower", "going up", "upper", "arriving up"),
        });

    private static AnnotationData MakeAnn() => new()
    {
        Areas = new List<AnnotationData.Area>
        {
            new() { Name = "lower", Text = "Lower", Maps = "m99_00_00_00" },
        },
        Entrances = new List<AnnotationData.Entrance>(),
        Warps = new List<AnnotationData.Entrance>(),
    };

    [Fact]
    public void Apply_AddsAreaAndEntrance()
    {
        var ann = MakeAnn();
        MapSplitsInjector.Apply(ann, MakeSplits());
        var area = ann.Areas.Single(a => a.Name == "upper");
        Assert.Equal("m99_00_00_00", area.Maps);
        Assert.Equal("Upper Half", area.Text);
        Assert.True(area.HasTag("dlc"));
        var e = ann.Entrances.Single(x => x.Name == "AEG099_002_9900");
        Assert.Equal(990001, e.ID);
        Assert.Equal("m99_00_00_00", e.Area);
        Assert.StartsWith("AEG099_002 ", e.MakeFrom);
        Assert.Equal("lower", e.ASide.Area);
        Assert.Equal("going up", e.ASide.Text);
        Assert.Equal("upper", e.BSide.Area);
    }

    [Fact]
    public void Apply_BossAreaSide_GetsBossDefeatName()
    {
        // Sides whose area is a boss area (DefeatFlag set) must carry
        // BossDefeatName = "area", the universal fog.txt convention: without
        // it FogMod compiles the side's fogwarp without the
        // IfEventFlag(defeat flag) wait and the gate is traversable before
        // the boss dies (GameDataWriterE getNameFlag/fogwarp compilation).
        var ann = MakeAnn();
        ann.Areas.Add(new AnnotationData.Area
        {
            Name = "boss_room", Text = "Boss", Maps = "m99_00_00_00", DefeatFlag = 990800,
        });
        var splits = new MapSplits(
            new List<SplitZone>(),
            new List<SplitFog>
            {
                new("AEG099_001_9900", "m99_00_00_00", 990002, "Boss door",
                    "AEG099_001 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "boss_room", "in the boss room", "lower", "before the boss room"),
            });
        MapSplitsInjector.Apply(ann, splits);
        var e = ann.Entrances.Single(x => x.Name == "AEG099_001_9900");
        Assert.Equal("area", e.ASide.BossDefeatName);
        Assert.Null(e.BSide.BossDefeatName);
    }

    [Fact]
    public void Apply_BossAreaSide_GetsMainTag()
    {
        // FogMod resolves a boss area's spawn point through its "main"-tagged
        // entrance side (getMainSpawnPoint); every vanilla boss side carries
        // the tag.
        var ann = MakeAnn();
        ann.Areas.Add(new AnnotationData.Area
        {
            Name = "boss_room", Text = "Boss", Maps = "m99_00_00_00", DefeatFlag = 990800,
        });
        var splits = new MapSplits(
            new List<SplitZone>(),
            new List<SplitFog>
            {
                new("AEG099_001_9900", "m99_00_00_00", 990002, "Boss door",
                    "AEG099_001 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "boss_room", "in the boss room", "lower", "before the boss room"),
            });
        MapSplitsInjector.Apply(ann, splits);
        var e = ann.Entrances.Single(x => x.Name == "AEG099_001_9900");
        Assert.True(e.ASide.HasTag("main"));
        Assert.False(e.BSide.HasTag("main"));
    }

    [Fact]
    public void Apply_BossAreaWithExistingMainSide_DoesNotAddSecondMain()
    {
        var ann = MakeAnn();
        ann.Areas.Add(new AnnotationData.Area
        {
            Name = "boss_room", Text = "Boss", Maps = "m99_00_00_00", DefeatFlag = 990800,
        });
        ann.Entrances.Add(new AnnotationData.Entrance
        {
            Name = "AEG099_001_0500",
            Area = "m99_00_00_00",
            ASide = new AnnotationData.Side { Area = "boss_room", Text = "vanilla front", Tags = "main" },
            BSide = new AnnotationData.Side { Area = "lower", Text = "outside" },
        });
        var splits = new MapSplits(
            new List<SplitZone>(),
            new List<SplitFog>
            {
                new("AEG099_001_9900", "m99_00_00_00", 990002, "Boss back door",
                    "AEG099_001 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "boss_room", "in the boss room", "lower", "before the boss room"),
            });
        MapSplitsInjector.Apply(ann, splits);
        var e = ann.Entrances.Single(x => x.Name == "AEG099_001_9900");
        Assert.False(e.ASide.HasTag("main"));
        Assert.Equal("area", e.ASide.BossDefeatName);
    }

    [Fact]
    public void Apply_ExistingZone_Throws()
    {
        var ann = MakeAnn();
        ann.Areas.Add(new AnnotationData.Area { Name = "upper" });
        Assert.Throws<InvalidDataException>(() => MapSplitsInjector.Apply(ann, MakeSplits()));
    }

    [Fact]
    public void Apply_ExistingFogNameInSameArea_Throws()
    {
        // FogMod keys entrances by FullName = Area + "_" + Name (Graph.cs),
        // so a same-map collision is a genuine duplicate.
        var ann = MakeAnn();
        ann.Entrances.Add(new AnnotationData.Entrance { Name = "AEG099_002_9900", Area = "m99_00_00_00" });
        Assert.Throws<InvalidDataException>(() => MapSplitsInjector.Apply(ann, MakeSplits()));
    }

    [Fact]
    public void Apply_SameFogNameInDifferentArea_DoesNotThrow()
    {
        // fog.txt reuses asset-derived Names (e.g. "AEG099_002_9000") across
        // dozens of unrelated maps: only the (Area, Name) pair is unique, not
        // Name alone. A collision in an unrelated map must not block injection.
        var ann = MakeAnn();
        ann.Entrances.Add(new AnnotationData.Entrance { Name = "AEG099_002_9900", Area = "m35_00_00_00" });
        MapSplitsInjector.Apply(ann, MakeSplits());
        Assert.Contains(ann.Entrances, x => x.Name == "AEG099_002_9900" && x.Area == "m99_00_00_00");
    }

    [Fact]
    public void Apply_ExistingFogNameInSameArea_InWarps_Throws()
    {
        // FogMod's Graph.Construct keys entrances by FullName across BOTH
        // Entrances and Warps (EntranceIds built from ann.Entrances.Concat(ann.Warps)
        // in Graph.cs), so a same-map collision living in Warps must be caught too.
        var ann = MakeAnn();
        ann.Warps.Add(new AnnotationData.Entrance { Name = "AEG099_002_9900", Area = "m99_00_00_00" });
        Assert.Throws<InvalidDataException>(() => MapSplitsInjector.Apply(ann, MakeSplits()));
    }

    private static SplitBarrier MakeBarrier() =>
        new("AEG099_230_9900", "m99_00_00_00", 990010, "AEG099_230 AEG099_002_9000 1.0 2.0 3.0 0");

    [Fact]
    public void Apply_Barrier_AddsIgnoredNorandomEntrance()
    {
        // FogMod builds the MakeFrom wall of a norandom entrance; both sides
        // "unused" (area and tag) put it in Graph.Ignore: no edge, no action.
        var ann = MakeAnn();
        MapSplitsInjector.Apply(ann, MakeSplits() with { Barriers = [MakeBarrier()] });
        var e = Assert.Single(ann.Entrances, x => x.ID == 990010);
        Assert.Equal("AEG099_230_9900", e.Name);
        Assert.Equal("m99_00_00_00", e.Area);
        Assert.Equal("AEG099_230 AEG099_002_9000 1.0 2.0 3.0 0", e.MakeFrom);
        Assert.True(e.HasTag("norandom"));
        Assert.All(new[] { e.ASide, e.BSide }, side =>
        {
            Assert.Equal("unused", side.Area);
            Assert.True(side.HasTag("unused"));
        });
    }

    [Fact]
    public void Apply_BarrierNameInSameMap_Throws()
    {
        // FullName is only set by Graph.Construct, after Apply: the check must
        // compare (Area, Name) like the [[fogs]] one.
        var ann = MakeAnn();
        ann.Entrances.Add(new AnnotationData.Entrance { Name = "AEG099_230_9900", Area = "m99_00_00_00" });
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Barriers = [MakeBarrier()] }));
    }

    [Fact]
    public void Apply_BarrierIdTaken_Throws()
    {
        var ann = MakeAnn();
        ann.Warps.Add(new AnnotationData.Entrance { Name = "1234", Area = "m98_00_00_00", ID = 990010 });
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Barriers = [MakeBarrier()] }));
    }

    private static SplitArrival MakeArrival(string zone = "upper") =>
        new(zone, 990020, "Arrival in Upper Half", "arriving in Upper Half", "1.5 2.5 3.5 -90.0", "990030");

    private static AnnotationData.Entrance MakeExitWarp(string? asideTags = "open") => new()
    {
        Name = "990030",
        Area = "m99_00_00_00",
        Tags = "unique",
        ASide = new() { Area = "lower", Tags = asideTags, Cond = "lower_gate" },
        BSide = new() { Area = "beyond" },
    };

    [Fact]
    public void Apply_Arrival_AddsOpensplitWarpAndTakesOverExitSource()
    {
        var ann = MakeAnn();
        ann.Warps.Add(MakeExitWarp());
        MapSplitsInjector.Apply(ann, MakeSplits() with { Arrivals = [MakeArrival()] });

        // The arrival: only its BSide is core (ASide "open" on an opensplit
        // warp), spawning the player at the custom position in the split zone.
        var arrival = Assert.Single(ann.Warps, w => w.ID == 990020);
        Assert.Equal("990020", arrival.Name);
        Assert.Equal("m99_00_00_00", arrival.Area);
        Assert.True(arrival.HasTag("unique"));
        Assert.True(arrival.HasTag("opensplit"));
        Assert.Equal("lower", arrival.ASide.Area);
        Assert.True(arrival.ASide.HasTag("open"));
        Assert.Equal("upper", arrival.BSide.Area);
        Assert.Equal("arriving in Upper Half", arrival.BSide.Text);
        Assert.Equal("m99_00_00_00", arrival.BSide.DestinationMap);
        Assert.Equal("m99_00_00_00 1.5 2.5 3.5 -90.0", arrival.BSide.CustomWarp);

        // The exit warp: its source now belongs to the split zone, core and
        // without the old overworld condition; its destination is unchanged.
        var exit = Assert.Single(ann.Warps, w => w.Name == "990030");
        Assert.Equal("upper", exit.ASide.Area);
        Assert.False(exit.ASide.HasTag("open"));
        Assert.Null(exit.ASide.Cond);
        Assert.Equal("beyond", exit.BSide.Area);
    }

    [Fact]
    public void Apply_ArrivalUnknownZone_Throws()
    {
        var ann = MakeAnn();
        ann.Warps.Add(MakeExitWarp());
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Arrivals = [MakeArrival(zone: "elsewhere")] }));
    }

    [Fact]
    public void Apply_ArrivalExitWithoutOpenSource_Throws()
    {
        var ann = MakeAnn();
        ann.Warps.Add(MakeExitWarp(asideTags: null));
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Arrivals = [MakeArrival()] }));
    }

    [Fact]
    public void Apply_ArrivalIdTakenInMap_Throws()
    {
        var ann = MakeAnn();
        ann.Warps.Add(MakeExitWarp());
        ann.Warps.Add(new AnnotationData.Entrance { Name = "990020", Area = "m99_00_00_00" });
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Arrivals = [MakeArrival()] }));
    }

    [Fact]
    public void Apply_ArrivalIdTakenInAnotherMap_Throws()
    {
        var ann = MakeAnn();
        ann.Warps.Add(MakeExitWarp());
        ann.Entrances.Add(new AnnotationData.Entrance { Name = "AEG099_001_9000", Area = "m98_00_00_00", ID = 990020 });
        var ex = Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits() with { Arrivals = [MakeArrival()] }));
        Assert.Contains("ID 990020", ex.Message);
    }

    [Fact]
    public void Apply_TaglessZone_LeavesTagsNull()
    {
        var ann = MakeAnn();
        var splits = new MapSplits(
            new List<SplitZone>
            {
                new("upper", "m99_00_00_00", "Upper Half", new List<string>(),
                    "lower", new List<string>(), new List<string>()),
            },
            new List<SplitFog>());
        MapSplitsInjector.Apply(ann, splits);
        var area = ann.Areas.Single(a => a.Name == "upper");
        Assert.Null(area.Tags);
        Assert.False(area.HasTag(""));
    }

    [Fact]
    public void Apply_SplitsEnemyArea()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new()
                {
                    Name = "lower",
                    Cols = "m99_00_00_00_h001000 m99_00_00_00_h002000",
                    MainMap = "m99_00_00_00",
                    ScalingTier = 20,
                },
            },
            Enemies = new List<AnnotationData.EnemyLoc>
            {
                new() { Map = "m99_00_00_00", ID = "c1000_0001", Col = "h001000", AArea = "lower" },
                new() { Map = "m99_00_00_00", ID = "c1000_0002", Col = "h002000", AArea = "lower" },
            },
        };
        MapSplitsInjector.Apply(ann, MakeSplits(new List<string> { "h002000" }));

        var src = ann.Locations.EnemyAreas.Single(a => a.Name == "lower");
        Assert.Equal("m99_00_00_00_h001000", src.Cols);
        var dst = ann.Locations.EnemyAreas.Single(a => a.Name == "upper");
        Assert.Equal("m99_00_00_00_h002000", dst.Cols);
        Assert.Equal(20, dst.ScalingTier);
        Assert.Equal("upper", ann.Locations.Enemies.Single(e => e.ID == "c1000_0002").Area);
        Assert.Null(ann.Locations.Enemies.Single(e => e.ID == "c1000_0001").Area);
    }

    [Fact]
    public void Apply_EmptyCols_LeavesEnemyAreasUntouched()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", Cols = "m99_00_00_00_h001000", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>(),
        };
        MapSplitsInjector.Apply(ann, MakeSplits());
        Assert.Single(ann.Locations.EnemyAreas);
        Assert.Equal("m99_00_00_00_h001000", ann.Locations.EnemyAreas[0].Cols);
    }

    [Fact]
    public void Apply_ReassignsEnemiesById()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", MainMap = "m99_00_00_00", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>
            {
                new() { Map = "m99_00_00_00", ID = "c5651_9000", AArea = "lower" },
                new() { Map = "m99_00_00_00", ID = "c5651_9001", AArea = "lower" },
                new() { Map = "m88_00_00_00", ID = "c5651_9000", AArea = "elsewhere" },
            },
        };
        MapSplitsInjector.Apply(ann, MakeSplits(enemies: new List<string> { "c5651_9000" }));

        // A dedicated EnemyArea is created even with cols empty
        var dst = ann.Locations.EnemyAreas.Single(a => a.Name == "upper");
        Assert.Equal(20, dst.ScalingTier);
        // Only the listed ID on the zone's map is reassigned
        Assert.Equal("upper", ann.Locations.Enemies[0].Area);
        Assert.Null(ann.Locations.Enemies[1].Area);
        Assert.Null(ann.Locations.Enemies[2].Area);
    }

    [Fact]
    public void Apply_ReassignsAnEnemyOnAnAdditionalMapWithTheSameId()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = [new() { Name = "lower", ScalingTier = 20 }],
            Enemies =
            [
                new() { Map = "m99_00_00_00", ID = "c5651_9000", AArea = "lower" },
                new() { Map = "m99_01_00_00", ID = "c5651_9000", AArea = "lower" },
            ],
        };
        var splits = MakeSplits(enemies: ["m99_01_00_00/c5651_9000"]);
        splits.Zones[0].AdditionalMaps.Add("m99_01_00_00");

        MapSplitsInjector.Apply(ann, splits);

        Assert.Null(ann.Locations.Enemies[0].Area);
        Assert.Equal("upper", ann.Locations.Enemies[1].Area);
    }

    [Fact]
    public void Apply_EnemyIdMissing_Throws()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>(),
        };
        var ex = Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits(enemies: new List<string> { "c9999_0000" })));
        Assert.Contains("c9999_0000", ex.Message);
    }

    [Fact]
    public void Apply_EnemyWrongArea_Throws()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>
            {
                new() { Map = "m99_00_00_00", ID = "c5651_9000", AArea = "someboss" },
            },
        };
        Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits(enemies: new List<string> { "c5651_9000" })));
    }

    [Fact]
    public void Apply_QualifiedEnemy_ReassignsFromDeclaredArea()
    {
        // "area:cNNNN_NNNN" entries declare their source area explicitly, for
        // enemies FogRando attributed to an overlapping area instead of the
        // zone's split_from (e.g. the Fort of Reprimand gatehouse trio under
        // scadualtus_high). Unqualified entries keep the split_from guard.
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>
            {
                new() { Map = "m99_00_00_00", ID = "c5401_9020", AArea = "overlay" },
                new() { Map = "m99_00_00_00", ID = "c5651_9000", AArea = "lower" },
            },
        };
        MapSplitsInjector.Apply(ann, MakeSplits(
            enemies: new List<string> { "overlay:c5401_9020", "c5651_9000" }));

        Assert.Equal("upper", ann.Locations.Enemies[0].Area);
        Assert.Equal("upper", ann.Locations.Enemies[1].Area);
    }

    [Fact]
    public void Apply_QualifiedEnemyWrongArea_Throws()
    {
        var ann = MakeAnn();
        ann.Locations = new AnnotationData.FogLocations
        {
            EnemyAreas = new List<AnnotationData.EnemyLocArea>
            {
                new() { Name = "lower", ScalingTier = 20 },
            },
            Enemies = new List<AnnotationData.EnemyLoc>
            {
                new() { Map = "m99_00_00_00", ID = "c5401_9020", AArea = "overlay" },
            },
        };
        var ex = Assert.Throws<InvalidDataException>(() =>
            MapSplitsInjector.Apply(ann, MakeSplits(
                enemies: new List<string> { "elsewhere:c5401_9020" })));
        Assert.Contains("elsewhere", ex.Message);
    }

    private static EMEVD MakeEmevdWithEvent0()
    {
        var emevd = new EMEVD();
        emevd.Events.Add(new EMEVD.Event(0));
        return emevd;
    }

    [Fact]
    public void InjectShowSfx_AppendsInitCommonEventToEvent0()
    {
        var emevd = MakeEmevdWithEvent0();
        int n = MapSplitsInjector.InjectShowSfx(emevd, "m99_00_00_00", MakeSplits(), 9005775);

        Assert.Equal(1, n);
        var ins = Assert.Single(emevd.Events[0].Instructions);
        Assert.Equal(2000, ins.Bank);
        Assert.Equal(6, ins.ID); // InitializeCommonEvent
        Assert.Equal(0, BitConverter.ToInt32(ins.ArgData, 0));       // slot
        Assert.Equal(9005775, BitConverter.ToInt32(ins.ArgData, 4)); // showsfx event
        Assert.Equal(990001, BitConverter.ToInt32(ins.ArgData, 8));  // fog gate entity
        Assert.Equal(MapSplitsInjector.WhiteFogSfx, BitConverter.ToInt32(ins.ArgData, 12));
    }

    [Fact]
    public void InjectShowSfx_UsesFogSfxOverride()
    {
        // A golden gate in a narrow doorway names a smaller mist than the
        // 12 m wide default (docs/map-splits.md, "Mist size").
        var splits = new MapSplits(
            new List<SplitZone>(),
            new List<SplitFog>
            {
                new("AEG099_002_9900", "m99_00_00_00", 990001, "Narrow gate",
                    "AEG099_002 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "lower", "going up", "upper", "arriving up", Sfx: 3),
            });
        var emevd = MakeEmevdWithEvent0();
        MapSplitsInjector.InjectShowSfx(emevd, "m99_00_00_00", splits, 9005775);

        var ins = Assert.Single(emevd.Events[0].Instructions);
        Assert.Equal(3, BitConverter.ToInt32(ins.ArgData, 12));
    }

    [Fact]
    public void InjectShowSfx_SkipsGreyFogModels()
    {
        // Grey boundary-wall models (FogMod's mfogModels) render their own
        // mist: the MakeFrom path sets AssetSfxParamRelativeID = 0 on them,
        // so a showsfx init would overlay the white fog-wall SFX on the grey
        // wall. Only the golden-model gate must get an init.
        var splits = new MapSplits(
            new List<SplitZone>(),
            new List<SplitFog>
            {
                new("AEG099_002_9900", "m99_00_00_00", 990001, "Grey gate",
                    "AEG099_231 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "lower", "going up", "upper", "arriving up"),
                new("AEG099_001_9901", "m99_00_00_00", 990002, "Golden gate",
                    "AEG099_001 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "lower", "going up", "upper", "arriving up"),
            });
        var emevd = MakeEmevdWithEvent0();
        int n = MapSplitsInjector.InjectShowSfx(emevd, "m99_00_00_00", splits, 9005775);

        Assert.Equal(1, n);
        var ins = Assert.Single(emevd.Events[0].Instructions);
        Assert.Equal(990002, BitConverter.ToInt32(ins.ArgData, 8));
        // The PatchEmevdPhase sanity counter must agree with the skip predicate.
        Assert.Equal(1, MapSplitsInjector.CountShowSfxGates(splits));
    }

    [Fact]
    public void InjectShowSfx_OtherMap_NoOp()
    {
        var emevd = MakeEmevdWithEvent0();
        int n = MapSplitsInjector.InjectShowSfx(emevd, "m35_00_00_00", MakeSplits(), 9005775);
        Assert.Equal(0, n);
        Assert.Empty(emevd.Events[0].Instructions);
    }

    [Fact]
    public void InjectShowSfx_MissingEvent0_ReturnsZero()
    {
        var emevd = new EMEVD();
        int n = MapSplitsInjector.InjectShowSfx(emevd, "m99_00_00_00", MakeSplits(), 9005775);
        Assert.Equal(0, n);
    }

    [Fact]
    public void RealDataFile_ParsesAndInjects()
    {
        // Guard against drift between data/map_splits.toml and the loader/injector.
        var baseDir = AppDomain.CurrentDomain.BaseDirectory;
        var path = Path.GetFullPath(
            Path.Combine(baseDir, "../../../../..", "data", "map_splits.toml"));
        Assert.True(File.Exists(path), $"tracked data file missing: {path}");

        var splits = MapSplitsLoader.Load(path);
        // Exact sets, parity with the Python twin (test_load_map_splits_real_file).
        Assert.Equal(new[]
        {
            "AEG099_002_9100", // Enir-Ilim Spiral Rise ascent
            "AEG099_002_9101", // Enir-Ilim before Leda
            "AEG099_002_9102", // Frenzied Flame Proscription, Morgott barrier
            "AEG099_002_9103", // Frenzied Flame Proscription, illusory wall
            "AEG099_002_9104", // Godrick's rear door
            "AEG099_003_9100", // Fort of Reprimand gate
            "AEG099_003_9105", // Godskin Noble's upper lift
            "AEG099_090_9101", // Fort of Reprimand, before Edredd
        }, splits.Fogs.Select(f => f.Name).Order());
        Assert.Equal(new[]
        {
            "m11_00_00_00_AEG099_230_9100", // Leyndell sanctuary arch
            "m11_05_00_00_AEG099_230_9100", // Ashen Leyndell sanctuary arch
            "m20_01_00_00_AEG099_230_9102", // Enir-Ilim window to Belurat
        }, splits.Barriers.Select(b => $"{b.Map}_{b.Name}").Order());
        Assert.All(splits.Fogs, f => Assert.Equal(6, f.MakeFrom.Split(' ').Length));
        Assert.All(splits.Barriers, b => Assert.Equal(6, b.MakeFrom.Split(' ').Length));
        var arrival = Assert.Single(splits.Arrivals);
        Assert.Equal("ordina", arrival.Zone);
        var waygate = Assert.Single(splits.Waygates);
        Assert.Equal("caelid_sellia", waygate.Zone);
        var noxFront = new AnnotationData.Entrance
        {
            Name = "AEG099_002_9000",
            ID = 1049391800,
            Area = "m60_49_39_00",
            ASide = new() { Area = "caelid", Tags = "open", Cond = "caelid" },
            BSide = new() { Area = "caelid_crypt_boss", Tags = "main", BossTriggerName = "area" },
        };

        var ann = new AnnotationData
        {
            Areas = new List<AnnotationData.Area>
            {
                new() { Name = "enirilim" },
                new() { Name = "enirilim_stairs" },
                new() { Name = "stormveil_godrick", DefeatFlag = 10000800 },
                new() { Name = "stormveil_throne" },
                new() { Name = "volcano_temple", DefeatFlag = 16000850 },
            },
            Entrances = [noxFront],
            Warps = new List<AnnotationData.Entrance>
            {
                new()
                {
                    Name = "15002600", Area = "m60_48_57_00", Location = 1048571500, Tags = "unique legacy",
                    ASide = new() { Area = "snowfield", Tags = "open", Cond = "snowfield_evergaol" },
                    BSide = new() { Area = "haligtree" },
                },
            },
        };
        int fogTxtAreas = ann.Areas.Count;
        MapSplitsInjector.Apply(ann, splits);
        Assert.Contains(ann.Areas, a => a.Name == "enirilim_upper");
        Assert.Contains(ann.Areas, a => a.Name == "reprimand");
        Assert.Contains(ann.Areas, a => a.Name == "ordina");
        // One area per [[zones]] entry only: the Frenzied Flame Proscription,
        // Godrick and Eiglay gates join existing fog.txt areas. One entrance
        // per fog and barrier; the arrival goes among the warps.
        Assert.Equal(fogTxtAreas + splits.Zones.Count, ann.Areas.Count);
        Assert.Equal(1 + splits.Fogs.Count + splits.Barriers.Count, ann.Entrances.Count);
        Assert.Equal("ordina", Assert.Single(ann.Warps, w => w.ID == arrival.Id).BSide.Area);
        Assert.Equal("ordina", Assert.Single(ann.Warps, w => w.Name == "15002600").ASide.Area);
        Assert.Equal("m60_49_39_00 m60_50_39_00 m60_50_38_00", Assert.Single(ann.Areas, a => a.Name == waygate.Zone).Maps);
        Assert.Equal(waygate.Zone, noxFront.ASide.Area);
        Assert.False(noxFront.ASide.HasTag("open"));
        Assert.Null(noxFront.ASide.Cond);
        Assert.Equal("caelid_crypt_boss", noxFront.BSide.Area);
        Assert.Equal("area", noxFront.BSide.BossTriggerName);
        var selliaWaygate = Assert.Single(ann.Warps, w => w.ID == waygate.Id);
        Assert.True(selliaWaygate.HasTag("selfwarp"));
        Assert.Equal(waygate.Zone, selliaWaygate.ASide.Area);
        Assert.Equal(waygate.Zone, selliaWaygate.BSide.Area);
        Assert.Equal("m60_50_38_00", selliaWaygate.BSide.DestinationMap);
        var godrickBack = Assert.Single(ann.Entrances, e => e.Name == "AEG099_002_9104");
        Assert.Equal("stormveil_godrick", godrickBack.ASide.Area);
        Assert.Equal("area", godrickBack.ASide.BossDefeatName);
        Assert.Equal("stormveil_throne", godrickBack.BSide.Area);
        var eiglayLift = Assert.Single(ann.Entrances, e => e.Name == "AEG099_003_9105");
        Assert.Equal("volcano_temple", eiglayLift.ASide.Area);
        Assert.Equal("area", eiglayLift.ASide.BossDefeatName);
        Assert.Equal("volcano_posttemple", eiglayLift.BSide.Area);

        // Synthetic fogs are grouped per map: InjectShowSfx aggregates fogs
        // by target map (m20_01_00_00 has Enir-Ilim pair, m61_49_43_00 has Fort
        // of Reprimand pair, m35_00_00_00 has the Frenzied Flame Proscription
        // pair, m10_00_00_00 Godrick's rear gate, m16_00_00_00 the Eiglay
        // lift gate). This guards the per-map aggregation and the fog 'map'
        // field vs. the EMEVD filename convention. The 9100 gates and the
        // Proscription's 9103 use a grey model (own mist, no showsfx); the
        // golden 9101 gates, the Proscription's 9102, Godrick's 9104 and the
        // lift's 9105 get an init (the last two with the 5 m mist, sfx 3).
        // Barriers are grey and never get one.
        var emevd = MakeEmevdWithEvent0();
        int n = MapSplitsInjector.InjectShowSfx(emevd, "m20_01_00_00", splits, 9005775);
        Assert.Equal(1, n);
        var ins = Assert.Single(emevd.Events[0].Instructions);
        Assert.Equal(20011961, BitConverter.ToInt32(ins.ArgData, 8));

        // Parallel check for Fort of Reprimand fogs in m61_49_43_00
        var emevd2 = MakeEmevdWithEvent0();
        int n2 = MapSplitsInjector.InjectShowSfx(emevd2, "m61_49_43_00", splits, 9005775);
        Assert.Equal(1, n2);
        var ins2 = Assert.Single(emevd2.Events[0].Instructions);
        Assert.Equal(2049431961, BitConverter.ToInt32(ins2.ArgData, 8));

        // Frenzied Flame Proscription fogs in m35_00_00_00
        var emevd3 = MakeEmevdWithEvent0();
        int n3 = MapSplitsInjector.InjectShowSfx(emevd3, "m35_00_00_00", splits, 9005775);
        Assert.Equal(1, n3);
        var ins3 = Assert.Single(emevd3.Events[0].Instructions);
        Assert.Equal(35001960, BitConverter.ToInt32(ins3.ArgData, 8));

        var stormveil = MakeEmevdWithEvent0();
        Assert.Equal(1, MapSplitsInjector.InjectShowSfx(stormveil, "m10_00_00_00", splits, 9005775));
        var fogInit = Assert.Single(stormveil.Events[0].Instructions);
        Assert.Equal(10001960, BitConverter.ToInt32(fogInit.ArgData, 8));
        Assert.Equal(3, BitConverter.ToInt32(fogInit.ArgData, 12));

        var volcano = MakeEmevdWithEvent0();
        Assert.Equal(1, MapSplitsInjector.InjectShowSfx(volcano, "m16_00_00_00", splits, 9005775));
        var liftFogInit = Assert.Single(volcano.Events[0].Instructions);
        Assert.Equal(eiglayLift.ID, BitConverter.ToInt32(liftFogInit.ArgData, 8));
        Assert.Equal(3, BitConverter.ToInt32(liftFogInit.ArgData, 12));
    }
}
