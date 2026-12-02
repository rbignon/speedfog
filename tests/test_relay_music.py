import json

import pytest

from speedfog.relay_music import (
    RelayMusicError,
    patch_graph_relay_music,
    remove_relay_music,
)

MUSIC = {
    "heat_flags": [1050292900, 1050292901],
    "bosses": {
        "10000800": {"flag": 1050292000, "heat_up_flags": [10002802]},
        "20010800": {"flag": 1050292001, "heat_up_flags": []},
    },
}

# A boss, the final boss (which has music too) and a node without a boss.
GRAPH = {
    "version": "4.20",
    "finish_boss_defeat_flag": 20010800,
    "nodes": {
        "stormveil_godrick_3e1a": {"type": "major_boss", "defeat_flag": 10000800},
        "enirilim_radahn_e1df": {"type": "final_boss", "defeat_flag": 20010800},
        "stormveil": {"type": "legacy_dungeon"},
    },
    "relay": {"lock_flag": 1},
}


def _write(tmp_path, graph_data, music_data):
    graph = tmp_path / "graph.json"
    music = tmp_path / "relay_music.json"
    graph.write_text(json.dumps(graph_data))
    if music_data is not None:
        music.write_text(json.dumps(music_data))
    return graph, music


def _with_boss(key: str, boss: dict) -> dict:
    return {**MUSIC, "bosses": {**MUSIC["bosses"], key: boss}}


def test_patch_merges_the_music_and_removes_the_side_file(tmp_path):
    graph, music = _write(tmp_path, GRAPH, MUSIC)
    assert patch_graph_relay_music(graph, music) == 2
    assert json.loads(graph.read_text())["relay"]["music"] == MUSIC
    assert not music.exists()


def test_patch_accepts_a_graph_boss_without_music(tmp_path):
    graph_data = json.loads(json.dumps(GRAPH))
    graph_data["nodes"]["limgrave_boss_new"] = {
        "type": "boss_arena",
        "defeat_flag": 1042360800,
    }
    graph, music = _write(tmp_path, graph_data, MUSIC)
    assert patch_graph_relay_music(graph, music) == 2
    assert "1042360800" not in json.loads(graph.read_text())["relay"]["music"]["bosses"]


def test_patch_refuses_a_boss_the_graph_does_not_have(tmp_path):
    graph, music = _write(
        tmp_path,
        GRAPH,
        _with_boss("21000850", {"flag": 1050292002, "heat_up_flags": []}),
    )
    with pytest.raises(RelayMusicError, match="21000850"):
        patch_graph_relay_music(graph, music)
    assert "music" not in json.loads(graph.read_text())["relay"]
    assert music.exists()


@pytest.mark.parametrize("flag", [1050291999, 1050292200, 1050292900, None])
def test_patch_refuses_a_music_flag_outside_its_range(tmp_path, flag):
    graph, music = _write(
        tmp_path,
        GRAPH,
        _with_boss("10000800", {"flag": flag, "heat_up_flags": []}),
    )
    with pytest.raises(RelayMusicError, match="10000800: flag .* is outside"):
        patch_graph_relay_music(graph, music)


@pytest.mark.parametrize(
    "heat_flags",
    [[1050292901, 1050292900], [1050292900], [1050292900, 1050292999], None],
)
def test_patch_refuses_other_heat_flags_than_the_plugin_s(tmp_path, heat_flags):
    graph, music = _write(tmp_path, GRAPH, {**MUSIC, "heat_flags": heat_flags})
    with pytest.raises(RelayMusicError, match="heat_flags"):
        patch_graph_relay_music(graph, music)


@pytest.mark.parametrize(
    "heat_up_flags",
    [[10002802, 10002803, 10002804], [0], [None], [True], 10002802],
)
def test_patch_refuses_three_heat_up_flags_and_a_null_one(tmp_path, heat_up_flags):
    # A bool is no flag, although Python counts it as an int.
    graph, music = _write(
        tmp_path,
        GRAPH,
        _with_boss("10000800", {"flag": 1050292000, "heat_up_flags": heat_up_flags}),
    )
    with pytest.raises(RelayMusicError, match="heat_up_flags"):
        patch_graph_relay_music(graph, music)


@pytest.mark.parametrize(
    "content", ["{ not json", "[]", json.dumps({**MUSIC, "bosses": []})]
)
def test_patch_refuses_a_side_file_that_is_no_music_object(tmp_path, content):
    graph, music = _write(tmp_path, GRAPH, None)
    music.write_text(content)
    with pytest.raises(RelayMusicError, match="relay_music.json"):
        patch_graph_relay_music(graph, music)


def test_patch_on_a_graph_without_a_relay_block_fails(tmp_path):
    graph, music = _write(
        tmp_path, {k: v for k, v in GRAPH.items() if k != "relay"}, MUSIC
    )
    with pytest.raises(RelayMusicError, match="relay"):
        patch_graph_relay_music(graph, music)
    assert music.exists()


def test_patch_fails_without_the_side_file_and_leaves_the_graph_alone(tmp_path):
    graph, music = _write(tmp_path, GRAPH, None)
    before = graph.read_bytes()
    with pytest.raises(RelayMusicError, match="relay_music.json not found"):
        patch_graph_relay_music(graph, music)
    assert graph.read_bytes() == before


def test_remove_deletes_a_file_left_by_an_earlier_build(tmp_path):
    music = tmp_path / "relay_music.json"
    music.write_text(json.dumps(MUSIC))
    remove_relay_music(music)
    assert not music.exists()
    remove_relay_music(music)
