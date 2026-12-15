# SpeedFog

Elden Ring mod that generates short randomized runs (~1 hour) with a controlled DAG structure.

## Project Context

SpeedFog creates focused paths from Chapel of Anticipation to a random major boss with:
- Balanced parallel branches (no disadvantaged paths)
- No dead ends (all paths lead to the end)
- Configurable parameters (bosses, dungeons, duration)

Unlike FogRando which randomizes the entire world, SpeedFog generates a smaller, curated experience.

## Architecture

**Hybrid Python + C#:**

```
Python (speedfog/)      C# (writer/)                              Output
─────────────────       ─────────────────                         ─────────────────
config.toml        →                                              output/
clusters.json      →    graph.json → FogModWrapper ──────────┐    ├── mod/
DAG generation     →                      ↑                  ├──► ├── modengine2/
                        item_config.json → ItemRandomizerWrapper  ├── launch_speedfog.bat
                                          (optional)              └── logs/
                                     StaticModBuilder (static mod, at setup)
```

- **Python**: Configuration, cluster/zone data, DAG generation algorithm (package at root)
- **C#**:
  - FogModWrapper - thin wrapper calling FogMod.dll with our graph connections (uses old SoulsFormats.dll)
  - ItemRandomizerWrapper - thin wrapper calling RandomizerCommon.dll for item randomization (optional, uses old SoulsFormats.dll)
  - StaticModBuilder - static mod generator using SoulsFormatsNEXT (runs at setup, not per-seed, output shipped as mods/speedfog/)
- **WitchyBND** (Windows build, run via Wine on Linux): repacks files under `data/mods-src/speedfog/` into `data/mods/speedfog/` at bootstrap. Downloaded lazily into `tools/witchybnd/`. On Linux, the Wine prefix must have the .NET Desktop Runtime installed (`winetricks dotnetdesktop8` or equivalent) — without it `WitchyBND.exe` fails with a cryptic error.
- **Output**: Self-contained folder with ModEngine 2 copied from bootstrap-managed packaging assets

### Item Randomization Workflow

When item randomization is enabled, the workflow is:
1. **ItemRandomizerWrapper** runs first → outputs to `temp/item-randomizer/`
2. **FogModWrapper** runs with `--merge-dir temp/item-randomizer/` → merges item changes
3. Final output contains both fog gate randomization and item randomization

## Directory Structure

```
speedfog/
├── pyproject.toml           # Python project config (at root)
├── speedfog/                # Python package - DAG generation
│   ├── __init__.py
│   ├── main.py              # CLI entry point
│   ├── config.py            # Configuration loading
│   ├── dag.py               # DAG data structures
│   ├── generator.py         # DAG generation algorithm
│   ├── generation_log.py    # Structured generation log (events, summary)
│   ├── clusters.py          # Load and manage clusters from clusters.json
│   ├── planner.py           # Layer planning (cluster type distribution)
│   ├── validator.py         # DAG validation against configuration
│   ├── constants.py         # Shared constants (graph.json version, flag bases, cluster types)
│   ├── graph_export.py      # DAG export to graph.json (Python → C# contract)
│   ├── spoiler.py           # Spoiler log with ASCII graph
│   ├── enemy_data.py        # enemy.txt parsing, boss placement patching
│   ├── care_package.py      # Randomized starting build system
│   ├── tarnished.py         # Tarnished Pack showcase: class loadout + Torrent skin draws
│   ├── race_items.py        # Race items catalog loader (data/plugins/race_items.toml -> graph.json race_items)
│   ├── relay_loot.py        # Merge FogModWrapper's relay_loot.json (each boss's loot) into graph.json relay.loot after the build, then delete it
│   ├── relay_music.py       # Merge FogModWrapper's relay_music.json (each boss's music flag and heat-up flags) into graph.json relay.music after the build, then delete it
│   ├── winter_gifts.py      # Winter gifts catalogue loader (data/plugins/winter_gifts.toml) + per-entrance gift draw (per entered cluster type, bonuses only behind the start and into the final boss; graph.json winter_gifts)
│   ├── boss_arena_constraints.py  # Boss/arena tag model, compat check, matcher
│   ├── fog_mod.py           # FogMod wrapper (runs FogModWrapper.exe)
│   ├── item_randomizer.py   # Item Randomizer integration
│   └── proc.py              # Subprocess streaming with elapsed-time prefixes
├── tests/                   # Python tests (fixtures/race_items/: catalogs replayed by the Python and C# race items loaders)
├── data/                    # Shared data files
│   ├── fog.txt              # FogRando zone definitions (gitignored)
│   ├── foglocations2.txt    # FogRando enemy areas (gitignored)
│   ├── fogevents.txt        # FogRando event templates (gitignored)
│   ├── er-common.emedf.json # EMEVD instruction definitions (gitignored)
│   ├── clusters.json        # Generated zone clusters (gitignored)
│   ├── fog_data.json        # Generated fog gate metadata (gitignored)
│   ├── zone_metadata.toml   # Zone weight config (tracked)
│   ├── map_splits.toml      # Synthetic zones, fogs, grey barriers and gateless arrivals splitting oversized maps (tracked)
│   ├── game_tweaks.toml     # FogMod ConfigVars + startup gate flags + target lists (torrent arenas, spiritspring/stake/entity removals, disabled events, pinned vanilla maps) (tracked)
│   ├── care_package_items.toml  # Curated item pools for care package (tracked)
│   ├── care_package_items_halloween.toml  # Halloween care package pool (tracked)
│   ├── phantom_skins.toml   # Phantom skins catalog (cosmetic auras, tracked)
│   ├── title_screen_overlay.png  # SpeedFog badge composited on the title screen by StaticModBuilder (tracked)
│   ├── boss_arena_tags.json # Boss/arena tags for compatibility matching (tracked)
│   ├── item_preset.yaml     # Item preset configuration (tracked)
│   ├── plugins/             # Plugin data files
│   │   ├── summer.toml      # Summer theme text catalogue (tracked)
│   │   ├── halloween.toml   # Halloween theme text catalogue (tracked)
│   │   ├── race_items.toml  # Race items catalog: icons, the two goods (rows, markers, texts; flags derived from the goods id), the items and their effect and impact SpEffect rows (an impact with the BehaviorParam_PC, Bullet and AtkParam_Pc rows it fires: the Red Shell's and the Lightning's explosion, the Banana's slip), the junk weapons and the `[hunter]` table (tracked)
│   │   ├── race_items_icon_<icon>.png  # Race item icon art, square (artist's drawings at 768x768, four temporary ones recomposed from them; item_box still a 1024x1024 placeholder; the 160x160 textures are derived), one per [icons] name (tracked)
│   │   ├── relay_boss_loot.json  # Relay boss loot table: the ItemLotParam_map lots each boss's defeat awards (and its rune row when not its defeat flag), keyed by defeat flag, one entry per defeat flag of the clusters (generated by tools/generate_relay_boss_loot.py, tracked)
│   │   ├── relay_boss_loot_overrides.toml  # Hand-written part of the relay boss loot table: [lots], [extra_lots], [rune_row], [no_loot], each with the EMEVD chain it follows (tracked)
│   │   ├── halloween_decorations.toml  # Halloween gate decoration catalogue (bones, candelabras, candles; tracked)
│   │   ├── halloween_icon_pumpkin_seed.png  # Golden Seed ("Pumpkin Seed") authored icon art, 160x160 (tracked)
│   │   ├── halloween_icon_profane_tear.png  # Sacred Tear ("Profane Tear") authored icon art, 160x160 (tracked)
│   │   ├── winter_materials.toml  # Winter material catalogue: snow textures, templates, 49 conversion rules, retargets, terrain selectors (tracked)
│   │   ├── winter_gifts.toml  # Winter gifts catalogue: the gift goods texts and icon, the 12 gifts (kind, weight, duration, allowed cluster types, effect row or extra, reveal texts; tracked)
│   │   ├── winter_icon_gift.png  # Winter gift icon art, the artist's drawing reframed at 768x768 (the placeholder of tools/generate_winter_icon.py until 2026-11-29; tracked)
│   │   ├── winter_icon_<name>.png  # Winter theme icon art (snowman_seed: Golden Seed, sparkling_tear: Sacred Tear), the artist's drawings reframed at 768x768 (tracked)
│   │   ├── winter.toml  # Winter text theme (Christmas, New Year and winter boss names + banners, Golden Seed and Sacred Tear renames; tracked)
│   │   └── winter_textures.toml   # Winter frosted texture list: 141 TPF stems (foliage, plus the catacomb, base-game and Shadow Keep elevator, lever and staircase textures, the Roundtable Hold wooden floor and stairs and Castle Morne's skinned structure; the six Shadow Keep ones and the two Roundtable ones in heavy_tpfs get the heavy frost), each with its _l twin (tracked)
│   ├── i18n/                # Localization
│   │   ├── fmg_names.json   # FMG name mappings (gitignored, generated by FmgNameExtractor)
│   │   └── fr.toml          # French translation (tracked)
│   ├── packaging/           # Seed package template (ModEngine 2, runtime DLLs, launcher scripts)
│   │   ├── launch_speedfog.bat  # Windows launcher (optional frozen game copy via -p)
│   │   ├── recovery.bat     # Windows save recovery
│   │   └── backups/         # Save backup daemon + launch helpers (PowerShell)
│   ├── mods-src/speedfog/   # Static mod sources, tracked (script/755890_battle-luabnd-dcx/: Untouchable boss battle AI, plain-text Lua)
│   │   └── script/<name>-luabnd-dcx/  # WitchyBND-unpacked layout, repacked at bootstrap
│   ├── mods-src/speedfog-winter/  # Winter overlay: authored binders copied verbatim into data/mods/speedfog-winter/ at bootstrap (chr/: Frozen Reindeer Torrent skin, three binders, 6.6 MB; not tracked yet, copy the folder onto a generating host by hand; without it the bootstrap warns and the build ships no skin)
│   ├── mods/speedfog/       # StaticModBuilder output + WitchyBND repacks + user overrides (gitignored)
│   ├── mods/speedfog-icons/  # Item icon overlay (05_dummy.tpf.dcx superset: Halloween, race item, winter gift and winter theme icons), built at bootstrap, shipped only when [plugin.halloween], [plugin.race_items] or [plugin.winter] is enabled (gitignored; the sibling speedfog-icons.inputs.json records the icon ids and PNG hashes it was built from, which speedfog compares to the sources before generating a seed)
│   └── mods/speedfog-winter/  # Winter static mod (two converted material binders + 282 frosted TPFs + the overlay's chr/ Torrent skin, ~32 MB), built at bootstrap, shipped only when [plugin.winter] is enabled (gitignored; built in a sibling speedfog-winter.building/ and moved into place, so it is complete or absent; the sibling speedfog-winter.report.txt lists the skinned exclusions, per-binder and per-rule counts, per-stem texture counts)
├── writer/                  # C# - Mod file generation
│   ├── lib/                 # DLLs (FogMod, RandomizerCommon, SoulsFormats, etc.)
│   ├── FogModWrapper.Core/  # Shared library (models, graph loading)
│   │   ├── GraphLoader.cs   # Load graph.json v4
│   │   ├── Models/GraphData.cs  # GraphData, Connection, CarePackageItem
│   │   ├── ResourceCalculations.cs  # Pure calculation functions for starting resources
│   │   ├── ShopIdAllocator.cs  # Shop ID allocation utilities
│   │   ├── MapSplitsLoader.cs  # Load data/map_splits.toml (synthetic zones, fogs, barriers, arrivals)
│   │   ├── PhaseTimer.cs    # Per-phase timing (standard timer, no ad-hoc Stopwatches)
│   │   └── Plugins/         # Plugin catalogue loaders and records: Themes/ (TextThemeCatalogLoader, TextThemeCatalog), Halloween/ (HalloweenDecorLoader), RaceItems/ (RaceItemsCatalog), Relay/ (RelayBossLoot.cs: the boss loot table loader RelayBossLootTable, the loot records, the item id encoding; RelayMusic.cs: the boss music records, MusicInstance, MusicBoss, MusicTheme and RelayMusic), Winter/ (WinterGiftsCatalog)
│   ├── FogModWrapper/       # Fog gate writer - thin wrapper calling FogMod.dll
│   │   ├── Program.cs       # CLI entry point + ordered list of pipeline phases
│   │   ├── Pipeline/        # Context (shared phase state) + one class per phase (LoadInputs ... ModDir)
│   │   ├── Common/          # Shared editing helpers (EMEVD, MSB, regulation.bin, msgbnd, gate geometry)
│   │   │   ├── MsgBndEditor.cs  # Shared msgbnd edit helper (engus + frafr injectors and the all-language menu binder pass, mod copy over vanilla)
│   │   │   ├── EmevdHelper.cs  # Shared EMEVD instruction-building helpers
│   │   │   ├── MsbHelper.cs  # Shared MSB helpers (find/create MSB, part names, models, groups)
│   │   │   ├── RegulationEditor.cs  # regulation.bin editor: one decrypt, cached params, one encrypt on Save
│   │   │   ├── ParamCells.cs  # Exact-fit param cell writer (SetExact, checks field names and values against the paramdef), shared by race items and winter gifts
│   │   │   ├── ItemLotRows.cs  # One-item ItemLotParam_map rows that AwardItemLot gives with the pickup popup (winter gift, stolen talismans)
│   │   │   └── GateGeometry.cs  # Gate FullName parsing, gate-side resolution and lookup, warp anchors (fog.txt Location/MakeFrom), arc offsets
│   │   ├── FogGraph/        # FogMod graph setup (connections, opensplit tags, map splits, stake removal)
│   │   │   ├── ConnectionInjector.cs  # Inject connections into FogMod Graph
│   │   │   ├── StakeRemover.cs  # Remove vanilla stakes outside DAG
│   │   │   ├── OpenSplitInjector.cs  # Tag opensplit entrances before Graph.Construct
│   │   │   └── MapSplitsInjector.cs  # Synthetic zones/fogs, barriers and arrivals from map_splits.toml (+ EnemyAreas split, showsfx inits)
│   │   ├── Warps/           # Fog warp EMEVD patches (boss arena lock, Erdtree/Sealing Tree alternates, flags 300/330)
│   │   │   ├── ErdtreeWarpPatcher.cs  # Patch Erdtree fogwarp to target m11_05 directly
│   │   │   ├── BossTriggerInjector.cs  # Lock boss arena exits by setting TrapFlag before warp
│   │   │   ├── AlternateFlagPatcher.cs  # Neutralize Event 915, clear flags 300/330 at startup
│   │   │   └── SealingTreeWarpPatcher.cs  # Patch Sealing Tree fogwarps (flag 330)
│   │   ├── Start/           # Starting build (items, resources, runes, class loadout, shop, Roundtable)
│   │   │   ├── StartingItemInjector.cs  # Inject starting item events into EMEVD
│   │   │   ├── StartingResourcesInjector.cs  # Inject seeds, tears, keys
│   │   │   ├── StartingRuneInjector.cs  # Set starting runes via CharaInitParam
│   │   │   ├── StartingClassRows.cs  # CharaInitParam rows of the selectable classes (from BaseChrSelectMenuParam)
│   │   │   ├── ClassLoadoutInjector.cs  # Apply Tarnished Pack showcase hand items/armor per starting class
│   │   │   ├── ClassLoadoutTextPatcher.cs  # Class-selection equipment text updated to the forced loadout (GR_LineHelp, per language)
│   │   │   ├── RoundtableUnlockInjector.cs  # Unlock Roundtable Hold at start
│   │   │   ├── ShopInjector.cs           # Add smithing stones + Sentry's Torch to shop, remove Tarnished Pack-gated rows
│   │   │   ├── UniqueItemNeutralizer.cs  # Replace world copies of start-granted goods at possession cap with Rune Arcs
│   │   │   └── WeaponUpgradeInjector.cs  # Weapon upgrade initialization for starting weapons
│   │   ├── Graces/          # Sites of Grace and the Chapel start (grace menu ESD, intro cutscene)
│   │   │   ├── ChapelGraceInjector.cs  # Site of Grace at Chapel of Anticipation
│   │   │   ├── RebirthInjector.cs  # Rebirth (stat reallocation) at Sites of Grace
│   │   │   ├── ShadowRealmBlessingRemover.cs  # Remove DLC "Shadow Realm Blessing" grace menu entry
│   │   │   ├── IntroCutscenePatcher.cs  # Replace the new-game intro cutscene in event 10010020 by SetCurrentTime + ChangeWeather
│   │   │   └── GraceTalkEsd.cs  # Shared Site of Grace talk script (ESD) loader/writer
│   │   ├── Enemies/         # Enemy tweaks (Untouchable boss, healthbar names, helper scaling, blessing neutralization)
│   │   │   ├── HelperAreaResolver.cs  # Scaling areas for enemy-randomizer helper clones (group pass + helper_models model pass) + vanilla misfiled arena parts
│   │   │   ├── ScaduBlessingNeutralizer.cs  # Neutralize Scadutree/Revered Spirit Ash blessing SpEffects
│   │   │   ├── BossNameInjector.cs  # Healthbar names of relocated enemies (graph.json boss_names)
│   │   │   └── UntouchableBossInjector.cs  # Aging Untouchable minor boss (params, partial wall, MSB repoint)
│   │   ├── World/           # Vanilla world tweaks (entity removal, pinned maps, events, startup flags, Torrent, spiritspring, popups, play regions, Ordina's evergaol)
│   │   │   ├── PlayRegionPatcher.cs  # Restore vanilla 6000/6001 play region save-limit flags
│   │   │   ├── VanillaWarpRemover.cs  # Remove vanilla assets (warps, blocking gates) and enemy parts listed in game_tweaks.toml
│   │   │   ├── StartupFlagInjector.cs  # Set event flags at startup (open gates, etc.)
│   │   │   ├── EventDisabler.cs  # Neutralize vanilla EMEVD events listed in game_tweaks.toml (1.17 NPC invasions)
│   │   │   ├── VanillaMapPinner.cs  # Ship pinned maps in the seed from FogMod's copy, the Item Randomizer's merge-dir copy, or the snapshot, so later injectors can patch them (game_tweaks.toml pin_vanilla_maps)
│   │   │   ├── SpiritspringRemover.cs  # Remove spiritspring jump regions bypassing map-splits chokepoints
│   │   │   ├── HeavyDoorMessagePatcher.cs  # Suppress "heavy door" popup in common_func
│   │   │   ├── OrdinaEvergaol.cs  # Ordina map-splits zone: vanilla puzzle events kept, sending gate requirement cleared, perimeter wall, two-flame threshold, inscription
│   │   │   └── TorrentArenaPatcher.cs  # Re-enable Torrent inside selected boss arenas
│   │   ├── Racing/          # Racing support (zone tracking, run complete banner, death markers, phantom skins)
│   │   │   ├── ZoneTrackingInjector.cs  # Zone tracking flags for racing
│   │   │   ├── RunCompleteInjector.cs  # Inject "RUN COMPLETE" message on final boss defeat
│   │   │   ├── DeathMarkerInjector.cs  # Bloodstain visuals at exit gates (fog gates and warps)
│   │   │   └── PhantomCatalogInjector.cs  # Phantom skins catalog baked into params
│   │   ├── Plugins/         # C# side of the [plugin.<name>] tables (contract: docs/plugins/README.md)
│   │   │   ├── SpeedFogPlugin.cs  # Plugin base class: no-op hooks the pipeline phases call
│   │   │   ├── PluginRegistry.cs  # Enabled plugins in execution order (summer, weather, halloween, winter, race_items, relay)
│   │   │   ├── Themes/      # TextTheme: cosmetic text reskins shared by summer, halloween and winter; ThemeIconRedirect: goods iconId redirect shared by halloween and winter
│   │   │   ├── Summer/      # SummerPlugin (text theme only)
│   │   │   ├── Weather/     # WeatherPlugin + WeatherInjector (force weather / pin clock hour)
│   │   │   ├── RaceItems/   # RaceItemsPlugin + injectors (regulation rows and talisman gift lots, EMEVD use, removal and talisman gift events, texts) for [plugin.race_items]
│   │   │   ├── Winter/      # WinterPlugin (text theme and its two item icons, winter gifts) + WinterGiftsPlan (arrival plan, arrival flags in RegionToFlags) + WinterGiftsRegulationInjector + WinterGiftsEmevdInjector + WinterGiftsTextInjector for [plugin.winter] (catalogue loader: FogModWrapper.Core/Plugins/Winter/WinterGiftsCatalog.cs)
│   │   │   ├── Relay/       # RelayPlugin + RelayInjector (lock wait and check in events with a graph warp, flag-driven warp events to connections, the Chapel and the Roundtable Hold, Chapel and Roundtable fast travel gate following the travel lock, page flag event, boss music events playing each theme and its movements on flags) + RelayLootExporter (each boss's runes and lot items read from the final regulation, rune SpEffect rows, relay_loot.json) + RelayMusicScanner (each boss's music id and heat-up flags read from the compiled events, table of themes) + RelayMusicExporter (relay_music.json) for [plugin.relay]
│   │   │   └── Halloween/   # HalloweenPlugin and its injectors
│   │   │       ├── HalloweenPlugin.cs  # Hooks, parsed settings, jumpscare plan, regulation-to-MSB row guards
│   │   │       ├── HalloweenPluginSettings.cs  # Parse [plugin.halloween] parameters
│   │   │       ├── HalloweenAmbientPass.cs  # One MSB pass per map: gate decorations, greeters, ambushes, jumpscare actors
│   │   │       ├── HalloweenGateAnchors.cs  # Exit-gate anchors shared by the ambient injectors
│   │   │       ├── GateDecorInjector.cs  # Catalogue-driven gate decorations
│   │   │       ├── AmbientSpawnInjector.cs  # Hostile greeters + decorative ambush packs at exit gates
│   │   │       ├── HalloweenIconInjector.cs  # Golden Seed / Sacred Tear iconId redirect
│   │   │       ├── HalloweenDarknessInjector.cs  # Evergaol gparam override over the whole run ([plugin.halloween] darkness)
│   │   │       ├── JumpscarePlanner.cs  # Draw the Halloween jumpscare layers and their actors (flags, maps, ids)
│   │   │       └── HalloweenJumpscareInjector.cs  # Jumpscare actor row, hidden c5280 placement and warp events ([plugin.halloween] jumpscares)
│   │   └── eldendata/       # FogRando game data (gitignored)
│   ├── FogModWrapper.Tests/  # xUnit tests mirroring FogModWrapper's folders (namespace FogModWrapper.Tests.<Folder>; Core/ for FogModWrapper.Core's root classes)
│   ├── ItemRandomizerWrapper/  # Item randomizer - thin wrapper calling RandomizerCommon.dll
│   │   ├── Program.cs       # CLI entry point
│   │   └── diste/           # Item Randomizer game data (gitignored)
│   ├── ItemRandomizerWrapper.Core/  # Shared library for item randomizer
│   │   ├── ArgParser.cs     # Argument parsing
│   │   └── Models.cs        # Data models
│   ├── ItemRandomizerWrapper.Tests/  # xUnit tests for item randomizer
│   ├── FmgNameExtractor/    # Extract FMG names from game data (generates i18n/fmg_names.json)
│   ├── StaticModBuilder/     # Static mod generator, runs at setup (uses SoulsFormatsNEXT submodule)
│   │   ├── Program.cs       # CLI entry point
│   │   ├── GraceAnimationPatcher.cs  # Speed up grace sit/discover animations
│   │   ├── UntouchableTaePatcher.cs  # Retarget bullet events of c5280 animation 3004 to judge 150 (beam) and 151 (flame nova), near-warp marker on the burst 3001
│   │   ├── TitleScreenPatcher.cs  # Redirect title sprite to a standalone badge texture in 02_title.tpf.dcx
│   │   ├── DdsAtlas.cs      # DX10 DDS header parsing + BC7 block extract + standalone DDS build
│   │   ├── LayoutFile.cs    # Menu .layout XML helpers (find/remove SubTexture entries)
│   │   └── Winter/          # Winter plugin build: WinterModBuilder (entry, WINTER FAILED), WinterCatalog/Loader, MaterialLayoutScanner + MaterialLayouts + FlverMaterialTable + MatbinNames, MatbinConverter, MatbinRetargeter, WinterMaterialBuilder, DdsImage, FrostEncoder, WinterTextureBuilder, WinterOverlay, WinterReport
│   └── StaticModBuilder.Tests/  # xUnit tests for StaticModBuilder
├── tools/                   # Standalone scripts
│   ├── bootstrap.py             # Project bootstrap (extract deps, build, generate data)
│   ├── generate_clusters.py # Generate clusters.json from fog.txt
│   ├── port_boss_arena_tags.py  # Port BAR data → data/boss_arena_tags.json
│   ├── generate_title_screen.py  # Generate data/title_screen_overlay.png (title badge)
│   ├── generate_halloween_icons.py  # Generate the placeholder Halloween item icon PNGs (data/plugins/)
│   ├── generate_race_item_icons.py  # Generate the placeholder race item icon PNGs (data/plugins/; name the icons to draw, with none it overwrites the real art)
│   ├── generate_winter_icon.py  # Generate the placeholder winter gift icon (run with uv run --with pillow; overwrites the artist's data/plugins/winter_icon_gift.png)
│   ├── generate_relay_boss_loot.py  # Generate data/plugins/relay_boss_loot.json (each boss's reward lots, from the item randomizer's itemslots_stable.txt + relay_boss_loot_overrides.toml; test: test_generate_relay_boss_loot.py)
│   ├── import_race_item_icons.py  # Reframe delivered race item art (centre, fill 88%, 768x768) into data/plugins/
│   ├── extract_fog_data.py  # Extract fog gate metadata (+ map_splits.toml arrivals)
│   ├── diff_vanilla_snapshot.py  # Hash-diff an unpacked game dir against eldendata/Vanilla (game patch triage)
│   ├── refresh_vanilla_snapshot.py  # Refresh the FogMod snapshot (eldendata/Vanilla) from the game dir (run automatically by bootstrap.py; manual runs for game-patch triage)
│   ├── dump_emevd_warps/    # EMEVD analysis tool (dump warps, search flags, trace inits)
│   └── game_inspect/        # Game data inspection tool (SFX, MSB entities, EMEVD, asset comparison)
├── reference/               # FogRando decompiled code (READ-ONLY)
│   ├── fogrando-src/        # C# source files
│   └── fogrando-data/       # Reference data (foglocations.txt)
├── docs/                    # Documentation
│   ├── architecture.md      # System architecture
│   ├── dag-generation.md    # DAG generation algorithm (exit-driven)
│   ├── clusters.md          # Cluster generation from fog.txt
│   ├── fogmod-emevd-model.md # FogMod EMEVD compilation model
│   ├── connection-injection.md # FogMod Graph connection injection
│   ├── enemy-scaling.md     # FogMod scaling model, tier 21 clamp bypass, blessing neutralization
│   ├── zone-tracking.md     # Zone tracking for racing (region-based lookup)
│   ├── chapel-grace.md      # Chapel of Anticipation Site of Grace
│   ├── starting-items.md    # Starting items and auxiliary flags
│   ├── unique-item-neutralization.md  # Replace dead world copies of start-granted capped goods with Rune Arcs
│   ├── esd-editing.md       # ESD talk script editing conventions
│   ├── care-package.md      # Randomized starting build system
│   ├── tarnished-showcase.md  # Tarnished Pack showcase mode (class loadout, Torrent skins)
│   ├── untouchable-boss.md  # Aging Untouchable minor boss (vulnerability mechanism, hit reactions, two-phase injector, moveset, AI script, engine facts)
│   ├── ai-scripts.md        # Battle AI scripts: goal model, act table, attack and movement goals, ai: queries, constants, tooling, pitfalls
│   ├── item-randomizer.md   # ItemRandomizerWrapper integration
│   ├── event-flags.md       # Event flag allocation and EMEVD reference
│   ├── alternate-warp-patching.md # AlternateFlag warp patching (300/330)
│   ├── item-giving-limitations.md # EMEVD item type constraints
│   ├── vanilla-warp-removal.md # FogMod warp removal workaround
│   ├── stake-removal.md     # Vanilla stake removal (RetryPoint softlock prevention)
│   ├── startup-flag-injection.md # Forcing event flags ON at map load (open gates)
│   ├── death-markers.md     # Bloodstain visuals at exit gates (anchor resolution, DrawGroups, DeepCopy bug)
│   ├── boss-trigger-lock.md # Boss arena exit locking (TrapFlag before warp)
│   ├── torrent-arena-patcher.md # Re-enable Torrent in selected boss arenas (DisableTorrent flag)
│   ├── boss-healthbar-names.md  # Healthbar names of relocated enemies (DisplayBossHealthBar nameId repoint)
│   ├── quitout-respawn.md   # Quit-out stable position (PlayRegionParam restore)
│   ├── save-backup.md      # Save backup system (daemon, recovery, config)
│   ├── game-patch-migration.md  # Keeping seeds playable across an Elden Ring update without a FogRando release
│   ├── title-screen.md     # Title screen artwork replacement (BC7 splice at setup)
│   ├── winter-rendering.md  # Winter rendering research: material data model, snow levers, pitfalls, coverage numbers
│   └── plugins/             # Plugin documentation
│       ├── README.md        # Plugin config convention + C# plugin contract (hooks, order)
│       ├── summer-theme.md  # Summer theme specifics
│       ├── halloween-theme.md  # Halloween theme specifics
│       ├── halloween-ambient.md  # Halloween ambient dungeon spawns + gate decorations
│       ├── winter.md        # Winter plugin: white ground + frosted foliage static mod, weather companion, text theme, racing activation, validation status
│       ├── halloween-icons.md  # Halloween item icon redirect (Golden Seed, Sacred Tear)
│       ├── halloween-darkness.md  # Halloween evergaol lighting over the whole run
│       ├── halloween-jumpscares.md  # Halloween jumpscares: Aging Untouchable warping onto the player in drawn dungeon layers
│       ├── race-items.md    # Race items: Mario Kart style goods, SpEffects, flags, texts, icons, in-game checks
│       ├── relay.md         # Relay: flag-driven lock on graph warps, travel lock on fast travel from the Chapel and the Roundtable Hold, warps to connection entrances, the Chapel and the Roundtable Hold, second flag category, boss loot export, boss music events and export, in-game checks
│       └── weather.md       # Weather plugin: force weather + pin clock hour
├── SoulsFormats/            # SoulsFormatsNEXT git submodule (used by StaticModBuilder)
└── output/                  # Generated mod (gitignored, self-contained)
```

## Key Files

| File | Purpose |
|------|---------|
| `docs/architecture.md` | System architecture and data formats |
| `docs/dag-generation.md` | DAG generation algorithm (exit-driven routing) |
| `docs/fogmod-emevd-model.md` | FogMod EMEVD compilation model (critical mental model) |
| `docs/connection-injection.md` | Connection injection (shared entrance, ignore_pair) |
| `docs/enemy-scaling.md` | FogMod scaling model, tier 21 clamp bypass, blessing neutralization |
| `docs/zone-tracking.md` | Zone tracking for racing (region-based lookup) |
| `docs/starting-items.md` | Starting items + auxiliary flags (whetblades, Great Runes) |
| `docs/unique-item-neutralization.md` | UniqueItemNeutralizer: world copies of start-granted goods at possession cap (care package tears, whetblades, pouches) swapped for Rune Arcs in item lots + finite shop rows |
| `docs/chapel-grace.md` | Chapel of Anticipation Site of Grace (4 subsystems) |
| `docs/esd-editing.md` | ESD editing conventions and ConsistentID allocation |
| `docs/event-flags.md` | Event flag allocation and EMEVD reference |
| `docs/alternate-warp-patching.md` | AlternateFlag warp patching (flags 300/330) |
| `docs/item-randomizer.md` | ItemRandomizerWrapper (preset building, boss placement capture, shared vanilla cache) |
| `docs/boss-arena-constraints.md` | Arena-boss compatibility constraints and matching |
| `docs/care-package.md` | Randomized starting build system |
| `docs/tarnished-showcase.md` | Tarnished Pack showcase mode: `[tarnished]` config, class loadout + Torrent skin draws, graph.json v4.7 fields, flag-to-skin mapping confirmed in-game 2026-09-01 |
| `docs/untouchable-boss.md` | Aging Untouchable minor boss: the fight (partial wall, parry break, x4 broken state, no flinch until the break, immune to every status), vulnerability mechanism (copied wall event, cut row carrying the 5300 damage-level table, broken row), two-phase injector (repoint, fallback arena maps), moveset (lantern burst, frenzy beam via judge 150 and flame nova via judge 151, TAE patch), AI script (decision tree, two teleports, the near one warping on a TAE marker of the burst, cooldowns, interrupts, lupa tests), in-game checklist, engine facts and pitfalls |
| `docs/ai-scripts.md` | Battle AI scripts as SpeedFog uses them: where a script comes from (NpcThinkParam, luabnd, luagnl), goal life cycle, the act table (`Common_Battle_Activate`, `SetCoolTime`, `Approach_Act_Flex`), attack goals (`successDist`, turn parameters), movement goals, `ai:` queries, interrupts, constants, tooling, pitfalls |
| `docs/vanilla-warp-removal.md` | FogMod vanilla warp removal workaround |
| `docs/stake-removal.md` | Vanilla stake removal (RetryPoint softlock prevention) |
| `docs/startup-flag-injection.md` | StartupFlagInjector mechanism + methodology to find new gate flags |
| `docs/death-markers.md` | Bloodstain visuals at exit gates (warp anchors, DrawGroups, DeepCopy bug, entity IDs) |
| `docs/boss-trigger-lock.md` | Boss arena exit locking (TrapFlag vs BossTrigger, warp patching) |
| `docs/torrent-arena-patcher.md` | Re-enable Torrent in selected boss arenas (DisableTorrent collision flag) |
| `docs/boss-healthbar-names.md` | Healthbar names of relocated enemies: when the randomizer keeps the arena's name, graph.json `boss_names`, NpcName resolution + idempotent EMEVD repoint |
| `docs/quitout-respawn.md` | Quit-out stable position fix (PlayRegionParam restore) |
| `docs/save-backup.md` | Save backup system (daemon, recovery, config, mid-warp saves that the game cannot load) |
| `docs/game-patch-migration.md` | Elden Ring update playbook: pipeline dependencies, scenarios, ordered tasks, save handling (1.17 instance) |
| `docs/item-giving-limitations.md` | EMEVD item type constraints and workarounds |
| `docs/clusters.md` | Cluster generation from fog.txt |
| `docs/opensplit-overrides.md` | Per-warp opensplit overrides (zone_metadata.toml -> Python cluster gen + C# tag injection) |
| `docs/map-splits.md` | Splitting oversized maps with synthetic zones/fogs, grey barriers and gateless arrivals (map_splits.toml; Enir-Ilim, Fort of Reprimand, Frenzied Flame Proscription, Godrick's rear exit, Temple of Eiglay upper lift, Leyndell sanctuary barriers and Ordina instances) |
| `docs/phantom-skins.md` | Phantom skins catalog (cosmetic player auras for racing rewards) |
| `docs/title-screen.md` | Title screen artwork replacement (BC7 splice at setup) |
| `docs/winter-rendering.md` | Winter rendering research: material data model, vegetation render paths, validated levers (snow shader twin conversions, grass atlas retargets, terrain albedo retargets, frosted textures, MSB vegetation model swaps), inert levers (GrassTypeParam), pitfalls (skinned meshes vanish, SPX_DLC02 paths, isolation testing), coverage and size numbers |
| `docs/plugins/README.md` | Plugin config convention (Python passthrough) + C# contract: `SpeedFogPlugin` hooks table, `PluginRegistry` order, how to add a plugin |
| `docs/plugins/summer-theme.md` | Summer theme: boss epithets + UI banners, catalogue format, discovery |
| `docs/plugins/halloween-theme.md` | Halloween theme: kitsch text reskin, item renames |
| `docs/plugins/halloween-ambient.md` | Halloween ambient dungeon spawns (greeters, ambush packs) + gate decoration catalogue |
| `docs/plugins/halloween-icons.md` | Halloween item icon redirect (Golden Seed, Sacred Tear): 05_dummy overlay + iconId redirect, EXPERIMENT status, revert path, fallbacks |
| `docs/plugins/halloween-jumpscares.md` | Halloween jumpscares: layer draw (JumpscarePlanner), hidden c5280 actors, warp-onto-player event, ids, owed in-game checks |
| `docs/plugins/halloween-darkness.md` | Halloween darkness: vanilla evergaol gparam override re-applied from common.emevd, area interactions, rejected custom-gparam approach, owed in-game checks |
| `docs/plugins/winter.md` | Winter plugin: static mod built at bootstrap (scan of the vertex layouts, two matbin binders, 282 frosted half-resolution TPFs), `[plugin.winter]` + weather companion, text theme (Christmas, New Year and winter boss names and banners, Golden Seed and Sacred Tear renames with their icons), winter gifts (`gifts = true`: a wrapped gift after every fog gate, delivered once per entrance, catalogue, mechanism, ids and flags, deployment, owed in-game pass), racing activation lines, `WINTER FAILED` and `--no-winter`, measured sizes and times, validation status (offline diff against the spike, in-game pass done November 2026, Roundtable Hold floor and stairs, Castle Morne, `_Skin_PaintDecal` and Rennala floor passes owed), deferred families and trees |
| `docs/plugins/relay.md` | Relay plugin: lock flag on graph warps, travel lock and the Chapel and Roundtable fast travel gate, per-connection, Chapel and Roundtable warp events, flag derivation, second flag category (loot, token and page flags), boss loot export (lot table and its regeneration, warnings, graph.json merge), boss music (reading from the compiled events, the plugin's table, themes, flags, events, graph.json merge), in-game checks |
| `docs/plugins/race-items.md` | Race items plugin: goods and item tables, reserved ids and flags, goods/SpEffect rows, use and removal events, texts, icon replacement, calibration values, in-game checks |
| `docs/plugins/weather.md` | Weather plugin: force weather + pin clock hour, accepted names, event mechanism |
| `reference/fogrando-src/GameDataWriterE.cs` | Main FogRando writer (5639 lines) |
| `reference/fogrando-src/EldenScaling.cs` | Enemy scaling logic |
| `data/care_package_items.toml` | Curated item pools for care package |
| `data/item_preset.yaml` | Item preset configuration |
| `config.example.toml` | Example configuration |

## Development Guidelines

### Reference Code
- Files in `reference/` are **read-only** - extracted from FogRando for study
- When adapting FogRando code, document the source line numbers
- Key classes from SoulsIds: `GameEditor`, `ParamDictionary`
- **For in-game bugs**: Always consult FogRando sources first - we aim to match its behavior exactly

### Event Templates
- Event templates are loaded directly from FogRando's `data/fogevents.txt`
- SpeedFog aims to match FogRando behavior exactly - no custom templates
- Only add C# logic when FogRando templates cannot express the behavior

### Python (speedfog/)
- Python 3.11+
- TOML for configuration
- JSON for graph output (Python → C# interface)
- Package at root, use `uv run speedfog` from project root

### C# (writer/)
- .NET 10.0
- FogModWrapper and ItemRandomizerWrapper reference pre-built DLLs from `writer/lib/` (old SoulsFormats)
- StaticModBuilder references SoulsFormatsNEXT as a ProjectReference (git submodule at `SoulsFormats/`)
- Follow FogRando patterns for EMEVD/param manipulation

**FogModWrapper** (uses FogMod.dll directly):
| Class | Purpose |
|-------|---------|
| `Program.cs` | CLI entry + ordered phase list (`timer.Phase` labels) |
| `Pipeline/` | `Context` (state shared by the phases, each field filled by one phase) and one class per phase: `LoadInputsPhase`, `ConstructGraphPhase` (FogMod options), `InjectConnectionsPhase`, `WriteFogModPhase` (FogMod's GameDataWriterE), `PatchEmevdPhase`, `CommonEmevdPhase`, `RegulationPhase`, `ModDirPhase` |
| `GraphLoader` | Parses graph.json v4 format from Python |
| `PhantomCatalogLoader` | Loads and validates `data/phantom_skins.toml` |
| `OpenSplitOverrideLoader` | Reads `[warps."<id>"] opensplit = true` from `data/zone_metadata.toml` |
| `GameTweaksLoader` | Loads FogMod ConfigVars, startup gate flags and the six target lists (torrent arenas, spiritspring removals, remove-entities, stake removals, disable-events, pin-vanilla-maps) from `data/game_tweaks.toml` |
| `ResourceCalculations` | Pure calculation functions for starting resources |
| `ShopIdAllocator` | Shop ID allocation utilities |
| `PhaseTimer` | Per-phase timing of Program.cs pipeline steps (use this, not ad-hoc Stopwatches) |
| `ConnectionInjector` | Injects connections into FogMod's Graph, extracts warp data |
| `HelperAreaResolver` | Resolves scaling areas for enemy-randomizer helper clones (boss adds) before FogMod's writer: a group pass (clone sharing a randomizer-allocated group with its slot) and a model pass (graph.json `helper_models`, clone-named part whose model belongs to the placed source's helpers, nearest slot); also re-points misfiled vanilla arena parts (Mini Midra) |
| `StartingItemInjector` | Injects starting item events into common.emevd |
| `StartingResourcesInjector` | Injects consumables (seeds, tears, keys) via EMEVD |
| `StartingRuneInjector` | Sets starting runes on all classes via CharaInitParam.soul |
| `StartingClassRows` | Resolves the CharaInitParam rows of the selectable classes from BaseChrSelectMenuParam (covers the 1.17 Tarnished Pack classes) |
| `ClassLoadoutInjector` | Writes the Tarnished Pack showcase hand item + armor set onto CharaInitParam per starting class group (see `docs/tarnished-showcase.md`); runs before `WeaponUpgradeInjector` |
| `ClassLoadoutTextPatcher` | Replaces CharacterWriter's weapon names in the class-selection text (GR_LineHelp 297130+, every language) with the forced loadout's names |
| `RoundtableUnlockInjector` | Unlocks Roundtable Hold at game start |
| `ShopInjector` | Adds smithing stones + Sentry's Torch to Twin Maiden Husks shop; in pack-neutral seeds (`tarnished_pack` false) removes every shop row released by Tarnished Pack flag 6953 (see `docs/tarnished-showcase.md`) |
| `UniqueItemNeutralizer` | Replaces world copies of start-granted goods already at their `EquipParamGoods.maxNum` cap (care package crystal tears, whetblades, Talisman Pouches, Torrent regalia) with Rune Arcs in one-shot ItemLotParam_map/_enemy lots and finite ShopLineupParam rows, so key slots stay real rewards (see `docs/unique-item-neutralization.md`) |
| `ZoneTrackingInjector` | Injects SetEventFlag before fog gate warps for racing |
| `ErdtreeWarpPatcher` | Patches fogwarps targeting leyndell_erdtree to m11_05, NOPs SkipIfEventFlag(300) in patched events |
| `RunCompleteInjector` | Injects "RUN COMPLETE" golden banner on final boss defeat (banner text written in every language by `ModDirPhase`'s menu binder pass, shared with Ordina's inscription) |
| `ChapelGraceInjector` | Site of Grace + player spawn relocation at Chapel of Anticipation |
| `RebirthInjector` | Rebirth (stat reallocation) option at Sites of Grace via ESD |
| `ShadowRealmBlessingRemover` | Removes the DLC "Shadow Realm Blessing" entry from the grace menu ESD |
| `ScaduBlessingNeutralizer` | Neutralizes Scadutree/Revered Spirit Ash blessing SpEffects (see `docs/enemy-scaling.md`) |
| `SealingTreeWarpPatcher` | Patches Sealing Tree fogwarps to eliminate flag 330 dependency |
| `AlternateFlagPatcher` | Neutralizes Event 915, clears AlternateFlags 300/330 on game start |
| `PlayRegionPatcher` | Restores vanilla 6000/6001 play region save-limit flags that FogMod needlessly remapped |
| `VanillaWarpRemover` | Removes vanilla warp MSB assets that conflict with fog gates, and enemy parts listed in `[[remove_entities]]` (1.17 invader) |
| `StartupFlagInjector` | Sets event flags at startup in any EMEVD (open gates, etc.) |
| `EventDisabler` | Replaces the body of vanilla EMEVD events listed in `[[disable_events]]` of `data/game_tweaks.toml` by an End (Tarnished Pack NPC invasions), skipping events absent from the shipped map data |
| `VanillaMapPinner` | Ships pinned maps in the seed from FogMod's copy, the Item Randomizer's merge-dir copy, or the snapshot, so later injectors can patch them and the player's install does not fill the gap (Radahn arena tile, 1.17 invasion; also Ordina's perimeter tile, through `OrdinaEvergaol`) |
| `StakeRemover` | Removes vanilla stakes that respawn outside the DAG, targets come from `data/game_tweaks.toml` |
| `SpiritspringRemover` | Removes spiritspring jump regions (MountJump/MountJumpFall) that bypass map-splits chokepoints, targets come from `data/game_tweaks.toml` |
| `OrdinaEvergaol` | When the `ordina` map-splits zone is in the seed: keeps the vanilla evergaol events FogMod would unlink and clears FogRando's `ordinagate` requirement on the sending gate (`LoadInputsPhase`); pins the parent tile and enables the perimeter wall under its own entity id, turns the four-flame check into "two of four", and rewrites the entrance inscription in every language (`ModDirPhase`, see `docs/map-splits.md` "The Ordina Instance") |
| `HeavyDoorMessagePatcher` | Suppresses "heavy door" popup (text 4200) in common_func |
| `IntroCutscenePatcher` | Replaces the new-game intro cutscene (PlayCutsceneToPlayerWithWeatherAndTime 10000040) in event 10010020 of m10_01_00_00 by SetCurrentTime(23:45) + ChangeWeather(Default) (see `docs/chapel-grace.md`) |
| `DeathMarkerInjector` | Bloodstain markers at exit gates, fog gates and warps (MSB assets + EMEVD SFX) |
| `GateGeometry` | Shared gate FullName parsing, ASide/BSide resolution, warp anchor lookup and asset resolution (a warp's asset is its fog.txt `Location`, in the warp's tile or an LOD parent tile (`ParentTiles`, `TileOffset`), or FogMod's `MakeFrom` asset found by model and position; a warp's arc faces its asset's front, turned by a return portal's `CustomWarp`), deterministic arc offset generation (extracted from `DeathMarkerInjector`) |
| `BossTriggerInjector` | Locks boss arena exit fog gates by setting TrapFlag before entrance warp |
| `TorrentArenaPatcher` | Re-enables Torrent in selected boss arenas by flipping `Collision.DisableTorrent`, targets come from `data/game_tweaks.toml` |
| `WeatherInjector` | Forces a fixed weather and optionally pins the clock hour via a looping common.emevd event (opt-in via `[plugin.weather]`) |
| `HalloweenDarknessInjector` | Keeps the vanilla evergaol gparam override (sub ID 0) active via a looping common.emevd event, and repoints vanilla fast-loop overrides (Academy event 14002689) to it in the mod output (opt-in via `[plugin.halloween]` `darkness`, see `docs/plugins/halloween-darkness.md`) |
| `WeaponUpgradeInjector` | Weapon upgrade initialization for starting weapons with ashes of war |
| `PhantomCatalogInjector` | Bakes phantom skin catalog (cosmetic auras) into PhantomParam/SpEffectVfxParam/SpEffectParam |
| `OpenSplitInjector` | Tags entrances with `opensplit` before `Graph.Construct` (see `docs/opensplit-overrides.md`) |
| `MapSplitsInjector` | Injects map_splits.toml synthetic zones/fogs into AnnotationData before `Graph.Construct`, plus barriers (ignored `norandom` entrances FogMod still builds) and arrivals (opensplit warps into a split zone, which takes over the exit warp's open source); splits EnemyAreas (see `docs/map-splits.md`) |
| `SpeedFogPlugin` | Base class of the C# side of a `[plugin.<name>]` table: no-op hooks the phases call (`AfterFogModWrite`, `OnPatchEmevd`, `OnCommonEmevd`, `OnRegulation`, `TextThemeName`, `OnModDirMsb`, `OnModDirLate`); plugin state lives in the object (see `docs/plugins/README.md`) |
| `PluginRegistry` | Creates the enabled, known plugins in execution order (summer, weather, halloween, winter, race_items, relay) at the end of `LoadInputsPhase` and names them from its entries (plugin classes do not repeat their config key); each parses its table on creation |
| `SummerPlugin` / `WeatherPlugin` / `HalloweenPlugin` / `WinterPlugin` / `RaceItemsPlugin` / `RelayPlugin` | The plugins (`WinterPlugin`: text theme with its two item icons and `[plugin.winter] gifts`, see `docs/plugins/winter.md`; `RaceItemsPlugin`: see `docs/plugins/race-items.md`; `RelayPlugin`: see `docs/plugins/relay.md`); `HalloweenPlugin` owns the parsed settings, the jumpscare plan and the regulation-to-MSB row guards |
| `WinterGiftsPlan` | Builds the gift arrival plan from `RegionToFlags`, `event_map` and graph.json `winter_gifts` (connection flags only; an alternate side gets its own arrival; fails on a flag without a gift, a region with two keys, more than 400 regions) and appends the arrival flags (1050298000 + i) to `RegionToFlags`; each arrival's delivered flag (1050298600 + i) follows from its index |
| `WinterGiftsRegulationInjector` | Writes the one gift goods every kind shares (1450900, pickup dialog on every award), its ItemLotParam_map row (1450900, no flag), its marker SpEffect (1450950) and the effect SpEffects (catalogue ids in 1451000-1451099) into regulation.bin through `ParamCells` |
| `WinterGiftsEmevdInjector` | Writes the per-region arrival events (arrival flag polled every 10 frames, gift delivered once per region through its delivered flag 1050298600 + i, load wait on flag 2200 bounded at 15 s, then the gift marker off, the drawn kind's wrapped flag 1050298550 + k raised and the gift awarded through its item lot for the pickup dialog), per-kind use events (the kind's wrapped flag and the goods' marker in one condition group), effect loops (a zone gift's permanent effect applied only when missing, cleared by the next arrival and by the loop once the flag drops) and the darkness loop into common.emevd (see `docs/plugins/winter.md`, "Gifts") |
| `WinterGiftsTextInjector` | Gift goods texts (item_dlc02.msgbnd.dcx) and the blinking reveal texts (EventTextForMap.fmg of menu_dlc02.msgbnd.dcx, 1450900 + k), engus + frafr |
| `ParamCells` | `SetExact`: writes a param cell by field name, refusing unknown fields and values the cell type cannot hold exactly; shared by `RaceItemsPlugin` and the winter gift rows |
| `ItemLotRows` | `AddSingleItem`: a flagless ItemLotParam_map row (clone of lot 50000) holding one item, refusing a row at its id or the next one (the game awards the row after a lot with it); an EMEVD `AwardItemLot` of it shows the pickup popup, which `DirectlyGivePlayerItem` and the racing mod's item injection do not. Used by the winter gift lot and the Talisman Thief's talisman lots |
| `TextTheme` | Cosmetic text reskins per theme, summer + halloween + winter, applied by `ModDirPhase` for each plugin's `TextThemeName` |
| `MsgBndEditor` | Shared msgbnd editing for the engus + frafr text injectors (`TextTheme`, `BossNameInjector`, race item and winter gift texts) and `ModDirPhase`'s all-language menu binder pass (run complete banner, Ordina inscription): mod copy over vanilla, written only on change |
| `BossNameInjector` | Healthbar names of relocated enemies (graph.json `boss_names`): resolves each name to a NpcName id (exact vanilla engus match, else a `SpeedFogIds.BossNameFmgIds` entry written to engus + frafr) and repoints the arena's `DisplayBossHealthBar` nameId in the map EMEVD, leaving alone the arenas the randomizer already named; runs before `TextTheme` and hands it the allocated {name -> id} so a theme can reskin them by `boss_name` (see `docs/boss-healthbar-names.md`) |
| `TextThemeCatalogLoader` | Loads and validates `data/plugins/<theme>.toml` |
| `HalloweenPluginSettings` | Parses `[plugin.halloween]` parameters (`greeters`, `ambushes`, `darkness`, `jumpscares`, `jumpscare_mode`, `jumpscare_delay`) from graph.json's plugin table; `greeters`/`ambushes` take a boolean or a species name (`"untouchable"`/`"wormface"`, `"skeleton"`/`"basilisk"`) |
| `JumpscarePlanner` | Draws the Halloween jumpscare layers from the graph seed (dungeon layers whose clusters all have a dungeon map, an entry flag and no boss zone), plans one actor per (armed cluster, dungeon map), and the entered/left mirror flags appended to `RegionToFlags` (the racing mod clears zone-tracking flags on capture) |
| `HalloweenJumpscareInjector` | Writes the jumpscare actor NpcParam row, places the hidden c5280 actors (driven by HalloweenAmbientPass) and one warp-onto-player event per actor (opt-in via `[plugin.halloween]` `jumpscares`, see `docs/plugins/halloween-jumpscares.md`) |
| `HalloweenGateAnchors` | Shared exit-gate anchor collection for the two ambient injectors (source cluster resolved through GraphNode.Zones; decor set includes the start cluster, spawn set does not) |
| `AmbientSpawnInjector` | Places optional hostile greeters (Aging Untouchable or Wormface, vanilla AI with a `GREETER_AGGRO_DIST` 10 m aggro radius via NpcThinkParam clone, flat `GREETER_TIER` stats, no runes/drop via NpcParam clone) + optional decorative ambush packs (skeletons or basilisks, token HP, near-zero attack via NpcParam clone, status attacks such as Deathblight untouched) at the anchored exit gates (opt-in via `[plugin.halloween]`, see `docs/plugins/halloween-ambient.md`); runs after GateDecorInjector |
| `GateDecorInjector` | Places catalogue-driven ambient decorations at the same exit gates from `data/plugins/halloween_decorations.toml`, on a per-gate ground estimate (vanilla assets + enemies) |
| `HalloweenDecorLoader` | Loads and validates `data/plugins/halloween_decorations.toml` (Core) |
| `UntouchableBossInjector` | Aging Untouchable minor boss: NpcParam clone (immune to every status) + partial damage-cut SpEffect carrying vanilla's boss damage-level table (5300 folded in: no flinch until the break), partial wall (the vanilla immunity wall swapped for the cut in the wall event the randomizer copies per placed boss, so the first parry clears it and applies a x2 broken state), boss think row + behavior variation + beam bullet + flame-nova bullet chain (Midra's, cloned and fanned out) + madness-free lantern pulses when the static assets exist, repoints enemy-randomizer placements (NPCParamID, ThinkParamID); in every seed, boss placed or not, the near-warp marker SpEffect row the static anibnd applies on every burst (`ApplyNearWarpMarker`), see `docs/untouchable-boss.md` |
| `HalloweenIconInjector` | Repoints Golden Seed/Sacred Tear `EquipParamGoods.iconId` to the Halloween 05_dummy overlay textures through `ThemeIconRedirect` (opt-in via `[plugin.halloween]`, see `docs/plugins/halloween-icons.md`) |
| `ThemeIconRedirect` | Shared goods iconId redirect of the Halloween and winter themes (each plugin passes its (goods row, icon id) pairs; winter runs last and wins) |

**ItemRandomizerWrapper** (uses RandomizerCommon.dll directly):
| Class | Purpose |
|-------|---------|
| `Program.cs` | CLI entry, loads item_config.json, calls Randomizer.Randomize() |

**ItemRandomizerWrapper.Core** (shared library):
| Class | Purpose |
|-------|---------|
| `ArgParser` | CLI argument parsing for item randomizer |
| `Models` | Data models (item config, boss placement) |

**FmgNameExtractor** (standalone tool):
| Class | Purpose |
|-------|---------|
| `Program.cs` | Extracts FMG names from game data, outputs `data/i18n/fmg_names.json` |

**Key FogMod classes** (from FogMod.dll):
| Class | Purpose |
|-------|---------|
| `GameDataWriterE` | Main writer - handles all EMEVD/params/MSB |
| `Graph` | Nodes/edges representing fog connections |
| `RandomizerOptions` | Configuration options (crawl, scale, etc.) |
| `AnnotationData` | Parsed fog.txt data |

**StaticModBuilder** (uses SoulsFormatsNEXT, runs as separate process):
| Class | Purpose |
|-------|---------|
| `Program.cs` | CLI entry, runs all post-processing patches |
| `GraceAnimationPatcher` | Speeds up grace sit/discover animations via TAE event 608 |
| `UntouchableTaePatcher` | Retargets seven bullet events of c5280 animation 3004: four to judge 150 (the boss's beam carrier) and three between them to judge 151 (the flame nova); adds to the burst 3001, right after its hit, a copy of 3000's warp-marker event applying the near-warp marker (the boss's near teleport warps on it, Jori's shape); inert for ambient untouchables, layout-guarded |
| `TitleScreenPatcher` | Redirects the title sprite to a standalone composited badge texture in 02_title.tpf.dcx (~1.5 MB shipped, see `docs/title-screen.md`) |
| `WinterModBuilder` | Builds `data/mods/speedfog-winter/` (`--winter-dir`, opt-in output): runs the catalogue load, retarget check, layout scan, material binders, texture packs and the overlay copy in order into `<dir>.building`, writes the report, then moves the folder into place; on an input failure prints `WINTER FAILED: <reason>`, leaves no folder and lets the rest of the bootstrap continue, any other exception is cleaned up and rethrown (see `docs/plugins/winter.md`) |
| `WinterCatalogLoader` / `WinterCatalog` | Load and validate `data/plugins/winter_materials.toml` and `winter_textures.toml` |
| `MaterialLayoutScanner` / `MaterialLayouts` / `FlverMaterialTable` / `MatbinNames` | Scan every mapbnd and geombnd FLVER for what the vertex layouts provide per matbin: skinned meshes (excluded from conversion: the snow shaders have no skinned permutation) and UV sets (a matbin drawn with fewer UV sets than its twin's vertex shaders read, `uv_sets` in the catalogue, stays vanilla: the mesh would not be drawn) |
| `WinterMaterialBuilder` / `MatbinConverter` / `MatbinRetargeter` | Rewrite the two material binders: texture retargets, conversion to the vanilla snow twins, terrain albedo retarget |
| `WinterTextureBuilder` / `FrostEncoder` / `DdsImage` | Frost 282 TPFs (foliage, elevator, lever, staircase, Roundtable floor and stairs, and Castle Morne structure textures) at half resolution (albedos re-encoded BC1 1-bit alpha at the catalogue's `FrostStrength`, normal or heavy; other textures lose their top mip) |
| `WinterOverlay` | Copies every file under `data/mods-src/speedfog-winter/` (the Torrent skin binders) verbatim into the winter build; optional folder, a collision with a built file fails the build |
| `WinterReport` | Writes `data/mods/speedfog-winter.report.txt` (not shipped) |
| `ItemIconPatcher` | Ships the Halloween icons (Golden Seed/Sacred Tear), the 21 race item icons (20 item icons + the Race Item goods' item box), the winter gift icon (60415, `[icon]` of `data/plugins/winter_gifts.toml`) and the winter theme icons (60416-60417, Golden Seed and Sacred Tear) as one 05_dummy.tpf.dcx superset, a 160x160 `MENU_ItemIcon_<id>` and a `MENU_Knowledge_<id>` (inventory detail panel; 160x160 too, reusing the small encode: the vanilla 1024/512 sizes cost minutes of BC7 under Wine) per icon, both from one square PNG; records the id, PNG name and SHA-256 of every icon in the sibling `<icons-dir>.inputs.json` once both variants are written, the record `stale_icon_overlay` (`speedfog/packaging.py`) compares to the sources (`--icons-dir`, opt-in overlay output, see `docs/plugins/halloween-icons.md`, `docs/plugins/race-items.md` and `docs/plugins/winter.md`) |
| `DdsAtlas` | DX10 DDS header parsing + block-aligned BC7 extract + standalone DDS build |
| `LayoutFile` | Menu .layout XML helpers (find/remove SubTexture entries) |

**Key RandomizerCommon classes** (from RandomizerCommon.dll):
| Class | Purpose |
|-------|---------|
| `Randomizer` | Main entry point - orchestrates randomization |
| `RandomizerOptions` | Configuration (item, enemy, seed, difficulty) |
| `Permutation` | Item placement logic |
| `PermutationWriter` | Writes randomized items to params/EMEVD |
| `GameData` | Loads game files from diste/ |

### Zone Data
- Zone definitions extracted from FogRando's `fog.txt` into `clusters.json`
- Zone→map mapping stored in `clusters.json` under `zone_maps`
- Zone types: `legacy_dungeon`, `mini_dungeon`, `boss_arena`, `major_boss`, `start`, `final_boss`
- Weight defaults in `data/zone_metadata.toml`, overrides per zone
- Weight = approximate duration in minutes
- Zone conflicts declared in `zone_metadata.toml` via `conflicts_with` (e.g., Margit/Morgott mutual exclusion)

### FogMod Options
Key options set by FogModWrapper for SpeedFog:

| Option | Value | Purpose |
|--------|-------|---------|
| `crawl` | true | Dungeon crawler mode - enables tier progression |
| `unconnected` | true | Allow edges without vanilla connections |
| `req_backportal` | true | Enable return warps from boss rooms |
| `scale` | true | Apply enemy scaling per tier |

ConfigVars in `data/game_tweaks.toml` (loaded by `LoadInputsPhase`) set all key items to TRUE (given at start).

## FogRando Reference Points

When implementing features, refer to these sections in `GameDataWriterE.cs`:

| Feature | Lines | Notes |
|---------|-------|-------|
| Load game data | L37-70 | MSBs, EMEVDs, params |
| Fog models | L190-194 | AEG099_230/231/232 |
| Create fog gate | L262+ | `addFakeGate` helper |
| EMEVD events | L1781-1852 | Event creation |
| Scaling | L1964-1966 | EldenScaling integration |
| Write output | L4977-5030 | Params, EMEVDs |

## Setup

```bash
# 1. Install Python dependencies (from project root)
uv pip install -e ".[dev]"

# 2. Initialize SoulsFormatsNEXT submodule (used by StaticModBuilder)
git submodule update --init

# 3. Install sfextract (for extracting DLLs from .NET single-file executables)
dotnet tool install -g sfextract

# 4. Download mods from Nexusmods (requires account):
#    - FogRando: https://www.nexusmods.com/eldenring/mods/3295
#    - Item Randomizer (optional): https://www.nexusmods.com/eldenring/mods/428

# 5. Extract dependencies and generate the static mod (both mods recommended)
python tools/bootstrap.py \
  --game-dir /path/to/ELDEN_RING/Game \
  --fogrando /path/to/FogRando.zip \
  --itemrando /path/to/ItemRandomizer.zip

# Item Randomizer v0.12+ ships only a diste/Vanilla/ stub (regulation.bin;
# the manifest is diste/Base/files.txt since v0.12.2, diste/Vanilla/files.txt
# in v0.12 final and v0.12.1, both read by the cache check);
# ItemRandomizerWrapper self-extracts the rest from
# --game-dir's BHD/BDT archives (needs the archives present), then reuses the
# cache on later runs. The bootstrap fills it as its last step so parallel
# generations never extract it at the same time. See docs/item-randomizer.md.
# The bootstrap also refreshes FogMod's eldendata snapshot from --game-dir
# (the FogRando zip data is pre-1.17); pass --no-refresh to keep the zip
# contents on a game-patch day (see docs/game-patch-migration.md).

# The bootstrap also builds the winter static mod (data/mods/speedfog-winter/,
# StaticModBuilder --winter-dir): about 5 minutes on a local game copy, the
# longest step. Pass --no-winter on a machine that never generates
# [plugin.winter] seeds. A failure prints WINTER FAILED and does not abort the
# bootstrap, which ends with a "Winter mod not built" line; packaging a winter
# seed then refuses (see docs/plugins/winter.md). The Torrent skin binders under
# data/mods-src/speedfog-winter/ (not tracked) ride along when the folder is there.

# Or extract only FogRando (legacy mode)
python tools/bootstrap.py \
  --game-dir /path/to/ELDEN_RING/Game \
  --fogrando /path/to/FogRando.zip

# --game-dir is required (provides oo2core_6_win64.dll for dotnet publish
# and enables StaticModBuilder static mod generation).

# 6. Build C# writers (done automatically by setup, or manually)
cd writer/FogModWrapper && dotnet build
cd writer/StaticModBuilder && dotnet build
cd writer/ItemRandomizerWrapper && dotnet build
```

## Commands

```bash
# Generate a run (from project root)
uv run speedfog config.toml --logs
# Creates seeds/<seed>/graph.json and logs/spoiler.txt and logs/generation.log

# Python tests
pytest -v

# C# FogModWrapper - build and publish
cd writer/FogModWrapper
dotnet build
dotnet publish -c Release -r win-x64 --self-contained -o publish/win-x64

# FogModWrapper - run (Linux with Wine)
wine publish/win-x64/FogModWrapper.exe \
  <seed_dir> \
  --game-dir <game_dir> \
  --data-dir ../../data \
  -o output

# Example paths:
#   seed_dir: seeds/212559448 (contains graph.json and logs/)
#   game_dir: /data/thewall/Game (ELDEN RING/Game folder)

# ItemRandomizerWrapper - build and publish
cd writer/ItemRandomizerWrapper
dotnet build
dotnet publish -c Release -r win-x64 --self-contained -o publish/win-x64

# ItemRandomizerWrapper - run (generates randomized items)
wine publish/win-x64/ItemRandomizerWrapper.exe \
  item_config.json \
  --game-dir <game_dir> \
  -o temp/item-randomizer

# item_config.json format:
# {"seed": 12345, "difficulty": 50, "options": {"item": true, "enemy": false}}

# Play! (output is self-contained with ModEngine 2 + launcher)
./output/launch_speedfog.bat
```

## Testing

```bash
# Python - all tests
pytest -v

# Python - with coverage
pytest --cov=speedfog

# Backup/recovery script tests (tests/test_backup_store.py) need PowerShell 7,
# skipped otherwise: dotnet tool install -g PowerShell

# Tools tests (generate_clusters.py, generate_relay_boss_loot.py)
cd tools && pytest test_generate_clusters.py test_generate_relay_boss_loot.py -v

# C# - all unit tests
dotnet test writer/SpeedFog.slnx
```

There is no automated end-to-end test of the generated mod: build a seed and
verify it in-game (see Debugging below).

## Debugging

### Philosophy

1. **Match FogRando behavior**: SpeedFog aims to closely replicate FogRando's in-game behavior. When investigating issues, always consult `reference/fogrando-src/` first.

2. **Prefer FogRando parity**: Fix issues by consulting FogRando sources first. Event templates come directly from `data/fogevents.txt` (copied from FogRando).

3. **Reference-driven debugging**: For any in-game problem (fog gates not working, warps failing, scaling issues), first find the equivalent FogRando implementation in `reference/`.

### Generation Timing

Every line streamed from the C# wrappers is prefixed with elapsed time (`[+  12.3s]`, see `speedfog/proc.py`), turning phase-boundary log lines (including FogMod's and RandomizerCommon's `notify` output) into a phase-level profile. FogModWrapper additionally prints a per-phase "Timing breakdown" summary at the end (`PhaseTimer` in FogModWrapper.Core), and the Python pipeline prints its own step breakdown with `-v`. To time a new pipeline step in C#, add a `timer.Phase(...)` call in `Program.cs` instead of an ad-hoc Stopwatch.

### dump_emevd_warps Tool

`tools/dump_emevd_warps/` is a .NET console app for inspecting compiled EMEVD files. Essential for diagnosing warp, flag, and event issues in mod output.

```bash
# Build
cd tools/dump_emevd_warps && dotnet build

# Dump warp instructions from mod output
dotnet run -- dump output/mods/fogmod/event/
dotnet run -- dump output/mods/fogmod/event/ --map-filter m61_44_45

# Dump all instructions in a specific event
dotnet run -- dump output/mods/fogmod/event/ --event 1040290310
dotnet run -- dump output/mods/fogmod/event/ --event all

# Search for all references to a flag (setters, checkers, brute-force scan)
dotnet run -- search output/mods/fogmod/event/ --flag 330

# Trace event initialization (find InitializeEvent calls + parameter data)
dotnet run -- init output/mods/fogmod/event/ --event 1040290310

# Dump RetryPoints (Stakes of Marika) with activation flag/radius/region
dotnet run -- retrypoints output/mods/fogmod/map/mapstudio/ --map-filter m61_49_43
```

### game_inspect Tool

`tools/game_inspect/` is a .NET console app for inspecting game data (SFX bundles, MSB assets, EMEVD events). Requires Wine on Linux (uses Oodle decompression).

```bash
# Build and publish (needed for Wine)
cd tools/game_inspect && dotnet publish -c Release -r win-x64 --self-contained -o publish/win-x64

# List SFX IDs in a range within commoneffects
wine publish/win-x64/game_inspect.exe /data/thewall/Game/sfx/ --bundle commoneffects --range 800000-810000

# Search for a specific SFX ID across all bundles
wine publish/win-x64/game_inspect.exe /data/thewall/Game/sfx/ --search 42

# Find MSB entity by ID across all maps in a directory
wine publish/win-x64/game_inspect.exe dump-entity <msb-dir> <entity-id>

# List all assets matching a model name in an MSB
wine publish/win-x64/game_inspect.exe find-model <msb-file> AEG099_090

# List all parts and regions near a position, sorted by distance (default radius 15m)
wine publish/win-x64/game_inspect.exe near <msb-file> 76.7 303.2 127.2 --radius 20

# Compare two assets by entity ID (shows all property differences)
wine publish/win-x64/game_inspect.exe compare <msb-file> <eid1> <eid2>

# Check EMEVD event 0 for instructions referencing entity IDs in 755895xxx range
wine publish/win-x64/game_inspect.exe check-emevd <emevd-file> 0

# List all enemy parts in an MSB with model, NpcParam, entity ID, position, groups
wine publish/win-x64/game_inspect.exe list-enemies <msb-file>

# List parts with a non-unit MSB scale (Enemy + Asset; one MSB or a whole mapstudio dir)
wine publish/win-x64/game_inspect.exe scan-scale <msb-or-mapstudio-dir> [--map-filter m21] [--enemies-only]

# Dump a row from regulation.bin (decrypts ER regulation, applies paramdef XML).
# Use --def-name when the paramdef basename differs from the param (e.g. SpEffect
# for SpEffectParam). Use --field to restrict output to fields containing a
# substring (repeatable).
wine publish/win-x64/game_inspect.exe dump-param <regulation.bin> NpcParam --row 44200120 \
  --defs ../../writer/FogModWrapper/eldendata/Defs --field hp --field spEffectID
wine publish/win-x64/game_inspect.exe dump-param <regulation.bin> SpEffectParam --row 7800254 \
  --defs ../../writer/FogModWrapper/eldendata/Defs --def-name SpEffect --field maxHpRate
wine publish/win-x64/game_inspect.exe dump-param <regulation.bin> NpcParam --prefix 4420 \
  --defs ../../writer/FogModWrapper/eldendata/Defs
# --all lists every row; with --prefix/--all, --field appends the matching
# cells inline (one row per line, pipeable: this feeds speedfog-racing's
# tools/generate_weapons.py together with dump-fmg).
wine publish/win-x64/game_inspect.exe dump-param <regulation.bin> EquipParamWeapon --all \
  --field wepType --defs ../../writer/FogModWrapper/eldendata/Defs

# Dump every FMG entry of a msgbnd (fmg name, ID, text), optionally filtered by
# a case-insensitive substring. Output is UTF-8.
wine publish/win-x64/game_inspect.exe dump-fmg <game>/msg/engus/item_dlc02.msgbnd.dcx [substring]

# Game patch triage (see docs/game-patch-migration.md). check-params applies the
# bundled Defs to every param exactly like SoulsIds does for FogMod and lists the
# ones that fail (exit code 2), plus row-count differences against a reference
# regulation.bin (--all lists every param). diff-msb / diff-emevd compare the
# same map across two game versions (added/removed/moved parts, regions, events;
# added/removed/changed EMEVD events). diff-param lists rows added/removed and
# cells changed per param between two regulation.bin. bnd-list identifies DCX
# files an unpacker could not name.
wine publish/win-x64/game_inspect.exe check-params <new-regulation.bin> \
  --defs ../../writer/FogModWrapper/eldendata/Defs --reference <old-regulation.bin> [--all]
wine publish/win-x64/game_inspect.exe diff-param <old-regulation.bin> <new-regulation.bin> \
  --defs ../../writer/FogModWrapper/eldendata/Defs [--param RideParam] [--rows-only]
wine publish/win-x64/game_inspect.exe diff-msb <old.msb.dcx> <new.msb.dcx>
wine publish/win-x64/game_inspect.exe diff-emevd <old.emevd.dcx> <new.emevd.dcx>
wine publish/win-x64/game_inspect.exe bnd-list <game>/_unknown/*

# Vanilla EMEVD under Wine. dump_emevd_warps runs natively on FogMod output
# (DFLT-compressed) but needs Oodle for the game's own KRAK-compressed EMEVDs,
# which has no Linux build. dump-event prints every instruction of one event;
# find-int lists every 4-byte aligned argument slot holding a value (flag, entity ID).
wine publish/win-x64/game_inspect.exe dump-event <game>/event/m11_00_00_00.emevd.dcx 11002930
wine publish/win-x64/game_inspect.exe find-int <game>/event/m11_00_00_00.emevd.dcx 6953
```

### Investigation Tips

**Warp destinations wrong (wrong map variant):**
1. Use `dump_emevd_warps dump --map-filter` to inspect WarpPlayer instructions in the affected map's EMEVD
2. Check if the warp uses an `AlternateFlag` (see `docs/alternate-warp-patching.md`) — look for two WarpPlayer instructions in the same event targeting different map variants
3. Use `dump_emevd_warps search --flag <flag_id>` to find all setters/checkers for the controlling flag
4. Check `fog.txt` Entrances section for `AlternateOf` declarations on the affected zone
5. If a flag is being set by something outside EMEVD (save state, params), patch the warp destinations directly rather than chasing the flag source

**Identifying FogMod-generated events vs vanilla:**
- FogMod warp regions are >= 755890000 (`FOGMOD_ENTITY_BASE`)
- FogMod event IDs are typically in the 1040290xxx range
- Manual fogwarp events may use parameterized entity IDs (shows as `entity_id=0` in raw instructions) — use `init` mode to resolve actual values from InitializeEvent args

**EMEVD events not triggering:**
- Check event templates in `data/fogevents.txt` against FogRando source in `reference/`
- Verify common events are initialized by FogMod's GameDataWriterE
- Confirm entity IDs exist in the target MSB

**Fog gates not visible:**
- Compare `fog_data.json` entries with FogRando's gate creation in `GameDataWriterE.cs:L262+`
- Check model names (AEG099_230/231/232)

**Enemy scaling incorrect:**
- Compare with `EldenScaling.cs` tier definitions
- Verify SpEffect IDs match game params

## Important Notes

- One-way paths (coffins, drops) excluded in v1
- Key items given at start to prevent softlocks
- Enemy scaling uses tiers 1-34 (vanilla's full range)
- **Do NOT commit `data/clusters.json`** — it is generated by `tools/generate_clusters.py` from `data/fog.txt` and is gitignored. It varies depending on the FogRando version used to extract dependencies. Similarly, `data/fog_data.json` and other gitignored data files should never be committed.

## Data Sources

| Data | Source | Format |
|------|--------|--------|
| Key item IDs | `data/fog.txt` L3258-3358 | `ID: 3:XXXX` |
| Zone definitions | `data/fog.txt` Areas section | YAML |
| Warp positions | `data/fog.txt` Entrances section | YAML |
| Enemy scaling tiers | `data/foglocations2.txt` EnemyAreas section | YAML |
| EMEVD instructions | `data/er-common.emedf.json` | JSON |
| Scaling logic | `reference/fogrando-src/EldenScaling.cs` | C# |

## Data Formats

### graph.json v4.20 (Python → C# + visualization + racing)

```json
{
  "version": "4.20",
  "seed": 212559448,
  "options": {"scale": true, "shuffle": true},
  "plugins": {"summer": {"enabled": true}},
  "nodes": {"cluster_id": {"type": "legacy_dungeon", "display_name": "Stormveil Castle", "zones": [...], "layer": 1, "tier": 5, "weight": 15, "exits": [{"fog_id": "AEG099_002_9000", "text": "Godrick front", "from": "stormveil", "to": "other_cluster_id"}], "entrances": [{"text": "before main gate", "from": "source_cluster_id", "to": "stormveil_start", "to_text": "Stormveil Castle Start"}]}},
  "edges": [{"from": "cluster_id_1", "to": "cluster_id_2"}],
  "connections": [
    {"exit_area": "zone1", "exit_gate": "m10_...", "entrance_area": "zone2", "entrance_gate": "m31_...", "flag_id": 1050294000}
  ],
  "area_tiers": {"zone1": 1, "zone2": 5},
  "event_map": {"1050294000": "cluster_id"},
  "finish_event": 1050294002,
  "items_spawned_flag": 1050290000,
  "enemy_assignments": {"30001800": "2049420200"},
  "boss_names": {"30001800": {"name": "Aging Untouchable", "map": "m30_00_00_00"}},
  "helper_models": {"40010800": ["c3000", "c3020"]},
  "class_loadout": {"weapons": [{"id": 3560000, "name": "Leontiel's Greatsword"}, ...], "shields": [{"id": 31540000, "name": "Silver Grooved Shield"}, ...], "armor_sets": [[5350000, 5350100, 5350200, 5350300], ...]},
  "torrent_skins": {"unlock": true, "default_flag": 6702},
  "tarnished_pack": false
}
```

- `nodes`/`edges`: DAG topology for visualization tools
- `connections`/`area_tiers`: FogModWrapper consumption (unchanged from v2)
- `event_map`: flag_id (str) → cluster_id mapping for racing zone tracking
- `finish_event`: flag_id set on final boss defeat
- `items_spawned_flag`: saved flag (1050290000) used as one-shot guard for item delivery
- `plugins`: verbatim copy of `[plugin]` config table; C# `PluginRegistry` creates the enabled plugins (via `GraphData.IsPluginEnabled(name)`) (added v4.4)
- `enemy_assignments`: optional `{arena_entity_id: source_entity_id}` map (both decimal strings), the same enemy-randomizer placement mapping already computed in `speedfog/item_randomizer.py` and shipped to ItemRandomizerWrapper as `item_config.json`, now also patched into graph.json (`patch_graph_enemy_assignments`) so FogModWrapper can locate placed bosses; absent or empty when no assignments were made (added v4.5, `GraphData.EnemyAssignments`, consumed by `UntouchableBossInjector`, see `docs/untouchable-boss.md`)
- `class_loadout`: optional, `[tarnished] starting_loadout`'s shuffled weapon/shield/armor-set permutations for the starting classes (weapon always in the right hand, shields once each on occupied left hands, armor per occupied slot; mechanism-named, not pack-named: `[tarnished]` is only its first producer); absent when the option is off (added v4.6, reshaped v4.7, `GraphData.ClassLoadout`, consumed by `ClassLoadoutInjector`, see `docs/tarnished-showcase.md`)
- `torrent_skins`: optional, `[tarnished] unlock_torrent_skins`'s unlock flag plus a resolved `default_flag` (6701-6703) for the pre-selected Torrent skin; absent when the option is off (added v4.6, `GraphData.TorrentSkins`, consumed by `StartingItemInjector`, see `docs/tarnished-showcase.md`)
- `unused_exits`: per node, the number of its cluster's `exit_fogs` that no edge takes, neither as an outgoing edge's exit fog nor as an incoming edge's entry fog (the side the runner came in by); `0` on the end node. Not the generator's free-exit count, which keeps an `allow_entry_as_exit` arena's entry gate as free (added v4.13, consumed by speedfog-racing)
- `race_items`: optional `{goods: {goods_key: {goods_id, use_flag, remove_flag, icon, icon_id}}, items: {item_key: {name, icon, icon_id, goods, effect_speffect, duration_ms, impact_speffect}}, talismans: [{id, name, flag, give_flag}], junk_weapons: [{id, name}], hunter: {chr_id, think_param, npc_params}}`, the catalog of `data/plugins/race_items.toml` (`load_race_items_catalog`): the two goods rows (`shield`, the passive Shield; `race_item`, the usable Race Item whose icon the racing mod rewrites to the held item) and the items, each pointing at one goods by key; `use_flag`, `effect_speffect`, `duration_ms` and `impact_speffect` (the SpEffect the racing mod applies once when the item lands, after its effect) are `null` where there is none; written only when `[plugin.race_items] enabled` (added v4.11, split into goods and items v4.12, `talismans`, `junk_weapons` and `hunter` v4.14, `impact_speffect` v4.18, the talismans' `give_flag` (the flag the racing mod raises on the thief's side, whose event awards the talisman's item lot with the pickup popup) v4.19, consumed by speedfog-racing)
- `relay`: optional `{lock_flag, chapel_warp_flag, travel_lock_flag, roundtable_warp_flag, warp_flag_base, zone_flag_base, warp_flag_count, token_flag_base, token_bits}`, the flag ids of the relay plugin, written only when `[plugin.relay] enabled` (added v4.15, the travel lock, roundtable warp and token flags v4.16, `music` v4.20, consumed by speedfog-racing). After the build, `speedfog/relay_loot.py` adds `loot`, `{boss_flag: {runes, rune_speffect, received_flag, pickup_flags, items: [{id, qty}]}}`, merged from the `relay_loot.json` FogModWrapper writes (what each boss but the final one gives, read from the final game params) and then deletes it, then `speedfog/relay_music.py` adds `music`, `{heat_flags: [heat_flag_1, heat_flag_2], bosses: {boss_flag: {flag, heat_up_flags}}}`, merged the same way from `relay_music.json` (for each boss of the graph, the final one included, whose music the build read: the flag that plays its theme and the game's flags of its later movements); a build without either file fails, and with `--no-build` the block has neither `loot` nor `music` (see `docs/plugins/relay.md`, "Boss loot" and "Boss music")
- `winter_gifts`: optional `{"<connection flag id>": "<gift key>"}`, one gift key per connection (the connections of a shared entrance carry the same key), drawn per seed from `data/plugins/winter_gifts.toml`; written only when `[plugin.winter] gifts = true` (added v4.17, `GraphData.WinterGifts`, consumed by `WinterPlugin`, see `docs/plugins/winter.md`, "Gifts")
- `boss_names`: optional `{arena_entity_id: {name, map}}`, one entry per `enemy_assignments` entry: the placed entity's own name (the placement's `healthbar_name`, which differs from `randomized_bosses` for a group fight) and the map whose EMEVD shows the arena's healthbar. The injector repoints only the arenas the randomizer did not name itself (added v4.8, `GraphData.BossNames`, consumed by `BossNameInjector`, see `docs/boss-healthbar-names.md`)
- `helper_models`: optional `{arena_entity_id: [model, ...]}` for the `enemy_assignments` entries whose source owns `Class: Helper` entries in enemy.txt: the models of the helper clones the randomizer places in the arena, so FogModWrapper can scale them with the boss; absent when no placed source has helpers (added v4.9, `GraphData.HelperModels`, consumed by `HelperAreaResolver`, see `docs/item-randomizer.md` "Helper enemy scaling")
- `tarnished_pack`: `[tarnished] enabled`, always present; `false` (also when absent) marks a pack-neutral seed, where `ShopInjector.RemovePackGatedRows` drops the 11 shop rows released by pack flag 6953 (Reverse-Bladed Sword at the Twin Maiden Husks, merchant armor and weapons) that the randomizer leaves vanilla (added v4.10, `GraphData.TarnishedPack`, see `docs/tarnished-showcase.md` "Pack-gated shop rows")
- `flag_id` per connection: event flag set when fog gate is traversed
- Event flags allocated sequentially from base 1050294000 (range 1050294000-1050294999); persistent flags (e.g. `items_spawned_flag`) come from a separate base 1050290000
- Connections use FogMod's edge FullName format: `{map}_{gate_name}` (e.g., `m10_01_00_00_AEG099_001_9000`)

### fogevents.txt

FogRando EMEVD event templates with parameter notation `X{offset}_{size}`:
- `X0_4` = 4-byte int at offset 0
- `X12_1` = 1-byte value at offset 12

Key templates: `scale`, `showsfx`, `fogwarp`, `common_fingerstart`, `common_roundtable`

### fog_data.json

Fog gate metadata: `{fog_id: {type, zones[], map, entity_id, model, position[], rotation[]}}`

Duplicate fog IDs handled by prefixing with map ID (e.g., `m10_00_00_00_AEG099_002_9000`)
