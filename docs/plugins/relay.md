# Relay Plugin

Lets an outside driver (the racing mod) hold a player in place and move them
along the graph by raising event flags: a lock on every graph warp, a travel
lock on fast travel from the Chapel and the Roundtable Hold, a warp to the
entrance of any connection, a warp back to the Chapel grace and a warp to the
Roundtable Hold. The build also exports what each boss of the graph but the
final one gives (runes and items), so the driver can hand a boss's loot to
the teammates of the runner who killed it, and adds events that play any
boss's theme, and its later movements, while the driver raises flags, so the
driver can let a player hear the fight another player is in. This is the
seed side of relay races, where a team's runners take turns on one run.
Opt-in via config:

```toml
[plugin.relay]
enabled = true
```

`enabled` is the only setting. With the plugin on and the lock flag OFF, the
gate events run as they do without it (the added instructions pass through),
and with the travel lock OFF fast travel is as it is without it.

## Flags

From `SpeedFogIds`. Saved: the locks and the warp flags in category
1050290, the loot, token and page flags in category 1050297 ("Second flag
category" below). Temporary: the boss music flags in category 1050292 ("Boss
music" below). Nothing in the seed raises the driver's flags: they are
driven from outside EMEVD.

| Flag | Effect |
|------|--------|
| 1050290500 (lock) | While ON, no graph warp takes the player: the fog gates are inert |
| 1050290501 (Chapel warp) | Raised: warps the player to the Chapel grace, then clears itself |
| 1050290503 (travel lock) | While ON, the Chapel and Roundtable Hold maps refuse fast travel |
| 1050290504 (Roundtable warp) | Raised: warps the player to the Roundtable Hold, then clears itself |
| 1050290510 + n (connection warp) | Raised: warps the player to the entrance of connection n, then clears itself |
| 1050297000 + i (loot received) | Never read by the seed: the driver's record that it gave loot entry i ("Boss loot") |
| 1050297900 + b (token) | Never read by the seed: bit b of a 24-bit value the driver writes into a save to recognize it |
| 1050292000 + k (music) | While ON, the theme k plays; lowered, it stops ("Boss music") |
| 1050292900 (heat 1) | ON with a music flag: the theme's second movement |
| 1050292901 (heat 2) | ON with a music flag: the theme's third movement |

The ids are published in `graph.json` under `relay` (`lock_flag`,
`chapel_warp_flag`, `travel_lock_flag`, `roundtable_warp_flag`,
`warp_flag_base`, `zone_flag_base`, `warp_flag_count`, `token_flag_base`,
`token_bits`), each loot flag in its entry of `relay.loot`
(`received_flag`), the music flag of each boss in `relay.music` (`flag`)
with the two heat flags (`heat_flags`), and a driver reads them there
instead of mirroring them.

Flags 1050290502 (the fast travel gate below), 1050297999 (the page flag,
"Second flag category") and 1050292999 (the music page flag, "Boss music")
are the plugin's own: a driver never writes them.

The lock and the travel lock are separate so that a driver can make the
fog gates inert without closing fast travel:

| Lock | Travel lock | Fog gates | Fast travel from the Chapel and the Roundtable Hold |
|------|-------------|-----------|------------------------------------------------------|
| OFF | OFF | work | allowed |
| ON | OFF | inert | allowed |
| ON | ON | inert | refused |

The lock alone suits a player who must stop taking gates but may still
travel, as a relay runner who has played their quota of zones; both suit a
player held in place at the Chapel or the Roundtable Hold, as a runner
waiting for their turn. The travel lock alone (gates working, fast travel
refused from those two maps) is possible but has no use so far.

`n` is the connection's zone-tracking flag minus 1050294000 (`flag_id` in
`graph.json`), so a driver that knows which connection a runner took derives
the warp flag from it. The plugin holds 490 warp flags; a seed with a
connection flag beyond that fails to build.

FogModWrapper prints one line per warp flag in its build output (`relay:
flag 1050290512 -> <node> (...)`), with the destination map, the region and
the flags the warp sets.

## Lock

`RelayInjector.PatchEmevdFile` runs from the `OnPatchEmevd` hook on every
EMEVD file. Each event holding a warp instruction whose region belongs to a
graph connection (`RegionToFlags`, as for zone tracking) gets a wait and,
after each of its triggers, a check (here a fog gate):

```
IfEventFlag(MAIN, OFF, TargetEventFlagType.EventFlag, 1050290500)        # first line
...
IfConditionGroup(MAIN, PASS, OR_01)                                      # the gate's prompt
EndIfEventFlag(EventEndType.Restart, ON, TargetEventFlagType.EventFlag, 1050290500)
...
RotateCharacter(...)                                                     # walk through the fog wall
SetEventFlag(<zone-tracking flag>, ON)                                   # core patches
SetEventFlag(<trap flag>, ON)
WarpPlayer(...)
```

- **Wait at the top.** While the lock is ON the event is dormant: a fog gate
  shows no prompt, and an event triggered by a flag or a region runs none of
  its side effects.
- **Check after the trigger.** It covers a lock raised after the event
  passed its first line (a player already standing at the prompt). It sits
  right after the last wait on MAIN that precedes the warp (by instruction
  order, not by control flow), above everything the trigger sets off; the
  event restarts and stops on the top wait. An event with no wait above its
  warp only gets the top wait.

The check must come before the gate's animation: `RotateCharacter` with
animation 60060 walks the character through the fog wall, and FogMod warps
one second in. A check placed just before the warp restarts the event too
late: the player ends up on the far side of the gate, in the vanilla area
behind it (seen in game on the first test seed). For the same reason, a
lock raised during that second does not stop the warp.

Every skip-by-line-count instruction whose range holds an insertion point
skips one more line, so the event's branches land where they did.

Limits:

- Death and quit-outs are not EMEVD warps: the lock does not act on them.
- The lock does not touch fast travel: the travel lock refuses it, from the
  Chapel and Roundtable Hold maps only (next section), where a held player
  is meant to wait.
- The gate events wait on the lock, and a wait may miss a lock changed
  during a loading screen: seen in game on the first fast travel gate event
  (next section), not checked on the gate events (in-game check 13). Until
  then a driver changes the lock outside loading screens, or lowers and
  raises it again afterwards.
- A save made while locked stays locked when nothing drives it any more:
  no gate and, with the travel lock up too, no fast travel out of the Chapel
  or the Roundtable Hold.
- A lock raised between an event's trigger and its warp comes too late: the
  warp happens, with its zone and trap flags. The window is one second on a
  fog gate, 2 to 5 seconds on the sending gates and cutscene transitions.
  A driver that locks a player and then moves them must wait it out.
- Unlocking a fog gate brings its prompt back; an event triggered by a flag
  or a region whose trigger still holds warps by itself at the unlock.

## Fast travel gate

The game allows fast travel from a map while the event flag named by its
`MapDefaultInfoParam` row (`EnableFastTravelEventFlagId`) is ON; 0 means
always. Vanilla catacombs point it at their boss defeat flag, which is the
"cannot fast travel here" of an uncleared dungeon; FogMod zeroes every row.

`RelayInjector.ApplyFastTravelGate` points two rows at flag 1050290502: the
Chapel (10010000, m10_01_00_00) and the Roundtable Hold (11100000,
m11_10_00_00), the two maps where a held player waits. A common.emevd event
(slot 1 of `RelayEvents`) keeps that flag the opposite of the travel lock:

```
SkipIfEventFlag(1, ON, EventFlag, 1050290503)
SetEventFlag(EventFlag, 1050290502, ON)
SkipIfEventFlag(1, OFF, EventFlag, 1050290503)
SetEventFlag(EventFlag, 1050290502, OFF)
WaitFixedTimeFrames(10)
EndUnconditionally(EventEndType.Restart)
```

The event reads the travel lock every 10 frames instead of waiting on it. A
first version, which followed the lock (1050290500) before the travel lock
existed, waited (`IfEventFlag(MAIN, ON, lock)`) and missed a lock raised
during a loading screen: in game both flags read ON afterwards and the event
stayed on its wait until the lock was lowered and raised again. A seed
nobody drives never raises the travel lock, so its Chapel and Roundtable
Hold allow fast travel from the first frame.

The refusal is the game's own, with its message. Only these two maps are
gated: a player elsewhere can still fast travel, travel lock or not. A
player already on the travel confirmation popup when the gate closes still
travels (seen in game on the Chapel, when the gate still followed the lock;
accepted).

## Warp events

`RelayInjector.InjectWarpEvents` adds to common.emevd (event range
`RelayEvents`, 755866000+): slot 0 for the Chapel warp, slot 10 + n for
connection n; `RelayInjector.InjectRoundtableWarp` adds slot 2 for the
Roundtable warp (slot 1 is the fast travel gate, slot 3 the page flag
event):

```
IfEventFlag(MAIN, ON, EventFlag, <warp flag>)
SetEventFlag(EventFlag, <warp flag>, OFF)
<the SetEventFlag instructions the core patches put before the gate's warp>
WarpPlayer(<map>, <region>, 0)
WaitFixedTimeFrames(1)
EndUnconditionally(EventEndType.Restart)
```

The map, the region and the replayed flags (zone-tracking flags, boss trap
flag, the Erdtree map variant flag 300) are recorded during the lock scan,
from the first compiled warp met for the region: the run of `SetEventFlag`
right above it, from the region's first zone-tracking flag down (the ones
above are the event's own). Notes:

- The warp events ignore the lock: the driver decides who moves.
- They have no guard on the player's state (dead, in an animation, in a
  menu): the driver picks the moment.
- A shared entrance sets every zone flag of its region, as its gate does.
- An entrance with an alternate side (AlternateFlag) has two regions; the
  event warps to the first one a compiled warp was found for, in region
  order, whatever the alternate flag's state.
- A cutscene transition (`PlayCutsceneToPlayerAndWarp`) gets a plain
  `WarpPlayer` to the same region: no cutscene, and none of the story flags
  the vanilla event sets on the way. Not checked in game.
- The Chapel warp first makes the Chapel grace the respawn point
  (`SetPlayerRespawnPoint` on the grace's spawn region, as the seed does at
  game start), as a fast travel there would: with a plain warp, a player
  dying at the Chapel respawned at the grace used last. The connection
  warps leave the respawn point alone, like the fog gates: after a Chapel
  warp it stays on the Chapel until the player rests at another grace.
- The Chapel warp targets the grace's default warp entity
  (`ChapelGraceInjector.DefaultPlayerEntity`); the injector warns when the
  grace had to take another id. A seed without the Chapel grace
  (`chapel_grace = false`) gets no Chapel warp event (build warning).
- The Roundtable warp, on flag 1050290504, is
  `WarpPlayer(11, 10, 0, 0, 11100980, 0)`, with no replayed flags: player
  part 11100980 of m11_10_00_00 is the warp point of the Table of Lost Grace
  (its grace asset 11101950 minus 970, the grace layout `ChapelGraceInjector`
  follows too). Unlike the Chapel warp it sets no respawn point: a player who
  dies at the Roundtable Hold respawns at the grace they rested at last, and
  the driver raises the flag again to bring them back.

## Second flag category

Category 1050290 has no room left for the loot and token flags, so they live
in category 1050297 (saved: last four digits 7xxx, see
`docs/event-flags.md`):

| Flags | Use |
|-------|-----|
| 1050297000 to 1050297199 | Loot received flags, one per entry of `relay.loot` (200 at most) |
| 1050297900 to 1050297923 | Token: bit b of a 24-bit value in flag 1050297900 + b (`token_flag_base`, `token_bits`) |
| 1050297999 | Page flag |

The game only allocates a flag category that an EMEVD event of the seed
references, and a write to a flag of a missing category is a silent no-op.
Nothing in the seed reads or writes the loot and token flags, so
`RelayInjector.InjectPageEvent` adds a common.emevd event (slot 3 of
`RelayEvents`) whose only purpose is to touch the category:

```
SetEventFlag(EventFlag, 1050297999, ON)
EndUnconditionally(EventEndType.End)
```

Nothing reads the page flag. That the category then survives a quit-out
and a relaunch, and starts OFF on a new character, is in-game check 19.

## Boss loot

When a runner kills a boss, the game gives them its runes and its reward
lots. The build exports what each boss gives, so that the driver can give
the same to the runner's teammates.

**Which bosses.** Every node of the graph with a `defeat_flag` but the final
boss (a node of type `final_boss`, or whose flag is
`finish_boss_defeat_flag`), less a flag two of those nodes carry
(`RelayLootExporter.BossFlags`): the racing server cannot tell which of the
two arenas was cleared, so it never counts that flag as a boss kill, and the
loot has no entry for it. These are the kills the racing server counts.

**When.** In the plugin's `OnRegulation` hook (`RelayLootExporter.Build`),
from the params as the seed ships them: the hook runs on the regulation
FogMod wrote with the item randomizer's changes merged, after
`UniqueItemNeutralizer` rewrote lot slots, and the two patchers
`RegulationPhase` runs after the plugin hooks (`PlayRegionPatcher`,
`ScaduBlessingNeutralizer`) touch neither `ItemLotParam_map` nor
`GameAreaParam`. `GameAreaParam.xml` is among the paramdefs the build
copies (`FogModWrapper.csproj`): without it the param cannot be read.

**Runes.** `bonusSoul_single` of the `GameAreaParam` row at the table's
`rune_row` when it has one, else at the defeat flag. No such row: no runes.

**Items.** The table (below) lists the `ItemLotParam_map` rows a boss's
defeat awards. Each listed lot is read with the rows at the following ids up
to the first missing one, the chain the game awards, and each row is read
once even when two chains overlap. A listed lot with no row is skipped: the
item randomizer rewrites a location's rows from the first one upward, so
fewer items make a shorter chain; a boss none of whose listed lots has a row
keeps its runes only, with a warning. A row draws one of its slots by weight
(`lotItemBasePoint0N`), so a slot counts when its `lotItemId0N`,
`lotItemCategory0N` and `lotItemBasePoint0N` are all above 0: a slot of
weight 0 is never drawn. A row gives the item of its first such slot,
`lotItemNum0N` copies (at least 1); a row with several draws one of them in
game, so only the first is given (with a warning), and a row with none gives
no item. The item id is the param id with the item type in its top nibble
(`RelayBossLoot.EncodeItem`), from the slot's `lotItemCategory0N`:

| Category | Param | Id |
|----------|-------|----|
| 1 | goods (`EquipParamGoods`) | `0x40000000 \| id` |
| 2 | weapon (`EquipParamWeapon`) | `id` |
| 3 | protector (`EquipParamProtector`) | `0x10000000 \| id` |
| 4 | accessory, a talisman (`EquipParamAccessory`) | `0x20000000 \| id` |
| 5 | gem, an ash of war (`EquipParamGem`) | `0x80000000 \| id` |
| 6 | custom weapon, a weapon with an ash of war (`EquipParamCustomWeapon`) | one item: its `baseWepId` as a weapon, with its `gemId` as the item's `gem` key when above 0 |

The `gem` key of an item is the raw `EquipParamGem` row id, with no type
nibble (an ash of war that drops on its own, category 5, is an item of its own
and has no `gem`); the key is absent from every item without an ash of war,
and the weapon counts one item. A `gemId` above 0 is carried as it is, with
no check of its own. A custom weapon's upgrade level (`reinforceLv`) is not
carried. An unknown category, an item id that does not fit below the nibble
(for a custom weapon, its `baseWepId`), or a custom weapon with no
`EquipParamCustomWeapon` row is skipped. The pickup flags of an entry are
the distinct non-zero `getItemFlagId` of every row read and
`getItemFlagId0N` of every slot given: the flags the game sets when it
awards those rows, by which a driver can tell a save that already received
them.

**Flags raised at game start.** A row whose `getItemFlagId`, or whose given
slot's `getItemFlagId0N`, is a flag the seed raises at game start is left out
of the entry: neither its item nor its flag is exported
(`StartingItemInjector.FlagsUpFromStart`, see `docs/starting-items.md`). The
starting items event raises such flags along with the goods it grants: each
granted whetblade's infusion flag (65610, 65640, 65660, 65680, 65720), the
Spirit Calling Bell's flag 60110, and the Great Runes flag 182 when two
restored Great Runes or more are granted. The item randomizer places a
whetblade or the bell with that same flag as its row's `getItemFlagId`, and
`UniqueItemNeutralizer` swaps the granted item for a Rune Arc but keeps the
flag. The game raises the others itself: common event 19003130 sets a Great
Rune's held flag (171 to 176, in the order of the restored runes 191 to 196)
as soon as the player holds the rune, restored or not, so a granted restored
rune has its flag up within the first frames, and the item randomizer places
the unrestored rune (8148 to 8153) on a boss's row with that same flag. Flag
174 was read ON on a new character (in-game check 20); the five others rest
on the same event, as the seed ships it, and were not read in game. Such a
row is never awarded, since its flag is up from the start, and the flag
being up is no evidence that the game paid the boss: exported, it
would make a driver take every save for one that already received the boss,
and give its loot to no teammate. Each row left out prints an information
line (below).

**Numbering.** Entries are numbered in ascending flag order. Entry i is
received under flag 1050297000 + i and, when it pays runes, by SpEffect
755891000 + i: `RelayLootExporter.AddRuneRows` adds that `SpEffectParam` row,
cloned from the Golden Rune [1]'s row 3269 with `soul` set to the runes, so
applying it pays them once. An entry with more than 64 items or 16 pickup
flags (the limits of the racing mod's wire, `RelayBossLoot.MaxItems` and
`MaxPickupFlags`) fails the build, naming the boss; so do more than 200
bosses and a rune row id already in `SpEffectParam`.

**Warnings.** What an entry cannot carry is printed as a `relay:` line of
the build output, one per case; each of the first six names a boss whose
shared loot is incomplete:

```
relay: boss <flag> is not in the boss loot table: its runes only
relay: boss <flag>: none of its lots (<lot>, ...) has an ItemLotParam_map row: its runes only
relay: boss <flag>: no GameAreaParam row <row>, no runes
relay: boss <flag>: ItemLotParam_map[<id>] draws among <n> items, only the one of slot <s> is given
relay: boss <flag>: ItemLotParam_map[<id>] slot <s>: custom weapon <id> has no EquipParamCustomWeapon row, skipped
relay: boss <flag>: ItemLotParam_map[<id>] slot <s>: item <id> of category <c> cannot be given, skipped
relay: pickup flag <flag> is in the loot of both boss <flag> and boss <flag>: it cannot tell which of them the game paid
```

A build without `EquipParamCustomWeapon` skips each custom weapon with the
fifth warning instead of failing. The last one names a pickup flag found in
two entries (one line per entry after the first that holds it): a driver
seeing it up in a save would take both bosses as paid. It does not fail the
build.

A row left out for a flag raised at game start prints a line of its own,
information rather than a defect of the seed:

```
relay: boss <flag>: ItemLotParam_map[<id>] left out, its flag <flag> is raised at game start with a starting item, so the game never awards it
```

The hook ends with
`relay: loot of <n> boss(es) written to <path>, <m> rune SpEffect row(s)`.

### The boss to lots table

`data/plugins/relay_boss_loot.json` (loaded by `RelayBossLootTable`, which
rejects any other shape or key) is keyed by defeat flag, as a decimal string:
`{"lots": [lot, ...]}`, plus `"rune_row": row` when the runes are not on the
defeat flag's row. It has an entry for every defeat flag of
`data/clusters.json` (113); a boss whose defeat awards no lot has an empty
`lots`, so the build tells a boss known to give nothing (runes only, no
warning) from a boss the table does not know (runes only, first warning).

Which lots a boss awards is fixed game data: the item randomizer changes
what a lot holds, not which lot a boss gives.
`tools/generate_relay_boss_loot.py` writes the table: it links each defeat
flag of the clusters to the `ItemLotParam_map` lots that the item
randomizer's own slot data
(`writer/ItemRandomizerWrapper/diste/Base/itemslots_stable.txt`, the file
SpeedFog's randomizations load under the `stable` option, see
`docs/item-randomizer.md`) attributes to the boss's entity id, which is the
defeat flag for most bosses (this finds the lots of 101 of the 113). The tool
read `itemslots.txt` until 2026-12-11; with Item Randomizer v0.13 both files
give the same lots for all 660 enemy entities they name, and the table came
out unchanged. `data/plugins/relay_boss_loot_overrides.toml`
completes it by hand, keyed by defeat flag, each entry with the EMEVD chain
it follows (a defeat event sets a reward flag, and common event 1100 or 1200
awards the lot paired with it):

- `[lots]`: the lots of a boss whose reward lot names another entity or
  whose defeat flag is not its entity id (both Ancestor Spirits, Rennala,
  the Elden Beast, Radahn, the Fire Giant).
- `[extra_lots]`: lots added to those the entity id finds, for a defeat
  event that also awards another boss's reward (Morgott's sets Margit's
  reward flag, so he gives her lot 10000 too). Two bosses may share a lot
  only when a zone of one conflicts with a zone of the other
  (`zone_conflicts`), so that they never meet in a run.
- `[rune_row]`: the `GameAreaParam` row of the runes, when the defeat flag
  has none (Radahn, the Fire Giant: the entity their defeat events hand to
  `HandleBossDefeat`).
- `[no_loot]`: a boss whose defeat awards no lot, with the reason (six
  bosses; the four whose reward is a chest past the arena keep it as a
  pickup).

When a defeat flag has neither lots nor a `no_loot` entry, or its overrides
contradict each other (`no_loot` with lots, extra lots or a rune row;
`extra_lots` without lots of its own), the tool names it, leaves the table
as it was and exits 1. Run it again after a change to the clusters, to the
overrides, or to the item randomizer's data:

```bash
uv run python tools/generate_relay_boss_loot.py
cd tools && uv run pytest test_generate_relay_boss_loot.py -v
```

The test checks the checked-in table against the clusters: one entry per
defeat flag, empty exactly for the `no_loot` bosses, and no lot shared by
two bosses that can meet in a run.

### Side file and merge

FogModWrapper writes the entries to `<seed dir>/relay_loot.json`, an object
keyed by defeat flag. Before running it, the generator deletes a
`relay_loot.json` already in the seed directory (`remove_relay_loot`), left
by an earlier build of the seed that failed, so that the merge can only read
the file of this build. Once it returns, `speedfog/relay_loot.py`
(`patch_graph_relay_loot`) merges the file into `graph.json`'s `relay` block
as `loot` and deletes it, so the seed ships one description of the plugin:

```json
"loot": {
  "10000800": {
    "runes": 23000,
    "rune_speffect": 755891000,
    "received_flag": 1050297000,
    "pickup_flags": [510012, 510010],
    "items": [{"id": 1075761852, "qty": 3}, {"id": 2147503848, "qty": 1}, {"id": 4070000, "qty": 1, "gem": 10300}, ...]
  }
}
```

`rune_speffect` is `null` for a boss that pays no runes. The merge fails the
generation when the file is missing, unreadable or no JSON object, when a
`received_flag` is outside 1050297000 to 1050297199, when `graph.json`
cannot be read or has no `relay` block, when the file's keys are not the
boss flags of `graph.json` by the rule of "Which bosses" above (the error
names the flags missing and those in excess), or when a file cannot be
written or deleted. With `--no-build` nothing is built or merged, and the
block has no `loot`.

## Boss music

The seed plays the theme of any boss of the graph, and its later movements,
while a driver keeps flags raised, wherever the player stands: a driver can
let a player hear the fight another player is in. The build reads each
boss's music from the seed's compiled events, adds the events that play it
to common.emevd and publishes its flags in `graph.json` (`relay.music`).

**Which bosses.** Every node of the graph with a `defeat_flag`, the final
boss included, each flag once (`RelayMusicScanner.BossFlags`). Unlike the
loot, a flag two nodes carry keeps its entry.

**Reading.** `RelayMusicScanner.Scan` runs from the `OnPatchEmevd` hook on
the EMEVD files of the mod's event directory, every map file then
common.emevd, before the lock patch. The scan sees the EMEVD files of the
mod's event directory, that is the maps FogMod wrote, not every map of the
game: a boss whose map is not among them gets the "no boss music found"
warning. None of today's bosses is in that case.
The scan reads every event of a file, not only event 0 (a map starts its boss
music in event 0 or in event 50). A boss's music is an instance of one of
the three standard boss music events, common events 9005822, 9005823 and
9005824, started by an `InitializeCommonEvent` (2000[6]) whose arguments
give:

| Argument | Read as |
|----------|---------|
| 0 | The key flag: the instance belongs to the boss whose `defeat_flag` it is |
| 1 | The music id; an instance whose id is 0 is not read |
| 5 | The first heat-up flag, the game's flag of the fight's second movement (0: none) |
| 6 | 9005823 and 9005824 only: the second heat-up flag, of the third movement (0: none; read only with a first) |

Any other event is not read. When a file starts several instances for one
key, the last one in the file's event order gives the id and the heat-up
flags. When two files give one key different instances, the file scanned
last gives them and the build warns, naming the boss.

**The plugin's table.** Two bosses are not found that way, and
`RelayMusicScanner` describes them by their defeat flag. The build checks
each against the compiled events when the boss is in the graph, and fails
when the check does not hold, so that a change of the game or of the
generator that moves their music is noticed:

| Boss | Entry | Checked in the compiled events |
|------|-------|--------------------------------|
| Malenia (15000800) | Her standard instance, keyed on 15002800 instead of her defeat flag | That instance exists |
| Midra (28000800) | Music id 505000, heat-up flags 28002802 and 28002823, heat-only | In a single file (the game's is `m28_00_00_00`): map event 28002830 is started (`InitializeEvent`, 2000[0]) with 28000800 and 505000 as its first two arguments and 28002802 (the first heat-up flag) as its sixth, and it sets the boss music (2010[10]) with states 1 and 2, never with state 0, and has a condition (3[0]) on flag 28002823 |

```
relay: Malenia's music instance (15002800) is not in the built events
relay: Midra's music event (28000800) no longer reads as the plugin's table says
```

**Warnings.** A boss with no music found gets no entry. Neither this nor a
disagreement between two files fails the build:

```
Warning: relay: no boss music found for <flag>
Warning: relay: boss music of <flag> differs between two maps
```

**Themes.** A theme is one distinct music id. The themes are numbered k = 0,
1, ... in ascending music id, and theme k is driven by its music flag
1050292000 + k: bosses of one music id share their theme and its flag. The
music flags hold 200 themes; more fail the build (`relay: <n> boss themes,
the music flags hold 200`). A theme gets its heat 1 event when one of its
bosses has a first heat-up flag, its heat 2 event when one has a second.

A theme is heat-only when one of its bosses is (Midra): its events never
issue state 0, so it plays from state 1, at the first heat up, and the music
flag alone plays nothing. Midra's own event never issues state 0 of his
theme either, only states 1 and 2.

**Flags.** Category 1050292 is temporary (last four digits 2xxx, see
`docs/event-flags.md`): its flags fall at every area reload and at a rest,
so a raised flag never outlives a load or a quit-out.

| Flags | Use |
|-------|-----|
| 1050292000 to 1050292199 | Music flag of theme k, 1050292000 + k |
| 1050292900 | Heat flag 1: raised with a music flag, the theme's second movement |
| 1050292901 | Heat flag 2: raised with a music flag, the theme's third movement |
| 1050292999 | Page flag |

**Events.** `RelayInjector.InjectMusicEvents` adds to common.emevd, in the
event range `RelayMusicEvents` (755868000+), the page event at slot 0 and,
for theme k, its music event at slot 1 + 3k, its heat 1 event at slot 2 + 3k
and its heat 2 event at slot 3 + 3k. A seed with no theme gets none of them,
page event included. Below, `M` is the theme's music flag and `ID` its music
id.

The page event touches the category so that the game allocates it, as in
"Second flag category" above:

```
SetEventFlag(EventFlag, 1050292999, ON)
EndUnconditionally(EventEndType.End)
```

The music event starts the theme while `M` is up and stops it when `M`
falls; a heat-only theme leaves out the start, `SetBossBgm(ID, 0)`:

```
IfEventFlag(MAIN, ON, EventFlag, M)
SetBossBgm(ID, 0)
IfEventFlag(MAIN, OFF, EventFlag, M)
SetBossBgm(ID, -1)
WaitFixedTimeFrames(1)
EndUnconditionally(EventEndType.Restart)
```

The heat 1 event plays the second movement while `M` and heat flag 1 are both
up; when either falls, it goes back to the first movement if `M` is still
up. For a heat-only theme the skip and the start that follow the second
condition group are one stop instead, `SetBossBgm(ID, -1)`:

```
IfEventFlag(AND_01, ON, EventFlag, M)
IfEventFlag(AND_01, ON, EventFlag, 1050292900)
IfConditionGroup(MAIN, PASS, AND_01)
WaitFixedTimeFrames(1)
SetBossBgm(ID, 1)
IfEventFlag(OR_01, OFF, EventFlag, M)
IfEventFlag(OR_01, OFF, EventFlag, 1050292900)
IfConditionGroup(MAIN, PASS, OR_01)
SkipIfEventFlag(1, OFF, EventFlag, M)
SetBossBgm(ID, 0)
WaitFixedTimeFrames(1)
EndUnconditionally(EventEndType.Restart)
```

The heat 2 event plays the third movement while `M` and heat flag 2 are both
up, and does nothing when either falls: heat flag 2 lowered alone leaves the
third movement playing until heat flag 1 or the music flag falls.

```
IfEventFlag(AND_01, ON, EventFlag, M)
IfEventFlag(AND_01, ON, EventFlag, 1050292901)
IfConditionGroup(MAIN, PASS, AND_01)
WaitFixedTimeFrames(2)
SetBossBgm(ID, 2)
IfEventFlag(OR_01, OFF, EventFlag, M)
IfEventFlag(OR_01, OFF, EventFlag, 1050292901)
IfConditionGroup(MAIN, PASS, OR_01)
WaitFixedTimeFrames(1)
EndUnconditionally(EventEndType.Restart)
```

The heat events wait one and two frames before they act, so flags raised on
one frame, in any order, play the movement of the highest heat flag raised.
`SetBossBgm` is instruction 2010[10] (`Set Boss BGM`); its stop, state -1,
brings back the music that was playing (the Roundtable Hold's, in game). The
plugin never writes state -2, which leaves no music at all.

These shapes were checked in game on 2026-12-02, in hand-built events on
flags of this category: the music flag plays the theme and, lowered with the
heat flags still up, stops it; heat flag 1 plays the second movement and,
lowered alone, the first again; heat flag 2 plays the third; heat flags
raised before the music flag give the movement of the highest; a quit-out,
or a rest at the Table of Lost Grace, stops the theme and clears the flags.
On Midra's heat-only theme, the music flag alone changes nothing, heat flag
1 plays the boss's first part and heat flag 2 its second, and with heat flag
2 lowered, lowering heat flag 1 stops the theme.

**Side file and merge.** In its `OnCommonEmevd` hook, after its other events,
the plugin builds the table (`RelayMusicScanner.Build`), adds the events,
writes the table to `<seed dir>/relay_music.json` (`RelayMusicExporter.Write`)
and prints `relay: music for <n> bosses, <m> themes`. As for the loot, the
generator deletes a `relay_music.json` already in the seed directory before
running FogModWrapper (`remove_relay_music`), so that the merge only reads
the file of this build. Once it returns, after the loot,
`speedfog/relay_music.py` (`patch_graph_relay_music`) merges the file into
`graph.json`'s `relay` block as `music` and deletes it:

```json
"music": {
  "heat_flags": [1050292900, 1050292901],
  "bosses": {
    "10000800":   { "flag": 1050292000, "heat_up_flags": [10002802] },
    "34130800":   { "flag": 1050292001, "heat_up_flags": [] },
    "2050480800": { "flag": 1050292002, "heat_up_flags": [2050482802, 2050482803] }
  }
}
```

`bosses` is keyed by defeat flag, as a decimal string, in ascending flag
order. `flag` is the music flag of the boss's theme; `heat_up_flags` are the
game's flags of its second and third movements, none, one or two and never
0, which a driver reads to follow the fight; `heat_flags` are the two heat
flags, in order. The merge fails the generation when the file is missing,
unreadable or no JSON object, when `heat_flags` is not those two flags, when
`bosses` is no object, one of its keys is not the `defeat_flag` of a node of
`graph.json`, a `flag` is outside 1050292000 to 1050292199 or a
`heat_up_flags` is not a list of at most two flags above 0, when
`graph.json` cannot be read or has no `relay` block, or when a file cannot
be written or deleted. A boss of the graph without an entry is accepted.
With `--no-build` nothing is built or merged, and the block has no `music`.

## In-game checks

On a test seed, without the racing mod: Cheat Engine with The Grand Archives
table, `Event Flags > Event Flags by ID` (re-type the ID after an action, its
`State` is a snapshot).

Checks 9 to 13 predate the travel lock: the fast travel gate then followed
the lock (1050290500) and covered the Chapel map only, so they raise the
lock, and what they record is that gate's behaviour on the Chapel. On a
current seed the gate follows the travel lock (1050290503) on the Chapel and
the Roundtable Hold: checks 16 and 17 cover it.

1. **Baseline.** Lock OFF: take a fog gate from the Chapel, it works as usual.
2. **Lock.** At the Chapel, set 1050290500 ON and walk to a fog gate: no
   prompt. Set it OFF: the prompt comes back and the gate works.
3. **Late lock.** Stand at a gate with its prompt shown, set the lock ON,
   then use the gate: nothing happens (no animation, no warp) and the prompt
   is gone afterwards. Set it OFF: the gate works at the next use, not by
   itself.
4. **Lock across a reload.** Lock ON, quit to the title screen, load: still
   locked.
5. **Connection warp.** From the Chapel, raise a warp flag from the build output
   (pick a non-boss node first): the player lands at that node's entrance,
   the flag reads OFF afterwards.
6. **Boss arena warp.** Raise the warp flag of a boss arena with a trap flag
   (its line lists a second flag after the zone flag, e.g. `sets 1050294002, 21000851`): the player lands in the arena and its exits
   are locked until the boss dies.
7. **Warp while locked.** Lock ON, raise a warp flag: the warp still happens;
   the fog gates of the destination show no prompt.
8. **Chapel warp.** From anywhere, raise 1050290501: back at the Chapel grace.
9. **Fast travel, unlocked.** At the Chapel with the lock OFF: fast travel
   from the map and from the Chapel grace both work (flag 1050290502 reads
   ON).
10. **Fast travel, locked.** Lock ON at the Chapel: the map refuses fast
    travel, from the map screen and from the grace. Lock OFF: it works again
    without reloading.
11. **Fast travel, locked, after a reload.** Lock ON, quit to the title
    screen, load: still refused.
12. **Fast travel, map already open.** Open the map with the lock OFF,
    raise the lock, then pick a grace: refused, unless the confirmation
    popup was already up.
13. **Fast travel, lock raised during a load.** Raise the Chapel warp flag
    from another zone and set the lock ON during the loading screen: at the
    Chapel, fast travel is refused (flag 1050290502 reads OFF). Try it from
    two spots of the Chapel. Also note whether the Chapel fog gate shows its
    prompt.
14. **Death at the Chapel.** Rest at a grace in another zone, raise the
    Chapel warp flag, die at the Chapel: the respawn is at the Chapel grace.
    Same after a quit to the title screen and a reload.
15. **Warp from a menu or a grace.** Raise a warp flag while sitting at a
    grace, and while a menu is open: note what happens (warp at once, on
    leaving, or never).

Done on 2026-11-25, on the zip of a relay seed (graph.json 4.16), without the racing
mod:

16. **Travel lock on both maps.** Travel lock (1050290503) ON, lock OFF, at
    the Chapel: fast travel is refused from the map screen and from the
    Chapel grace (flag 1050290502 reads OFF). Same at the Roundtable Hold,
    from the map and from the Table of Lost Grace. Travel lock OFF: both
    maps allow fast travel again without reloading (1050290502 reads ON).
17. **Lock alone.** Lock (1050290500) ON, travel lock OFF, at the Chapel:
    the fog gate shows no prompt, and fast travel works from the Chapel and
    from the Roundtable Hold. Raise the travel lock as well: both maps
    refuse fast travel, the gate still shows no prompt.
18. **Roundtable warp.** From another zone, raise 1050290504: the player
    lands at the Roundtable Hold by the Table of Lost Grace, and the flag
    reads OFF afterwards. Rest at a grace elsewhere, raise the flag, die at
    the Roundtable Hold: the respawn is at that other grace. Raise the flag
    while sitting at a grace, and while a menu is open: note what happens
    (warp at once, on leaving, or never).
19. **Second flag category.** On a new character of the seed, flag
    1050297999 reads ON. Set a loot flag (1050297000) and a token flag
    (1050297900) ON, quit to the title screen and load: both still ON. Close
    the game, relaunch it and load: both still ON. Start another new
    character: both read OFF.

Results of 16 to 19: the travel lock refuses fast travel on both maps (the
map screen, the Table of Lost Grace and the Chapel grace) and 1050290502
follows it; the lock alone leaves the fog gate without a prompt while fast
travel works; the Roundtable warp lands by the Table of Lost Grace and the
flag reads OFF afterwards, a death at the Roundtable Hold respawned at the
Chapel grace, and a warp raised while sitting at a grace or with a menu open
was reported working (when it fires, at once or on leaving, was not
recorded); the second flag category behaves as described (1050297923, a
token flag, kept as well). A connection warp (1050290510) raised at the
Roundtable Hold also landed in the arena of layer 1.

Done on 2026-12-01:

20. **Great Rune held flag.** On a new character of a seed that grants the
    restored Great Runes (`great_runes = true`), read a held flag (171 to
    176) before picking anything up: it reads ON. The boss loot export
    leaves out the rows carrying these flags on that ground ("Flags raised
    at game start").

Result of 20: flag 174 read ON on a new character. Flags 171 to 173, 175 and
176 were not read; the seed, and whether the racing mod ran, were not
recorded.

Done on 2026-12-02, on hand-built test packs (a seed plus throwaway events in
common.emevd, flags raised by hand), without the racing mod:

21. **Boss theme at the Roundtable Hold.** `SetBossBgm(id, 0)` run at the
    Roundtable Hold stops the Roundtable loop and plays the boss theme; a
    second start without a stop replaces the first theme. State -1 stops the
    theme and gives the loop back; state -2 leaves no music at all, so the
    plugin never writes it.
22. **Movements.** State 1 after a start plays the phase 2 variation; a start
    of a theme in its heat up plays phase 1 again. With the music flag up, a
    first heat flag gives phase 2 and lowering it gives phase 1 again; a
    second heat flag on top (a theme that has a third movement) gives the
    third movement; lowering the second alone changes nothing, then lowering
    the first gives phase 1. The heat flags raised before the music flag
    give the movement of the highest one. The music flag lowered with heat
    flags still up stops the theme, brings the loop back and starts nothing
    again.
23. **Any theme plays there.** The themes of other maps and of the DLC
    (Margit, a catacombs boss, Radahn, Elden Beast, Rellana, Radahn Consort)
    all play at the Roundtable Hold: the music does not depend on the loaded
    map. A level music row given to `SetBossBgm` does nothing.
24. **Midra.** His theme (505000), state 0, plays the mini Midra music. In
    one-shot commands from the Roundtable loop, state 1 plays the boss's
    first part; state 0 plays the music of the first phase (the ordinary
    enemy), and state 1 after that state 0 changes nothing; state 2 after
    state 1 plays the second part. Hence the heat-only shape: the music flag
    alone changes nothing; heat flag 1 gives the boss's first part, then heat
    flag 2 its second; lowering heat flag 2 then heat flag 1 changes
    nothing, then the loop comes back.
25. **Temporary flags.** A theme does not survive a loading screen. Flags
    raised then a quit-out: the loop plays after the load and the flags read
    OFF. The music flag up, then a rest at the Table of Lost Grace: the loop
    replaces the theme and the flag reads OFF, so a rest clears temporary
    flags with no loading screen.

Open, on a generated seed (the one of a relay_test build with graph.json
4.20):

26. **Boss music on the seed.** At the Roundtable Hold, pick in
    `relay.music.bosses` of graph.json a boss whose `heat_up_flags` is not
    empty. Raise its `flag` (1050292000 and up): its theme plays and
    replaces the loop (except for Midra, 28000800, whose flag alone plays
    nothing). Raise heat flag 1050292900 with it: the second movement
    plays. Raise 1050292901: nothing changes, unless the theme has a boss
    with two `heat_up_flags` (the Scadutree Avatar, Midra), where it gives
    the third movement. Lower the music flag: the loop comes back.
