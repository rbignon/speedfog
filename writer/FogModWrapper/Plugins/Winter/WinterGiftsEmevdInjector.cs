using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// The common.emevd events of the winter gifts. Crossing a fog gate raises the
/// entrance's arrival flag (zone tracking writes it before the warp); the
/// arrival event polls that flag, gives nothing when the entrance's delivered
/// flag is already on (a re-entry), otherwise waits for the load, takes back
/// any gift still held, clears every active flag and the darkness, gives the
/// drawn gift and raises the delivered flag. Using the
/// goods applies its marker SpEffect, which the use event detects to raise the
/// gift's active flag (zone gifts) or apply its effect (timed and instant
/// ones) and to show the reveal message. A loop per zone gift with an effect
/// re-applies it every second while its active flag is on; the darkness gift
/// has its own loop on the evergaol gparam override (as HalloweenDarknessInjector).
/// Event ids: arrival <c>WinterGiftArrivalEvents.Base + i</c>, use
/// <c>WinterGiftUseEvents.Base + gift.Index</c>, loop
/// <c>WinterGiftLoopEvents.Base + gift.Index</c>.
/// </summary>
public static class WinterGiftsEmevdInjector
{
    /// <summary>The arrival event reads its flag every this many frames
    /// instead of waiting on it: a common.emevd wait misses a flag changed
    /// during a loading screen (seen in game by the relay, see
    /// RelayInjector.InjectFastTravelEvent), and zone tracking sets the
    /// arrival flag in the frame of the warp.</summary>
    public const int ARRIVAL_POLL_FRAMES = 10;
    public const int ARRIVAL_SETTLE_SECONDS = 2;
    /// <summary>Engine flag 2200 is ON while the world clock is stopped (a
    /// load among other causes); the arrival waits for it to drop, at most
    /// this long, so a 2200 that never drops cannot hold every gift back.</summary>
    public const int ARRIVAL_LOAD_TIMEOUT_SECONDS = 15;
    public const int LOADING_FLAG = 2200;
    public const int LOOP_INTERVAL_SECONDS = 1;
    public const int DARKNESS_INTERVAL_SECONDS = 2;
    public const int PLAYER = 10000;

    private const string Restart = "EndUnconditionally(EventEndType.Restart)";

    public static string[] ArrivalLines(GiftArrival a, WinterGiftsCatalog c)
    {
        var lines = new List<string>
        {
            $"SkipIfEventFlag(2, ON, TargetEventFlagType.EventFlag, {a.ArrivalFlag})",
            $"WaitFixedTimeFrames({ARRIVAL_POLL_FRAMES})",
            Restart,
            // Already delivered (back through the fog, or a death before
            // resting in the new zone): consume the arrival, keep the state.
            $"SkipIfEventFlag(2, OFF, TargetEventFlagType.EventFlag, {a.DeliveredFlag})",
            $"SetEventFlag(TargetEventFlagType.EventFlag, {a.ArrivalFlag}, OFF)",
            Restart,
            $"WaitFixedTimeSeconds({ARRIVAL_SETTLE_SECONDS})",
            $"IfEventFlag(OR_01, OFF, TargetEventFlagType.EventFlag, {LOADING_FLAG})",
            $"IfElapsedSeconds(OR_01, {ARRIVAL_LOAD_TIMEOUT_SECONDS})",
            "IfConditionGroup(MAIN, PASS, OR_01)",
        };
        // Reset the gparam override only when the darkness gift was active:
        // vanilla overrides (evergaols, Roundtable Hold...) must survive.
        var darkness = c.Gifts.FirstOrDefault(g => g.IsDarkness);
        if (darkness != null)
        {
            lines.Add($"SkipIfEventFlag(1, OFF, TargetEventFlagType.EventFlag, {darkness.ActiveFlag})");
            lines.Add("DeactivateGparamOverride(0)");
        }
        foreach (var g in c.Gifts.OrderBy(g => g.Index))
        {
            lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {g.ActiveFlag}, OFF)");
            lines.Add($"RemoveItemFromPlayer(ItemType.Goods, {g.GoodsId}, 1)");
        }
        lines.Add($"DirectlyGivePlayerItem(ItemType.Goods, {a.Gift.GoodsId}, 6001, 1)");
        // Last, so a quit-out mid-sequence replays it on the next load.
        lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {a.DeliveredFlag}, ON)");
        lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {a.ArrivalFlag}, OFF)");
        lines.Add(Restart);
        return lines.ToArray();
    }

    public static string[] UseLines(WinterGift g, WinterGiftsCatalog c)
    {
        var lines = new List<string>
        {
            $"IfCharacterHasSpEffect(MAIN, {PLAYER}, {g.MarkerId}, true, ComparisonType.Equal, 1)",
        };
        if (g.Duration.Kind == GiftDurationKind.Zone)
        {
            if (g.Effect != null || g.IsDarkness)
                lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {g.ActiveFlag}, ON)");
        }
        else if (g.Effect != null)
        {
            lines.Add($"SetSpEffect({PLAYER}, {g.Effect.Id})");
        }
        lines.Add($"DisplayBlinkingMessage({g.GoodsId})");
        lines.Add($"IfCharacterHasSpEffect(MAIN, {PLAYER}, {g.MarkerId}, false, ComparisonType.Equal, 1)");
        lines.Add(Restart);
        return lines.ToArray();
    }

    public static string[] LoopLines(WinterGift g) => new[]
    {
        $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
        $"SetSpEffect({PLAYER}, {g.Effect!.Id})",
        $"WaitFixedTimeSeconds({LOOP_INTERVAL_SECONDS})",
        Restart,
    };

    public static string[] DarknessLoopLines(WinterGift g) => new[]
    {
        $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
        "ActivateGparamOverride(0, 0)",
        $"WaitFixedTimeSeconds({DARKNESS_INTERVAL_SECONDS})",
        $"EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
        "DeactivateGparamOverride(0)",
        Restart,
    };

    public static void Inject(
        EMEVD commonEmevd, Events events, WinterGiftsCatalog catalog, IReadOnlyList<GiftArrival> plan)
    {
        if (plan.Count > SpeedFogIds.WinterGiftArrivalEvents.Capacity)
            throw new InvalidOperationException(
                $"winter: {plan.Count} gift arrivals, more than the {SpeedFogIds.WinterGiftArrivalEvents.Capacity} arrival event slots");
        if (catalog.Gifts.Count > SpeedFogIds.WinterGiftUseEvents.Capacity)
            throw new InvalidOperationException(
                $"winter: {catalog.Gifts.Count} gifts, more than the {SpeedFogIds.WinterGiftUseEvents.Capacity} use event slots");

        var initEvent = commonEmevd.Events.Find(e => e.ID == 0)
            ?? throw new InvalidOperationException("winter: Event 0 not found in common.emevd");

        for (int i = 0; i < plan.Count; i++)
            AddEvent(commonEmevd, initEvent, events, SpeedFogIds.WinterGiftArrivalEvents.Base + i,
                ArrivalLines(plan[i], catalog));

        int loops = 0;
        foreach (var g in catalog.Gifts)
        {
            AddEvent(commonEmevd, initEvent, events, SpeedFogIds.WinterGiftUseEvents.Base + g.Index,
                UseLines(g, catalog));
            if (g.IsDarkness)
            {
                AddEvent(commonEmevd, initEvent, events, SpeedFogIds.WinterGiftLoopEvents.Base + g.Index,
                    DarknessLoopLines(g));
                loops++;
            }
            else if (g.Duration.Kind == GiftDurationKind.Zone && g.Effect != null)
            {
                AddEvent(commonEmevd, initEvent, events, SpeedFogIds.WinterGiftLoopEvents.Base + g.Index,
                    LoopLines(g));
                loops++;
            }
        }

        Console.WriteLine(
            $"winter: {plan.Count} arrival events, {catalog.Gifts.Count} use events and {loops} loop events");
    }

    private static void AddEvent(
        EMEVD commonEmevd, EMEVD.Event initEvent, Events events, int id, string[] lines)
    {
        var evt = new EMEVD.Event(id);
        lock (events)
        {
            foreach (var line in lines)
                evt.Instructions.Add(events.ParseAdd(line));
        }
        commonEmevd.Events.Add(evt);
        initEvent.Instructions.Add(EmevdHelper.InitializeEvent(id));
    }
}
