"""Merge FogModWrapper's relay_music.json into graph.json's relay block.

FogModWrapper reads each boss's music from the seed's compiled events, so
the table only exists after the build. It writes it to a side file, and this
module folds it into the graph's ``relay`` block (``relay.music``) once the
build returns, as ``speedfog.relay_loot`` does for the boss loot.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from speedfog.constants import (
    RELAY_MUSIC_FLAG_BASE,
    RELAY_MUSIC_FLAG_COUNT,
    RELAY_MUSIC_HEAT_FLAG_1,
    RELAY_MUSIC_HEAT_FLAG_2,
)


class RelayMusicError(Exception):
    """The relay boss music cannot be merged into graph.json."""


def _boss_flags(graph: dict[str, Any]) -> set[int]:
    """The ``defeat_flag`` of every node of the graph, the final boss included."""
    nodes = graph.get("nodes")
    if not isinstance(nodes, dict):
        return set()
    flags: set[int] = set()
    for node in nodes.values():
        flag = node.get("defeat_flag") if isinstance(node, dict) else None
        if isinstance(flag, int) and not isinstance(flag, bool) and flag > 0:
            flags.add(flag)
    return flags


def remove_relay_music(music_path: Path) -> None:
    """Delete the side file when it exists.

    Raises:
        RelayMusicError: the file exists and cannot be deleted.
    """
    try:
        music_path.unlink(missing_ok=True)
    except OSError as e:
        raise RelayMusicError(f"cannot delete {music_path.name}: {e}") from e


def patch_graph_relay_music(graph_path: Path, music_path: Path) -> int:
    """Set ``relay.music`` in graph.json from the side file, then delete it.

    Returns the number of bosses merged. A boss of the graph without an entry
    is accepted: the build found no music for it.

    Raises:
        RelayMusicError: the side file is missing, unreadable or malformed
            (``heat_flags`` other than the plugin's two, ``bosses`` no object,
            a ``flag`` outside the music flag range, ``heat_up_flags`` not a
            list of at most two flags above 0), graph.json is unreadable or
            has no relay block, a key is not the defeat flag of a node of the
            graph, or a file cannot be written or deleted.
    """
    if not music_path.is_file():
        raise RelayMusicError(
            f"{music_path.name} not found: FogModWrapper did not write the relay boss music"
        )
    try:
        music: Any = json.loads(music_path.read_text(encoding="utf-8"))
    except OSError as e:
        raise RelayMusicError(f"cannot read {music_path.name}: {e}") from e
    except ValueError as e:
        raise RelayMusicError(f"{music_path.name} is not valid JSON: {e}") from e
    if not isinstance(music, dict):
        raise RelayMusicError(f"{music_path.name} must be a JSON object")

    heat_flags = [RELAY_MUSIC_HEAT_FLAG_1, RELAY_MUSIC_HEAT_FLAG_2]
    if music.get("heat_flags") != heat_flags:
        raise RelayMusicError(
            f"{music_path.name}: heat_flags {music.get('heat_flags')!r} "
            f"is not {heat_flags}"
        )
    bosses = music.get("bosses")
    if not isinstance(bosses, dict):
        raise RelayMusicError(f"{music_path.name}: bosses must be a JSON object")
    flag_end = RELAY_MUSIC_FLAG_BASE + RELAY_MUSIC_FLAG_COUNT
    for key, boss in bosses.items():
        flag = boss.get("flag") if isinstance(boss, dict) else None
        if (
            not isinstance(flag, int)
            or isinstance(flag, bool)
            or not RELAY_MUSIC_FLAG_BASE <= flag < flag_end
        ):
            raise RelayMusicError(
                f"relay music {key}: flag {flag!r} is outside "
                f"[{RELAY_MUSIC_FLAG_BASE}, {flag_end})"
            )
        heat_up = boss.get("heat_up_flags")
        if (
            not isinstance(heat_up, list)
            or len(heat_up) > 2
            or not all(
                isinstance(f, int) and not isinstance(f, bool) and f > 0
                for f in heat_up
            )
        ):
            raise RelayMusicError(
                f"relay music {key}: heat_up_flags {heat_up!r} is not a list "
                "of at most two flags above 0"
            )

    try:
        with open(graph_path, encoding="utf-8") as f:
            graph: Any = json.load(f)
    except OSError as e:
        raise RelayMusicError(f"cannot read {graph_path.name}: {e}") from e
    except ValueError as e:
        raise RelayMusicError(f"{graph_path.name} is not valid JSON: {e}") from e
    if not isinstance(graph, dict):
        raise RelayMusicError(f"{graph_path.name} must be a JSON object")
    relay = graph.get("relay")
    if not isinstance(relay, dict):
        raise RelayMusicError(
            f"{graph_path.name} has no relay block to merge the music into"
        )

    excess = sorted(bosses.keys() - {str(flag) for flag in _boss_flags(graph)})
    if excess:
        raise RelayMusicError(
            f"{music_path.name} has music for bosses {graph_path.name} does not "
            f"have: [{', '.join(excess)}]"
        )

    relay["music"] = music
    try:
        with open(graph_path, "w", encoding="utf-8") as f:
            json.dump(graph, f, indent=2)
    except OSError as e:
        raise RelayMusicError(f"cannot write {graph_path.name}: {e}") from e

    remove_relay_music(music_path)
    return len(bosses)
