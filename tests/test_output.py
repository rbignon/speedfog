"""Tests for output module (JSON and spoiler log export)."""

import json
from pathlib import Path

import pytest

from speedfog.clusters import ClusterData, ClusterPool
from speedfog.constants import GRAPH_JSON_VERSION
from speedfog.dag import Dag, DagNode, FogRef
from speedfog.enemy_data import (
    build_boss_names,
    build_boss_placements,
    build_helper_models,
    event_map_for_entity,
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
)
from speedfog.graph_export import (
    GraphExportOptions,
    _make_fullname,
    dag_to_dict,
    effective_type,
    export_json,
    load_phantom_skins_catalog,
    load_vanilla_tiers,
    validate_graph_dict,
)
from speedfog.spoiler import append_boss_placements_to_spoiler, export_spoiler_log
from speedfog.winter_gifts import load_winter_gifts_catalog


def make_cluster(
    cluster_id: str,
    zones: list[str] | None = None,
    cluster_type: str = "mini_dungeon",
    weight: int = 5,
    entry_fogs: list[dict] | None = None,
    exit_fogs: list[dict] | None = None,
) -> ClusterData:
    """Helper to create test ClusterData objects."""
    return ClusterData(
        id=cluster_id,
        zones=zones or [f"{cluster_id}_zone"],
        type=cluster_type,
        weight=weight,
        entry_fogs=entry_fogs
        or [
            {
                "fog_id": f"{cluster_id}_entry",
                "zone": cluster_id,
                "text": f"{cluster_id} entry",
            }
        ],
        exit_fogs=exit_fogs
        or [
            {
                "fog_id": f"{cluster_id}_exit",
                "zone": cluster_id,
                "text": f"{cluster_id} exit",
            }
        ],
    )


def make_test_dag() -> Dag:
    """Create a simple test DAG for tests.

    Structure:
          start (layer 0, tier 1, weight 5)
         /     \\
        a       b   (layer 1, tier 5, weights 10, 15)
         \\     /
           end     (layer 2, tier 10, weight 5)

    Paths:
    - start -> a -> end (weight 20)
    - start -> b -> end (weight 25)
    """
    dag = Dag(seed=42)

    # Add start node
    dag.add_node(
        DagNode(
            id="start",
            cluster=make_cluster(
                "c_start",
                zones=["z_start"],
                cluster_type="start",
                weight=5,
                entry_fogs=[],
                exit_fogs=[
                    {"fog_id": "fog_1", "zone": "z_start", "text": "Gate to A"},
                    {"fog_id": "fog_2", "zone": "z_start", "text": "Gate to B"},
                ],
            ),
            layer=0,
            tier=1,
            entry_fogs=[],
            exit_fogs=[FogRef("fog_1", "z_start"), FogRef("fog_2", "z_start")],
        )
    )

    # Add branch a
    dag.add_node(
        DagNode(
            id="a",
            cluster=make_cluster(
                "c_a",
                zones=["z_a"],
                cluster_type="legacy_dungeon",
                weight=10,
                entry_fogs=[{"fog_id": "fog_1", "zone": "z_a", "text": "Gate to A"}],
                exit_fogs=[{"fog_id": "fog_3", "zone": "z_a", "text": "Gate to end"}],
            ),
            layer=1,
            tier=5,
            entry_fogs=[FogRef("fog_1", "z_a")],
            exit_fogs=[FogRef("fog_3", "z_a")],
        )
    )

    # Add branch b
    dag.add_node(
        DagNode(
            id="b",
            cluster=make_cluster(
                "c_b",
                zones=["z_b1", "z_b2"],
                cluster_type="mini_dungeon",
                weight=15,
                entry_fogs=[{"fog_id": "fog_2", "zone": "z_b1", "text": "Gate to B"}],
                exit_fogs=[
                    {"fog_id": "fog_4", "zone": "z_b1", "text": "Gate to end B"}
                ],
            ),
            layer=1,
            tier=5,
            entry_fogs=[FogRef("fog_2", "z_b1")],
            exit_fogs=[FogRef("fog_4", "z_b1")],
        )
    )

    # Add end node (merge node with 2 incoming edges)
    dag.add_node(
        DagNode(
            id="end",
            cluster=make_cluster(
                "c_end",
                zones=["z_end"],
                cluster_type="final_boss",
                weight=5,
                entry_fogs=[
                    {"fog_id": "fog_3", "zone": "z_end", "text": "Gate to end"},
                    {"fog_id": "fog_4", "zone": "z_end", "text": "Gate to end B"},
                ],
                exit_fogs=[],
            ),
            layer=2,
            tier=10,
            entry_fogs=[FogRef("fog_3", "z_end"), FogRef("fog_4", "z_end")],
            exit_fogs=[],
        )
    )

    # Add edges
    dag.add_edge("start", "a", FogRef("fog_1", "z_start"), FogRef("fog_1", "z_a"))
    dag.add_edge("start", "b", FogRef("fog_2", "z_start"), FogRef("fog_2", "z_b1"))
    dag.add_edge("a", "end", FogRef("fog_3", "z_a"), FogRef("fog_3", "z_end"))
    dag.add_edge("b", "end", FogRef("fog_4", "z_b1"), FogRef("fog_4", "z_end"))

    dag.start_id = "start"
    dag.end_id = "end"

    return dag


# =============================================================================
# unused_exits tests
# =============================================================================


def _arena_dag(left_by: str) -> Dag:
    """start -> arena (two gates g1/g2, entered by g1) -> end, left by `left_by`."""
    dag = Dag(seed=1)
    z = "z_arena"
    gates = [
        {"fog_id": "g1", "zone": z, "text": "g1"},
        {"fog_id": "g2", "zone": z, "text": "g2"},
    ]
    arena = make_cluster(
        "c_arena",
        zones=[z],
        cluster_type="major_boss",
        entry_fogs=gates,
        exit_fogs=gates,
    )
    arena.allow_entry_as_exit = True
    dag.add_node(
        DagNode(
            id="start",
            cluster=make_cluster(
                "c_s",
                zones=["z_s"],
                cluster_type="start",
                entry_fogs=[],
                exit_fogs=[{"fog_id": "s1", "zone": "z_s", "text": "s"}],
            ),
            layer=0,
            tier=1,
            entry_fogs=[],
            exit_fogs=[FogRef("s1", "z_s")],
        )
    )
    dag.add_node(
        DagNode(
            id="arena", cluster=arena, layer=1, tier=2, entry_fogs=[FogRef("g1", z)]
        )
    )
    dag.add_node(
        DagNode(
            id="end",
            cluster=make_cluster(
                "c_e",
                zones=["z_e"],
                cluster_type="final_boss",
                entry_fogs=[{"fog_id": "e1", "zone": "z_e", "text": "e"}],
            ),
            layer=2,
            tier=3,
            entry_fogs=[FogRef("e1", "z_e")],
        )
    )
    dag.add_edge("start", "arena", FogRef("s1", "z_s"), FogRef("g1", z))
    dag.add_edge("arena", "end", FogRef(left_by, z), FogRef("e1", "z_e"))
    dag.start_id = "start"
    dag.end_id = "end"
    return dag


def test_node_weight_exported_at_the_node_tier():
    """graph.json carries the weight of the band the node is played at."""
    dag = make_test_dag()
    node = next(n for n in dag.nodes.values() if n.id != dag.start_id)
    node.cluster.weights = (1.1, 1.9, 2.3)
    node.tier = 20
    clusters = ClusterPool(clusters=[n.cluster for n in dag.nodes.values()])
    assert dag_to_dict(dag, clusters)["nodes"][node.cluster.id]["weight"] == 2.3


class TestUnusedExits:
    def _nodes(self, dag: Dag) -> dict:
        clusters = ClusterPool(clusters=[n.cluster for n in dag.nodes.values()])
        return dag_to_dict(dag, clusters)["nodes"]

    def test_unused_exits_counts_the_exits_no_edge_takes(self):
        dag = make_test_dag()
        dag.nodes["a"].cluster.exit_fogs.append(
            {"fog_id": "fog_9", "zone": "z_a", "text": "unused"}
        )
        nodes = self._nodes(dag)
        assert nodes["c_a"]["unused_exits"] == 1
        assert nodes["c_start"]["unused_exits"] == 0

    def test_unused_exits_skip_the_side_the_runner_came_in_by(self):
        dag = make_test_dag()
        dag.nodes["b"].cluster.exit_fogs.append(
            {"fog_id": "fog_2", "zone": "z_b1", "text": "entry as exit"}
        )
        assert self._nodes(dag)["c_b"]["unused_exits"] == 0

    def test_an_arena_left_by_its_entry_gate(self):
        assert self._nodes(_arena_dag("g1"))["c_arena"]["unused_exits"] == 1
        assert self._nodes(_arena_dag("g2"))["c_arena"]["unused_exits"] == 0

    def test_the_end_node_has_no_unused_exits(self):
        assert self._nodes(make_test_dag())["c_end"]["unused_exits"] == 0


# =============================================================================
# effective_type tests
# =============================================================================


class TestEffectiveType:
    """Tests for effective_type helper."""

    def test_end_node_major_boss_becomes_final_boss(self):
        """End node with major_boss cluster type returns 'final_boss'."""
        dag = make_test_dag()
        # Override end node's cluster type to major_boss
        dag.nodes["end"].cluster.type = "major_boss"

        assert effective_type(dag.nodes["end"], dag) == "final_boss"

    def test_end_node_already_final_boss(self):
        """End node with final_boss cluster type still returns 'final_boss'."""
        dag = make_test_dag()
        assert dag.nodes["end"].cluster.type == "final_boss"

        assert effective_type(dag.nodes["end"], dag) == "final_boss"

    def test_non_end_node_keeps_original_type(self):
        """Non-end nodes keep their original cluster type."""
        dag = make_test_dag()

        assert effective_type(dag.nodes["start"], dag) == "start"
        assert effective_type(dag.nodes["a"], dag) == "legacy_dungeon"
        assert effective_type(dag.nodes["b"], dag) == "mini_dungeon"

    def test_non_end_major_boss_stays_major_boss(self):
        """A major_boss node that is NOT the end node keeps 'major_boss'."""
        dag = make_test_dag()
        dag.nodes["a"].cluster.type = "major_boss"

        assert effective_type(dag.nodes["a"], dag) == "major_boss"


# =============================================================================
# dag_to_dict effective type tests
# =============================================================================


class TestDagToDictEffectiveType:
    """Tests for final_boss type override in dag_to_dict."""

    def test_major_boss_end_node_typed_final_boss_in_json(self):
        """dag_to_dict outputs 'final_boss' for end node even if cluster is major_boss."""
        dag = make_test_dag()
        dag.nodes["end"].cluster.type = "major_boss"

        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )

        result = dag_to_dict(dag, clusters)

        assert result["nodes"]["c_end"]["type"] == "final_boss"
        # ClusterData was NOT mutated
        assert dag.nodes["end"].cluster.type == "major_boss"
        # Other nodes unchanged
        assert result["nodes"]["c_start"]["type"] == "start"
        assert result["nodes"]["c_a"]["type"] == "legacy_dungeon"


# =============================================================================
# dag_to_dict boss_name propagation tests
# =============================================================================


class TestDagToDictBossName:
    """Tests for boss_name propagation in dag_to_dict."""

    def test_dag_to_dict_includes_boss_name(self):
        """Boss nodes with boss_name propagate it to graph.json."""
        dag = Dag(seed=42)
        cluster = make_cluster("boss_a1b2", cluster_type="major_boss", exit_fogs=[])
        cluster.boss_name = "Godrick the Grafted"
        dag.add_node(DagNode(id="n1", cluster=cluster, layer=0, tier=1))
        dag.start_id = "n1"
        dag.end_id = "n1"

        clusters = ClusterPool(
            clusters=[cluster],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        assert result["nodes"]["boss_a1b2"]["boss_name"] == "Godrick the Grafted"

    def test_dag_to_dict_omits_empty_boss_name(self):
        """Nodes without boss_name don't include the field."""
        dag = Dag(seed=42)
        cluster = make_cluster(
            "dungeon_c3d4", cluster_type="legacy_dungeon", exit_fogs=[]
        )
        dag.add_node(DagNode(id="n1", cluster=cluster, layer=0, tier=1))
        dag.start_id = "n1"
        dag.end_id = "n1"

        clusters = ClusterPool(
            clusters=[cluster],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        assert "boss_name" not in result["nodes"]["dungeon_c3d4"]


# =============================================================================
# export_spoiler_log tests
# =============================================================================


class TestExportSpoilerLog:
    """Tests for export_spoiler_log function."""

    def test_creates_file(self, tmp_path: Path):
        """export_spoiler_log creates a file."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        assert output_file.exists()

    def test_contains_seed(self, tmp_path: Path):
        """export_spoiler_log output contains the seed."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        content = output_file.read_text(encoding="utf-8")
        assert "42" in content
        assert "seed" in content.lower()

    def test_path_bounds_line(self, tmp_path: Path):
        """The path weight line is written only when the bounds are given."""
        dag = make_test_dag()
        with_bounds = tmp_path / "with.txt"
        without = tmp_path / "without.txt"

        export_spoiler_log(dag, with_bounds, path_bounds=(31.25, 36.0))
        export_spoiler_log(dag, without)

        assert "Path weight: lightest 31.2, heaviest 36.0" in with_bounds.read_text(
            encoding="utf-8"
        )
        assert "Path weight" not in without.read_text(encoding="utf-8")

    def test_contains_ascii_graph(self, tmp_path: Path):
        """export_spoiler_log output contains ASCII graph visualization."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        content = output_file.read_text(encoding="utf-8")
        # Should have ASCII graph elements (box-drawing characters)
        assert "│" in content  # Vertical lines for connections
        # Should mention specific clusters
        assert "c_start" in content
        assert "c_a" in content or "c_b" in content
        # Should have weight annotations
        assert "(w:" in content

    def test_contains_node_details_section(self, tmp_path: Path):
        """export_spoiler_log output contains node details section."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        content = output_file.read_text(encoding="utf-8")
        # Should have node details information
        assert "NODE DETAILS" in content

    def test_major_boss_end_shows_final_boss(self, tmp_path: Path):
        """Spoiler log shows [final_boss] for end node even if cluster is major_boss."""
        dag = make_test_dag()
        dag.nodes["end"].cluster.type = "major_boss"
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        content = output_file.read_text(encoding="utf-8")
        assert "[final_boss]" in content
        assert "[major_boss]" not in content

    def test_tarnished_showcase_section_absent_by_default(self, tmp_path: Path):
        """No TARNISHED SHOWCASE section when neither field is provided."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"

        export_spoiler_log(dag, output_file)

        content = output_file.read_text(encoding="utf-8")
        assert "TARNISHED SHOWCASE" not in content

    def test_tarnished_showcase_section_lists_loadout_and_skins(self, tmp_path: Path):
        """TARNISHED SHOWCASE section shows hand items, armor sets, and skins."""
        dag = make_test_dag()
        output_file = tmp_path / "spoiler.txt"
        class_loadout = {
            "weapons": [{"id": 3560000, "name": "Leontiel's Greatsword"}],
            "shields": [{"id": 31540000, "name": "Silver Grooved Shield"}],
            "armor_sets": [[5350000, 5350100, 5350200, 5350300]],
        }
        torrent_skins = {"unlock": True, "default_flag": 6702}

        export_spoiler_log(
            dag,
            output_file,
            class_loadout=class_loadout,
            torrent_skins=torrent_skins,
        )

        content = output_file.read_text(encoding="utf-8")
        assert "TARNISHED SHOWCASE" in content
        assert "Leontiel's Greatsword (id=3560000)" in content
        assert "Silver Grooved Shield (id=31540000)" in content
        assert "[5350000, 5350100, 5350200, 5350300]" in content
        assert "Torrent skins unlocked: True" in content
        assert (
            "Default skin: carian-silver" in content
        )  # resolved from SKIN_FLAGS[6702]


# =============================================================================
# Event map / v4 format tests
# =============================================================================


def _make_result(death_markers: bool = True) -> dict:
    """Helper: call dag_to_dict with the standard diamond test DAG."""
    dag = make_test_dag()
    clusters = ClusterPool(
        clusters=[node.cluster for node in dag.nodes.values()],
        zone_maps={},
        zone_names={},
    )
    return dag_to_dict(dag, clusters, GraphExportOptions(death_markers=death_markers))


class TestEventMap:
    """Tests for v4 event_map, finish_event, and flag_id fields."""

    def test_version_matches_contract(self):
        """Version string is the graph.json contract version."""
        result = _make_result()
        assert result["version"] == GRAPH_JSON_VERSION

    def test_event_map_keys_are_string_flag_ids(self):
        """event_map keys are stringified integers."""
        result = _make_result()
        for key in result["event_map"]:
            assert isinstance(key, str)
            int(key)  # should not raise

    def test_event_map_values_are_node_ids(self):
        """event_map values match cluster IDs from the nodes dict."""
        result = _make_result()
        node_ids = set(result["nodes"].keys())
        for cluster_id in result["event_map"].values():
            assert cluster_id in node_ids

    def test_event_map_excludes_start_node(self):
        """Start node does not appear in event_map."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        start_cluster_id = dag.nodes[dag.start_id].cluster.id
        assert start_cluster_id not in result["event_map"].values()

    def test_finish_event_is_separate_from_zone_flags(self):
        """finish_event is a distinct flag not used for zone tracking."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        # finish_event must NOT appear in event_map (it's a separate flag)
        assert str(result["finish_event"]) not in result["event_map"]

        # It should be a valid flag ID in the expected range
        assert isinstance(result["finish_event"], int)
        assert result["finish_event"] >= 1050292000

    def test_finish_event_follows_zone_flags(self):
        """finish_event is allocated after all zone tracking flags."""
        result = _make_result()
        zone_flags = {int(k) for k in result["event_map"]}
        assert result["finish_event"] > max(zone_flags)

    def test_final_node_flag_is_end_node_zone_flag(self):
        """final_node_flag matches one of the zone-tracking flags for the end node."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        end_cluster_id = dag.nodes[dag.end_id].cluster.id
        # Find the flag_id that maps to the end node in event_map
        end_flag = None
        for flag_str, cluster_id in result["event_map"].items():
            if cluster_id == end_cluster_id:
                end_flag = int(flag_str)
                break

        assert end_flag is not None
        assert result["final_node_flag"] == end_flag

    def test_final_node_flag_differs_from_finish_event(self):
        """final_node_flag (zone entry) and finish_event (boss death) are different."""
        result = _make_result()
        assert result["final_node_flag"] != result["finish_event"]

    def test_connections_have_flag_id(self):
        """Each connection has a flag_id field."""
        result = _make_result()
        for conn in result["connections"]:
            assert "flag_id" in conn
            assert isinstance(conn["flag_id"], int)
            assert conn["flag_id"] >= 1050292000

    def test_merge_node_connections_have_unique_flag_ids(self):
        """Two connections to the same node get different flag_ids.

        In the diamond DAG, edges a→end and b→end have unique flags so the
        racing mod can detect re-entry from a different branch.
        Both flags map to the same cluster in event_map.
        """
        result = _make_result()
        # Find connections going to the end node's zone (z_end)
        end_connections = [
            c for c in result["connections"] if c["entrance_area"] == "z_end"
        ]
        assert len(end_connections) == 2
        assert end_connections[0]["flag_id"] != end_connections[1]["flag_id"]

        # Both flags map to the same cluster in event_map
        event_map = result["event_map"]
        cluster_0 = event_map[str(end_connections[0]["flag_id"])]
        cluster_1 = event_map[str(end_connections[1]["flag_id"])]
        assert cluster_0 == cluster_1

    def test_run_complete_message_default(self):
        """Default run_complete_message is 'RUN COMPLETE'."""
        result = _make_result()
        assert result["run_complete_message"] == "RUN COMPLETE"

    def test_run_complete_message_custom(self):
        """Custom run_complete_message is passed through."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(
            dag, clusters, GraphExportOptions(run_complete_message="GG")
        )
        assert result["run_complete_message"] == "GG"

    def test_chapel_grace_default(self):
        """Default chapel_grace is True."""
        result = _make_result()
        assert result["chapel_grace"] is True

    def test_chapel_grace_false(self):
        """chapel_grace=False is passed through."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(chapel_grace=False))
        assert result["chapel_grace"] is False

    def test_sentry_torch_shop_default(self):
        """Default sentry_torch_shop is True."""
        result = _make_result()
        assert result["sentry_torch_shop"] is True

    def test_sentry_torch_shop_false(self):
        """sentry_torch_shop=False is passed through."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(sentry_torch_shop=False))
        assert result["sentry_torch_shop"] is False

    def test_tarnished_pack_default(self):
        """Default tarnished_pack is False (pack-neutral seed)."""
        result = _make_result()
        assert result["tarnished_pack"] is False

    def test_tarnished_pack_true(self):
        """tarnished_pack=True is passed through."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(tarnished_pack=True))
        assert result["tarnished_pack"] is True

    def test_finish_boss_defeat_flag_present(self):
        """finish_boss_defeat_flag is included in the output."""
        result = _make_result()
        assert "finish_boss_defeat_flag" in result

    def test_finish_boss_defeat_flag_from_cluster(self):
        """finish_boss_defeat_flag reflects the end node's cluster defeat_flag."""
        dag = make_test_dag()
        dag.nodes["end"].cluster.defeat_flag = 19000800
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["finish_boss_defeat_flag"] == 19000800

    def test_finish_boss_defeat_flag_zero_when_missing(self):
        """finish_boss_defeat_flag is 0 when cluster has no defeat_flag."""
        result = _make_result()
        assert result["finish_boss_defeat_flag"] == 0


# =============================================================================
# Node exits tests
# =============================================================================


class TestNodeExits:
    """Tests for exits field in graph.json nodes."""

    def test_exits_present_in_nodes(self):
        """Every node has an exits key."""
        result = _make_result()
        for node_id, node_data in result["nodes"].items():
            assert "exits" in node_data, f"Node {node_id} missing exits"

    def test_exits_from_dag_edges(self):
        """Exits match actual DAG edges from each node."""
        result = _make_result()
        # start has 2 exits (to c_a and c_b)
        start_exits = result["nodes"]["c_start"]["exits"]
        assert len(start_exits) == 2
        exit_targets = {e["to"] for e in start_exits}
        assert exit_targets == {"c_a", "c_b"}

    def test_exit_fields(self):
        """Each exit has fog_id, text, to, and from fields."""
        result = _make_result()
        for node_id, node_data in result["nodes"].items():
            for exit_item in node_data["exits"]:
                assert "fog_id" in exit_item, f"Exit in {node_id} missing fog_id"
                assert "text" in exit_item, f"Exit in {node_id} missing text"
                assert "to" in exit_item, f"Exit in {node_id} missing to"
                assert "from" in exit_item, f"Exit in {node_id} missing from"

    def test_end_node_has_no_exits(self):
        """Final boss node has exits: []."""
        result = _make_result()
        assert result["nodes"]["c_end"]["exits"] == []

    def test_exit_text_from_cluster(self):
        """Exit text comes from the cluster's exit_fogs text field."""
        result = _make_result()
        start_exits = result["nodes"]["c_start"]["exits"]
        # fog_1 has text "Gate to A", fog_2 has text "Gate to B"
        exit_by_fog = {e["fog_id"]: e for e in start_exits}
        assert exit_by_fog["fog_1"]["text"] == "Gate to A"
        assert exit_by_fog["fog_2"]["text"] == "Gate to B"

    def test_exit_from_zone(self):
        """Exit 'from' field contains the origin zone within the cluster."""
        result = _make_result()
        # start exits both come from z_start
        start_exits = result["nodes"]["c_start"]["exits"]
        for exit_item in start_exits:
            assert exit_item["from"] == "z_start"
        # branch b exit comes from z_b1 (not z_b2)
        b_exits = result["nodes"]["c_b"]["exits"]
        assert len(b_exits) == 1
        assert b_exits[0]["from"] == "z_b1"

    def test_exit_from_text_from_zone_names(self):
        """Exit 'from_text' is populated from zone_names when available."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={"z_start": "Starting Area", "z_b1": "Branch B Room 1"},
        )
        result = dag_to_dict(dag, clusters)
        # start exits have from=z_start → from_text present
        for exit_item in result["nodes"]["c_start"]["exits"]:
            assert exit_item["from_text"] == "Starting Area"
        # branch b exit has from=z_b1 → from_text present
        b_exits = result["nodes"]["c_b"]["exits"]
        assert b_exits[0]["from_text"] == "Branch B Room 1"

    def test_exit_from_text_absent_when_zone_name_missing(self):
        """Exit has no 'from_text' when zone_names lacks the zone ID."""
        result = _make_result()  # uses zone_names={}
        for node_data in result["nodes"].values():
            for exit_item in node_data["exits"]:
                assert "from_text" not in exit_item

    def test_exit_from_uses_fogref_zone_even_when_not_in_exit_fogs(self):
        """Exit 'from' uses FogRef zone even when fog_id not in cluster exit_fogs."""
        dag = make_test_dag()
        dag.add_edge(
            "start", "a", FogRef("unknown_fog", "z_start"), FogRef("fog_1", "z_a")
        )
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        start_exits = result["nodes"]["c_start"]["exits"]
        unknown_exits = [e for e in start_exits if e["fog_id"] == "unknown_fog"]
        assert len(unknown_exits) == 1
        # FogRef always carries zone, so 'from' is always present
        assert unknown_exits[0]["from"] == "z_start"

    def test_exit_text_fallback_to_fog_id(self):
        """When text is missing from exit_fogs, falls back to fog_id."""
        dag = make_test_dag()
        # Remove text from start's exit_fogs
        dag.nodes["start"].cluster.exit_fogs = [
            {"fog_id": "fog_1", "zone": "z_start"},
            {"fog_id": "fog_2", "zone": "z_start"},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        start_exits = result["nodes"]["c_start"]["exits"]
        exit_by_fog = {e["fog_id"]: e for e in start_exits}
        assert exit_by_fog["fog_1"]["text"] == "fog_1"
        assert exit_by_fog["fog_2"]["text"] == "fog_2"

    def test_exit_text_prefers_side_text(self):
        """When side_text is present, it takes priority over gate-level text."""
        dag = make_test_dag()
        # Add side_text to start's exit_fogs
        dag.nodes["start"].cluster.exit_fogs = [
            {
                "fog_id": "fog_1",
                "zone": "z_start",
                "text": "Gate Name",
                "side_text": "detailed side description",
            },
            {"fog_id": "fog_2", "zone": "z_start", "text": "Gate to B"},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        start_exits = result["nodes"]["c_start"]["exits"]
        exit_by_fog = {e["fog_id"]: e for e in start_exits}
        # fog_1 should use side_text
        assert exit_by_fog["fog_1"]["text"] == "detailed side description"
        # fog_2 falls back to gate-level text
        assert exit_by_fog["fog_2"]["text"] == "Gate to B"


# =============================================================================
# Node entrances tests
# =============================================================================


class TestNodeEntrances:
    """Tests for entrances field in graph.json nodes."""

    def test_entrances_present_in_nodes(self):
        """Every node has an entrances key."""
        result = _make_result()
        for node_id, node_data in result["nodes"].items():
            assert "entrances" in node_data, f"Node {node_id} missing entrances"

    def test_entrances_from_dag_edges(self):
        """Entrances match actual DAG edges targeting each node."""
        result = _make_result()
        # end node has 2 entrances (from c_a and c_b)
        end_entrances = result["nodes"]["c_end"]["entrances"]
        assert len(end_entrances) == 2
        entrance_sources = {e["from"] for e in end_entrances}
        assert entrance_sources == {"c_a", "c_b"}

    def test_entrance_fields(self):
        """Each entrance has text, from, and to fields."""
        result = _make_result()
        for node_id, node_data in result["nodes"].items():
            for ent in node_data["entrances"]:
                assert "text" in ent, f"Entrance in {node_id} missing text"
                assert "from" in ent, f"Entrance in {node_id} missing from"
                assert "to" in ent, f"Entrance in {node_id} missing to"

    def test_start_node_has_no_entrances(self):
        """Start node has entrances: []."""
        result = _make_result()
        assert result["nodes"]["c_start"]["entrances"] == []

    def test_entrance_text_from_cluster(self):
        """Entrance text comes from the cluster's entry_fogs text field."""
        result = _make_result()
        # c_a has entry_fogs with text "Gate to A"
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert len(a_entrances) == 1
        assert a_entrances[0]["text"] == "Gate to A"

    def test_entrance_from_is_source_cluster_id(self):
        """Entrance 'from' field is the source cluster ID."""
        result = _make_result()
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert a_entrances[0]["from"] == "c_start"
        b_entrances = result["nodes"]["c_b"]["entrances"]
        assert b_entrances[0]["from"] == "c_start"

    def test_entrance_to_is_entry_zone(self):
        """Entrance 'to' field is the zone within this node where we arrive."""
        result = _make_result()
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert a_entrances[0]["to"] == "z_a"
        b_entrances = result["nodes"]["c_b"]["entrances"]
        assert b_entrances[0]["to"] == "z_b1"

    def test_entrance_to_text_from_zone_names(self):
        """Entrance 'to_text' is populated from zone_names when available."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={"z_a": "Branch A Room", "z_b1": "Branch B Room 1"},
        )
        result = dag_to_dict(dag, clusters)
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert a_entrances[0]["to_text"] == "Branch A Room"
        b_entrances = result["nodes"]["c_b"]["entrances"]
        assert b_entrances[0]["to_text"] == "Branch B Room 1"

    def test_entrance_to_text_absent_when_zone_name_missing(self):
        """Entrance has no 'to_text' when zone_names lacks the zone ID."""
        result = _make_result()  # uses zone_names={}
        for node_data in result["nodes"].values():
            for ent in node_data["entrances"]:
                assert "to_text" not in ent

    def test_entrance_text_prefers_side_text(self):
        """When side_text is present in entry_fogs, it takes priority over text."""
        dag = make_test_dag()
        dag.nodes["a"].cluster.entry_fogs = [
            {
                "fog_id": "fog_1",
                "zone": "z_a",
                "text": "Gate Name",
                "side_text": "detailed entry description",
            },
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert a_entrances[0]["text"] == "detailed entry description"

    def test_entrance_text_fallback_to_fog_id(self):
        """When text is missing from entry_fogs, falls back to fog_id."""
        dag = make_test_dag()
        dag.nodes["a"].cluster.entry_fogs = [
            {"fog_id": "fog_1", "zone": "z_a"},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        a_entrances = result["nodes"]["c_a"]["entrances"]
        assert a_entrances[0]["text"] == "fog_1"

    def test_merge_node_has_multiple_entrances(self):
        """End node (merge point) has entrances from both branches."""
        result = _make_result()
        end_entrances = result["nodes"]["c_end"]["entrances"]
        assert len(end_entrances) == 2
        # Check both branches contribute
        from_clusters = [e["from"] for e in end_entrances]
        assert "c_a" in from_clusters
        assert "c_b" in from_clusters


# =============================================================================
# Duplicate fog_id across zones tests
# =============================================================================


class TestDuplicateFogIdAcrossZones:
    """Tests for clusters with the same fog_id in exit_fogs for multiple zones.

    This reproduces the Redmane Castle scenario where AEG099_001_9001 appears
    as an exit from both caelid_redmane_boss and caelid_redmane_postboss zones
    (two sides of the same physical fog gate).
    """

    def _make_dag_with_duplicate_exit_fogs(self) -> tuple[Dag, ClusterPool]:
        """Create a DAG where a multi-zone cluster has duplicate fog_ids.

        Structure:
            start -> mid -> dest_1
                         -> dest_2

        mid has two zones (zone_a, zone_b) with fog_id "shared_fog" as an
        exit from both zones (two sides of the same gate).
        """
        dag = Dag(seed=99)

        dag.add_node(
            DagNode(
                id="start",
                cluster=make_cluster(
                    "c_start",
                    zones=["z_start"],
                    cluster_type="start",
                    entry_fogs=[],
                    exit_fogs=[
                        {"fog_id": "fog_entry", "zone": "z_start", "text": "To mid"},
                    ],
                ),
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[FogRef("fog_entry", "z_start")],
            )
        )

        # Multi-zone cluster with duplicate fog_id across zones
        dag.add_node(
            DagNode(
                id="mid",
                cluster=make_cluster(
                    "c_mid",
                    zones=["zone_a", "zone_b"],
                    cluster_type="boss_arena",
                    entry_fogs=[
                        {"fog_id": "fog_entry", "zone": "zone_b", "text": "Entry"},
                    ],
                    exit_fogs=[
                        {
                            "fog_id": "unique_fog",
                            "zone": "zone_a",
                            "text": "Unique exit",
                        },
                        # Same fog_id, different zones (two sides of one gate)
                        {
                            "fog_id": "shared_fog",
                            "zone": "zone_a",
                            "text": "Shared A side",
                        },
                        {
                            "fog_id": "shared_fog",
                            "zone": "zone_b",
                            "text": "Shared B side",
                        },
                    ],
                ),
                layer=1,
                tier=3,
                entry_fogs=[FogRef("fog_entry", "zone_b")],
                exit_fogs=[
                    FogRef("unique_fog", "zone_a"),
                    FogRef("shared_fog", "zone_a"),
                    FogRef("shared_fog", "zone_b"),
                ],
            )
        )

        dag.add_node(
            DagNode(
                id="dest_1",
                cluster=make_cluster(
                    "c_dest1",
                    zones=["z_d1"],
                    cluster_type="mini_dungeon",
                    entry_fogs=[
                        {"fog_id": "d1_entry", "zone": "z_d1", "text": "Dest 1 entry"},
                    ],
                    exit_fogs=[],
                ),
                layer=2,
                tier=5,
                entry_fogs=[FogRef("d1_entry", "z_d1")],
                exit_fogs=[],
            )
        )

        dag.add_node(
            DagNode(
                id="dest_2",
                cluster=make_cluster(
                    "c_dest2",
                    zones=["z_d2"],
                    cluster_type="mini_dungeon",
                    entry_fogs=[
                        {"fog_id": "d2_entry", "zone": "z_d2", "text": "Dest 2 entry"},
                    ],
                    exit_fogs=[],
                ),
                layer=2,
                tier=5,
                entry_fogs=[FogRef("d2_entry", "z_d2")],
                exit_fogs=[],
            )
        )

        dag.add_edge(
            "start",
            "mid",
            FogRef("fog_entry", "z_start"),
            FogRef("fog_entry", "zone_b"),
        )
        # Two edges using the same fog_id but from different zone sides
        dag.add_edge(
            "mid",
            "dest_1",
            FogRef("shared_fog", "zone_a"),
            FogRef("d1_entry", "z_d1"),
        )
        dag.add_edge(
            "mid",
            "dest_2",
            FogRef("shared_fog", "zone_b"),
            FogRef("d2_entry", "z_d2"),
        )

        dag.start_id = "start"
        dag.end_id = "dest_2"

        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={
                "zone_a": "m10_00",
                "zone_b": "m10_00",
                "z_start": "m00_00",
                "z_d1": "m20_00",
                "z_d2": "m30_00",
            },
            zone_names={},
        )
        return dag, clusters

    def test_connections_have_different_exit_areas(self):
        """Two edges with same fog_id get different exit_area (different fog sides)."""
        dag, clusters = self._make_dag_with_duplicate_exit_fogs()
        result = dag_to_dict(dag, clusters)

        shared_conns = [
            c for c in result["connections"] if "shared_fog" in c["exit_gate"]
        ]
        assert len(shared_conns) == 2

        exit_areas = {c["exit_area"] for c in shared_conns}
        assert exit_areas == {
            "zone_a",
            "zone_b",
        }, f"Expected both zones, got {exit_areas}"

    def test_node_exits_have_different_from_zones(self):
        """Two exits with same fog_id get different 'from' zones."""
        dag, clusters = self._make_dag_with_duplicate_exit_fogs()
        result = dag_to_dict(dag, clusters)

        mid_exits = result["nodes"]["c_mid"]["exits"]
        shared_exits = [e for e in mid_exits if e["fog_id"] == "shared_fog"]
        assert len(shared_exits) == 2

        from_zones = {e["from"] for e in shared_exits}
        assert from_zones == {
            "zone_a",
            "zone_b",
        }, f"Expected both zones, got {from_zones}"


# =============================================================================
# Duplicate exit fog: zone resolution regression test
# =============================================================================


class TestDuplicateExitFogs:
    """Regression test for duplicate fog_ids resolving to wrong zone.

    When a cluster has the same fog_id as both an entry and an exit in
    different zones, the exit should use the zone that wasn't consumed
    by the entry — not the first match.
    """

    def test_single_edge_picks_correct_zone_for_duplicate_fog(self):
        """Single edge with duplicate fog_id resolves to correct zone (not first match)."""
        dag = Dag(seed=42)

        dag.add_node(
            DagNode(
                id="start",
                cluster=make_cluster(
                    "c_start",
                    zones=["z_start"],
                    cluster_type="start",
                    entry_fogs=[],
                    exit_fogs=[
                        {"fog_id": "fog_entry", "zone": "z_start", "text": "Go"},
                    ],
                ),
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[FogRef("fog_entry", "z_start")],
            )
        )

        # Cluster with same fog_id in two zones (like belurat_2c41)
        dag.add_node(
            DagNode(
                id="mid",
                cluster=make_cluster(
                    "c_mid",
                    zones=["zone_a", "zone_b"],
                    cluster_type="legacy_dungeon",
                    entry_fogs=[
                        {"fog_id": "shared_fog", "zone": "zone_a", "text": "Entry A"},
                    ],
                    exit_fogs=[
                        {"fog_id": "shared_fog", "zone": "zone_a", "text": "Side A"},
                        {"fog_id": "shared_fog", "zone": "zone_b", "text": "Side B"},
                    ],
                ),
                layer=1,
                tier=3,
                # After consuming entry (zone_a), only zone_b exit remains
                # FogRef now carries zone info:
                entry_fogs=[FogRef("shared_fog", "zone_a")],
                exit_fogs=[FogRef("shared_fog", "zone_b")],
            )
        )

        dag.add_node(
            DagNode(
                id="dest",
                cluster=make_cluster(
                    "c_dest",
                    zones=["z_dest"],
                    cluster_type="mini_dungeon",
                    entry_fogs=[
                        {"fog_id": "d_entry", "zone": "z_dest", "text": "Dest entry"},
                    ],
                    exit_fogs=[],
                ),
                layer=2,
                tier=5,
                entry_fogs=[FogRef("d_entry", "z_dest")],
                exit_fogs=[],
            )
        )

        dag.add_edge(
            "start",
            "mid",
            FogRef("fog_entry", "z_start"),
            FogRef("shared_fog", "zone_a"),
        )
        dag.add_edge(
            "mid",
            "dest",
            FogRef("shared_fog", "zone_b"),
            FogRef("d_entry", "z_dest"),
        )
        dag.start_id = "start"
        dag.end_id = "dest"

        clusters = ClusterPool(
            clusters=[n.cluster for n in dag.nodes.values()],
            zone_maps={
                "zone_a": "m10_00",
                "zone_b": "m20_00",
                "z_start": "m00_00",
                "z_dest": "m30_00",
            },
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        # The exit edge from mid should use zone_b (the remaining exit after
        # consuming zone_a entry)
        mid_conn = [
            c for c in result["connections"] if c["exit_area"] in ("zone_a", "zone_b")
        ]
        assert len(mid_conn) == 1
        assert mid_conn[0]["exit_area"] == "zone_b", (
            f"Expected zone_b (remaining after entry consumed zone_a), "
            f"got {mid_conn[0]['exit_area']}"
        )


# =============================================================================
# Starting larval tears tests
# =============================================================================


class TestStartingLarvalTears:
    """Tests for starting_larval_tears in graph.json output."""

    def test_default_value(self):
        """Default starting_larval_tears is 10."""
        result = _make_result()
        assert result["starting_larval_tears"] == 10

    def test_custom_value(self):
        """Custom starting_larval_tears is passed through."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(starting_larval_tears=5))
        assert result["starting_larval_tears"] == 5

    def test_zero_value(self):
        """starting_larval_tears=0 disables rebirth."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(starting_larval_tears=0))
        assert result["starting_larval_tears"] == 0


# =============================================================================
# ClusterData.from_dict unique exit filtering tests
# =============================================================================


class TestClusterDataFromDictUniqueFiltering:
    """Tests for unique exit_fogs filtering in ClusterData.from_dict()."""

    def test_unique_exits_filtered_from_exit_fogs(self):
        """Unique exits are removed from exit_fogs."""
        data = {
            "id": "test",
            "zones": ["z1"],
            "type": "mini_dungeon",
            "weight": 5,
            "exit_fogs": [
                {"fog_id": "normal_gate", "zone": "z1"},
                {"fog_id": "coffin_warp", "zone": "z1", "unique": True},
            ],
        }
        cluster = ClusterData.from_dict(data)
        assert len(cluster.exit_fogs) == 1
        assert cluster.exit_fogs[0]["fog_id"] == "normal_gate"

    def test_unique_exits_stored_in_unique_exit_fogs(self):
        """Unique exits are stored in unique_exit_fogs."""
        data = {
            "id": "test",
            "zones": ["z1"],
            "type": "mini_dungeon",
            "weight": 5,
            "exit_fogs": [
                {"fog_id": "normal_gate", "zone": "z1"},
                {
                    "fog_id": "coffin_warp",
                    "zone": "z1",
                    "unique": True,
                    "location": 12345,
                },
            ],
        }
        cluster = ClusterData.from_dict(data)
        assert len(cluster.unique_exit_fogs) == 1
        assert cluster.unique_exit_fogs[0]["fog_id"] == "coffin_warp"
        assert cluster.unique_exit_fogs[0]["location"] == 12345

    def test_no_unique_exits_empty_list(self):
        """No unique exits results in empty unique_exit_fogs."""
        data = {
            "id": "test",
            "zones": ["z1"],
            "type": "mini_dungeon",
            "weight": 5,
            "exit_fogs": [{"fog_id": "gate", "zone": "z1"}],
        }
        cluster = ClusterData.from_dict(data)
        assert cluster.unique_exit_fogs == []
        assert len(cluster.exit_fogs) == 1


# =============================================================================
# remove_entities tests
# =============================================================================


class TestRemoveEntities:
    """Tests for remove_entities in dag_to_dict output."""

    def test_empty_when_no_unique_exits(self):
        """remove_entities is empty when no clusters have unique exits."""
        result = _make_result()
        assert result["remove_entities"] == []

    def test_emits_entities_from_unique_exits(self):
        """remove_entities contains entries from unique_exit_fogs with locations."""
        dag = make_test_dag()
        # Add unique exits to a node's cluster
        dag.nodes["a"].cluster.unique_exit_fogs = [
            {
                "fog_id": "coffin_warp",
                "zone": "z_a",
                "unique": True,
                "location": 12051500,
            },
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_a": "m12_05_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert len(result["remove_entities"]) == 1
        assert result["remove_entities"][0] == {
            "map": "m12_05_00_00",
            "entity_id": 12051500,
        }

    def test_skips_unique_exits_without_location(self):
        """Unique exits without location field are skipped."""
        dag = make_test_dag()
        dag.nodes["a"].cluster.unique_exit_fogs = [
            {"fog_id": "warp_no_loc", "zone": "z_a", "unique": True},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_a": "m12_05_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["remove_entities"] == []

    def test_deduplicates_same_entity(self):
        """Same (map, entity_id) from different nodes is deduplicated."""
        dag = make_test_dag()
        dag.nodes["a"].cluster.unique_exit_fogs = [
            {"fog_id": "warp1", "zone": "z_a", "unique": True, "location": 12051500},
        ]
        dag.nodes["b"].cluster.unique_exit_fogs = [
            {"fog_id": "warp2", "zone": "z_a", "unique": True, "location": 12051500},
        ]
        # Both reference z_a which maps to same map
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_a": "m12_05_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert len(result["remove_entities"]) == 1

    def test_unused_exit_with_location_removed(self):
        """Regular exit_fogs with location but NOT used in edges are removed."""
        dag = make_test_dag()
        # Add a location to an exit_fog that is NOT used in any edge
        # The end node has no outgoing edges, so all its exit_fogs are unused
        dag.nodes["end"].cluster.exit_fogs = [
            {"fog_id": "unused_warp", "zone": "z_end", "location": 99999},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_end": "m13_00_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert {"map": "m13_00_00_00", "entity_id": 99999} in result["remove_entities"]

    def test_used_exit_with_location_not_removed(self):
        """Regular exit_fogs with location that ARE used in edges are NOT removed."""
        dag = make_test_dag()
        # Add location to start's fog_1 exit, which IS used (edge start→a)
        dag.nodes["start"].cluster.exit_fogs = [
            {"fog_id": "fog_1", "zone": "z_start", "location": 88888},
            {"fog_id": "fog_2", "zone": "z_start"},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_start": "m10_00_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        # fog_1 is used in edge start→a, so its entity should NOT be removed
        removed = {(e["map"], e["entity_id"]) for e in result["remove_entities"]}
        assert ("m10_00_00_00", 88888) not in removed

    def test_unused_exit_without_location_ignored(self):
        """Regular exit_fogs without location are not added to remove_entities."""
        dag = make_test_dag()
        # end node's exit_fogs have no location
        dag.nodes["end"].cluster.exit_fogs = [
            {"fog_id": "unused_warp", "zone": "z_end"},  # No location
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_end": "m13_00_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["remove_entities"] == []

    def test_unused_exit_deduplicates_with_unique_exits(self):
        """Unused regular exit and unique exit with same entity are deduplicated."""
        dag = make_test_dag()
        # Same entity from unique and regular exit
        dag.nodes["a"].cluster.unique_exit_fogs = [
            {"fog_id": "warp1", "zone": "z_a", "unique": True, "location": 55555},
        ]
        dag.nodes["end"].cluster.exit_fogs = [
            {"fog_id": "warp2", "zone": "z_a", "location": 55555},
        ]
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={"z_a": "m12_05_00_00"},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        # Should be deduplicated to just 1 entry
        matching = [e for e in result["remove_entities"] if e["entity_id"] == 55555]
        assert len(matching) == 1


# =============================================================================
# _make_fullname cross-map warp tests
# =============================================================================


def _make_cross_map_fog_data() -> dict:
    """Create fog_data simulating a cross-map boundary warp (e.g., Raya Lucaria).

    Entity 1035452610 is on the academy_entrance side (m60_35_46_00).
    Entity 1035462610 is the paired entity on the liurnia side (m60_35_45_00).
    They connect the same two zones but are in different map tiles.
    """
    return {
        # South gate: academy_entrance side (internal)
        "1035452610": {
            "type": "warp",
            "zones": ["academy_entrance", "liurnia"],
            "map": "m60_35_46_00",
            "destination_map": "m60_35_45_00",
        },
        "m60_35_46_00_1035452610": {
            "type": "warp",
            "zones": ["academy_entrance", "liurnia"],
            "map": "m60_35_46_00",
            "destination_map": "m60_35_45_00",
        },
        # South gate: liurnia side (external) — the paired entity
        "1035462610": {
            "type": "warp",
            "zones": ["liurnia", "academy_entrance"],
            "map": "m60_35_45_00",
            "destination_map": "m60_35_46_00",
        },
        "m60_35_45_00_1035462610": {
            "type": "warp",
            "zones": ["liurnia", "academy_entrance"],
            "map": "m60_35_45_00",
            "destination_map": "m60_35_46_00",
        },
        # A same-map boss warp (no cross-map issue)
        "30122840": {
            "type": "warp",
            "zones": ["dungeon_boss", "dungeon"],
            "map": "m30_12_00_00",
            "destination_map": "m30_12_00_00",
        },
        "m30_12_00_00_30122840": {
            "type": "warp",
            "zones": ["dungeon_boss", "dungeon"],
            "map": "m30_12_00_00",
            "destination_map": "m30_12_00_00",
        },
    }


def _make_pool() -> ClusterPool:
    """Minimal ClusterPool for _make_fullname tests."""
    return ClusterPool(
        clusters=[],
        zone_maps={
            "academy_entrance": "m14_00_00_00",
            "liurnia": "m60_35_45_00",
            "dungeon_boss": "m30_12_00_00",
            "dungeon": "m30_12_00_00",
        },
        zone_names={},
    )


class TestMakeFullnameCrossMapWarps:
    """Tests for _make_fullname handling of cross-map boundary warps.

    Overworld warps that span different map tiles have two entities — one on
    each side. Entry gates need the external-side entity (FogMod From edge),
    exit gates need the internal-side entity (FogMod To edge).
    """

    def test_entry_internal_resolves_to_external(self):
        """Entry warp on internal side resolves to paired external entity."""
        fog_data = _make_cross_map_fog_data()
        pool = _make_pool()

        result = _make_fullname(
            "1035452610", "academy_entrance", pool, fog_data, is_entry=True
        )
        assert result == "m60_35_45_00_1035462610"

    def test_entry_already_external_unchanged(self):
        """Entry warp already on external side stays unchanged."""
        fog_data = _make_cross_map_fog_data()
        pool = _make_pool()

        result = _make_fullname(
            "1035462610", "academy_entrance", pool, fog_data, is_entry=True
        )
        assert result == "m60_35_45_00_1035462610"

    def test_exit_external_resolves_to_internal(self):
        """Exit warp on external side resolves to paired internal entity."""
        fog_data = _make_cross_map_fog_data()
        pool = _make_pool()

        result = _make_fullname(
            "1035462610", "academy_entrance", pool, fog_data, is_entry=False
        )
        assert result == "m60_35_46_00_1035452610"

    def test_exit_already_internal_unchanged(self):
        """Exit warp already on internal side stays unchanged."""
        fog_data = _make_cross_map_fog_data()
        pool = _make_pool()

        result = _make_fullname(
            "1035452610", "academy_entrance", pool, fog_data, is_entry=False
        )
        assert result == "m60_35_46_00_1035452610"

    def test_same_map_warp_unaffected(self):
        """Same-map boss warps (dest_map == map) are not altered."""
        fog_data = _make_cross_map_fog_data()
        pool = _make_pool()

        entry = _make_fullname(
            "30122840", "dungeon_boss", pool, fog_data, is_entry=True
        )
        exit_ = _make_fullname(
            "30122840", "dungeon_boss", pool, fog_data, is_entry=False
        )
        assert entry == "m30_12_00_00_30122840"
        assert exit_ == "m30_12_00_00_30122840"

    def test_no_paired_entity_falls_through(self, capsys):
        """When no paired entity exists, falls through with warning."""
        fog_data = {
            "9999999": {
                "type": "warp",
                "zones": ["zone_a", "zone_b"],
                "map": "m60_01_00_00",
                "destination_map": "m60_02_00_00",
            },
        }
        pool = ClusterPool(
            clusters=[],
            zone_maps={"zone_a": "m60_01_00_00"},
            zone_names={},
        )

        # Entry with internal entity but no paired entity in dest_map
        result = _make_fullname("9999999", "zone_a", pool, fog_data, is_entry=True)
        # Falls through to default: map_id + fog_id
        assert result == "m60_01_00_00_9999999"

        captured = capsys.readouterr()
        assert "Warning" in captured.out
        assert "9999999" in captured.out

    def test_non_numeric_fog_unaffected(self):
        """AEG fog gates (non-numeric) skip the warp cross-map logic entirely."""
        fog_data = {
            "AEG099_001_9000": {
                "zones": ["academy_entrance"],
                "map": "m14_00_00_00",
            },
            "m14_00_00_00_AEG099_001_9000": {
                "zones": ["academy_entrance"],
                "map": "m14_00_00_00",
            },
        }
        pool = _make_pool()

        result = _make_fullname(
            "AEG099_001_9000", "academy_entrance", pool, fog_data, is_entry=True
        )
        assert result == "m14_00_00_00_AEG099_001_9000"


# =============================================================================
# load_vanilla_tiers tests
# =============================================================================


class TestLoadVanillaTiers:
    """Tests for load_vanilla_tiers function."""

    def test_parses_enemy_areas(self, tmp_path: Path):
        """Parses Name and ScalingTier from EnemyAreas section."""
        content = """\
Items: []
EnemyAreas:
- Name: limgrave
  Groups: 123
  ScalingTier: 1
- Name: stormveil
  Cols: m10_00_00_00_h001
  ScalingTier: 3
- Name: caelid
  ScalingTier: 10
"""
        p = tmp_path / "foglocations2.txt"
        p.write_text(content, encoding="utf-8")

        tiers = load_vanilla_tiers(p)
        assert tiers == {"limgrave": 1, "stormveil": 3, "caelid": 10}

    def test_missing_file_returns_empty(self, tmp_path: Path):
        """Returns empty dict when file doesn't exist."""
        p = tmp_path / "nonexistent.txt"
        tiers = load_vanilla_tiers(p)
        assert tiers == {}

    def test_no_enemy_areas_returns_empty(self, tmp_path: Path):
        """Returns empty dict when file has no EnemyAreas section."""
        p = tmp_path / "foglocations2.txt"
        p.write_text("Items: []\n", encoding="utf-8")
        tiers = load_vanilla_tiers(p)
        assert tiers == {}

    def test_real_file(self):
        """Smoke test against the real foglocations2.txt."""
        real_path = Path(__file__).parent.parent / "data" / "foglocations2.txt"
        if not real_path.exists():
            return  # Skip if not available
        tiers = load_vanilla_tiers(real_path)
        # Should have many entries
        assert len(tiers) > 50
        # Spot-check known values
        assert tiers["limgrave"] == 1
        assert tiers["stormveil"] == 3
        assert tiers["stormveil_godrick"] == 4


# =============================================================================
# original_tier in dag_to_dict tests
# =============================================================================


class TestOriginalTier:
    """Tests for original_tier field in dag_to_dict output."""

    def test_none_when_no_vanilla_tiers(self):
        """original_tier is None when vanilla_tiers not provided."""
        result = _make_result()
        for node_data in result["nodes"].values():
            assert node_data["original_tier"] is None

    def test_populated_from_vanilla_tiers(self):
        """original_tier is set from vanilla_tiers mapping."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        vanilla_tiers = {"z_start": 1, "z_a": 5, "z_b1": 8, "z_b2": 12, "z_end": 20}
        result = dag_to_dict(
            dag, clusters, GraphExportOptions(vanilla_tiers=vanilla_tiers)
        )

        assert result["nodes"]["c_start"]["original_tier"] == 1
        assert result["nodes"]["c_a"]["original_tier"] == 5
        # c_b has zones z_b1 (8) and z_b2 (12) → max is 12
        assert result["nodes"]["c_b"]["original_tier"] == 12
        assert result["nodes"]["c_end"]["original_tier"] == 20

    def test_max_of_multiple_zones(self):
        """original_tier uses max tier across multiple zones in a node."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        # Only provide tiers for the multi-zone node (c_b has z_b1, z_b2)
        vanilla_tiers = {"z_b1": 3, "z_b2": 7}
        result = dag_to_dict(
            dag, clusters, GraphExportOptions(vanilla_tiers=vanilla_tiers)
        )

        assert result["nodes"]["c_b"]["original_tier"] == 7
        # Nodes with no matching zones get None
        assert result["nodes"]["c_start"]["original_tier"] is None

    def test_partial_zone_coverage(self):
        """original_tier works when only some zones have tiers."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        # Only z_b2 has a tier, z_b1 doesn't
        vanilla_tiers = {"z_b2": 15}
        result = dag_to_dict(
            dag, clusters, GraphExportOptions(vanilla_tiers=vanilla_tiers)
        )

        assert result["nodes"]["c_b"]["original_tier"] == 15


class TestIgnorePairInConnections:
    """Tests for ignore_pair field in dag_to_dict connections."""

    def test_ignore_pair_set_when_target_has_allow_entry_as_exit(self):
        """Connections targeting an allow_entry_as_exit cluster get ignore_pair=True."""
        dag = Dag(seed=42)
        start_cluster = make_cluster(
            "c_start",
            zones=["z_start"],
            cluster_type="start",
            weight=5,
            entry_fogs=[],
            exit_fogs=[{"fog_id": "fog_1", "zone": "z_start", "text": "Out"}],
        )
        boss_cluster = ClusterData(
            id="c_boss",
            zones=["z_boss"],
            type="boss_arena",
            weight=3,
            entry_fogs=[{"fog_id": "fog_1", "zone": "z_boss", "text": "In"}],
            exit_fogs=[
                {"fog_id": "fog_1", "zone": "z_boss", "text": "Back"},
                {"fog_id": "fog_2", "zone": "z_boss", "text": "Out"},
            ],
            allow_entry_as_exit=True,
        )
        dag.add_node(
            DagNode(
                id="start",
                cluster=start_cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[FogRef("fog_1", "z_start")],
            )
        )
        dag.add_node(
            DagNode(
                id="boss",
                cluster=boss_cluster,
                layer=1,
                tier=5,
                entry_fogs=[FogRef("fog_1", "z_boss")],
                exit_fogs=[FogRef("fog_1", "z_boss"), FogRef("fog_2", "z_boss")],
            )
        )
        dag.add_edge(
            "start", "boss", FogRef("fog_1", "z_start"), FogRef("fog_1", "z_boss")
        )
        dag.start_id = "start"
        dag.end_id = "boss"

        clusters = ClusterPool(
            clusters=[start_cluster, boss_cluster],
            zone_maps={"z_start": "m10_00_00_00", "z_boss": "m11_00_00_00"},
            zone_names={},
        )

        result = dag_to_dict(dag, clusters)

        assert len(result["connections"]) == 1
        assert result["connections"][0]["ignore_pair"] is True

    def test_no_ignore_pair_when_target_is_normal(self):
        """Connections targeting a normal cluster do NOT get ignore_pair."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={
                "z_start": "m10_00_00_00",
                "z_a": "m11_00_00_00",
                "z_b1": "m12_00_00_00",
                "z_b2": "m12_00_00_00",
                "z_end": "m13_00_00_00",
            },
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)

        for conn in result["connections"]:
            assert "ignore_pair" not in conn

    def test_ignore_pair_set_when_source_reuses_entry_as_exit(self):
        """When a source cluster uses one of its own entry-as-exit fogs as the
        exit of an outgoing edge, that connection must carry ignore_pair=True.

        Without this, FogMod's Graph.Connect rejects the connection with
        "Already matched pair" because the same physical fog gate is referenced
        by both an inbound entrance edge (from a previous connection into the
        cluster) and an outbound exit edge.

        Regression test for the failure observed on seed 860611284 where
        ``liurnia_blackknifecatacombs_boss --[F]--> academy`` failed because F
        was the entry-as-exit fog used by the previous
        ``precipice_boss --> liurnia_blackknifecatacombs_boss`` connection.
        """
        # Source cluster with allow_entry_as_exit=True and one entry/exit pair
        # sharing fog "F", plus a second exit "G" with no entry counterpart.
        source_cluster = ClusterData(
            id="c_src",
            zones=["z_src"],
            type="boss_arena",
            weight=3,
            entry_fogs=[{"fog_id": "F", "zone": "z_src", "text": "front"}],
            exit_fogs=[
                {"fog_id": "F", "zone": "z_src", "text": "front (back out)"},
                {"fog_id": "G", "zone": "z_src", "text": "side"},
            ],
            allow_entry_as_exit=True,
        )
        upstream_cluster = make_cluster(
            "c_up",
            zones=["z_up"],
            cluster_type="mini_dungeon",
            entry_fogs=[],
            exit_fogs=[{"fog_id": "U", "zone": "z_up", "text": "out"}],
        )
        downstream_normal = make_cluster(
            "c_dn",
            zones=["z_dn"],
            cluster_type="mini_dungeon",
            entry_fogs=[{"fog_id": "D", "zone": "z_dn", "text": "in"}],
            exit_fogs=[],
        )

        dag = Dag(seed=0)
        dag.add_node(
            DagNode(
                id="up",
                cluster=upstream_cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[FogRef("U", "z_up")],
            )
        )
        dag.add_node(
            DagNode(
                id="src",
                cluster=source_cluster,
                layer=1,
                tier=2,
                entry_fogs=[FogRef("F", "z_src")],
                exit_fogs=[FogRef("F", "z_src"), FogRef("G", "z_src")],
            )
        )
        dag.add_node(
            DagNode(
                id="dn",
                cluster=downstream_normal,
                layer=2,
                tier=3,
                entry_fogs=[FogRef("D", "z_dn")],
                exit_fogs=[],
            )
        )
        dag.start_id = "up"
        dag.end_id = "dn"

        # Edge 1: up -> src, src enters through its entry-as-exit fog F.
        dag.add_edge("up", "src", FogRef("U", "z_up"), FogRef("F", "z_src"))
        # Edge 2: src -> dn, src exits through the SAME fog F it entered through.
        dag.add_edge("src", "dn", FogRef("F", "z_src"), FogRef("D", "z_dn"))

        clusters = ClusterPool(
            clusters=[upstream_cluster, source_cluster, downstream_normal],
            zone_maps={
                "z_up": "m10_00_00_00",
                "z_src": "m11_00_00_00",
                "z_dn": "m12_00_00_00",
            },
            zone_names={},
        )

        result = dag_to_dict(dag, clusters)

        # Find the src -> dn connection; it must carry ignore_pair=True even
        # though the target (c_dn) does not have allow_entry_as_exit.
        src_to_dn = next(
            c
            for c in result["connections"]
            if c["exit_area"] == "z_src" and c["entrance_area"] == "z_dn"
        )
        assert src_to_dn.get("ignore_pair") is True

        # Sanity: edge up -> src also gets ignore_pair (target has allow_entry_as_exit).
        up_to_src = next(
            c
            for c in result["connections"]
            if c["exit_area"] == "z_up" and c["entrance_area"] == "z_src"
        )
        assert up_to_src.get("ignore_pair") is True


class TestPatchGraphBossPlacements:
    def test_patch_matches_defeat_flag(self, tmp_path):
        """Node with defeat_flag matching a placement key gets randomized_boss."""
        graph = {
            "nodes": {
                "stormveil_godrick": {
                    "type": "major_boss",
                    "display_name": "Stormveil Castle",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        placements = {"14000850": {"name": "Rennala", "entity_id": 14000800}}

        # Build a minimal DAG with matching defeat_flag
        dag = Dag(seed=1)
        cluster = make_cluster(
            "stormveil_godrick", cluster_type="major_boss", exit_fogs=[]
        )
        cluster.defeat_flag = 14000850
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements)

        patched = json.loads(graph_path.read_text())
        assert patched["nodes"]["stormveil_godrick"]["randomized_bosses"] == ["Rennala"]

    def test_patch_200m_offset_match(self, tmp_path):
        """Radahn/Fire Giant: defeat_flag = entity_id + 200_000_000."""
        graph = {
            "nodes": {
                "radahn_arena": {
                    "type": "major_boss",
                    "display_name": "Radahn Arena",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        # Entity ID = 1_052_380_800, defeat_flag = 1_252_380_800
        placements = {"1052380800": {"name": "Fire Giant", "entity_id": 99999}}

        dag = Dag(seed=1)
        cluster = make_cluster("radahn_arena", cluster_type="major_boss", exit_fogs=[])
        cluster.defeat_flag = 1_252_380_800  # entity_id + 200M
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements)

        patched = json.loads(graph_path.read_text())
        assert patched["nodes"]["radahn_arena"]["randomized_bosses"] == ["Fire Giant"]

    def test_patch_no_match_leaves_node_unchanged(self, tmp_path):
        """Node without matching defeat_flag is not modified."""
        graph = {
            "nodes": {
                "some_dungeon": {
                    "type": "mini_dungeon",
                    "display_name": "Some Dungeon",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        placements = {"99999999": {"name": "SomeBoss", "entity_id": 11111}}

        dag = Dag(seed=1)
        cluster = make_cluster("some_dungeon", exit_fogs=[])
        cluster.defeat_flag = 0  # No defeat flag
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements)

        patched = json.loads(graph_path.read_text())
        assert "randomized_bosses" not in patched["nodes"]["some_dungeon"]

    def test_patch_empty_placements_no_change(self, tmp_path):
        """Empty placements dict leaves graph unchanged."""
        graph = {"nodes": {"a": {"type": "major_boss"}}}
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        dag = Dag(seed=1)
        cluster = make_cluster("a", cluster_type="major_boss", exit_fogs=[])
        cluster.defeat_flag = 14000850
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, {})

        patched = json.loads(graph_path.read_text())
        assert "randomized_bosses" not in patched["nodes"]["a"]

    def test_patch_sets_boss_name(self, tmp_path):
        """Patching sets both randomized_bosses and boss_name."""
        graph = {
            "nodes": {
                "stormveil_godrick": {
                    "type": "major_boss",
                    "display_name": "Stormveil Castle",
                    "boss_name": "Godrick the Grafted",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        placements = {"14000850": {"name": "Rennala", "entity_id": 14000800}}

        dag = Dag(seed=1)
        cluster = make_cluster(
            "stormveil_godrick", cluster_type="major_boss", exit_fogs=[]
        )
        cluster.defeat_flag = 14000850
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements)

        patched = json.loads(graph_path.read_text())
        assert patched["nodes"]["stormveil_godrick"]["randomized_bosses"] == ["Rennala"]
        assert patched["nodes"]["stormveil_godrick"]["boss_name"] == "Rennala"

    def test_patch_multi_phase_captures_both(self, tmp_path):
        """Multi-phase boss captures both phase replacements."""
        graph = {
            "nodes": {
                "fire_giant_arena": {
                    "type": "major_boss",
                    "display_name": "Fire Giant",
                    "boss_name": "Fire Giant",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        placements = {
            "1052520801": {"name": "Godskin Noble", "entity_id": 99},
            "1052520800": {"name": "Margit", "entity_id": 98},
        }
        phase_mapping = {1052520800: 1052520801}

        dag = Dag(seed=1)
        cluster = make_cluster(
            "fire_giant_arena", cluster_type="major_boss", exit_fogs=[]
        )
        cluster.defeat_flag = 1_252_520_800
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements, phase_mapping)

        patched = json.loads(graph_path.read_text())
        node = patched["nodes"]["fire_giant_arena"]
        assert node["randomized_bosses"] == ["Godskin Noble", "Margit"]
        assert node["boss_name"] == "Margit"

    def test_patch_strips_phase_suffix_from_boss_name(self, tmp_path):
        """Phase suffix in placement name is stripped for boss_name."""
        graph = {
            "nodes": {
                "fire_giant_arena": {
                    "type": "major_boss",
                    "display_name": "Fire Giant",
                    "boss_name": "Fire Giant",
                }
            }
        }
        graph_path = tmp_path / "graph.json"
        graph_path.write_text(json.dumps(graph))

        placements = {"1052520800": {"name": "Godskin Noble 2", "entity_id": 99}}

        dag = Dag(seed=1)
        cluster = make_cluster(
            "fire_giant_arena", cluster_type="major_boss", exit_fogs=[]
        )
        cluster.defeat_flag = 1_252_520_800
        dag.add_node(
            DagNode(
                id="n1",
                cluster=cluster,
                layer=0,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )

        patch_graph_boss_placements(graph_path, dag, placements)

        patched = json.loads(graph_path.read_text())
        node = patched["nodes"]["fire_giant_arena"]
        assert node["randomized_bosses"] == ["Godskin Noble 2"]
        assert node["boss_name"] == "Godskin Noble"


class TestPatchGraphEnemyAssignments:
    def test_patch_graph_enemy_assignments_writes_key(self, tmp_path):
        graph = tmp_path / "graph.json"
        graph.write_text(json.dumps({"version": "4.5", "nodes": {}}), encoding="utf-8")
        patch_graph_enemy_assignments(graph, {"30001800": "2049420200"})
        data = json.loads(graph.read_text(encoding="utf-8"))
        assert data["enemy_assignments"] == {"30001800": "2049420200"}

    def test_patch_graph_enemy_assignments_empty_is_noop(self, tmp_path):
        graph = tmp_path / "graph.json"
        original = json.dumps({"version": "4.5", "nodes": {}})
        graph.write_text(original, encoding="utf-8")
        patch_graph_enemy_assignments(graph, {})
        assert "enemy_assignments" not in json.loads(graph.read_text(encoding="utf-8"))


class TestPatchGraphBossNames:
    def test_patch_graph_boss_names_writes_key(self, tmp_path):
        graph = tmp_path / "graph.json"
        graph.write_text(json.dumps({"version": "4.10", "nodes": {}}), encoding="utf-8")
        names = {"30010800": {"name": "Aging Untouchable", "map": "m30_01_00_00"}}
        patch_graph_boss_names(graph, names)
        data = json.loads(graph.read_text(encoding="utf-8"))
        assert data["boss_names"] == names

    def test_patch_graph_boss_names_empty_is_noop(self, tmp_path):
        graph = tmp_path / "graph.json"
        graph.write_text(json.dumps({"version": "4.10", "nodes": {}}), encoding="utf-8")
        patch_graph_boss_names(graph, {})
        assert "boss_names" not in json.loads(graph.read_text(encoding="utf-8"))


class TestBuildBossNames:
    # Every assignment is exported: the randomizer rewrites the arena's
    # healthbar name only for sources whose own healthbar events it copies,
    # and the C# injector leaves an arena that already names its enemy alone.
    PLACEMENTS = {
        "30010800": {
            "name": "Aging Untouchable",
            "healthbar_name": "Aging Untouchable",
            "entity_id": 2049420200,
        },
        "30170800": {
            "name": "Hornsent",
            "healthbar_name": "Hornsent",
            "entity_id": 20010722,
        },
    }

    def test_exports_every_assignment_with_its_map(self):
        assignments = {"30010800": "2049420200", "30170800": "20010722"}
        assert build_boss_names(assignments, self.PLACEMENTS) == {
            "30010800": {"name": "Aging Untouchable", "map": "m30_01_00_00"},
            "30170800": {"name": "Hornsent", "map": "m30_17_00_00"},
        }

    def test_exports_the_healthbar_name_of_a_group_fight(self):
        # The healthbar shows the placed entity, not the duo it leads: the
        # injector must not repoint the Crucible Knight's bar to the fight name.
        placements = {
            "30010800": {
                "name": "Crucible Misbegotten Duo",
                "healthbar_name": "Crucible Knight",
                "entity_id": 1051360800,
            }
        }
        result = build_boss_names({"30010800": "1051360800"}, placements)
        assert result["30010800"]["name"] == "Crucible Knight"

    def test_skips_arena_whose_id_encodes_no_map(self):
        placements = {"4000358": self.PLACEMENTS["30010800"]}
        assert build_boss_names({"4000358": "2049420200"}, placements) == {}

    def test_skips_assignment_without_a_placement(self):
        assert build_boss_names({"30010800": "2049420200"}, {}) == {}

    def test_keeps_a_parenthetical_suffix_for_the_injector_to_judge(self):
        # "Mad Pumpkin Head (Hammer)" is a vanilla name, "Divine Bird Warrior
        # (Frost)" a boss_arena_tags disambiguation: only the injector, which
        # holds the vanilla name index, can tell them apart.
        placements = {
            "31180800": {
                "name": "Divine Bird Warrior (Frost)",
                "healthbar_name": "Divine Bird Warrior (Frost)",
                "entity_id": 20010453,
            }
        }
        result = build_boss_names({"31180800": "20010453"}, placements)
        assert result["31180800"]["name"] == "Divine Bird Warrior (Frost)"


class TestEventMapForEntity:
    # Vanilla entity ids encode the map whose EMEVD runs the boss events:
    # legacy/minor dungeons (8 digits) and overworld tiles (10 digits, the
    # small _00 tile even when the MSB part sits in a _02 large tile).
    @pytest.mark.parametrize(
        ("entity_id", "expected"),
        [
            (30010800, "m30_01_00_00"),
            (12020850, "m12_02_00_00"),
            (1052380800, "m60_52_38_00"),
            (1248550800, "m60_48_55_00"),
            (2048440800, "m61_48_44_00"),
            (4000358, None),
        ],
    )
    def test_derives_map_from_entity_id(self, entity_id, expected):
        assert event_map_for_entity(entity_id) == expected


class TestParseBossPhases:
    def test_builds_reverse_next_phase_mapping(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Enemies:\n"
            "- ID: 1052520801\n"
            "  NextPhase: 1052520800\n"
            "- ID: 1052520800\n"
            "  DefeatFlag: 1252520800\n"
        )
        result = parse_boss_phases(enemy_txt)

        assert result == {1052520800: 1052520801}

    def test_missing_file_returns_empty(self, tmp_path):
        result = parse_boss_phases(tmp_path / "nonexistent.txt")

        assert result == {}

    def test_ignores_non_enemy_sections(self, tmp_path):
        """Classes/Categories blocks use different leading keys (- Class:,
        - Name:), so the scanner must not pick up their entries even if a
        stray NextPhase-looking line followed."""
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Classes:\n"
            "- Class: Basic\n"
            "  Parent: None\n"
            "Categories:\n"
            "- Name: AllEnemies\n"
            "  Parent: Basic\n"
            "Enemies:\n"
            "- ID: 42\n"
            "  NextPhase: 41\n"
        )
        assert parse_boss_phases(enemy_txt) == {41: 42}

    def test_handles_entries_without_next_phase(self, tmp_path):
        """Most entries have no NextPhase; they must not appear in the output."""
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Enemies:\n"
            "- ID: 100\n"
            "  Name: foo\n"
            "- ID: 200\n"
            "  NextPhase: 199\n"
            "- ID: 300\n"
            "  Name: bar\n"
        )
        assert parse_boss_phases(enemy_txt) == {199: 200}


class TestParseBossExtraNames:
    def test_parse_boss_extra_names_reads_extraname(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "- ID: 10000800\n"
            "  Map: m10_00_00_00\n"
            "  Name: c0000_9000\n"
            "  ExtraName: Godrick the Grafted\n"
            "  Class: Boss\n"
            "- ID: 11000800\n"
            "  Map: m11_00_00_00\n"
            "  Name: c0000_9001\n"
            "  Class: Boss\n",
            encoding="utf-8",
        )

        result = parse_boss_extra_names(enemy_txt)
        assert result == {10000800: "Godrick the Grafted"}

    def test_parse_boss_extra_names_missing_file_returns_empty(self, tmp_path):
        assert parse_boss_extra_names(tmp_path / "nope.txt") == {}


class TestParseBossKeyNames:
    def test_parse_boss_key_names_reads_important_names_key(self, tmp_path):
        # The new enemy.txt nests the canonical display name under
        # Important: Names: Key (6-space indent), alongside the legacy ExtraName.
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "- ID: 10000800\n"
            "  Class: Boss\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Godrick the Grafted\n"
            "      ProperName: Godrick\n"
            "  ExtraName: Godrick the Grafted Boss\n"
            "- ID: 11000800\n"
            "  Class: Boss\n",
            encoding="utf-8",
        )

        result = parse_boss_key_names(enemy_txt)
        assert result == {10000800: "Godrick the Grafted"}

    def test_parse_boss_key_names_first_key_wins(self, tmp_path):
        # First Key per entity wins (guard against a second nested Key block).
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "- ID: 10000800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: First Name\n"
            "  Other:\n"
            "    Names:\n"
            "      Key: Second Name\n",
            encoding="utf-8",
        )
        assert parse_boss_key_names(enemy_txt) == {10000800: "First Name"}

    def test_parse_boss_key_names_missing_file_returns_empty(self, tmp_path):
        assert parse_boss_key_names(tmp_path / "nope.txt") == {}


class TestAppendBossPlacementsToSpoiler:
    def test_appends_section_to_existing_spoiler(self, tmp_path):
        """Boss placements section is appended to an existing spoiler file."""
        spoiler = tmp_path / "spoiler.txt"
        spoiler.write_text("EXISTING SPOILER CONTENT\n")

        placements = {
            "14000850": {"name": "Rennala", "entity_id": 14000800},
        }

        append_boss_placements_to_spoiler(spoiler, placements)

        content = spoiler.read_text()
        assert "EXISTING SPOILER CONTENT" in content
        assert "BOSS PLACEMENTS (randomized)" in content
        assert "Arena #14000850 -> Rennala (#14000800)" in content

    def test_empty_placements_does_nothing(self, tmp_path):
        """Empty placements dict does not modify the spoiler file."""
        spoiler = tmp_path / "spoiler.txt"
        spoiler.write_text("ORIGINAL\n")

        append_boss_placements_to_spoiler(spoiler, {})

        assert spoiler.read_text() == "ORIGINAL\n"

    def test_missing_spoiler_file_does_nothing(self, tmp_path):
        """Does not crash when spoiler file does not exist."""
        spoiler = tmp_path / "nonexistent.txt"

        append_boss_placements_to_spoiler(
            spoiler, {"1": {"name": "Boss", "entity_id": 2}}
        )

        assert not spoiler.exists()

    def test_entries_sorted_by_target_id(self, tmp_path):
        """Boss placement entries are sorted by target entity ID."""
        spoiler = tmp_path / "spoiler.txt"
        spoiler.write_text("HEADER\n")

        placements = {
            "30000800": {"name": "Boss C", "entity_id": 3},
            "14000800": {"name": "Boss A", "entity_id": 1},
            "20000800": {"name": "Boss B", "entity_id": 2},
        }

        append_boss_placements_to_spoiler(spoiler, placements)

        content = spoiler.read_text()
        pos_a = content.index("Boss A")
        pos_b = content.index("Boss B")
        pos_c = content.index("Boss C")
        assert pos_a < pos_b < pos_c


# =============================================================================
# Death flags tests
# =============================================================================


def test_death_flags_present_when_enabled():
    """death_flags maps each non-start cluster to 3 flags."""
    result = _make_result(death_markers=True)
    assert "death_flags" in result
    death_flags = result["death_flags"]
    # Should have entries for all clusters except start
    node_ids = set(result["nodes"].keys())
    start_ids = {nid for nid, n in result["nodes"].items() if n["type"] == "start"}
    expected_ids = node_ids - start_ids
    assert set(death_flags.keys()) == expected_ids
    for _cluster_id, flags in death_flags.items():
        assert len(flags) == 3
        assert all(isinstance(f, int) for f in flags)
        assert all(f >= 1050292000 for f in flags)


def test_death_flags_empty_when_disabled():
    """death_flags is empty dict when death_markers=False."""
    result = _make_result(death_markers=False)
    assert result["death_flags"] == {}


def test_death_flags_are_unique():
    """All death flag IDs are unique and don't overlap with connection flags."""
    result = _make_result(death_markers=True)
    connection_flags = {c["flag_id"] for c in result["connections"]}
    death_flag_ids = set()
    for flags in result["death_flags"].values():
        for f in flags:
            assert f not in connection_flags, f"death flag {f} overlaps connection flag"
            assert f not in death_flag_ids, f"duplicate death flag {f}"
            death_flag_ids.add(f)


def test_death_flags_after_finish_event():
    """Death flags are allocated after finish_event."""
    result = _make_result(death_markers=True)
    if result["death_flags"]:
        min_death_flag = min(
            f for flags in result["death_flags"].values() for f in flags
        )
        assert min_death_flag > result["finish_event"]


class TestWeaponUpgrade:
    """Tests for weapon_upgrade in dag_to_dict output."""

    def test_weapon_upgrade_included(self):
        """weapon_upgrade should appear in graph.json output."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions(weapon_upgrade=8))
        assert result["weapon_upgrade"] == 8

    def test_weapon_upgrade_defaults_to_zero(self):
        """weapon_upgrade defaults to 0 when not provided."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["weapon_upgrade"] == 0


class TestPhantomSkins:
    """Tests for phantom skins catalog loading and graph.json embedding."""

    def test_load_catalog_returns_name_to_id_mapping(self, tmp_path: Path):
        catalog = tmp_path / "phantom_skins.toml"
        catalog.write_text(
            """
            [[skins]]
            id = 1450700
            name = "gold-aura"
            display_name = "Golden Phantom"
            edge_color = [255, 215, 0]
            edge_power = 0.5
            glow_scale = 0.0
            alpha = 1.0

            [[skins]]
            id = 1450701
            name = "cyan-aura"
            display_name = "Cyan Phantom"
            edge_color = [0, 220, 255]
            edge_power = 0.5
            glow_scale = 0.0
            alpha = 1.0
            """,
            encoding="utf-8",
        )
        mapping = load_phantom_skins_catalog(catalog)
        assert mapping == {"gold-aura": 1450700, "cyan-aura": 1450701}

    def test_load_catalog_returns_empty_when_file_missing(self, tmp_path: Path):
        mapping = load_phantom_skins_catalog(tmp_path / "absent.toml")
        assert mapping == {}

    def test_load_catalog_rejects_duplicate_names(self, tmp_path: Path):
        catalog = tmp_path / "phantom_skins.toml"
        catalog.write_text(
            """
            [[skins]]
            id = 1450700
            name = "dup"
            display_name = "A"
            edge_color = [1, 2, 3]
            edge_power = 0.5
            glow_scale = 0.0
            alpha = 1.0

            [[skins]]
            id = 1450701
            name = "dup"
            display_name = "B"
            edge_color = [1, 2, 3]
            edge_power = 0.5
            glow_scale = 0.0
            alpha = 1.0
            """,
            encoding="utf-8",
        )
        try:
            load_phantom_skins_catalog(catalog)
        except ValueError as exc:
            assert "duplicate name 'dup'" in str(exc)
        else:
            raise AssertionError("expected ValueError")

    def test_dag_to_dict_includes_phantom_skins_structured(self):
        """phantom_skins is wrapped in a per-skin object for forward-compat."""
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(
            dag,
            clusters,
            GraphExportOptions(
                phantom_skins={"gold-aura": 1450700, "cyan-aura": 1450701}
            ),
        )
        assert result["phantom_skins"] == {
            "gold-aura": {"speffects": [1450700]},
            "cyan-aura": {"speffects": [1450701]},
        }

    def test_dag_to_dict_phantom_skins_defaults_to_empty(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["phantom_skins"] == {}

    def test_version_bumped_to_4_6(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["version"] == GRAPH_JSON_VERSION


class TestDagToDictPlugins:
    def test_plugins_passthrough_and_version(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(
            dag,
            clusters,
            GraphExportOptions(plugins={"summer": {"enabled": True, "intensity": 3}}),
        )
        assert result["version"] == GRAPH_JSON_VERSION
        assert result["plugins"] == {"summer": {"enabled": True, "intensity": 3}}

    def test_plugins_default_empty(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters)
        assert result["plugins"] == {}


class TestDagToDictRelay:
    def _export(self, plugins):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        return dag_to_dict(dag, clusters, GraphExportOptions(plugins=plugins))

    def test_relay_block_written_when_plugin_enabled(self):
        result = self._export({"relay": {"enabled": True}})
        assert result["relay"] == {
            "lock_flag": 1050290500,
            "chapel_warp_flag": 1050290501,
            "travel_lock_flag": 1050290503,
            "roundtable_warp_flag": 1050290504,
            "warp_flag_base": 1050290510,
            "zone_flag_base": 1050294000,
            "warp_flag_count": 490,
            "token_flag_base": 1050297900,
            "token_bits": 24,
        }
        validate_graph_dict(result)

    @pytest.mark.parametrize("plugins", [{}, {"relay": {"enabled": False}}])
    def test_relay_block_absent_when_plugin_off(self, plugins):
        assert "relay" not in self._export(plugins)


SHIPPED_WINTER_GIFTS = (
    Path(__file__).parent.parent / "data" / "plugins" / "winter_gifts.toml"
)


class TestDagToDictWinterGifts:
    def _clusters(self, dag):
        return ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )

    def _export(self, options):
        dag = make_test_dag()
        return dag_to_dict(dag, self._clusters(dag), options)

    def test_block_written_when_catalog_given(self):
        cat = load_winter_gifts_catalog(SHIPPED_WINTER_GIFTS)
        result = self._export(GraphExportOptions(winter_gifts=cat))
        assert result["version"] == "4.19"
        assert set(result["winter_gifts"]) == {
            str(c["flag_id"]) for c in result["connections"]
        }
        assert set(result["winter_gifts"].values()) <= {g.key for g in cat.gifts}
        validate_graph_dict(result)

    def test_block_absent_without_catalog(self):
        assert "winter_gifts" not in self._export(GraphExportOptions())

    def test_gifts_behind_the_start_node_are_bonuses(self):
        cat = load_winter_gifts_catalog(SHIPPED_WINTER_GIFTS)
        kind = {g.key: g.kind for g in cat.gifts}
        dag = make_test_dag()
        # Two start zones, as the real start (the Chapel and the merged
        # Roundtable Hold): the edge to b leaves from the second one.
        dag.nodes["start"].cluster.zones.append("z_round")
        to_b = next(e for e in dag.edges if e.target_id == "b")
        to_b.exit_fog = FogRef(to_b.exit_fog.fog_id, "z_round")
        for seed in range(20):
            dag.seed = seed
            result = dag_to_dict(
                dag, self._clusters(dag), GraphExportOptions(winter_gifts=cat)
            )
            first = [
                c
                for c in result["connections"]
                if c["exit_area"] in ("z_start", "z_round")
            ]
            assert {c["exit_area"] for c in first} == {"z_start", "z_round"}
            assert {kind[result["winter_gifts"][str(c["flag_id"])]] for c in first} == {
                "bonus"
            }

    def test_gifts_into_the_end_node_are_combat_bonuses(self):
        # The real end node is a major_boss cluster: its effective type makes
        # it the final boss. Gold Coins also stay out of the dungeons a and b,
        # even as the start's forced bonus.
        cat = load_winter_gifts_catalog(SHIPPED_WINTER_GIFTS)
        kind = {g.key: g.kind for g in cat.gifts}
        dag = make_test_dag()
        dag.nodes["end"].cluster.type = "major_boss"
        drawn_end, drawn_dungeons = set(), set()
        for seed in range(30):
            dag.seed = seed
            result = dag_to_dict(
                dag, self._clusters(dag), GraphExportOptions(winter_gifts=cat)
            )
            for c in result["connections"]:
                key = result["winter_gifts"][str(c["flag_id"])]
                if c["entrance_area"] == "z_end":
                    drawn_end.add(key)
                else:
                    drawn_dungeons.add(key)
        assert drawn_end and {kind[k] for k in drawn_end} == {"bonus"}
        assert drawn_end.isdisjoint({"candy_cane", "gold_coins"})
        assert drawn_dungeons and "gold_coins" not in drawn_dungeons

    def test_export_json_returns_the_dict(self, tmp_path):
        dag = make_test_dag()
        data = export_json(dag, self._clusters(dag), tmp_path / "g.json")
        assert data == json.loads((tmp_path / "g.json").read_text())


class TestDagToDictRaceItems:
    def _clusters(self, dag):
        return ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )

    def test_dag_to_dict_writes_race_items_when_given(self):
        dag = make_test_dag()
        catalog = {
            "goods": {
                "race_item": {
                    "goods_id": 1450801,
                    "use_flag": 1050290101,
                    "remove_flag": 1050290201,
                    "icon": "item_box",
                    "icon_id": 60396,
                }
            },
            "items": {
                "hammer": {
                    "name": "Hammer",
                    "icon": "hammer",
                    "icon_id": 60390,
                    "goods": "race_item",
                    "effect_speffect": 1450827,
                    "duration_ms": 15000,
                }
            },
        }
        result = dag_to_dict(
            dag, self._clusters(dag), GraphExportOptions(race_items=catalog)
        )
        assert result["race_items"] == catalog
        assert result["version"] == "4.19"
        validate_graph_dict(result)

    def test_dag_to_dict_omits_race_items_when_disabled(self):
        dag = make_test_dag()
        result = dag_to_dict(dag, self._clusters(dag), GraphExportOptions())
        assert "race_items" not in result
        validate_graph_dict(result)


class TestDagToDictTarnishedFields:
    """Tests for the optional class_loadout / torrent_skins graph.json keys."""

    def test_dag_to_dict_class_loadout_and_torrent_skins(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        export = GraphExportOptions(
            class_loadout={
                "weapons": [{"id": 3560000, "name": "Leontiel's Greatsword"}],
                "shields": [{"id": 31540000, "name": "Silver Grooved Shield"}],
                "armor_sets": [[5350000, 5350100, 5350200, 5350300]],
            },
            torrent_skins={"unlock": True, "default_flag": 6702},
        )
        result = dag_to_dict(dag, clusters, export)
        assert result["class_loadout"]["weapons"][0]["id"] == 3560000
        assert result["class_loadout"]["shields"][0]["id"] == 31540000
        assert result["torrent_skins"] == {"unlock": True, "default_flag": 6702}
        assert result["version"] == GRAPH_JSON_VERSION

    def test_dag_to_dict_omits_absent_tarnished_fields(self):
        dag = make_test_dag()
        clusters = ClusterPool(
            clusters=[node.cluster for node in dag.nodes.values()],
            zone_maps={},
            zone_names={},
        )
        result = dag_to_dict(dag, clusters, GraphExportOptions())
        assert "class_loadout" not in result
        assert "torrent_skins" not in result


def test_resolve_boss_name_prefers_key_name():
    # Names.Key wins over the legacy ExtraName (here fixing the Goldfrey typo).
    assert resolve_boss_name(
        100,
        {100: "Godfrey, First Elden Lord"},
        {100: "Goldfrey, First Elden Lord"},
        {100: "BAR name"},
    ) == ("Godfrey, First Elden Lord")


def test_resolve_boss_name_prefers_extra_name_when_no_key():
    assert resolve_boss_name(
        100, {}, {100: "Margit, the Fell Omen"}, {100: "BAR name"}
    ) == ("Margit, the Fell Omen")


def test_resolve_boss_name_falls_back_to_tag_name():
    assert resolve_boss_name(100, {}, {}, {100: "Crucible Knight"}) == "Crucible Knight"


def test_resolve_boss_name_falls_back_to_id_string():
    assert resolve_boss_name(100, {}, {}, {}) == "100"


def test_build_boss_placements_maps_assignment_to_names():
    enemy_assignments = {"10000800": "14000800", "10000850": "999"}
    names = {14000800: "Rennala", 999: "Guardian Golem"}
    result = build_boss_placements(enemy_assignments, lambda eid: names[eid])

    assert result == {
        "10000800": {
            "name": "Rennala",
            "healthbar_name": "Rennala",
            "entity_id": 14000800,
        },
        "10000850": {
            "name": "Guardian Golem",
            "healthbar_name": "Guardian Golem",
            "entity_id": 999,
        },
    }


def test_build_boss_placements_names_a_group_fight_after_the_fight():
    # A source fought alongside a named helper takes its fight name; its
    # healthbar keeps the entity's own name.
    enemy_assignments = {"30010800": "1051360800", "30020800": "999"}
    names = {1051360800: "Crucible Knight", 999: "Guardian Golem"}
    group_names = {1051360800: "Crucible Misbegotten Duo"}
    result = build_boss_placements(
        enemy_assignments, lambda eid: names[eid], group_names
    )

    assert result["30010800"]["name"] == "Crucible Misbegotten Duo"
    assert result["30010800"]["healthbar_name"] == "Crucible Knight"
    assert result["30020800"]["name"] == "Guardian Golem"


def test_python_population_end_to_end(tmp_path):
    """enemy_assignments + enemy.txt + tags -> randomized_bosses/boss_name."""
    enemy_txt = tmp_path / "enemy.txt"
    enemy_txt.write_text(
        "- ID: 14000800\n  ExtraName: Rennala, Queen of the Full Moon\n"
        "- ID: 1052520801\n  ExtraName: Godskin Noble\n",
        encoding="utf-8",
    )
    # Phase-2 source 1052520800 has no Key/ExtraName -> tag fallback.
    key_names = parse_boss_key_names(enemy_txt)
    extra_names = parse_boss_extra_names(enemy_txt)
    tag_names = {1052520800: "Margit (tag)"}

    # Arena leader entity_id 1052520800 (defeat_flag 1252520800) + phase-1 slot.
    # _build_enemy_assignments keys by entity_id (resolve_entity_id(defeat_flag)).
    enemy_assignments = {"1052520800": "1052520800", "1052520801": "1052520801"}
    phase_mapping = {1052520800: 1052520801}

    placements = build_boss_placements(
        enemy_assignments,
        lambda eid: resolve_boss_name(eid, key_names, extra_names, tag_names),
    )

    graph = {"nodes": {"arena": {"type": "major_boss", "boss_name": "Fire Giant"}}}
    graph_path = tmp_path / "graph.json"
    graph_path.write_text(json.dumps(graph))

    dag = Dag(seed=1)
    cluster = make_cluster("arena", cluster_type="major_boss", exit_fogs=[])
    cluster.defeat_flag = 1_252_520_800
    dag.add_node(
        DagNode(id="n1", cluster=cluster, layer=0, tier=1, entry_fogs=[], exit_fogs=[])
    )

    patch_graph_boss_placements(graph_path, dag, placements, phase_mapping)

    node = json.loads(graph_path.read_text())["nodes"]["arena"]
    assert node["randomized_bosses"] == ["Godskin Noble", "Margit (tag)"]
    assert node["boss_name"] == "Margit (tag)"


# =============================================================================
# validate_graph_dict (graph.json contract guard)
# =============================================================================


class TestValidateGraphDict:
    """Tests for the graph.json schema validation at export time."""

    def _valid_graph(self) -> dict:
        return _make_result()

    def test_exported_dict_is_valid(self):
        validate_graph_dict(self._valid_graph())  # must not raise

    def test_missing_key_raises(self):
        graph = self._valid_graph()
        del graph["event_map"]
        with pytest.raises(ValueError, match="missing key: event_map"):
            validate_graph_dict(graph)

    def test_wrong_type_raises(self):
        graph = self._valid_graph()
        graph["starting_runes"] = "50000"
        with pytest.raises(ValueError, match="starting_runes"):
            validate_graph_dict(graph)

    def test_bool_where_int_expected_raises(self):
        graph = self._valid_graph()
        graph["finish_event"] = True
        with pytest.raises(ValueError, match="finish_event"):
            validate_graph_dict(graph)

    def test_version_mismatch_raises(self):
        graph = self._valid_graph()
        graph["version"] = "3.9"
        with pytest.raises(ValueError, match="version mismatch"):
            validate_graph_dict(graph)

    def test_connection_missing_flag_id_raises(self):
        graph = self._valid_graph()
        assert graph["connections"], "fixture must produce connections"
        del graph["connections"][0]["flag_id"]
        with pytest.raises(ValueError, match=r"connections\[0\]: missing key flag_id"):
            validate_graph_dict(graph)

    def test_optional_tarnished_keys_absent_is_valid(self):
        graph = self._valid_graph()
        assert "class_loadout" not in graph
        assert "torrent_skins" not in graph
        validate_graph_dict(graph)  # must not raise

    def test_optional_tarnished_keys_present_with_correct_type_is_valid(self):
        graph = self._valid_graph()
        graph["class_loadout"] = {"weapons": [], "shields": [], "armor_sets": []}
        graph["torrent_skins"] = {"unlock": True}
        validate_graph_dict(graph)  # must not raise

    def test_class_loadout_wrong_type_raises(self):
        graph = self._valid_graph()
        graph["class_loadout"] = "not-a-dict"
        with pytest.raises(ValueError, match="class_loadout"):
            validate_graph_dict(graph)

    def test_torrent_skins_wrong_type_raises(self):
        graph = self._valid_graph()
        graph["torrent_skins"] = ["not", "a", "dict"]
        with pytest.raises(ValueError, match="torrent_skins"):
            validate_graph_dict(graph)


class TestParseHelperModels:
    def test_groups_helper_models_by_owner(self, tmp_path):
        # Commander O'Neil's soldiers: two c3000 entries and one c3020 all
        # OwnedBy 1049380800. A Basic entry with OwnedBy and a Helper without
        # one are not helpers the randomizer clones. Prefixed part names
        # (m60_48_55_00-c3160_9000) yield the bare model.
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "- ID: 2820955\n"
            "  Map: m60_49_38_00\n"
            "  Name: c3000_9008\n"
            "  Class: Helper\n"
            "  OwnedBy: 1049380800\n"
            "- ID: 2820956\n"
            "  Name: c3000_9009\n"
            "  Class: Helper\n"
            "  OwnedBy: 1049380800\n"
            "- ID: 2820960\n"
            "  Name: c3020_9004\n"
            "  Class: Helper\n"
            "  OwnedBy: 1049380800\n"
            "- ID: 1049380810\n"
            "  Name: c4300_9000\n"
            "  Class: Basic\n"
            "  OwnedBy: 1049380800\n"
            "- ID: 12030814\n"
            "  Name: c0000_9010\n"
            "  Class: Helper\n"
            "- ID: 1248550810\n"
            "  Name: m60_48_55_00-c3160_9000\n"
            "  Class: Helper\n"
            "  OwnedBy: 1248550800\n",
            encoding="utf-8",
        )
        assert parse_helper_models(enemy_txt) == {
            1049380800: ["c3000", "c3020"],
            1248550800: ["c3160"],
        }

    def test_missing_file_returns_empty(self, tmp_path):
        assert parse_helper_models(tmp_path / "nope.txt") == {}


class TestParseNamedHelperOwners:
    def test_keeps_owners_of_a_named_helper_only(self, tmp_path):
        # The Crucible Knight fights alongside a named Misbegotten Warrior
        # (a duo); Night's Cavalry's horse has no name, nor do the spirits a
        # snail summons. A named Basic entry with OwnedBy is no helper.
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "- ID: 1051360800\n"
            "  Class: MinorBoss\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Crucible Knight\n"
            "- ID: 1051360801\n"
            "  Class: Helper\n"
            "  OwnedBy: 1051360800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Misbegotten Warrior\n"
            "- ID: 1043370341\n"
            "  Class: Helper\n"
            "  OwnedBy: 1043370340\n"
            "- ID: 30030801\n"
            "  Class: Helper\n"
            "  OwnedBy: 30030800\n"
            "  Tags: multi\n"
            "- ID: 1049380810\n"
            "  Class: Basic\n"
            "  OwnedBy: 1049380800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Soldier\n",
            encoding="utf-8",
        )
        assert parse_named_helper_owners(enemy_txt) == {1051360800}

    def test_missing_file_returns_empty(self, tmp_path):
        assert parse_named_helper_owners(tmp_path / "nope.txt") == set()


class TestBuildHelperModels:
    def test_keeps_only_arenas_whose_source_has_helpers(self):
        assignments = {"40010800": "1049380800", "30050850": "16000860"}
        by_owner = {1049380800: ["c3000", "c3020"]}
        assert build_helper_models(assignments, by_owner) == {
            "40010800": ["c3000", "c3020"]
        }


class TestPatchGraphHelperModels:
    def test_writes_key(self, tmp_path):
        graph = tmp_path / "graph.json"
        graph.write_text(json.dumps({"version": "4.10", "nodes": {}}), encoding="utf-8")
        patch_graph_helper_models(graph, {"40010800": ["c3000"]})
        data = json.loads(graph.read_text(encoding="utf-8"))
        assert data["helper_models"] == {"40010800": ["c3000"]}
