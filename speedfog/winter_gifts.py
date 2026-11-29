"""Winter gifts catalogue loader and per-entrance draw.

The catalogue (data/plugins/winter_gifts.toml) is read here to draw, per seed,
the gift waiting behind each forward fog gate; the plan goes to graph.json.
The C# winter gifts plugin reads the same TOML for the regulation rows, EMEVD
events and texts. See docs/plugins/winter.md.
"""

from __future__ import annotations

import math
import random
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from speedfog.constants import INTERMEDIATE_CLUSTER_TYPES

# Reserved ranges, mirrored from SpeedFogIds.cs (checked by the tests).
WINTER_GIFT_GOODS_ID = 1450900
WINTER_GIFT_MAX_KINDS = 50
WINTER_GIFT_EFFECT_ID_MIN = 1451000
WINTER_GIFT_EFFECT_ID_MAX = 1451099
WINTER_GIFT_ICON_ID = 60415

KINDS = {"bonus", "malus", "neutral"}
# The gifts behind the start's exits and into the final boss are of this
# kind: the first gift a racer opens shows that opening the next ones can pay
# off, and the last one helps the final fight instead of spoiling it.
FORCED_GIFT_KIND = "bonus"
# The effective types (graph_export.effective_type) of an entered cluster, for
# a gift's `clusters`: the end node is "final_boss" whatever its cluster.
FINAL_CLUSTER_TYPE = "final_boss"
GIFT_CLUSTER_TYPES = (*INTERMEDIATE_CLUSTER_TYPES, FINAL_CLUSTER_TYPE)
EXTRAS = {"darkness"}

_TOP_KEYS = {"icon", "goods", "gift"}
_ICON_KEYS = {"id", "png"}
_GOODS_KEYS = {
    "id",
    "name",
    "info",
    "caption",
    "fr_name",
    "fr_info",
    "fr_caption",
}
_GIFT_KEYS = {
    "key",
    "name",
    "fr_name",
    "kind",
    "weight",
    "duration",
    "reveal",
    "fr_reveal",
    "effect",
    "extra",
    "clusters",
}
_EFFECT_KEYS = {"id", "template", "fields"}


@dataclass(frozen=True)
class WinterGift:
    key: str
    name: str
    kind: str
    weight: int
    duration: str | float
    effect_id: int | None
    extra: str | None
    # The effective cluster types an entrance can lead to for this gift to be
    # drawn there; every type when the catalogue gives none.
    clusters: frozenset[str] = frozenset(GIFT_CLUSTER_TYPES)


@dataclass(frozen=True)
class WinterGiftsCatalog:
    icon_id: int
    icon_png: str
    goods_id: int
    gifts: tuple[WinterGift, ...]

    def by_key(self, key: str) -> WinterGift:
        for gift in self.gifts:
            if gift.key == key:
                return gift
        raise KeyError(f"winter_gifts: unknown gift key '{key}'")


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _check_keys(table: dict[str, Any], allowed: set[str], where: str) -> None:
    for key in table:
        if key not in allowed:
            raise ValueError(f"winter_gifts: {where}: unknown key '{key}'")


def _table(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ValueError(f"winter_gifts: missing [{name}] table")
    return value


def _int(entry: dict[str, Any], field: str, where: str) -> int:
    if field not in entry:
        raise ValueError(f"winter_gifts: {where}: missing field '{field}'")
    value = entry[field]
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"winter_gifts: {where}: '{field}' must be an integer")
    if not -(2**31) <= value < 2**31:
        raise ValueError(f"winter_gifts: {where}: '{field}' is out of range")
    return value


def _str(entry: dict[str, Any], field: str, where: str) -> str:
    if field not in entry:
        raise ValueError(f"winter_gifts: {where}: missing field '{field}'")
    value = entry[field]
    if not isinstance(value, str) or not value:
        raise ValueError(f"winter_gifts: {where}: '{field}' must be a non-empty string")
    return value


def _duration(entry: dict[str, Any], where: str) -> str | float:
    if "duration" not in entry:
        raise ValueError(f"winter_gifts: {where}: missing field 'duration'")
    value = entry["duration"]
    if isinstance(value, str):
        if value in ("zone", "instant"):
            return value
    elif _is_number(value) and value > 0:
        return float(value)
    raise ValueError(
        f'winter_gifts: {where}: duration must be "zone", "instant" '
        f"or a positive number, got {value!r}"
    )


def _effect(entry: dict[str, Any], where: str) -> int:
    table = entry["effect"]
    if not isinstance(table, dict):
        raise ValueError(f"winter_gifts: {where}: 'effect' must be a table")
    _check_keys(table, _EFFECT_KEYS, f"{where}: effect")
    effect_id = _int(table, "id", f"{where}: effect")
    # GameEditor.AddRow skips the copy for a negative template id and writes
    # a default row; 0 is no template either.
    if _int(table, "template", f"{where}: effect") <= 0:
        raise ValueError(
            f"winter_gifts: {where}: effect template must be a positive integer"
        )
    if not WINTER_GIFT_EFFECT_ID_MIN <= effect_id <= WINTER_GIFT_EFFECT_ID_MAX:
        raise ValueError(
            f"winter_gifts: {where}: effect id {effect_id} outside "
            f"{WINTER_GIFT_EFFECT_ID_MIN}-{WINTER_GIFT_EFFECT_ID_MAX}"
        )
    fields = table.get("fields", {})
    if not isinstance(fields, dict):
        raise ValueError(f"winter_gifts: {where}: 'effect.fields' must be a table")
    for name, value in fields.items():
        if not _is_number(value):
            raise ValueError(
                f"winter_gifts: {where}: 'effect.fields.{name}' must be numeric"
            )
    return effect_id


def _clusters(entry: dict[str, Any], where: str) -> frozenset[str]:
    if "clusters" not in entry:
        return frozenset(GIFT_CLUSTER_TYPES)
    value = entry["clusters"]
    if not isinstance(value, list) or not value:
        raise ValueError(f"winter_gifts: {where}: clusters must be a non-empty list")
    for item in value:
        if item not in GIFT_CLUSTER_TYPES:
            raise ValueError(
                f"winter_gifts: {where}: clusters must hold "
                f"{', '.join(GIFT_CLUSTER_TYPES)}, got {item!r}"
            )
    return frozenset(value)


def load_winter_gifts_catalog(path: Path) -> WinterGiftsCatalog:
    """Load and strictly validate the winter gifts catalogue."""
    data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    _check_keys(data, _TOP_KEYS, "catalogue")

    icon = _table(data, "icon")
    _check_keys(icon, _ICON_KEYS, "[icon]")
    icon_id = _int(icon, "id", "[icon]")
    icon_png = _str(icon, "png", "[icon]")
    if icon_id != WINTER_GIFT_ICON_ID:
        raise ValueError(
            f"winter_gifts: [icon]: id {icon_id} must be {WINTER_GIFT_ICON_ID}"
        )

    goods = _table(data, "goods")
    _check_keys(goods, _GOODS_KEYS, "[goods]")
    goods_id = _int(goods, "id", "[goods]")
    if goods_id != WINTER_GIFT_GOODS_ID:
        raise ValueError(
            f"winter_gifts: [goods]: id {goods_id} must be {WINTER_GIFT_GOODS_ID}"
        )
    for field in _GOODS_KEYS - {"id"}:
        if field.startswith("fr_") and field not in goods:
            continue
        _str(goods, field, "[goods]")

    entries = data.get("gift", [])
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("winter_gifts: [[gift]] must be an array of tables")
    if not entries:
        raise ValueError("winter_gifts: no [[gift]] entry")
    if len(entries) > WINTER_GIFT_MAX_KINDS:
        raise ValueError(
            f"winter_gifts: {len(entries)} gifts, at most {WINTER_GIFT_MAX_KINDS}"
        )

    gifts: list[WinterGift] = []
    keys: set[str] = set()
    effect_ids: set[int] = set()
    for entry in entries:
        key = _str(entry, "key", "[[gift]]")
        where = f"gift '{key}'"
        _check_keys(entry, _GIFT_KEYS, where)
        if key in keys:
            raise ValueError(f"winter_gifts: duplicate gift key '{key}'")
        keys.add(key)
        for field in ("name", "fr_name", "reveal", "fr_reveal"):
            if field.startswith("fr_") and field not in entry:
                continue
            _str(entry, field, where)
        kind = _str(entry, "kind", where)
        if kind not in KINDS:
            raise ValueError(
                f"winter_gifts: {where}: kind must be one of {sorted(KINDS)}, "
                f"got '{kind}'"
            )
        weight = _int(entry, "weight", where)
        if weight <= 0:
            raise ValueError(f"winter_gifts: {where}: weight must be positive")
        duration = _duration(entry, where)
        effect_id = None
        if "effect" in entry:
            effect_id = _effect(entry, where)
            if effect_id in effect_ids:
                raise ValueError(
                    f"winter_gifts: {where}: duplicate effect id {effect_id}"
                )
            effect_ids.add(effect_id)
        extra = entry.get("extra")
        if extra is not None and (not isinstance(extra, str) or extra not in EXTRAS):
            raise ValueError(
                f"winter_gifts: {where}: extra must be one of {sorted(EXTRAS)}, "
                f"got {extra!r}"
            )
        # The darkness has its own loop, driven by the active flag until the
        # next fog gate: nothing else to apply, nothing timed.
        if extra == "darkness":
            if duration != "zone":
                raise ValueError(
                    f'winter_gifts: {where}: extra "darkness" must have '
                    'duration = "zone"'
                )
            if effect_id is not None:
                raise ValueError(
                    f'winter_gifts: {where}: extra "darkness" must have no effect'
                )
        gifts.append(
            WinterGift(
                key,
                entry["name"],
                kind,
                weight,
                duration,
                effect_id,
                extra,
                _clusters(entry, where),
            )
        )

    return WinterGiftsCatalog(icon_id, icon_png, goods_id, tuple(gifts))


def winter_gifts_enabled(plugins: dict[str, Any]) -> bool:
    """Whether ``[plugin.winter] gifts`` is on; validates the combination."""
    winter = plugins.get("winter", {})
    if not isinstance(winter, dict) or "gifts" not in winter:
        return False
    gifts = winter["gifts"]
    if not isinstance(gifts, bool):
        raise ValueError("winter_gifts: [plugin.winter] gifts must be a boolean")
    if gifts and winter.get("enabled") is not True:
        raise ValueError("winter_gifts: [plugin.winter] gifts requires enabled = true")
    return gifts


def draw_gifts(
    connections: list[dict[str, Any]],
    catalog: WinterGiftsCatalog,
    seed: int,
    *,
    start_areas: Collection[str],
    area_types: Mapping[str, str],
) -> dict[str, str]:
    """Draw one gift per distinct entrance, keyed by connection flag id.

    Connections merging on one entrance gate share a single draw, so the racer
    gets the same gift whichever way in. Each entrance draws, by weight, among
    the gifts whose ``clusters`` hold the effective type of the cluster it
    enters (``area_types``: entrance area to type). An entrance reached from
    one of ``start_areas`` (the start cluster's zones), or into the final
    boss, keeps the ``FORCED_GIFT_KIND`` gifts only. Every entrance consumes
    one random number either way, so the forced draws leave the other draws
    alone.
    """
    groups: dict[tuple[str, str], list[str]] = {}
    from_start: set[tuple[str, str]] = set()
    for conn in connections:
        entrance = (conn["entrance_area"], conn["entrance_gate"])
        groups.setdefault(entrance, []).append(str(conn["flag_id"]))
        if conn["exit_area"] in start_areas:
            from_start.add(entrance)

    pools: dict[tuple[str, bool], tuple[list[str], list[int]]] = {}

    def pool(cluster_type: str, forced: bool) -> tuple[list[str], list[int]]:
        if (cluster_type, forced) not in pools:
            gifts = [
                g
                for g in catalog.gifts
                if cluster_type in g.clusters
                and (not forced or g.kind == FORCED_GIFT_KIND)
            ]
            if not gifts:
                wanted = f"{FORCED_GIFT_KIND} gift" if forced else "gift"
                raise ValueError(
                    f"winter_gifts: no {wanted} in the catalogue allowed in a "
                    f"{cluster_type} cluster"
                )
            pools[(cluster_type, forced)] = (
                [g.key for g in gifts],
                [g.weight for g in gifts],
            )
        return pools[(cluster_type, forced)]

    rng = random.Random(f"{seed}-winter-gifts")
    plan: dict[str, str] = {}
    for entrance, flags in groups.items():
        area = entrance[0]
        if area not in area_types:
            raise ValueError(
                f"winter_gifts: no cluster type for entrance area {area!r}"
            )
        cluster_type = area_types[area]
        forced = entrance in from_start or cluster_type == FINAL_CLUSTER_TYPE
        keys, weights = pool(cluster_type, forced)
        key = rng.choices(keys, weights)[0]
        for flag in flags:
            plan[flag] = key
    return plan
