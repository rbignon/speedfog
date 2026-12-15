# Map Splits

**Status:** Active

How SpeedFog splits an oversized map into two or more DAG-sized zones by
declaring synthetic zones and fog gates in a tracked supplement file, rather
than editing the gitignored, bootstrap-regenerated `fog.txt`/`foglocations2.txt`.

## Purpose

`fog.txt` and `foglocations2.txt` are extracted from FogRando at bootstrap and
are gitignored: they can't carry SpeedFog-specific additions. But some FogRando
zones are too large for a single DAG cluster (a ~1 hour run wants clusters on
the order of a few minutes each), and Enir-Ilim's Outer Wall climb is one of
them: a single long vertical staircase from the `20012020` warp up to Radahn's
arena, with no existing fog gate midway.

`data/map_splits.toml` is a tracked "supplement" file: it declares new zones
and new fog gates (using FogMod's own `MakeFrom` mechanism, already used ~65
times in `fog.txt` for fakegaols) that carve a zone into smaller pieces. Two
independent pipelines read the same file and inject its content into their
respective in-memory structures before those structures are otherwise
finalized, so the split behaves exactly like an ordinary fog.txt zone/gate to
everything downstream (cluster generation, DAG placement, connection
injection, zone tracking, spoiler).

The Enir-Ilim climb was the first instance of the mechanism; the Fort of
Reprimand, the Frenzied Flame Proscription, Godrick's rear exit, the Temple
of Eiglay upper lift, the Leyndell sanctuary barriers and Ordina followed.
See "The Enir-Ilim Instance", "The Fort of Reprimand Instance", "The
Frenzied Flame Proscription Instance", "Godrick's Rear Exit", "The Temple of
Eiglay Upper Lift", "The Leyndell Sanctuary Barriers" and "The Ordina
Instance" below.

## File Format

`data/map_splits.toml`:

```toml
[[zones]]
name = "enirilim_upper"
map = "m20_01_00_00"
display_name = "Enir-Ilim Spiral Rise"
tags = ["dlc"]
split_from = "enirilim"
cols = []
drops_to = ["enirilim"]

[[fogs]]
name = "AEG099_002_9100"
map = "m20_01_00_00"
id = 20011960
text = "Spiral Rise ascent"
make_from = "AEG099_231 AEG099_002_9000 -281.566 66.082 -85.637 -69.1"
aside = { area = "enirilim", text = "climbing toward the Spiral Rise" }
bside = { area = "enirilim_upper", text = "arriving at the Spiral Rise", exit = true }
```

- `[[zones]]`: a new `AreaData`/`AnnotationData.Area`. `name`/`map`/`display_name`
  map directly to their fog.txt equivalents; `tags` is optional (fog.txt areas
  with no tags parse as `null`, not `""`, so an empty `tags` list is treated
  the same way on both sides). Use `additional_maps` for a zone spanning more
  than one tile. `map` stays the primary map for arrivals and collision lists.
  `split_from` names the source EnemyArea. An optional `open_fog` identifies
  a vanilla fog by entity ID. The split takes over its open ASide from
  `split_from` and clears that side's overworld condition.
- `[[fogs]]`: a new fog gate. `id` is the MSB EntityID FogMod assigns to the
  `MakeFrom`-created asset; it must be outside vanilla `m20_01` ranges and
  outside FogMod's own range (>= 755890000, see `FOGMOD_ENTITY_BASE` in
  CLAUDE.md). `make_from` is FogMod's own space-delimited format (`GameDataWriterE.cs`
  `Write` methods, ~L256-262): `"<model> <source-asset-to-copy> <x> <y> <z> <yaw>"`.
  FogMod's `addFakeGate` finds the source asset in the target map's MSB (it
  must already exist there, else "Missing asset ... need it to create ..."),
  DeepCopies it, then overrides the copy's `ModelName` with the model token
  and registers that model in the MSB. The source's own model is therefore
  irrelevant (fog.txt's MakeFrom entries copy doors, statues, anything local);
  Enir-Ilim's fogs copy `AEG099_002_9000`, the existing Radahn-arena gate in
  `m20_01_00_00`. On overworld tiles (`m6*_*0` maps) the pseudo-source
  `overworld` uses FogMod's built-in stock donor instead of a local asset.
  Yaw convention (in-game validated): `yaw = atan2(dx, dz)` of the captured
  edge-to-edge doorway segment `+ 90°`. The `AEG099` gate models' width axis
  runs perpendicular to the direction their yaw points, so plain
  `atan2(dx, dz)` leaves the gate lying along the corridor instead of
  spanning the doorway. Yaw `θ` and `θ + 180` span the same plane with the
  faces swapped: FogMod puts the ASide ("front") 1 m on the side opposite
  the yaw direction and the BSide on the yaw side (`GameDataWriterE.cs`
  ~L380-432, the BSide action listening on a twin asset rotated 180°). The
  faces can be read offline in a built seed: `game_inspect near` on the
  output MSB lists the gate's `SpawnPoint front <gate>` (ASide) and `back
  <gate>` (BSide) regions, and the exit bloodstains sit on the exit side.
  Vanilla gates follow the same rule (Mohg's front gate: the arena lies in
  its yaw direction, on its `sewer_mohg` BSide).
- **Fogs between existing areas**: a `[[fogs]]` entry's sides may name any
  fog.txt area, not only a `[[zones]]` entry of the same file. The Fort of
  Reprimand's gates already had one existing side each; the Frenzied Flame
  Proscription's two gates join existing areas on both sides, with no
  `[[zones]]` entry at all (see that instance below).
- **Exit-only gates (`exit_only`)**: an optional boolean on a `[[fogs]]`
  entry, Python-only (the C# loader ignores it). `exit_only = true` drops
  the gate's default `bside` entry role, so the gate is an exit of its
  `aside` area and opens no entrance into the far side; applied by
  `apply_map_splits_side_roles` with the side-role grants below. The Temple
  of Eiglay upper lift uses it: a boss exit of Godskin Noble's arena that
  adds no entrance to the Volcano Manor.
- **Barriers and arrivals**: two more entry kinds, `[[barriers]]` (a grey
  wall with no graph role) and `[[arrivals]]` (a gateless arrival into a
  split zone), described below.
- **Model choice (golden vs grey)**: FogRando's convention is golden fog
  (`AEG099_001`/`002`/`003`) in front of boss arenas and grey boundary mist
  (`AEG099_230`/`231`/`232`, FogMod's `mfogModels`) for plain transitions.
  Grey models are self-visible (see "Gate Visibility"). The gate `name` must
  NOT contain a grey model string: FogMod's `fixMultiplayerGate` disables
  fixed gates by name substring match against `mfogModels`. MakeFrom gate
  names are otherwise arbitrary (fog.txt names its own MakeFrom gates after
  their raw entity IDs), which is why the two grey-model map-splits gates
  keep their historical `AEG099_002_9100`/`AEG099_003_9100` names.
- **Required keys**: `[[zones]]` requires non-empty strings `name`, `map`,
  `display_name`, `split_from`; `cols`/`tags`/`drops_to` are optional and, if
  present, must be lists of strings (`drops_to` is Python-only, see "Drops"
  below; the C# `MapSplitsLoader` does not read it). `[[fogs]]` requires
  non-empty strings `name`, `map`, `text`, `make_from`, plus an integer `id`;
  `aside`/`bside` are required tables each requiring non-empty strings
  `area`/`text`. An optional integer `sfx` picks a non-grey gate's mist among
  the measured ones (3, 4, 5, 16, see "Mist size" under "Gate Visibility").
  Only C# reads and checks it: its loader refuses another id and refuses
  `sfx` on a grey model, whose mist comes from the model, so a bad `sfx`
  fails `dotnet test` (`RealDataFile_ParsesAndInjects` loads the real file)
  and the seed build, not cluster generation. `exit_only`, if present, must
  be a boolean (Python only). `[[barriers]]` requires non-empty strings
  `name`, `map`, `make_from` (on a grey model) and a positive int32 `id`;
  `[[arrivals]]` requires non-empty strings `zone`, `text`, `side_text`,
  `spawn` (four numbers) and `exit_warp`, plus a positive int32 `id`. For
  everything else, both pipelines validate this before use, independently:
  C#'s `MapSplitsLoader` (`RequireString`/`ReadStringList`/`ReadEntityId`)
  throws `InvalidDataException`, Python's `_validate_map_splits` (called at
  the top of `inject_map_splits`) throws `ValueError` naming the offending
  entry and key. This means a malformed `map_splits.toml` fails at
  cluster-gen time (closest to the edit) instead of only surfacing later at
  seed-build time; barriers included, although cluster generation injects
  nothing for them.
- **One-way semantics**: `aside` is the exit side only, `bside` is the entry
  side only, matching FogRando's `unique` tag pattern (sending gates,
  abductor virgins, etc.) used throughout `fog.txt`. This is a DAG-topology
  choice, not a physical one: the `MakeFrom` gate itself is an ordinary
  walkable fog wall with no inherent direction. See "Two Injection Points"
  for how each pipeline enforces (or doesn't enforce) that one-way-ness.
- **Side-role grants (`entry`/`exit`)**: a side table may set an optional
  boolean to grant an EXTRA role on top of the one-way default, without
  making the gate fully bidirectional:
  - `aside = { area = ..., text = ..., entry = true }`: `aside` ALSO becomes
    an entry of its area (in addition to its default exit role).
  - `bside = { area = ..., text = ..., exit = true }`: `bside` ALSO becomes
    an exit of its area (in addition to its default entry role).

  Both default to absent/`false` (no change from the plain one-way
  behaviour). `aside` only accepts `entry`; `bside` only accepts `exit` — the
  opposite key on either side (`aside.exit`, `bside.entry`) is rejected by
  `_require_side` rather than silently ignored, since
  `apply_map_splits_side_roles` never reads it and a stray key there would
  otherwise be a silent no-op. Validated by `_validate_map_splits`/
  `inject_map_splits`'s `_require_side` (present-but-non-bool, or the wrong
  side's key, is a `ValueError`); applied by `apply_map_splits_side_roles`,
  called from `main()` right after `classify_fogs()` (Python-only — the C#
  side has no equivalent grant since its `Entrance` is already an ordinary
  two-sided gate, see "Two Injection Points"). Used to open a reverse route
  through a split zone: the ascending path uses each gate's default one-way
  role, while a descending path needs an extra entry into one gate's
  normally-exit-only side and an extra exit out of another gate's
  normally-entry-only side. See "The Enir-Ilim Instance" below for the
  concrete case.

### Drops (`drops_to`)

A `[[zones]]` entry may declare `drops_to = ["target_zone", ...]`: a
physical, walkable one-way drop from the synthetic zone down into each
listed target zone (a hole, a ledge, a staircase you can't climb back up),
as opposed to the fog gates in `[[fogs]]`, which are DAG-topology
constructs. Python-only: `inject_map_splits` turns each entry into a
`WorldConnection(target_area=target, text="dropping down", tags=["drop"])`
on the synthetic zone's `AreaData.to_connections`, so
`build_world_graph`/`generate_clusters` flood-fill it exactly like an
ordinary drop declared in `fog.txt`'s `Areas` section. The effect is the
same *academy-style overlapping clusters* pattern `fog.txt` itself already
produces via ordinary drops (e.g. `academy_courtyard -> academy_redwolf`,
tagged `drop`, in the Academy of Raya Lucaria): flood-fill from the target
zone alone yields a cluster with just that zone (no way back up), and
flood-fill from the synthetic zone yields a cluster merging both zones (the
drop is reachable once you're up top). The DAG generator's existing
zone-overlap check (`used_zones` in `speedfog/generator.py`) already treats
any two clusters sharing a zone as mutually exclusive, so both overlapping
clusters are valid candidates but never both appear in the same run. The C#
side reads nothing for `drops_to`: world links only affect Python-side
clustering, never the fog gates FogMod's writer compiles.

### `enemies` (optional, list of entity names)

Overworld-tile variant of the EnemyArea split: tiles have no per-enemy `Col`
in foglocations2.txt, so `cols` cannot partition them. Instead, `enemies`
lists MSB entity names (`cNNNN_NNNN`) whose `EnemyLoc.Area` the injector
forces to the synthetic zone (FogRando's native per-enemy override, as used
by vanilla `Area: abyssal` entries). The zone gets its own EnemyArea
(inheriting the source's ScalingTier) and then scales with its graph.json
tier. Entries default to `split_from` as their expected source area; the
qualified form `area:cNNNN_NNNN` declares another source, for enemies
FogRando attributed to an overlapping area (e.g. the Fort of Reprimand
gatehouse trio under `scadualtus_high`). Unknown names or names whose
EnemyLoc belongs to an unexpected area fail the build. Derive candidates
with `game_inspect list-enemies` / `near` (cross-check each candidate's
`AArea` in foglocations2.txt) and validate in-game. A `map/` prefix selects
an additional map, for example `m60_50_39_00/c3810_9000`. Unqualified names
refer to the primary map.

### `[[barriers]]`

```toml
[[barriers]]
name = "AEG099_230_9100"
map = "m11_00_00_00"
id = 11001960
make_from = "AEG099_230 AEG099_001_9006 -131.923 42.015 -357.228 0"
```

A barrier is a grey fog wall with collision and no interaction, sealing a
physical passage the cluster graph already cuts (a `no_drop_to` entry in
`zone_metadata.toml`). `make_from` uses the `[[fogs]]` format and must
name a grey model (`AEG099_230`/`231`/`232`): the wall's mist comes from
the model, with no showsfx init. C#-only: `MapSplitsInjector` adds a
`norandom` `Entrance` whose two sides are area `unused` tagged `unused`;
FogMod still builds its `MakeFrom` asset, and `Graph.Construct` puts both
sides in `Ignore`, so the barrier gets no edge, action button or spawn
region. With no edge, `fixMultiplayerGate` never sees it, so a barrier's
`name` may contain a grey model string, unlike a `[[fogs]]` gate's.
Python only validates the entry (cluster generation has nothing to place).
The collision check refuses a same-map name or an `id` already used by any
entrance or warp. Instances: the Leyndell sanctuary arches and the
Enir-Ilim window to Belurat.

### `[[arrivals]]`

```toml
[[arrivals]]
zone = "ordina"
id = 1048571960
text = "Arrival in Ordina"
side_text = "arriving in Ordina"
spawn = "31.974 1282.982 -63.556 -156.088"
exit_warp = "15002600"
```

An arrival is a gateless entrance into a split `zone` (a `[[zones]]`
entry), for a zone with no physical fog gate to arrive by. Both pipelines
add a warp named after its `id`, tagged `unique opensplit`: its ASide is
the zone's `split_from` area tagged `open` (non-core, so no exit is ever
drawn from it), its BSide the split zone, with `side_text`. In C#, the
BSide gets `DestinationMap` and a FogMod `CustomWarp` of
`"<map> <spawn>"`: the player lands at `spawn` (map-local X Y Z yaw;
yaw = `atan2(dx, dz)` of the vector from the spawn to the point the player
should face, + 180, wrapped to [-180, 180]). `exit_warp` names an existing
`unique` warp whose `open` source lies in `split_from` (C# and
`extract_fog_data.py` also require it in the zone's map; Python's parsed
fog.txt has no map, the `split_from` area narrows it down): the split zone
takes over that source (area moved, `open` tag and `Cond` dropped), so the
warp becomes the zone's exit while its destination keeps its entry.
Whatever gates the exit in game stays the exit's own vanilla event
(Ordina's sending gate). Python also adds the arrival's id to the
opensplit warp ids before `classify_fogs`. A third consumer,
`tools/extract_fog_data.py` (`apply_map_splits`), mirrors the same two
changes into `fog_data.json`, where `graph_export` resolves a numeric
warp's map. Collisions: C# refuses an arrival whose name is taken in its
map or whose `id` any entrance or warp already uses (the barriers' rule);
Python, a name taken in any map.

### `[[waygates]]`

A waygate creates a physical `AEG099_510` sending gate from `make_from`. Its
two sides belong to the same `zone`. FogMod uses a `fortressonly selfwarp
legacy` warp, as in Redmane Castle. The DAG can use the waygate as either an
arrival or a departure. The entry specifies `zone`, one of its terrain maps
as `map`, a unique positive `id`, `text`, `make_from`, `exit_text` and
`arrival_text`. `fog_data.json` records its actual map so that a waygate
on a secondary tile resolves correctly.

## Two Injection Points

The supplement is consumed by two independent pipelines that must agree on
its topology, even though they enforce the one-way semantics through
different mechanisms:

| Consumer | Code | What it does |
|----------|------|---------------|
| Python cluster-gen | `tools/generate_clusters.py` (`load_map_splits`, `inject_map_splits`) | Adds zones, unique fogs, opensplit arrivals and waygates to the parsed fog.txt structures before cluster flood-fill. Validates `[[barriers]]` without injecting them. |
| Python fog data | `tools/extract_fog_data.py` (`apply_map_splits`) | Exports synthetic arrivals and waygates to `fog_data.json` and updates the zone of each reassigned fog side. |
| C# FogModWrapper | `MapSplitsLoader` (`writer/FogModWrapper.Core/`) + `MapSplitsInjector` (`writer/FogModWrapper/FogGraph/`) | Adds zones, untagged two-sided fogs, `norandom` barriers, opensplit arrivals and selfwarp waygates to FogMod's `AnnotationData` before `Graph.Construct` runs (`LoadInputsPhase`, right after `OpenSplitInjector.Apply`). |

The asymmetry is deliberate and matters:

- On the **Python side**, tagging the injected `FogData` `"unique"` routes it
  through `classify_fogs`'s `is_unique` branch: `ASide`'s zone gets it as an
  `exit_fogs` entry, `BSide`'s zone gets it as an `entry_fogs` entry, and
  the reverse pairing is never produced. The DAG generator only ever builds
  `connections` (in `graph.json`) out of each zone's `entry_fogs`/`exit_fogs`
  lists, so it can never propose using the gate in reverse.
- On the **C# side**, `MapSplitsInjector` does *not* set `Tags` on the
  `Entrance` it creates: to FogMod's own `Graph.Construct`, this is an
  ordinary two-core-sided gate, structurally reversible. Nothing at the
  FogMod level prevents the reverse pairing.

In other words, the one-way behaviour of a map-splits fog is enforced
entirely by Python never asking for the reverse connection, not by anything
in the C# `AnnotationData`. This is safe as long as both sides declare the
*same* zones/fogs from the *same* file: if `classify_fogs` ever stopped
treating these fogs as `unique` (or a caller passed `warps` instead of
`entrances`), Python's DAG could hand `graph.json` a reverse-direction
connection that FogMod's untagged `Entrance` would happily wire, silently
reopening a path the split was built to seal (see "sealed Leda tail" below).

## Gate Visibility (showsfx)

A fog gate's mist is not part of the `AEG099_002` model: it is an
asset-following SFX attached by EMEVD. Vanilla white fogs (and FogMod's
randomized ones) all carry `AssetSfxParamRelativeID = -1` and all-zero
DrawGroups in the MSB; what makes them visible is FogMod's `showsfx` common
event (`fogevents.txt`, ID 9005775: `ChangeAssetEnableState(gate, Enabled)` +
`CreateAssetfollowingSFX(gate, 101, sfx)`), initialized once per gate from the
map's constructor event.

FogMod only emits those inits for gates in `EventEditor.FogEdits`, built from
vanilla events carrying `Fog:`/`Sfx:` template annotations in `fogevents.txt`
(`EventEditor.cs` ~L180), plus a hardcoded three-gate list
(`GameDataWriterE.cs` ~L3211-3234). A synthetic `MakeFrom` gate has no vanilla
event, so FogMod leaves it interactable but invisible.

`MapSplitsInjector.InjectShowSfx` (called from `PatchEmevdPhase`'s
per-map loop) closes the gap: for each map-splits fog it appends
`InitializeCommonEvent(0, showsfx, <gate entity>, sfx)` to the owning map's
Event 0, mirroring FogRando's own hardcoded pattern. `sfx` is the fog's own
`sfx` key, else 5, the white-fog mist FogRando uses for
`AEG099_001`/`AEG099_002` gates without a vanilla-captured sfx id. The
showsfx event ID is resolved by name from `fogevents.txt`
(`EventConfig.NewEvents`), not hardcoded.

Grey-model gates (`AEG099_230`/`231`/`232`) are the exception: FogMod's
MakeFrom path sets `AssetSfxParamRelativeID = 0` on them (the `mfogModels`
branch), so the grey mist is the model's own `AssetModelSfxParam` row
(model id x 1000 + 0: 99230000 to 99232000, SFX 806760 to 806762 on dummy
101; FogMod also clears `isCreateMultiPlayOnly` on the
`AssetEnvironmentGeometryParam` rows 99230 to 99232 so the mist shows in
single-player).
FogRando never emits showsfx for its own grey barriers, and
`InjectShowSfx` skips them for the same reason: an init would overlay the
white mist on the grey wall.

### Mist size

The gate asset has no mesh (every `AEG099` fog model is an empty FLVER with
only its dummy 101): what the player sees is the mist SFX, a flat plane
centred on the gate's X, rising from its origin, whose size is fixed by the
SFX and not by the doorway. A mist wider than the opening spills into
whatever open space lies beside it (a niche, a neighbouring arch); behind
solid wall it stays hidden. Measured sizes (width x height, metres):

| Gate | Mist | Size | Source |
|------|------|------|--------|
| golden, showsfx | sfx 3 | 5 x 7 | `f000000003.fxr` (78 vanilla gates, the door size) |
| golden, showsfx | sfx 4 | 7.5 x 17 | `f000000004.fxr` (19 vanilla gates) |
| golden, showsfx | sfx 16 | 8 x 13 | `f000000016.fxr` |
| golden, showsfx | sfx 5 (default) | 12 x 12 | `f000000005.fxr` (40 vanilla gates) |
| `AEG099_230` | SFX 806760 | 5 x 8 | mesh `s80061.flver` |
| `AEG099_232` | SFX 806762 | 6 x 6 | mesh `s80062.flver` |
| `AEG099_231` | SFX 806761 | 15 x 15 | mesh `s80063.flver` |

All live in `sfx/sfxbnd_commoneffects.ffxbnd.dcx`. The grey sizes are the
vertex extents of the meshes the three grey SFX reference (their FXRs
differ only by that mesh id). The golden sizes are the plane dimension
pair the four FXRs share at the same place in their layout (sfx 7, 8 and
1540 have another layout and were not read). The vanilla gate counts come
from the showsfx inits of a built seed (`dump_emevd_warps init --event
9005775`). To size a doorway, measure what fills it in vanilla: an
illusory wall's FLVER is the arch (`AEG027_157`: 4.56 m wide, centred).
Pick the smallest mist at least as wide as the opening. The loader accepts
only the measured golden ids (`MapSplitsLoader.MeasuredMistSfx`): an
unmeasured id might draw nothing.

The Enir-Ilim and Fort of Reprimand gates were placed before this table
and use `AEG099_231` and the default sfx 5; they were not re-checked
against it.

## Collision Guards

Both pipelines must check the injected fog names against the real fog.txt
gates before adding them, because FogMod keys entrances by `FullName =
Area + "_" + Name`, not by `Name` alone: the same asset-derived name (e.g.
`AEG099_002_9100`, `AEG099_002_9000`, ...) is legitimately reused across
dozens of unrelated maps. A real example: `AEG099_002_9100` already exists in
`fog.txt` at `Area: m35_00_00_00` (Subterranean Shunning-Grounds, entity
`35001850`) — a different map from the Enir-Ilim `AEG099_002_9100`
(`m20_01_00_00`, entity `20011960`), and not a conflict.

- **C#** (`MapSplitsInjector.Apply`): scopes the check to `(Area, Name)`,
  matching FogMod's `FullName` invariant exactly — `x.Name == fog.Name &&
  x.Area == fog.Map` against both `ann.Entrances` and `ann.Warps`. An earlier
  version compared `Name` alone across all areas and crashed on the
  `m20_01`/`m35` collision above; fixed to scope by area (see commit
  `5584c02`).
- **Python** (`inject_map_splits`): the parsed `FogData` has no per-entrance
  map field (only `ASide`/`BSide` zone names), so the map can't be checked
  directly. Instead it uses zone overlap as a proxy: an existing same-named
  fog is only treated as a collision if its `{aside.area, bside.area}` set
  intersects the new fog's `{aside, bside}` zones. Each injected fog is also
  registered into the lookup immediately, so later fogs in the same
  `map_splits.toml` are checked against earlier ones too (mirrors the C#
  side rechecking its own growing `Entrances` list). See commit `6252c0d`.

Both guards raise (`ValueError` / `InvalidDataException`) rather than
silently overwrite, since a real collision would mean two different physical
gates sharing an identity FogMod uses as a dictionary key.

## EnemyArea Split Mechanics

`SplitEnemyAreas` (in `MapSplitsInjector.cs`) optionally moves a subset of a
source `EnemyArea`'s enemies into a new `EnemyArea` named after the split
zone, so each half of a split map can carry its own scaling tier. It only
runs for zones with a non-empty `cols` list; `cols = []` is a documented
no-op. Enir-Ilim keeps it empty by design, not as a pending capture: once
the split is modeled via `drops_to` (see "Drops" above), the two zones never
occupy two separate DAG nodes in the same run (they're either the standalone
`enirilim` cluster, or merged together as one node), so they always share a
single tier and no EnemyArea partition is needed.

- **Prefixed vs unprefixed collision names**: `AnnotationData.EnemyLocArea.Cols`
  (the space-separated string on the *area*, e.g. `enirilim`'s Cols) stores
  map-prefixed names (`"m20_01_00_00_h001800"`), but
  `AnnotationData.EnemyLoc.Col` (the per-enemy field) stores the bare,
  unprefixed name (`"h001800"`). `map_splits.toml`'s `cols` list is
  unprefixed (`"h004400"`, ...); `SplitEnemyAreas` prefixes each entry with
  `zone.Map` before matching against the source area's `Cols` string, and
  compares the *unprefixed* set directly against `loc.Col` for the
  per-enemy pass.
- **Tier inheritance**: the new `EnemyLocArea` copies `ScalingTier` from the
  source area (`src.ScalingTier`) at split time — this is FogRando's own
  vanilla/inherent baseline tier used in `GameDataWriterE`'s scaling formula,
  not the DAG-assigned target tier. The tier that actually differentiates the
  two halves in play comes from `graph.json`'s `area_tiers` (computed
  per-zone by the Python DAG placement), applied afterwards via
  `ConnectionInjector.ApplyAreaTiers(ctx.Graph, ...)` (`InjectConnectionsPhase`, after
  `Graph.Construct`) — this overwrites `Graph.AreaTiers[zone]` for any zone
  name present in `graph.json`, including the new split zone once it exists
  as its own cluster.
- **Per-enemy reassignment guarded by `ActualArea`**: an enemy is moved
  (`loc.Area = zone.Name`) only when `loc.Map == zone.Map`, `loc.Col` is in
  the (unprefixed) col set, **and** `loc.ActualArea == zone.SplitFrom`.
  `ActualArea` is `(Area ?? AArea).Split(' ')[0]` (FogRando's own computed
  property): the guard ensures only enemies whose *current* effective area is
  still the untouched source zone get reassigned, not enemies FogMod has
  already routed elsewhere.
- **`MainMap`/`Groups` stay on the source**: the new `EnemyLocArea` only sets
  `Name`, `Cols`, and `ScalingTier`; it does not copy `MainMap` or `Groups`
  from the source. These fields (used by `GameDataWriterE` to build
  area-name -> map / area-name -> group lookups) are left unset on the split
  zone — a known simplification, not exercised by Enir-Ilim's split, which
  is a permanent no-op (`cols = []`) by design (see "The Enir-Ilim Instance").
- **Why missing tiers are safe**: if a synthetic zone somehow ends up without
  an entry in `Graph.AreaTiers` (e.g. `area_tiers` missing it in `graph.json`),
  FogRando does not throw. `GameDataWriterE`'s enemy-scaling loop looks the
  tier up with `TryGetValue` and only throws `"No tier for ..."` when
  `Feature.AllowUnlinked` is false (`GameDataWriterE.cs` ~L2126-2140); when
  true it just skips scaling for that entity instead. `AllowUnlinked` is set
  from `opt["crawl"] || opt["bossrush"] || opt["endless"]` (`Randomizer.cs:19`),
  and SpeedFog always sets `crawl = true` (`ConstructGraphPhase`,
  `BuildRandomizerOptions`), so this path is always the tolerant one for
  SpeedFog.

## The Enir-Ilim Instance

The Outer Wall climb is modeled with two synthetic fogs plus a `drops_to`
world-graph edge (see "Drops" above), which together produce two
overlapping clusters, academy-style: a standalone `{enirilim}` and a merged
`{enirilim_upper, enirilim}`. The DAG generator's zone-overlap check
(`used_zones` in `speedfog/generator.py`) makes them mutually exclusive per
run — only one of the two is ever wired into a given seed's DAG.

```
warp 20012020 (Outer Wall)
   |  enirilim (lower): Outer Wall + First Rise
   v
FOG 2 (synthetic, AEG099_002_9100, id 20011960)
   |  ASide=enirilim: exit only (ascending path)
   |  BSide=enirilim_upper: entry (ascending) + exit (reverse route, bside.exit)
   v
   enirilim_upper: Spiral Rise + Cleansing Chamber Anteroom
   |
   +--> FOG 1 (synthetic, AEG099_002_9101, id 20011961)
   |       ASide=enirilim_upper: exit (ascending) + entry (reverse route, aside.entry)
   |       BSide=enirilim_stairs: entry only; unused tail (Leda's plateau, lift,
   |                              Divine Gate, enirilim_stairs — excluded)
   |
   +--> drops_to = ["enirilim"]   <- physical one-way drop back down into enirilim,
            floods "enirilim" (and FOG 2's ASide exit) into the SAME cluster
------
AEG099_002_9000 BSide -> enirilim_radahn (final_boss)   <- unchanged, DAG-wired
```

- **Standalone `{enirilim}`**: entry = warp `20012020`, exit = FOG 2's ASide
  only. `enirilim_upper` is absent from this cluster entirely; nothing in
  the run reaches it. Picked whenever the DAG never routes a predecessor
  into FOG 2's BSide. Unaffected by the side-role grants below (both target
  `enirilim_upper` sides).
- **Merged `{enirilim_upper, enirilim}`**: **two entries**, both into
  `enirilim_upper` (`enirilim` is never an entry zone here: the only path
  into it, the `drops_to` edge, is a one-way drop *from* `enirilim_upper`,
  so `compute_cluster_fogs`'s unidirectional-incoming-edge check excludes
  it):
  - FOG 2's BSide ("arriving at the Spiral Rise") — the default ascending
    entry.
  - FOG 1's ASide ("before Leda's arena") — granted via `aside.entry = true`
    on FOG 1's `map_splits.toml` entry, for the reverse (descending) route.

  **Three exits**:
  - FOG 2's BSide ("arriving at the Spiral Rise") — granted via
    `bside.exit = true` on FOG 2's entry, so the reverse route can leave
    back down through the same doorway it arrived through going up.
  - FOG 2's ASide (`enirilim`, "climbing toward the Spiral Rise") — the
    default ascending exit, continuing down into `enirilim`.
  - FOG 1's ASide ("before Leda's arena") — the default ascending exit.

  FOG 2's BSide and FOG 1's ASide are thus each both an entry *and* an exit
  for `enirilim_upper` at once: the same physical doorway, independently
  redirectable in either direction (see "Side-role grants" under "File
  Format"), same as any FogRando sending gate even though physically they
  sit at fixed doorways.
- Both fogs stay one-way at their *default* roles (`unique` pattern): FOG
  1's BSide targets `enirilim_stairs`, which is never a graph entry (see
  below), so it's not reachable as an *entrance* from anywhere in the
  randomized run. The side-role grants add roles on specific sides; they
  never touch `enirilim_stairs`. Side-role grants affect `enirilim_upper`
  only: FOG 2 gets `bside.exit` and FOG 1 gets `aside.entry`.
- `[clusters.enirilim_9820]` in `zone_metadata.toml` declares
  `proximity_groups = [["AEG099_002_9100"], ["AEG099_002_9101"]]`: each gate
  is now both an entry and an exit candidate for the merged cluster, and
  without this constraint the DAG planner could pick an (entry, exit) pair
  that both resolve to the *same physical doorway* (a zero-length
  placement — entering and immediately exiting through the same gate). One
  fog_id per group is enough to cover both its `aside`/`bside` instances:
  `_filter_exits_by_proximity` (`speedfog/generator.py`) matches group
  members via `fog_matches_spec`, and a plain (unqualified) fog_id spec
  matches any zone.
- The same `[clusters.enirilim_9820]` block also sets
  `display_name = "Enir-Ilim Spiral Rise"`, distinguishing the merged
  cluster from the standalone `{enirilim}` cluster in the spoiler/racing UI
  (both would otherwise display the zone-derived "Enir-Ilim" via
  `_pick_display_name`). This is the general `[clusters.<id>] display_name`
  override (documented alongside `weight`/`exclude`/`proximity_groups`/
  `allowed_entries`/`allowed_exits` in `zone_metadata.toml`'s "Cluster-level
  traversal constraints" header, and in `docs/clusters.md`'s Output Format
  section), not an Enir-Ilim-specific mechanism.
- Each half keeps at least one Site of Grace.

**Entity IDs**: fog 2 is `AEG099_002_9100` / `20011960` (grey `AEG099_231`
model: not a boss-arena front; its name keeps the historical `AEG099_002`
prefix, see "Model choice" under File Format); fog 1 is `AEG099_002_9101` /
`20011961` (golden `AEG099_002`). Both copy the existing `AEG099_002_9000`
asset in `m20_01_00_00`.

**Sealed Leda tail**: `enirilim_stairs` (Leda's plateau onward) is excluded
from the cluster pool via `zone_metadata.toml`'s existing `exclude = true`
mechanism (`[zones.enirilim_stairs]`), not a map-splits-specific flag — see
"zone_metadata.toml pieces" below. Behind it, the vanilla "After Leda" fog
wall (`AEG099_002_9002`, entity `20011148`, `Tags: unused` in `fog.txt`,
ASide `enirilim` / BSide `enirilim_stairs`) is left physically in place by
FogMod (tagged `unused`, not `unused remove`), sealing the tail a second
time behind the synthetic fog 1. Leda and her ambush remain unreachable; no
startup-flag hack is needed to fake "Leda defeated" state (an earlier,
unmerged branch used flags `7625`/`4902` for this before the split existed —
superseded, see the design spec).

**Thorns removal**: FogMod itself *creates* an Outer Wall thorns barrier
(two assets, `AEG410_901`/`AEG410_905`, sharing `EntityGroup 20006662`) and
only disables it when flag 330 (Sealing Tree burned) is ON, which SpeedFog
keeps OFF. A `[[remove_entities]]` entry in `data/game_tweaks.toml`
(`m20_01_00_00 / 20006662`, `match_group = true`) removes it post-`Write` by
`EntityGroup` match via `VanillaWarpRemover`, since a FogMod-created asset has
no per-asset EntityID to key on before the write pass. See
`docs/vanilla-warp-removal.md` for the `match_group` mechanism.

**Fog-2 door**: a vanilla closed door blocks the passage at fog 2, before the
Spiral Rise stairs. The controlling flag is `20018540`, on door asset
`AEG417_012_0501` (ObjAct `20013540`, ObjActID `417012`), the same
model/ObjActID family as the `m20_00` Dancing Lion door. It has zero EMEVD
references: it's a pure ObjAct-driven door, found via the position -> MSB
objacts -> ObjAct flag shortcut in `docs/startup-flag-injection.md`. Forced ON
at map load via the `[[startup_flags]]` entry in `data/game_tweaks.toml` (see
commit `ef36403`). In-game confirmation that the door actually renders open is
still pending, part of the broader in-game validation pass.

**`zone_metadata.toml` pieces** (see `data/zone_metadata.toml` around
`[zones.enirilim]`/`[zones.enirilim_upper]`/`[zones.enirilim_stairs]`/
`[zones.belurat_stairs]`/`[clusters.enirilim_9820]`):

- `no_drop_to` cuts on `enirilim`: `belurat_enirilim` (drop into Belurat
  through a window, physically sealed since 2026-12-13 by the `[[barriers]]`
  entry `AEG099_230_9102`, `20011962`, a grey wall centered through the
  depth of the opening so the stonework hides its edges from both sides;
  validated in game with seed 20261217), `belurat_stairs`
  (treekindling-gated passage back), and `enirilim_stairs` (the excluded
  tail). These cuts keep both of the climb's clusters (standalone
  `{enirilim}` and merged `{enirilim_upper, enirilim}`) from spilling into
  Belurat or the sealed tail via flood-fill.
  `belurat_stairs` also cuts `no_drop_to = ["enirilim"]` in the reverse
  direction.
- `[zones.enirilim_stairs] exclude = true` — the tail must never surface as a
  playable cluster.
- `weight` on `enirilim` (2) and `enirilim_upper` (2) are placeholders
  pending playtesting calibration (comments in `zone_metadata.toml` call
  this out explicitly).
- `[clusters.enirilim_9820]` (declared right after `[zones.belurat_stairs]`,
  content-addressed by the merged cluster's zone set — see "Merged
  `{enirilim_upper, enirilim}`" above): `proximity_groups` and
  `display_name` overrides for the merged cluster specifically. If the
  underlying FogRando extraction ever changes and this ID stops matching,
  `generate_clusters.py` prints an "orphaned `[clusters.<id>]` declaration"
  warning naming it — re-derive the new ID from the cluster whose `zones`
  set is `{enirilim, enirilim_upper}`.

**Remaining in-game inputs** (per the design spec): none outstanding. The
yaw axis convention, formerly listed here as an open input, has been
validated in-game (see the `make_from` yaw convention under "File Format").
The `cols` partition between `enirilim` and `enirilim_upper` — which
`h00xx00` collision groups sit below vs. above the fog 2 plane — is no
longer needed either: now that the split is modeled via `drops_to` (see
"Drops" above and "EnemyArea Split Mechanics"), the two zones are never
separate DAG nodes in the same run, so `enirilim_upper.cols` stays `[]` by
design rather than pending capture.

## The Fort of Reprimand Instance

The Fort of Reprimand (Scadu Altus DLC tile `m61_49_43_00`) is the second
map-splits instance and the first on an open overworld tile rather than a
closed dungeon map: the fort's geometry belongs to `scadualtus`, the huge
excluded (type `other`) overworld area, with no fog gate of its own. It is
also the instance that experimented with giving a fog boundary to an
*orphan* fog.txt area: `scadualtus_edredd_boss` (Black Knight Edredd,
`DefeatFlag 2049430850`, `OpenArea: scadualtus`, no `Entrances` of its own).
That boss arena was later rolled back (see the post-mortem below); the
chapel is now a sealed tail behind FOG 2.

Two synthetic fogs carve a strictly one-way ascent through the fort, with no
merge or drop back down (unlike Enir-Ilim's `drops_to`, a reversed descent
route was explicitly rejected for this instance; see the design spec's
"Hors périmètre"):

```
scadualtus (overworld, excluded: type "other")
   |  FOG 1 (synthetic, AEG099_003_9100, id 2049431960)
   |  ASide=scadualtus: exit only
   |  BSide=reprimand: entry only
   v
reprimand (mini_dungeon, synthetic): Fort of Reprimand interior
   |  FOG 2 (synthetic, AEG099_090_9101, id 2049431961)
   |  BSide=reprimand: entry (default, filtered out) + exit (bside.exit grant)
   |  ASide=scadualtus_edredd_boss: exit (default), never used
   v
scadualtus_edredd_boss (existing fog.txt area): Black Knight Edredd's
chapel, SEALED TAIL (never played, like Enir-Ilim's Leda stairs)
```

FOG 2's sides are ordered boss-first (ASide = chapel) because the created
gate's front physically faces the chapel; the initial reprimand-first
ordering left the gate's interaction sides inverted in-game (found and
swapped during the 2026-07-22 playtest).

- **Cluster `{reprimand}`** (mini_dungeon): entry = FOG 1's BSide ("before
  the Fort of Reprimand"), exit = FOG 2's BSide ("before Knight Edredd's
  arena", the `bside.exit` grant). The swap gives FOG 2's BSide an
  unwanted default entry role (arriving at the chapel door inside the fort),
  which `[clusters.reprimand_77e7] allowed_entries` in `zone_metadata.toml`
  filters back out to keep the strict one-way ascent: one entry fog, one
  exit fog, no `proximity_groups` needed.
- **`scadualtus_edredd_boss` is a sealed tail**, not a cluster: with only
  FOG 2's default ASide exit role and no entry, the orphan area never forms
  a valid cluster and drops out of the pool automatically. A playable
  boss_arena there was attempted and rolled back (see the post-mortem
  below).

**Boss-side defeat gating (`BossDefeatName`)**: every vanilla fog side that
sits inside a boss area carries `BossDefeatName: area` in `fog.txt` (Grafted
Scion, Rellana's front AND back gates, ...): FogMod resolves it to the
area's `DefeatFlag` and prepends an `IfEventFlag(MAIN, ON, defeatFlag)` wait
to that side's fogwarp event, so the gate only becomes traversable outward
once the boss is dead. `MapSplitsInjector` mirrors the convention
automatically: any synthetic side whose area has `DefeatFlag > 0` gets
`BossDefeatName = "area"` (no TOML key needed). Without this, FOG 2's chapel
side compiled ungated and the player could leave before fighting Edredd (the
2026-07-22 playtest bug). `BossTrapName`/`BossTriggerName` are deliberately
NOT mirrored: they drive trap-flag locks and MSB trigger regions that only
apply to areas declaring those flags.

**Boss-side `main` tag**: the synthetic side into a boss area also gets the
`main` tag (unless the area already has a main-tagged side): FogMod resolves
a boss area's spawn point through its main entrance side
(`getMainSpawnPoint`), the universal convention on vanilla boss sides.

**Post-mortem: the Stake of Marika attempt (2026-07-22, rolled back)**. A
playable `scadualtus_edredd_boss` boss_arena cluster was implemented and
worked (entry/exit through FOG 2, defeat gating, enemy scaling), but its
Stake of Marika could never be calibrated in-game after four iterations,
and the marginal value of one more boss arena did not justify further
cycles. The mechanism-specific code (BossStakePatcher, the `stake_region`
key, `EnsureBossStakePos`/`Area.StakePos`/`StakeRadius`, the
`AddOverworldStakes` feature enable) was removed rather than left dormant:
unit-tested but never field-validated code reads as finished and invites
false confidence. What WAS established, for the next attempt:

- FogMod creates a stake per boss area when `shouldEditStake` passes:
  `BossTrigger > 0`, or `StakePos != null` with the `AddOverworldStakes`
  feature (which FogMod only enables for bossrush/endless). Placement is
  the area's main spawn point (hence the `main` tag above); the RetryPoint
  is named `"<area> stake"`.
- RetryPoint anatomy (see the `retrypoints` mode of
  `tools/dump_emevd_warps`): `EventFlagID` (activation flag),
  `RetryRegionName` (activation volume) and `UnkT08` (activation radius,
  ONLY used when no region is set: the region takes precedence). FogMod's
  BossTrigger-less fallback is flag 6001 (always on) + a cylinder region of
  radius `Area.StakeRadius > 0 ? StakeRadius : 150`, centered 50 below the
  stake, height 100.
- A cylinder centered on a stake AT a gate necessarily bleeds through the
  fog wall by its full radius; only a box can sit flush with a wall.
  Region box anchor convention (verified against Ainsel's vanilla retry
  box): X/Z centered on Position, Y bottom-anchored.
- UNRESOLVED when rolled back: even a wall-flush oversized box
  (130x100x64) was still reported misplaced in-game (part of the arena
  uncovered), suggesting another convention gap (Width/Depth axis mapping
  was the next suspect); and rescoping `EventFlagID` to the cluster's
  zone-tracking entry flag did not observably gate the respawn offer
  (either EventFlagID does not gate offer eligibility, or the test save
  carried a stale persistent 1050294xxx flag from a previous seed: these
  flags are reallocated per seed and persist in the save).
- The relevant git history: commits d4165b0 through 6253244 (creation, flag
  rescoping, StakeRadius, stake_region box, oversizing) and their review
  threads.

**Entity IDs**: FOG 1 is `AEG099_003_9100` / `2049431960` (~5.2m opening,
grey `AEG099_231` model: not a boss-arena front; its name keeps the
historical `AEG099_003` prefix, see "Model choice" under File Format); FOG 2
is `AEG099_090_9101` / `2049431961` (~1.0m opening, golden `AEG099_001`
model). Both copy the `AEG099_090_9000` "Shiny Item" asset already present
on `m61_49_43_00`, not an existing fog gate: `m61_49_43_00` has none to copy
the way Enir-Ilim's fogs copy `AEG099_002_9000`. This is FogRando's own
established idiom for `MakeFrom` gates on overworld tiles with no existing
fog to clone from, e.g. `fog.txt`'s own `AEG099_231_9500` on the Gravesite
Plain tile `m61_47_43_00` (`MakeFrom: AEG099_231 AEG099_090_9000 ...`).

**Enemy reassignment (`enemies`)**: the fort's interior enemies belong to
the `scadualtus` EnemyArea, which is never a DAG node (type `other`), so
without intervention they would stay at their vanilla DLC difficulty
regardless of the `reprimand` cluster's tier. `[[zones]] name = "reprimand"`
in `data/map_splits.toml` lists 13 entity names (derived from the MSB via
`game_inspect near`/`list-enemies`) that the `enemies` key (see "File
Format" above) reassigns to the new zone: 10 plain entries from
`scadualtus`, plus the gatehouse `c5401` trio as area-qualified
`scadualtus_high:` entries, since FogRando attributed those high-perched
soldiers to the overlapping Scaduview Cross area (their foglocations2
`AArea`), not to `scadualtus`. Excluded by design: the `c1000` NPC and the
crypt behind FOG 2 (Edredd's chapel mobs stay in `scadualtus`, a deliberate
boss-arena scaling decision, not an oversight).

**Spiritspring removal** (disabled since 2026-10-13, see below): a spiritspring on the neighbouring tile
`m61_49_42_00` (the ravine behind the chapel, roughly 80m below the fort)
lets the player jump straight up past both synthetic gates, bypassing the
fort's containment entirely. The jump behaviour lives in two MSB regions,
`MountJump` and `MountJumpFall`, at `(76.7, 303.2, 127.2)`, with `EntityID
0`: no flag or EMEVD can gate them (only springs built as `LockedMountJump`
support that), so `SpiritspringRemover`
(`writer/FogModWrapper/World/SpiritspringRemover.cs`) deletes both regions from
the MSB by proximity match (5m radius) post-`Write`, declared as a
`[[spiritspring_removals]]` entry in `data/game_tweaks.toml`. It only runs when
`reprimand` is present in the seed's `graph.json` `area_tiers` (the Fort of
Reprimand cluster is actually in this run's DAG), leaving other seeds'
`m61_49_42_00` untouched.

**Spring re-enabled (2026-10-13)**: the `[[spiritspring_removals]]` entry is
now commented out in `data/game_tweaks.toml`, so in seeds that include
`reprimand` the spring is no longer removed and the bypass described above is
no longer blocked. This is deliberate: reaching the spring and jumping past the
gates save only a little time, and keeping the shortcut rewards players who
know the trick. `SpiritspringRemover` and the loader are unchanged;
uncommenting the entry restores the removal.

**Capture-frame caution on overworld tiles**: this is the first map-splits
instance on an overworld tile, and it surfaced a capture quirk that
Enir-Ilim's closed map never hit: on `m60`/`m61` tiles, the Z sign of
in-game position captures proved unreliable PER POINT (X and height always
matched the MSB). FOG 2's capture and the spiritspring needed Z negated to
match the MSB (negating Z landed FOG 2's segment 16m from Edredd's MSB spawn
`(69, 396, -96)`, inside his chapel), while FOG 1's raw positive-Z capture
turned out to be the correct one and was tuned in-game from there. There is
no blanket conversion rule: verify every overworld capture against MSB
architecture with `game_inspect near` before trusting it, and expect to tune
in-game. When Z is negated, the `make_from` yaw convention from "File
Format" above flips: yaw `θ` becomes `180-θ`.

**`zone_metadata.toml` pieces** (see `data/zone_metadata.toml` around
`[zones.reprimand]` and `[clusters.reprimand_77e7]`):

- `[zones.reprimand] type = "mini_dungeon", weight = 2`: the override
  exists because `m61` maps are unknown to the type classifier and default
  to `other`, which the generator never picks (see "EnemyArea Split
  Mechanics" above for the same point about `scadualtus`'s own `other`
  type).
- The `reprimand` weight (2) is a placeholder pending playtesting, the same
  caveat as Enir-Ilim's.

**In-game validation status** (first playtest 2026-07-22): spiritspring
removal confirmed working (the removal has been disabled since 2026-10-13,
see above), FOG 2 position confirmed, FOG 1 repositioned and
FOG 2's sides swapped in-game (both folded back into `map_splits.toml`), and
the ungated chapel side fixed via the `BossDefeatName` mechanism above.
The boss arena was rolled back after the third playtest (see the
post-mortem above). Still pending: gate coverage with the final positions
(FOG 1 still being tuned in-game), effective scaling of the reassigned mobs
(including the gatehouse trio added as `scadualtus_high:` qualified entries
after the first playtest), and the two fort graces (76909/76910); see the
design spec's "Reste à valider in-game"
for the full list.

## The Frenzied Flame Proscription Instance

The Frenzied Flame Proscription (Subterranean Shunning-Grounds,
`m35_00_00_00`) is the third instance, and the first without a `[[zones]]`
entry: fog.txt already splits the area into `sewer_preflame` ("Above
Frenzied Flame Proscription", the descent on the beams, with a one-way
`To: sewer_flame`) and `sewer_flame` (the Proscription grace room, with a
`drop` to `deeproot_start`, then `deeproot`). Both are tagged `trivial`.
They formed no cluster before this instance: their only entry was the
vanilla Morgott barrier, a `door` fog that cluster generation skips. Two
synthetic gates give them an entry and an exit:

```
sewer_mohg (major_boss): Mohg, the Omen
   |  GATE 9102 (synthetic, AEG099_002_9102, id 35001960), at the Morgott barrier
   |  ASide=sewer_mohg: exit only, gated on Mohg's DefeatFlag 35000800
   |  BSide=sewer_preflame: entry only
   v
sewer_preflame -> sewer_flame (one-way descent): cluster sewer_flame_8d28
   |  GATE 9103 (synthetic, AEG099_002_9103, id 35001961), at the first illusory wall
   |  ASide=sewer_flame: exit only
   |  BSide=deeproot_start: entry (default), never used
   v
deeproot_start (excluded): SEALED TAIL, the drop down into Deeproot Depths
```

- **Cluster `sewer_flame_8d28`** (mini_dungeon, `{sewer_preflame,
  sewer_flame}`): one entry (gate 9102's BSide, "above the Frenzied Flame
  Proscription"), one exit (gate 9103's ASide, "at the illusory wall past
  the Frenzied Flame Proscription grace"). It displays "Frenzied Flame
  Proscription", the generator's pick from `sewer_flame`'s fog.txt text.
- **Mohg's second exit**: gate 9102's ASide joins `sewer_mohg_6f05`'s exits
  next to its front gate (still usable as an exit through
  `allow_entry_as_exit`). `MapSplitsInjector` gives it `BossDefeatName =
  "area"`, so FogMod's fogwarp event waits on flag 35000800 before the
  action button (checked in a built seed: event 1040290312 of m35 starts
  with `IfEventFlag(MAIN, ON, 35000800)`). During the fight, Mohg's vanilla
  back fog (`AEG099_001_9001`, entity 35001801, fog.txt `unused`) keeps the
  player in the arena: map event 35002849 still initializes common event
  9005812 on it (defeat flag 35000800, trap flag 35000801) in the output.
- **Scaling**: the zone's enemies (the 10 Frenzied Merchants `c3201_9000` to
  `c3201_9009`) belong to fog.txt's `sewer_flame` EnemyArea, which gets the
  cluster's tier from graph.json's `area_tiers`; no `enemies` list is needed.
  `sewer_preflame` has no EnemyArea of its own.

**The Morgott barrier (gate 9102)**: the sealed wall is the vanilla gate
`AEG099_002_9000` (entity 35001504, pose `(114.67, -304.30, -64.49)`, yaw
151.88), fog.txt "Morgott barrier in sewers", tagged `door` with `DoorCond:
leyndell_throne`. FogMod makes `door` entrances fixed world edges and writes
no fogwarp for them (`Graph.cs` ~L973, `GameDataWriterE.cs` ~L269), and
`classify_fogs` skips them, so the real gate cannot be redirected. Instead,
startup flag 35000504 (`data/game_tweaks.toml`) puts it in its vanilla
opened state: map event 35002504 disables asset 35001504 and ends, without
the Morgott seal SFX, when the flag is ON. Gate 9102 takes its X, Z and yaw,
at floor height: the barrier's origin (y -304.30) sits 0.8 m below the floor
and FogMod spawns arrivals at the gate's height, so the gate is raised to
-303.55 (FogRando's own `CustomSegments` gate nearby, the invasion point at
-303.5). It keeps the barrier's golden model (its ASide sits in a boss area,
FogRando's golden-for-boss-sides convention), so it gets its mist from
`InjectShowSfx`, with `sfx = 3` (5 m wide, see "Mist size"): the default sfx
5, 12 m wide, spilled into the neighbouring arches in game. The doorway's
width was not measured (the vanilla seal SFX 1540 has another layout, and no
asset fills the opening); 5 m assumes the sewer arch the wall gate measures,
4.56 m, and is owed an in-game look. Two alternatives were set aside:
stripping the `door` tag (a new override in both pipelines, no showsfx for
the real gate, whose ASide carries trap and trigger semantics written for a
fixed door), and deleting the asset from the MSB (vanilla events would keep
targeting a missing entity). FogMod's fixed `door` edge between `sewer_mohg`
and `sewer_preflame` stays in its graph next to gate 9102; it is harmless
(connections are injected per entrance, tiers come from `area_tiers`, and
seed builds run without "Already matched" errors).

**The illusory wall (gate 9103)**: two illusory walls stand between the
Proscription grace and the drop into Deeproot Depths, `AEG027_157_0503`
(entity 35001573, at `(132.13, -408.55, -86.64)`) and `AEG027_157_0504`
(entity 35001574, 20 m further), both yaw -30. Event 0 runs common event
90005525 (flag, asset) for each: when the flag is ON, the asset is disabled
(the wall is already broken). Startup flag 35000573 removes the first wall,
and gate 9103 takes its place: grey `AEG099_230`, whose 5 m mist covers the
4.56 m arch the wall filled (see "Mist size"). FogRando's own cut of this
corridor (`CustomSegments` `sewer_flame` in fog.txt, for its segmented
mode, sits just past the second wall) uses `AEG099_231`, whose 15 m mist
spilled into the niche left of the arch in game. Yaw 150. The wall and
FogRando's gate use -30, the same plane, but with -30 the gate's ASide
("front", see the yaw convention under File Format) faced the sealed
corridor while the grace room lies in the -30 direction: the cluster's only
exit would have listened on the wrong face. Yaw 150 puts the `sewer_flame`
ASide on the grace side (checked in a built seed). Keeping the wall in front
of the gate was rejected: an exit hidden behind an illusory wall would be
unreadable in a race. The second wall (flag 35000574) stays, behind the
gate.

**Sealed tail**: `deeproot_start` is excluded, so gate 9103's BSide never
forms a cluster. A playable "Deeproot from Proscription" entry (cluster
`{deeproot_start, deeproot}`, the root descent then Deeproot Depths) is
deferred: enabling it means removing the exclusion, forcing flag 35000574
(the second wall), calibrating the new cluster's weight, and accepting that
Deeproot Depths would then appear more often (two clusters hold `deeproot`).

**Entity IDs**: gate 9102 is `AEG099_002_9102` / 35001960 (golden
`AEG099_002`), gate 9103 is `AEG099_002_9103` / 35001961 (grey `AEG099_231`,
its name keeps the `AEG099_002` prefix, see "Model choice" under File
Format). Both copy the barrier asset `AEG099_002_9000`, present in the m35
MSB; the startup flag disables the original only.

**`zone_metadata.toml` pieces** (see `data/zone_metadata.toml` after
`[zones.reprimand]`):

- `[zones.sewer_preflame]` and `[zones.sewer_flame]`: `type =
  "mini_dungeon"`; the `trivial` tag would classify them `other`, which the
  generator never picks.
- `[zones.sewer_flame] no_drop_to = ["deeproot_start"]`: the flood-fill stops
  at gate 9103 instead of merging Deeproot Depths into the cluster.
- `[zones.deeproot_start] exclude = true`: the sealed tail above.
- `[clusters.sewer_flame_8d28] weight = 2`: a placeholder pending playtests.
  If the FogRando extraction ever changes this id, `generate_clusters.py`
  prints an orphaned `[clusters.<id>]` warning; re-derive it from the cluster
  whose `zones` set is `{sewer_preflame, sewer_flame}`.

**Validation status** (2026-12-10): a first in-game look showed both mists
spilling past their openings (sfx 5 and `AEG099_231` then), fixed by the
sizes above and owed a second look. Offline, seeds built from the data: m35
Event 0 sets flags 35000504 and 35000573 at its head, before the
initializations of event 35002504 and of the wall events; showsfx is
initialized for 35001960 with sfx 3 and not for 35001961 (`AEG099_230`,
`AssetSfxParamRelativeID` 0, its model declared in the MSB); both gates sit
at their poses in the MSB, next to the original barrier and wall (FogMod
adds its usual twin asset to each gate, as for the other instances); the
faces are right (gate 9103's `front` SpawnPoint and its exit bloodstains on
the grace side, gate 9102's `back` SpawnPoint on the descent side, both
gates' SpawnPoints at y -303.5 and -408.5); gate 9102's ASide fogwarp waits
on 35000800. Owed in game: the barrier and the first wall are gone; arriving
through gate 9102 puts the runner on the floor of the descent (if not,
adjust the `make_from` height); each mist covers its opening without
spilling beside it, and each gate answers from the expected side; Mohg's
back exit opens only after his defeat; the merchants scale to the cluster's
tier; the Proscription grace works.

## Godrick's Rear Exit

The golden fog `AEG099_002_9104` (`10001960`) fills the doorway
between Godrick's arena and the throne room. The door's ObjAct flag
`10008540` is set at map load. The door is 3.55 m wide and the fog
uses the 5 m mist (SFX 3). The arena side faces the fight and
`MapSplitsInjector` gives it the boss defeat condition `10000800`.
The generator can use the rear fog as a second exit of the Godrick
cluster.

## The Temple of Eiglay Upper Lift

The golden fog `AEG099_003_9105` (`16001973`, `m16_00_00_00`) stands in
the upper lift arch behind Godskin Noble's arena, before the balcony forks
toward the exterior (opening about 4.3 m, 5 m mist, SFX 3). Its
`volcano_temple` ASide is a boss side, so `MapSplitsInjector` gates it on
Godskin Noble's defeat flag `16000850`. The lift lever lies beyond the fog;
the lower lever still calls the lift. `exit_only = true` keeps its
`volcano_posttemple` BSide out of the DAG entry pool, and
`[zones.volcano_temple] no_drop_to = ["volcano_posttemple"]` cuts the
world link, so the Godskin Noble cluster shrinks to the temple (previously
it flooded into the rest of the Volcano Manor) and gains the lift as a third
exit, beside its two arena gates.
The band weights moved from the cluster key to `[zones.volcano_temple]`,
which survives the cluster id change. Validated in game with seed
20261216.

## The Leyndell Sanctuary Barriers

In both Leyndells (`m11_00_00_00` and the ashen `m11_05_00_00`), the
central arch from the Queen's Bedchamber area down into the Erdtree
Sanctuary is sealed by the grey barrier `AEG099_230_9100` (`11001960` and
`11051960`, same `make_from` in both maps: the arch's span lies along the X
axis, and the 5 m grey mist covers its center while leaving the lateral
paths open). `[zones.leyndell_bedchamber]` and
`[zones.leyndell2_bedchamber]` cut the matching links (`no_drop_to` the
sanctuary zones), so the Godfrey and Gideon arenas leave the legacy
dungeon clusters. Those clusters offered no exit in the arenas, so walking
in was a confusing dead end for players; the arenas now appear only as
their own major_boss clusters. The legacy clusters keep their weight (2.5,
on the new cluster ids `leyndell_10b5` and `leyndell2_43aa`): the arena
visit was never part of their route. Validated in game with seed 20261216.

## The Ordina Instance

`ordina` (`m60_48_57_00`, display name "Ordina, Liturgical Town") is split
from `snowfield` with no physical entrance gate: the `[[arrivals]]` entry
`1048571960` spawns the player on the south approach, facing the stairs.
Its exit is the vanilla sending gate warp `15002600` (asset `1048571500`),
whose open `snowfield` source the arrival moves into `ordina`; the
gate's Haligtree arrival stays available to the graph (see
`docs/opensplit-overrides.md`).

`OrdinaEvergaol` (`writer/FogModWrapper/World/`) does the rest, only when
`ordina` is in the seed's `area_tiers`:

- `PreserveVanillaEvents` (`LoadInputsPhase`): removes events `1048572300`
  (entering the evergaol) and `1048572350` (puzzle completion, return to
  town) from FogMod's event config, whose `ForceUnlinked` would otherwise
  disable their constructors (their warps have no randomized destination),
  and clears FogRando's `ordinagate` customization on the sending gate's
  template (common event `90005605`). That customization sets the gate's
  required flag to the puzzle completion flag; vanilla passes 0, so the gate
  works as soon as the player reaches it, through the puzzle or the Ordina
  Skip.
- `PatchMap` (`ModDirPhase`): pins the parent tile `m60_12_14_02` into the
  mod dir (`VanillaMapPinner`), gives its perimeter asset
  `m60_48_57_00-AEG110_009_2000` its own entity id `1048571390` (taken out
  of the evergaol asset group `1048576300`, which vanilla toggles on entering
  and leaving the evergaol; the statues stay in it) and enables it from the
  map's event 0, so the wall stands in both town states. It then rewrites
  the completion event: the four `IfEventFlag` checks on the flame flags
  `1048570370`-`1048570373` become one `IfCountEventFlags(... >= 2)`, so any
  two lit statues of the four solve the puzzle (refused if the vanilla checks
  are not found).
- `PatchInscription` (`ModDirPhase`'s all-language menu binder pass, shared
  with the run complete banner): rewrites the entrance inscription
  (EventTextForMap `60100`) in the 15 game languages, each text adapting the
  game's own wording ("Light two of the four figures in the evergaol").

In game: the landing and the perimeter on arrival, the inscription; the
first flame leaves the player in the evergaol, the second breaks the seal and
returns them to town; death during the puzzle allows re-entry; on a fresh
character, the sending gate is reachable through the Ordina Skip. Validated
in game with seed 20261213 (a short Chapel, Ordina, Godrick route: three
layers, one path, `zones = ["ordina"]`, `stormveil_godrick` as the only final
boss candidate, item randomizer and care package off).

## The Sellia Instance

The `caelid_sellia` mini-dungeon covers three adjacent tiles. On
`m60_49_39_00`, it uses the town side of Nox Duo's existing front fog
(`AEG099_002_9000`, entity `1049391800`). Nox Duo keeps the arena side.
The synthetic waygate `1050391960` sits inside Church of the Plague on
`m60_50_38_00`, between the Site of Grace and the statue. Its interaction
and return point are on the grace side. The tagged EnemyLocs in
`m60_49_39_00` and `m60_50_39_00` use Sellia's tier.

`SelliaSeals` sets `1049390200`, `1049390201`, `1050390200` and
`1050390201` in their owning map constructors when Sellia is selected.
The third flag mirrors the first brazier's state on the east tile. It is
set directly because the brazier event skips its flag writes when its
own flag is already set. The wrapper ships the two seal tiles' EMEVDs
before applying the flags.

Generate the validation route with `tools/sellia_validate.toml`. Seed
`20261214` enters through the Nox fog and exits through the waygate.
Seed `20261217` takes the reverse route. Check the seals, the waygate
landing and the traversal on a fresh character.

## Reference points

- `data/map_splits.toml`: source of truth for the supplement (zones, fogs,
  barriers, arrivals), header comment cross-references this doc and the
  design spec.
- `tools/generate_clusters.py`: `load_map_splits`, `inject_map_splits`,
  `_validate_map_splits` (required-key checks, including the `entry`/`exit`
  side-role booleans, `exit_only`, barriers and arrivals),
  `apply_map_splits_side_roles` (side-role grants and `exit_only`, called
  from `main()` right after `classify_fogs`), `classify_fogs`
  (`is_unique` branch), `KEY_ITEMS` (`treekindling`), `build_world_graph`/
  `generate_clusters` (`drops_to` flood-fill).
- `speedfog/generator.py`: `used_zones` zone-overlap check that makes the
  standalone/merged Enir-Ilim clusters mutually exclusive per run;
  `_filter_exits_by_proximity`/`fog_matches_spec` (`speedfog/clusters.py`)
  for how `proximity_groups` fog_id specs match both a gate's `aside` and
  `bside` instances.
- `tools/extract_fog_data.py`: `apply_map_splits` (arrivals, waygates and
  fog side reassignments in `fog_data.json`).
- `writer/FogModWrapper.Core/MapSplitsLoader.cs`: TOML reader (`SplitZone`,
  `SplitFog`, `SplitBarrier`, `SplitArrival`, `SplitWaygate` records).
- `writer/FogModWrapper/FogGraph/MapSplitsInjector.cs`: `Apply` (Areas/Entrances,
  `BossDefeatName` mirroring for boss-area sides, barriers, arrivals),
  `SplitEnemyAreas` (EnemyArea split), `InjectShowSfx` (fog-wall mist).
- `writer/FogModWrapper/World/OrdinaEvergaol.cs`: Ordina's vanilla events,
  sending gate requirement, perimeter, two-flame threshold and inscription.
- `writer/FogModWrapper/World/SpiritspringRemover.cs`: spiritspring region removal
  driven by game_tweaks `[[spiritspring_removals]]`, gated on the required
  zone's presence in `area_tiers`.
- `writer/FogModWrapper/World/VanillaWarpRemover.cs`: `MatchGroup` removal path.
- `data/game_tweaks.toml`: `[[remove_entities]]` (Enir-Ilim thorns),
  `[[spiritspring_removals]]` (Fort of Reprimand, entry commented out since
  2026-10-13) and `[[startup_flags]]` (Enir-Ilim door 20018540, Frenzied
  Flame Proscription barrier 35000504 and illusory wall 35000573, Godrick's
  rear door 10008540) sections used by the map-splits instances above.
- `data/zone_metadata.toml`: `[zones.enirilim]`, `[zones.enirilim_upper]`,
  `[zones.enirilim_stairs]`, `[clusters.enirilim_9820]`; `[zones.reprimand]`,
  `[clusters.reprimand_77e7]`; `[zones.sewer_preflame]`, `[zones.sewer_flame]`,
  `[zones.deeproot_start]`, `[clusters.sewer_flame_8d28]`; `[zones.volcano_temple]`;
  `[zones.leyndell_bedchamber]`, `[zones.leyndell2_bedchamber]`,
  `[clusters.leyndell_10b5]`, `[clusters.leyndell2_43aa]`; `[zones.ordina]`;
  `[warps."15002600"]`.
- `reference/fogrando-src/GameDataWriterE.cs`: `MakeFrom` gate creation
  (~L256-262), enemy scaling / `AreaTiers.TryGetValue` (~L2126-2140).
- `reference/fogrando-src/AnnotationData.cs`: `EnemyLocArea`, `EnemyLoc`
  (`ActualArea`).
- `reference/fogrando-src/Randomizer.cs:19`: `Feature.AllowUnlinked` derived
  from `crawl`/`bossrush`/`endless`.
- `docs/superpowers/specs/2026-07-20-enirilim-split-synthetic-fogs-design.md`:
  design rationale, topology, in-game capture notes (French). Local working
  file, not tracked in git (absent from a fresh clone).
- `docs/superpowers/specs/2026-07-21-fort-reprimand-map-splits-design.md`:
  design rationale, topology, the overworld capture-frame investigation
  (French). Local working file, not tracked in git (absent from a fresh
  clone).
- `docs/superpowers/specs/2026-12-10-frenzied-flame-proscription-design.md`:
  design rationale and the game-data findings. Local working file, not
  tracked in git (absent from a fresh clone).
- `docs/startup-flag-injection.md`: methodology used to find the fog-2 door
  flag (`20018540`); table of every startup flag, the Proscription's two
  included.
- `docs/vanilla-warp-removal.md`: `match_group` removal mechanism.
