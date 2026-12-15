# Death Markers at Exit Gates

Bloodstain visual markers placed near the exit gates of the DAG: fog gates and
warps (return portals, sending gates, coffins and the other fog.txt `Warps`).
Implemented in `writer/FogModWrapper/Racing/DeathMarkerInjector.cs`.

## Configuration

```toml
[run]
death_markers = true   # default: true
```

When `death_markers = false`, Python sets `death_flags = {}` in graph.json and
no bloodstain assets or EMEVD events are created.

## Mode

Requires death flags from the racing mod (`death_flags` non-empty in graph.json).
When `death_flags` is empty, no bloodstains are placed.

Each cluster gets 3 event flags (low/med/high) allocated in graph.json.
Bloodstains appear only when the racing mod sets these flags based on real-time
death counts from other players.

| Flag | Threshold | Bloodstains visible per gate |
|------|-----------|----------------------------|
| low  | 1+ deaths | 1                          |
| med  | 3+ deaths | 2 (cumulative)             |
| high | 5+ deaths | 3 (cumulative)             |

Each death flag controls 1 bloodstain at every **exit gate** leading to the
cluster (the fog or warp the player sees before entering the dangerous zone).
Entrance gates inside the destination zone do not receive bloodstains.

EMEVD events wait for the flag (`IfEventFlag(MAIN, ON, ...)`) then activate assets.
One event per (flag, map) pair, registered via `InitializeEvent` in event 0.
Event IDs allocated from base 755862100.

## Visual

Each exit gate gets up to 3 bloodstain markers in a 120-degree arc on the
approach side (1.5-3m from the gate's anchor asset). The visual is the vanilla bloodstain decal model
(`AEG099_090`, an invisible anchor) with `CreateAssetfollowingSFX(entity, 100, 42)`
for the red glow effect. Positions are deterministic: PRNG seeded on the anchor asset's
entity ID.

## Architecture

Two-phase injection per map, running after FogMod's `Write()`:

1. **MSB phase**: clone a nearby vanilla asset per exit gate, retarget it
   to `AEG099_090`, and detach its visibility groups (all-zero, see below)
2. **EMEVD phase**: dedicated events per (death_flag, map) pair, registered
   via `InitializeEvent` in event 0

## Key Concepts

### Anchor Resolution

A connection names its exit gate by FullName, `{map}_{name}`. For a fog gate
the name is the gate asset's part name. For a fog.txt warp the name is the
warp's ID, which is the entity ID of its **arrival region**, not of an asset:
Ordina's sending gate is warp 15002600 (a spawn point in the Haligtree) while
its asset is 1048571500; the Stormfoot Catacombs return portal is warp 30022840
while its asset is 30021840. Until 2026-12 the injector only looked assets up
by part name or by an entity ID equal to the name, so no warp exit ever had
markers (about 18% of all connections over
75 seeds: return portals, sending gates, coffins, horned remains, gaol returns).

`GateGeometry.FindGateAsset` resolves the anchor in order:

1. the asset whose part name is the gate name (fog gates);
2. the asset whose entity ID is the gate name;
3. for a warp built by FogMod (`MakeFrom`: the Caria Manor, Redmane, Shaded
   Castle and Castle Sol sending gates, and map-splits `[[waygates]]`), the
   asset of the `MakeFrom` model at the `MakeFrom` position. FogMod gives it
   an entity ID from its own counter, so only the model and the position
   identify it (GameDataWriterE.cs L634-676);
4. for any other warp, the asset whose entity ID is the warp's `Location`.
   Some overworld `Location` assets only exist in an LOD parent of the warp's
   small tile: Radahn's return portal (warp in `m60_52_38_00`, asset in
   `m60_13_09_02`), Fire Giant's "Burning the Erdtree" warp (`m60_13_13_02`),
   Ordina Evergaol's return (`m60_24_28_01`). When the small tile does not hold
   it, `DeathMarkerInjector` searches the `_01` then the `_02` parent
   (`GateGeometry.ParentTiles`), as FogMod's `getAssetLocation` does, and
   moves the position into the small tile's coordinates
   (`GateGeometry.TileOffset`: a level L tile spans 2^L small tiles of 256 m
   and is centered 128 m (`_01`) or 384 m (`_02`) in; heights and rotations do
   not change). The markers are placed in the small tile, logged as
   `Gate '<name>' anchored on asset <id> of <parent>`.

`GateGeometry.BuildWarpAnchorLookup` reads `Location`, `MakeFrom` and the
return portal front (below) from `ann.Warps`, after `MapSplitsInjector` added
its waygates and arrivals. `DeathMarkerInjector.Inject` builds it only past the
death flag check, so a seed without markers never parses those fields (a
malformed one throws). A gate with no anchor logs `Gate asset '<name>' not
found` and gets no markers.

### Visibility: SFX, not the asset model

The visible part of a marker is the `CreateAssetfollowingSFX` red glow, not
the `AEG099_090` anchor model. Production evidence (2026-07-22 survey of
built seeds): every placed bloodstain ships with all-zero DrawGroups AND
all-zero DisplayGroups, and the markers render fine on every map, the same
way FogMod's own fog gates (all-zero DrawGroups) are made visible by their
`showsfx` mist. An earlier design tried to copy DrawGroups from the nearest
MapPiece (`GetDrawGroupsAtPosition`/`ApplyDrawGroups`); the save/restore
choreography below silently clobbered those writes from day one (clones
aliased the base asset's arrays, and the post-batch restore reset them), so
zero groups is both the historical and the intended profile. The machinery
was removed once the aliasing was understood.

What DOES matter is a **restrictive inherited `DisplayGroups`**: the clone
starts as a copy of the nearest vanilla asset, and when that asset is an
interior prop with a display-cell mask (hit at Fort of Reprimand's chapel,
`m61_49_43_00`, mask `0x10`), the marker and its SFX are display-culled
outside that cell. `DetachVisibilityGroups()` therefore gives every clone
its own `Unk1` with all-zero group arrays (scalar display-condition fields
and CollisionMask values preserved).

This all-zero profile is only safe for SFX-visible clones (an `Asset` part
whose visible glow comes from a following SFX, not its own model), so
`MsbHelper.DetachVisibilityGroups` stays Asset-only. A part rendered
through its own model, such as the Halloween ambient spawns' cloned enemy
chr, uses `MsbHelper.CopyVisibilityGroups` instead: it un-aliases the
clone's `Unk1` the same way, but copies the clone source's
`DrawGroups`/`DisplayGroups` values rather than zeroing them, since an
all-zero profile would risk making the chr invisible under a restrictive
mask. See [plugins/halloween-ambient.md](plugins/halloween-ambient.md).

### DeepCopy Shallow Array Bug

SoulsFormats' `MSBE.Part.Asset.DeepCopy()` aliasing, verified empirically
against the shipped `writer/lib/SoulsFormats.dll` (2026-07-22 review probe):

- `EntityGroupIDs`: cloned by `Part.DeepCopy` itself. Safe to edit on clones.
- `Unk1.DrawGroups`/`Unk1.DisplayGroups`: ALIASED (`UnkStruct1.DeepCopy`
  only clones `CollisionMask`). Editing them on a clone corrupts the base
  (for fog gates this caused "visible from far, disappears when
  approaching"), and restoring the base's arrays after a clone batch resets
  every clone that still aliases them (this is what silently made the old
  `ApplyDrawGroups` a no-op). `DetachVisibilityGroups()` replaces each
  clone's `Unk1` outright to break the aliasing.
- `UnkPartNames`: NOT aliased in practice, through a quirk: `Asset.DeepCopyTo`
  contains an unqualified `UnkPartNames = (string[])UnkPartNames.Clone();`
  that reassigns the SOURCE's array, so after every `DeepCopy` the clone
  holds an array the base no longer references. Nulling it on clones is
  safe; no save/restore is needed (an earlier version restored it
  defensively based on the wrong aliasing assumption).
- `UnkT54PartName`: a plain string reference; strings are immutable, so
  reassigning it on a clone can never affect the base.

### Entity ID Allocation

FogMod allocates entity IDs from a single counter starting at 755890000
(`FOGMOD_ENTITY_MIN`), shared across Assets, Enemies, Players, and Regions.
Bloodstain entity IDs start at 755900000 (`SpeedFogIds.DeathMarkerEntityBase`),
above FogMod's range, avoiding collisions without needing to scan MSBs.

Maps are processed in parallel (independent MSB/EMEVD files), so entity IDs and
event IDs are pre-partitioned per map by `PlanAllocations()` in map order: one
entity ID per spec, one event slot per distinct death flag. Within a map, the
markers take the IDs and part names in spec order, the specs without a warp
anchor (fog gates) before the others (`CollectExitGatesByMap`), so a map's fog
gate markers keep the IDs and names they would have without its warp exits.
Specs skipped at injection time (missing gate assets) leave unused gaps in the
map's block; the IDs stay deterministic regardless of thread scheduling. The
event budget (`SpeedFogIds.DeathMarkerEvents`) is checked upfront against the
summed upper bounds.

### Position Offsets (ASide/BSide)

Each fog gate in `fog.txt` has two sides: **ASide** (the zone in the gate model's
facing direction, based on Y rotation) and **BSide** (the opposite zone). The
bloodstains are placed on the side where players approach from, which depends on
the connection direction:

- **Exit gates** (the only gates receiving bloodstains): approach from `exit_area`.
  If `exit_area` matches ASide.Area, bloodstains are placed at 180 degrees from
  facing (the ASide player stands opposite the ASide warp region). If BSide.Area,
  at 0 degrees (facing direction).
- **Warps** do not follow the side rule: a warp is used from its asset's
  front, so the arc sits at 0 degrees, along the asset's rotation (yaw 0 is +Z,
  FogRando's `moveInDirection`). The evidence covers two kinds: FogRando puts
  the arrival of a `MakeFrom` sending gate 2 m along the asset's rotation, and
  gives a return portal's arrival `oppositeRotation(asset)` (GameDataWriterE.cs
  L634-662, L698-713), and the survey below backs the return portals. For the
  other warps (vanilla sending gates `AEG099_510`, coffins `AEG237_018`, horned
  remains `AEG237_062`, graces `AEG099_060`, shiny items `AEG099_090`) the same
  front is assumed, not measured; graces and shiny items look the same from
  every side, and FogRando's one rule for another interactive object, a chest,
  uses the other side (activation region at `moveInDirection(chest, rot, -0.5)`,
  GameDataWriterE.cs L2855). The 8 return portals whose ASide has a `CustomWarp`
  (fog.txt comments "Rotated", "Back from boss"...) replace that arrival
  rotation by the `CustomWarp` yaw, so their front is that yaw plus 180
  (`WarpAnchor.FrontYaw`, `GateGeometry.ArcCenterDeg`).

  Offline survey (2026-12-15) of the 62 vanilla return portals whose map holds
  the boss at entity `{AA}{BB}0800` (vanilla `Location` assets and enemies read
  with `game_inspect`): the boss lies within 45 degrees of the front for 45,
  within 90 for 51. The first draft put the arc at 180 degrees (the side rule),
  which pointed away from the boss for 45 of them. The 9 portals with the boss
  more than 90 degrees off and more than 6 m away are mostly catacombs, where
  the boss can start on a far dais while the portal sits mid-arena:
  `m30_04` (178 deg, 21 m), `m30_16`, `m34_13`, `m30_01`, `m30_11`, `m30_02`,
  `m30_00`, `m30_03`, `m31_19`.

`GateGeometry.BuildGateSideLookup()` builds a mapping from gate FullName to
(ASideArea, BSideArea) using `ann.Entrances` and `ann.Warps` from fog.txt. This
is passed to DeathMarkerInjector, which calls `GateGeometry.ResolveIsASide()`
per gate (the gate-parsing/side/arc helpers were extracted from
DeathMarkerInjector into `GateGeometry` so other injectors, e.g. the
Halloween ambient spawns, can reuse them; see
[plugins/halloween-ambient.md](plugins/halloween-ambient.md)).

Bloodstains are spread across a 120-degree arc on the approach side, split into
3 x 40-degree sectors. Each bloodstain gets a random angle within its sector and
a random radius (1.5-3m).

Several exits can share one anchor: fog.txt gives an evergaol's entry warp and
its return the same stone as `Location` (10 evergaols and Ordina's), likewise
the Fell Twins' and Fortissax's entry and return warps, and the Grand Lift of
Rold's two destinations one lift. Drawn separately, their markers would land
on the same three spots. An arc is one anchor asset (position, yaw, seed) and
one arc center; the n exits sharing one split it into 3n sectors, tier t of
exit i in sector t*n + i (`DeathMarkerInjector.PlanMarkerPositions`), and a
lone exit keeps its 3 sectors and its positions. The case is latent today: no
cluster of `clusters.json` has both warps of such a pair among its exits (only
Ordina Evergaol's return and the Fell Twins' entry are exits at all).

Offsets are computed in local space (relative to the gate's facing) then rotated
to world space by the gate's Y rotation. If a gate is not found in the fog.txt
lookup, the default placement is BSide (0 degrees, the facing direction).

## Known Limitations

- **Maps without MapPieces** (e.g., Roundtable Hold / m11_10): skipped entirely.
  These maps lack the geometry needed to determine correct DrawGroups, and no
  DrawGroup value tested produces visible bloodstains. Future work could investigate
  alternative visibility mechanisms for interior maps.

- **Warp exits in game**: the side and the spacing of the markers are still to
  be checked in game (owed since 2026-12-15) at a sending gate (`AEG099_510` is
  a large model: the 1.5-3m radius may fall inside it), at a return portal (one
  survey outlier among them: Stormfoot Catacombs, `m30_02`), at Radahn's
  return portal (anchored through its LOD parent tile), and at a coffin and a
  horned remains, whose front is assumed (see Position Offsets).
  Markers in front of a return portal show as soon as their death flag is set,
  during the boss fight, before the portal itself appears (the same timing as
  a boss arena's exit fog).

## Data Flow (racing integration)

```
Python (graph_export.py)           graph.json              C# (DeathMarkerInjector)
------------------           ----------              ------------------------
Allocate 3 flags/cluster --> death_flags: {           Read death_flags
                               "cluster_1": [X,Y,Z]  Map connections -> cluster
                             }                        Place 1 bloodstain per (gate, tier)
                                                      Create EMEVD event per (flag, map)

Server (speedfog-racing)     WebSocket                Mod (speedfog-racing)
------------------------     ---------                ---------------------
Aggregate deaths/zone   --> DeathCounts { counts }    Lookup death_flags for node_id
On player death:            broadcast to all mods     Apply thresholds (1/3/5)
  attribute_deaths()                                  set_flag(low/med/high, on/off)
                                                          |
                                                          v
                                                      EMEVD event fires
                                                      Bloodstains appear in-game
```

## Pipeline Position

Called from `ModDirPhase`, after the text themes and before the Halloween
ambient pass and `RebirthInjector`. Must run after FogMod's `Write()` since it reads
FogMod-generated MSBs and EMEVDs.
