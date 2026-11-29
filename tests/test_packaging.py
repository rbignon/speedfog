from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from speedfog.packaging import (
    WINTER_THEME_ICONS,
    PackagingError,
    copy_packaging_assets,
    missing_winter_mod_files,
    package_seed,
    stale_icon_overlay,
    stale_static_mod_scripts,
    write_modengine_config,
)


def _make_packaging_tree(root: Path) -> None:
    packaging = root / "data" / "packaging"
    for path in [
        "launch_speedfog.bat",
        "recovery.bat",
        "backups/config.ini",
        "backups/launch_helper.ps1",
        "backups/resolve_game_path.ps1",
        "backups/backup_daemon.ps1",
        "backups/backup_store.ps1",
        "backups/recovery.ps1",
        "lib/RandomizerCrashFix.dll",
        "lib/RandomizerHelper.dll",
        "modengine2/modengine2_launcher.exe",
        "modengine2/modengine2/bin/modengine2.dll",
    ]:
        file = packaging / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(path, encoding="utf-8")


def test_write_modengine_config_without_item_randomizer(tmp_path: Path) -> None:
    write_modengine_config(tmp_path)

    content = (tmp_path / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert "[modengine]" in content
    assert "debug = false" in content
    assert "[extension.mod_loader]" in content
    assert "loose_params = false" in content
    assert 'name = "fogmod"' in content
    assert 'path = "../mods/fogmod"' in content
    assert "RandomizerCrashFix.dll" not in content
    assert "RandomizerHelper.dll" not in content
    assert "itemrando" not in content
    assert "external_dlls = []" in content
    assert 'name = "speedfog"' not in content


def test_write_modengine_config_with_item_randomizer_loads_fogmod_first(
    tmp_path: Path,
) -> None:
    write_modengine_config(
        tmp_path,
        item_randomizer_enabled=True,
        include_crash_fix=True,
    )

    content = (tmp_path / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'name = "itemrando"' in content
    assert 'path = "../mods/itemrando"' in content
    assert r"..\\lib\\RandomizerCrashFix.dll" in content
    assert r"..\\lib\\RandomizerHelper.dll" in content
    # ModEngine 2: first mod wins, fogmod must be listed before itemrando.
    assert content.index('name = "fogmod"') < content.index('name = "itemrando"')


def test_write_modengine_config_with_static_mod_lists_speedfog_first(
    tmp_path: Path,
) -> None:
    write_modengine_config(
        tmp_path,
        item_randomizer_enabled=True,
        static_mod_enabled=True,
    )

    content = (tmp_path / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'path = "../mods/speedfog"' in content
    # ModEngine 2: first mod wins. Static files beat fogmod, fogmod beats
    # itemrando.
    assert content.index('name = "speedfog"') < content.index('name = "fogmod"')
    assert content.index('name = "fogmod"') < content.index('name = "itemrando"')


def test_copy_packaging_assets_copies_tree_shape(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)

    copy_packaging_assets(project_root, seed_dir, item_randomizer_enabled=True)

    assert (seed_dir / "launch_speedfog.bat").exists()
    assert (seed_dir / "recovery.bat").exists()
    assert (seed_dir / "backups" / "config.ini").exists()
    assert (seed_dir / "backups" / "resolve_game_path.ps1").exists()
    assert (seed_dir / "lib" / "RandomizerCrashFix.dll").exists()
    assert (seed_dir / "lib" / "RandomizerHelper.dll").exists()
    assert (seed_dir / "modengine2" / "modengine2_launcher.exe").exists()
    assert (seed_dir / "modengine2" / "modengine2" / "bin" / "modengine2.dll").exists()


def test_copy_packaging_assets_reports_missing_bootstrap_assets(
    tmp_path: Path,
) -> None:
    with pytest.raises(PackagingError, match="Run tools/bootstrap.py"):
        copy_packaging_assets(tmp_path / "project", tmp_path / "seed")


def test_copy_packaging_assets_requires_game_path_resolver(
    tmp_path: Path,
) -> None:
    # Without the resolver the launcher silently falls back to the Steam
    # install, so a missing script must fail packaging, not the player.
    project_root = tmp_path / "project"
    _make_packaging_tree(project_root)
    (project_root / "data" / "packaging" / "backups" / "resolve_game_path.ps1").unlink()

    with pytest.raises(PackagingError, match="resolve_game_path.ps1"):
        copy_packaging_assets(project_root, tmp_path / "seed")


def test_package_seed_copies_randomizer_helper_config(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    itemrando_dir = seed_dir / "mods" / "itemrando"
    itemrando_dir.mkdir(parents=True)
    (itemrando_dir / "RandomizerHelper_config.ini").write_text(
        "autoUpgrade=true\n",
        encoding="utf-8",
    )
    _make_packaging_tree(project_root)

    package_seed(
        project_root,
        seed_dir,
        item_randomizer_enabled=True,
        item_randomizer_dir=itemrando_dir,
    )

    assert (seed_dir / "lib" / "RandomizerHelper_config.ini").read_text(
        encoding="utf-8"
    ) == "autoUpgrade=true\n"
    assert (seed_dir / "modengine2" / "config_speedfog.toml").exists()


def test_package_seed_copies_static_mod_and_registers_it(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    static_file = (
        project_root / "data" / "mods" / "speedfog" / "chr" / "c0000.anibnd.dcx"
    )
    static_file.parent.mkdir(parents=True)
    static_file.write_text("patched", encoding="utf-8")

    package_seed(project_root, seed_dir)

    assert (seed_dir / "mods" / "speedfog" / "chr" / "c0000.anibnd.dcx").read_text(
        encoding="utf-8"
    ) == "patched"
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert content.index('name = "speedfog"') < content.index('name = "fogmod"')


def test_package_seed_without_static_mod_omits_the_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)

    package_seed(project_root, seed_dir)

    assert not (seed_dir / "mods" / "speedfog").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'name = "speedfog"' not in content


def test_package_seed_with_empty_static_mod_omits_the_entry(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    (project_root / "data" / "mods" / "speedfog").mkdir(parents=True)

    package_seed(project_root, seed_dir)

    assert not (seed_dir / "mods" / "speedfog").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'name = "speedfog"' not in content


def test_package_seed_copies_icons_overlay_when_halloween_enabled(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    (overlay / "menu" / "hi").mkdir(parents=True)
    (overlay / "menu" / "hi" / "05_dummy.tpf.dcx").write_bytes(b"x")

    package_seed(project_root, seed_dir, halloween_enabled=True)

    assert (
        seed_dir / "mods" / "speedfog-icons" / "menu" / "hi" / "05_dummy.tpf.dcx"
    ).exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'name = "speedfog-icons"' in content
    # ModEngine 2: first mod wins. The static mod and the icons overlay
    # must both beat fogmod, in that order (static mod fixture absent here,
    # so assert against fogmod directly).
    assert content.index('name = "speedfog-icons"') < content.index('name = "fogmod"')


@pytest.mark.parametrize(
    ("halloween", "race_items"), [(True, False), (False, True), (True, True)]
)
def test_icons_overlay_shipped_for_either_plugin(
    tmp_path: Path, halloween: bool, race_items: bool
) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    (overlay / "menu" / "hi").mkdir(parents=True)
    (overlay / "menu" / "hi" / "05_dummy.tpf.dcx").write_bytes(b"x")

    package_seed(
        project_root,
        seed_dir,
        halloween_enabled=halloween,
        race_items_enabled=race_items,
    )

    assert (
        seed_dir / "mods" / "speedfog-icons" / "menu" / "hi" / "05_dummy.tpf.dcx"
    ).exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert content.count('name = "speedfog-icons"') == 1


def test_icons_overlay_shipped_for_winter_gifts(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    (overlay / "menu" / "hi").mkdir(parents=True)
    (overlay / "menu" / "hi" / "05_dummy.tpf.dcx").write_bytes(b"x")

    package_seed(project_root, seed_dir, winter_gifts_enabled=True)

    assert (
        seed_dir / "mods" / "speedfog-icons" / "menu" / "hi" / "05_dummy.tpf.dcx"
    ).exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert content.count('name = "speedfog-icons"') == 1


def test_icons_overlay_shipped_for_winter_without_gifts(tmp_path: Path) -> None:
    # The winter theme's Golden Seed and Sacred Tear icons live in the overlay.
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    _populate_winter(project_root)
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    (overlay / "menu" / "hi").mkdir(parents=True)
    (overlay / "menu" / "hi" / "05_dummy.tpf.dcx").write_bytes(b"x")

    package_seed(project_root, seed_dir, winter_enabled=True)

    assert (
        seed_dir / "mods" / "speedfog-icons" / "menu" / "hi" / "05_dummy.tpf.dcx"
    ).exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert content.count('name = "speedfog-icons"') == 1


def test_package_seed_omits_icons_overlay_when_no_plugin_needs_it(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    (overlay / "menu").mkdir(parents=True)
    (overlay / "menu" / "x.bin").write_bytes(b"x")

    package_seed(
        project_root, seed_dir, halloween_enabled=False, race_items_enabled=False
    )

    assert not (seed_dir / "mods" / "speedfog-icons").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert "speedfog-icons" not in content


def test_package_seed_omits_icons_overlay_when_dir_empty(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    (project_root / "data" / "mods" / "speedfog-icons").mkdir(parents=True)

    package_seed(project_root, seed_dir, halloween_enabled=True)

    assert not (seed_dir / "mods" / "speedfog-icons").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert "speedfog-icons" not in content


def test_write_modengine_config_lists_icons_overlay_after_speedfog(
    tmp_path: Path,
) -> None:
    write_modengine_config(
        tmp_path,
        static_mod_enabled=True,
        icons_mod_enabled=True,
    )

    content = (tmp_path / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'name = "speedfog-icons"' in content
    assert 'path = "../mods/speedfog-icons"' in content
    # ModEngine 2: first mod wins. Order must be speedfog, then the
    # icons overlay, then fogmod.
    assert (
        content.index('name = "speedfog"')
        < content.index('name = "speedfog-icons"')
        < content.index('name = "fogmod"')
    )


def _make_script_source(root: Path, name: str, mtime: float) -> Path:
    source = root / "data" / "mods-src" / "speedfog" / "script" / f"{name}-luabnd-dcx"
    source.mkdir(parents=True)
    for file in (f"{name}.lua", "_witchy-bnd4.xml"):
        (source / file).write_text(file, encoding="utf-8")
        os.utime(source / file, (mtime, mtime))
    return source


def _make_built_script(root: Path, name: str, mtime: float) -> Path:
    built = root / "data" / "mods" / "speedfog" / "script" / f"{name}.luabnd.dcx"
    built.parent.mkdir(parents=True)
    built.write_text("bnd", encoding="utf-8")
    os.utime(built, (mtime, mtime))
    return built


def test_stale_static_mod_scripts_flags_a_build_older_than_its_source(
    tmp_path: Path,
) -> None:
    _make_script_source(tmp_path, "755890_battle", mtime=2_000)
    _make_built_script(tmp_path, "755890_battle", mtime=1_000)

    problems = stale_static_mod_scripts(tmp_path)

    assert len(problems) == 1
    assert "755890_battle.luabnd.dcx" in problems[0]
    assert "older" in problems[0]


def test_stale_static_mod_scripts_flags_a_missing_build(tmp_path: Path) -> None:
    _make_script_source(tmp_path, "755890_battle", mtime=2_000)
    (tmp_path / "data" / "mods" / "speedfog").mkdir(parents=True)

    problems = stale_static_mod_scripts(tmp_path)

    assert len(problems) == 1
    assert "755890_battle.luabnd.dcx" in problems[0]
    assert "not built" in problems[0]


def test_stale_static_mod_scripts_accepts_a_fresh_build(tmp_path: Path) -> None:
    _make_script_source(tmp_path, "755890_battle", mtime=1_000)
    _make_built_script(tmp_path, "755890_battle", mtime=2_000)

    assert stale_static_mod_scripts(tmp_path) == []


def test_stale_static_mod_scripts_reads_the_newest_source_file(tmp_path: Path) -> None:
    # An edited script next to an untouched manifest is a stale build.
    source = _make_script_source(tmp_path, "755890_battle", mtime=1_000)
    os.utime(source / "755890_battle.lua", (3_000, 3_000))
    _make_built_script(tmp_path, "755890_battle", mtime=2_000)

    assert len(stale_static_mod_scripts(tmp_path)) == 1


def test_stale_static_mod_scripts_ignores_a_project_without_the_static_mod(
    tmp_path: Path,
) -> None:
    # bootstrap not run at all: the seed is built without static patches
    # (package_seed's note), nothing to compare.
    _make_script_source(tmp_path, "755890_battle", mtime=2_000)

    assert stale_static_mod_scripts(tmp_path) == []


def test_stale_static_mod_scripts_needs_the_manifest_like_bootstrap(
    tmp_path: Path,
) -> None:
    # A directory without _witchy-bnd4.xml is not a source for bootstrap either.
    source = _make_script_source(tmp_path, "755890_battle", mtime=2_000)
    (source / "_witchy-bnd4.xml").unlink()
    (tmp_path / "data" / "mods" / "speedfog").mkdir(parents=True)

    assert stale_static_mod_scripts(tmp_path) == []


def test_stale_static_mod_scripts_with_no_source_directory(tmp_path: Path) -> None:
    _make_built_script(tmp_path, "755890_battle", mtime=1_000)

    assert stale_static_mod_scripts(tmp_path) == []


def test_write_modengine_config_lists_winter_after_icons(tmp_path: Path) -> None:
    write_modengine_config(
        tmp_path,
        static_mod_enabled=True,
        icons_mod_enabled=True,
        winter_mod_enabled=True,
    )

    content = (tmp_path / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert 'path = "../mods/speedfog-winter"' in content
    assert (
        content.index('name = "speedfog"')
        < content.index('name = "speedfog-icons"')
        < content.index('name = "speedfog-winter"')
        < content.index('name = "fogmod"')
    )


def _populate_winter(
    project_root: Path,
    files: tuple[str, ...] = (
        "material/allmaterial.matbinbnd.dcx",
        "material/allmaterial_dlc02.matbinbnd.dcx",
        "asset/aet/aet007/aet007_045.tpf.dcx",
    ),
) -> None:
    winter = project_root / "data" / "mods" / "speedfog-winter"
    for name in files:
        (winter / name).parent.mkdir(parents=True, exist_ok=True)
        (winter / name).write_bytes(b"x")


def test_package_seed_copies_winter_mod_when_plugin_enabled(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    _populate_winter(project_root)

    package_seed(project_root, seed_dir, winter_enabled=True)

    winter = seed_dir / "mods" / "speedfog-winter"
    assert (winter / "material" / "allmaterial.matbinbnd.dcx").exists()
    assert (winter / "material" / "allmaterial_dlc02.matbinbnd.dcx").exists()
    assert (winter / "asset" / "aet" / "aet007" / "aet007_045.tpf.dcx").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert content.index('name = "speedfog-winter"') < content.index('name = "fogmod"')


def test_package_seed_omits_winter_mod_when_plugin_disabled(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    _populate_winter(project_root)

    package_seed(project_root, seed_dir, winter_enabled=False)

    assert not (seed_dir / "mods" / "speedfog-winter").exists()
    content = (seed_dir / "modengine2" / "config_speedfog.toml").read_text(
        encoding="utf-8"
    )
    assert "speedfog-winter" not in content


def test_package_seed_raises_when_winter_enabled_but_mod_missing(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)

    with pytest.raises(PackagingError, match=r"\[plugin.winter\].*bootstrap"):
        package_seed(project_root, seed_dir, winter_enabled=True)


def test_package_seed_raises_when_winter_enabled_but_mod_empty(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    (project_root / "data" / "mods" / "speedfog-winter").mkdir(parents=True)

    with pytest.raises(PackagingError, match=r"\[plugin.winter\].*bootstrap"):
        package_seed(project_root, seed_dir, winter_enabled=True)


@pytest.mark.parametrize(
    ("present", "named"),
    [
        (
            (
                "material/allmaterial.matbinbnd.dcx",
                "asset/aet/aet007/aet007_045.tpf.dcx",
            ),
            "material/allmaterial_dlc02.matbinbnd.dcx",
        ),
        (
            (
                "material/allmaterial.matbinbnd.dcx",
                "material/allmaterial_dlc02.matbinbnd.dcx",
            ),
            "asset/aet/ texture packs",
        ),
    ],
)
def test_package_seed_raises_when_winter_mod_is_incomplete(
    tmp_path: Path, present: tuple[str, ...], named: str
) -> None:
    project_root = tmp_path / "project"
    seed_dir = tmp_path / "seed"
    _make_packaging_tree(project_root)
    _populate_winter(project_root, present)

    with pytest.raises(PackagingError) as excinfo:
        package_seed(project_root, seed_dir, winter_enabled=True)

    message = str(excinfo.value)
    assert message.startswith("[plugin.winter] is enabled but ")
    assert named in message
    assert "run tools/bootstrap.py (without --no-winter)" in message
    for name in present:
        assert name not in message
    # Checked before copying: nothing of the partial folder reaches the seed.
    assert not (seed_dir / "mods" / "speedfog-winter").exists()


def test_missing_winter_mod_files_lists_everything_for_an_absent_folder(
    tmp_path: Path,
) -> None:
    assert missing_winter_mod_files(tmp_path) == [
        "material/allmaterial.matbinbnd.dcx",
        "material/allmaterial_dlc02.matbinbnd.dcx",
        "asset/aet/ texture packs",
    ]
    _populate_winter(tmp_path)
    assert missing_winter_mod_files(tmp_path) == []


_ICON_CATALOG = """\
[icons]
shield = 60385
banana = 60387

[[goods]]
key = "shield"
icon = "shield"
name = "Shield"
info = "I"
caption = "C"
goods_id = 1450800

[[goods]]
key = "race_item"
icon = "banana"
name = "Race Item"
info = "I"
caption = "C"
goods_id = 1450801
marker = { template = 10600, fields = { effectEndurance = 1 } }

[[item]]
key = "banana"
goods = "race_item"
icon = "banana"
name = "Banana"
duration_s = 30
"""

_ICON_PNGS = {
    "halloween_icon_pumpkin_seed.png": (60383, b"seed"),
    "race_items_icon_shield.png": (60385, b"shield"),
    "race_items_icon_banana.png": (60387, b"banana"),
}

_ICON_RECORD = "data/mods/speedfog-icons.inputs.json"


def _make_icon_tree(root: Path, *, built: bool = True, record: bool = True) -> Path:
    """An icons overlay built from the catalog and PNGs next to it.

    Every source is dated before the overlay, so nothing here looks stale by
    date: a test that expects a problem gets it from the contents. Returns the
    plugins folder.
    """
    plugins = root / "data" / "plugins"
    plugins.mkdir(parents=True)
    sources = [plugins / "race_items.toml"]
    sources[0].write_text(_ICON_CATALOG, encoding="utf-8")
    for name, (_, data) in _ICON_PNGS.items():
        sources.append(plugins / name)
        sources[-1].write_bytes(data)
    for source in sources:
        os.utime(source, (1_000, 1_000))
    if built:
        tpf = root / "data/mods/speedfog-icons/menu/hi/05_dummy.tpf.dcx"
        tpf.parent.mkdir(parents=True)
        tpf.write_bytes(b"x")
        os.utime(tpf, (2_000, 2_000))
    if record:
        icons = [
            {
                "icon_id": icon_id,
                "png": name,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            for name, (icon_id, data) in _ICON_PNGS.items()
        ]
        (root / _ICON_RECORD).write_text(json.dumps({"icons": icons}))
    return plugins


def _stale_icons(root: Path) -> list[str]:
    return stale_icon_overlay(root, halloween_enabled=True, race_items_enabled=True)


def test_stale_icon_overlay_flags_race_items_enabled_but_overlay_not_built(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path, built=False, record=False)

    problems = stale_icon_overlay(
        tmp_path, halloween_enabled=False, race_items_enabled=True
    )

    assert len(problems) == 1
    assert "speedfog-icons" in problems[0]
    assert "missing" in problems[0]


def test_stale_icon_overlay_accepts_an_overlay_built_from_the_current_sources(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path)
    assert _stale_icons(tmp_path) == []
    # Neither plugin enabled: a missing overlay is nobody's problem.
    bare = tmp_path / "bare"
    bare.mkdir()
    assert (
        stale_icon_overlay(bare, halloween_enabled=False, race_items_enabled=False)
        == []
    )


def test_stale_icon_overlay_ignores_a_catalog_edit_that_leaves_the_icons_alone(
    tmp_path: Path,
) -> None:
    # The 2026-11-20 case: the Hunter's duration changed after the bootstrap.
    plugins = _make_icon_tree(tmp_path)
    catalog = plugins / "race_items.toml"
    catalog.write_text(
        _ICON_CATALOG.replace("duration_s = 30", "duration_s = 15"), encoding="utf-8"
    )
    # Every source is now dated after the overlay (a branch switch does that).
    for source in plugins.iterdir():
        os.utime(source, (3_000, 3_000))

    assert _stale_icons(tmp_path) == []


def test_stale_icon_overlay_flags_a_png_that_changed_whatever_its_date(
    tmp_path: Path,
) -> None:
    plugins = _make_icon_tree(tmp_path)
    banana = plugins / "race_items_icon_banana.png"
    banana.write_bytes(b"a new drawing")
    os.utime(banana, (1_000, 1_000))

    problems = _stale_icons(tmp_path)

    assert len(problems) == 1
    assert "race_items_icon_banana.png" in problems[0]
    assert "changed" in problems[0]


def test_stale_icon_overlay_flags_a_png_that_is_gone(tmp_path: Path) -> None:
    plugins = _make_icon_tree(tmp_path)
    (plugins / "halloween_icon_pumpkin_seed.png").unlink()

    problems = _stale_icons(tmp_path)

    assert len(problems) == 1
    assert "halloween_icon_pumpkin_seed.png" in problems[0]
    assert "gone" in problems[0]


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        pytest.param(
            [("banana = 60387", "banana = 60388")],
            ["race_items_icon_banana.png", "60387", "60388"],
            id="an icon id changed",
        ),
        pytest.param(
            [
                ("banana = 60387", "banana = 60387\nhunter = 60406"),
                (
                    'goods = "race_item"\nicon = "banana"',
                    'goods = "race_item"\nicon = "hunter"',
                ),
            ],
            ["race_items_icon_hunter.png", "60406", "lacks"],
            id="an icon the overlay does not hold",
        ),
        pytest.param(
            [('icon = "banana"', 'icon = "shield"')],
            ["race_items_icon_banana.png", "no longer uses"],
            id="an icon the catalog no longer uses",
        ),
    ],
)
def test_stale_icon_overlay_flags_a_catalog_edit_that_changes_the_icons(
    tmp_path: Path, edits: list[tuple[str, str]], expected: list[str]
) -> None:
    plugins = _make_icon_tree(tmp_path)
    catalog = plugins / "race_items.toml"
    text = _ICON_CATALOG
    for old, new in edits:
        assert old in text
        text = text.replace(old, new)
    catalog.write_text(text, encoding="utf-8")
    os.utime(catalog, (1_000, 1_000))

    problems = _stale_icons(tmp_path)

    assert len(problems) == 1
    for fragment in expected:
        assert fragment in problems[0]


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(None, id="absent"),
        pytest.param("not json", id="not json"),
        pytest.param('{"icons": [{"png": 1}]}', id="wrong shape"),
        pytest.param('{"textures": []}', id="no icons key"),
        pytest.param(
            '{"icons": [{"icon_id": 60387, "png": 1, "sha256": "x"}]}',
            id="png not a string",
        ),
        pytest.param(
            '{"icons": [{"icon_id": "60387", "png": "a.png", "sha256": "x"}]}',
            id="icon id not an integer",
        ),
        pytest.param(
            '{"icons": [{"icon_id": 60387, "png": "../a.png", "sha256": "x"}]}',
            id="png not a bare file name",
        ),
    ],
)
def test_stale_icon_overlay_flags_an_overlay_without_a_usable_inputs_record(
    tmp_path: Path, record: str | None
) -> None:
    # An overlay built before the record existed, or whose build did not finish.
    _make_icon_tree(tmp_path, record=False)
    if record is not None:
        (tmp_path / _ICON_RECORD).write_text(record)

    problems = _stale_icons(tmp_path)

    assert len(problems) == 1
    assert "speedfog-icons.inputs.json" in problems[0]
    # A bootstrap alone reruns the published builder: the way out is named.
    assert "republish" in problems[0]


def test_stale_icon_overlay_reports_a_catalog_it_cannot_read(tmp_path: Path) -> None:
    plugins = _make_icon_tree(tmp_path)
    catalog = plugins / "race_items.toml"
    catalog.write_text("[icons]\nshield = 1\n", encoding="utf-8")
    os.utime(catalog, (1_000, 1_000))

    problems = _stale_icons(tmp_path)

    assert len(problems) == 1
    assert "race_items.toml" in problems[0]


_GIFT_PNG = "winter_icon_gift.png"
_GIFT_ICON_ID = 60415


def _add_gift_icon(root: Path, *, record: bool = True) -> None:
    """The real gifts catalogue and its icon PNG, listed in the record or not."""
    plugins = root / "data" / "plugins"
    catalog = plugins / "winter_gifts.toml"
    catalog.write_text(
        (
            Path(__file__).resolve().parent.parent / "data/plugins/winter_gifts.toml"
        ).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    png = plugins / _GIFT_PNG
    png.write_bytes(b"gift")
    for source in (catalog, png):
        os.utime(source, (1_000, 1_000))
    if record:
        path = root / _ICON_RECORD
        data = json.loads(path.read_text())
        data["icons"].append(
            {
                "icon_id": _GIFT_ICON_ID,
                "png": _GIFT_PNG,
                "sha256": hashlib.sha256(b"gift").hexdigest(),
            }
        )
        path.write_text(json.dumps(data))


def _stale_icons_with_gifts(root: Path) -> list[str]:
    return stale_icon_overlay(
        root,
        halloween_enabled=False,
        race_items_enabled=False,
        winter_gifts_enabled=True,
    )


def test_stale_icon_overlay_accepts_an_overlay_holding_the_gift_icon(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path)
    _add_gift_icon(tmp_path)
    assert _stale_icons_with_gifts(tmp_path) == []


def test_stale_icon_overlay_flags_a_missing_gift_icon(tmp_path: Path) -> None:
    _make_icon_tree(tmp_path)
    _add_gift_icon(tmp_path, record=False)

    problems = _stale_icons_with_gifts(tmp_path)

    assert len(problems) == 1
    assert _GIFT_PNG in problems[0]
    assert str(_GIFT_ICON_ID) in problems[0]
    assert "lacks" in problems[0]


def test_stale_icon_overlay_ignores_the_gift_icon_when_gifts_are_off(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path)
    _add_gift_icon(tmp_path, record=False)

    assert _stale_icons(tmp_path) == []


def _add_winter_theme_icons(root: Path, *, record: bool = True) -> None:
    """The winter theme icon PNGs, listed in the record or not."""
    plugins = root / "data" / "plugins"
    for png in WINTER_THEME_ICONS:
        (plugins / png).write_bytes(png.encode())
        os.utime(plugins / png, (1_000, 1_000))
    if record:
        path = root / _ICON_RECORD
        data = json.loads(path.read_text())
        data["icons"].extend(
            {
                "icon_id": icon_id,
                "png": png,
                "sha256": hashlib.sha256(png.encode()).hexdigest(),
            }
            for png, icon_id in WINTER_THEME_ICONS.items()
        )
        path.write_text(json.dumps(data))


def _stale_icons_with_winter(root: Path) -> list[str]:
    return stale_icon_overlay(
        root, halloween_enabled=False, race_items_enabled=False, winter_enabled=True
    )


def test_stale_icon_overlay_accepts_an_overlay_holding_the_winter_theme_icons(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path)
    _add_winter_theme_icons(tmp_path)
    assert _stale_icons_with_winter(tmp_path) == []


def test_stale_icon_overlay_flags_missing_winter_theme_icons(tmp_path: Path) -> None:
    # An overlay built before the winter theme had icons.
    _make_icon_tree(tmp_path)
    _add_winter_theme_icons(tmp_path, record=False)

    problems = _stale_icons_with_winter(tmp_path)

    assert len(problems) == len(WINTER_THEME_ICONS)
    for problem, (png, icon_id) in zip(
        problems, sorted(WINTER_THEME_ICONS.items()), strict=True
    ):
        assert png in problem
        assert str(icon_id) in problem
        assert "lacks" in problem
        assert "the winter theme" in problem


def test_stale_icon_overlay_flags_a_winter_theme_icon_under_another_id(
    tmp_path: Path,
) -> None:
    _make_icon_tree(tmp_path)
    _add_winter_theme_icons(tmp_path)
    record = tmp_path / _ICON_RECORD
    data = json.loads(record.read_text())
    png, icon_id = next(iter(WINTER_THEME_ICONS.items()))
    for entry in data["icons"]:
        if entry["png"] == png:
            entry["icon_id"] = icon_id + 100
    record.write_text(json.dumps(data))

    problems = _stale_icons_with_winter(tmp_path)

    assert len(problems) == 1
    assert png in problems[0]
    assert f"the winter theme says {icon_id}" in problems[0]


def test_stale_icon_overlay_ignores_the_winter_theme_icons_when_winter_is_off(
    tmp_path: Path,
) -> None:
    # Held but not wanted is no "no longer uses" problem for a seed without winter.
    _make_icon_tree(tmp_path)
    _add_winter_theme_icons(tmp_path)
    assert _stale_icons(tmp_path) == []


def test_winter_theme_icons_match_the_csharp_ones() -> None:
    # ItemIconPatcher ships these PNGs under these ids, WinterPlugin repoints
    # the goods to the ids: the Python copy must name the same pairs.
    root = Path(__file__).resolve().parent.parent
    ids = (root / "writer/FogModWrapper.Core/SpeedFogIds.cs").read_text(
        encoding="utf-8"
    )
    patcher = (root / "writer/StaticModBuilder/ItemIconPatcher.cs").read_text(
        encoding="utf-8"
    )
    pairs = dict(
        re.findall(
            r"\(SpeedFogIds\.(Winter\w+Icon), \"(winter_icon_\w+\.png)\"\)", patcher
        )
    )
    assert sorted(pairs.values()) == sorted(WINTER_THEME_ICONS)
    for constant, png in pairs.items():
        match = re.search(rf"\b{constant}\s*=\s*(\d+)", ids)
        assert match and int(match.group(1)) == WINTER_THEME_ICONS[png]
        assert (root / "data" / "plugins" / png).is_file()
