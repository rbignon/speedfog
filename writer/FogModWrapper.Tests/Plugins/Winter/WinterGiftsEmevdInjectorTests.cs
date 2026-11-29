using FogModWrapper.Plugins.Winter;
using SoulsFormats;
using SoulsIds;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Winter;

/// <summary>
/// The line builders are pure and tested on their strings; the Inject test
/// parses every line through SoulsIds' Events, which needs the gitignored
/// data/er-common.emedf.json and skips (early return) when it is absent.
/// </summary>
public class WinterGiftsEmevdInjectorTests
{
    private static string ShippedCatalogPath()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "data", "plugins", "winter_gifts.toml");
            if (File.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }
        throw new FileNotFoundException("data/plugins/winter_gifts.toml not found above " + AppContext.BaseDirectory);
    }

    private static Events? BuildEvents()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "data", "er-common.emedf.json");
            if (File.Exists(candidate))
                return new Events(candidate, darkScriptMode: true, paramAwareMode: true);
            dir = dir.Parent;
        }
        return null;
    }

    private static readonly WinterGiftsCatalog Catalog = WinterGiftsCatalog.Load(ShippedCatalogPath());

    [Fact]
    public void ArrivalLines_poll_the_arrival_flag_then_skip_a_delivered_entrance()
    {
        var wool = Catalog.ByKey("warm_wool");
        var arrival = new GiftArrival(3, 1050298001, wool);
        Assert.Equal(1050298601, arrival.DeliveredFlag);
        var lines = WinterGiftsEmevdInjector.ArrivalLines(arrival, Catalog);

        // A wait on the flag would miss one set during a loading screen: poll it.
        Assert.Equal(new[]
        {
            "SkipIfEventFlag(2, ON, TargetEventFlagType.EventFlag, 1050298001)",
            "WaitFixedTimeFrames(10)",
            "EndUnconditionally(EventEndType.Restart)",
            // Delivered already (re-entry after a backtrack or a death): clear
            // the arrival and give nothing.
            "SkipIfEventFlag(2, OFF, TargetEventFlagType.EventFlag, 1050298601)",
            "SetEventFlag(TargetEventFlagType.EventFlag, 1050298001, OFF)",
            "EndUnconditionally(EventEndType.Restart)",
        }, lines.Take(6));
    }

    [Fact]
    public void ArrivalLines_wait_the_load_with_a_bound_then_clear_every_kind_and_award_the_drawn_gift()
    {
        var wool = Catalog.ByKey("warm_wool");
        var lines = WinterGiftsEmevdInjector.ArrivalLines(new GiftArrival(3, 1050298000, wool), Catalog);

        Assert.Equal("WaitFixedTimeSeconds(2)", lines[6]);
        Assert.Equal("IfEventFlag(OR_01, OFF, TargetEventFlagType.EventFlag, 2200)", lines[7]);
        Assert.Equal("IfElapsedSeconds(OR_01, 15)", lines[8]);
        Assert.Equal("IfConditionGroup(MAIN, PASS, OR_01)", lines[9]);
        // The shared marker off before any wrapped flag moves: a gift opened
        // right before the arrival must not open the new one too.
        Assert.Equal("IfCharacterHasSpEffect(MAIN, 10000, 1450950, false, ComparisonType.Equal, 1)", lines[10]);

        int n = Catalog.Gifts.Count;
        Assert.Equal(12, n);
        var dark = Catalog.ByKey("christmas_night");
        Assert.Equal($"SkipIfEventFlag(1, OFF, TargetEventFlagType.EventFlag, {dark.ActiveFlag})", lines[11]);
        Assert.Equal("DeactivateGparamOverride(0)", lines[12]);
        for (int i = 0; i < n; i++)
        {
            var g = Catalog.Gifts[i];
            Assert.Equal($"SetEventFlag(TargetEventFlagType.EventFlag, {g.ActiveFlag}, OFF)", lines[13 + 2 * i]);
            Assert.Equal($"SetEventFlag(TargetEventFlagType.EventFlag, {g.WrappedFlag}, OFF)", lines[14 + 2 * i]);
        }
        // The zone effects are permanent: the arrival takes them off, after
        // their flags are down so their loops cannot put them back.
        var zoneEffects = Catalog.Gifts
            .Where(g => g.Duration.Kind == GiftDurationKind.Zone && g.Effect != null).ToList();
        Assert.Equal(8, zoneEffects.Count);
        int clears = 13 + 2 * n;
        for (int i = 0; i < zoneEffects.Count; i++)
            Assert.Equal($"ClearSpEffect(10000, {zoneEffects[i].Effect!.Id})", lines[clears + i]);
        // One goods for every kind: take back the unopened one, mark the new
        // kind, award it through its item lot (the pickup popup).
        int tail = clears + zoneEffects.Count;
        Assert.Equal("RemoveItemFromPlayer(ItemType.Goods, 1450900, 1)", lines[tail]);
        Assert.Equal($"SetEventFlag(TargetEventFlagType.EventFlag, {wool.WrappedFlag}, ON)", lines[tail + 1]);
        Assert.Equal("AwardItemLot(1450900)", lines[tail + 2]);
        // Delivered and arrival flags change last, so a quit-out mid-sequence replays it.
        Assert.Equal("SetEventFlag(TargetEventFlagType.EventFlag, 1050298600, ON)", lines[tail + 3]);
        Assert.Equal("SetEventFlag(TargetEventFlagType.EventFlag, 1050298000, OFF)", lines[tail + 4]);
        Assert.Equal("EndUnconditionally(EventEndType.Restart)", lines[tail + 5]);
        Assert.Equal(tail + 6, lines.Length);
        Assert.DoesNotContain(lines, l => l.StartsWith("DirectlyGivePlayerItem"));
    }

    [Fact]
    public void ArrivalLines_without_a_darkness_gift_have_no_gparam_reset()
    {
        var plain = Catalog with { Gifts = Catalog.Gifts.Where(g => !g.IsDarkness).ToList() };
        var lines = WinterGiftsEmevdInjector.ArrivalLines(
            new GiftArrival(3, 1050298000, plain.Gifts[0]), plain);
        Assert.DoesNotContain(lines, l => l.StartsWith("SkipIfEventFlag(1,") || l.StartsWith("DeactivateGparam"));
        // Polling, delivered check, bounded load wait, marker wait, 11 pairs,
        // 8 zone effect clears, remove, wrap, award, delivered, arrival, restart.
        Assert.Equal(11 + 2 * plain.Gifts.Count + 8 + 6, lines.Length);
    }

    [Fact]
    public void UseLines_of_a_zone_gift_wait_its_wrapped_flag_and_the_marker_together_then_raise_its_flag()
    {
        var g = Catalog.ByKey("warm_wool");
        Assert.Equal(1050298551, g.WrappedFlag);
        Assert.Equal(1450901, g.RevealTextId);
        Assert.Equal(new[]
        {
            "IfEventFlag(AND_01, ON, TargetEventFlagType.EventFlag, 1050298551)",
            "IfCharacterHasSpEffect(AND_01, 10000, 1450950, true, ComparisonType.Equal, 1)",
            "IfConditionGroup(MAIN, PASS, AND_01)",
            "SetEventFlag(TargetEventFlagType.EventFlag, 1050298551, OFF)",
            $"SetEventFlag(TargetEventFlagType.EventFlag, {g.ActiveFlag}, ON)",
            "DisplayBlinkingMessage(1450901)",
            "IfCharacterHasSpEffect(MAIN, 10000, 1450950, false, ComparisonType.Equal, 1)",
            "EndUnconditionally(EventEndType.Restart)",
        }, WinterGiftsEmevdInjector.UseLines(g, Catalog));
    }

    [Fact]
    public void UseLines_of_an_instant_gift_apply_the_effect_without_a_flag()
    {
        var g = Catalog.ByKey("candy_cane");
        var lines = WinterGiftsEmevdInjector.UseLines(g, Catalog);
        Assert.Contains($"SetSpEffect(10000, {g.Effect!.Id})", lines);
        Assert.Equal(
            $"SetEventFlag(TargetEventFlagType.EventFlag, {g.WrappedFlag}, OFF)",
            Assert.Single(lines, l => l.StartsWith("SetEventFlag")));
        Assert.Contains($"DisplayBlinkingMessage({g.RevealTextId})", lines);
    }

    [Fact]
    public void UseLines_of_coal_only_show_the_message()
    {
        var g = Catalog.ByKey("coal");
        var lines = WinterGiftsEmevdInjector.UseLines(g, Catalog);
        Assert.DoesNotContain(lines, l => l.StartsWith("SetSpEffect"));
        Assert.Equal(
            $"SetEventFlag(TargetEventFlagType.EventFlag, {g.WrappedFlag}, OFF)",
            Assert.Single(lines, l => l.StartsWith("SetEventFlag")));
        Assert.Contains($"DisplayBlinkingMessage({g.RevealTextId})", lines);
        Assert.Equal(7, lines.Length);
    }

    [Fact]
    public void UseLines_of_the_darkness_gift_raise_its_flag()
    {
        var g = Catalog.ByKey("christmas_night");
        Assert.Contains(
            $"SetEventFlag(TargetEventFlagType.EventFlag, {g.ActiveFlag}, ON)",
            WinterGiftsEmevdInjector.UseLines(g, Catalog));
    }

    [Fact]
    public void LoopLines_apply_only_a_missing_effect_and_clear_it_when_the_flag_drops()
    {
        // Re-applied every second, the max HP and stamina bars flickered
        // (seen in game on Hangover and Frost). The effect is permanent: a
        // flag dropped by anything but the arrival must still take it off.
        var g = Catalog.ByKey("warm_wool");
        Assert.Equal(new[]
        {
            $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
            $"SkipIfCharacterHasSpEffect(1, 10000, {g.Effect!.Id}, true, ComparisonType.Equal, 1)",
            $"SetSpEffect(10000, {g.Effect!.Id})",
            "WaitFixedTimeSeconds(1)",
            $"EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
            $"ClearSpEffect(10000, {g.Effect!.Id})",
            "EndUnconditionally(EventEndType.Restart)",
        }, WinterGiftsEmevdInjector.LoopLines(g));
    }

    [Fact]
    public void DarknessLoopLines_deactivate_when_the_flag_drops()
    {
        var g = Catalog.ByKey("christmas_night");
        Assert.Equal(new[]
        {
            $"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
            "ActivateGparamOverride(0, 0)",
            "WaitFixedTimeSeconds(2)",
            $"EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, {g.ActiveFlag})",
            "DeactivateGparamOverride(0)",
            "EndUnconditionally(EventEndType.Restart)",
        }, WinterGiftsEmevdInjector.DarknessLoopLines(g));
    }

    [Fact]
    public void Inject_throws_without_event_0()
    {
        var emevd = new EMEVD();
        var ex = Assert.Throws<InvalidOperationException>(() => WinterGiftsEmevdInjector.Inject(
            emevd, null!, Catalog, new[] { new GiftArrival(10, 1050298000, Catalog.ByKey("coal")) }));
        Assert.StartsWith("winter:", ex.Message);
        Assert.Empty(emevd.Events);
    }

    [Fact]
    public void Inject_creates_one_event_per_arrival_use_and_loop_and_parses()
    {
        var events = BuildEvents();
        if (events == null)
            return;

        var plan = new[]
        {
            new GiftArrival(10, 1050298000, Catalog.ByKey("warm_wool")),
            new GiftArrival(11, 1050298001, Catalog.ByKey("coal")),
        };
        var emevd = new EMEVD();
        emevd.Events.Add(new EMEVD.Event(0));
        WinterGiftsEmevdInjector.Inject(emevd, events, Catalog, plan);

        int zoneLoops = Catalog.Gifts.Count(g =>
            g.Duration.Kind == GiftDurationKind.Zone && g.Effect != null && !g.IsDarkness);
        int expected = plan.Length + Catalog.Gifts.Count + zoneLoops + 1;
        Assert.Equal(1 + expected, emevd.Events.Count);

        var inits = emevd.Events.Single(e => e.ID == 0).Instructions
            .Where(i => i.Bank == 2000 && i.ID == 0)
            .Select(i => (long)BitConverter.ToInt32(i.ArgData, 4)).ToList();
        Assert.Equal(expected, inits.Count);
        Assert.Contains(SpeedFogIds.WinterGiftArrivalEvents.Base + 1L, inits);
        var dark = Catalog.ByKey("christmas_night");
        Assert.Contains(SpeedFogIds.WinterGiftLoopEvents.Base + (long)dark.Index, inits);

        // The bounded load wait: IF Elapsed Seconds (1[00]) and IF Condition
        // Group (0[00]) on OR_01 (-1), the group MAIN (0) waits on as PASS (1).
        var arrival = emevd.Events.Single(e => e.ID == SpeedFogIds.WinterGiftArrivalEvents.Base);
        // 13 fixed lines, an active and a wrapped flag per kind, the zone
        // effect clears, then remove, wrap, award, delivered, arrival, restart.
        int clears = 13 + 2 * Catalog.Gifts.Count;
        Assert.Equal(clears + zoneLoops + 6, arrival.Instructions.Count);
        // Clear SpEffect is 2004[21].
        var clear = arrival.Instructions[clears];
        Assert.Equal((2004, 21), (clear.Bank, clear.ID));
        Assert.Equal(10000, BitConverter.ToInt32(clear.ArgData, 0));
        Assert.Equal(1451001, BitConverter.ToInt32(clear.ArgData, 4));
        // Award Item Lot is 2003[04].
        var award = arrival.Instructions[clears + zoneLoops + 2];
        Assert.Equal((2003, 4), (award.Bank, award.ID));
        Assert.Equal(1450900, BitConverter.ToInt32(award.ArgData, 0));
        var flagWait = arrival.Instructions[7];
        Assert.Equal((sbyte)-1, (sbyte)flagWait.ArgData[0]);
        var elapsed = arrival.Instructions[8];
        Assert.Equal((1, 0), (elapsed.Bank, elapsed.ID));
        Assert.Equal((sbyte)-1, (sbyte)elapsed.ArgData[0]);
        Assert.Equal(15f, BitConverter.ToSingle(elapsed.ArgData, 4));
        var group = arrival.Instructions[9];
        Assert.Equal((0, 0), (group.Bank, group.ID));
        Assert.Equal(new byte[] { 0, 1, 0xFF }, group.ArgData.Take(3).ToArray());

        // The use event waits the wrapped flag and the marker in one group:
        // AND_01 (1), which MAIN (0) waits on as PASS (1).
        var use = emevd.Events.Single(e => e.ID == SpeedFogIds.WinterGiftUseEvents.Base);
        Assert.Equal((sbyte)1, (sbyte)use.Instructions[0].ArgData[0]);
        Assert.Equal((sbyte)1, (sbyte)use.Instructions[1].ArgData[0]);
        Assert.Equal((0, 0), (use.Instructions[2].Bank, use.Instructions[2].ID));
        Assert.Equal(new byte[] { 0, 1, 1 }, use.Instructions[2].ArgData.Take(3).ToArray());

        // The loop skips the re-application when the player holds the
        // effect: SKIP IF Character Has SpEffect is 1004[00], one line.
        var wool = Catalog.ByKey("warm_wool");
        var loop = emevd.Events.Single(e => e.ID == SpeedFogIds.WinterGiftLoopEvents.Base + wool.Index);
        var skip = loop.Instructions[1];
        Assert.Equal((1004, 0), (skip.Bank, skip.ID));
        Assert.Equal((byte)1, skip.ArgData[0]);
        Assert.Equal(wool.Effect!.Id, BitConverter.ToInt32(skip.ArgData, 8));
        Assert.Equal((byte)1, skip.ArgData[12]);   // should have
        // The count is an int here, a float in IF Character Has SpEffect.
        Assert.Equal(1, BitConverter.ToInt32(skip.ArgData, 16));
    }
}
