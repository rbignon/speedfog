using System.Linq;
using FogModWrapper.Common;
using FogModWrapper.Models;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Start;

/// <summary>
/// Injects starting item events into the common.emevd after FogMod writes.
/// Uses DirectlyGivePlayerItem to give items by type + ID, which is not affected
/// by Item Randomizer (unlike AwardItemLot which uses ItemLotParam).
/// </summary>
public static class StartingItemInjector
{
    // Base event ID for our starting item events (using a safe range)
    private static readonly int BASE_EVENT_ID = SpeedFogIds.StartingItemEvents.Base;

    // Flag set when player picks up the Tarnished's Wizened Finger
    private const int FINGER_PICKUP_FLAG = SpeedFogIds.FingerPickupFlag;

    // Flag to track if we already gave the starting items (prevents re-giving on reload)
    private const int ITEMS_GIVEN_FLAG = SpeedFogIds.ItemsGivenFlag;

    // Vanilla flag: common.emevd event 780 (1.17) sets this ON (vanilla
    // Torrent appearance) when none of 6700-6703 is already on. That event
    // has already run by the time this delivery event fires on a fresh
    // save, so setting a default skin flag (6701-6703) without also
    // clearing 6700 would leave two of 6700-6703 on at once. The engine
    // invariant is exactly one of them ON; clearing 6700 restores it instead
    // of shipping the untested both-flags-on state.
    private const int TORRENT_VANILLA_SKIN_FLAG = 6700;

    // "Attire menu announced" flag read and set by the grace talk ESD: with
    // it ON the ESD adds the Torrent attire menu entry without showing the
    // one-time "The spectral steed's appearance can now be changed" dialog.
    private const int TORRENT_ATTIRE_ANNOUNCED_FLAG = 69560;

    // ItemType enum names for DirectlyGivePlayerItem instruction
    // Must match EMEDF enum: Weapon=0, Armor=1, Ring=2, Goods=3
    private static readonly string[] ItemTypeNames = { "ItemType.Weapon", "ItemType.Armor", "ItemType.Ring", "ItemType.Goods" };

    // Auxiliary event flags that the game checks to unlock weapon infusion affinities.
    // DirectlyGivePlayerItem puts items in inventory but doesn't set these flags,
    // so the Ashes of War menu won't show the corresponding affinities without them.
    // Source: Item Randomizer itemevents.txt event 1450 / CharacterWriter.cs
    private static readonly Dictionary<int, int> WhetbladeFlags = new()
    {
        { 8970, 65610 },  // Iron Whetblade → Heavy, Keen, Quality
        { 8971, 65640 },  // Red-Hot Whetblade → Fire, Flame Art
        { 8972, 65660 },  // Sanctified Whetblade → Lightning, Sacred
        { 8973, 65680 },  // Glintstone Whetblade → Magic, Cold
        { 8974, 65720 },  // Black Whetblade → Poison, Blood, Occult
    };

    // Event flag checked by the summon monument ESD (t000002100) to determine if
    // spirit ash summoning is available. DirectlyGivePlayerItem gives the bell but
    // doesn't set this flag, so the monument won't show the summon option without it.
    // Source: Item Randomizer itemevents.txt event 2100
    private const int SPIRIT_CALLING_BELL_GOOD_ID = 8158;
    private const int SPIRIT_CALLING_BELL_FLAG = 60110;

    // Vanilla event flag set when the player has activated 2+ Great Runes at Divine Towers.
    // Checked by sending gate events (e.g. Deeproot→Leyndell, event 12032500 in fogevents.txt)
    // and the Leyndell capital barrier. Giving restored Great Runes via DirectlyGivePlayerItem
    // does NOT set this flag — the vanilla game only sets it via Divine Tower activation.
    private const int GREAT_RUNES_ACTIVATED_FLAG = 182;

    // Restored Great Rune Good IDs (191-196). When any 2+ are given, we must also
    // set GREAT_RUNES_ACTIVATED_FLAG so vanilla gate checks pass.
    private static readonly HashSet<int> GreatRuneGoodIds = new()
    {
        191,  // Godrick's Great Rune
        192,  // Radahn's Great Rune
        193,  // Morgott's Great Rune
        194,  // Rykard's Great Rune
        195,  // Mohg's Great Rune
        196,  // Malenia's Great Rune
    };

    // Torrent cosmetic skin regalia Good IDs (Tarnished Pack showcase), given
    // at start when TorrentSkinsData.Unlock is true.
    // Public: UniqueItemNeutralizer counts these grants against possession caps.
    public static readonly int[] RegaliaGoods =
    {
        2009600,  // Tree Sentinel Torrent skin
        2009610,  // Carian Silver Torrent skin
        2009620,  // Funereal Night Torrent skin
    };

    /// <summary>
    /// The auxiliary flags the delivery event raises with
    /// <paramref name="goodIds"/> (the goods <see cref="Inject"/> is given):
    /// each whetblade's infusion flag, the Spirit Calling Bell's summoning
    /// flag, and the Great Runes flag when two or more restored Great Runes
    /// are among them. They are up from the start of a run, so an item lot
    /// row the item randomizer gave one of them as its acquisition flag is
    /// never awarded.
    /// </summary>
    public static IReadOnlySet<int> AuxiliaryFlags(IEnumerable<int> goodIds)
    {
        var goods = goodIds.ToList();
        var flags = goods.Select(AuxiliaryFlag).OfType<int>().ToHashSet();
        if (RaisesGreatRunesFlag(goods))
            flags.Add(GREAT_RUNES_ACTIVATED_FLAG);
        return flags;
    }

    // The game's own flag of a Great Rune held (171 to 176, in the order of
    // the restored runes' good ids 191 to 196). Common event 19003130 raises
    // a rune's flag as soon as the player holds it, restored or not, and the
    // item randomizer gives the unrestored rune's lot row that same flag.
    private const int GREAT_RUNE_HELD_FLAG_BASE = 171;
    private const int FIRST_GREAT_RUNE_GOOD_ID = 191;

    /// <summary>
    /// Every flag <paramref name="goodIds"/> put up from the start of a run:
    /// the ones the delivery event raises (<see cref="AuxiliaryFlags"/>) and,
    /// for each restored Great Rune among them, the flag the game raises on
    /// its own once the rune is held. An item lot row the item randomizer
    /// gave one of them as its acquisition flag is never awarded.
    /// </summary>
    public static IReadOnlySet<int> FlagsUpFromStart(IEnumerable<int> goodIds)
    {
        var goods = goodIds.ToList();
        var flags = AuxiliaryFlags(goods).ToHashSet();
        foreach (int id in goods.Where(GreatRuneGoodIds.Contains))
            flags.Add(GREAT_RUNE_HELD_FLAG_BASE + (id - FIRST_GREAT_RUNE_GOOD_ID));
        return flags;
    }

    /// <summary>The flag the delivery event raises along with one good, null
    /// for a good without one.</summary>
    private static int? AuxiliaryFlag(int goodId) =>
        WhetbladeFlags.TryGetValue(goodId, out int flag) ? flag
        : goodId == SPIRIT_CALLING_BELL_GOOD_ID ? SPIRIT_CALLING_BELL_FLAG
        : null;

    private static bool RaisesGreatRunesFlag(IEnumerable<int> goodIds) =>
        goodIds.Count(id => GreatRuneGoodIds.Contains(id)) >= 2;

    /// <summary>
    /// Inject starting item events into the provided common EMEVD.
    /// Gives Good IDs (key items) and care package items (typed) at game start.
    /// </summary>
    /// <param name="commonEmevd">In-memory common.emevd to modify</param>
    /// <param name="goodIds">List of Good IDs to award (key items, great runes)</param>
    /// <param name="carePackage">List of typed care package items (weapons, armor, etc.)</param>
    /// <param name="events">Events parser for instruction generation</param>
    /// <param name="torrentSkins">
    /// Torrent cosmetic skin unlock configuration (Tarnished Pack showcase). When
    /// Unlock is true, the regalia goods are given inside this same event; when
    /// DefaultFlag is set, it is set ON once, guarded by this event's own
    /// one-shot ITEMS_GIVEN_FLAG check.
    /// </param>
    public static void Inject(EMEVD commonEmevd, List<int> goodIds, List<CarePackageItem> carePackage, Events events, TorrentSkinsData? torrentSkins = null)
    {
        var unlockRegalia = torrentSkins?.Unlock == true;
        var totalItems = goodIds.Count + carePackage.Count + (unlockRegalia ? RegaliaGoods.Length : 0);
        if (totalItems == 0)
        {
            Console.WriteLine("No starting items to inject");
            return;
        }

        Console.WriteLine($"Injecting {totalItems} starting items into common.emevd...");

        // Find the common event initialization (event 0) to add our event calls
        var initEvent = commonEmevd.Events.Find(e => e.ID == 0);
        if (initEvent == null)
        {
            Console.WriteLine("Warning: Event 0 (init) not found in common.emevd, skipping starting item injection");
            return;
        }

        // Create a single event that gives all items (more efficient than one per item)
        var evt = new EMEVD.Event(BASE_EVENT_ID);

        // Wait for finger pickup (same pattern as StartingResourcesInjector)
        evt.Instructions.Add(events.ParseAdd($"IfEventFlag(MAIN, ON, TargetEventFlagType.EventFlag, {FINGER_PICKUP_FLAG})"));

        // Exit if we already gave the items (flag-based check for unique items)
        evt.Instructions.Add(events.ParseAdd($"EndIfEventFlag(EventEndType.End, ON, TargetEventFlagType.EventFlag, {ITEMS_GIVEN_FLAG})"));

        // Give Good IDs (key items, great runes) using ItemType.Goods
        foreach (var goodId in goodIds)
        {
            evt.Instructions.Add(events.ParseAdd($"DirectlyGivePlayerItem(ItemType.Goods, {goodId}, 6001, 1)"));

            // Set the good's auxiliary flag: a whetblade's so the game
            // unlocks its infusion affinities, the bell's so summon
            // monuments recognize it.
            if (AuxiliaryFlag(goodId) is int auxFlag)
            {
                evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {auxFlag}, ON)"));
                string kind = goodId == SPIRIT_CALLING_BELL_GOOD_ID ? "spirit summon" : "infusion";
                Console.WriteLine($"  Added Good ID {goodId} + {kind} flag {auxFlag}");
            }
            else
            {
                Console.WriteLine($"  Added Good ID {goodId}");
            }
        }

        // Give Torrent regalia goods (Tarnished Pack showcase) when unlocked,
        // delivered exactly like other goods above.
        if (unlockRegalia)
        {
            foreach (var goodId in RegaliaGoods)
            {
                evt.Instructions.Add(events.ParseAdd($"DirectlyGivePlayerItem(ItemType.Goods, {goodId}, 6001, 1)"));
                Console.WriteLine($"  Added Torrent regalia Good ID {goodId}");
            }
            // The grace talk ESD (machine 2147483562 of t000001000) shows the
            // "The spectral steed's appearance can now be changed" dialog at
            // the first grace sit when the player owns a regalia and flag
            // 69560 is OFF, then sets 69560 and adds the attire menu entry.
            // With 69560 already ON it adds the menu entry directly, no
            // dialog. We hand the regalia at run start, so pre-announce here
            // to spare the player the popup mid-run; non-showcase seeds keep
            // the vanilla announce on organic regalia pickup.
            evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {TORRENT_ATTIRE_ANNOUNCED_FLAG}, ON)"));
            Console.WriteLine($"  Set Torrent attire announced flag ({TORRENT_ATTIRE_ANNOUNCED_FLAG}), grace popup suppressed");
        }

        // Set the "2+ Great Runes activated" vanilla flag if we gave enough Great Runes.
        // Without this, sending gates (Deeproot→Leyndell) and the capital barrier
        // show "not enough Great Runes" even though the items are in inventory.
        int greatRuneCount = goodIds.Count(id => GreatRuneGoodIds.Contains(id));
        if (RaisesGreatRunesFlag(goodIds))
        {
            evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {GREAT_RUNES_ACTIVATED_FLAG}, ON)"));
            Console.WriteLine($"  Set Great Runes activated flag ({GREAT_RUNES_ACTIVATED_FLAG}) — {greatRuneCount} runes given");
        }

        // Give care package items with their specific ItemType
        // Skip type >= 4 (Gem/Ash of War) — not supported by DirectlyGivePlayerItem,
        // runtime-spawned by the racing mod instead
        foreach (var item in carePackage.Where(i => i.Type < 4))
        {
            var itemType = item.Type >= 0 && item.Type < ItemTypeNames.Length
                ? ItemTypeNames[item.Type]
                : "ItemType.Goods";
            evt.Instructions.Add(events.ParseAdd($"DirectlyGivePlayerItem({itemType}, {item.Id}, 6001, 1)"));
            Console.WriteLine($"  Added {itemType} {item.Name} (id={item.Id})");
        }

        // Log skipped gem items
        foreach (var item in carePackage.Where(i => i.Type >= 4))
        {
            Console.WriteLine($"  Skipping gem item {item.Name} (id={item.Id}, runtime-spawned by mod)");
        }

        // One-shot default Torrent skin flag: fires exactly once per save because
        // it shares this event's own ITEMS_GIVEN_FLAG guard, so it must be set
        // before that guard flag is set below.
        if (torrentSkins?.DefaultFlag > 0)
        {
            // Vanilla common event 780 already set 6700 (vanilla appearance)
            // by the time this event runs on a fresh save: clear it first so
            // exactly one of 6700-6703 stays ON, matching the engine's own
            // invariant instead of leaving both 6700 and the default flag on.
            evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {TORRENT_VANILLA_SKIN_FLAG}, OFF)"));
            evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {torrentSkins.DefaultFlag}, ON)"));
            Console.WriteLine($"  Cleared vanilla Torrent skin flag ({TORRENT_VANILLA_SKIN_FLAG}), set default Torrent skin flag ({torrentSkins.DefaultFlag})");
        }

        // Set flag so we don't give items again on reload
        evt.Instructions.Add(events.ParseAdd($"SetEventFlag(TargetEventFlagType.EventFlag, {ITEMS_GIVEN_FLAG}, ON)"));

        // Add event to EMEVD
        commonEmevd.Events.Add(evt);

        // Add initialization call to event 0 (same pattern as StartingResourcesInjector)
        // arg0 = 0 (unused)
        initEvent.Instructions.Add(EmevdHelper.InitializeEvent(BASE_EVENT_ID, 0));

        Console.WriteLine("Starting item events injected successfully");
    }
}
