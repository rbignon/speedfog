using System.Numerics;
using FogMod;
using FogModWrapper.Common;
using FogModWrapper.Models;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Racing;

/// <summary>
/// Places bloodstain visual markers near the exits that lead to dangerous zones.
///
/// Only exit gates (the fog or warp the player sees before entering a zone)
/// receive bloodstains, not entrance gates inside the destination zone. This
/// gives a clear signal: "deaths have occurred beyond this exit". A warp exit
/// (return portal, sending gate, coffin...) is anchored on its fog.txt asset
/// through <see cref="GateGeometry.FindGateAsset"/>.
///
/// Requires death flags (from racing mod). When deathFlags is empty, no
/// bloodstains are placed. Each bloodstain is controlled by a per-cluster
/// death flag via a dedicated EMEVD event that waits for the flag.
///
/// For each exit gate, up to 3 AEG099_090 anchor assets are placed in a 120-degree
/// arc in front of the gate, with a red glow SFX (DummyPoly 100, SfxID 42).
/// See docs/death-markers.md for the full design.
/// </summary>
public static class DeathMarkerInjector
{
    private const string BLOODSTAIN_MODEL = "AEG099_090";
    private const int SFX_DUMMY_POLY = 100;
    private const int SFX_ID = 42;

    private const int BLOODSTAINS_PER_GATE = 3;
    private const float MIN_RADIUS = 1.5f;
    private const float MAX_RADIUS = 3.0f;
    private const float Y_OFFSET = 0.13f;

    private static readonly int DEATH_MARKER_EVENT_BASE = SpeedFogIds.DeathMarkerEvents.Base;

    internal readonly struct BloodstainSpec
    {
        public readonly string PartName;
        public readonly int DeathFlag;
        public readonly int TierIndex;  // 0=low, 1=med, 2=high
        public readonly bool IsASide;   // true = approach from ASide (gate facing direction)
        public readonly GateGeometry.WarpAnchor? Warp;  // fog.txt warp exits only

        public BloodstainSpec(
            string partName, int deathFlag, int tierIndex, bool isASide, GateGeometry.WarpAnchor? warp)
        {
            PartName = partName;
            DeathFlag = deathFlag;
            TierIndex = tierIndex;
            IsASide = isASide;
            Warp = warp;
        }
    }

    /// <summary>
    /// Inject bloodstain visual markers at the exit gates of the DAG, fog gates
    /// and warps. Requires deathFlags to be non-empty; returns immediately otherwise.
    /// Each bloodstain is controlled by a per-cluster death flag via a dedicated
    /// EMEVD event. gateSides maps gate FullName to (ASideArea, BSideArea) from
    /// fog.txt, used to determine which side of the gate the bloodstains are on.
    /// The warp anchors (where each warp's asset is) are read from ann only
    /// past the death flag check, so a seed without markers never parses them.
    /// Maps are processed in parallel (independent MSB/EMEVD files); entity and
    /// event IDs are pre-partitioned per map so the output stays deterministic.
    /// </summary>
    internal static void Inject(
        string modDir, string gameDir,
        List<Connection> connections, Events events,
        Dictionary<string, string> eventMap,
        Dictionary<string, List<int>> deathFlags,
        Dictionary<string, (string ASideArea, string BSideArea)> gateSides,
        AnnotationData ann)
    {
        if (deathFlags.Count == 0)
        {
            Console.WriteLine("No death flags provided, skipping death markers.");
            return;
        }

        Console.WriteLine("Injecting death markers at exit gates...");
        var warpAnchors = GateGeometry.BuildWarpAnchorLookup(ann);

        var specsByMap = CollectExitGatesByMap(connections, eventMap, deathFlags, gateSides, warpAnchors);
        var work = specsByMap.ToList();
        var plans = PlanAllocations(work.Select(kv =>
            (kv.Key, kv.Value.Count, kv.Value.Select(s => s.DeathFlag).Distinct().Count())));

        int totalAssets = 0;
        int totalMaps = 0;

        MsbHelper.ForEachWithBufferedLogs(work.Zip(plans), (pair, log) =>
        {
            var (mapId, specs) = pair.First;
            var plan = pair.Second;
            int count = InjectMap(
                modDir, gameDir, events, mapId, specs,
                plan.EntityIdBase, plan.EventOffsetBase, log);
            if (count > 0)
            {
                Interlocked.Add(ref totalAssets, count);
                Interlocked.Increment(ref totalMaps);
            }
        });

        Console.WriteLine($"  Placed {totalAssets} bloodstain markers across {totalMaps} maps");
    }

    /// <summary>
    /// An exit gate whose anchor asset was found: where its markers go around
    /// (the asset's position in the exit's map, its yaw, its entity ID as the
    /// placement seed) and its specs.
    /// </summary>
    internal sealed record AnchoredGate(
        string PartName, Vector3 Position, float Yaw, uint SeedId, IReadOnlyList<BloodstainSpec> Specs);

    // One arc of markers: an anchor asset (position, yaw, seed) and an arc center.
    private readonly record struct ArcKey(Vector3 Position, float Yaw, uint Seed, float Center);

    /// <summary>
    /// The position of every spec's marker, per gate and in spec order. An arc
    /// is one anchor asset (position, yaw and seed) and one arc center, so a
    /// gate exited from both sides has two; each arc has 3 sectors per exit
    /// drawn on it: a lone exit keeps the 3 x 40-degree arc, and the n exits
    /// anchored on one asset (an evergaol's entry warp and its return, the
    /// Grand Lift of Rold's two destinations) split one arc of 3n sectors, tier
    /// t of exit i in sector t*n + i, instead of drawing the same three spots.
    /// </summary>
    internal static Vector3[][] PlanMarkerPositions(IReadOnlyList<AnchoredGate> gates)
    {
        ArcKey Arc(AnchoredGate gate, BloodstainSpec spec) =>
            new(gate.Position, gate.Yaw, gate.SeedId, GateGeometry.ArcCenterDeg(spec.IsASide, gate.Yaw, spec.Warp));

        var exitsByArc = new Dictionary<ArcKey, List<string>>();
        foreach (var gate in gates)
        {
            foreach (var spec in gate.Specs)
            {
                var arc = Arc(gate, spec);
                if (!exitsByArc.TryGetValue(arc, out var exits))
                    exitsByArc[arc] = exits = new List<string>();
                if (!exits.Contains(gate.PartName))
                    exits.Add(gate.PartName);
            }
        }

        var offsetsByArc = new Dictionary<ArcKey, Vector3[]>();
        var positions = new Vector3[gates.Count][];
        for (int g = 0; g < gates.Count; g++)
        {
            var gate = gates[g];
            positions[g] = new Vector3[gate.Specs.Count];
            for (int s = 0; s < gate.Specs.Count; s++)
            {
                var arc = Arc(gate, gate.Specs[s]);
                var exits = exitsByArc[arc];
                if (!offsetsByArc.TryGetValue(arc, out var offsets))
                {
                    offsets = GateGeometry.GenerateArcOffsets(
                        arc.Seed, arc.Yaw, arc.Center,
                        BLOODSTAINS_PER_GATE * exits.Count, MIN_RADIUS, MAX_RADIUS, Y_OFFSET);
                    offsetsByArc[arc] = offsets;
                }
                int sector = (gate.Specs[s].TierIndex % BLOODSTAINS_PER_GATE) * exits.Count + exits.IndexOf(gate.PartName);
                positions[g][s] = gate.Position + offsets[sector];
            }
        }
        return positions;
    }

    internal sealed record MapAllocation(string MapId, uint EntityIdBase, int EventOffsetBase);

    /// <summary>
    /// Partition the entity ID and event ID spaces per map, in map order,
    /// so parallel processing cannot change the generated IDs. Each map gets
    /// one entity ID per spec and one event slot per distinct death flag
    /// (upper bounds: specs skipped for missing gates leave unused gaps).
    /// Throws upfront when the summed event slots exceed the range budget.
    /// </summary>
    internal static List<MapAllocation> PlanAllocations(
        IEnumerable<(string MapId, int SpecCount, int DistinctFlagCount)> maps)
    {
        // Entity IDs start above FogMod's range to avoid collisions without
        // scanning MSBs. FogMod allocates from SpeedFogIds.FogModEntityMin
        // (755890000) and uses far fewer than the 10000 available IDs in a
        // typical DAG.
        uint entityBase = SpeedFogIds.DeathMarkerEntityBase;
        int eventBase = 0;
        var plans = new List<MapAllocation>();
        foreach (var (mapId, specCount, distinctFlagCount) in maps)
        {
            plans.Add(new MapAllocation(mapId, entityBase, eventBase));
            entityBase += (uint)specCount;
            eventBase += distinctFlagCount;
        }
        if (eventBase > SpeedFogIds.DeathMarkerEvents.Capacity)
        {
            throw new InvalidOperationException(
                $"Death marker event budget exceeded: {eventBase} events " +
                $"(max {SpeedFogIds.DeathMarkerEvents.Capacity}, " +
                $"next range starts at {SpeedFogIds.DeathMarkerEvents.End})");
        }
        return plans;
    }

    /// <summary>
    /// One spec per (exit gate, death flag tier) of the connections whose
    /// destination cluster has death flags, grouped by the exit gate's map.
    /// A warp exit's spec carries its fog.txt anchor. Within a map, the specs
    /// without a warp anchor (fog gates) come before the others (each kind in
    /// connection order): markers take the map's entity IDs and part names in
    /// spec order, so the warp markers never renumber the fog gate markers a
    /// map would have without them.
    /// </summary>
    internal static Dictionary<string, List<BloodstainSpec>> CollectExitGatesByMap(
        List<Connection> connections,
        Dictionary<string, string> eventMap,
        Dictionary<string, List<int>> deathFlags,
        Dictionary<string, (string ASideArea, string BSideArea)> gateSides,
        Dictionary<string, GateGeometry.WarpAnchor> warpAnchors)
    {
        var result = new Dictionary<string, List<BloodstainSpec>>();

        foreach (var conn in connections)
        {
            if (!eventMap.TryGetValue(conn.FlagId.ToString(), out var clusterId))
                continue;
            if (!deathFlags.TryGetValue(clusterId, out var flags))
                continue;

            // Only place bloodstains at the exit gate (the fog the player sees
            // before entering the dangerous zone), not at the entrance gate inside
            // the destination zone.
            var (mapId, partName) = GateGeometry.ParseGateFullName(conn.ExitGate);
            bool isASide = GateGeometry.ResolveIsASide(conn.ExitGate, conn.ExitArea, gateSides);
            var warp = warpAnchors.GetValueOrDefault(conn.ExitGate);

            if (!result.TryGetValue(mapId, out var specs))
            {
                specs = new List<BloodstainSpec>();
                result[mapId] = specs;
            }

            for (int tier = 0; tier < flags.Count; tier++)
            {
                if (!specs.Any(s => s.PartName == partName && s.DeathFlag == flags[tier]))
                    specs.Add(new BloodstainSpec(partName, flags[tier], tier, isASide, warp));
            }
        }

        // OrderBy is stable: each kind keeps its connection order.
        return result.ToDictionary(kv => kv.Key, kv => kv.Value.OrderBy(s => s.Warp != null).ToList());
    }

    /// <summary>
    /// Inject bloodstain markers for a single map.
    /// Each bloodstain is activated only when its death flag is set.
    /// Entity IDs grouped by death flag produce one EMEVD event per (flag, map) pair.
    /// Runs on a worker thread: log via <paramref name="log"/> (flushed grouped
    /// per map), IDs come from the map's pre-allocated block.
    /// </summary>
    private static int InjectMap(
        string modDir, string gameDir, Events events,
        string mapId, List<BloodstainSpec> specs, uint nextEntityId, int eventOffset,
        Action<string> log)
    {
        var msbFileName = $"{mapId}.msb.dcx";
        var msbPath = MsbHelper.FindMsbPath(modDir, msbFileName) ?? MsbHelper.FindMsbPath(gameDir, msbFileName);
        if (msbPath == null)
        {
            log($"  Warning: {msbFileName} not found, skipping death markers for {mapId}");
            return 0;
        }

        var msb = MSBE.Read(msbPath);

        // Group specs by death flag for EMEVD event creation.
        // Each entry maps deathFlag -> list of entity IDs to activate.
        var entityIdsByFlag = new Dictionary<int, List<uint>>();
        int placedCount = 0;

        MsbHelper.EnsureAssetModel(msb, BLOODSTAIN_MODEL);

        // Resolve every exit gate's anchor first: the marker positions of exits
        // anchored on the same asset depend on each other.
        var gates = new List<AnchoredGate>();
        foreach (var group in specs.GroupBy(s => s.PartName))
        {
            var partName = group.Key;
            var partSpecs = group.ToList();

            // Every spec of a part comes from the same exit gate FullName, so
            // they share its warp anchor.
            var warp = partSpecs[0].Warp;
            var gateAsset = GateGeometry.FindGateAsset(msb, partName, warp);
            var gatePosition = gateAsset?.Position ?? Vector3.Zero;
            if (gateAsset == null && warp is { Location: > 0 }
                && FindInParentTiles(gameDir, mapId, warp.Location) is { } found)
            {
                gateAsset = found.Asset;
                gatePosition = found.Asset.Position + found.Offset;
                log($"  Gate '{partName}' anchored on asset {warp.Location} of {found.ParentMap}");
            }
            if (gateAsset == null)
            {
                log($"  Warning: Gate asset '{partName}' not found in {mapId} MSB, skipping");
                continue;
            }
            gates.Add(new AnchoredGate(partName, gatePosition, gateAsset.Rotation.Y, gateAsset.EntityID, partSpecs));
        }

        var positions = PlanMarkerPositions(gates);
        for (int g = 0; g < gates.Count; g++)
        {
            var gate = gates[g];
            var baseAsset = FindNearestVanillaAsset(msb, gate.Position);
            if (baseAsset == null)
            {
                log($"  Warning: No vanilla asset to clone from in {mapId} MSB, skipping");
                continue;
            }

            // No save/restore needed around the clone batch: Part.DeepCopy
            // clones EntityGroupIDs, Asset.DeepCopyTo reassigns the SOURCE's
            // UnkPartNames to a fresh clone (an unqualified `UnkPartNames =
            // Clone()`, so each clone ends up holding an array no longer
            // referenced by the base), UnkT54PartName is an immutable string
            // reference, and the Unk1 group arrays are detached per clone by
            // DetachVisibilityGroups.
            for (int i = 0; i < gate.Specs.Count; i++)
            {
                var spec = gate.Specs[i];
                var bloodstain = (MSBE.Part.Asset)baseAsset.DeepCopy();
                MsbHelper.DetachVisibilityGroups(bloodstain);
                bloodstain.ModelName = BLOODSTAIN_MODEL;
                bloodstain.Name = MsbHelper.GeneratePartName(
                    msb.Parts.Assets.Select(a => a.Name), BLOODSTAIN_MODEL);
                MsbHelper.SetNameIdent(bloodstain);
                bloodstain.Position = positions[g][i];
                bloodstain.Rotation = new Vector3(0f, 0f, 0f);
                bloodstain.EntityID = nextEntityId;
                bloodstain.AssetSfxParamRelativeID = -1;

                for (int j = 0; j < bloodstain.UnkPartNames.Length; j++)
                    bloodstain.UnkPartNames[j] = null;
                bloodstain.UnkT54PartName = null;
                Array.Clear(bloodstain.EntityGroupIDs);

                msb.Parts.Assets.Add(bloodstain);

                if (!entityIdsByFlag.TryGetValue(spec.DeathFlag, out var flagEntities))
                {
                    flagEntities = new List<uint>();
                    entityIdsByFlag[spec.DeathFlag] = flagEntities;
                }
                flagEntities.Add(nextEntityId);

                nextEntityId++;
                placedCount++;
            }
        }

        if (placedCount == 0)
            return 0;

        var writePath = MsbHelper.FindMsbPath(modDir, msbFileName) ?? MsbHelper.FindOrCreateMsbDir(modDir, msbFileName);
        Directory.CreateDirectory(Path.GetDirectoryName(writePath)!);
        msb.Write(writePath);

        // EMEVD: create conditional events for each death flag
        var emevdFileName = $"{mapId}.emevd.dcx";
        var emevdPath = Path.Combine(modDir, "event", emevdFileName);
        if (!File.Exists(emevdPath))
        {
            var gameEmevdPath = Path.Combine(gameDir, "event", emevdFileName);
            if (!File.Exists(gameEmevdPath))
            {
                log($"  Warning: {emevdFileName} not found, skipping EMEVD injection for {mapId}");
                return placedCount;
            }
            Directory.CreateDirectory(Path.GetDirectoryName(emevdPath)!);
            File.Copy(gameEmevdPath, emevdPath);
        }

        var emevd = EMEVD.Read(emevdPath);
        var initEvent = emevd.Events.Find(e => e.ID == 0);
        if (initEvent == null)
        {
            log($"  Warning: Event 0 not found in {emevdFileName}, skipping SFX activation");
            return placedCount;
        }

        // The event budget was checked upfront by PlanAllocations;
        // entityIdsByFlag.Count never exceeds the map's DistinctFlagCount.
        foreach (var (deathFlag, entityIds) in entityIdsByFlag)
        {
            long eventId = DEATH_MARKER_EVENT_BASE + eventOffset;
            eventOffset++;

            var evt = new EMEVD.Event(eventId);

            // events is shared across the parallel map workers and its parse
            // caches are not known to be thread-safe; instruction building is
            // cheap next to MSB/DCX work, so serialize it.
            lock (events)
            {
                // IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, deathFlag)
                evt.Instructions.Add(events.ParseAdd(
                    $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {deathFlag})"));

                foreach (var entityId in entityIds)
                {
                    evt.Instructions.Add(events.ParseAdd(
                        $"ChangeAssetEnableState({entityId}, Enabled)"));
                    evt.Instructions.Add(events.ParseAdd(
                        $"CreateAssetfollowingSFX({entityId}, {SFX_DUMMY_POLY}, {SFX_ID})"));
                }
            }

            emevd.Events.Add(evt);

            // Register in event 0 via InitializeEvent (bank 2000, id 0)
            initEvent.Instructions.Add(EmevdHelper.InitializeEvent((int)eventId));
        }

        emevd.Write(emevdPath);
        return placedCount;
    }

    // --- Helper methods ---

    /// <summary>
    /// A warp's Location asset that only exists in an LOD parent tile of the
    /// warp's small overworld tile (Radahn's return portal, Fire Giant's warp),
    /// with the offset that moves its position into the small tile's
    /// coordinates; rotation is shared. FogMod's getAssetLocation does the same
    /// search, in the same order. Null when no parent holds it.
    /// Reads the game's copy, never the mod dir's: a parent tile can be another
    /// map of this pass, written by its own worker at the same time (an
    /// IOException on m60_13_13_02 with Fire Giant's warp), and the vanilla
    /// asset's position is all that is needed.
    /// </summary>
    private static (MSBE.Part.Asset Asset, string ParentMap, Vector3 Offset)? FindInParentTiles(
        string gameDir, string mapId, int location)
    {
        foreach (var parentMap in GateGeometry.ParentTiles(mapId))
        {
            var path = MsbHelper.FindMsbPath(gameDir, $"{parentMap}.msb.dcx");
            if (path == null)
                continue;
            var asset = MSBE.Read(path).Parts.Assets.Find(a => a.EntityID == (uint)location);
            if (asset != null)
                return (asset, parentMap, GateGeometry.TileOffset(parentMap, mapId));
        }
        return null;
    }

    private static MSBE.Part.Asset? FindNearestVanillaAsset(MSBE msb, Vector3 targetPos) =>
        MsbHelper.FindNearestVanilla(
            msb.Parts.Assets, a => a.EntityID, a => a.Position, targetPos,
            SpeedFogIds.FogModEntityMin, SpeedFogIds.DeathMarkerEntityBase);

}
