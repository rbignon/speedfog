import json
from pathlib import Path

import pytest

from speedfog.relay_loot import (
    RelayLootError,
    patch_graph_relay_loot,
    remove_relay_loot,
)

LOOT = {
    "11050850": {
        "runes": 13000,
        "rune_speffect": 755891000,
        "received_flag": 1050297000,
        "pickup_flags": [510060],
        "items": [{"id": 536874924, "qty": 1}],
    }
}

# One boss whose loot is shared (11050850), the final boss by type and by
# finish_boss_defeat_flag, and a node without a boss.
GRAPH = {
    "version": "4.16",
    "finish_boss_defeat_flag": 20010800,
    "nodes": {
        "leyndell2_sanctuary_1ffc": {"type": "major_boss", "defeat_flag": 11050850},
        "enirilim_radahn_e1df": {"type": "final_boss", "defeat_flag": 20010800},
        "stormveil": {"type": "legacy_dungeon"},
    },
    "relay": {"lock_flag": 1},
}


def _write(tmp_path, graph_data, loot_data):
    graph = tmp_path / "graph.json"
    loot = tmp_path / "relay_loot.json"
    graph.write_text(json.dumps(graph_data))
    if loot_data is not None:
        loot.write_text(json.dumps(loot_data))
    return graph, loot


def _entry(i: int) -> dict:
    return {**LOOT["11050850"], "received_flag": 1050297000 + i}


def test_patch_merges_the_loot_and_removes_the_side_file(tmp_path):
    graph, loot = _write(tmp_path, GRAPH, LOOT)
    assert patch_graph_relay_loot(graph, loot) == 1
    assert json.loads(graph.read_text())["relay"]["loot"] == LOOT
    assert not loot.exists()


def test_patch_carries_the_gem_key_as_it_is_and_adds_none(tmp_path):
    loot = {
        "11050850": {
            **LOOT["11050850"],
            "items": [
                {"id": 4070000, "qty": 1, "gem": 10300},
                {"id": 9000000, "qty": 2},
                {"id": 0x80000000 | 10000, "qty": 1},
            ],
        }
    }
    graph, loot_path = _write(tmp_path, GRAPH, loot)
    patch_graph_relay_loot(graph, loot_path)
    items = json.loads(graph.read_text())["relay"]["loot"]["11050850"]["items"]
    assert items == loot["11050850"]["items"]
    assert [("gem" in i) for i in items] == [True, False, False]


def test_patch_without_the_side_file_fails(tmp_path):
    graph, loot = _write(tmp_path, GRAPH, None)
    with pytest.raises(RelayLootError, match="relay_loot.json"):
        patch_graph_relay_loot(graph, loot)


def test_patch_refuses_a_received_flag_outside_the_range(tmp_path):
    bad = {"11050850": {**LOOT["11050850"], "received_flag": 1050290500}}
    graph, loot = _write(tmp_path, GRAPH, bad)
    with pytest.raises(RelayLootError, match="received_flag"):
        patch_graph_relay_loot(graph, loot)


def test_patch_on_a_graph_without_a_relay_block_fails(tmp_path):
    graph, loot = _write(
        tmp_path, {k: v for k, v in GRAPH.items() if k != "relay"}, LOOT
    )
    with pytest.raises(RelayLootError, match="relay"):
        patch_graph_relay_loot(graph, loot)


@pytest.mark.parametrize("content", [None, "{ not json", b"\xff\xfe"])
def test_patch_on_an_unreadable_graph_fails_naming_it(tmp_path, content):
    graph, loot = _write(tmp_path, GRAPH, LOOT)
    if content is None:
        graph.unlink()
    elif isinstance(content, bytes):
        graph.write_bytes(content)
    else:
        graph.write_text(content)
    with pytest.raises(RelayLootError, match="graph.json"):
        patch_graph_relay_loot(graph, loot)
    assert loot.exists()


def test_patch_refuses_a_loot_missing_a_boss_of_the_graph(tmp_path):
    graph_data = json.loads(json.dumps(GRAPH))
    graph_data["nodes"]["stormveil_godrick_3e1a"] = {
        "type": "major_boss",
        "defeat_flag": 10000800,
    }
    graph, loot = _write(tmp_path, graph_data, LOOT)
    with pytest.raises(RelayLootError, match="missing \\[10000800\\]"):
        patch_graph_relay_loot(graph, loot)
    assert "loot" not in json.loads(graph.read_text())["relay"]
    assert loot.exists()


@pytest.mark.parametrize("extra", ["20010800", "10000800"])
def test_patch_refuses_a_loot_entry_for_no_boss_of_the_graph(tmp_path, extra):
    # The final boss's flag, then a flag no node carries.
    graph, loot = _write(tmp_path, GRAPH, {**LOOT, extra: _entry(1)})
    with pytest.raises(RelayLootError, match=f"in excess \\[{extra}\\]"):
        patch_graph_relay_loot(graph, loot)


def _graph_with_a_shared_flag() -> dict:
    graph_data = json.loads(json.dumps(GRAPH))
    for node in ("shadowkeep_boss_77e7", "shadowkeep_boss_copy"):
        graph_data["nodes"][node] = {"type": "boss_arena", "defeat_flag": 21000850}
    return graph_data


def test_patch_expects_no_entry_for_a_flag_two_nodes_carry(tmp_path):
    # The racing server cannot tell which arena was cleared: it never counts
    # that flag as a boss kill, so the loot has no entry for it.
    graph, loot = _write(tmp_path, _graph_with_a_shared_flag(), LOOT)
    assert patch_graph_relay_loot(graph, loot) == 1


def test_patch_refuses_an_entry_for_a_flag_two_nodes_carry(tmp_path):
    graph, loot = _write(
        tmp_path, _graph_with_a_shared_flag(), {**LOOT, "21000850": _entry(1)}
    )
    with pytest.raises(RelayLootError, match="in excess \\[21000850\\]"):
        patch_graph_relay_loot(graph, loot)


def test_remove_deletes_the_side_file_and_accepts_its_absence(tmp_path):
    loot = tmp_path / "relay_loot.json"
    loot.write_text("{}")
    remove_relay_loot(loot)
    assert not loot.exists()
    remove_relay_loot(loot)


def test_remove_reports_a_side_file_it_cannot_delete(tmp_path, monkeypatch):
    loot = tmp_path / "relay_loot.json"
    loot.write_text("{}")

    def refuse(self, missing_ok=False):
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "unlink", refuse)
    with pytest.raises(RelayLootError, match="relay_loot.json"):
        remove_relay_loot(loot)
