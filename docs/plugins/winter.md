# Winter Plugin

Turns the ground, walls, roofs, grass, bushes, ivy and leaves of the whole
game (base game and Shadow of the Erdtree) white, for a seasonal window.
Opt-in via config:

```toml
[plugin.winter]
enabled = true
```

The look is a static mod built once at bootstrap (`data/mods/speedfog-winter/`)
and copied into the seed by `speedfog/packaging.py`. The one parameter,
`gifts`, adds a gameplay layer built per seed by FogModWrapper (see "Gifts").
Design: [the winter plugin
spec](../superpowers/specs/2026-11-10-winter-plugin-design.md). Research
base (levers, pitfalls, coverage numbers): [winter-rendering.md](../winter-rendering.md).

## What it does

- Rewrites the game's two material binders so that about 7000 materials use
  the vanilla snow shaders: upward-facing surfaces (floors, roofs, stair
  treads, pebbles) turn white, walls stay bare. Terrain materials without a
  snow shader have their albedo layers pointed at the vanilla snow ground.
  The `_Skin` and `_Skin_PaintDecal` variants of ruled shaders (animated
  objects: lifts, levers and other mechanisms) convert like their base
  shader wherever static meshes alone draw them, the Farum Azula lifts
  `AEG247_004/005` among them (and `AEG247_002/045`, which share their
  matbins); the matbins a skinned mesh draws
  stay vanilla. No new texture is needed for this part.
- Ships 282 frosted texture packs (141 stems, each with its `_l` twin):
  leaf clumps, ivy, vines, leaf litter, grass atlases of the DLC and the
  SpeedTree shrubs turn white while keeping their cut-out shape, and the
  catacomb and Shadow Keep elevators and levers (`AEG027_016/002`,
  `AEG427_002/023`) get a frosted look: the cabins' `_Skin_PaintDecal`
  matbins are drawn by skinned meshes, which no snow shader can draw (the
  levers' matbins, `m39_12_901` and `m21_00_428`, are static and also take
  snow on top of the frost since the `_Skin_PaintDecal` rules). The
  base-game wooden elevator cabins (`AEG027_001` and its siblings, Limgrave
  Tunnels for example) get the same treatment for the same reason: their
  `M[AMSN]` matbins have a twin but stay vanilla in the conversion because
  the cabin meshes are skinned, so their shared texture `AET003_501` is
  frosted (it also sits under the snow layer of the converted Academy
  pieces, as intended). The
  Shadow Keep textures get the heavy frost (`heavy_tpfs`): with the normal
  one, their dark planks read as pale wood under the shaft's warm, dim light
  (checked in game 2026-11-12, after a flat magenta albedo proved the pack
  is loaded for that DLC asset); the catacomb ones read fine with the normal
  frost and keep it. The storehouse's wood joins them (the staircase
  `AEG420_117` and about 80 other static assets and map pieces of `m21_01`
  draw three `M[AMSN_V][Ov_N]_Skin` matbins, `m21_00_034/035/317`): one
  skinned mechanism, `AEG427_003`, draws them too, so the conversion leaves
  them vanilla and their textures are frosted. So does the Roundtable Hold
  wooden floor, heavy frost as well (dark planks under candlelight): its
  matbin `m11_00_761` is drawn by five Roundtable Hold assets
  (`AEG221_250/251/252/254/415`) and seven other static Leyndell assets,
  and by 211 vertices of one skinned Leyndell mechanism, `AEG227_090`, so
  the conversion leaves it vanilla and its texture `AET220_122` is frosted.
  The other materials of these assets are converted (the carpet
  `m11_00_565` among them), except `m11_00_760`, which draws the stairs
  (`AEG221_415`, the steps of `AEG221_250`): a skinned exclusion through
  `AEG227_052/090` (128 097 vertices of the latter), so its atlas
  `AET220_764` is heavy-frosted as well. The stairs use its plank area
  only, but the whole atlas is frosted: every face drawn with it turns near
  white, the carved ornaments, panels and banner strip included, on the 73
  static binders that draw `m11_00_760` (16 of its assets are placed in the
  Roundtable Hold itself, its ten map pieces belong to `m11_00`, `m11_05`
  and `m11_70`) and on the two skinned mechanisms. Castle Morne's skinned wooden structure `AEG030_858`
  (`m60_43_31`, 155 bones, 95 m tall; matbin `m60_fort_239`) has its atlas
  `AET030_092` frosted too, with the normal frost (outdoors in daylight).
- Replaces Torrent with the Frozen Reindeer mount: three authored binders
  (`chr/c8002.chrbnd.dcx`, `chr/c8002_h.texbnd.dcx`, `chr/c8000.anibnd.dcx`)
  shipped verbatim from the overlay folder `data/mods-src/speedfog-winter/`
  (see "How it is built"). Since game 1.17 the default Torrent body is
  `c8002` (RideParam 80020; `c8000` only holds the skeleton and the
  animations), so the skin shows for everyone, without an event flag or the
  Tarnished Pack. A pack owner who picks a regalia at a grace gets that
  regalia's body instead; every body plays the shared `c8000` animation set,
  so the frost particle events below ride along on a regalia (inferred from
  the params, not checked in game). The skin is a 1.17.2 port, made for
  SpeedFog, of the Frozen Reindeer Mount (Nexus mod 2691, the Dark Souls II
  reindeer): the reindeer meshes are added to the vanilla `c8002` FLVER, and
  the `c8000` animation set is re-exported with frost particle events
  (InvokeFFX) on 51 animations and a replaced double-jump burst.
- Renames boss healthbars, the felled, death and grace banners, the Golden
  Seed and the Sacred Tear in the Christmas, New Year and winter register,
  and gives those two goods winter icons (see "Text theme").
- Does not make it snow. Snowfall comes from the weather plugin (below).

Not covered: trees (SpeedTree trunks and canopies outside the shrub atlases),
decorative shaders (flags, wax, crystals, magma, water, decals) and the
remaining foliage families listed under "Deferred". Skinned meshes keep their
vanilla look (see "How it is built"); the three ruled `_Skin` shader variants
and the eight ruled `_Skin_PaintDecal` ones convert only where static meshes
alone draw them, the other `_Skin` variants have no rule.

## Config

`[plugin.winter] enabled = true` is the whole look. Python passes the table
through to `graph.json` like any plugin (see [README.md](README.md)); the
consumers are `packaging.py`, which copies the winter folder into the seed
and registers it in the ModEngine 2 config, and `WinterPlugin` in
FogModWrapper (text theme and its two icons, gifts). Mod order, first wins:
`speedfog`, `speedfog-icons`, `speedfog-winter`, `fogmod`, `itemrando`.
No other mod ships `material/` or `asset/aet/`, so the position does not
change what renders; it is fixed for determinism.

**Weather companion.** For snowfall, enable the weather plugin next to it:

```toml
[plugin.weather]
enabled = true
weather = "snow"
freeze_time = false
```

`freeze_time = false` keeps the run's 23:45 start and a running clock (see
[weather.md](weather.md)). The winter plugin never reads or sets the weather;
the two are independent, so a seed may have the white ground under a
cloudless sky (the Sunbathing pools do exactly that) or snow without the
white ground.

If `[plugin.winter]` is enabled and `data/mods/speedfog-winter/` is missing
or incomplete (either material binder absent, or no file under
`asset/aet/`), `package_seed` raises `PackagingError` naming what is missing
and "run tools/bootstrap.py (without --no-winter)", before copying anything.
This differs from the Halloween overlay, which is silently omitted: a winter
seed without its files, or with part of them, is a broken seed.

`gifts` (default `false`) adds the gift layer when `true`. It must be a
boolean and requires `enabled = true`: Python refuses the config otherwise,
and the C# plugin rejects any other key in the table.

## Text theme

`data/plugins/winter.toml` is a text theme (`TextThemeName = "winter"`),
applied by `TextTheme` like the summer and Halloween ones: mechanism, schema
and French conventions in [summer-theme.md](summer-theme.md). It is on with
`enabled = true` alone, gifts or not.

Register: kitsch Christmas, New Year and winter, same tone as Halloween's.
The racing window runs from December 1 to January 31, so some entries are
New Year (the New Year Dancing Lion, Midra's Frenzied Shopping for the
January sales) or plain winter (Snowscourge Radahn, the Slush Knight).
Same boss roster as the Halloween catalogue, minus Devonia (no pun landed);
the Aging Untouchable is the Ghost of Christmas Yet to Come.

Banners: the felled family reads WRAPPED / EMBALLÉ (FROZEN would read like
the Frostbite status), YOU DIED reads YOU FROZE / MORT DE FROID, and LOST
GRACE DISCOVERED reads WARM FIRESIDE DISCOVERED / COIN DU FEU DÉCOUVERT.
Theme entries avoid the names of the gift kinds (`[[gift]]` in
`winter_gifts.toml`), except Mohg's French "vin chaud" (the Mulled Wine
gift), kept on purpose.

Items: the same two goods as Halloween's, each renamed with its own icon,
drawn by the artist (2026-11-29):

| Goods (row) | Name (en / fr) | Icon id | Art |
|-------------|----------------|---------|-----|
| Golden Seed (10010) | Snowman Seed / Graine de bonhomme de neige | 60416 | `winter_icon_snowman_seed.png`, a snowball with a snowman's face |
| Sacred Tear (10020) | Sparkling Tear / Larme de champagne | 60417 | `winter_icon_sparkling_tear.png`, a flute of champagne |

The captions parody the vanilla ones and keep their function lines word for
word, in both languages. `WinterPlugin.OnRegulation` repoints the two
`EquipParamGoods.iconId` through `ThemeIconRedirect`, the mechanism the
Halloween icons use ([halloween-icons.md](halloween-icons.md)), whatever
`gifts` says; the PNGs join the shared icons overlay, which therefore ships
whenever `[plugin.winter]` is enabled, and `stale_icon_overlay` refuses a
winter seed whose overlay lacks them (`WINTER_THEME_ICONS` in
`speedfog/packaging.py`, the Python copy of the two ids and PNG names).

Owed in game (2026-11-29): the two names and captions, and the icons in the
inventory list, the quick slots, the detail panel and the pickup popup, as
well as the gift's new drawing. Repointing the iconId of a vanilla goods is
only checked so far through the race item goods
([halloween-icons.md](halloween-icons.md), "EXPERIMENT STATUS").

With `[plugin.halloween]` on as well, winter runs after halloween
(`PluginRegistry` order), so its text wins on every collision: all the boss
names, the seven banners and the two item renames, and its icons win too
(`OnRegulation` in the same order). Only Demonia survives, and `ModDirPhase`
logs its "multiple text themes" warning. The racing `_base.toml` carries
`[plugin.winter]` during the season, so a Halloween pool generated then gets
that mix.

## Gifts

Opt-in with `[plugin.winter] enabled = true, gifts = true`. A seed without
`gifts` gets no row, event, text, icon or graph.json block from this section.

### The racer's experience

Every forward fog gate leads to an entrance, and each entrance has one
wrapped gift drawn at generation. On arrival (after the loading screen) the
player receives a Gift item (a goods, usable from the quick slots) with the
pickup dialog, on every gift. Every gift is the same goods, so the inventory
holds a single Gift entry whatever is inside. Using it opens it: a blinking
message names the gift and what it does, and the effect applies until the
next fog gate. A gift left unopened is lost at the next fog gate. Effects
are bonuses, maluses or neutral (Coal), bonuses more than twice as likely
as maluses; a seed shows no hint of what is behind a gate, except at both ends
of the run. The gifts behind the start's exits (the Chapel's gate and the
Roundtable Hold's) are always bonuses: the first gift a racer opens shows
that opening the next ones can pay off. The final boss entrance's gift is
always a combat bonus (neither Candy Cane nor Gold Coins: no rune is left
to spend past that fog), so the last gift helps the final fight instead of
spoiling it. A relay runner who starts from an entrance further in gets
that entrance's gift, a bonus or not. Gold Coins only come up at the
entrance of a boss cluster (`boss_arena`, `major_boss`), where the boss's
runes make it pay; in a dungeon it is of no use. Two connections
merging on one entrance gate give one gift, whichever way the racer comes
in.

A gift is delivered once per entrance. Walking back through the fog and in
again, or dying before resting at a grace of the new zone and walking back
in, gives nothing and keeps the current effect: a malus cannot be shed and
Candy Cane cannot be farmed. Accepted residual: a racer who backtracks to
another branch and comes back into an already visited zone keeps the gift
state of the last new zone (say A to B, back to A, A to C, back to A, A to B
again: the racer is in B with C's gift).

The 12 gifts (`data/plugins/winter_gifts.toml`; bonuses weigh 15, maluses
and Coal 10; Clusters: the entered clusters where the gift can be drawn, all
when blank):

| Key | Kind | Duration | Clusters | Effect |
|---|---|---|---|---|
| `reindeer_breath` | bonus | zone | | stamina recovery speed 1000 |
| `warm_wool` | bonus | zone | | all damage cut rates 0.6 (-40% damage taken) |
| `mulled_wine` | bonus | zone | | health regeneration, `changeHpPoint = -3` per second (negative heals) |
| `gold_coins` | bonus | zone | `boss_arena`, `major_boss` | runes gained x2 |
| `seven_league_boots` | bonus | zone | | max equip load x2 |
| `shepherds_star` | bonus | zone | | attack power x1.4 (all five types) |
| `candy_cane` | bonus | instant | all but `final_boss` | 10000 runes |
| `christmas_night` | malus | zone | | darkness (gparam override, no effect row) |
| `hangover` | malus | zone | | max HP x0.6 |
| `frost` | malus | zone | | max stamina x0.5, stamina recovery speed -10 |
| `firecracker` | malus | instant | | copy of 511078, the physick effect of the second Ruptured Crystal Tear (goods 11017), one-tear size: its vanilla chain 511079, 511080, 511081 fires bullet 11101600 about 2.9 s later from dummy poly 220, a 2 m explosion of 800 holy attack power (before the enemies' absorption) and 300 flat HP off the racer (511085, 511086: not reduced by damage negation, can kill a racer below 300 HP). Not the first tear's 511070: it also carries a cycle branch (511071 to 511077) to the two-tear explosion, 4 m, 1750 holy, 700 HP |
| `coal` | neutral | instant | | nothing |

The resulting odds of a random draw: 68% bonus, 26% malus, 6% neutral at a
boss cluster; 64%, 29%, 7% at a dungeon (no Gold Coins). The final boss
draws among the five combat bonuses. Big Sweater (max equip load x0.35, effect
1451008) was removed on 2026-11-29 as too punishing.

### Mechanism

1. Python draws one gift per distinct entrance (`speedfog/winter_gifts.py`,
   `random.Random(f"{seed}-winter-gifts")`, weighted by the catalogue) and
   writes `winter_gifts: {"<connection flag id>": "<gift key>"}` to
   graph.json 4.17. The connections of a shared entrance carry the same key.
   Each entrance draws among the gifts whose `clusters` hold the effective
   type of the cluster it enters (`graph_export.effective_type`: the end
   node is `final_boss`, whatever its cluster's own type). An entrance
   reached from the start cluster (any of its zones, the Roundtable Hold
   included) or into the final boss keeps the `FORCED_GIFT_KIND` (bonus)
   gifts only, by their weights; each entrance uses one random number
   either way, so the rule does not move the other draws. An entrance whose
   pool is empty (no gift allowed in its cluster type, or no bonus for a
   forced draw) fails the generation.
2. `WinterGiftsPlan` maps each entrance region to its gift and appends one
   arrival flag per region to `RegionToFlags`, so `ZoneTrackingInjector`
   sets it before the warp like a zone flag. Only connection flags
   (`event_map` keys) count: other plugins append mirror flags there first
   (Halloween jumpscares). An entrance with an alternate side (AlternateFlag)
   sits in two regions: each gets its own arrival with the same gift.
3. One arrival event per region (common.emevd) reads its arrival flag every
   10 frames (`ARRIVAL_POLL_FRAMES`) instead of waiting on it: a common.emevd
   wait misses a flag changed during a loading screen (seen in game by the
   relay, see `RelayInjector.InjectFastTravelEvent`), and zone tracking sets
   the flag in the frame of the warp. When the flag is ON and the region's
   delivered flag is already ON (a re-entry), it clears the arrival flag and
   restarts without touching anything else. Otherwise it waits 2 s, then
   engine flag 2200 OFF (the world clock runs again after the load) or 15 s
   (`ARRIVAL_LOAD_TIMEOUT_SECONDS`), whichever comes first, then for the
   gift marker to be off: every kind shares it, so a gift opened right
   before the arrival (its marker on for up to 1 s) would otherwise open the
   new gift as soon as its wrapped flag rises, and the wait lets the opened
   gift's own use event fire first. If the darkness gift's active flag is ON
   it deactivates the gparam override. It then
   clears every active and wrapped flag, then the zone effects
   (`ClearSpEffect`, after their flags so their loops cannot put them back),
   takes back the gift goods, raises
   the drawn kind's wrapped flag, awards the gift through its item lot
   (`AwardItemLot(1450900)`), raises its delivered flag, clears its arrival
   flag and restarts. The two flags change last, so a quit-out in the middle
   of the sequence replays it on the next load. The item lot is what shows
   the pickup dialog: `DirectlyGivePlayerItem`, used by the first build,
   gives silently (seen in game).
4. Every kind shares one goods (1450900) and its marker SpEffect (1450950,
   applied by the goods on use, `effectEndurance 1`, not saved); the wrapped
   flag tells which kind the held goods holds. One use event per gift kind
   waits its wrapped flag ON and the marker, both in one condition group
   (`AND_01`): waiting one after the other would let a kind whose gift was
   lost unopened fire on a later gift's use. It clears its wrapped flag;
   zone kinds then raise their active flag, timed and instant kinds apply
   their effect once. It shows the reveal (`DisplayBlinkingMessage`,
   message id `1450900 + k`), waits the marker off, and restarts. The first
   build had one goods per kind: the inventory grew an entry per kind ever
   received, each left at 0 once opened or taken back (seen in game), the
   lesson the race items had learned with their quick slots.
5. One loop per zone kind with an effect: while its active flag is on, it
   checks every 1 s that the player holds the effect and applies it when
   missing (`SkipIfCharacterHasSpEffect`; a load removed it, the rows are not
   saved, or a death). The effect rows are permanent (`effectEndurance -1`):
   the next arrival clears them, and the loop clears its effect too when it
   finds the flag down after its wait (any other path that drops the flag). The first build re-applied a 2 s effect every
   second, and the max HP and stamina bars of Hangover and Frost flickered
   (seen in game): either a re-application resets the effect or it lapsed
   between two passes; the race items, applied once, never flickered. The darkness
   loop calls `ActivateGparamOverride(0, 0)` every 2 s while its flag is on
   and one Deactivate when it drops.

The gparam reset in the arrival event is conditional on purpose: an
unconditional reset would cancel the vanilla overrides of evergaols, the
Roundtable Hold, the Specimen Storehouse and Enir-Ilim.

### Catalogue format (`data/plugins/winter_gifts.toml`)

Read by both sides (Python `load_winter_gifts_catalog`, C#
`WinterGiftsCatalog`), strict on unknown keys.

- `[icon]`: `id` (60415) and `png` (`winter_icon_gift.png`).
- `[goods]`: `id` (1450900), `name`, `info`, `caption` and their `fr_*`
  twins. The texts of the one gift goods: the reveal names the gift.
- `[[gift]]`: `key`, `name`, `fr_name`, `kind` (`bonus`, `malus`,
  `neutral`), `weight`, `duration` (`"zone"`, `"instant"` or a number of
  seconds), `reveal` and `fr_reveal` (the blinking message), and either
  `effect = { id, template, fields }` or `extra = "darkness"`.
  `fields` names SpEffectParam fields; an unknown field fails the row write.
  `template` is the SpEffectParam row copied and must be a positive integer
  (`GameEditor.AddRow` writes a default row for a negative one).
- `extra = "darkness"` requires `duration = "zone"` and no `effect`: its
  loop runs on the active flag until the next fog gate.
- French texts are optional on both sides: a missing `fr_*` falls back to
  English.
- At most 50 gifts; effect ids must lie in 1451000-1451099.
- `clusters`, optional: a non-empty list of the entered cluster types the
  gift can be drawn at (`boss_arena`, `mini_dungeon`, `legacy_dungeon`,
  `major_boss`, `final_boss`); absent, every type. Both loaders validate it,
  only the Python draw reads it.
- Every cluster type of a seed needs a gift allowed there, and the start's
  first entrances and the final boss a `bonus` one (checked by the Python
  draw only; the C# loader does not draw).

### Ids and flags

| Item | Range |
|---|---|
| Gift goods (EquipParamGoods, template 250, the race items' field recipe, `showDialogCondType 1`) | 1450900, every kind |
| Gift item lot (ItemLotParam_map, clone of 50000, goods category 1, no flag) | 1450900 (no row may follow it: the game awards the following ids with it) |
| Marker SpEffect (template 10600, `effectEndurance 1`) | 1450950 |
| Reveal texts (EventTextForMap) | `1450900 + k`, k up to 50 |
| Effect SpEffects (catalogue ids) | 1451001-1451011 but 1451008 (Big Sweater's, removed; range 1451000-1451099) |
| Icon | 60415 (`data/plugins/winter_icon_gift.png`), right after the race items' range 60385-60414 |
| Arrival flags (saved) | `1050298000 + i`, one per entrance region, up to 400 |
| Active flags (saved) | `1050298500 + k`, one per gift kind, up to 50 |
| Wrapped flags (saved) | `1050298550 + k`, one per gift kind: ON while the held gift goods holds kind k |
| Delivered flags (saved) | `1050298600 + i`, one per arrival flag (same index), up to 400 |
| Arrival events | `755866500 + i` |
| Use events | `755866900 + k` |
| Loop events | `755866950 + k` |

Category 1050298 is allocated by the arrival events, which read its flags
(category 1050297 is the relay's). Zone effects have `effectEndurance -1`,
timed effects their seconds, instant ones keep the template's. Rows are
written through `ParamCells.SetExact` (shared with race items), which checks
field names and values against the paramdefs. The racing mod never reads or
clears the arrival, active, wrapped or delivered flags.

### Texts and icon

`GoodsName`, `GoodsInfo` and `GoodsCaption` go to `item_dlc02.msgbnd.dcx`.
The reveal texts go to `EventTextForMap.fmg` of `menu_dlc02.msgbnd.dcx` (the
FMG of the heavy door text 4200), id `1450900 + k`, in engus and frafr. Other
game languages get no gift text (a nameless gift and an empty reveal), a
limit shared with the race items. The icon 60415 is a third source of the
shared icons overlay
(`data/mods/speedfog-icons/`, next to the Halloween pair,
`race_items.toml [icons]` and the winter theme pair); the overlay ships when
Halloween, race items or winter is on, and `stale_icon_overlay` checks the
gift icon only when gifts are on. The PNG is the artist's drawing
(2026-11-29), reframed like the race item art (`reframe` of
`tools/import_race_item_icons.py`: centred, 88% of a 768x768 canvas), as were
the two theme icons. `tools/generate_winter_icon.py` draws the original flat
placeholder: running it now OVERWRITES the drawing (recover with
`git checkout -- data/plugins/winter_icon_gift.png`).

### Deployment

A generating host must republish FogModWrapper and StaticModBuilder and
re-run the bootstrap before its first gifts seed. A stale
`FogModWrapper.exe` that predates the winter plugin ignores the gifts (an
unknown plugin table; graph.json 4.17 only gets a version warning) and
nothing catches it. The bootstrap rebuilds the icons overlay with the gift
icon; an overlay built before the icon moved to 60415 records 60407, and
`stale_icon_overlay` refuses a gifts seed until it is rebuilt.

The drawings of 2026-11-29 need the same steps, for every winter seed, gifts
or not:

- **FogModWrapper.** A `FogModWrapper.exe` published before them still
  reads the new `winter.toml` from the data dir, so it renames the two goods
  (Snowman Seed, Sparkling Tear) but leaves their vanilla icons, and nothing
  catches it.
- **The icons overlay.** An overlay built before them holds the placeholder
  gift (another hash) and lacks the theme icons 60416-60417.
  `stale_icon_overlay` hash-checks every recorded PNG whatever the plugins,
  so it refuses every seed that ships the overlay (Halloween and race items
  seeds too) until the bootstrap reruns with a StaticModBuilder republished
  from that commit on. Racing hosts should do it before the December 1
  activation.

The balance pass of 2026-11-29 (the `clusters` key) needs one step, for
every gifts seed: the C# catalogue loader refuses unknown keys, so a
`FogModWrapper.exe` published before it fails every gifts build on
`winter_gifts: gift 'gold_coins': unknown key 'clusters'`. Republish
FogModWrapper before generating.

### Failure modes

The build (or generation) fails, naming the cause, on: gifts on with no
`winter_gifts` block, a connection flag without a gift, one region with two
gift keys (a hand-edited graph.json), an unknown gift key, an entrance
with no gift allowed in its cluster type, an entrance behind the start or
into the final boss with no bonus allowed there, an entrance area without a
cluster type, a `clusters` value that is not a non-empty list of known
cluster types, more than 400
entrance regions, more than 50 gifts, an effect id outside its range, an
effect template that is not a positive integer, a darkness gift with another
duration or an effect, an unknown SpEffectParam field, a common.emevd
without event 0, a game msg directory, bnd or FMG missing for the texts. It
also fails when `gifts` is on and regulation.bin was unavailable
(`RegulationPhase` skips every plugin hook then, and
`WinterPlugin.OnModDirLate` throws). A `[plugin.winter]` mistake (`gifts`
without `enabled = true`, a non-boolean `gifts`) is reported by `speedfog`
as an invalid config, exit code 1, before the DAG is generated. The spoiler gets a WINTER
GIFTS section (one line per connection) and generation prints `Winter gifts:
N entrances (key count, ...)`.

### Owed in-game pass

A first pass (2026-11-27, seed 203613064, `-winter-gifts-v2` build) found the
gifts working and two problems, both fixed since: no pickup popup
(`DirectlyGivePlayerItem` is silent, now an item lot) and one inventory entry
per gift kind, piling up at 0 (now one goods for every kind). A second pass
(`-v5` build) found the max HP and stamina bars of Hangover and Frost
flickering, fixed since (permanent zone effects, applied only when
missing). A third pass (`-v6` build, 2026-11-28) reported Hangover, Frost
and the Firecracker working: the bars stay stable, and the Firecracker
explodes, so an EMEVD `SetSpEffect` does drive the tear's chain. It was
reported as a whole, not check by check; still owed from that build:

- Hangover and Frost: the bar comes back to full at the next fog. The
  effect stays through a grace rest (the rows have
  `eraseOnBonfireRecover 0`); after a death and a quit-out in the zone it is
  back within about a second. Mulled Wine: the regen ticks once a second (the
  old loop may have reset its timer).

- The pickup dialog on every gift, not only the first. Its value
  (`showDialogCondType = 1`, always) is inferred: the enum is not published,
  2 is the documented default (new items only), 0 sits on six hidden goods,
  and no vanilla goods uses 1. If the dialog never shows or shows only for
  the first gift, 1 is not "always": try 0; if 0 hides it too, go back to 2
  and accept a dialog on the first gift only (the pickup log still shows
  every gift).
- A gift on every arrival: the lot has no flag, so the game must award it
  again each time. If only the first arrival gives a gift, the lot needs a
  flag that the arrival clears before awarding.
- One Gift entry in the inventory and one quick slot after many gifts.
- A gift lost unopened, then the next gift opened: the reveal and the effect
  are the new gift's.
- A gift held unopened through a fog: the new gift lands in the inventory,
  not in the storage chest (the arrival takes the old one back and awards
  the new one in the same frame, on a goods held at most once).
- A gift opened right after the loading screen of the next fog: its own
  reveal shows and the new gift arrives still wrapped (the arrival waits for
  the gift marker to drop); a zone effect it gave ends with that arrival.

Still owed from the first list (the first pass showed gifts arriving and
opening; the rest was not reported check by check):

- Gift popup after a fog: it shows after the loading screen, not during it.
  If it shows during the load or the gift is missing, two suspects: the
  arrival flag (polled every 10 frames; a flag the event never sees ON gives
  nothing) and the EMEVD read of flag 2200 (never verified: a permanent ON
  delays every gift to the 15 s bound, a permanent OFF leaves only the 2 s
  wait).
- Gift in the quick slot; opening it; the blinking reveal text (engus and
  frafr).
- Each of the 12 effects once (Hangover, Frost and the Firecracker's
  explosion seen, above). Firecracker: 300 HP lost, nearby enemies hit, a
  death below 300 HP. Mulled Wine: regen rate. Candy Cane: runes.
- Persistence through a grace rest, a quit-out and a death.
- The effect ends at the next fog; an unopened gift is discarded there.
- A shared entrance gives one gift.
- Re-entering an entrance after a backtrack, and after a death without a
  rested grace in the new zone: no new gift, the current effect kept.
- The final boss entrance gift (a combat bonus).
- Darkness ends at the next fog. A darkness gift still active at a fog into
  an evergaol, the Roundtable Hold, the Specimen Storehouse or Enir-Ilim: the
  reset also cancels that area's vanilla look until the area re-applies it
  (accepted residual).
- `RemoveItemFromPlayer` on a goods the player does not hold is a no-op (the
  first arrival removes a gift the player never had).
- A racing session with the mod connected: no cheat flag raised.
- A game language other than English and French: a nameless gift and an
  empty reveal (known limit, shared with the race items).

## Racing activation

On the racing side (`../speedfog-racing/tools/pools/_base.toml`) the season
is four lines, added on December 1 and removed on February 1 by hand:

```toml
[plugin.winter]
enabled = true

[plugin.weather]
enabled = true
weather = "snow"
freeze_time = false
```

For the Christmas pool only, the season block also carries `gifts = true`
under `[plugin.winter]` (other pools keep the look without the gameplay).

Pools inherit by deep merge (`generate_pool.py`), table by table and key by
key, so a pool with its own `[plugin.weather]` keeps it: Sunbathing keeps
`cloudless` at noon on white ground, Halloween keeps its midnight fog, and
every `training_*` pool inherits from its race pool.

## How it is built

`tools/bootstrap.py` runs `StaticModBuilder --winter-dir
data/mods/speedfog-winter/` (under Wine on Linux) and prints one line before
it, since the step runs silently for about 5 minutes. `WinterModBuilder`
first deletes the folder, its report and any `speedfog-winter.building/`
left by an interrupted run, then runs the steps in order into
`speedfog-winter.building/`, writes the report and only then moves the
staging folder into place: `data/mods/speedfog-winter/` is either a complete
build or absent, never a partial one. StaticModBuilder refuses a
`--winter-dir` that is, or contains, its game, mod, Halloween or data
directory. The classes are in `writer/StaticModBuilder/Winter/`.

1. **Catalogues.** `WinterCatalogLoader` reads
   `data/plugins/winter_materials.toml` (snow texture paths, the three
   template matbins and their modal snow parameters, 49 conversion rules,
   the retarget table, the terrain selectors and keep list) into a
   `WinterCatalog`, and `data/plugins/winter_textures.toml` (the 141 TPF
   stems in two lists, `tpfs` and `heavy_tpfs`, one frost strength each).
   Retarget targets are verified to exist before anything is built.
2. **Layout scan.** `MaterialLayoutScanner` reads every mapbnd and geombnd
   of the game (`FlverMaterialTable` reads the FLVER material table and the
   vertex layouts, `MatbinNames` resolves material paths to matbin names)
   and collects into `MaterialLayouts`, per matbin, what the vertex layouts
   of its meshes provide: whether a skinned mesh (bone indices and weights)
   draws it, and the UV sets every mesh drawing it provides (TEXCOORD0
   upwards, the smallest count over those meshes). A layout member binds the
   vertex shader input of its semantic and index, and a mesh whose layout
   lacks an input the bound shader reads is not drawn; the snow shaders have
   no skinned permutation, so a skinned mesh using a converted matbin is not
   drawn either (this is how the Chapel's wooden bridge disappeared in the
   spike, and how the Shaded Castle rocks disappeared under the two-UV twin,
   see `docs/winter-rendering.md`). The scan must be complete: a
   binder that cannot be read fails the build. The fast table reader is
   checked against `FLVER2.Read` on about 200 binders spread over the whole
   list (geombnds and mapbnds alike); a disagreement starts the scan over
   with `FLVER2.Read` for every binder, since the binders already read relied
   on the table reader. The slowest step.
3. **Material binders.** `WinterMaterialBuilder` rewrites
   `material/allmaterial.matbinbnd.dcx` and
   `material/allmaterial_dlc02.matbinbnd.dcx`, only in `Map_*` folders,
   in four passes: (1) load the three template matbins; (2) texture
   retargets, binder-wide (Limgrave ground textures to the snow ground,
   grey LOD macro to the flat white `AET099_986`, grass atlases to their
   snow twins; `MatbinRetargeter`); (3) conversion to the snow twins by
   exact shader name, only when the sampler layout matches the rule, the
   matbin is not skinned and its meshes provide the UV sets the twin reads
   (`uv_sets` of the template; `MatbinConverter`); (4) terrain albedo retarget on
   the matbins pass 3 did not convert. Untouched matbins stay byte-identical.
4. **Textures.** `WinterTextureBuilder` rewrites each listed TPF and its `_l`
   twin under `asset/aet/<family>/`, same names and compression.
   `DdsImage` parses and builds the DDS headers, `FrostEncoder` applies the
   frost. Resolution policy, uniform for every texture of every TPF:
   half of the vanilla resolution when the vanilla long side is at least
   128 px, otherwise unchanged. Albedos (`_a`) are decoded, frosted
   (`lum = 0.3 R + 0.59 G + 0.11 B`; normal frost, the `tpfs` list:
   `v = 0.62 + 0.38 lum`, colour `(v - 0.02, v, v + 0.03)`; heavy frost, the
   `heavy_tpfs` list: `v = 0.78 + 0.22 lum`, colour `(v - 0.03, v, v + 0.05)`;
   alpha kept; `FrostStrength`) and re-encoded as BC1 with 1-bit alpha by
   BCnEncoder (single-threaded: parallel BC encodes crash randomly under
   Wine). The normal frost keeps the texture's grain (a black pixel lands on a
   mid grey, 158); the heavy one is meant for textures whose vanilla is dark
   and whose room light is warm, where the normal frost reads as pale wood
   rather than snow (checked in game on the Shadow Keep elevator and
   storehouse). A stem listed twice, in one list or across both, fails the
   catalogue load.
   Normals, masks and emissive maps are never re-encoded: the top mip is
   dropped and the header rewritten.
5. **Overlay.** `WinterOverlay` copies every file under the data directory's
   `mods-src/speedfog-winter/` into the build at the same relative path,
   verbatim, dot-prefixed files and folders skipped: today the three Torrent
   binders under `chr/`. The folder is optional and not tracked yet: a
   generating host gets it by hand (copy `data/mods-src/speedfog-winter/`
   next to the catalogues before the bootstrap). Without it the bootstrap
   prints a warning before the step and the build prints `Note: no winter
   overlay at ...` and ships no skin, which packaging cannot tell apart from
   a build with it. An overlay path the build already wrote (a file, or a
   folder such as `material/` or `asset/`) fails the build.
6. **Report.** `WinterReport` writes `data/mods/speedfog-winter.report.txt`
   (not shipped; packaging copies only the folder): the scan summary
   (binders, FLVERs, skinned matbins, matbins with fewer UV sets than the
   most demanding twin reads, reader used), the skinned and UV-set exclusions
   by matbin name and shader, per binder the counts of converted,
   texture-retargeted, terrain-retargeted and left-vanilla matbins with the
   conversions per rule, per TPF stem the counts of frosted (with the frost
   strength), reduced and untouched textures plus a total, the overlay files
   with their sizes, and any warning. It does not list the converted or
   retargeted matbins by name, nor texture sizes.

Skinned exclusions: the scan finds 283 skinned materials in the whole game;
95 of them would otherwise have been converted and stay vanilla (no snow):
38 under the plain rules, 33 under the `_Skin` rules, 24 under the
`_Skin_PaintDecal` rules.
Among them are the Chapel of Anticipation's plank materials (`m10_00_200`,
used by `AEG210_336/376`) that the research spike had converted: those
objects were invisible during the spike's validation and now come back, in
their vanilla look. One skinned mesh is enough to keep a matbin vanilla in
every map: the Roundtable Hold wooden floor (`m11_00_761`, twelve static
assets) is kept out of the conversion by 211 vertices of `AEG227_090` in
Leyndell, hence its frosted texture. A surface found bare in game can trace
back to this list (other causes: the UV-set exclusions below, a shader with
no rule, or a wall, bare by design): read its matbin from the asset's FLVER
(Smithbox names the asset), find the matbin in the report, and when it is a
skinned exclusion, list the matbins that bind its texture before frosting
it (`tpfs` or `heavy_tpfs`): the frost reaches every face of every one of
them, walls and converted blends included.

UV-set exclusions: the two-layer twin `M[AMSN_V][Mb2][Ov_N][Snow]` reads
TEXCOORD1 (`uv_sets = 2` in the catalogue), so a matbin that some mesh draws
with one UV set is never sent to it. The catalogue routes the two source
shaders whose own vertex shaders read one UV set (`[Mb2][1mask][Ov_N]`,
`[Mb3][3Mask_T][Ov_N2_T]`, the Shaded Castle rocks among them) to the plain
twin, so this exclusion only catches matbins whose meshes provide fewer UV
sets than their vanilla shader reads: 11 in the real game (7 in the base
binder, 4 in the DLC one), each drawn somewhere by a mesh with a single
`Short2` UV member: the Mountaintops rocks `AEG004_086/087` (snow-gated by
vertex mask in vanilla, drawn with one UV set by the far-LOD overworld
tiles `m60_xx_yy_01/02`), `AEG100_036_ID001`, and map pieces of Leyndell,
Ainsel, Stormveil and the DLC (`m11_00_209/315`, `m12_00_204`,
`m18_00_216`, `m61_00_289/356`, `m61_05_017/115`). Background in
`docs/winter-rendering.md`, third exclusion.

Failures: on a hard error (a binder or template matbin missing or not
matching its declared layout, a listed TPF or retarget target missing, an
unsupported DDS format, a failed post-condition, an unreadable FLVER binder,
an overlay file colliding with a built path) `WinterModBuilder` prints
`WINTER FAILED: <reason>` and leaves no winter folder, staging folder or
report. The rest of StaticModBuilder and of the
bootstrap still run (the snapshot refresh must never be skipped because of a
texture); the bootstrap echoes the `WINTER FAILED` line (and no other stderr
line of the Wine run), reports "Winter mod not built" after the
StaticModBuilder step and repeats it as its last line. Packaging a winter
seed then raises with the message pointing at the bootstrap. Any other
exception is a bug, not an input problem: the same cleanup runs, then the
exception propagates, StaticModBuilder exits non-zero and the bootstrap
fails with its stderr.

`python tools/bootstrap.py ... --no-winter` skips the step on a machine that
will never generate winter seeds; it is the longest step of the bootstrap.

## Size and time

Measured on the real game (1.17, a local game copy, Wine):

| Item | Figure |
|---|---|
| Material binders | 2.58 MB (base) and 0.52 MB (DLC); vanilla 2.75 MB and 0.61 MB |
| Matbins | 7180 conversions, 886 retargets, 95 skinned exclusions (38, plus 33 `_Skin` and 24 `_Skin_PaintDecal` matbins drawn by skinned meshes), 11 UV-set exclusions, 0 layout skips |
| Textures | 282 TPFs, 22.31 MB |
| Overlay (Torrent skin) | 3 binders, 6.63 MB |
| Folder shipped per seed | 32 MB (32.04 MB); 25 MB (25.41 MB) without the overlay |
| Scan | 226 s over 24 987 binders, 283 skinned materials, 4841 matbins with fewer than 2 UV sets |
| Winter step | 240 to 339 s inside the bootstrap step over three runs (scan about 226 s) |
| Whole bootstrap | 472 s |

Per-seed generation time is unchanged. The seed zip grows by about the
folder size.

## Validation status

Offline verification against the research spike's validated artifacts is
done. Binder differences, all classified: the 34 matbins newly excluded by
the full scan (vanilla in production, converted in the spike), 95 flat-white
macro directory spellings, 2 beach grass atlases left vanilla, 21 binder-wide
retargets outside the spike's six folders, 120 parameter-order differences
and 57 extra `group_N` parameters the spike kept, and 222 serialization-only
differences (same content re-serialized). One bucket was not expected: 10
far-terrain matbins (`m10_00_694`, `m10_00_695`, `Field_01_LOD_13`,
`Field_01_LOD_14`, `Field_01_test`, `m60_fort_076`, `m61_00_902`,
`m61_09_087`, `m61_09_088`, `m61_09_137`) whose macro layer is the flat white
`AET099_986_a` where the spike had the tiled snow ground `AET000_081_a`
(pass order: the binder-wide retarget runs before the terrain pass).
Textures: normals, masks and emissive maps byte-identical to the reference
(with the `_l` reduction); every albedo is BC1; the frosted albedos decoded
against the frost formula applied to the decoded vanilla level of the same
size have a minimum PSNR of 32.5 dB (median 40.1 dB); alpha coverage at level
0 equals vanilla. Known caveat: the generated lower mips are thinner in alpha
than vanilla (mean 2.75 coverage points, worst 11.7; the spike's pack showed
1.72 on average). Roger reported nothing of it in the in-game pass; a
coverage-preserving mip generation remains the lever if a scene ever shows
thin distant foliage.

**In-game validation (done).** Roger validated the production build in game
(one pass per build, full restart, since matbins are read at map load; the
last pass completed by 2026-11-22). Checked and accepted:

- Chapel of Anticipation: floors, grass, vines, leaf litter; the wooden
  bridge and the plank objects present, in their vanilla look.
- Limgrave: ground, engine grass, bushes. Stormveil Castle, Farum Azula
  roofs, a DLC field, Romina's arena. The Shaded Castle rocks, back with
  snow on them after the UV-set fix (second pass, 2026-11-11).
- Shadow Keep elevator cabin and levers under the heavy frost (`heavy_tpfs`):
  snow rather than pale wood, grain still readable; the catacomb elevator and
  lever on the normal frost.
- A base-game wooden elevator cabin (`AEG027_001`, Limgrave Tunnels
  `m32_01`): frosted like the lever beside it (`AET003_501`, normal frost).
- Midra's arena (`m28_00`): the plank floor (`AEG074_095`, matbin
  `m61_00_252`, a four-layer magma shader with its own rule) under snow, the
  straw piles (`AEG074_549/550/596/328`, `[Mb2][Ov_AN]_Edge` rule) snowed on
  top; the straw layers and the magma glow of the floor are gone by design.
- The Shadow Keep storehouse (`m21_01`): heavy-frosted wood on the staircase
  `AEG420_117`, on the other assets and map pieces sharing its matbins, on
  the skinned mechanism `AEG427_003` and under the snow of the converted
  `m21_00_031` surfaces (`aet420_026/028/319` in `heavy_tpfs`). If another
  room with the heavy frost ever reads too white, its stems can move to
  `tpfs` for the normal frost.
- The 16 matbins the three `_Skin` rules convert (static meshes drawn with
  `M[AMSN_V][Ov_N]_Skin`, `M[AMSN_V]_Edge_Skin`, `M[AMSN][Ov_N]_Edge_Skin`),
  by map: Leyndell `m11_00` (matbins 004 to 007), `m12_05` (061), Farum
  Azula `m13_00` (520, 521, 603), `m39_12` (612), the common assets
  `AEG099_645/646/648`, and in the DLC `m61_06` (938), `m61_09` (184, 185),
  `m41_00` (503).
- The ten far-terrain pieces listed above, whose far layer is flat white
  rather than tiled snow: accepted as is; the binder-wide retarget keeps no
  per-folder scope.
- Torrent: whistle, idle, gallop, double jump; the reindeer model with its
  frost particles.
- Snowfall, on a seed generated with `[plugin.weather] weather = "snow"`,
  `freeze_time = false`.

Owed: the Roundtable Hold wooden floor (`aet220_122` in `heavy_tpfs`,
2026-11-27, the heavy strength carried over from Shadow Keep): frosted
planks in the Roundtable rooms, in the Leyndell rooms sharing its matbin and
on the skinned mechanism `AEG227_090`; the converted blends
`m11_00_568/579/615` bind the same albedo and get it frosted under their
snow layer. Then the Roundtable Hold stairs (`aet220_764` in `heavy_tpfs`,
the atlas of `m11_00_760`, 2026-11-27): the steps should read as frost, not
as pale wood; the trims and panels that turn near white with them, in the
Roundtable Hold (16 placed models) and in Leyndell, and the skinned
`AEG227_052/090`, are the price of that choice. If they read wrong, move
the stem to `tpfs` for the normal frost or drop it (the stairs go back to
vanilla).

Owed as well (2026-11-27):

- The eight `_Skin_PaintDecal` rules (82 matbins converted: the 61 drawn by
  static meshes only and 21 that no mapbnd or geombnd uses): snow on top of
  the Farum Azula lifts (`AEG247_004/005`, `m13_00`), both while still and
  while moving (the meshes follow their animated node rigidly), and on the
  other mechanisms using them. Some were checked before with the frost
  alone and now take snow on top of it: the catacomb lever `AEG027_002` and
  `AEG447_054` (`m39_12_901`), the Shadow Keep levers `AEG427_019/023/024`
  (`m21_00_428`), and the DLC's `AEG447_053` (`m41_00_130/131/132`, over
  the frosted `aet002_514`).
- Rennala's arena floor `AEG257_033` (`m14_00_135/136`), converted by the
  metallic `[Ov_N][Mb2_ColorAdjust][1Mask_ch18]` rule, with the three other
  matbins of that shader (Leyndell `m11_00_556/609`, DLC `m61_00_577`); the
  floor's overlay normal and `Mask1Map_4` are empty in vanilla and stay
  empty in the twin, as in 517 (empty `Mask1Map_4`) and 70 (empty overlay
  normal) matbins the build already converted before this rule.
- Castle Morne's `AEG030_858` (`aet030_092` in `tpfs`, normal frost), and
  the `m60_fort_337` surfaces, which bind the same atlas under their vanilla
  snow.

Any later change to the catalogues or to the frost reopens the pass for the
surfaces it touches: one lever at a time, full restart.

## Revert path

Disable the plugin (seed-level: no folder copied, no ModEngine entry), or
delete `data/mods/speedfog-winter/` and its report and bootstrap again with
`--no-winter`. Nothing else in the pipeline depends on it.

## Deferred

Measured in design Appendix E; none built.

- Remaining foliage families (`_Grass`/`_Grass2` with their own atlases,
  `[Translucency]`, `_Vesitation`, `_Vesitation_Emissive_Glow`, `[Flower_*]`):
  about 123 MB at half resolution for all of them (308 MB of vanilla TPFs).
- Trees (about 100 SpeedTree models, 42 546 placements): about 30 MB at half
  resolution, kept out because fog-randomizer runs barely cross the
  overworld. The shrubs and the trees sharing their atlases are already
  frosted; the most placed trees (`AEG801_250/253/255`) are not.
- MSB vegetation model swaps (research lever 5): dropped. FogMod ships only
  285 MSBs per seed, and a static set of swapped MSBs would collide with the
  mod order.
- Gifts: the Hunter gift and enemy-side effects (nothing in the catalogue
  touches enemies).
- Snow on top for the static users of a skinned exclusion: a converted copy
  of the matbin under a new name, the static FLVERs patched to point at it
  and shipped in the winter mod. It would replace the Roundtable Hold frosts
  (`m11_00_760` and `761`) with real snow: five geombnds (2.35 MB) for the
  floor and stairs, 18 (7.73 MB) for every Roundtable Hold model drawing
  either matbin; the trims that `aet220_764` whitens in the Roundtable Hold
  and in Leyndell would go back to vanilla. It could serve the other skinned
  exclusions. Needs new code and an in-game spike first (that
  the engine resolves a renamed matbin); not built (2026-11-27).

## Pointers

- Design: `docs/superpowers/specs/2026-11-10-winter-plugin-design.md`
  (decisions, appendices A to E: conversion rules, templates, textures,
  retarget table, measurements).
- Research: [winter-rendering.md](../winter-rendering.md).
- Weather: [weather.md](weather.md). Patch-day handling:
  [../game-patch-migration.md](../game-patch-migration.md).
- Data: `data/plugins/winter_materials.toml`, `data/plugins/winter_textures.toml`,
  `data/plugins/winter_gifts.toml`, `data/plugins/winter.toml`.
- Gifts: `speedfog/winter_gifts.py`, `writer/FogModWrapper.Core/Plugins/Winter/`,
  `writer/FogModWrapper/Plugins/Winter/`, `writer/FogModWrapper/Common/ParamCells.cs`;
  design: `docs/superpowers/specs/2026-11-22-winter-gifts-design.md`.
- Overlay: `data/mods-src/speedfog-winter/` (not tracked yet; `chr/` holds
  the three Torrent skin binders, 6.63 MB). Patch-day note on its frozen
  `c8000.anibnd.dcx`: [../game-patch-migration.md](../game-patch-migration.md).
