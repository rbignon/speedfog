import json

import pytest

from speedfog.relay_loot import RelayLootError, patch_graph_relay_loot

LOOT = {
    "11050850": {
        "runes": 13000,
        "rune_speffect": 755891000,
        "received_flag": 1050297000,
        "pickup_flags": [510060],
        "items": [{"id": 536874924, "qty": 1}],
    }
}


def _write(tmp_path, graph_data, loot_data):
    graph = tmp_path / "graph.json"
    loot = tmp_path / "relay_loot.json"
    graph.write_text(json.dumps(graph_data))
    if loot_data is not None:
        loot.write_text(json.dumps(loot_data))
    return graph, loot


def test_patch_merges_the_loot_and_removes_the_side_file(tmp_path):
    graph, loot = _write(tmp_path, {"version": "4.16", "relay": {"lock_flag": 1}}, LOOT)
    assert patch_graph_relay_loot(graph, loot) == 1
    assert json.loads(graph.read_text())["relay"]["loot"] == LOOT
    assert not loot.exists()


def test_patch_without_the_side_file_fails(tmp_path):
    graph, loot = _write(tmp_path, {"version": "4.16", "relay": {"lock_flag": 1}}, None)
    with pytest.raises(RelayLootError, match="relay_loot.json"):
        patch_graph_relay_loot(graph, loot)


def test_patch_refuses_a_received_flag_outside_the_range(tmp_path):
    bad = {"11050850": {**LOOT["11050850"], "received_flag": 1050290500}}
    graph, loot = _write(tmp_path, {"version": "4.16", "relay": {"lock_flag": 1}}, bad)
    with pytest.raises(RelayLootError, match="received_flag"):
        patch_graph_relay_loot(graph, loot)


def test_patch_on_a_graph_without_a_relay_block_fails(tmp_path):
    graph, loot = _write(tmp_path, {"version": "4.16"}, LOOT)
    with pytest.raises(RelayLootError, match="relay"):
        patch_graph_relay_loot(graph, loot)
