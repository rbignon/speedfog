"""Tests for the CLI entry point (speedfog.main)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from speedfog import main as main_module
from speedfog.main import StepTimer, main


def _real_clusters_or_skip() -> Path:
    """Skip when the generated data/clusters.json is absent (e.g. on CI)."""
    clusters_path = Path(__file__).parent.parent / "data" / "clusters.json"
    if not clusters_path.exists():
        pytest.skip("clusters.json not found")
    return clusters_path


def _run_main(monkeypatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["speedfog", *argv])
    return main()


# --- StepTimer ---


def test_step_timer_records_and_closes_steps():
    timer = StepTimer()
    timer.step("first")
    timer.step("second")  # closes "first"
    total = timer.stop()  # closes "second"

    assert [name for name, _ in timer.steps] == ["first", "second"]
    assert all(duration >= 0 for _, duration in timer.steps)
    assert total >= sum(duration for _, duration in timer.steps) - 1e-6


def test_step_timer_format_summary_lists_steps():
    timer = StepTimer()
    timer.step("Generate DAG")
    timer.step("Build mod")
    timer.stop()

    summary = timer.format_summary()
    assert "Generate DAG" in summary
    assert "Build mod" in summary
    assert "%" in summary


def test_step_timer_stop_without_steps():
    timer = StepTimer()
    assert timer.stop() >= 0
    assert timer.steps == []
    assert timer.format_summary() == ""


# --- main(): error paths that need no generated data ---


def test_main_missing_config_file_returns_1(tmp_path, monkeypatch, capsys):
    rc = _run_main(monkeypatch, str(tmp_path / "does_not_exist.toml"))

    assert rc == 1
    assert "Config file not found" in capsys.readouterr().err


def test_main_malformed_toml_returns_1(tmp_path, monkeypatch, capsys):
    config_path = tmp_path / "config.toml"
    config_path.write_text("[run\nseed = ")

    rc = _run_main(monkeypatch, str(config_path))

    assert rc == 1
    assert "Invalid TOML" in capsys.readouterr().err


def test_main_unknown_config_key_returns_1(tmp_path, monkeypatch, capsys):
    config_path = tmp_path / "config.toml"
    config_path.write_text("[run]\nsead = 42\n")

    rc = _run_main(monkeypatch, str(config_path))

    assert rc == 1
    err = capsys.readouterr().err
    assert "Invalid config" in err
    assert "unknown key run.sead" in err


def test_main_missing_item_preset_returns_1(tmp_path, monkeypatch, capsys):
    missing = tmp_path / "no_such_preset.yaml"
    config_path = tmp_path / "config.toml"
    config_path.write_text(f"[item_randomizer]\nitem_preset_path = '{missing}'\n")
    out_dir = tmp_path / "out"

    rc = _run_main(monkeypatch, str(config_path), "--no-build", "-o", str(out_dir))

    assert rc == 1
    assert f"Item preset not found: {missing}" in capsys.readouterr().err
    # Refused before the DAG is generated or the seed directory exists
    assert not out_dir.exists()


@pytest.mark.parametrize(
    ("winter", "message"),
    [
        ("gifts = true", "gifts requires enabled = true"),
        ('enabled = true\ngifts = "yes"', "gifts must be a boolean"),
    ],
)
def test_main_invalid_winter_gifts_returns_1(
    tmp_path, monkeypatch, capsys, winter, message
):
    config_path = tmp_path / "config.toml"
    config_path.write_text(f"[plugin.winter]\n{winter}\n")
    out_dir = tmp_path / "out"

    rc = _run_main(monkeypatch, str(config_path), "--no-build", "-o", str(out_dir))

    assert rc == 1
    err = capsys.readouterr().err
    assert "Invalid config" in err
    assert message in err
    # Refused before the DAG is generated or the seed directory exists
    assert not out_dir.exists()


# --- main(): full pipeline against the real cluster pool ---


def test_main_no_build_writes_graph_json(tmp_path, monkeypatch, capsys):
    _real_clusters_or_skip()

    rc = _run_main(monkeypatch, "--no-build", "--seed", "0", "-o", str(tmp_path))

    assert rc == 0
    seed_dirs = [d for d in tmp_path.iterdir() if d.is_dir()]
    assert len(seed_dirs) == 1
    graph_path = seed_dirs[0] / "graph.json"
    assert graph_path.exists()
    graph = json.loads(graph_path.read_text())
    assert graph["seed"] == int(seed_dirs[0].name)
    assert graph["connections"]
    assert graph["area_tiers"]


def test_main_logs_writes_spoiler_and_generation_log(tmp_path, monkeypatch):
    _real_clusters_or_skip()

    rc = _run_main(
        monkeypatch, "--no-build", "--logs", "--seed", "0", "-o", str(tmp_path)
    )

    assert rc == 0
    seed_dir = next(d for d in tmp_path.iterdir() if d.is_dir())
    assert (seed_dir / "logs" / "spoiler.txt").exists()
    assert (seed_dir / "logs" / "generation.log").exists()


def test_main_reports_path_weight(tmp_path, monkeypatch, capsys):
    """The accepted seed prints its lightest and heaviest path weight."""
    _real_clusters_or_skip()
    config_path = tmp_path / "config.toml"
    config_path.write_text("[budget]\nmax_path_weight = 10000\n")
    out_dir = tmp_path / "out"

    rc = _run_main(
        monkeypatch, str(config_path), "--no-build", "--logs", "-o", str(out_dir)
    )

    assert rc == 0
    assert "Path weight: lightest " in capsys.readouterr().out
    seed_dir = next(d for d in out_dir.iterdir() if d.is_dir())
    spoiler = (seed_dir / "logs" / "spoiler.txt").read_text(encoding="utf-8")
    assert "Path weight: lightest " in spoiler


def test_main_max_path_weight_rerolls_then_fails(tmp_path, monkeypatch, capsys):
    """No DAG fits a 0.1 minute cap: every attempt is rejected on it.

    Boss randomization is off in the default config, so this is the cap on
    nominal cluster weights.
    """
    _real_clusters_or_skip()
    config_path = tmp_path / "config.toml"
    config_path.write_text("[budget]\nmax_path_weight = 0.1\n")
    out_dir = tmp_path / "out"

    rc = _run_main(
        monkeypatch,
        str(config_path),
        "--no-build",
        "--max-attempts",
        "2",
        "-o",
        str(out_dir),
    )

    assert rc == 1
    captured = capsys.readouterr()
    assert "> max_path_weight 0.1" in captured.out
    assert "Failed to generate DAG after 2 attempts" in captured.err
    # Rejected before any seed directory is written
    assert not out_dir.exists() or not any(out_dir.iterdir())


def test_path_bounds_use_placed_boss_weights():
    """With an assignment the arena weighs its placed boss, else its cluster."""
    from speedfog.boss_arena_constraints import BossTags, EntityTags
    from speedfog.clusters import ClusterData
    from speedfog.dag import Dag, DagNode, FogRef

    dag = Dag(seed=1)
    for layer, (nid, ctype, weight, flag) in enumerate(
        (("start", "start", 1.0, 0), ("arena", "boss_arena", 1.0, 100))
    ):
        dag.add_node(
            DagNode(
                id=nid,
                cluster=ClusterData(
                    id=f"c_{nid}",
                    zones=[nid],
                    type=ctype,
                    weight=weight,
                    entry_fogs=[],
                    exit_fogs=[],
                    defeat_flag=flag,
                ),
                layer=layer,
                tier=1,
                entry_fogs=[],
                exit_fogs=[],
            )
        )
    dag.add_edge("start", "arena", FogRef("out", "start"), FogRef("in", "arena"))
    boss = BossTags(
        size=1,
        type=1,
        is_two_phase=False,
        is_dragon=False,
        is_npc=False,
        can_escape=False,
        night_boss=False,
        exclude_from_pool=False,
        weights=(6.0, 6.0, 6.0),
    )
    tags = {
        900: EntityTags(
            entity_id=900,
            name="heavy",
            boss=boss,
            arena=None,
            pool="minor",
            region=1,
            scaling=1,
            dlc=False,
        )
    }

    assert main_module._path_bounds(dag, {}, None) == (2.0, 2.0)
    assert main_module._path_bounds(dag, {"enemy_assignments": {}}, tags) == (2.0, 2.0)
    placed = {"enemy_assignments": {"100": "900"}}
    assert main_module._path_bounds(dag, placed, tags) == (7.0, 7.0)


def test_main_copies_configured_item_preset(tmp_path, monkeypatch):
    _real_clusters_or_skip()
    preset = tmp_path / "my_preset.yaml"
    preset.write_text("Version: 1\n")
    config_path = tmp_path / "config.toml"
    config_path.write_text(f"[item_randomizer]\nitem_preset_path = '{preset}'\n")
    out_dir = tmp_path / "out"

    rc = _run_main(
        monkeypatch, str(config_path), "--no-build", "--seed", "0", "-o", str(out_dir)
    )

    assert rc == 0
    seed_dir = next(d for d in out_dir.iterdir() if d.is_dir())
    assert (seed_dir / "item_preset.yaml").read_text() == "Version: 1\n"


@pytest.mark.parametrize("disabling_key", ["enabled", "item_preset"])
def test_main_ignores_missing_item_preset_when_unused(
    tmp_path, monkeypatch, disabling_key
):
    _real_clusters_or_skip()
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        f"[item_randomizer]\n{disabling_key} = false\n"
        f"item_preset_path = '{tmp_path / 'no_such_preset.yaml'}'\n"
    )

    rc = _run_main(
        monkeypatch, str(config_path), "--no-build", "--seed", "0", "-o", str(tmp_path)
    )

    assert rc == 0


def test_main_invalid_exclude_zones_returns_1(tmp_path, monkeypatch, capsys):
    _real_clusters_or_skip()
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        '[requirements]\nexclude_zones = ["zone_that_does_not_exist"]\n'
    )

    rc = _run_main(monkeypatch, str(config_path), "--no-build", "-o", str(tmp_path))

    assert rc == 1
    assert "invalid exclude_zones" in capsys.readouterr().err


# --- main(): the build seam (FogModWrapper invocation) ---


@pytest.fixture
def fake_build(monkeypatch):
    """Stub the writer subprocesses and packaging, record their calls.

    run_item_randomizer is stubbed as a safety net: the build tests disable
    it via config, and the stub guarantees no Wine process can ever start.
    """
    calls: dict = {"fogmod": [], "itemrando": [], "package": []}

    def fake_run_fogmodwrapper(seed_dir, game_dir, platform, verbose, merge_dir=None):
        calls["fogmod"].append(
            {
                "seed_dir": seed_dir,
                "game_dir": game_dir,
                "platform": platform,
                "merge_dir": merge_dir,
            }
        )
        return fake_run_fogmodwrapper.result  # type: ignore[attr-defined]

    fake_run_fogmodwrapper.result = True  # type: ignore[attr-defined]

    def fake_run_item_randomizer(**kwargs):
        calls["itemrando"].append(kwargs)
        return True

    def fake_package_seed(project_root, seed_dir, **kwargs):
        calls["package"].append({"seed_dir": seed_dir, **kwargs})

    monkeypatch.setattr(main_module, "run_fogmodwrapper", fake_run_fogmodwrapper)
    monkeypatch.setattr(main_module, "run_item_randomizer", fake_run_item_randomizer)
    monkeypatch.setattr(main_module, "package_seed", fake_package_seed)
    # The static mod freshness check reads the real data/ tree; keep the
    # build tests independent of this machine's bootstrap state.
    monkeypatch.setattr(main_module, "stale_static_mod_scripts", lambda root: [])
    monkeypatch.setattr(main_module, "stale_icon_overlay", lambda root, **kw: [])
    return fake_run_fogmodwrapper, calls


def _write_no_itemrando_config(tmp_path: Path) -> Path:
    """Config disabling the item randomizer (enabled by default)."""
    config_path = tmp_path / "config.toml"
    config_path.write_text("[item_randomizer]\nenabled = false\n")
    return config_path


def test_main_build_invokes_fogmodwrapper(tmp_path, monkeypatch, fake_build):
    _real_clusters_or_skip()
    _, calls = fake_build
    config_path = _write_no_itemrando_config(tmp_path)
    game_dir = tmp_path / "Game"
    game_dir.mkdir()
    out_dir = tmp_path / "out"

    rc = _run_main(
        monkeypatch,
        str(config_path),
        "--seed",
        "0",
        "-o",
        str(out_dir),
        "--game-dir",
        str(game_dir),
    )

    assert rc == 0
    assert len(calls["fogmod"]) == 1
    call = calls["fogmod"][0]
    assert call["game_dir"] == game_dir
    assert call["seed_dir"].parent == out_dir
    # Default paths.platform (None = auto-detect) flows through unchanged
    assert call["platform"] is None
    # Item randomizer disabled: never invoked, nothing to merge
    assert calls["itemrando"] == []
    assert call["merge_dir"] is None
    # Packaging runs after a successful build, on the same seed dir
    assert len(calls["package"]) == 1
    assert calls["package"][0]["seed_dir"] == call["seed_dir"]
    assert calls["package"][0]["item_randomizer_enabled"] is False


def test_main_build_passes_winter_flag_to_packaging(tmp_path, monkeypatch, fake_build):
    _real_clusters_or_skip()
    _, calls = fake_build
    game_dir = tmp_path / "Game"
    game_dir.mkdir()

    for name, extra, expected in (
        ("on", "[plugin.winter]\nenabled = true\n", True),
        ("off", "", False),
    ):
        config_path = tmp_path / f"config_{name}.toml"
        config_path.write_text("[item_randomizer]\nenabled = false\n" + extra)
        rc = _run_main(
            monkeypatch,
            str(config_path),
            "--seed",
            "0",
            "-o",
            str(tmp_path / f"out_{name}"),
            "--game-dir",
            str(game_dir),
        )
        assert rc == 0
        assert calls["package"][-1]["winter_enabled"] is expected


def test_main_itemrando_enabled_passes_merge_dir(tmp_path, monkeypatch, fake_build):
    _real_clusters_or_skip()
    _, calls = fake_build
    game_dir = tmp_path / "Game"
    game_dir.mkdir()
    out_dir = tmp_path / "out"

    # Default config: item randomizer enabled (stubbed by fake_build)
    rc = _run_main(
        monkeypatch, "--seed", "0", "-o", str(out_dir), "--game-dir", str(game_dir)
    )

    assert rc == 0
    assert len(calls["itemrando"]) == 1
    itemrando_dir = calls["itemrando"][0]["output_dir"]
    assert itemrando_dir == calls["fogmod"][0]["merge_dir"]
    assert calls["package"][0]["item_randomizer_enabled"] is True


def test_main_build_without_game_dir_returns_1(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build
    config_path = _write_no_itemrando_config(tmp_path)

    rc = _run_main(
        monkeypatch, str(config_path), "--seed", "0", "-o", str(tmp_path / "out")
    )

    assert rc == 1
    assert "--game-dir required" in capsys.readouterr().err
    assert calls["fogmod"] == []


def test_main_build_failure_returns_1(tmp_path, monkeypatch, fake_build, capsys):
    _real_clusters_or_skip()
    fake_wrapper, calls = fake_build
    fake_wrapper.result = False
    config_path = _write_no_itemrando_config(tmp_path)
    game_dir = tmp_path / "Game"
    game_dir.mkdir()

    rc = _run_main(
        monkeypatch,
        str(config_path),
        "--seed",
        "0",
        "-o",
        str(tmp_path / "out"),
        "--game-dir",
        str(game_dir),
    )

    assert rc == 1
    assert "Mod build failed" in capsys.readouterr().err
    # graph.json is preserved for debugging even when the build fails
    seed_dir = calls["fogmod"][0]["seed_dir"]
    assert (seed_dir / "graph.json").exists()
    assert calls["package"] == []


def test_main_build_refuses_a_stale_static_mod_script(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build
    monkeypatch.setattr(
        main_module,
        "stale_static_mod_scripts",
        lambda root: [
            "data/mods/speedfog/script/755890_battle.luabnd.dcx is older than its source"
        ],
    )
    game_dir = tmp_path / "Game"
    game_dir.mkdir()
    out_dir = tmp_path / "out"

    # Default config: the item randomizer is enabled and would run first.
    rc = _run_main(
        monkeypatch, "--seed", "0", "-o", str(out_dir), "--game-dir", str(game_dir)
    )

    assert rc == 1
    err = capsys.readouterr().err
    assert "755890_battle.luabnd.dcx is older than its source" in err
    assert "bootstrap" in err
    # Refused before any writer ran (no Wine minute on a stale script) and
    # before the seed directory existed.
    assert calls["itemrando"] == [] and calls["fogmod"] == [] and calls["package"] == []
    assert not out_dir.exists()


def test_main_build_refuses_a_stale_icon_overlay(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build
    monkeypatch.setattr(
        main_module,
        "stale_icon_overlay",
        lambda root, **kw: ["data/mods/speedfog-icons/ is missing or empty"],
    )
    game_dir = tmp_path / "Game"
    game_dir.mkdir()

    rc = _run_main(
        monkeypatch,
        "--seed",
        "0",
        "-o",
        str(tmp_path / "out"),
        "--game-dir",
        str(game_dir),
    )

    assert rc == 1
    err = capsys.readouterr().err
    assert "speedfog-icons" in err and "bootstrap" in err
    assert calls["fogmod"] == [] and calls["package"] == []


# --- main(): the relay loot and music merges ---


@pytest.fixture
def relay_merge_calls(monkeypatch):
    calls: list = []

    def fake_patch(graph_path, side_path):
        calls.append((graph_path, side_path))
        return 0

    monkeypatch.setattr(main_module, "patch_graph_relay_loot", fake_patch)
    monkeypatch.setattr(main_module, "patch_graph_relay_music", fake_patch)
    return calls


def _run_relay_main(tmp_path, monkeypatch, plugin: str, *extra: str) -> int:
    config_path = tmp_path / "config.toml"
    config_path.write_text("[item_randomizer]\nenabled = false\n" + plugin)
    game_dir = tmp_path / "Game"
    game_dir.mkdir(exist_ok=True)
    return _run_main(
        monkeypatch,
        str(config_path),
        "--seed",
        "0",
        "-o",
        str(tmp_path / "out"),
        "--game-dir",
        str(game_dir),
        *extra,
    )


def test_main_build_merges_relay_loot_and_music_before_packaging(
    tmp_path, monkeypatch, fake_build, relay_merge_calls
):
    _real_clusters_or_skip()
    _, calls = fake_build

    rc = _run_relay_main(tmp_path, monkeypatch, "[plugin.relay]\nenabled = true\n")

    assert rc == 0
    seed_dir = calls["fogmod"][0]["seed_dir"]
    assert relay_merge_calls == [
        (seed_dir / "graph.json", seed_dir / "relay_loot.json"),
        (seed_dir / "graph.json", seed_dir / "relay_music.json"),
    ]
    assert len(calls["package"]) == 1


def test_main_build_fails_when_the_relay_loot_is_missing(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build

    rc = _run_relay_main(tmp_path, monkeypatch, "[plugin.relay]\nenabled = true\n")

    assert rc == 1
    assert "relay_loot.json" in capsys.readouterr().err
    assert calls["package"] == []


def test_main_build_never_merges_a_relay_loot_left_by_an_earlier_build(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build

    # A first build of the seed writes its side file, then fails.
    def failing_wrapper(seed_dir, game_dir, platform, verbose, merge_dir=None):
        calls["fogmod"].append({"seed_dir": seed_dir})
        (seed_dir / "relay_loot.json").write_text("{}")
        return False

    monkeypatch.setattr(main_module, "run_fogmodwrapper", failing_wrapper)
    assert (
        _run_relay_main(tmp_path, monkeypatch, "[plugin.relay]\nenabled = true\n") == 1
    )
    seed_dir = calls["fogmod"][0]["seed_dir"]
    assert (seed_dir / "relay_loot.json").exists()

    # The same seed again: this build's writer writes no side file.
    seen: list[bool] = []

    def silent_wrapper(seed_dir, game_dir, platform, verbose, merge_dir=None):
        seen.append((seed_dir / "relay_loot.json").exists())
        return True

    monkeypatch.setattr(main_module, "run_fogmodwrapper", silent_wrapper)
    capsys.readouterr()
    config_path = tmp_path / "config.toml"
    rc = _run_main(
        monkeypatch,
        str(config_path),
        "--seed",
        seed_dir.name,
        "-o",
        str(tmp_path / "out"),
        "--game-dir",
        str(tmp_path / "Game"),
    )

    assert seen == [False]
    assert rc == 1
    assert "relay_loot.json not found" in capsys.readouterr().err
    assert "loot" not in json.loads((seed_dir / "graph.json").read_text())["relay"]
    assert calls["package"] == []


def test_main_build_never_merges_a_relay_music_left_by_an_earlier_build(
    tmp_path, monkeypatch, fake_build, capsys
):
    _real_clusters_or_skip()
    _, calls = fake_build
    monkeypatch.setattr(main_module, "patch_graph_relay_loot", lambda g, s: 0)

    # A first build of the seed writes its side file, then fails.
    def failing_wrapper(seed_dir, game_dir, platform, verbose, merge_dir=None):
        calls["fogmod"].append({"seed_dir": seed_dir})
        (seed_dir / "relay_music.json").write_text(
            '{"heat_flags": [1050292900, 1050292901], "bosses": {}}'
        )
        return False

    monkeypatch.setattr(main_module, "run_fogmodwrapper", failing_wrapper)
    assert (
        _run_relay_main(tmp_path, monkeypatch, "[plugin.relay]\nenabled = true\n") == 1
    )
    seed_dir = calls["fogmod"][0]["seed_dir"]
    assert (seed_dir / "relay_music.json").exists()

    # The same seed again: this build's writer writes no side file.
    seen: list[bool] = []

    def silent_wrapper(seed_dir, game_dir, platform, verbose, merge_dir=None):
        seen.append((seed_dir / "relay_music.json").exists())
        return True

    monkeypatch.setattr(main_module, "run_fogmodwrapper", silent_wrapper)
    capsys.readouterr()
    rc = _run_main(
        monkeypatch,
        str(tmp_path / "config.toml"),
        "--seed",
        seed_dir.name,
        "-o",
        str(tmp_path / "out"),
        "--game-dir",
        str(tmp_path / "Game"),
    )

    assert seen == [False]
    assert rc == 1
    assert "relay_music.json not found" in capsys.readouterr().err
    assert "music" not in json.loads((seed_dir / "graph.json").read_text())["relay"]
    assert calls["package"] == []


def test_main_no_build_merges_neither_relay_loot_nor_music(
    tmp_path, monkeypatch, relay_merge_calls
):
    _real_clusters_or_skip()

    rc = _run_relay_main(
        tmp_path, monkeypatch, "[plugin.relay]\nenabled = true\n", "--no-build"
    )

    assert rc == 0
    assert relay_merge_calls == []
    seed_dir = next(d for d in (tmp_path / "out").iterdir() if d.is_dir())
    relay = json.loads((seed_dir / "graph.json").read_text())["relay"]
    assert "loot" not in relay
    assert "music" not in relay


def test_main_build_without_relay_does_not_merge(
    tmp_path, monkeypatch, fake_build, relay_merge_calls
):
    _real_clusters_or_skip()

    rc = _run_relay_main(tmp_path, monkeypatch, "")

    assert rc == 0
    assert relay_merge_calls == []
