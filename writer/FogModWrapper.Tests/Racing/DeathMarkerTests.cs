using System.Numerics;
using FogMod;
using FogModWrapper.Common;
using FogModWrapper.Models;
using FogModWrapper.Racing;
using SoulsFormats;
using Xunit;

namespace FogModWrapper.Tests.Racing;

public class DeathMarkerTests
{
    [Fact]
    public void DetachVisibilityGroups_ZeroesGroupsAndPreservesScalars()
    {
        // MSBE's UnkStruct1.DeepCopy only clones CollisionMask: a cloned
        // bloodstain SHARES the base asset's DisplayGroups/DrawGroups arrays,
        // so a restrictive inherited DisplayGroups (e.g. an interior prop's
        // display cell, found on Fort of Reprimand's chapel props) culls the
        // marker and its SFX. Detaching must zero both group arrays (the
        // profile every working map's bloodstains ship with) while keeping
        // the scalar display-condition fields.
        var baseAsset = new MSBE.Part.Asset();
        baseAsset.Unk1.DisplayGroups[0] = 0x10;
        baseAsset.Unk1.DrawGroups[0] = 0x8;
        baseAsset.Unk1.CollisionMask[0] = 0x4;
        baseAsset.Unk1.CollisionMask[31] = 0x2;
        baseAsset.Unk1.Condition1 = 3;
        baseAsset.Unk1.Condition2 = 1;
        baseAsset.Unk1.UnkC2 = 5;
        baseAsset.Unk1.UnkC3 = 7;
        baseAsset.Unk1.UnkC4 = -1;
        baseAsset.Unk1.UnkC6 = 9;

        var clone = (MSBE.Part.Asset)baseAsset.DeepCopy();
        MsbHelper.DetachVisibilityGroups(clone);

        Assert.All(clone.Unk1.DisplayGroups, g => Assert.Equal(0u, g));
        Assert.All(clone.Unk1.DrawGroups, g => Assert.Equal(0u, g));
        Assert.Equal(0x4u, clone.Unk1.CollisionMask[0]);
        Assert.Equal(0x2u, clone.Unk1.CollisionMask[31]);
        Assert.Equal(3, clone.Unk1.Condition1);
        Assert.Equal(1, clone.Unk1.Condition2);
        Assert.Equal(5, clone.Unk1.UnkC2);
        Assert.Equal(7, clone.Unk1.UnkC3);
        Assert.Equal(-1, clone.Unk1.UnkC4);
        Assert.Equal(9, clone.Unk1.UnkC6);

        // The base asset keeps its own values: the clone no longer aliases
        // its arrays.
        Assert.Equal(0x10u, baseAsset.Unk1.DisplayGroups[0]);
        Assert.Equal(0x8u, baseAsset.Unk1.DrawGroups[0]);
    }

    [Fact]
    public void GenerateOffsets_BSide_PlacesInFrontOfGate()
    {
        // BSide (isASide=false): arc centered at 0 degrees (gate's facing direction).
        // The ASide warp region is in the facing direction, but the player stands
        // on the opposite side to trigger it. So BSide placement = facing direction.
        // Gate facing +Z (rotY=0), so BSide offsets should have positive Z.
        // Death marker constants (BLOODSTAINS_PER_GATE=3, MIN/MAX_RADIUS, Y_OFFSET)
        // are private to DeathMarkerInjector; hardcoded here like GateGeometryTests.
        var offsets = GateGeometry.GenerateArcOffsets(100, 0f, 0f, 3, 1.5f, 3.0f, 0.13f);

        Assert.Equal(3, offsets.Length);
        foreach (var offset in offsets)
        {
            Assert.True(offset.Z > 0, $"BSide offset Z should be positive (facing direction), got {offset.Z}");
        }
    }

    [Fact]
    public void GenerateOffsets_ASide_PlacesBehindGate()
    {
        // ASide (isASide=true): arc centered at 180 degrees (opposite gate facing).
        // Gate facing +Z (rotY=0), so ASide offsets should have negative Z.
        var offsets = GateGeometry.GenerateArcOffsets(100, 0f, 180f, 3, 1.5f, 3.0f, 0.13f);

        Assert.Equal(3, offsets.Length);
        foreach (var offset in offsets)
        {
            Assert.True(offset.Z < 0, $"ASide offset Z should be negative (opposite facing), got {offset.Z}");
        }
    }

    [Fact]
    public void GenerateOffsets_ASide_And_BSide_AreOnOppositeSides()
    {
        uint entityId = 42;
        float rotY = 45f; // arbitrary rotation

        var aSideOffsets = GateGeometry.GenerateArcOffsets(entityId, rotY, 180f, 3, 1.5f, 3.0f, 0.13f);
        var bSideOffsets = GateGeometry.GenerateArcOffsets(entityId, rotY, 0f, 3, 1.5f, 3.0f, 0.13f);

        // Compute centroid of each set
        var aCentroid = Average(aSideOffsets);
        var bCentroid = Average(bSideOffsets);

        // The centroids should be on opposite sides of the gate (dot product of
        // their XZ directions should be negative).
        float dot = aCentroid.X * bCentroid.X + aCentroid.Z * bCentroid.Z;
        Assert.True(dot < 0, $"ASide and BSide centroids should be on opposite sides, dot={dot}");
    }

    [Fact]
    public void ParseGateFullName_SplitsCorrectly()
    {
        var (mapId, partName) = GateGeometry.ParseGateFullName("m10_00_00_00_AEG099_002_9000");
        Assert.Equal("m10_00_00_00", mapId);
        Assert.Equal("AEG099_002_9000", partName);
    }

    private static Vector3 Average(Vector3[] vectors)
    {
        var sum = Vector3.Zero;
        foreach (var v in vectors)
            sum += v;
        return sum / vectors.Length;
    }

    [Fact]
    public void PlanAllocations_AssignsContiguousDisjointBlocks()
    {
        var plans = DeathMarkerInjector.PlanAllocations(new[]
        {
            (MapId: "m10_00_00_00", SpecCount: 3, DistinctFlagCount: 2),
            (MapId: "m11_00_00_00", SpecCount: 5, DistinctFlagCount: 1),
            (MapId: "m12_00_00_00", SpecCount: 1, DistinctFlagCount: 1),
        });

        Assert.Equal(3, plans.Count);
        // Entity IDs start above FogMod's range and advance by SpecCount.
        Assert.Equal(755900000u, plans[0].EntityIdBase);
        Assert.Equal(755900003u, plans[1].EntityIdBase);
        Assert.Equal(755900008u, plans[2].EntityIdBase);
        // Event offsets advance by DistinctFlagCount (one event per flag per map).
        Assert.Equal(0, plans[0].EventOffsetBase);
        Assert.Equal(2, plans[1].EventOffsetBase);
        Assert.Equal(3, plans[2].EventOffsetBase);
        Assert.Equal("m11_00_00_00", plans[1].MapId);
    }

    [Fact]
    public void PlanAllocations_ThrowsWhenEventBudgetExceeded()
    {
        var maps = Enumerable.Range(0, SpeedFogIds.DeathMarkerEvents.Capacity + 1)
            .Select(i => (MapId: $"m{i:D2}_00_00_00", SpecCount: 1, DistinctFlagCount: 1));

        var ex = Assert.Throws<InvalidOperationException>(
            () => DeathMarkerInjector.PlanAllocations(maps));
        Assert.Contains("budget", ex.Message);
    }

    [Fact]
    public void PlanAllocations_AcceptsExactlyFullEventBudget()
    {
        var maps = Enumerable.Range(0, SpeedFogIds.DeathMarkerEvents.Capacity)
            .Select(i => (MapId: $"m{i:D2}_00_00_00", SpecCount: 1, DistinctFlagCount: 1));

        var plans = DeathMarkerInjector.PlanAllocations(maps);

        Assert.Equal(SpeedFogIds.DeathMarkerEvents.Capacity, plans.Count);
    }

    [Fact]
    public void PlanAllocations_EmptyInputYieldsEmptyPlan()
    {
        Assert.Empty(DeathMarkerInjector.PlanAllocations(
            Array.Empty<(string, int, int)>()));
    }

    // --- Exit collection (warp exits carry their anchor) ---

    private const string FogGate = "m10_00_00_00_AEG099_002_9000";
    private const string OrdinaSendingGate = "m60_48_57_00_15002600";

    private static Connection Exit(string exitArea, string exitGate, int flagId) =>
        new() { ExitArea = exitArea, ExitGate = exitGate, EntranceArea = "next", EntranceGate = "m99_00_00_00_AEG099_001_9000", FlagId = flagId };

    [Fact]
    public void CollectExitGatesByMap_CarriesWarpAnchorAndSide()
    {
        var connections = new List<Connection>
        {
            Exit("stormveil", FogGate, 100),
            Exit("ordina", OrdinaSendingGate, 101),
        };
        var eventMap = new Dictionary<string, string> { ["100"] = "c1", ["101"] = "c1" };
        var deathFlags = new Dictionary<string, List<int>> { ["c1"] = new() { 1, 2, 3 } };
        var gateSides = new Dictionary<string, (string, string)>
        {
            [FogGate] = ("stormveil", "limgrave"),
            [OrdinaSendingGate] = ("ordina", "haligtree"),
        };
        var ordinaAnchor = new GateGeometry.WarpAnchor(1048571500, null, null, null);
        var warpAnchors = new Dictionary<string, GateGeometry.WarpAnchor> { [OrdinaSendingGate] = ordinaAnchor };

        var specs = DeathMarkerInjector.CollectExitGatesByMap(
            connections, eventMap, deathFlags, gateSides, warpAnchors);

        var fog = specs["m10_00_00_00"];
        Assert.Equal(3, fog.Count);
        Assert.All(fog, s => Assert.Null(s.Warp));
        Assert.All(fog, s => Assert.True(s.IsASide));
        var warp = specs["m60_48_57_00"];
        Assert.Equal(3, warp.Count);
        Assert.All(warp, s => Assert.Equal("15002600", s.PartName));
        Assert.All(warp, s => Assert.Equal(ordinaAnchor, s.Warp));
    }

    [Fact]
    public void CollectExitGatesByMap_SameGateBothSides_KeepsOwnSide()
    {
        var connections = new List<Connection>
        {
            Exit("zoneA", FogGate, 100),
            Exit("zoneB", FogGate, 200),
        };
        var eventMap = new Dictionary<string, string> { ["100"] = "c1", ["200"] = "c2" };
        var deathFlags = new Dictionary<string, List<int>>
        {
            ["c1"] = new() { 1, 2, 3 },
            ["c2"] = new() { 4, 5, 6 },
        };
        var gateSides = new Dictionary<string, (string, string)> { [FogGate] = ("zoneA", "zoneB") };

        var specs = DeathMarkerInjector.CollectExitGatesByMap(
            connections, eventMap, deathFlags, gateSides, new Dictionary<string, GateGeometry.WarpAnchor>());

        var map = specs["m10_00_00_00"];
        Assert.Equal(6, map.Count);
        Assert.All(map.Where(s => s.DeathFlag <= 3), s => Assert.True(s.IsASide));
        Assert.All(map.Where(s => s.DeathFlag >= 4), s => Assert.False(s.IsASide));
    }

    [Fact]
    public void CollectExitGatesByMap_PutsFogGatesBeforeWarps()
    {
        // A map's markers take its entity IDs and part names in spec order:
        // fog gates first, so a warp exit added to a map never renumbers the
        // fog gate markers it already had.
        const string ordinaFog = "m60_48_57_00_AEG099_001_9000";
        var connections = new List<Connection>
        {
            Exit("ordina", OrdinaSendingGate, 100),
            Exit("ordina", ordinaFog, 101),
        };
        var eventMap = new Dictionary<string, string> { ["100"] = "c1", ["101"] = "c2" };
        var deathFlags = new Dictionary<string, List<int>>
        {
            ["c1"] = new() { 1, 2, 3 },
            ["c2"] = new() { 4, 5, 6 },
        };
        var warpAnchors = new Dictionary<string, GateGeometry.WarpAnchor>
        {
            [OrdinaSendingGate] = new(1048571500, null, null, null),
        };

        var specs = DeathMarkerInjector.CollectExitGatesByMap(
            connections, eventMap, deathFlags, new Dictionary<string, (string, string)>(), warpAnchors);

        Assert.Equal(
            new[] { "AEG099_001_9000", "AEG099_001_9000", "AEG099_001_9000", "15002600", "15002600", "15002600" },
            specs["m60_48_57_00"].Select(s => s.PartName));
        Assert.Equal(new[] { 4, 5, 6, 1, 2, 3 }, specs["m60_48_57_00"].Select(s => s.DeathFlag));
    }

    // --- Marker positions ---

    private static List<DeathMarkerInjector.BloodstainSpec> Tiers(
        string partName, int firstFlag, GateGeometry.WarpAnchor? warp, bool isASide = false) =>
        Enumerable.Range(0, 3)
            .Select(t => new DeathMarkerInjector.BloodstainSpec(partName, firstFlag + t, t, isASide, warp))
            .ToList();

    private static IEnumerable<Vector3> LoneArc(Vector3 position, uint seed, float yaw, float center) =>
        GateGeometry.GenerateArcOffsets(seed, yaw, center, 3, 1.5f, 3.0f, 0.13f).Select(o => position + o);

    [Fact]
    public void PlanMarkerPositions_LoneGateKeepsItsThreeSectorArc()
    {
        var position = new Vector3(10f, 5f, -20f);
        var gate = new DeathMarkerInjector.AnchoredGate(
            "AEG099_002_9000", position, 30f, 755890001, Tiers("AEG099_002_9000", 1, null));

        var positions = DeathMarkerInjector.PlanMarkerPositions(new[] { gate });

        // The arc every fog gate had before warps got markers: 3 sectors,
        // seeded on the gate's entity ID, 1.5-3 m, 0.13 m up.
        Assert.Equal(LoneArc(position, 755890001, 30f, 0f), positions.Single());
    }

    [Fact]
    public void PlanMarkerPositions_GateExitedFromBothSidesKeepsTwoArcs()
    {
        // About 15 fog gates per seed are exits from both of their areas: one
        // arc per side, each the lone 3-sector arc.
        var position = new Vector3(10f, 5f, -20f);
        var specs = Tiers("AEG099_002_9000", 1, null, isASide: true)
            .Concat(Tiers("AEG099_002_9000", 4, null, isASide: false)).ToList();
        var gate = new DeathMarkerInjector.AnchoredGate("AEG099_002_9000", position, 30f, 755890001, specs);

        var positions = DeathMarkerInjector.PlanMarkerPositions(new[] { gate }).Single();

        Assert.Equal(LoneArc(position, 755890001, 30f, 180f), positions.Take(3));
        Assert.Equal(LoneArc(position, 755890001, 30f, 0f), positions.Skip(3));
    }

    [Fact]
    public void PlanMarkerPositions_DifferentAssetsAtOnePositionKeepTheirOwnArcs()
    {
        // Only exits anchored on one asset share an arc: two assets that
        // happen to sit at the same spot keep their own yaw and seed.
        var position = new Vector3(1f, 2f, 3f);
        var first = new DeathMarkerInjector.AnchoredGate(
            "AEG099_001_9000", position, 0f, 755890001, Tiers("AEG099_001_9000", 1, null));
        var second = new DeathMarkerInjector.AnchoredGate(
            "AEG099_001_9001", position, 90f, 755890002, Tiers("AEG099_001_9001", 4, null));

        var positions = DeathMarkerInjector.PlanMarkerPositions(new[] { first, second });

        Assert.Equal(LoneArc(position, 755890001, 0f, 0f), positions[0]);
        Assert.Equal(LoneArc(position, 755890002, 90f, 0f), positions[1]);
    }

    [Fact]
    public void PlanMarkerPositions_ExitsSharingAnAssetSplitTheArc()
    {
        // An evergaol's stone is the Location of both its entry warp and its
        // return: the two exits would draw the same three spots. They split one
        // arc of six 20-degree sectors instead, tier t of exit i in sector 2t + i.
        var stone = new GateGeometry.WarpAnchor(1042371805, null, null, null);
        var entry = new DeathMarkerInjector.AnchoredGate(
            "1042372805", Vector3.Zero, 0f, 1042371805, Tiers("1042372805", 1, stone));
        var back = new DeathMarkerInjector.AnchoredGate(
            "1042372806", Vector3.Zero, 0f, 1042371805, Tiers("1042372806", 4, stone));

        var positions = DeathMarkerInjector.PlanMarkerPositions(new[] { entry, back });

        // Yaw 0 and arc center 0: the arc spans -60 to +60 degrees around +Z.
        static int Sector(Vector3 p) =>
            (int)MathF.Floor((MathF.Atan2(p.X, p.Z) * 180f / MathF.PI + 60f) / 20f);
        Assert.Equal(new[] { 0, 2, 4 }, positions[0].Select(Sector));
        Assert.Equal(new[] { 1, 3, 5 }, positions[1].Select(Sector));
    }

    [Fact]
    public void Inject_WithoutDeathFlags_DoesNotReadWarps()
    {
        // The warp anchors are read only for a seed that places markers: a
        // fog.txt warp the lookup cannot parse must not fail any other seed.
        var ann = new AnnotationData
        {
            Entrances = new List<AnnotationData.Entrance>(),
            Warps = new List<AnnotationData.Entrance>
            {
                new() { Name = "1", ID = 1, Area = "m60_00_00_00", MakeFrom = "AEG099_510 broken" },
            },
        };
        Assert.Throws<InvalidDataException>(() => GateGeometry.BuildWarpAnchorLookup(ann));

        DeathMarkerInjector.Inject(
            "", "", new List<Connection>(), null!, new Dictionary<string, string>(),
            new Dictionary<string, List<int>>(), new Dictionary<string, (string, string)>(), ann);
    }
}
