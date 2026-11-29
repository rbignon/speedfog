"""Final package assembly for generated SpeedFog seeds."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from speedfog.race_items import load_race_items_catalog
from speedfog.winter_gifts import load_winter_gifts_catalog


class PackagingError(RuntimeError):
    """Raised when bootstrap-managed packaging assets are missing."""


STATIC_MOD_SCRIPT_SUFFIX = "-luabnd-dcx"


def stale_static_mod_scripts(project_root: Path) -> list[str]:
    """Built static mod scripts that are missing or older than their source.

    tools/bootstrap.py repacks every WitchyBND-unpacked directory
    data/mods-src/speedfog/script/<name>-luabnd-dcx/ (the one with a
    _witchy-bnd4.xml manifest) into data/mods/speedfog/script/<name>.luabnd.dcx,
    and a seed ships the built file: a script edited after the last
    bootstrap would run stale in game with nothing to show for it. One
    message per such script, relative to project_root. Nothing to compare
    when data/mods/speedfog/ does not exist (bootstrap never run:
    package_seed notes that case and builds the seed without it) or when
    there is no source to repack.
    """
    static_mod = project_root / "data" / "mods" / "speedfog"
    script_src = project_root / "data" / "mods-src" / "speedfog" / "script"
    if not static_mod.is_dir() or not script_src.is_dir():
        return []
    problems: list[str] = []
    for source in sorted(script_src.iterdir()):
        if (
            not source.is_dir()
            or not source.name.endswith(STATIC_MOD_SCRIPT_SUFFIX)
            or not (source / "_witchy-bnd4.xml").is_file()
        ):
            continue
        name = source.name[: -len(STATIC_MOD_SCRIPT_SUFFIX)] + ".luabnd.dcx"
        built = static_mod / "script" / name
        source_mtime = max(
            path.stat().st_mtime for path in source.rglob("*") if path.is_file()
        )
        rel_built = built.relative_to(project_root).as_posix()
        rel_source = source.relative_to(project_root).as_posix()
        if not built.is_file():
            problems.append(f"{rel_built} not built from {rel_source}/")
        elif built.stat().st_mtime < source_mtime:
            problems.append(f"{rel_built} is older than its source {rel_source}/")
    return problems


RACE_ITEM_ICON_PREFIX = "race_items_icon_"

# The winter theme icons (Golden Seed, Sacred Tear), {png: icon id}: the ones
# ItemIconPatcher ships and WinterPlugin repoints the goods to
# (SpeedFogIds.WinterGoldenSeedIcon and WinterSacredTearIcon).
WINTER_THEME_ICONS = {
    "winter_icon_snowman_seed.png": 60416,
    "winter_icon_sparkling_tear.png": 60417,
}


def icon_overlay_inputs_path(overlay: Path) -> Path:
    """The inputs record ItemIconPatcher writes next to the icons overlay."""
    return overlay.with_name(overlay.name + ".inputs.json")


def _built_icon_inputs(record: Path) -> dict[str, tuple[int, str]] | None:
    """{png: (icon id, sha256)} from the overlay's inputs record, None when unusable.

    Unusable: missing, not JSON, or not a list of entries each with an integer
    icon id, a SHA-256 string and a PNG that is a bare file name.
    """
    try:
        entries = json.loads(record.read_text(encoding="utf-8"))["icons"]
        built = {entry["png"]: (entry["icon_id"], entry["sha256"]) for entry in entries}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for png, (icon_id, sha256) in built.items():
        if not (
            isinstance(png, str)
            and png
            and Path(png).name == png
            and isinstance(icon_id, int)
            and isinstance(sha256, str)
        ):
            return None
    return built


def stale_icon_overlay(
    project_root: Path,
    *,
    halloween_enabled: bool,
    race_items_enabled: bool,
    winter_enabled: bool = False,
    winter_gifts_enabled: bool = False,
) -> list[str]:
    """The icons overlay is missing or built from other inputs, when one is needed.

    tools/bootstrap.py (ItemIconPatcher) builds data/mods/speedfog-icons from
    data/plugins/halloween_icon_*.png, race_items_icon_*.png, the winter
    gift icon (winter_gifts.toml [icon]) and the winter theme icons
    (WINTER_THEME_ICONS), the race item icons and their ids being the ones the
    goods and items of race_items.toml use. A host that has not re-run
    bootstrap since one of them changed would ship stale placeholders or no
    icons, with nothing to show for it.

    ItemIconPatcher records what it built from in the sibling
    speedfog-icons.inputs.json (icon id, PNG name and SHA-256 per icon), and
    the comparison is on those contents: a catalog edit that leaves the icons
    alone (a duration, a text) or a file merely rewritten (a branch switch) is
    not a stale overlay. One message per difference, relative to
    project_root. Nothing to check when none of the Halloween plugin, the race
    items plugin and the winter plugin is enabled.
    """
    if not (
        halloween_enabled
        or race_items_enabled
        or winter_enabled
        or winter_gifts_enabled
    ):
        return []
    plugins = project_root / "data" / "plugins"
    overlay = project_root / "data" / "mods" / "speedfog-icons"
    record = icon_overlay_inputs_path(overlay)
    catalog = plugins / "race_items.toml"

    def rel(path: Path) -> str:
        return path.relative_to(project_root).as_posix()

    if not overlay.is_dir() or not any(p.is_file() for p in overlay.rglob("*")):
        return [f"{rel(overlay)}/ is missing or empty (icons overlay not built)"]
    built = _built_icon_inputs(record)
    if built is None:
        # A bootstrap alone reruns the published StaticModBuilder as it is.
        return [
            f"{rel(record)} is missing or unreadable: {rel(overlay)}/ comes "
            "from a StaticModBuilder published before the record existed "
            "(republish it first, see docs/plugins/race-items.md), or its "
            "build did not finish"
        ]
    try:
        race_items = load_race_items_catalog(catalog)
    except (OSError, ValueError) as error:
        return [f"the race items catalog ({rel(catalog)}) cannot be loaded: {error}"]

    problems: list[str] = []
    for png, (_, sha256) in sorted(built.items()):
        source = plugins / png
        if not source.is_file():
            problems.append(f"{rel(source)} is gone since {rel(overlay)}/ was built")
            continue
        with source.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha256:
                problems.append(
                    f"{rel(source)} changed since {rel(overlay)}/ was built"
                )

    wanted = {
        f"{RACE_ITEM_ICON_PREFIX}{entry['icon']}.png": entry["icon_id"]
        for entry in (*race_items["goods"].values(), *race_items["items"].values())
    }
    # Who uses each wanted icon, for the messages.
    users = dict.fromkeys(wanted, rel(catalog))
    if winter_enabled:
        wanted.update(WINTER_THEME_ICONS)
        users.update(dict.fromkeys(WINTER_THEME_ICONS, "the winter theme"))
    gift_catalog = plugins / "winter_gifts.toml"
    gift_png: str | None = None
    if winter_gifts_enabled:
        try:
            gifts = load_winter_gifts_catalog(gift_catalog)
        except (OSError, ValueError) as error:
            return [
                f"the winter gifts catalog ({rel(gift_catalog)}) cannot be "
                f"loaded: {error}"
            ]
        gift_png = gifts.icon_png
        wanted[gift_png] = gifts.icon_id
        users[gift_png] = rel(gift_catalog)
    held = {
        png: icon_id
        for png, (icon_id, _) in built.items()
        if png.startswith(RACE_ITEM_ICON_PREFIX)
        or png == gift_png
        or (winter_enabled and png in WINTER_THEME_ICONS)
    }
    for png in sorted(wanted.keys() | held.keys()):
        if png not in held:
            problems.append(
                f"{rel(overlay)}/ lacks {png} (icon id {wanted[png]}), which "
                f"{users[png]} uses"
            )
        elif png not in wanted:
            problems.append(
                f"{rel(overlay)}/ holds {png}, which {rel(catalog)} no longer uses"
            )
        elif held[png] != wanted[png]:
            problems.append(
                f"{rel(overlay)}/ has {png} under icon id {held[png]}, "
                f"{users[png]} says {wanted[png]}"
            )
    return problems


def write_modengine_config(
    output_dir: Path,
    *,
    item_randomizer_enabled: bool = False,
    include_crash_fix: bool = False,
    static_mod_enabled: bool = False,
    icons_mod_enabled: bool = False,
    winter_mod_enabled: bool = False,
) -> Path:
    """Write the ModEngine 2 TOML config consumed by the launcher.

    The config lives next to the ModEngine 2 binaries to avoid polluting the
    seed root, so paths are expressed relative to the modengine2/ directory.
    """
    config_dir = output_dir / "modengine2"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "config_speedfog.toml"

    # Backslashes are doubled so that the TOML parser yields "..\lib\X.dll"
    # before the value reaches ModEngine 2. The resulting path is resolved
    # against the config file's parent directory by the loader, so the .dll
    # next to the seed at <seed>/lib/ is reachable from <seed>/modengine2/.
    external_dlls: list[str] = []
    if include_crash_fix:
        external_dlls.append(r"..\\lib\\RandomizerCrashFix.dll")
    if item_randomizer_enabled:
        external_dlls.append(r"..\\lib\\RandomizerHelper.dll")

    if external_dlls:
        dlls_inner = ",\n    ".join(f'"{path}"' for path in external_dlls)
        dlls_block = f"external_dlls = [\n    {dlls_inner},\n]"
    else:
        dlls_block = "external_dlls = []"

    # ModEngine 2 loads mods in declaration order; first wins. The static
    # speedfog mod goes first so its files beat per-seed output, and fogmod
    # stays ahead of itemrando so fog gate edits override the randomizer.
    mods_lines: list[str] = []
    if static_mod_enabled:
        mods_lines.append(
            '    { enabled = true, name = "speedfog", path = "../mods/speedfog" }'
        )
    if icons_mod_enabled:
        mods_lines.append(
            '    { enabled = true, name = "speedfog-icons",'
            ' path = "../mods/speedfog-icons" }'
        )
    if winter_mod_enabled:
        mods_lines.append(
            '    { enabled = true, name = "speedfog-winter",'
            ' path = "../mods/speedfog-winter" }'
        )
    mods_lines.append(
        '    { enabled = true, name = "fogmod", path = "../mods/fogmod" }'
    )
    if item_randomizer_enabled:
        mods_lines.append(
            '    { enabled = true, name = "itemrando", path = "../mods/itemrando" }'
        )
    mods_block = ",\n".join(mods_lines)

    config_path.write_text(
        f"""# SpeedFog ModEngine 2 Configuration
# Auto-generated, do not edit manually

[modengine]
debug = false
{dlls_block}

[extension.mod_loader]
enabled = true
loose_params = false
mods = [
{mods_block}
]
""",
        encoding="utf-8",
    )
    return config_path


def copy_packaging_assets(
    project_root: Path,
    output_dir: Path,
    *,
    item_randomizer_enabled: bool = False,
) -> None:
    """Copy the bootstrap-managed packaging tree into a seed directory."""
    packaging_dir = project_root / "data" / "packaging"
    _validate_packaging_assets(packaging_dir, item_randomizer_enabled)

    for src in packaging_dir.iterdir():
        dest = output_dir / src.name
        if src.is_dir():
            shutil.copytree(src, dest, dirs_exist_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)


def _copy_optional_mod(
    project_root: Path, seed_dir: Path, name: str, label: str
) -> bool:
    """Copy data/mods/<name>/ into the seed if it exists and is non-empty.

    Shared by the speedfog static mod and speedfog-icons overlay blocks
    in package_seed: both must skip registering an empty/missing mod
    directory with ModEngine 2. Returns whether the mod was found and
    copied.
    """
    mod_dir = project_root / "data" / "mods" / name
    enabled = mod_dir.is_dir() and any(f.is_file() for f in mod_dir.rglob("*"))
    if enabled:
        shutil.copytree(mod_dir, seed_dir / "mods" / name, dirs_exist_ok=True)
        print(f"Copied {label} from data/mods/{name}/")
    return enabled


WINTER_MOD_BINDERS = (
    "material/allmaterial.matbinbnd.dcx",
    "material/allmaterial_dlc02.matbinbnd.dcx",
)


def missing_winter_mod_files(project_root: Path) -> list[str]:
    """What data/mods/speedfog-winter/ lacks to be a complete winter build.

    StaticModBuilder moves a finished build into place, so a complete folder
    holds both material binders and the texture packs under asset/aet/. One
    entry per missing binder, plus "asset/aet/ texture packs" when no file is
    under asset/aet/, all relative to the winter folder; empty when complete.
    """
    winter = project_root / "data" / "mods" / "speedfog-winter"
    missing = [
        binder for binder in WINTER_MOD_BINDERS if not (winter / binder).is_file()
    ]
    textures = winter / "asset" / "aet"
    if not any(path.is_file() for path in textures.rglob("*")):
        missing.append("asset/aet/ texture packs")
    return missing


def package_seed(
    project_root: Path,
    seed_dir: Path,
    *,
    item_randomizer_enabled: bool = False,
    item_randomizer_dir: Path | None = None,
    halloween_enabled: bool = False,
    race_items_enabled: bool = False,
    winter_enabled: bool = False,
    winter_gifts_enabled: bool = False,
) -> None:
    """Assemble the static mod, ModEngine 2, launcher, DLLs, and config."""
    print()
    print("=== Packaging SpeedFog Mod ===")

    copy_packaging_assets(
        project_root,
        seed_dir,
        item_randomizer_enabled=item_randomizer_enabled,
    )
    print("Copied packaging assets from data/packaging/")

    static_mod_enabled = _copy_optional_mod(
        project_root, seed_dir, "speedfog", "static mod"
    )
    if not static_mod_enabled:
        print(
            "Note: data/mods/speedfog/ not found (bootstrap not run or skipped),"
            " building seed without static patches"
        )

    # The icons overlay holds the Halloween, race item and winter icons in ONE
    # 05_dummy.tpf.dcx (ModEngine 2 keeps the first copy of a file, so two
    # overlays would hide each other's icons). It is only shipped when a plugin
    # that needs it is enabled AND the overlay was actually built at bootstrap
    # (mirrors static_mod_enabled above: a disabled plugin, or a bootstrap run
    # without it, must not register an empty/missing mod directory with
    # ModEngine 2).
    icons_mod_enabled = (
        halloween_enabled
        or race_items_enabled
        or winter_enabled
        or winter_gifts_enabled
    ) and _copy_optional_mod(project_root, seed_dir, "speedfog-icons", "icons overlay")

    # Unlike the icons overlay (silently omitted), a winter seed without
    # its static mod, or with part of it, would play as a plain or half-white
    # seed, so it is an error, checked before anything is copied.
    if winter_enabled:
        missing = missing_winter_mod_files(project_root)
        if missing:
            raise PackagingError(
                "[plugin.winter] is enabled but data/mods/speedfog-winter/ is "
                f"missing or incomplete (no {', '.join(missing)}): run "
                "tools/bootstrap.py (without --no-winter)"
            )
    winter_mod_enabled = winter_enabled and _copy_optional_mod(
        project_root, seed_dir, "speedfog-winter", "winter mod"
    )

    if item_randomizer_enabled and item_randomizer_dir is not None:
        helper_config = item_randomizer_dir / "RandomizerHelper_config.ini"
        if helper_config.exists():
            lib_dir = seed_dir / "lib"
            lib_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(helper_config, lib_dir / "RandomizerHelper_config.ini")
            print("Copied RandomizerHelper_config.ini to lib/")

    write_modengine_config(
        seed_dir,
        item_randomizer_enabled=item_randomizer_enabled,
        include_crash_fix=(
            item_randomizer_enabled
            and (seed_dir / "lib" / "RandomizerCrashFix.dll").exists()
        ),
        static_mod_enabled=static_mod_enabled,
        icons_mod_enabled=icons_mod_enabled,
        winter_mod_enabled=winter_mod_enabled,
    )
    print("Generated modengine2/config_speedfog.toml")

    print()
    print("=== SpeedFog mod ready! ===")
    print(f"To play: double-click {seed_dir / 'launch_speedfog.bat'}")


def _validate_packaging_assets(
    packaging_dir: Path,
    item_randomizer_enabled: bool,
) -> None:
    required = [
        packaging_dir / "launch_speedfog.bat",
        packaging_dir / "recovery.bat",
        packaging_dir / "backups" / "config.ini",
        packaging_dir / "backups" / "launch_helper.ps1",
        packaging_dir / "backups" / "resolve_game_path.ps1",
        packaging_dir / "backups" / "backup_daemon.ps1",
        packaging_dir / "backups" / "backup_store.ps1",
        packaging_dir / "backups" / "recovery.ps1",
        packaging_dir / "modengine2" / "modengine2_launcher.exe",
    ]
    if item_randomizer_enabled:
        required.append(packaging_dir / "lib" / "RandomizerCrashFix.dll")
        required.append(packaging_dir / "lib" / "RandomizerHelper.dll")

    missing = [path for path in required if not path.exists()]
    if missing:
        rel = "\n".join(
            f"  - {path.relative_to(packaging_dir.parent)}" for path in missing
        )
        raise PackagingError(
            "Packaging assets are missing. Run tools/bootstrap.py before speedfog.\n"
            f"{rel}"
        )
