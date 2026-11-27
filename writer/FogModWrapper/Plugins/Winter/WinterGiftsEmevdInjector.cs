using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// The common.emevd events of the winter gifts. Crossing a fog gate raises the
/// entrance's arrival flag (zone tracking writes it before the warp); the
/// arrival event polls that flag, gives nothing when the entrance's delivered
/// flag is already on (a re-entry), otherwise waits for the load and for the
/// gift marker to be off (a gift opened right before), takes back
/// the gift still held, clears every active and wrapped flag, the zone
/// effects and the darkness, raises the drawn kind's wrapped flag, awards the gift goods
/// through its item lot (the pickup popup) and raises the delivered flag.
/// Every kind shares the one gift goods: using it applies its marker
/// SpEffect, and the use event of the kind whose wrapped flag is on detects
/// it, clears that flag, raises the kind's active flag (zone gifts) or
/// applies its effect (timed and instant ones) and shows the kind's reveal
/// message. A loop per zone gift with an effect (a permanent SpEffect)
/// applies it, once a second, while its active flag is on and the player
/// lacks it (a load removed it, the rows are not saved, or a death), and
/// takes it off when the flag drops; the darkness gift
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
            // Every kind shares the marker: a gift opened right before the
            // arrival (old kind, its marker still on for up to 1 s) would
            // open the new kind as soon as its wrapped flag rises. Waiting
            // also lets the old kind's use event fire before its flag drops.
            $"IfCharacterHasSpEffect(MAIN, {PLAYER}, {SpeedFogIds.WinterGiftMarkerId}, false, ComparisonType.Equal, 1)",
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
            lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {g.WrappedFlag}, OFF)");
        }
        // Zone effects are permanent: take them off once their flags are
        // down, so their loops cannot put them back.
        foreach (var g in c.Gifts.Where(IsZoneEffect).OrderBy(g => g.Index))
            lines.Add($"ClearSpEffect({PLAYER}, {g.Effect!.Id})");
        lines.Add($"RemoveItemFromPlayer(ItemType.Goods, {SpeedFogIds.WinterGiftGoodsId}, 1)");
        lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {a.Gift.WrappedFlag}, ON)");
        // An item lot shows the pickup dialog; DirectlyGivePlayerItem gives silently.
        lines.Add($"AwardItemLot({SpeedFogIds.WinterGiftItemLotId})");
        // Last, so a quit-out mid-sequence replays it on the next load.
        lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {a.DeliveredFlag}, ON)");
        lines.Add($"SetEventFlag(TargetEventFlagType.EventFlag, {a.ArrivalFlag}, OFF)");
        lines.Add(Restart);
        return lines.ToArray();
    }

    public static string[] UseLines(WinterGift g, WinterGiftsCatalog c)
    {
        // Both at once (one group), not one after the other: a kind that saw
        // its wrapped flag on must not wait for a later use of another kind.
        var lines = new List<string>
        {
            $"IfEventFlag(AND_01, ON, TargetEventFlagType.EventFlag, {g.WrappedFlag})",
            $"IfCharacterHasSpEffect(AND_01, {PLAYER}, {SpeedFogIds.WinterGiftMarkerId}, true, ComparisonType.Equal, 1)",
            "IfConditionGroup(MAIN, PASS, AND_01)",
            $"SetEventFlag(TargetEventFlagType.EventFlag, {g.WrappedFlag}, OFF)",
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
        lines.Add($"DisplayBlinkingMessage({g.RevealTextId})");
        lines.Add($"IfCharacterHasSpEffect(MAIN, {PLAYER}, {SpeedFogIds.WinterGiftMarkerId}, false, ComparisonType.Equal, 1)");
        lines.Add(Restart);
        return lines.ToArray();
    }

    private static bool IsZoneEffect(WinterGift g) =>
        g.Duration.Kind == GiftDurationKind.Zone && g.Effect != null;

    /// <summary>Apply the effect only when the player lacks it: a 2 s effect
    /// re-applied every second made the max HP and stamina bars flicker in
    /// game (a reset on re-application or a lapse between passes). The effect
    /// is permanent, so the loop also takes it off when the flag drops (the
    /// arrival clears it already; this covers any other path), as the
    /// darkness loop does.</summary>
    public static string[] LoopLines(WinterGift g) => new[]
    {
        $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
        $"SkipIfCharacterHasSpEffect(1, {PLAYER}, {g.Effect!.Id}, true, ComparisonType.Equal, 1)",
        $"SetSpEffect({PLAYER}, {g.Effect!.Id})",
        $"WaitFixedTimeSeconds({LOOP_INTERVAL_SECONDS})",
        $"EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
        $"ClearSpEffect({PLAYER}, {g.Effect!.Id})",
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
            else if (IsZoneEffect(g))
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
