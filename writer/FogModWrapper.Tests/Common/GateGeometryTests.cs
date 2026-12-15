using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using FogMod;
using FogModWrapper.Common;
using SoulsFormats;
using Xunit;

namespace FogModWrapper.Tests.Common;

public class GateGeometryTests
{
    [Fact]
    public void ParseGateFullName_SplitsMapAndPart()
    {
        var (map, part) = GateGeometry.ParseGateFullName("m10_01_00_00_AEG099_001_9000");
        Assert.Equal("m10_01_00_00", map);
        Assert.Equal("AEG099_001_9000", part);
    }

    [Fact]
    public void GenerateArcOffsets_IsDeterministicPerSeed()
    {
        var a = GateGeometry.GenerateArcOffsets(755900001u, 90f, 180f, 3, 1.5f, 3.0f, 0.13f);
        var b = GateGeometry.GenerateArcOffsets(755900001u, 90f, 180f, 3, 1.5f, 3.0f, 0.13f);
        Assert.Equal(a, b);
        Assert.All(a, v => Assert.Equal(0.13f, v.Y));
        Assert.Equal(3, a.Length);
    }

    [Fact]
    public void EstimateGroundY_ReturnsMedianOfNearbyCandidates()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 8.6f, 0f),
            new Vector3(-3f, 8.8f, 1f),
            new Vector3(0f, 9.0f, -4f),
        };
        Assert.Equal(8.8f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_AveragesMiddlePairOnEvenCount()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 8.6f, 0f),
            new Vector3(-3f, 8.8f, 1f),
        };
        Assert.Equal(8.7f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_IgnoresCandidatesBeyondHorizontalRadiusOrDeltaY()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 9.4f, 0f),
            new Vector3(-1f, 9.6f, 2f),
            new Vector3(20f, 9.4f, 0f),   // beyond 6m horizontal (dY in range)
            new Vector3(1f, 14.0f, 0f),   // wall torch: above the +0.5m cap
        };
        Assert.Equal(9.5f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_WallPropsAboveGateAreNotFloorEvidence()
    {
        // The Shadow Keep regression (gate AEG099_230_9500): the gate origin
        // was AT floor level, but two wall props at +2.3m outvoted the
        // single floor asset under a symmetric vertical window and pulled
        // decor to mid-gate height. This exact mix is guarded twice (the
        // asymmetric cap rejects the wall props; even symmetric, the 2.3m
        // spread trips the consensus guard); the window alone is pinned by
        // EstimateGroundY_AgreeingWallPropsAloneCannotRaiseTheEstimate.
        var gate = new Vector3(0f, 263.0f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 263.0f, 2f),   // floor asset
            new Vector3(-3f, 265.3f, 1f),  // wall prop
            new Vector3(2f, 265.3f, -2f),  // wall prop
        };
        Assert.Equal(263.0f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_AgreeingWallPropsAloneCannotRaiseTheEstimate()
    {
        // Two matching wall props flanking a gate with no other evidence in
        // range: they agree within the consensus tolerance, so only the
        // asymmetric +0.5m cap stands between them and a +2m (clamped)
        // upward correction. A symmetric window would return 265.0 here.
        var gate = new Vector3(0f, 263.0f, 0f);
        var candidates = new[]
        {
            new Vector3(-3f, 265.3f, 1f),  // wall prop
            new Vector3(2f, 265.3f, -2f),  // wall prop
        };
        Assert.Equal(263.0f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_AcceptsFloorSlightlyAboveGateOrigin()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 10.4f, 0f),
            new Vector3(-3f, 10.4f, 1f),
        };
        Assert.Equal(10.4f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_MixedLevelNeighborhoodFallsBackToGateY()
    {
        // Stairs / ledges: candidates on different levels (spread beyond the
        // consensus tolerance) must not be blended into an arbitrary median
        // between them.
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 9.8f, 0f),
            new Vector3(-2f, 8.6f, 1f),
        };
        Assert.Equal(10f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void EstimateGroundY_FallsBackToGateYWithFewerThanTwoSamples()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[] { new Vector3(2f, 8.0f, 0f) };
        Assert.Equal(10f, GateGeometry.EstimateGroundY(gate, candidates), 3);
        Assert.Equal(10f, GateGeometry.EstimateGroundY(gate, new List<Vector3>()), 3);
    }

    [Fact]
    public void EstimateGroundY_ClampsCorrectionToMaxCorrection()
    {
        var gate = new Vector3(0f, 10f, 0f);
        var candidates = new[]
        {
            new Vector3(2f, 7.6f, 0f),
            new Vector3(-3f, 7.6f, 1f),
        };
        Assert.Equal(8.0f, GateGeometry.EstimateGroundY(gate, candidates), 3);
    }

    [Fact]
    public void GenerateYaws_IsDeterministicAndInRange()
    {
        var a = GateGeometry.GenerateYaws(755910001u, 4);
        var b = GateGeometry.GenerateYaws(755910001u, 4);
        Assert.Equal(a, b);
        Assert.Equal(4, a.Length);
        Assert.All(a, y => Assert.InRange(y, 0f, 360f));
        Assert.Contains(a, y => y != 0f);
    }

    [Fact]
    public void GenerateYaws_DrawsADistinctStreamFromArcOffsets()
    {
        // Same seed as a GenerateArcOffsets call: the yaw stream must not
        // replay the arc PRNG (which would correlate yaw with angle).
        var yaws = GateGeometry.GenerateYaws(42u, 2);
        var replayed = new Random(42u.GetHashCode());
        Assert.NotEqual(yaws[0], (float)(replayed.NextDouble() * 360.0));
    }

    [Fact]
    public void ResolveIsASide_MatchesAreaSides()
    {
        var sides = new Dictionary<string, (string, string)>
        {
            ["m10_00_00_00_AEG099_001_9000"] = ("zoneA", "zoneB"),
        };
        Assert.True(GateGeometry.ResolveIsASide("m10_00_00_00_AEG099_001_9000", "zoneA", sides));
        Assert.False(GateGeometry.ResolveIsASide("m10_00_00_00_AEG099_001_9000", "zoneB", sides));
        Assert.False(GateGeometry.ResolveIsASide("unknown_gate", "zoneA", sides));
    }

    // --- Warp anchors (death markers at warp exits) ---

    private const string SelliaMakeFrom = "AEG099_510 AEG004_592_2008 22.162 160.862 123.736 -37.5";

    private static MSBE.Part.Asset MakeAsset(string name, string model, uint entityId, Vector3 position) =>
        new() { Name = name, ModelName = model, EntityID = entityId, Position = position };

    private static MSBE MakeMsb(params MSBE.Part.Asset[] assets)
    {
        var msb = new MSBE();
        msb.Parts.Assets.AddRange(assets);
        return msb;
    }

    private static GateGeometry.WarpAnchor NoAnchor => new(0, null, null, null);

    [Fact]
    public void FindGateAsset_ByName()
    {
        var gate = MakeAsset("AEG099_002_9000", "AEG099_002", 755890001, Vector3.Zero);
        var msb = MakeMsb(MakeAsset("AEG099_090_9000", "AEG099_090", 1, Vector3.One), gate);
        Assert.Same(gate, GateGeometry.FindGateAsset(msb, "AEG099_002_9000", null));
    }

    [Fact]
    public void FindGateAsset_ByEntityIdEqualToName()
    {
        var gate = MakeAsset("AEG099_065_9000", "AEG099_065", 30001800, Vector3.Zero);
        var msb = MakeMsb(gate);
        Assert.Same(gate, GateGeometry.FindGateAsset(msb, "30001800", null));
    }

    [Fact]
    public void FindGateAsset_ByLocation()
    {
        // Ordina's sending gate: the warp is named after its arrival region
        // (15002600), the asset is fog.txt's Location (1048571500).
        var gate = MakeAsset("AEG099_510_9000", "AEG099_510", 1048571500, Vector3.Zero);
        var msb = MakeMsb(gate);
        var warp = new GateGeometry.WarpAnchor(1048571500, null, null, null);
        Assert.Same(gate, GateGeometry.FindGateAsset(msb, "15002600", warp));
        Assert.Null(GateGeometry.FindGateAsset(msb, "15002600", null));
    }

    [Fact]
    public void FindGateAsset_ByMakeFromPosition()
    {
        // FogMod builds a MakeFrom sending gate with an entity ID from its own
        // counter: only the model and the position identify it.
        var pos = new Vector3(22.162f, 160.862f, 123.736f);
        var gate = MakeAsset("AEG099_510_9500", "AEG099_510", 755890123, pos);
        var msb = MakeMsb(
            MakeAsset("AEG099_510_9501", "AEG099_510", 755890124, pos + new Vector3(1f, 0f, 0f)),
            MakeAsset("AEG099_090_9000", "AEG099_090", 1, pos),
            gate);
        var warp = new GateGeometry.WarpAnchor(0, "AEG099_510", pos, null);
        Assert.Same(gate, GateGeometry.FindGateAsset(msb, "1050391960", warp));
    }

    [Fact]
    public void FindGateAsset_WarpWithoutAnchorData_ReturnsNull()
    {
        // Neither field: the shape of a map-splits arrival such as Ordina's
        // 1048571960 (the lookup leaves those out).
        var msb = MakeMsb(MakeAsset("AEG099_510_9000", "AEG099_510", 1048571500, Vector3.Zero));
        Assert.Null(GateGeometry.FindGateAsset(msb, "1048571960", NoAnchor));
    }

    [Fact]
    public void FindGateAsset_NameAndEntityIdComeBeforeTheWarpAnchor()
    {
        var anchor = MakeAsset("AEG099_510_9000", "AEG099_510", 1048571500, Vector3.Zero);
        var warp = new GateGeometry.WarpAnchor(1048571500, null, null, null);
        var named = MakeAsset("15002600", "AEG099_090", 1, Vector3.One);
        Assert.Same(named, GateGeometry.FindGateAsset(MakeMsb(anchor, named), "15002600", warp));
        var byId = MakeAsset("AEG099_065_9000", "AEG099_065", 15002600, Vector3.One);
        Assert.Same(byId, GateGeometry.FindGateAsset(MakeMsb(anchor, byId), "15002600", warp));
    }

    [Fact]
    public void FindGateAsset_MakeFromComesBeforeLocation()
    {
        // FogMod builds the MakeFrom asset in place of any Location asset.
        var pos = new Vector3(22.162f, 160.862f, 123.736f);
        var location = MakeAsset("AEG099_510_9000", "AEG099_510", 1050391500, Vector3.Zero);
        var built = MakeAsset("AEG099_510_9500", "AEG099_510", 755890123, pos);
        var warp = new GateGeometry.WarpAnchor(1050391500, "AEG099_510", pos, null);
        Assert.Same(built, GateGeometry.FindGateAsset(MakeMsb(location, built), "1050391960", warp));
    }

    [Fact]
    public void FindGateAsset_MakeFromAssetMissing_ReturnsNull()
    {
        var msb = MakeMsb(MakeAsset("AEG099_090_9000", "AEG099_090", 1, Vector3.Zero));
        var warp = new GateGeometry.WarpAnchor(0, "AEG099_510", new Vector3(22.162f, 160.862f, 123.736f), null);
        Assert.Null(GateGeometry.FindGateAsset(msb, "1050391960", warp));
    }

    [Fact]
    public void BuildWarpAnchorLookup_ReadsLocationMakeFromAndBackportalYaw()
    {
        var ann = new AnnotationData
        {
            Entrances = new List<AnnotationData.Entrance>(),
            Warps = new List<AnnotationData.Entrance>
            {
                new()
                {
                    Name = "15002600", ID = 15002600, Area = "m60_48_57_00", Location = 1048571500,
                    Tags = "unique legacy",
                    ASide = new AnnotationData.Side { Area = "snowfield" },
                    BSide = new AnnotationData.Side { Area = "haligtree" },
                },
                new()
                {
                    Name = "1050391960", ID = 1050391960, Area = "m60_50_38_00", MakeFrom = SelliaMakeFrom,
                    Tags = "fortressonly selfwarp legacy",
                    ASide = new AnnotationData.Side { Area = "caelid_sellia" },
                    BSide = new AnnotationData.Side { Area = "caelid_sellia" },
                },
                new()
                {
                    Name = "41022890", ID = 41022890, Area = "m41_02_00_00", Location = 41021890,
                    Tags = "backportal",
                    ASide = new AnnotationData.Side
                    {
                        Area = "charo_gaol_boss", CustomWarp = "m41_02_00_00 157.661 20.095 -20.043 138.458",
                    },
                    BSide = new AnnotationData.Side { Area = "charo_gaol" },
                },
                new()
                {
                    // Made up: no fog.txt warp but a return portal has a
                    // CustomWarp today; another warp's is not its front.
                    Name = "99990000", ID = 99990000, Area = "m30_00_00_00", Location = 30001500,
                    Tags = "unique",
                    ASide = new AnnotationData.Side
                    {
                        Area = "a", CustomWarp = "m30_00_00_00 1.0 2.0 3.0 45.0",
                    },
                    BSide = new AnnotationData.Side { Area = "b" },
                },
                new()
                {
                    // A map-splits arrival (MapSplitsInjector): no Location, no MakeFrom.
                    Name = "1048571960", ID = 1048571960, Area = "m60_48_57_00",
                    Tags = "opensplit",
                    ASide = new AnnotationData.Side
                    {
                        Area = "snowfield", CustomWarp = "m60_48_57_00 1.0 2.0 3.0 45.0",
                    },
                    BSide = new AnnotationData.Side { Area = "ordina" },
                },
            },
        };

        var saved = CultureInfo.CurrentCulture;
        Dictionary<string, GateGeometry.WarpAnchor> lookup;
        try
        {
            CultureInfo.CurrentCulture = new CultureInfo("fr-FR");
            lookup = GateGeometry.BuildWarpAnchorLookup(ann);
        }
        finally
        {
            CultureInfo.CurrentCulture = saved;
        }

        Assert.Equal(new GateGeometry.WarpAnchor(1048571500, null, null, null), lookup["m60_48_57_00_15002600"]);
        var sellia = lookup["m60_50_38_00_1050391960"];
        Assert.Equal("AEG099_510", sellia.MakeFromModel);
        Assert.Equal(new Vector3(22.162f, 160.862f, 123.736f), sellia.MakeFromPosition);
        Assert.Null(sellia.FrontYaw);
        // A return portal's CustomWarp yaw is an arrival rotation, which faces
        // away from the arena: the portal's front is that yaw plus 180.
        Assert.Equal(318.458f, lookup["m41_02_00_00_41022890"].FrontYaw!.Value, 3);
        Assert.Null(lookup["m30_00_00_00_99990000"].FrontYaw);
        Assert.False(lookup.ContainsKey("m60_48_57_00_1048571960"));
    }

    [Fact]
    public void ArcCenterDeg_FogGateFollowsTheSide()
    {
        Assert.Equal(180f, GateGeometry.ArcCenterDeg(true, 30f, null));
        Assert.Equal(0f, GateGeometry.ArcCenterDeg(false, 30f, null));
    }

    [Fact]
    public void ArcCenterDeg_WarpFacesTheAssetFrontUnlessGivenOne()
    {
        // A warp is used from its asset's front (the arena side of 51 of the 62
        // vanilla return portals), whichever side its exit area is on.
        var plain = new GateGeometry.WarpAnchor(30021840, null, null, null);
        Assert.Equal(0f, GateGeometry.ArcCenterDeg(true, 30f, plain));
        var turned = new GateGeometry.WarpAnchor(41021890, null, null, 318.458f);
        Assert.Equal(288.458f, GateGeometry.ArcCenterDeg(true, 30f, turned), 3);
    }

    // --- Overworld parent tiles (LOD _01/_02 MSBs) ---

    [Fact]
    public void ParentTiles_SmallOverworldTileHasItsTwoLodParents()
    {
        // Radahn's return portal: warp in m60_52_38_00, asset in m60_13_09_02.
        Assert.Equal(new[] { "m60_26_19_01", "m60_13_09_02" }, GateGeometry.ParentTiles("m60_52_38_00"));
        Assert.Equal(new[] { "m61_23_22_01", "m61_11_11_02" }, GateGeometry.ParentTiles("m61_46_45_00"));
    }

    [Fact]
    public void ParentTiles_NoneOutsideSmallOverworldTiles()
    {
        Assert.Empty(GateGeometry.ParentTiles("m30_02_00_00"));
        Assert.Empty(GateGeometry.ParentTiles("m60_26_19_01"));
        Assert.Empty(GateGeometry.ParentTiles("m60_13_09_02"));
        // Alternate small tiles (last field 10) are not searched by FogRando either.
        Assert.Empty(GateGeometry.ParentTiles("m60_52_38_10"));
    }

    [Fact]
    public void TileOffset_MovesParentTileCoordinatesIntoTheSmallTile()
    {
        // Fire Giant's grace asset 1054531950 sits in m60_13_13_02 at
        // (106.23, 1969.47, -149.11); in m60_54_53_00 coordinates the same point
        // is (-21.77, 1969.47, -21.11), where the small tile's bonfire enemy is.
        var offset = GateGeometry.TileOffset("m60_13_13_02", "m60_54_53_00");
        var moved = new Vector3(106.23f, 1969.47f, -149.11f) + offset;
        Assert.Equal(-21.77f, moved.X, 3);
        Assert.Equal(1969.47f, moved.Y, 3);
        Assert.Equal(-21.11f, moved.Z, 3);
        // _01 parents are centered 128 m in.
        Assert.Equal(new Vector3(128f, 0f, -128f), GateGeometry.TileOffset("m60_24_28_01", "m60_48_57_00"));
    }
}
