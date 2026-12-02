using FogModWrapper.Common;
using FogModWrapper.Racing;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Relay;

/// <summary>
/// EMEVD side of [plugin.relay] (docs/plugins/relay.md):
/// A) in every event holding a graph warp, a wait on the lock flag at the
///    top and a restart check after the event's trigger, so a locked player
///    cannot leave through a fog gate;
/// B) one common.emevd event per connection, warping the player to that
///    connection's entrance when its flag is raised, plus one event warping
///    back to the Chapel grace and one warping to the Roundtable Hold;
/// C) fast travel from the Chapel and Roundtable Hold maps refused while
///    the travel lock is ON (two MapDefaultInfoParam rows and the event
///    driving their flag);
/// D) a common.emevd event raising the page flag, so the game allocates
///    the saved flag category of the loot and token flags;
/// E) common.emevd events playing a boss theme while its music flag is
///    raised, and its second and third movements while a heat flag is
///    raised with it (one page event, up to three events per theme).
///
/// Same warp-patching pattern as ZoneTrackingInjector and
/// BossTriggerInjector: scan the compiled events for warp instructions and
/// match their destination region against RegionToFlags.
/// </summary>
public static class RelayInjector
{
    /// <summary>Slot of the first connection warp event in
    /// <see cref="SpeedFogIds.RelayEvents"/> (slot 0 is the Chapel warp).</summary>
    private const int WarpEventSlotBase = 10;

    /// <summary>Slot of the fast travel gate event.</summary>
    private const int FastTravelEventSlot = 1;

    /// <summary>Slot of the Roundtable Hold warp event.</summary>
    private const int RoundtableWarpEventSlot = 2;

    /// <summary>Slot of the page flag event.</summary>
    private const int PageEventSlot = 3;

    /// <summary>Player part entity of the Roundtable Hold (m11_10_00_00)
    /// the Roundtable warp lands on.</summary>
    public const uint RoundtablePlayerEntity = 11100980;

    /// <summary>MapDefaultInfoParam row of the Chapel of Anticipation
    /// (m10_01_00_00), where a locked player waits.</summary>
    public const int ChapelMapRow = 10010000;

    /// <summary>MapDefaultInfoParam row of the Roundtable Hold
    /// (m11_10_00_00), the second map a locked player may wait in.</summary>
    public const int RoundtableMapRow = 11100000;

    /// <summary>Frames between two reads of the travel lock by the fast
    /// travel gate event.</summary>
    private const int FastTravelPollFrames = 10;

    /// <summary>Where the Chapel warp lands: the grace's warp entity, and
    /// its spawn region for the respawn point.</summary>
    public sealed record ChapelTarget(uint PlayerEntity, uint RespawnRegion);

    /// <summary>What the scan learned about a graph warp region: its map and
    /// the flags the gate sets on the way in (the SetEventFlag instructions
    /// the core patches put before the warp).</summary>
    public sealed record WarpTarget((byte, byte, byte, byte) Map, IReadOnlyList<EMEVD.Instruction> Prelude);

    /// <summary>
    /// Patch a single EMEVD. Each event with a warp instruction whose region
    /// is in <paramref name="regionToFlags"/> gets a wait for the lock flag
    /// to be OFF at the top (a locked event stays dormant, prompt included)
    /// and, right after the last wait that precedes the warp, a check
    /// restarting the event when the lock was raised meanwhile. Records
    /// each matched region in <paramref name="targets"/>. Returns the number
    /// of warps locked.
    /// </summary>
    public static int PatchEmevdFile(
        EMEVD emevd, Events events,
        Dictionary<int, List<int>> regionToFlags,
        Dictionary<int, WarpTarget> targets)
    {
        int totalInjected = 0;

        foreach (var evt in emevd.Events)
        {
            int warps = 0;
            var checkPositions = new SortedSet<int>();

            for (int i = 0; i < evt.Instructions.Count; i++)
            {
                var warpInfo = ZoneTrackingInjector.TryExtractWarpInfo(evt.Instructions[i]);
                if (warpInfo == null || warpInfo.Value.Region == 0)
                    continue;
                if (!regionToFlags.TryGetValue(warpInfo.Value.Region, out var zoneFlags))
                    continue;
                warps++;

                // The core patches put their SetEventFlag right before the
                // warp, zone tracking first: from the region's first zone
                // flag down, they are what the gate sets on the way in.
                // SetEventFlag instructions above are the event's own.
                int runStart = i;
                while (runStart > 0 && IsSetEventFlag(evt.Instructions[runStart - 1]))
                    runStart--;
                int preludeStart = i;
                for (int k = runStart; k < i; k++)
                {
                    if (zoneFlags.Contains(SetEventFlagId(evt.Instructions[k])))
                    {
                        preludeStart = k;
                        break;
                    }
                }
                targets.TryAdd(warpInfo.Value.Region, new WarpTarget(
                    warpInfo.Value.DestMap,
                    evt.Instructions.GetRange(preludeStart, i - preludeStart)
                        .Select(x => new EMEVD.Instruction(x.Bank, x.ID, (byte[])x.ArgData.Clone()))
                        .ToList()));

                // The check goes right after the event's trigger (its last
                // wait before the warp), above everything the trigger sets
                // off: a fog gate walks the character through the fog wall
                // before warping, so a later check would leave the player on
                // the far side of the gate. No wait above the warp: the top
                // wait alone covers the event.
                for (int k = i - 1; k >= 0; k--)
                {
                    if (IsMainWait(evt.Instructions[k]))
                    {
                        checkPositions.Add(k + 1);
                        break;
                    }
                }
            }

            if (warps == 0)
                continue;
            totalInjected += warps;

            // From last to first, so an insertion does not shift the
            // positions still to fill.
            foreach (int at in checkPositions.Reverse())
            {
                InsertAt(evt, at, events.ParseAdd(
                    "EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, "
                    + $"{SpeedFogIds.RelayLockFlag})"));
            }
            InsertAt(evt, 0, events.ParseAdd(
                $"IfEventFlag(MAIN, OFF, TargetEventFlagType.EventFlag, {SpeedFogIds.RelayLockFlag})"));
        }

        return totalInjected;
    }

    /// <summary>A condition instruction (banks below 1000, first argument =
    /// result condition group) evaluated on MAIN (group 0): the event waits
    /// there until the condition holds.</summary>
    private static bool IsMainWait(EMEVD.Instruction instr) =>
        instr.Bank < 1000 && instr.ArgData.Length >= 1 && instr.ArgData[0] == 0;

    /// <summary>Insert an instruction, keeping the event's parameters on
    /// their instruction and every skip-by-line-count above it on its
    /// target: a skip whose range holds the insertion point skips one more
    /// line.</summary>
    private static void InsertAt(EMEVD.Event evt, int at, EMEVD.Instruction instr)
    {
        for (int s = 0; s < at; s++)
        {
            var skip = evt.Instructions[s];
            if (IsSkipByLineCount(skip) && s + skip.ArgData[0] >= at)
            {
                if (skip.ArgData[0] == byte.MaxValue)
                    throw new InvalidDataException($"relay: skip count overflow in event {evt.ID}");
                skip.ArgData[0]++;
            }
        }

        evt.Instructions.Insert(at, instr);
        foreach (var param in evt.Parameters)
        {
            if (param.InstructionIndex >= at)
                param.InstructionIndex++;
        }
    }

    /// <summary>SetEventFlag is bank 2003, id 66: [type(4), flag(4), state(1)].</summary>
    private static bool IsSetEventFlag(EMEVD.Instruction instr) =>
        instr.Bank == 2003 && instr.ID == 66 && instr.ArgData.Length >= 8;

    private static int SetEventFlagId(EMEVD.Instruction instr) =>
        BitConverter.ToInt32(instr.ArgData, 4);

    /// <summary>The "SKIP ..." instructions of er-common.emedf.json; their
    /// first argument byte is the number of lines skipped.</summary>
    private static readonly HashSet<(int Bank, int Id)> SkipInstructions = new()
    {
        (1000, 1), (1000, 3), (1000, 5), (1000, 7), (1000, 10), (1000, 109),
        (1003, 1), (1003, 3), (1003, 5), (1003, 7), (1003, 9), (1003, 12),
        (1003, 202), (1003, 203), (1003, 206), (1003, 212),
        (1004, 0), (1004, 3), (1005, 1),
    };

    private static bool IsSkipByLineCount(EMEVD.Instruction instr) =>
        instr.ArgData.Length >= 1 && SkipInstructions.Contains((instr.Bank, instr.ID));

    /// <summary>
    /// Add the warp events to common.emevd. The event of a connection sets
    /// the flags its fog gate sets before warping (the region's recorded
    /// prelude: zone-tracking flags, boss trap flag, map variant flag).
    /// The Chapel warp also makes the Chapel grace the respawn point, as a
    /// fast travel there would: a plain warp leaves it at the last grace
    /// used. <paramref name="chapel"/> null leaves the Chapel warp out (seed
    /// without the Chapel grace).
    /// </summary>
    public static void InjectWarpEvents(
        EMEVD commonEmevd, Events events,
        Dictionary<int, List<int>> regionToFlags,
        Dictionary<int, WarpTarget> targets,
        IReadOnlyDictionary<string, string> eventMap,
        ChapelTarget? chapel)
    {
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("relay: Event 0 not found in common.emevd");

        if (chapel != null)
        {
            var evt = NewEvent(commonEmevd, initEvent, events, SpeedFogIds.RelayEvents.Base, SpeedFogIds.RelayChapelWarpFlag);
            evt.Instructions.Add(events.ParseAdd($"SetPlayerRespawnPoint({chapel.RespawnRegion})"));
            evt.Instructions.Add(events.ParseAdd($"WarpPlayer(10, 1, 0, 0, {chapel.PlayerEntity}, 0)"));
            EndEvent(evt, events);
            Console.WriteLine($"relay: flag {SpeedFogIds.RelayChapelWarpFlag} -> Chapel grace");
        }
        else
        {
            Console.WriteLine("Warning: relay: no Chapel grace in this seed, Chapel warp event left out");
        }

        // A connection whose entrance has an alternate side (AlternateFlag)
        // maps to two regions: its event takes the first one a warp was
        // found for, in region order.
        var flagToRegions = new SortedDictionary<int, List<int>>();
        foreach (var (region, flagIds) in regionToFlags.OrderBy(kv => kv.Key))
        {
            foreach (var flagId in flagIds)
            {
                // RegionToFlags also carries flags plugins appended (the
                // Halloween mirror flags): only connections get a warp.
                if (!eventMap.ContainsKey(flagId.ToString()))
                    continue;
                if (!flagToRegions.TryGetValue(flagId, out var regions))
                    flagToRegions[flagId] = regions = new List<int>();
                regions.Add(region);
            }
        }

        int count = 0;
        foreach (var (flagId, regions) in flagToRegions)
        {
            int n = flagId - SpeedFogIds.ZoneFlagBase;
            if (n < 0 || n >= SpeedFogIds.RelayWarpFlagCount)
            {
                throw new InvalidDataException(
                    $"relay: connection flag {flagId} is outside the {SpeedFogIds.RelayWarpFlagCount} "
                    + "warp flags the plugin holds");
            }

            int region = regions.FirstOrDefault(targets.ContainsKey);
            if (region == 0)
            {
                Console.WriteLine($"Warning: relay: no warp found for region(s) {string.Join(", ", regions)}, " +
                    $"connection flag {flagId} gets no warp event");
                continue;
            }
            var (map, prelude) = targets[region];

            int warpFlag = SpeedFogIds.RelayWarpFlagBase + n;
            var evt = NewEvent(
                commonEmevd, initEvent, events, SpeedFogIds.RelayEvents.Base + WarpEventSlotBase + n, warpFlag);
            foreach (var instr in prelude)
                evt.Instructions.Add(new EMEVD.Instruction(instr.Bank, instr.ID, (byte[])instr.ArgData.Clone()));
            evt.Instructions.Add(events.ParseAdd(
                $"WarpPlayer({map.Item1}, {map.Item2}, {map.Item3}, {map.Item4}, {region}, 0)"));
            EndEvent(evt, events);

            Console.WriteLine($"relay: flag {warpFlag} -> {eventMap[flagId.ToString()]} " +
                $"(m{map.Item1:D2}_{map.Item2:D2}_{map.Item3:D2}_{map.Item4:D2}, region {region}, " +
                $"sets {string.Join(", ", prelude.Select(SetEventFlagId))})");
            count++;
        }

        Console.WriteLine($"relay: {count} connection warp event(s)");
    }

    /// <summary>
    /// Make the Chapel and Roundtable Hold maps allow fast travel only while
    /// the fast travel flag is ON. The game reads MapDefaultInfoParam's
    /// EnableFastTravelEventFlagId that way: vanilla catacombs point it at
    /// their boss defeat flag (no fast travel until the boss is dead), and
    /// 0 means always allowed (FogMod zeroes every row).
    /// </summary>
    public static void ApplyFastTravelGate(PARAM mapDefaultInfo)
    {
        foreach (int mapRow in new[] { ChapelMapRow, RoundtableMapRow })
        {
            var row = mapDefaultInfo[mapRow]
                ?? throw new InvalidDataException($"relay: MapDefaultInfoParam row {mapRow} not found");
            row["EnableFastTravelEventFlagId"].Value = (uint)SpeedFogIds.RelayFastTravelFlag;
        }
    }

    /// <summary>
    /// Add the common.emevd event keeping the fast travel flag the opposite
    /// of the travel lock flag, so a seed nobody drives (travel lock never
    /// raised) allows fast travel from its first frame. The event reads the
    /// travel lock every few frames instead of waiting on it: a wait misses a
    /// flag changed during a loading screen (seen in game on a first version
    /// that waited on the lock: the flag reads ON afterwards and the waiting
    /// event stays put until the flag changes again).
    /// </summary>
    public static void InjectFastTravelEvent(EMEVD commonEmevd, Events events)
    {
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("relay: Event 0 not found in common.emevd");

        int id = SpeedFogIds.RelayEvents.Base + FastTravelEventSlot;
        var evt = new EMEVD.Event(id);
        foreach (var line in new[]
        {
            $"SkipIfEventFlag(1, ON, TargetEventFlagType.EventFlag, {SpeedFogIds.RelayTravelLockFlag})",
            $"SetEventFlag(TargetEventFlagType.EventFlag, {SpeedFogIds.RelayFastTravelFlag}, ON)",
            $"SkipIfEventFlag(1, OFF, TargetEventFlagType.EventFlag, {SpeedFogIds.RelayTravelLockFlag})",
            $"SetEventFlag(TargetEventFlagType.EventFlag, {SpeedFogIds.RelayFastTravelFlag}, OFF)",
            $"WaitFixedTimeFrames({FastTravelPollFrames})",
            "EndUnconditionally(EventEndType.Restart)",
        })
        {
            evt.Instructions.Add(events.ParseAdd(line));
        }
        commonEmevd.Events.Add(evt);
        initEvent.Instructions.Add(EmevdHelper.InitializeEvent(id));
    }

    /// <summary>
    /// Add the common.emevd event warping the player to the Roundtable Hold
    /// when the Roundtable warp flag is raised. Unlike the Chapel warp it
    /// sets no respawn point: a waiting runner who dies respawns where they
    /// last rested, and is sent back by whoever raises the flag.
    /// </summary>
    public static void InjectRoundtableWarp(EMEVD commonEmevd, Events events)
    {
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("relay: Event 0 not found in common.emevd");

        var evt = NewEvent(
            commonEmevd, initEvent, events,
            SpeedFogIds.RelayEvents.Base + RoundtableWarpEventSlot, SpeedFogIds.RelayRoundtableWarpFlag);
        evt.Instructions.Add(events.ParseAdd($"WarpPlayer(11, 10, 0, 0, {RoundtablePlayerEntity}, 0)"));
        EndEvent(evt, events);
    }

    /// <summary>
    /// Add the common.emevd event raising the page flag once at game start.
    /// Its only purpose is that an event of the seed touches the saved flag
    /// category the page flag belongs to, which is what makes the game
    /// allocate that category in the save. It waits on nothing and ends.
    /// </summary>
    public static void InjectPageEvent(EMEVD commonEmevd, Events events)
    {
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("relay: Event 0 not found in common.emevd");

        int id = SpeedFogIds.RelayEvents.Base + PageEventSlot;
        var evt = new EMEVD.Event(id);
        evt.Instructions.Add(events.ParseAdd(
            $"SetEventFlag(TargetEventFlagType.EventFlag, {SpeedFogIds.RelayPageFlag}, ON)"));
        evt.Instructions.Add(events.ParseAdd("EndUnconditionally(EventEndType.End)"));
        commonEmevd.Events.Add(evt);
        initEvent.Instructions.Add(EmevdHelper.InitializeEvent(id));
    }

    /// <summary>
    /// Add the common.emevd events playing the boss themes. Slot 0 is a page
    /// event raising the music page flag once (as <see cref="InjectPageEvent"/>
    /// does for its category); theme k, its index in
    /// <see cref="RelayMusic.Themes"/>, owns the slots 1 + 3k (music), 2 + 3k
    /// (heat 1, when some boss has a first heat-up flag) and 3 + 3k (heat 2).
    /// The events only read flags, so the game's own boss music events and
    /// the racing mod stay in charge of raising them. The whole-music stop
    /// (state -2) is never written. With no theme nothing is added.
    /// </summary>
    public static void InjectMusicEvents(EMEVD commonEmevd, Events events, RelayMusic music)
    {
        if (music.Themes.Count == 0)
            return;
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("relay: Event 0 not found in common.emevd");

        void Add(int slot, params string[] lines)
        {
            int id = SpeedFogIds.RelayMusicEvents.Base + slot;
            var evt = new EMEVD.Event(id);
            foreach (var line in lines)
                evt.Instructions.Add(events.ParseAdd(line));
            commonEmevd.Events.Add(evt);
            initEvent.Instructions.Add(EmevdHelper.InitializeEvent(id));
        }

        const string Restart = "EndUnconditionally(EventEndType.Restart)";
        string Flag(string group, string state, int flag) =>
            $"IfEventFlag({group}, {state}, TargetEventFlagType.EventFlag, {flag})";

        Add(0,
            $"SetEventFlag(TargetEventFlagType.EventFlag, {SpeedFogIds.RelayMusicPageFlag}, ON)",
            "EndUnconditionally(EventEndType.End)");

        for (int k = 0; k < music.Themes.Count; k++)
        {
            var t = music.Themes[k];
            int m = t.Flag;
            int id = t.MusicId;

            var lines = new List<string> { Flag("MAIN", "ON", m) };
            if (!t.HeatOnly)
                lines.Add($"SetBossBgm({id}, 0)");
            lines.Add(Flag("MAIN", "OFF", m));
            lines.Add($"SetBossBgm({id}, -1)");
            lines.Add("WaitFixedTimeFrames(1)");
            lines.Add(Restart);
            Add(1 + 3 * k, lines.ToArray());

            if (t.Heat1)
            {
                int h = SpeedFogIds.RelayMusicHeatFlag1;
                var heat = new List<string>
                {
                    Flag("AND_01", "ON", m), Flag("AND_01", "ON", h),
                    "IfConditionGroup(MAIN, PASS, AND_01)",
                    "WaitFixedTimeFrames(1)",
                    $"SetBossBgm({id}, 1)",
                    Flag("OR_01", "OFF", m), Flag("OR_01", "OFF", h),
                    "IfConditionGroup(MAIN, PASS, OR_01)",
                };
                if (t.HeatOnly)
                {
                    heat.Add($"SetBossBgm({id}, -1)");
                }
                else
                {
                    heat.Add($"SkipIfEventFlag(1, OFF, TargetEventFlagType.EventFlag, {m})");
                    heat.Add($"SetBossBgm({id}, 0)");
                }
                heat.Add("WaitFixedTimeFrames(1)");
                heat.Add(Restart);
                Add(2 + 3 * k, heat.ToArray());
            }

            if (t.Heat2)
            {
                int h = SpeedFogIds.RelayMusicHeatFlag2;
                Add(3 + 3 * k,
                    Flag("AND_01", "ON", m), Flag("AND_01", "ON", h),
                    "IfConditionGroup(MAIN, PASS, AND_01)",
                    "WaitFixedTimeFrames(2)",
                    $"SetBossBgm({id}, 2)",
                    Flag("OR_01", "OFF", m), Flag("OR_01", "OFF", h),
                    "IfConditionGroup(MAIN, PASS, OR_01)",
                    "WaitFixedTimeFrames(1)",
                    Restart);
            }
        }
    }

    /// <summary>Start an event that waits for <paramref name="flag"/> and
    /// clears it, registered in Event 0.</summary>
    private static EMEVD.Event NewEvent(
        EMEVD commonEmevd, EMEVD.Event initEvent, Events events, int id, int flag)
    {
        var evt = new EMEVD.Event(id);
        evt.Instructions.Add(events.ParseAdd(
            $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {flag})"));
        evt.Instructions.Add(events.ParseAdd(
            $"SetEventFlag(TargetEventFlagType.EventFlag, {flag}, OFF)"));
        commonEmevd.Events.Add(evt);
        initEvent.Instructions.Add(EmevdHelper.InitializeEvent(id));
        return evt;
    }

    private static void EndEvent(EMEVD.Event evt, Events events)
    {
        evt.Instructions.Add(events.ParseAdd("WaitFixedTimeFrames(1)"));
        evt.Instructions.Add(events.ParseAdd("EndUnconditionally(EventEndType.Restart)"));
    }
}
