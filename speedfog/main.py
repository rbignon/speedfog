"""SpeedFog CLI entry point."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from speedfog.boss_arena_constraints import (
    EntityTags,
    MatchingError,
    load_tags,
    resolve_boss_allowlist,
)
from speedfog.care_package import sample_care_package
from speedfog.clusters import ClusterData, ClusterPool, load_clusters
from speedfog.config import Config, load_config, prune_final_boss_candidates
from speedfog.dag import Dag
from speedfog.enemy_data import (
    build_boss_names,
    build_boss_placements,
    build_helper_models,
    parse_boss_extra_names,
    parse_boss_key_names,
    parse_boss_phases,
    parse_helper_models,
    parse_named_helper_owners,
    patch_graph_boss_names,
    patch_graph_boss_placements,
    patch_graph_enemy_assignments,
    patch_graph_helper_models,
    resolve_boss_name,
    resolve_entity_id,
)
from speedfog.fog_mod import run_fogmodwrapper
from speedfog.generator import GenerationError, generate_with_retry
from speedfog.graph_export import (
    GraphExportOptions,
    export_json,
    load_fog_data,
    load_phantom_skins_catalog,
    load_vanilla_tiers,
)
from speedfog.item_randomizer import (
    ASSIGNABLE_ARENA_TYPES,
    effective_node_weights,
    generate_item_config,
    run_item_randomizer,
)
from speedfog.packaging import (
    PackagingError,
    package_seed,
    stale_icon_overlay,
    stale_static_mod_scripts,
)
from speedfog.race_items import load_race_items_catalog
from speedfog.relay_loot import (
    RelayLootError,
    patch_graph_relay_loot,
    remove_relay_loot,
)
from speedfog.relay_music import (
    RelayMusicError,
    patch_graph_relay_music,
    remove_relay_music,
)
from speedfog.spoiler import (
    append_boss_placements_to_spoiler,
    append_winter_gifts_to_spoiler,
    export_spoiler_log,
    format_path_bounds,
)
from speedfog.tarnished import build_class_loadout, build_torrent_skins, tarnished_rng
from speedfog.validator import check_max_path_weight, validate_exclusions
from speedfog.winter_gifts import (
    load_winter_gifts_catalog,
    winter_gifts_enabled,
)


def _path_bounds(
    dag: Dag,
    item_config: Mapping[str, Any],
    tags: Mapping[int, EntityTags] | None,
    phase_mapping: Mapping[int, int] | None = None,
) -> tuple[float, float]:
    """Lightest and heaviest start-to-end path weight of a generated DAG.

    An arena holding a randomized boss (``item_config``'s
    ``enemy_assignments``) weighs that boss, both bosses for a multi-phase
    arena (``phase_mapping``); without an assignment every node weighs its
    cluster.
    """
    assignments = item_config.get("enemy_assignments")
    if not assignments or tags is None:
        return dag.path_weight_bounds()
    return dag.path_weight_bounds(
        effective_node_weights(dag, assignments, tags, phase_mapping)
    )


def _item_preset_source(config: Config, project_root: Path) -> Path | None:
    """Item preset copied into the seed, or None when no preset is used.

    A relative ``item_preset_path`` resolves against the current working
    directory; an empty one selects the built-in ``data/item_preset.yaml``.
    """
    if not (config.item_randomizer.enabled and config.item_randomizer.item_preset):
        return None
    if config.item_randomizer.item_preset_path:
        return Path(config.item_randomizer.item_preset_path)
    return project_root / "data" / "item_preset.yaml"


def _apply_exclusions(config: Config, clusters: ClusterPool) -> list[ClusterData]:
    """Filter excluded-zone clusters from the pool and prune them from the
    final-boss candidate set. Returns the removed clusters (for logging).

    Assumes ``validate_exclusions`` already passed. Pruning uses every zone of
    the removed clusters (not just the literal ``exclude_zones`` entries) to
    match the pool filter's cluster granularity, so excluding one zone of a
    multi-zone boss cluster also drops its siblings from the candidates. The
    effective candidates are materialized (defaults included); zones from no
    removed cluster (e.g. a typo) are left for the generator to report.
    """
    removed = clusters.exclude_zones(config.requirements.exclude_zones)
    removed_zones = {zone for cluster in removed for zone in cluster.zones}
    config.structure.final_boss_candidates = prune_final_boss_candidates(
        config.structure.effective_final_boss_candidates, removed_zones
    )
    return removed


class StepTimer:
    """Tracks elapsed time per named step."""

    def __init__(self) -> None:
        self.steps: list[tuple[str, float]] = []
        self._start = time.perf_counter()
        self._step_start: float = 0.0
        self._step_name: str | None = None

    def step(self, name: str) -> None:
        """Start a new step, closing the previous one if any."""
        now = time.perf_counter()
        if self._step_name is not None:
            self.steps.append((self._step_name, now - self._step_start))
        self._step_name = name
        self._step_start = now

    def stop(self) -> float:
        """Stop the current step and return total elapsed time."""
        now = time.perf_counter()
        if self._step_name is not None:
            self.steps.append((self._step_name, now - self._step_start))
            self._step_name = None
        return now - self._start

    def format_summary(self) -> str:
        """Format per-step timing summary."""
        total = sum(d for _, d in self.steps)
        lines = []
        for name, duration in self.steps:
            pct = (duration / total * 100) if total > 0 else 0
            lines.append(f"  {name:<25s} {duration:6.2f}s  ({pct:4.1f}%)")
        return "\n".join(lines)


def main() -> int:
    """Main entry point for the speedfog command."""
    parser = argparse.ArgumentParser(
        description="SpeedFog - Generate randomized Elden Ring run DAGs",
    )
    parser.add_argument(
        "config",
        type=Path,
        nargs="?",
        default=None,
        help="Path to config.toml (optional, uses defaults if not provided)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output directory (default: config's output_dir or ./seeds). "
        "Files are written to <output>/<seed>/",
    )
    parser.add_argument(
        "--logs",
        action="store_true",
        help="Generate diagnostic logs (spoiler.txt, generation.log)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="Random seed (overrides config, 0 = auto-reroll)",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=100,
        help="Max generation attempts for auto-reroll (default: 100)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Verbose output",
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="Skip mod building and ItemRandomizer (inputs still written)",
    )
    parser.add_argument(
        "--game-dir",
        type=Path,
        help="Path to Elden Ring Game directory (overrides config)",
    )

    args = parser.parse_args()

    # Load or create config, reporting config mistakes as clean errors
    # instead of tracebacks.
    if args.config:
        try:
            config = load_config(args.config)
            if args.verbose:
                print(f"Loaded config from {args.config}")
        except FileNotFoundError:
            print(f"Error: Config file not found: {args.config}", file=sys.stderr)
            return 1
        except tomllib.TOMLDecodeError as e:
            print(f"Error: Invalid TOML in {args.config}: {e}", file=sys.stderr)
            return 1
        except (ValueError, TypeError) as e:
            print(f"Error: Invalid config {args.config}: {e}", file=sys.stderr)
            return 1
    else:
        config = Config()
        if args.verbose:
            print("Using default configuration")

    # Override seed if provided
    if args.seed is not None:
        config.seed = args.seed

    return run_pipeline(config, args)


def run_pipeline(config: Config, args: argparse.Namespace) -> int:
    """Run the full generation pipeline for an already-loaded config.

    Generates the DAG, exports graph.json (and optional logs), then runs
    the Item Randomizer and FogModWrapper build unless args.no_build.
    """
    timer = StepTimer()
    timer.step("Generate DAG")

    # [plugin.winter] gifts is checked here, not by the config loader (plugin
    # tables are free-form): a mistake is still a config error, reported like
    # main() reports one, before any work or the seed directory exists.
    try:
        gifts_enabled = winter_gifts_enabled(config.plugins)
    except ValueError as e:
        print(f"Error: Invalid config {args.config}: {e}", file=sys.stderr)
        return 1

    # Determine output directory: CLI > config > default
    if args.output is not None:
        output_dir = args.output
    else:
        output_dir = Path(config.paths.output_dir)

    # Find clusters.json in data/ relative to project root
    project_root = Path(__file__).parent.parent
    clusters_path = project_root / "data" / "clusters.json"

    # A missing item preset would make the Item Randomizer silently fall back
    # to its built-in default preset (different boss drops): refuse before
    # any work or the seed directory exists.
    item_preset_src = _item_preset_source(config, project_root)
    if item_preset_src is not None and not item_preset_src.is_file():
        print(f"Error: Item preset not found: {item_preset_src}", file=sys.stderr)
        return 1

    # A static mod script edited after the last bootstrap would ship stale
    # (the seed copies the built luabnd, FogModWrapper only checks that it
    # exists): refuse before any writer runs or the seed directory exists.
    if not args.no_build:
        stale_scripts = stale_static_mod_scripts(project_root)
        if stale_scripts:
            for problem in stale_scripts:
                print(f"Error: {problem}", file=sys.stderr)
            print(
                "Error: the static mod scripts are stale; rerun tools/bootstrap.py,"
                " or the repack alone (data/mods-src/README.md), before generating"
                " seeds",
                file=sys.stderr,
            )
            return 1

        # The icons overlay (Halloween, race item and winter icons) is built by
        # bootstrap too; a missing one, or one built from other icons, ships
        # stale icons silently.
        stale_icons = stale_icon_overlay(
            project_root,
            halloween_enabled=bool(
                config.plugins.get("halloween", {}).get("enabled", False)
            ),
            race_items_enabled=bool(
                config.plugins.get("race_items", {}).get("enabled", False)
            ),
            winter_enabled=bool(config.plugins.get("winter", {}).get("enabled", False)),
            winter_gifts_enabled=gifts_enabled,
        )
        if stale_icons:
            for problem in stale_icons:
                print(f"Error: {problem}", file=sys.stderr)
            print(
                "Error: the icons overlay is stale; rerun tools/bootstrap.py on the"
                " generation host before generating seeds",
                file=sys.stderr,
            )
            return 1

    # Load clusters
    try:
        clusters = load_clusters(clusters_path)
        if args.verbose:
            print(f"Loaded {len(clusters.clusters)} clusters from {clusters_path}")
            for ctype, clist in clusters.by_type.items():
                print(f"  {ctype}: {len(clist)}")
    except FileNotFoundError:
        print(f"Error: Clusters file not found: {clusters_path}", file=sys.stderr)
        return 1

    # Apply zone exclusions (hard pool filter). Validate against the
    # unfiltered pool first so typos / conflicts fail fast, then remove the
    # matching clusters before any other pool processing.
    if config.requirements.exclude_zones:
        exclusion_errors = validate_exclusions(config, clusters)
        if exclusion_errors:
            print(
                "Error: invalid exclude_zones: " + "; ".join(exclusion_errors),
                file=sys.stderr,
            )
            return 1
        removed = _apply_exclusions(config, clusters)
        if args.verbose:
            print(
                f"Excluded {len(removed)} clusters via exclude_zones: "
                f"{[c.id for c in removed]}"
            )

    # Merge roundtable into start cluster for a second exit branch.
    # Only when splitting is enabled (max_exits > 1) and parallel paths
    # are allowed (max_parallel_paths > 1), otherwise the extra exit is unused.
    if config.structure.max_exits > 1 and config.structure.max_parallel_paths > 1:
        clusters.merge_roundtable_into_start()

    # Snapshot boss clusters before passant filter removes dead-end arenas.
    # Dead-end bosses (0 exits) are invalid as passant nodes but valid as
    # final boss endpoints: the run terminates there.
    boss_candidates = clusters.get_by_type("major_boss") + clusters.get_by_type(
        "final_boss"
    )

    # Filter clusters that can never be passant nodes (1 bidir entry + 1 exit)
    removed = clusters.filter_passant_incompatible()
    if args.verbose and removed:
        print(f"Filtered {len(removed)} passant-incompatible clusters")

    # Load fog_data.json for accurate map lookups
    fog_data_path = clusters_path.parent / "fog_data.json"
    fog_data = load_fog_data(fog_data_path) if fog_data_path.exists() else None
    if args.verbose and fog_data:
        print(f"Loaded {len(fog_data)} fogs from {fog_data_path}")

    # Load vanilla scaling tiers for original_tier in graph.json
    foglocations_path = clusters_path.parent / "foglocations2.txt"
    vanilla_tiers = load_vanilla_tiers(foglocations_path)
    if args.verbose and vanilla_tiers:
        print(f"Loaded {len(vanilla_tiers)} vanilla tiers from {foglocations_path}")

    # Generate DAG
    if args.verbose:
        mode = "fixed seed" if config.seed != 0 else "auto-reroll"
        print(f"Generating DAG ({mode})...")

    def _vanilla_ids_of_type(t: str) -> list[int]:
        out: list[int] = []
        for c in clusters.get_by_type(t):
            eid = resolve_entity_id(c.defeat_flag)
            if eid:
                out.append(eid)
        return out

    # Pre-load boss-arena matching inputs so we can reject DAGs whose
    # selected arenas admit no feasible boss assignment. Without this check
    # MatchingError escapes after all the per-seed files have been written,
    # instead of rerolling into a satisfiable topology.
    enemy_txt_path = clusters_path.parent / "enemy.txt"
    assignment_tags = None
    assignment_major_ids: list[int] = []
    assignment_minor_ids: list[int] = []
    assignment_phase_mapping: dict[int, int] = {}
    match_bosses = None
    # Item config of the last candidate the boss matcher accepted, kept so
    # the downstream writer step doesn't re-run the matcher on the same
    # inputs; empty without boss randomization.
    accepted_item_config: dict = {}
    if config.item_randomizer.enabled:
        # Phase mapping is also consumed by patch_graph_boss_placements,
        # regardless of the randomize_bosses setting.
        assignment_phase_mapping = parse_boss_phases(enemy_txt_path)
    if config.item_randomizer.enabled and config.enemy.randomize_bosses != "none":
        assignment_tags = load_tags(project_root / "data" / "boss_arena_tags.json")
        # Validate the allowlist and the final boss once, before the reroll
        # loop. generate_item_config re-resolves them inside match_bosses.
        try:
            if config.enemy.bosses:
                resolve_boss_allowlist(assignment_tags, config.enemy.bosses)
            if config.enemy.final_boss:
                resolve_boss_allowlist(
                    assignment_tags, [config.enemy.final_boss], label="enemy.final_boss"
                )
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        assignment_major_ids = _vanilla_ids_of_type("major_boss")
        assignment_minor_ids = _vanilla_ids_of_type("boss_arena")

        def match_bosses(dag, seed):
            boss_clusters = [
                n.cluster
                for n in dag.nodes.values()
                if n.cluster.type in ASSIGNABLE_ARENA_TYPES and n.cluster.defeat_flag
            ]
            boss_layers = {n.cluster.id: n.layer for n in dag.nodes.values()}
            boss_tiers = {n.cluster.id: n.tier for n in dag.nodes.values()}
            try:
                cfg = generate_item_config(
                    config,
                    seed,
                    boss_clusters=boss_clusters,
                    tags=assignment_tags,
                    vanilla_major_ids=assignment_major_ids,
                    vanilla_minor_ids=assignment_minor_ids,
                    phase_mapping=assignment_phase_mapping,
                    boss_layers=boss_layers,
                    boss_tiers=boss_tiers,
                    final_cluster_id=dag.nodes[dag.end_id].cluster.id,
                )
            except MatchingError as e:
                raise GenerationError(f"boss-arena matching infeasible: {e}") from e
            accepted_item_config.clear()
            accepted_item_config.update(cfg)

    # (lightest, heaviest) path weight of the accepted candidate.
    accepted_bounds: list[tuple[float, float]] = []

    def post_validate(dag, seed):
        """Match the bosses, then hold the candidate to the fastest-path cap.

        The cap ([budget] max_path_weight) reads the placed bosses' weights,
        so it runs after the matching; without boss randomization it reads
        the cluster weights.
        """
        if match_bosses is not None:
            match_bosses(dag, seed)
        bounds = _path_bounds(
            dag, accepted_item_config, assignment_tags, assignment_phase_mapping
        )
        error = check_max_path_weight(bounds[0], config.budget.max_path_weight)
        if error is not None:
            raise GenerationError(error)
        accepted_bounds[:] = [bounds]

    try:
        result = generate_with_retry(
            config,
            clusters,
            max_attempts=args.max_attempts,
            boss_candidates=boss_candidates,
            post_validate=post_validate,
        )
    except GenerationError as e:
        print(f"Error: Generation failed: {e}", file=sys.stderr)
        return 1

    dag = result.dag
    actual_seed = result.seed

    if args.verbose and result.validation.warnings:
        print("Validation warnings:")
        for warning in result.validation.warnings:
            print(f"  - {warning}")

    # Print summary
    if args.verbose or config.seed == 0:
        print(f"Generated DAG with seed {actual_seed}")
        print(f"  Layers: {max((n.layer for n in dag.nodes.values()), default=0) + 1}")
        print(f"  Nodes: {len(dag.nodes)}")
    path_bounds = accepted_bounds[0]
    print(format_path_bounds(path_bounds))

    # Create output directory: <output>/<seed>/
    seed_dir = output_dir / str(actual_seed)
    seed_dir.mkdir(parents=True, exist_ok=True)

    # Sample care package if enabled
    care_package_items = None
    if config.care_package.enabled:
        pool_path = project_root / "data" / config.care_package.pool_file
        if pool_path.exists():
            care_package_items = sample_care_package(
                config.care_package, actual_seed, pool_path
            )
            if args.verbose:
                print(f"Care package: {len(care_package_items)} items sampled")
        else:
            print(
                f"Warning: Care package pool not found: {pool_path}",
                file=sys.stderr,
            )

    # Draw the Tarnished Pack showcase (class loadout / Torrent skins), when
    # enabled. Seeded independently from the care package's RNG.
    class_loadout = None
    torrent_skins = None
    if config.tarnished.starting_loadout or config.tarnished.unlock_torrent_skins:
        rng = tarnished_rng(actual_seed)
        if config.tarnished.starting_loadout:
            weapons, shields, armor = build_class_loadout(rng)
            class_loadout = {
                "weapons": [{"id": i.id, "name": i.name} for i in weapons],
                "shields": [{"id": i.id, "name": i.name} for i in shields],
                "armor_sets": armor,
            }
        torrent_skins = build_torrent_skins(config.tarnished, rng)

    # Resolve run_complete_message (seeded pick when a list is configured).
    run_complete_message = config.resolve_run_complete_message(actual_seed)

    # Load phantom skins catalog (name -> SpEffect id) for embedding in graph.json.
    # Consumed at runtime by speedfog-racing's mod (server pushes name via WS, mod
    # resolves to id). Empty dict if the catalog file is absent.
    phantom_skins = load_phantom_skins_catalog(
        project_root / "data" / "phantom_skins.toml"
    )

    # Race items catalog (graph.json race_items), only when the plugin is enabled.
    race_items = None
    if config.plugins.get("race_items", {}).get("enabled"):
        race_items = load_race_items_catalog(
            project_root / "data" / "plugins" / "race_items.toml"
        )

    # Winter gifts catalogue (graph.json winter_gifts), only when enabled.
    winter_gifts = (
        load_winter_gifts_catalog(
            project_root / "data" / "plugins" / "winter_gifts.toml"
        )
        if gifts_enabled
        else None
    )

    # Export JSON v4 format (for FogModWrapper and visualization)
    json_path = seed_dir / "graph.json"
    starting_goods = config.starting_items.get_starting_goods()
    export_options = GraphExportOptions(
        fog_data=fog_data,
        starting_goods=starting_goods,
        starting_runes=config.starting_items.starting_runes,
        starting_golden_seeds=config.starting_items.golden_seeds,
        starting_sacred_tears=config.starting_items.sacred_tears,
        starting_larval_tears=config.starting_items.larval_tears,
        starting_stonesword_keys=config.starting_items.stonesword_keys,
        care_package=care_package_items or [],
        run_complete_message=run_complete_message,
        chapel_grace=config.chapel_grace,
        sentry_torch_shop=config.sentry_torch_shop,
        vanilla_tiers=vanilla_tiers,
        death_markers=config.death_markers,
        weapon_upgrade=config.care_package.weapon_upgrade
        if config.care_package.enabled
        else 0,
        phantom_skins=phantom_skins,
        plugins=config.plugins,
        class_loadout=class_loadout,
        torrent_skins=torrent_skins,
        tarnished_pack=config.tarnished.enabled,
        race_items=race_items,
        winter_gifts=winter_gifts,
    )
    graph = export_json(dag, clusters, json_path, export_options)
    print(f"Written: {json_path}")
    if winter_gifts is not None:
        entrances = {
            (c["entrance_area"], c["entrance_gate"]) for c in graph["connections"]
        }
        drawn: dict[str, int] = {}
        seen: set[tuple[str, str]] = set()
        for c in graph["connections"]:
            entrance = (c["entrance_area"], c["entrance_gate"])
            if entrance not in seen:
                seen.add(entrance)
                key = graph["winter_gifts"][str(c["flag_id"])]
                drawn[key] = drawn.get(key, 0) + 1
        counts = ", ".join(
            f"{g.key} {drawn[g.key]}" for g in winter_gifts.gifts if g.key in drawn
        )
        print(f"Winter gifts: {len(entrances)} entrances ({counts})")
    if starting_goods:
        print(f"Starting items: {len(starting_goods)} goods configured")
    if config.starting_items.starting_runes > 0:
        print(f"Starting runes: {config.starting_items.starting_runes:,}")
    if config.starting_items.golden_seeds > 0:
        print(f"Starting golden seeds: {config.starting_items.golden_seeds}")
    if config.starting_items.sacred_tears > 0:
        print(f"Starting sacred tears: {config.starting_items.sacred_tears}")
    if config.starting_items.larval_tears > 0:
        print(f"Starting larval tears: {config.starting_items.larval_tears}")
    if care_package_items:
        print(f"Care package: {len(care_package_items)} items")
        if args.verbose:
            for item in care_package_items:
                type_names = {0: "Weapon", 1: "Protector", 2: "Accessory", 3: "Goods"}
                print(
                    f"  [{type_names.get(item.type, '?')}] {item.name} (id={item.id})"
                )

    # Export logs if requested
    spoiler_path: Path | None = None
    if args.logs:
        logs_dir = seed_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        _spoiler: Path = logs_dir / "spoiler.txt"
        spoiler_path = _spoiler
        export_spoiler_log(
            dag,
            _spoiler,
            care_package=care_package_items,
            class_loadout=class_loadout,
            torrent_skins=torrent_skins,
            path_bounds=path_bounds,
        )
        if winter_gifts is not None:
            append_winter_gifts_to_spoiler(_spoiler, graph, winter_gifts)
        print(f"Written: {_spoiler}")

        from speedfog.generation_log import export_generation_log

        gen_log_path = logs_dir / "generation.log"
        export_generation_log(result.log, gen_log_path)
        print(f"Written: {gen_log_path}")

    # Populate randomized boss names from the assignment computed by
    # boss_arena_constraints (single source of truth; no C# round-trip). Runs
    # regardless of --no-build, so graph.json carries the names even when the
    # randomizer is not executed. accepted_item_config was filled by
    # match_bosses during generation under the same guard.
    if config.item_randomizer.enabled and config.enemy.randomize_bosses != "none":
        enemy_assignments = accepted_item_config.get("enemy_assignments")
        if enemy_assignments:
            key_names = parse_boss_key_names(enemy_txt_path)
            extra_names = parse_boss_extra_names(enemy_txt_path)
            tag_names = {eid: t.name for eid, t in (assignment_tags or {}).items()}
            # A boss fought alongside a named helper (a duo, a trio) is named
            # after the fight, which only the tags name covers.
            group_names = {
                eid: tag_names[eid]
                for eid in parse_named_helper_owners(enemy_txt_path)
                if eid in tag_names
            }
            placements = build_boss_placements(
                enemy_assignments,
                lambda eid: resolve_boss_name(eid, key_names, extra_names, tag_names),
                group_names,
            )
            patch_graph_boss_placements(
                json_path, dag, placements, assignment_phase_mapping
            )
            patch_graph_enemy_assignments(json_path, enemy_assignments)
            # Healthbar names of the relocated enemies, repointed in-game by
            # FogModWrapper's BossNameInjector wherever the randomizer left
            # the arena's own name in place.
            boss_names = build_boss_names(enemy_assignments, placements)
            patch_graph_boss_names(json_path, boss_names)
            # Models of the placed bosses' helper clones, so FogModWrapper's
            # HelperAreaResolver can scale them with the arena.
            helper_models = build_helper_models(
                enemy_assignments, parse_helper_models(enemy_txt_path)
            )
            patch_graph_helper_models(json_path, helper_models)
            print(
                f"Boss placements: {len(placements)} bosses randomized, "
                f"{len(boss_names)} healthbar names to check, "
                f"{len(helper_models)} arenas with helper clones"
            )
            if args.logs and spoiler_path is not None:
                append_boss_placements_to_spoiler(spoiler_path, placements)

    # Determine game_dir early (needed for Item Randomizer and FogModWrapper)
    game_dir = args.game_dir or (
        Path(config.paths.game_dir) if config.paths.game_dir else None
    )

    item_rando_output: Path | None = None
    if config.item_randomizer.enabled:
        timer.step("Item Randomizer")

        # When boss randomization is active the accepted item_config was
        # already computed by match_bosses; reuse it. Otherwise the matcher
        # never runs and we build a fresh config here.
        if match_bosses is not None:
            item_config = dict(accepted_item_config)
        else:
            boss_clusters_for_assignment = [
                n.cluster
                for n in dag.nodes.values()
                if n.cluster.type in ASSIGNABLE_ARENA_TYPES and n.cluster.defeat_flag
            ]
            item_config = generate_item_config(
                config,
                actual_seed,
                boss_clusters=boss_clusters_for_assignment,
                tags=assignment_tags,
                vanilla_major_ids=assignment_major_ids,
                vanilla_minor_ids=assignment_minor_ids,
                phase_mapping=assignment_phase_mapping,
                final_cluster_id=dag.nodes[dag.end_id].cluster.id,
            )
        item_config_path = seed_dir / "item_config.json"
        with item_config_path.open("w") as f:
            json.dump(item_config, f, indent=2)
        if args.verbose:
            print(f"Written: {item_config_path}")

        # Copy item preset
        item_preset_path = seed_dir / "item_preset.yaml"
        if item_preset_src is not None:
            shutil.copy(item_preset_src, item_preset_path)
            if args.verbose:
                print(f"Copied: {item_preset_path}")

        if not args.no_build:
            if not game_dir:
                print(
                    "Error: --game-dir required for Item Randomizer",
                    file=sys.stderr,
                )
                return 1

            if not game_dir.exists():
                print(f"Error: Game directory not found: {game_dir}", file=sys.stderr)
                return 1

            print("Running Item Randomizer...")

            # Output directly to mods/itemrando so ModEngine 2 can load it
            item_rando_dir = seed_dir / "mods" / "itemrando"
            item_rando_dir.mkdir(parents=True, exist_ok=True)

            if run_item_randomizer(
                seed_dir=seed_dir,
                game_dir=game_dir,
                output_dir=item_rando_dir,
                platform=config.paths.platform,
                verbose=args.verbose,
            ):
                item_rando_output = item_rando_dir
            else:
                print(
                    "Error: Item Randomizer failed",
                    file=sys.stderr,
                )
                return 1

            if not args.logs:
                # Clean up transient Item Randomizer config files
                item_config_path.unlink(missing_ok=True)
                item_preset_path.unlink(missing_ok=True)

    # Build mod unless --no-build
    if not args.no_build:
        # game_dir was already determined above for Item Randomizer
        # but we still need to check it if Item Randomizer was disabled
        if not game_dir:
            print(
                "Error: --game-dir required (or set paths.game_dir in config.toml)",
                file=sys.stderr,
            )
            return 1

        if not game_dir.exists():
            print(f"Error: Game directory not found: {game_dir}", file=sys.stderr)
            return 1

        # Determine merge_dir based on Item Randomizer
        merge_dir = None
        if item_rando_output and item_rando_output.exists():
            merge_dir = item_rando_output

        if config.plugins.get("relay", {}).get("enabled"):
            # A side file left in the seed directory by an earlier failed
            # build must never be merged as this build's loot or music.
            try:
                remove_relay_loot(seed_dir / "relay_loot.json")
                remove_relay_music(seed_dir / "relay_music.json")
            except (RelayLootError, RelayMusicError) as e:
                print(f"Error: {e}", file=sys.stderr)
                return 1

        timer.step("Build mod")
        print("Building mod...")
        if not run_fogmodwrapper(
            seed_dir, game_dir, config.paths.platform, args.verbose, merge_dir
        ):
            print(
                "Error: Mod build failed (graph.json preserved for debugging)",
                file=sys.stderr,
            )
            return 1

        if config.plugins.get("relay", {}).get("enabled"):
            try:
                patch_graph_relay_loot(
                    seed_dir / "graph.json", seed_dir / "relay_loot.json"
                )
                patch_graph_relay_music(
                    seed_dir / "graph.json", seed_dir / "relay_music.json"
                )
            except (RelayLootError, RelayMusicError) as e:
                print(f"Error: {e}", file=sys.stderr)
                return 1

        try:
            package_seed(
                project_root,
                seed_dir,
                item_randomizer_enabled=merge_dir is not None,
                item_randomizer_dir=merge_dir,
                halloween_enabled=bool(
                    config.plugins.get("halloween", {}).get("enabled", False)
                ),
                race_items_enabled=bool(
                    config.plugins.get("race_items", {}).get("enabled", False)
                ),
                winter_enabled=bool(
                    config.plugins.get("winter", {}).get("enabled", False)
                ),
                winter_gifts_enabled=winter_gifts is not None,
            )
        except PackagingError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

        print(f"Mod ready: {seed_dir}")

    total = timer.stop()
    print(f"Done in {total:.2f}s")
    if args.verbose and len(timer.steps) > 1:
        print("Timing breakdown:")
        print(timer.format_summary())

    return 0


if __name__ == "__main__":
    sys.exit(main())
