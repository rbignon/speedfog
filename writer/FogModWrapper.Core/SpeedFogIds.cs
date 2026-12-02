namespace FogModWrapper;

/// <summary>
/// Central registry of every EMEVD event ID range and auxiliary flag that
/// SpeedFog allocates itself. Injectors reference these instead of local
/// constants so the ranges are deconflicted in one place, and
/// SpeedFogIdsTests asserts they never overlap.
///
/// Bands:
/// - Event IDs live in the 755860000-755868699 band (the last range being
///   the relay music events, 755868000 to 755868699), safely below FogMod's
///   entity/region base (see FogModEntityMin).
/// - Auxiliary flags live at the top of FogMod's 104029xxxx flag band
///   (9000+), which FogMod's own allocator does not reach.
/// - Persistent flags come from Python's PERSISTENT_FLAG_BASE (1050290000,
///   see speedfog/constants.py); offset 1 is reserved here for the banner.
/// </summary>
public static class SpeedFogIds
{
    /// <summary>A named, capacity-bounded event ID range owned by one injector.</summary>
    public sealed record IdRange(string Owner, int Base, int Capacity)
    {
        /// <summary>Exclusive upper bound.</summary>
        public int End => Base + Capacity;
    }

    /// <summary>FogMod's entity/region allocation floor: FogMod-managed MSB
    /// parts and regions sit at or above this value, followed by SpeedFog's
    /// own MSB entity bases (death markers, Halloween decorations). The
    /// whole managed band ends at <see cref="ModEntityMaxExclusive"/>.</summary>
    public const uint FogModEntityMin = 755890000;

    /// <summary>Exclusive upper bound of the managed MSB entity band
    /// [<see cref="FogModEntityMin"/>, this). Vanilla entity ids never fall
    /// inside it, but they sit on BOTH sides: dungeon maps use 8-digit ids
    /// (30040800), open-world tiles 10-digit ones (m60: 10xxxxxxxx, m61:
    /// 20xxxxxxxx). Telling vanilla parts from managed ones therefore needs
    /// the band (<see cref="IsModManagedEntity"/>), never "below
    /// FogModEntityMin" alone, which drops every id-bearing open-world
    /// part.</summary>
    public const uint ModEntityMaxExclusive = 756000000;

    /// <summary>True for an id in the managed band (FogMod's gates, warp
    /// regions and parts, SpeedFog's death markers and decorations), false
    /// for vanilla ids (including 0, unset). Known exception outside the
    /// band: FogMod's replacement stake assets (986021940+) and their
    /// player points (986020970+, GameDataWriterE.cs:4550/4598), harmless
    /// to the current callers: ground evidence drops AEG099_* models,
    /// decorations already clone AEG099 gate assets routinely (model
    /// retargeted), and player parts are never clone sources.</summary>
    public static bool IsModManagedEntity(uint entityId) =>
        entityId >= FogModEntityMin && entityId < ModEntityMaxExclusive;

    // --- EMEVD event ID ranges ---

    public static readonly IdRange StartingItemEvents =
        new("StartingItemInjector", 755860000, 100);

    public static readonly IdRange RoundtableUnlockEvents =
        new("RoundtableUnlockInjector", 755860100, 100);

    public static readonly IdRange StartingResourceEvents =
        new("StartingResourcesInjector", 755861000, 1000);

    public static readonly IdRange BossDeathMonitorEvents =
        new("ZoneTrackingInjector", 755862000, 100);

    /// <summary>One event per (death flag, map) pair; slots are pre-partitioned
    /// per map by DeathMarkerInjector.PlanAllocations (maps run in parallel).</summary>
    public static readonly IdRange DeathMarkerEvents =
        new("DeathMarkerInjector", 755862100, 900);

    public static readonly IdRange RunCompleteEvents =
        new("RunCompleteInjector", 755863000, 1000);

    public static readonly IdRange ChapelGraceEvents =
        new("ChapelGraceInjector", 755864000, 1000);

    public static readonly IdRange WeatherEvents =
        new("WeatherInjector", 755865000, 100);

    /// <summary>One unconditional CreateAssetfollowingSFX event per map (no
    /// flag wait, unlike DeathMarkerEvents); slots are pre-partitioned per
    /// map by GateDecorInjector.PlanAllocations.</summary>
    public static readonly IdRange HalloweenDecorEvents =
        new("GateDecorInjector", 755865100, 400);

    /// <summary>One looping event in common.emevd re-applying the vanilla
    /// evergaol gparam override ([plugin.halloween] darkness).</summary>
    public static readonly IdRange HalloweenDarknessEvents =
        new("HalloweenDarknessInjector", 755865500, 100);

    /// <summary>One event per Halloween jumpscare actor (armed cluster x
    /// dungeon map), slot = the actor's index in JumpscarePlanner's plan.</summary>
    public static readonly IdRange HalloweenJumpscareEvents =
        new("HalloweenJumpscareInjector", 755865600, 100);

    /// <summary>A use event per usable race item goods (slot n = goods id
    /// - 1450800) and a removal event per goods (slot 50 + n).</summary>
    public static readonly IdRange RaceItemEvents =
        new("RaceItemsPlugin", 755865700, 100);

    /// <summary>A removal event per talisman of
    /// data/plugins/race_items_talismans.toml (slot n = the talisman's index
    /// in that list), for the Talisman Thief.</summary>
    public static readonly IdRange RaceItemTalismanEvents =
        new("RaceItemsPlugin talismans", 755865800, 200);

    /// <summary>A gift event per talisman of the same table (slot n = the
    /// talisman's index), for the Talisman Thief's thief: it awards the
    /// talisman's item lot, which shows the pickup popup.</summary>
    public static readonly IdRange RaceItemTalismanGiftEvents =
        new("RaceItemsPlugin talisman gifts", 755867000, 200);

    /// <summary>One event raising <see cref="RaceItemTalismanPageFlag"/> at
    /// game start, so the game allocates the give flags' category.</summary>
    public static readonly IdRange RaceItemTalismanPageEvents =
        new("RaceItemsPlugin talisman page", 755867200, 1);

    /// <summary>[plugin.relay]: slot 0 is the warp back to the Chapel
    /// grace, slot 1 the fast travel gate, slot 2 the warp to the Roundtable
    /// Hold, slot 3 the page flag event, slot 10 + n the warp to the entrance
    /// of connection n (n = the connection's zone-tracking flag -
    /// <see cref="ZoneFlagBase"/>).</summary>
    public static readonly IdRange RelayEvents =
        new("RelayPlugin", 755866000, 500);

    /// <summary>[plugin.relay] boss music: slot 0 is the page event, and for
    /// theme k (one distinct music id, numbered in ascending id) slot 1 + 3k
    /// is the music event, 2 + 3k the heat 1 event, 3 + 3k the heat 2
    /// event.</summary>
    public static readonly IdRange RelayMusicEvents =
        new("RelayPlugin music", 755868000, 700);

    /// <summary>[plugin.winter] gifts: slot i is the arrival event of the
    /// i-th distinct entrance of the seed.</summary>
    public static readonly IdRange WinterGiftArrivalEvents =
        new("WinterPlugin arrivals", 755866500, 400);

    /// <summary>One use event per gift kind (slot k = the gift's index).</summary>
    public static readonly IdRange WinterGiftUseEvents =
        new("WinterPlugin use", 755866900, 50);

    /// <summary>One loop event per gift kind (slot k = the gift's index).</summary>
    public static readonly IdRange WinterGiftLoopEvents =
        new("WinterPlugin loops", 755866950, 50);

    /// <summary>All event ranges, for the disjointness test.</summary>
    public static readonly IReadOnlyList<IdRange> EventRanges = new[]
    {
        StartingItemEvents,
        RoundtableUnlockEvents,
        StartingResourceEvents,
        BossDeathMonitorEvents,
        DeathMarkerEvents,
        RunCompleteEvents,
        ChapelGraceEvents,
        WeatherEvents,
        HalloweenDecorEvents,
        HalloweenDarknessEvents,
        HalloweenJumpscareEvents,
        RaceItemEvents,
        RaceItemTalismanEvents,
        RaceItemTalismanGiftEvents,
        RaceItemTalismanPageEvents,
        RelayEvents,
        RelayMusicEvents,
        WinterGiftArrivalEvents,
        WinterGiftUseEvents,
        WinterGiftLoopEvents,
    };

    // --- Auxiliary one-shot flags (FogMod band 104029xxxx, top slice) ---

    public const int ResourcesGivenFlag = 1040299000;
    public const int ItemsGivenFlag = 1040299001;
    public const int ChapelSpawnDoneFlag = 1040299002;

    /// <summary>All auxiliary flags SpeedFog claims, for the uniqueness test.</summary>
    public static readonly IReadOnlyList<int> AuxiliaryFlags = new[]
    {
        ResourcesGivenFlag,
        ItemsGivenFlag,
        ChapelSpawnDoneFlag,
    };

    // --- Shared flags (not allocated by SpeedFog) ---

    /// <summary>FogMod's Roundtable finger-pickup flag; SpeedFog sets it at
    /// start to bypass the pickup, and gates item events on it.</summary>
    public const int FingerPickupFlag = 1040292051;

    /// <summary>Persistent saved flag (PERSISTENT_FLAG_BASE + 1); guards the
    /// RUN COMPLETE banner one-shot. Offset 0 (items_spawned_flag) is
    /// allocated Python-side and arrives via graph.json.</summary>
    public const int BannerShownFlag = 1050290001;

    /// <summary>Saved flags (PERSISTENT_FLAG_BASE + 10..19) marking a
    /// Halloween jumpscare layer as played, one per chosen layer in
    /// ascending layer order; shared by every armed cluster of the layer,
    /// so a run sees at most one jumpscare per layer. The count caps
    /// [plugin.halloween] jumpscares.</summary>
    public const int HalloweenJumpscareLayerFlagBase = 1050290010;
    public const int HalloweenJumpscareLayerFlagCount = 10;

    /// <summary>Saved mirror flags of the Halloween jumpscares, set next to
    /// the zone-tracking flags before fog warps (appended to
    /// RegionToFlags). The racing mod clears the zone-tracking flags right
    /// after capture, so the jumpscare events wait on these instead: one
    /// "left" flag per chosen layer (set on every connection into the next
    /// layer, in ascending layer order like the layer flags) and one
    /// "entered" flag per armed cluster (set on every connection into it).</summary>
    public const int HalloweenJumpscareLeftFlagBase = 1050290020;
    public const int HalloweenJumpscareLeftFlagCount = 10;
    public const int HalloweenJumpscareEnteredFlagBase = 1050290030;
    public const int HalloweenJumpscareEnteredFlagCount = 70;

    /// <summary>Saved flags of the race items (category 1050290, never polled
    /// by anything else): the plugin's use event sets use flag base + n when
    /// the player uses the goods with id 1450800 + n, and the racing mod
    /// reads and clears it; the racing mod raises removal flag base + n, on
    /// which the plugin's removal event takes the goods back and clears it.
    /// Each range holds 100 flags.</summary>
    public const int RaceItemUseFlagBase = 1050290100;
    public const int RaceItemRemoveFlagBase = 1050290200;

    /// <summary>Saved removal flags of the talismans (same category): the
    /// racing mod raises base + n to take talisman n of
    /// data/plugins/race_items_talismans.toml from the player, and the
    /// plugin's talisman removal event clears it. Holds as many flags as
    /// <see cref="RaceItemTalismanEvents"/> has events.</summary>
    public const int RaceItemTalismanRemoveFlagBase = 1050290300;
    public const int RaceItemTalismanRemoveFlagCount = 200;

    /// <summary>Saved give flags of the talismans, in category 1050299 (9xxx:
    /// saved; the relay fills the rest of 1050290): the racing mod raises
    /// base + n to give talisman n to the thief, and the plugin's gift event
    /// awards the talisman's item lot and clears it. One per talisman, as many
    /// as the removal flags. Only the racing mod raises them, so the page flag
    /// event touches the category at game start, as the relay's does for
    /// 1050297: the game allocates only a category the seed's EMEVD
    /// uses.</summary>
    public const int RaceItemTalismanGiveFlagBase = 1050299000;
    public const int RaceItemTalismanPageFlag = 1050299999;

    /// <summary>ItemLotParam_map rows of the talisman gifts: talisman n's lot
    /// at base + 2n, the odd ids left empty (the game awards the row after a
    /// lot with it), so 1451100-1451499 for the 200 talismans the flags
    /// allow. Vanilla and a seed's item randomizer have no lot there (checked
    /// 2026-11-28).</summary>
    public const int RaceItemTalismanItemLotBase = 1451100;

    /// <summary>First zone-tracking flag (Python's EVENT_FLAG_BASE, see
    /// speedfog/constants.py): connection n of graph.json carries flag
    /// base + n.</summary>
    public const int ZoneFlagBase = 1050294000;

    /// <summary>Saved flags of [plugin.relay] (same category), all driven
    /// from outside EMEVD (the racing mod): while the lock flag is ON no
    /// graph warp takes the player; raising the chapel flag warps the player
    /// to the Chapel grace; raising warp flag base + n warps the player to
    /// the entrance of connection n, as its fog gate would. The two warp
    /// events clear their flag. The fast travel flag is the plugin's own:
    /// its event keeps it the opposite of the travel lock flag, and the
    /// Chapel and Roundtable Hold maps only allow fast travel while it is
    /// ON. The travel lock is a separate flag from the lock, so the two
    /// jobs (inert fog gates, refused fast travel) are driven apart.
    /// Raising the Roundtable warp flag warps the player to the Roundtable
    /// Hold.</summary>
    public const int RelayLockFlag = 1050290500;
    public const int RelayChapelWarpFlag = 1050290501;
    public const int RelayFastTravelFlag = 1050290502;
    public const int RelayTravelLockFlag = 1050290503;
    public const int RelayRoundtableWarpFlag = 1050290504;
    public const int RelayWarpFlagBase = 1050290510;
    public const int RelayWarpFlagCount = 490;

    /// <summary>Saved flags of the relay's second category (1050297xxx):
    /// <see cref="RelayLootFlagCount"/> loot flags from
    /// <see cref="RelayLootFlagBase"/>, <see cref="RelayTokenBits"/> token
    /// bit flags from <see cref="RelayTokenFlagBase"/>, and the page flag.</summary>
    public const int RelayLootFlagBase = 1050297000;
    public const int RelayLootFlagCount = 200;
    public const int RelayTokenFlagBase = 1050297900;
    public const int RelayTokenBits = 24;
    public const int RelayPageFlag = 1050297999;

    /// <summary>Temporary flags of the relay's boss music (category 1050292,
    /// 2xxx: reset at every area reload and at a rest). The racing mod raises
    /// the music flag of theme k, <see cref="RelayMusicFlagBase"/> + k, to
    /// make the seed play the theme and lowers it to stop it; it raises
    /// <see cref="RelayMusicHeatFlag1"/> and <see cref="RelayMusicHeatFlag2"/>
    /// alongside a music flag for the theme's second and third movements. Only
    /// the racing mod writes them, so the seed's page event raises
    /// <see cref="RelayMusicPageFlag"/> once at game start, for the game to
    /// allocate the category.</summary>
    public const int RelayMusicFlagBase = 1050292000;
    public const int RelayMusicFlagCount = 200;
    public const int RelayMusicHeatFlag1 = 1050292900;
    public const int RelayMusicHeatFlag2 = 1050292901;
    public const int RelayMusicPageFlag = 1050292999;

    /// <summary>SpEffectParam ids of the relay's rune effects: a block of
    /// <see cref="RelayRuneSpEffectCount"/> rows from this base.</summary>
    public const int RelayRuneSpEffectBase = 755891000;
    public const int RelayRuneSpEffectCount = 200;

    /// <summary>Saved flags of the winter gifts (category 1050298, free of the
    /// relay's 1050297): an arrival flag per distinct entrance of the seed
    /// (offsets 0-399), an active flag per gift kind (500-549), a wrapped
    /// flag per gift kind (550-599, ON while the held gift goods holds that
    /// kind), and a delivered flag per arrival flag (600-999, same index),
    /// raised once the entrance's gift was handed over so a re-entry gives
    /// nothing.</summary>
    public const int WinterGiftArrivalFlagBase = 1050298000;
    public const int WinterGiftArrivalFlagCount = 400;
    public const int WinterGiftActiveFlagBase = 1050298500;
    public const int WinterGiftActiveFlagCount = 50;
    public const int WinterGiftWrappedFlagBase = 1050298550;
    public const int WinterGiftWrappedFlagCount = 50;
    public const int WinterGiftDeliveredFlagBase = 1050298600;
    public const int WinterGiftDeliveredFlagCount = 400;

    /// <summary>Winter gifts param ids: the one gift EquipParamGoods row
    /// (every kind shares it, so the inventory holds one entry), the
    /// ItemLotParam_map row the arrival awards it through (the pickup popup;
    /// no row may follow it, the game would award that chain), its marker
    /// SpEffect, the catalogue's effect SpEffects within the effect range,
    /// the reveal texts (EventTextForMap, gift kind k at base + k) and the
    /// menu icon id. Above the race items' range and the phantom skins; the
    /// icon id right after the race items' icon range (60385-60414).</summary>
    public const int WinterGiftGoodsId = 1450900;
    public const int WinterGiftItemLotId = 1450900;
    public const int WinterGiftMarkerId = 1450950;
    public const int WinterGiftRevealTextIdBase = 1450900;
    public const int WinterGiftMaxKinds = 50;
    public const int WinterGiftEffectIdMin = 1451000;
    public const int WinterGiftEffectIdMax = 1451099;
    public const int WinterGiftIconId = 60415;

    /// <summary>Reserved EquipParamGoods and SpEffectParam ids of the race
    /// items (vanilla has neither, adjacent to the phantom skins range).</summary>
    public const int RaceItemParamIdMin = 1450800;
    public const int RaceItemParamIdMax = 1450899;

    /// <summary>Highest race item goods id: the goods rows and their marker
    /// SpEffects (same id) sit below the effect slice, so a marker never takes
    /// an effect's id.</summary>
    public const int RaceItemGoodsIdMax = 1450819;

    /// <summary>SpEffectParam ids of the race items' effect rows (applied by
    /// the racing mod): a slice of the param range above, right after the
    /// goods ids.</summary>
    public const int RaceItemEffectIdMin = 1450820;
    public const int RaceItemEffectIdMax = 1450849;

    /// <summary>SpEffectParam ids of the race items' impact rows (applied once
    /// by the racing mod when the item lands, after its effect), and the ids
    /// of the BehaviorParam_PC, Bullet and AtkParam_Pc rows an impact fires
    /// (each param its own namespace; vanilla has no row there, checked
    /// 2026-11-28). The same numbers as the Hunter's NpcParam rows below,
    /// another namespace.</summary>
    public const int RaceItemImpactIdMin = 1450850;
    public const int RaceItemImpactIdMax = 1450879;

    /// <summary>Reserved NpcParam and NpcThinkParam ids of the Hunter race item
    /// (vanilla tops out at 1300000 below 500000000 in both; the enemy
    /// randomizer's adjacent-row walks start at vanilla ids and never reach
    /// here): one NpcParam clone of Margit per enemy tier, tier t at
    /// <see cref="RaceItemNpcParamIdMin"/> + t - 1, and his think row at
    /// <see cref="RaceItemNpcParamIdMin"/>. Namespaces are per param, so the
    /// goods and SpEffect ids above are not in conflict.</summary>
    public const int RaceItemNpcParamIdMin = 1450850;
    public const int RaceItemNpcParamIdMax = 1450899;

    /// <summary>Enemy tiers (1 to 20 base game, 21 to 34 DLC): the Hunter has
    /// one NpcParam row per tier.</summary>
    public const int RaceItemHunterTierCount = 34;

    // --- MSB entity ID bases (not EMEVD event ids; a separate id space) ---

    /// <summary>DeathMarkerInjector's per-map entity ID allocation floor:
    /// bloodstain markers are placed at or above this value. Also doubles as
    /// the exclusive upper bound of FogMod's own entity range (see
    /// FogModEntityMin), the boundary between the two bands.</summary>
    public const uint DeathMarkerEntityBase = 755900000;

    /// <summary>MSB entity IDs for Halloween gate decorations. Disjoint from
    /// FogMod (<see cref="FogModEntityMin"/>, 755890000+) and the death
    /// markers (<see cref="DeathMarkerEntityBase"/>, 755900000+).</summary>
    public const uint HalloweenDecorEntityBase = 755910000;

    /// <summary>MSB entity IDs for the Halloween jumpscare actors, one per
    /// event slot of <see cref="HalloweenJumpscareEvents"/>. Above the
    /// decorations (<see cref="HalloweenDecorEntityBase"/>, 755910000+),
    /// inside the managed band so no injector takes an actor for a
    /// vanilla clone source.</summary>
    public const uint HalloweenJumpscareEntityBase = 755920000;

    // --- Param row IDs (not entity IDs; separate namespace per PARAM) ---

    // Param row namespaces are per-PARAM (NpcThinkParam, NpcParam,
    // SpEffectParam, Bullet, AtkParam_Npc never share ids), so the same three
    // numeric values below are reused across the eleven rows with no collision
    // (Bullet additionally owns the pulse band 755890003-005 and the flame
    // band 755890006-008, SpEffectParam the near-warp marker 755890003).
    // They sit in FogMod's entity band only by convention (params and entities
    // are unrelated id spaces); no vanilla row in any of the five params
    // comes anywhere near them, and phantom skins (1450700-1450799) /
    // FogMod scaling (7800000-7804487) live in disjoint SpEffectParam
    // territory.
    private const int ParamRowBase0 = 755890000;
    private const int ParamRowBase1 = 755890001;
    private const int ParamRowBase2 = 755890002;

    /// <summary>NpcParam row for the Aging Untouchable minor boss: a clone
    /// of vanilla 52800086 with boss-level HP/runes and nerflantern's
    /// resident 20011471 scrubbed from its slots. Deliberately outside the 5280xxxx
    /// band: the item randomizer's always-on nerflantern option patches
    /// every 5280-band NpcParam row, and the boss's vulnerability must
    /// stay under SpeedFog's control.</summary>
    public const int UntouchableBossNpcRow = ParamRowBase0;

    /// <summary>SpEffectParam row for the boss's partial wall: a clone of
    /// the vanilla parry-window effect 20011471 (category 1001) with the
    /// eight damage-type cut rates lowered and vanilla's boss damage-level
    /// table (5300) folded in, i.e. the vanilla wall's shape with damage
    /// let through. Not resident on the NpcParam
    /// row: it replaces the vanilla full wall (20011470) inside the wall
    /// event the enemy randomizer copies for each placed boss, so the
    /// vanilla flow clears it on the first parry.</summary>
    public const int UntouchableBossSpEffectRow = ParamRowBase0;

    /// <summary>Vanilla MSB entity id of the allowlist source part
    /// (c5280_9000 in m61_49_42); enemy_assignments values equal to it
    /// mark enemy-randomizer-placed untouchable bosses.</summary>
    public const uint UntouchableSourceEntity = 2049420200;

    /// <summary>NpcParam row for the decorative Halloween ambushers: a
    /// clone of the species template (AmbientSpawnInjector.AmbusherProfile:
    /// Sage's Cave skeleton 35000030 by default, or basilisk 41500060) with
    /// token HP, no runes, and the near-zero attack SpEffect attached.</summary>
    public const int DecorativeAmbusherNpcRow = ParamRowBase1;

    /// <summary>SpEffectParam row multiplying the ambushers' attack power
    /// rates down to near zero: a clone of the tier-1 scaling row (7010,
    /// see docs/enemy-scaling.md).</summary>
    public const int DecorativeAmbusherSpEffectRow = ParamRowBase1;

    /// <summary>NpcParam row for the hostile Halloween greeters: a clone of
    /// the species template (AmbientSpawnInjector.GreeterProfile: Aging
    /// Untouchable 52800086 by default, or wormface 45700030) whose area
    /// scaling is swapped for a fixed base-game tier, with no runes and no
    /// item drop.</summary>
    public const int HostileGreeterNpcRow = ParamRowBase2;

    /// <summary>NpcThinkParam row for the hostile Halloween greeters: a
    /// clone of the species' think row (AmbientSpawnInjector.GreeterProfile:
    /// Aging Untouchable 52800000 by default, or wormface 45700100), vanilla
    /// AI with every perception radius capped at a short aggro distance.</summary>
    public const int HostileGreeterThinkRow = ParamRowBase0;

    /// <summary>NpcParam row of the Halloween jumpscare actors: the greeter
    /// recipe (flat GREETER_TIER clone of 52800086, no runes, no drop) under
    /// its own id, written whenever jumpscares are on, greeters or not.
    /// NpcParam uses 755890000-002 otherwise (the Bullet and SpEffect
    /// 755890003 rows live in other params).</summary>
    public const int HalloweenJumpscareNpcRow = 755890003;

    /// <summary>NpcThinkParam row for the Aging Untouchable boss: a clone
    /// of 52800000 whose battleGoalID selects SpeedFog's own battle script
    /// (<see cref="UntouchableBossBattleGoal"/>), leaving the ambient
    /// untouchables on the vanilla bytecode script. ParamRowBase0 in this
    /// namespace is <see cref="HostileGreeterThinkRow"/>.</summary>
    public const int UntouchableBossThinkRow = ParamRowBase1;

    /// <summary>Bullet row for the boss's frenzy beam: a clone of Frenzied
    /// Burst (10732000, SFX in the common bundle) whose atkId points at
    /// <see cref="UntouchableBeamAtkRow"/>.</summary>
    public const int UntouchableBeamBulletRow = ParamRowBase0;

    /// <summary>AtkParam_Npc row carrying the beam's damage: a clone of the
    /// lantern swing (5280115, magic, no throw). Player spells only have
    /// AtkParam_Pc rows, so an NPC-fired Frenzied Burst needs this one.</summary>
    public const int UntouchableBeamAtkRow = ParamRowBase0;

    /// <summary>SpEffectParam row applied by the copied wall event right
    /// after the break VFX, once the partial wall is cleared: a permanent
    /// clone of the break VFX effect 20011472 (category 0, no VFX) whose
    /// eight cut rates make the boss take twice the vanilla damage, four
    /// times what it took behind the partial wall.</summary>
    public const int UntouchableBrokenSpEffectRow = ParamRowBase2;

    /// <summary>SpEffectParam row of the Aging Untouchable's near-warp
    /// marker: a copy of vanilla's fieldless warp marker 20011452 (which
    /// animation 3000 applies for the far teleport). StaticModBuilder's
    /// UntouchableTaePatcher adds a type-66 event applying it to the burst
    /// (animation 3001) right after its hit, and the boss battle script
    /// answers it with the near teleport's warp when one is pending.
    /// FogModWrapper writes the row in every seed, boss placed or not: the
    /// patched anibnd ships with every seed and every untouchable plays
    /// 3001.</summary>
    public const int UntouchableNearWarpMarkerSpEffect = 755890003;

    /// <summary>First of three consecutive Bullet rows (755890003-005): the
    /// lantern's ambient pulse bullets (vanilla 205280000-002, judges
    /// 100-102) cloned without their madness SpEffect, referenced by the boss
    /// behavior variation only.</summary>
    public const int UntouchablePulseBulletBase = 755890003;

    /// <summary>First of three consecutive Bullet rows (755890006-008): the
    /// boss's flame nova, Midra's Flame of Frenzy chain (210730000 ->
    /// 210730005 -> 210730006, SFX in commoneffects_dlc02) cloned without
    /// its madness rider and re-chained, the root fanned out to four
    /// directions; referenced by the boss behavior variation only (judge
    /// <see cref="UntouchableFlameJudge"/>).</summary>
    public const int UntouchableFlameBulletBase = 755890006;

    /// <summary>AtkParam_Npc row carrying the flame nova's damage: a clone
    /// of the lantern swing (5280115), like <see cref="UntouchableBeamAtkRow"/>.
    /// ParamRowBase0 in this namespace is the beam's row.</summary>
    public const int UntouchableFlameAtkRow = ParamRowBase1;

    // --- Icon ids (not entity ids, not param row ids; a third id namespace) ---

    /// <summary>Icon id for the Halloween Golden Seed pumpkin icon. The
    /// texture MENU_ItemIcon_60383 ships in the speedfog-icons
    /// overlay's 05_dummy.tpf.dcx superset; the id is u16-safe and far
    /// above every vanilla icon id (max ~8490). Vanilla iconId: 383.</summary>
    public const int HalloweenGoldenSeedIcon = 60383;

    /// <summary>Icon id for the Halloween Sacred Tear icon, a corrupted
    /// burning-chalice artwork (MENU_ItemIcon_60384, same overlay).
    /// Vanilla iconId: 384 (EquipParamGoods row 10020, renamed
    /// "Profane Tear" by the text catalogue).</summary>
    public const int HalloweenSacredTearIcon = 60384;

    /// <summary>Icon ids of the race items (MENU_ItemIcon_60385..60414, shipped
    /// by the speedfog-icons overlay), after the Halloween ones.</summary>
    public const int RaceItemIconIdMin = 60385;
    public const int RaceItemIconIdMax = 60414;

    /// <summary>Icon ids of the winter theme's Golden Seed (a snowball with a
    /// snowman's face) and Sacred Tear (a flute of champagne), which
    /// data/plugins/winter.toml renames: MENU_ItemIcon_60416 and 60417, same
    /// overlay, right after the winter gift's <see cref="WinterGiftIconId"/>.
    /// Vanilla iconIds: 383 and 384.</summary>
    public const int WinterGoldenSeedIcon = 60416;
    public const int WinterSacredTearIcon = 60417;

    // --- FMG text ids (NpcName.fmg entry ids: a separate namespace from
    //     entity ids, event ids and param rows) ---

    /// <summary>NpcName entries BossNameInjector adds for a relocated enemy
    /// whose display name has no vanilla NpcName entry (graph.json boss_names):
    /// one id per distinct name, engus + frafr. Vanilla ids sit in the
    /// 9xxxxxxxx band and the Item Randomizer's editnames allocator (off in
    /// SpeedFog) starts at 907770000, so the 75589xxxx SpeedFog band is free
    /// here.</summary>
    public static readonly IdRange BossNameFmgIds =
        new("BossNameInjector", 755890000, 100);

    // --- Behavior ids (a fourth id kind: the battle-script id selected by
    //     NpcThinkParam.battleGoalID, NpcParam.behaviorVariationId, and a
    //     TAE bullet judge id; none of them is a param row id) ---

    /// <summary>NpcThinkParam.battleGoalID of the boss: the game loads
    /// script/755890_battle.luabnd.dcx (source under
    /// data/mods-src/speedfog/script/, repacked at bootstrap).</summary>
    public const int UntouchableBossBattleGoal = 755890;

    /// <summary>NpcParam.behaviorVariationId of the boss clone. BehaviorParam
    /// rows are keyed by <see cref="BehaviorRowId"/>, so the boss's rows live
    /// at 275589xxx, disjoint from vanilla c5280's 252800xxx.</summary>
    public const int UntouchableBossBehaviorVariation = 75589;

    /// <summary>TAE bullet judge id written on animation 3004's retargeted
    /// events by StaticModBuilder's UntouchableTaePatcher (which references
    /// this project for it).
    /// Vanilla c5280 uses judges 100-115 and 500; 150 resolves to nothing
    /// under variation 52800, so the patched animation stays inert for
    /// ambient untouchables.</summary>
    public const int UntouchableBeamJudge = 150;

    /// <summary>TAE bullet judge id of the flame nova, written by the same
    /// patcher on three more of animation 3004's events, between the beam
    /// ones. 151 resolves to nothing under variation 52800 as well.</summary>
    public const int UntouchableFlameJudge = 151;

    /// <summary>BehaviorParam row id for a (variation, judge) pair: the
    /// game's own composite key (vanilla c5280 judge 100 is 252800100).</summary>
    public static int BehaviorRowId(int variationId, int judgeId)
        => 200000000 + variationId * 1000 + judgeId;
}
