using System.Numerics;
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
}
