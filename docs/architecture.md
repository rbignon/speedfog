# SpeedFog Architecture

**Date:** 2026-02-02 — **Updated:** 2026-04-28
**Status:** Active

SpeedFog generates short randomized Elden Ring runs (~1 hour) with a controlled DAG structure.

## Overview

```
Bootstrap (one-time)              Per-seed generation                         Output
────────────────────              ───────────────────                         ──────
FogRando ZIP ─┐
ItemRando ZIP ├──► tools/bootstrap.py ───────┐
ModEngine 2 ──┘                              ├──► data/packaging/
                                             ├──► data/mods/speedfog/
                                             ├──► data/clusters.json
                                             └──► writer/*/publish/

config.toml + data/clusters.json ───► speedfog ───► graph.json
                                           │
                                           ├──► ItemRandomizerWrapper ──► mods/itemrando/ (optional)
                                           │          RandomizerCommon.dll
                                           │
                                           ├──► FogModWrapper ───────────► mods/fogmod/
                                           │          FogMod.dll
                                           │          merges itemrando when present
                                           │
                                           └──► copy data/mods/speedfog/ + data/packaging/
                                                generate modengine2/config_speedfog.toml

Final built seed: seeds/<seed>/ with mods/, modengine2/, launchers, backups/, logs/.

StaticModBuilder runs during bootstrap as a separate process using the SoulsFormatsNEXT
submodule. Its output lands in data/mods/speedfog/ and is copied verbatim into each seed
as its own ModEngine 2 mod.
```

**Key insight**: SpeedFog reuses 100% of FogRando's game writer (`FogMod.dll`) and optionally 100% of Item Randomizer's writer (`RandomizerCommon.dll`). We only generate the graph connections and item config differently.

## Components

### Python Package (`speedfog/`)

Generates a balanced DAG of zone connections.

| Module | Purpose |
|--------|---------|
| `config.py` | Parse user config (TOML), 7 dataclasses for all settings |
| `clusters.py` | Load pre-computed zone clusters, fog gate compatibility |
| `dag.py` | DAG data structures (DagNode, DagEdge, FogRef, Dag) |
| `generator.py` | Main generation algorithm (exit-driven routing, width model) |
| `planner.py` | Layer type planning and tier interpolation |
| `validator.py` | DAG constraint validation against requirements |
| `constants.py` | Shared constants (graph.json version, flag bases, cluster types) |
| `graph_export.py` | Export graph.json v4 (Python → C# contract) + input loaders |
| `spoiler.py` | Spoiler log with ASCII graph visualization |
| `enemy_data.py` | enemy.txt parsing, boss name resolution, placement patching |
| `generation_log.py` | Structured generation log dataclasses and serialization |
| `care_package.py` | Randomized starting build (weapons, armor, spells, etc.) |
| `fog_mod.py` | Wrapper to call FogModWrapper.exe via Wine/native |
| `item_randomizer.py` | Wrapper to call ItemRandomizerWrapper.exe, generate item_config |
| `packaging.py` | Copy `data/packaging/`, copy helper config, generate `modengine2/config_speedfog.toml` |
| `main.py` | CLI entry point, orchestrates full pipeline |

### C# Shared Library (`writer/FogModWrapper.Core/`)

Shared models and logic used by both wrappers.

| Class | Purpose |
|-------|---------|
| `GraphLoader.cs` | Parse graph.json v4 format |
| `Models/GraphData.cs` | C# models (GraphData, Connection, CarePackageItem) |
| `ResourceCalculations.cs` | Calculate starting runes/seeds/tears from tier progression |
| `ShopIdAllocator.cs` | Allocate shop line IDs avoiding conflicts |

### C# Fog Writer (`writer/FogModWrapper/`)

Thin wrapper around FogMod.dll that injects our connections and post-processes game files.

| Class | Purpose |
|-------|---------|
| `Program.cs` | CLI entry, runs the pipeline phases in order |
| `Pipeline/` | `Context` (state shared by the phases) and one class per phase |
| `Plugins/` | C# side of the `[plugin.<name>]` tables: `SpeedFogPlugin` hooks, `PluginRegistry`, one folder per plugin ([doc](plugins/README.md)) |
| `FogGraph/ConnectionInjector.cs` | Inject connections into FogMod's Graph, extract boss defeat flag |
| `Start/StartingItemInjector.cs` | Give starting items + care package via EMEVD |
| `Start/StartingResourcesInjector.cs` | Give runes, golden seeds, sacred tears, larval tears |
| `Start/RoundtableUnlockInjector.cs` | Unlock Roundtable Hold at game start |
| `Start/ShopInjector.cs` | Add smithing stones and Sentry's Torch to Twin Maiden Husks shop |
| `Racing/ZoneTrackingInjector.cs` | Inject zone tracking flags before fog gate warps |
| `Racing/RunCompleteInjector.cs` | Display victory banner on final boss defeat |
| `Graces/ChapelGraceInjector.cs` | Add Site of Grace + player spawn at Chapel of Anticipation |
| `Warps/ErdtreeWarpPatcher.cs` | Patch Erdtree fogwarps to target m11_05 directly (flag 300) |
| `Warps/SealingTreeWarpPatcher.cs` | Patch Sealing Tree fogwarps to eliminate flag 330 dependency |
| `Warps/AlternateFlagPatcher.cs` | Neutralize Events 900/915, clear AlternateFlags 300/330 |
| `Graces/RebirthInjector.cs` | Rebirth (stat reallocation) at Sites of Grace via ESD |
| `World/VanillaWarpRemover.cs` | Remove vanilla assets: warp entities + blocking gates ([doc](vanilla-warp-removal.md)) |
| `World/StartupFlagInjector.cs` | Set event flags at startup in any EMEVD (open gates, etc.) |
| `FogGraph/StakeRemover.cs` | Remove vanilla stakes that respawn in zones outside the DAG ([doc](stake-removal.md)) |

### C# Item Writer (`writer/ItemRandomizerWrapper/`)

Thin wrapper around RandomizerCommon.dll for item randomization.

| Class | Purpose |
|-------|---------|
| `Program.cs` | CLI entry, parse item_config.json, call Randomizer |
| `ItemRandomizerWrapper.Core/` | Shared models and arg parser |

The wrapper configures `RandomizerOptions` and calls `Randomizer.Randomize()` with:
- `item: true` - enable item randomization
- `enemy: false` - disable enemy randomization (fog gates handle difficulty)
- `seed` - from config
- `difficulty` - placement difficulty (0-100)

### Tools (`tools/`)

Standalone scripts for setup and data generation.

| Script | Purpose |
|--------|---------|
| `bootstrap.py` | Extract dependencies, generate derived data, build C# writers, install packaging assets |
| `generate_clusters.py` | Parse fog.txt → clusters.json |
| `extract_fog_data.py` | Extract fog gate metadata |

**bootstrap.py** extracts and installs:
- From FogRando ZIP: FogMod.dll, SoulsFormats.dll, eldendata/, data files
- From Item Randomizer ZIP: RandomizerCommon.dll, diste/, runtime DLLs in `data/packaging/lib/`
- From ModEngine 2 releases: launcher and runtime in `data/packaging/modengine2/`

## Data Flow

### 1. Cluster Generation (one-time)

```
fog.txt (FogRando) ──► generate_clusters.py ──► clusters.json
```

Clusters group connected zones. Once a player enters a cluster via an entry fog, they have access to all zones and can exit via any exit fog.

### 2. DAG Generation (per run)

```
config.toml + clusters.json ──► speedfog ──► graph.json + logs/spoiler.txt + logs/generation.log
```

The DAG algorithm:
1. Start at Chapel of Anticipation (with Roundtable merged for extra exits)
2. Plan layer types using configured ratios (legacy_dungeon, mini_dungeon, boss_arena, major_boss)
3. Build layers with dynamic topology: split (1→N), merge (N→1), passant (1→1 per branch)
4. Select clusters avoiding zone reuse, respecting fog gate compatibility
5. Compute enemy tiers from 1 to `final_tier` using configurable curve (linear or power)
6. Force merge all branches before the final boss (configurable candidates, default Radagon/PCR)
7. Validate against requirements, retry with new seeds if needed

### 3. Item Randomization (optional)

```
item_config.json ──► ItemRandomizerWrapper ──► RandomizerCommon.dll ──► mods/itemrando/
```

ItemRandomizerWrapper:
1. Loads item_config.json (seed, difficulty, options)
2. Configures RandomizerOptions (item=true, enemy=false)
3. Calls `Randomizer.Randomize()` to generate randomized items
4. Outputs modified params/EMEVD to temp directory

### 4. Fog Gate Generation

```
graph.json ──► FogModWrapper ──► FogMod.dll ──► mods/fogmod/
                    ↑
              (--merge-dir mods/itemrando/)
```

FogModWrapper pipeline: `Program.cs` runs the phase classes of
`writer/FogModWrapper/Pipeline/` in order, sharing state through `Context`
(each field filled by one phase, read by later ones). Each phase file keeps
the ordering constraints as comments next to its calls. Plugins
(`[plugin.<name>]`) run through `SpeedFogPlugin` hooks called at fixed points
of the phases, see `docs/plugins/README.md`.

1. **LoadInputsPhase**: graph.json (GraphLoader), fog.txt (plus its CustomBonfires), `data/game_tweaks.toml` (FogMod ConfigVars and target lists), foglocations2.txt, EMEVD definitions, fogevents.txt, phantom skins catalog; opensplit tags (OpenSplitInjector) and map-splits zones/fogs (MapSplitsInjector) injected into the annotation data before the graph exists
2. **ConstructGraphPhase**: configure FogMod options (crawl mode, scaling, DLC, dungeon types), build FogMod's Graph, disconnect trivial edges pre-connected by Graph.Construct() (SpeedFog needs these), exclude evergaol zones from stake processing (no StakeAsset in fog.txt)
3. **InjectConnectionsPhase**: inject our connections via ConnectionInjector (extracts the boss defeat flag), apply area tiers for enemy scaling
4. **WriteFogModPhase**: tag vanilla stakes for removal (StakeRemover), resolve helper scaling areas (HelperAreaResolver), bypass the tier 21 clamp (ExcludeMode), call `GameDataWriterE.Write()` with MergedMods (game dir + item rando output), build the region-to-flags mapping for zone tracking, plugin hook `AfterFogModWrite` (Halloween jumpscare plan), copy non-English FMG files from the Item Randomizer output
5. **PatchEmevdPhase**: single pass over all map EMEVD files: ZoneTrackingInjector (SetEventFlag before each fog gate WarpPlayer), BossTriggerInjector (TrapFlag before boss arena warps), ErdtreeWarpPatcher (flag 300), SealingTreeWarpPatcher (flag 330), HeavyDoorMessagePatcher (common_func, NOP the "heavy door" popup), IntroCutscenePatcher (m10_01_00_00, see `docs/chapel-grace.md`), map-splits showsfx inits. common.emevd is read once and gets the same warp patches in memory
6. **CommonEmevdPhase**: common.emevd injectors, then a single write: StartingItemInjector (goods + care package), StartingResourcesInjector (seeds, tears, larval tears, keys), RoundtableUnlockInjector (flag 1040292051), ZoneTrackingInjector boss death monitor, RunCompleteInjector banner event, plugin hook `OnCommonEmevd` (weather event, Halloween darkness event), AlternateFlagPatcher (neutralize Events 900/915, clear flags 300/330)
7. **RegulationPhase**: every regulation.bin edit behind one decrypt/encrypt cycle: ShopInjector, ClassLoadoutInjector, WeaponUpgradeInjector, StartingRuneInjector, UniqueItemNeutralizer, ChapelGraceInjector, PhantomCatalogInjector, UntouchableBossInjector params, plugin hook `OnRegulation` (Halloween NpcParam rows and icons), PlayRegionPatcher, ScaduBlessingNeutralizer
8. **ModDirPhase**: remaining mod-directory injectors (FMG, MSB, ESD, per-map EMEVD): VanillaMapPinner, RunCompleteInjector FMG entries (all languages), ClassLoadoutTextPatcher, BossNameInjector, text themes (each plugin's `TextThemeName`), DeathMarkerInjector, plugin hook `OnModDirMsb` (Halloween ambient pass), UntouchableBossInjector MSB repoint, RebirthInjector (ESD, ConsistentID 73), ShadowRealmBlessingRemover, StartupFlagInjector (see `docs/startup-flag-injection.md`), EventDisabler, plugin hook `OnModDirLate` (Halloween darkness repoint), VanillaWarpRemover, TorrentArenaPatcher, SpiritspringRemover

### 5. Static Mod Generation (StaticModBuilder, at setup time)

StaticModBuilder runs during `bootstrap.py` (not per-seed) as a **separate process**.
It uses SoulsFormatsNEXT (git submodule) which provides TAE support not available in the
old SoulsFormats.dll. FogMod.dll and SoulsIds.dll are compiled against the old SoulsFormats
API, so they cannot coexist with SoulsFormatsNEXT in the same process.

Output goes to `data/mods/speedfog/`, which `package_seed()` copies verbatim to
`<seed>/mods/speedfog/`; ModEngine 2 merges it with fogmod and itemrando at runtime
(first declared wins, speedfog is listed first).

- **GraceAnimationPatcher**: Injects TAE event type 608 (AnimSpeedGradient) into
  c0000.anibnd.dcx to speed up grace sit (anim 63000, 150x) and grace discovery
  (anim 68000, ~4.67x).

### 6. Static Mod and Packaging

- **Static mod**: `data/mods/speedfog/` (StaticModBuilder output, WitchyBND repacks, and
  manual overrides) ships as its own mod directory, `mods/speedfog/`, listed first in the
  ModEngine 2 mod list.

Packaging: `speedfog` copies `data/packaging/*` into the seed directory and
generates `modengine2/config_speedfog.toml`. `tools/bootstrap.py` is
responsible for populating `data/packaging/` before any run generation.

**Merge order matters**: Item Randomizer runs first, FogMod merges on top. This matches the official FogRando documentation.

## Data Formats

### item_config.json

Configuration for item randomization (ItemRandomizerWrapper).

```json
{
  "seed": 12345,
  "difficulty": 50,
  "options": {
    "item": true,
    "enemy": false
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `seed` | int | Randomization seed |
| `difficulty` | int | Placement difficulty 0-100 (higher = harder to find key items) |
| `options` | object | Boolean flags for RandomizerOptions |

Common options:
- `item: true` - Enable item randomization
- `enemy: false` - Disable enemy randomization (fog tiers handle difficulty)
- `scale: true` - Enable enemy scaling (usually handled by FogMod)

### config.toml

User configuration for DAG generation.

```toml
[run]
seed = 0                    # 0 = random, N = force seed

[requirements]
legacy_dungeons = 1         # Minimum per run
bosses = 5
mini_dungeons = 5

[paths]
game_dir = "/path/to/ELDEN RING/Game"
```

### clusters.json

Pre-computed zone clusters with entry/exit fogs.

```json
{
  "version": "1.9",
  "zone_maps": {"stormveil": "m10_00_00_00", ...},
  "zone_names": {"stormveil": "Stormveil Castle", ...},
  "clusters": [
    {
      "id": "stormveil_c1d3",
      "zones": ["stormveil_start", "stormveil"],
      "type": "legacy_dungeon",
      "weight": 15,
      "entry_fogs": [{"fog_id": "AEG099_002_9000", "zone": "stormveil_start", "text": "Godrick front"}],
      "exit_fogs": [{"fog_id": "AEG099_002_9000", "zone": "stormveil", "text": "Godrick front"}, ...]
    }
  ]
}
```

### graph.json v4.20

DAG serialized for C# consumption, visualization tools, and racing. Shows every
top-level field; see `writer/FogModWrapper.Core/Models/GraphData.cs` for exact
types and the optional node-level fields documented below.

```json
{
  "version": "4.20",
  "seed": 212559448,
  "total_layers": 8, "total_nodes": 12, "total_zones": 24,
  "options": {"scale": true, "shuffle": true},
  "nodes": {
    "stormveil_c1d3": {
      "type": "legacy_dungeon",
      "display_name": "Stormveil Castle",
      "zones": ["stormveil_start", "stormveil"],
      "layer": 1, "tier": 5, "weight": 15,
      "unused_exits": 1,
      "exits": [
        {"fog_id": "AEG099_002_9000", "text": "Godrick front", "from": "stormveil", "to": "stormveil_godrick_3c4d"}
      ],
      "entrances": [
        {"text": "before Stormveil main gate", "from": "chapel_start_a1b2", "to": "stormveil_start", "to_text": "Stormveil Castle Start"}
      ]
    }
  },
  "edges": [{"from": "chapel_start_a1b2", "to": "stormveil_c1d3"}],
  "connections": [
    {
      "exit_area": "chapel_start",
      "exit_gate": "m10_01_00_00_AEG099_001_9000",
      "entrance_area": "stormveil",
      "entrance_gate": "m10_00_00_00_AEG099_002_9000",
      "flag_id": 1050294400
    }
  ],
  "area_tiers": {"chapel_start": 1, "stormveil": 5},
  "event_map": {"1050294800": "stormveil_c1d3"},
  "final_node_flag": 1050294801,
  "finish_event": 1050294802,
  "finish_boss_defeat_flag": 9010800,
  "death_flags": {"stormveil_c1d3": [1050294803, 1050294804, 1050294805]},
  "items_spawned_flag": 1050290000,
  "run_complete_message": "RUN COMPLETE",
  "chapel_grace": true,
  "sentry_torch_shop": true,
  "starting_item_lots": [],
  "starting_goods": [8126],
  "starting_runes": 50000,
  "starting_golden_seeds": 5,
  "starting_sacred_tears": 3,
  "starting_larval_tears": 10,
  "starting_stonesword_keys": 6,
  "care_package": [
    {"type": 0, "id": 1130008, "name": "Uchigatana +8"},
    {"type": 4, "id": 10100, "name": "Bloodhound's Step"}
  ],
  "weapon_upgrade": 8,
  "remove_entities": [{"map": "m12_05_00_00", "entity_id": 12051500}],
  "phantom_skins": {"gold-aura": {"speffects": [1450700]}},
  "plugins": {"summer": {"enabled": false}},
  "tarnished_pack": false,
  "enemy_assignments": {"30001800": "2049420200"},
  "boss_names": {"30001800": {"name": "Aging Untouchable", "map": "m30_00_00_00"}},
  "helper_models": {"40010800": ["c3000", "c3020"]}
}
```

Gate names use FogMod's FullName format: `{map}_{gate_name}`.

**Key field groups:**
- `nodes`/`edges`: DAG topology for visualization and spoiler log
- `connections`/`area_tiers`: FogModWrapper consumption (fog gate wiring + enemy scaling)
- `event_map`/`final_node_flag`/`finish_event`/`death_flags`: racing zone tracking, final-node detection, and per-cluster death markers (3 flags each)
- `finish_boss_defeat_flag`: boss DefeatFlag from fog.txt (primary source for death detection)
- `items_spawned_flag`: persistent one-shot guard preventing duplicate starting-item delivery
- `starting_*`/`care_package`/`weapon_upgrade`: player starting loadout
- `care_package[].type`: 0=Weapon, 1=Protector, 2=Accessory, 3=Goods, 4=Gem (Ash of War)
- `remove_entities`: vanilla warp MSB assets to delete
- `phantom_skins`: cosmetic aura catalog (skin name -> SpEffect), baked for the racing platform
- `plugins`: verbatim `[plugin]` config passthrough (C# `PluginRegistry` creates the enabled plugins via `GraphData.IsPluginEnabled`)
- `tarnished_pack`: `[tarnished] enabled`; `false` (also when absent) makes `ShopInjector` remove the shop rows only Tarnished Pack owners see (added v4.10, see `docs/tarnished-showcase.md` "Pack-gated shop rows")
- `enemy_assignments`: optional `{arena_entity_id: source_entity_id}` map (both decimal strings), the enemy-randomizer placement mapping; absent when the item randomizer or boss randomization is off (added v4.5, consumed by `UntouchableBossInjector`, see `docs/untouchable-boss.md`)
- `unused_exits`: per node, the number of its cluster's `exit_fogs` that no edge takes, neither as an outgoing edge's exit fog nor as an incoming edge's entry fog (the side the runner came in by); `0` on the end node. Not the generator's free-exit count, which keeps an `allow_entry_as_exit` arena's entry gate as free (added v4.13, consumed by speedfog-racing)
- `race_items`: optional `{goods: {goods_key: {goods_id, use_flag, remove_flag, icon, icon_id}}, items: {item_key: {name, icon, icon_id, goods, effect_speffect, duration_ms, impact_speffect}}, talismans: [{id, name, flag, give_flag}], junk_weapons: [{id, name}], hunter: {chr_id, think_param, npc_params}}`, the catalog of `data/plugins/race_items.toml` (`load_race_items_catalog`): the two goods rows (`shield`, the passive Shield; `race_item`, the usable Race Item whose icon the racing mod rewrites to the held item) and the items, each pointing at one goods by key; `use_flag`, `effect_speffect`, `duration_ms` and `impact_speffect` (the SpEffect the racing mod applies once when the item lands, after its effect) are `null` where there is none; written only when `[plugin.race_items] enabled` (added v4.11, split into goods and items v4.12, `talismans`, `junk_weapons` and `hunter` v4.14, `impact_speffect` v4.18, the talismans' `give_flag` (the flag the racing mod raises on the thief's side, whose event awards the talisman's item lot with the pickup popup) v4.19, consumed by speedfog-racing)
- `relay`: optional `{lock_flag, chapel_warp_flag, travel_lock_flag, roundtable_warp_flag, warp_flag_base, zone_flag_base, warp_flag_count, token_flag_base, token_bits}`, the flag ids of the relay plugin, written only when `[plugin.relay] enabled` (added v4.15, the travel lock, roundtable warp and token flags v4.16, `music` v4.20, consumed by speedfog-racing). After the build, `speedfog/relay_loot.py` adds `loot`, `{boss_flag: {runes, rune_speffect, received_flag, pickup_flags, items: [{id, qty, gem?}]}}`, merged from the `relay_loot.json` FogModWrapper writes (what each boss but the final one gives, read from the final game params) and then deletes it; a build without that file, or whose keys are not the graph's boss flags, fails. Then `speedfog/relay_music.py` adds `music`, `{heat_flags: [heat_flag_1, heat_flag_2], bosses: {boss_flag: {flag, heat_up_flags}}}`, merged the same way from `relay_music.json` (for each boss of the graph, the final one included, whose music the build read from the compiled events: the flag that plays its theme and the game's flags of its later movements); a build without that file, or with a key that is not a boss flag of the graph, fails. With `--no-build` the block has neither `loot` nor `music`
- `winter_gifts`: optional `{"<connection flag id>": "<gift key>"}`, one gift key per connection (the connections of a shared entrance carry the same key), drawn per seed from `data/plugins/winter_gifts.toml`; written only when `[plugin.winter] gifts = true` (added v4.17, `GraphData.WinterGifts`, consumed by `WinterPlugin`, see `docs/plugins/winter.md`, "Gifts")
- `boss_names`: optional `{arena_entity_id: {name, map}}`, one per assignment, so FogModWrapper can repoint the healthbar name of the arenas the enemy randomizer did not name itself (added v4.8, consumed by `BossNameInjector`, see `docs/boss-healthbar-names.md`)
- `helper_models`: optional `{arena_entity_id: [model, ...]}` for the assignments whose source owns `Class: Helper` entries in enemy.txt (`parse_helper_models` + `build_helper_models`), the models of the clones the randomizer places in the arena; absent when no placed source has helpers (added v4.9, consumed by `HelperAreaResolver`'s model pass, see `docs/item-randomizer.md` "Helper enemy scaling")

Flag allocation: connection flags (`connections[].flag_id`, mirrored as `event_map` keys),
`finish_event`, and `death_flags` are drawn sequentially from `EVENT_FLAG_BASE` (1050294000, budget
1000). `final_node_flag` is not a fresh allocation: it reuses the connection flag that targets the
end node (one of the `event_map` values). Persistent mod state (`items_spawned_flag`) comes from
`PERSISTENT_FLAG_BASE` (1050290000). `finish_boss_defeat_flag` is a vanilla flag from fog.txt,
outside these ranges.

**Optional node fields (boss nodes):**
- `boss_name`: canonical boss name from `enemy.txt` `Important.Names.Key` (preferred over the legacy `ExtraName`; always present on boss nodes with a defeat_flag; phase suffixes stripped). Set at DAG generation time from `clusters.json`. When boss randomization is active, `patch_graph_boss_placements()` (called from `main.py`, fed by `build_boss_placements(enemy_assignments, ...)`) overrides it with the randomized boss's name, resolved via the same `Names.Key` source (then `ExtraName`, then a `boss_arena_tags.json` fallback). A boss fought alongside a named helper (a duo or trio: an enemy.txt `Class: Helper` entry `OwnedBy` it with a `Names.Key`, see `parse_named_helper_owners()`) takes its `boss_arena_tags.json` name instead, the fight's name: "Crucible Misbegotten Duo" rather than "Crucible Knight". `clusters.json` applies the same rule to vanilla arenas. Used by the racing server for stats.
- `randomized_bosses`: list of boss names placed by the enemy randomizer (one per phase). Only present when boss randomization is active. Set by `patch_graph_boss_placements()` from `enemy_assignments` in-memory; no C# round-trip or `boss_placements.json` file is involved. Example: `["Beast Clergyman", "Maliketh, the Black Blade"]` for a multi-phase boss. Both randomized and non-randomized seeds use the same naming convention (`enemy.txt` `Names.Key`, the tags name for a group fight).

## Care Package System

SpeedFog gives players a randomized starting build so they can be combat-ready from the first fog gate.

**Python side** (`care_package.py`):
- Loads curated item pools from `data/care_package_items.toml`
- Samples weapons, shields, catalysts, armor, talismans, sorceries, incantations, crystal tears, and ashes of war
- Weapon upgrade levels are seed-deterministic: standard weapons get `weapon_upgrade`, somber weapons get `floor(standard / 2.5)`
- Per-category counts configurable in `[care_package]` config section

**C# side** (`StartingItemInjector.cs`):
- Weapons (type 0), Armor (1), Accessories (2), Goods (3): given via `DirectlyGivePlayerItem` EMEVD instruction
- Ashes of War (type 4): skipped (EMEVD's DirectlyGivePlayerItem doesn't support Gem type; default count is 0)

## Key Design Decisions

| Aspect | Decision | Rationale |
|--------|----------|-----------|
| Architecture | Python + C# hybrid | Python for algorithm, C# for game file manipulation |
| Fog Writer | Reuse FogMod.dll | Avoid reimplementing 5000+ lines of game writer |
| Item Writer | Reuse RandomizerCommon.dll | Avoid reimplementing 3000+ lines of item logic |
| Merge Order | Items first, then fog | Matches official FogRando documentation |
| Layers | Uniform cluster type | Competitive fairness (same challenge per layer) |
| Key items | All given at start | Prevent softlocks |
| Enemy scaling | Via fog tiers, not item rando | FogMod handles scaling per zone tier |
| DLC | Included | Shadow of the Erdtree zones, PCR as final boss candidate |
| Gems unsupported | Skipped by StartingItemInjector | EMEVD can't give Gem type; default ashes_of_war count is 0 |
| Initial spawn | WarpPlayer in EMEVD | Engine controls first spawn, not MSB/SetPlayerRespawnPoint |
| Rebirth | ESD editing at graces | ConsistentID 73, uses larval tears as currency |

## FogMod Integration

FogModWrapper configures FogMod for SpeedFog:

**Hard-coded in `Pipeline/ConstructGraphPhase.cs`:**

| Option | Value | Purpose |
|--------|-------|---------|
| `crawl` | true | Dungeon crawler mode, enables tier progression |
| `unconnected` | true | Allow edges without vanilla connections |
| `req_backportal` | true | Boss rooms have return warps |
| `roundtable` | true | Roundtable Hold available from start |
| `newgraces` | true | Additional Sites of Grace |
| `dlc` | true | Include Shadow of the Erdtree areas |
| `coupledminor` | true | Keep transporter chest warps as coupled pairs |
| `req_dungeon/cave/tunnel/catacomb/grave/graveyard/forge/gaol/legacy/major/underground/minorwarp` | true | Include all dungeon types in fog graph |

**From graph.json `options`** (set by Python `graph_export.py`):

| Option | Default | Purpose |
|--------|---------|---------|
| `scale` | true | Enemy scaling per tier |
| `shuffle` | true | Randomize fog gate connections |

Explicitly **not** set: `req_evergaol` (evergaols lack StakeAsset in fog.txt, causing errors).

ConfigVars set all key items and progression flags to TRUE (given at start, prevents softlocks).

### Graph Pre-processing

After FogMod's `Graph.Construct()`, SpeedFog applies two workarounds:

1. **Disconnect trivial edges**: In crawl mode, FogMod marks "trivial" entrances as IsFixed and pre-connects them. SpeedFog needs these edges available for its own graph, so it disconnects them.
2. **Exclude evergaols**: Sets `IsExcluded=true` and `BossTrigger=0` on evergaol areas to prevent FogMod from creating Stakes for zones without StakeAsset data.

### Connection Injection

FogMod builds a Graph with unconnected edges. We inject our connections:

```csharp
foreach (var conn in graphData.Connections)
{
    var exitEdge = FindExitEdge(graph, conn.ExitArea, conn.ExitGate);
    var entranceEdge = FindEntranceEdge(graph, conn.EntranceArea, conn.EntranceGate);
    graph.Connect(exitEdge, entranceEdge);
}
```

Each fog gate has paired edges (Exit in `node.To`, Entrance in `node.From`). We find the exit edge on the destination node, then use `.Pair` to get the entrance.

## Enemy Scaling

Zones have tiers (1-34) based on their layer in the DAG. FogMod applies SpEffect modifiers:

| Tier Range | Approximate Difficulty |
|------------|------------------------|
| 1-5 | Early game (Limgrave) |
| 6-12 | Mid game (Liurnia, Caelid) |
| 13-20 | Late game (Mountaintops) |
| 21-28 | Endgame (Farum Azula, Haligtree) |
| 29-34 | DLC scaling range (see `docs/enemy-scaling.md`) |

## Output Structure

This is the built seed layout. `--no-build` stops before `mods/`, `modengine2/`,
launchers, and runtime packaging are created.

```
<seed_dir>/
├── graph.json                # DAG data (always generated)
├── logs/
│   ├── spoiler.txt           # Path spoiler log (--logs)
│   └── generation.log        # Structured generation log (--logs)
├── modengine2/               # ModEngine 2 (copied from data/packaging/, stripped to runtime essentials)
│   ├── modengine2_launcher.exe
│   ├── config_speedfog.toml  # ModEngine 2 configuration
│   └── modengine2/           # Runtime: bin/, crashpad/, tools/
├── mods/
│   ├── fogmod/               # FogMod output (fog gates, scaling, events)
│   │   ├── param/gameparam/regulation.bin
│   │   ├── event/*.emevd.dcx
│   │   ├── map/mapstudio/*.msb.dcx
│   │   ├── script/talk/*.talkesdbnd.dcx
│   │   └── msg/engus/*.fmg
│   └── itemrando/            # Item Randomizer output (optional)
├── lib/                      # Runtime DLLs from data/packaging/lib/ (external_dlls in config)
│   └── RandomizerHelper_config.ini  # Copied from itemrando output when present
├── launch_speedfog.bat       # Windows launcher
├── recovery.bat              # Windows recovery launcher
└── backups/                  # Backup system files
    ├── config.ini            # Backup configuration
    ├── backup_daemon.ps1     # Windows backup daemon
    ├── backup_store.ps1      # Backup naming, listing, purge (shared by daemon and recovery)
    ├── launch_helper.ps1     # Windows launcher helper
    └── recovery.ps1          # Windows recovery launcher
```

## Further Documentation

- [fogmod-emevd-model.md](fogmod-emevd-model.md) — FogMod EMEVD compilation model: template compilation, warp instruction families, event placement, AlternateSide branches
- [event-flags.md](event-flags.md) — Event flag allocation, EMEVD event IDs, VirtualMemoryFlag constraints
- [zone-tracking.md](zone-tracking.md) — Zone tracking injection: FogMod event compilation, matching strategies, entity disambiguation
- [alternate-warp-patching.md](alternate-warp-patching.md) — AlternateFlag warp patching: ErdtreeWarpPatcher (flag 300), SealingTreeWarpPatcher (flag 330)
- [dag-generation.md](dag-generation.md) — DAG generation algorithm: topology operations, cluster compatibility, retry system
- [clusters.md](clusters.md) — Cluster generation: zone grouping, fog classification, bidirectional detection
- [item-giving-limitations.md](item-giving-limitations.md) — EMEVD item type constraints and Ash of War workaround
- [item-randomizer.md](item-randomizer.md) — ItemRandomizerWrapper: config flow, enemy presets, boss placement capture, FogModWrapper merge
- [save-backup.md](save-backup.md) — Save backup system: daemon lifecycle, recovery, compression, config

## References

- FogRando: https://www.nexusmods.com/eldenring/mods/3295
- Item Randomizer: https://www.nexusmods.com/eldenring/mods/428
- SoulsFormats: https://github.com/soulsmods/SoulsFormatsNEXT
- ModEngine 2: https://github.com/soulsmods/ModEngine2
