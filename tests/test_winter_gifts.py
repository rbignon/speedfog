"""Winter gifts catalogue loader and draw."""

import re
from pathlib import Path

import pytest

from speedfog.race_items import ICON_ID_RANGE as RACE_ITEM_ICON_ID_RANGE
from speedfog.spoiler import append_winter_gifts_to_spoiler
from speedfog.winter_gifts import (
    GIFT_CLUSTER_TYPES,
    WINTER_GIFT_EFFECT_ID_MAX,
    WINTER_GIFT_EFFECT_ID_MIN,
    WINTER_GIFT_GOODS_ID,
    WINTER_GIFT_ICON_ID,
    WINTER_GIFT_MAX_KINDS,
    draw_gifts,
    load_winter_gifts_catalog,
    winter_gifts_enabled,
)

SHIPPED = Path(__file__).parent.parent / "data" / "plugins" / "winter_gifts.toml"
CS_IDS = Path(__file__).parent.parent / "writer/FogModWrapper.Core/SpeedFogIds.cs"
CS_CATALOG = (
    Path(__file__).parent.parent
    / "writer/FogModWrapper.Core/Plugins/Winter/WinterGiftsCatalog.cs"
)

HEADER = """
[icon]
id = 60415
png = "winter_icon_gift.png"

[goods]
id = {goods_id}
name = "Gift"
info = "i"
caption = "c"
fr_name = "Cadeau"
fr_info = "i"
fr_caption = "c"
"""


def _gift(
    key="a",
    kind="bonus",
    weight=10,
    duration='"zone"',
    effect=None,
    extra=None,
    clusters=None,
):
    text = (
        f'\n[[gift]]\nkey = "{key}"\nname = "N"\nfr_name = "N"\nkind = "{kind}"\n'
        f'weight = {weight}\nduration = {duration}\nreveal = "r"\nfr_reveal = "r"\n'
    )
    if effect is not None:
        text += f"effect = {effect}\n"
    if extra is not None:
        text += f'extra = "{extra}"\n'
    if clusters is not None:
        text += f"clusters = {clusters}\n"
    return text


def _effect(effect_id=1451001):
    return f"{{ id = {effect_id}, template = 10600, fields = {{ soulRate = 2.0 }} }}"


def _write(tmp_path, *gifts, goods_id=1450900):
    path = tmp_path / "winter_gifts.toml"
    path.write_text(HEADER.format(goods_id=goods_id) + "".join(gifts), encoding="utf-8")
    return path


def test_shipped_catalog_loads_with_twelve_gifts():
    cat = load_winter_gifts_catalog(SHIPPED)
    assert len(cat.gifts) == 12
    assert cat.goods_id == WINTER_GIFT_GOODS_ID
    assert cat.icon_id == WINTER_GIFT_ICON_ID and cat.icon_png == "winter_icon_gift.png"
    assert {g.kind for g in cat.gifts} == {"bonus", "malus", "neutral"}
    night = cat.by_key("christmas_night")
    assert night.extra == "darkness" and night.effect_id is None
    assert cat.by_key("coal").effect_id is None
    assert cat.by_key("candy_cane").duration == "instant"


def test_loader_accepts_a_minimal_catalog(tmp_path):
    cat = load_winter_gifts_catalog(_write(tmp_path, _gift(effect=_effect())))
    assert cat.gifts[0].effect_id == 1451001


def test_french_texts_are_optional(tmp_path):
    text = HEADER.format(goods_id=1450900) + _gift()
    for field in ("fr_name", "fr_info", "fr_caption", "fr_reveal"):
        text = "\n".join(
            line for line in text.splitlines() if not line.startswith(f"{field} =")
        )
    path = tmp_path / "winter_gifts.toml"
    path.write_text(text, encoding="utf-8")
    assert len(load_winter_gifts_catalog(path).gifts) == 1


@pytest.mark.parametrize("where", ["goods", "gift"])
def test_present_french_text_must_not_be_empty(tmp_path, where):
    text = HEADER.format(goods_id=1450900) + _gift()
    old = 'fr_name = "Cadeau"' if where == "goods" else 'fr_name = "N"\nkind'
    new = 'fr_name = ""' if where == "goods" else 'fr_name = ""\nkind'
    assert old in text
    path = tmp_path / "winter_gifts.toml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match="fr_name"):
        load_winter_gifts_catalog(path)


def test_loader_rejects_duplicate_key(tmp_path):
    path = _write(tmp_path, _gift("a"), _gift("a"))
    with pytest.raises(ValueError, match="duplicate gift key"):
        load_winter_gifts_catalog(path)


def test_loader_rejects_bad_kind(tmp_path):
    with pytest.raises(ValueError, match="kind must be one of"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(kind="bad")))


@pytest.mark.parametrize("weight", [0, -1])
def test_loader_rejects_non_positive_weight(tmp_path, weight):
    with pytest.raises(ValueError, match="weight must be positive"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(weight=weight)))


@pytest.mark.parametrize("duration", ['"forever"', "-3", "0", "true"])
def test_loader_rejects_bad_duration(tmp_path, duration):
    with pytest.raises(ValueError, match="duration must be"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(duration=duration)))


@pytest.mark.parametrize("duration", ['"instant"', "20", "1.5"])
def test_loader_accepts_instant_and_timed_durations(tmp_path, duration):
    cat = load_winter_gifts_catalog(_write(tmp_path, _gift(duration=duration)))
    assert cat.gifts[0].duration == (
        duration.strip('"') if '"' in duration else float(duration)
    )


@pytest.mark.parametrize("effect_id", [1450999, 1451100])
def test_loader_rejects_effect_outside_the_range(tmp_path, effect_id):
    path = _write(tmp_path, _gift(effect=_effect(effect_id)))
    with pytest.raises(ValueError, match="outside 1451000-1451099"):
        load_winter_gifts_catalog(path)


def test_loader_rejects_duplicate_effect_id(tmp_path):
    path = _write(tmp_path, _gift("a", effect=_effect()), _gift("b", effect=_effect()))
    with pytest.raises(ValueError, match="duplicate effect id"):
        load_winter_gifts_catalog(path)


def test_loader_rejects_unknown_extra(tmp_path):
    with pytest.raises(ValueError, match="extra must be one of"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(extra="fog")))


def test_loader_accepts_a_darkness_gift_lasting_the_zone_without_effect(tmp_path):
    cat = load_winter_gifts_catalog(_write(tmp_path, _gift(extra="darkness")))
    assert cat.gifts[0].extra == "darkness"


@pytest.mark.parametrize("duration", ['"instant"', "20"])
def test_loader_rejects_a_darkness_gift_not_lasting_the_zone(tmp_path, duration):
    path = _write(tmp_path, _gift(duration=duration, extra="darkness"))
    with pytest.raises(ValueError, match='darkness.*duration = "zone"'):
        load_winter_gifts_catalog(path)


def test_loader_rejects_a_darkness_gift_with_an_effect(tmp_path):
    path = _write(tmp_path, _gift(effect=_effect(), extra="darkness"))
    with pytest.raises(ValueError, match="darkness.*no effect"):
        load_winter_gifts_catalog(path)


@pytest.mark.parametrize("extra", ['["darkness"]', "{ kind = 1 }"])
def test_loader_rejects_an_extra_that_is_not_a_string(tmp_path, extra):
    path = _write(tmp_path, _gift() + f"extra = {extra}\n")
    with pytest.raises(ValueError, match="extra must be one of"):
        load_winter_gifts_catalog(path)


@pytest.mark.parametrize("template", [0, -1])
def test_loader_rejects_a_non_positive_effect_template(tmp_path, template):
    # GameEditor.AddRow skips the copy for a negative template (default row).
    effect = f"{{ id = 1451001, template = {template} }}"
    with pytest.raises(ValueError, match="template must be a positive integer"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(effect=effect)))


def test_loader_rejects_unknown_key(tmp_path):
    path = _write(tmp_path, _gift() + 'colour = "red"\n')
    with pytest.raises(ValueError, match="unknown key 'colour'"):
        load_winter_gifts_catalog(path)


def test_loader_rejects_non_numeric_effect_field(tmp_path):
    effect = '{ id = 1451001, template = 10600, fields = { soulRate = "x" } }'
    with pytest.raises(ValueError, match="must be numeric"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(effect=effect)))


def test_loader_rejects_more_than_fifty_gifts(tmp_path):
    gifts = [_gift(f"g{i}") for i in range(WINTER_GIFT_MAX_KINDS + 1)]
    with pytest.raises(ValueError, match="at most 50"):
        load_winter_gifts_catalog(_write(tmp_path, *gifts))


def test_loader_rejects_a_goods_id_other_than_the_reserved_one(tmp_path):
    with pytest.raises(ValueError, match=r"\[goods\]: id 1450901"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(), goods_id=1450901))


def test_loader_reads_the_cluster_types(tmp_path):
    cat = load_winter_gifts_catalog(
        _write(tmp_path, _gift(clusters='["boss_arena", "final_boss"]'))
    )
    assert cat.gifts[0].clusters == {"boss_arena", "final_boss"}


def test_a_gift_without_cluster_types_is_allowed_everywhere(tmp_path):
    cat = load_winter_gifts_catalog(_write(tmp_path, _gift()))
    assert cat.gifts[0].clusters == set(GIFT_CLUSTER_TYPES)


@pytest.mark.parametrize("clusters", ["[]", '["dungeon"]', '"boss_arena"', "[1]"])
def test_loader_rejects_bad_cluster_types(tmp_path, clusters):
    with pytest.raises(ValueError, match="gift 'a': clusters"):
        load_winter_gifts_catalog(_write(tmp_path, _gift(clusters=clusters)))


def test_cluster_types_match_the_csharp_ones():
    # The C# loader validates the same list; it must not reject a catalogue
    # the Python draw accepts, or the other way round.
    text = CS_CATALOG.read_text(encoding="utf-8")
    match = re.search(r"ClusterTypes\s*=\s*\{([^}]*)\}", text)
    assert match
    assert set(re.findall(r'"(\w+)"', match.group(1))) == set(GIFT_CLUSTER_TYPES)


def test_gifts_require_enabled():
    with pytest.raises(ValueError, match="requires enabled"):
        winter_gifts_enabled({"winter": {"enabled": False, "gifts": True}})


def test_gifts_must_be_a_boolean():
    with pytest.raises(ValueError, match="must be a boolean"):
        winter_gifts_enabled({"winter": {"enabled": True, "gifts": "yes"}})


def test_gifts_default_off():
    assert winter_gifts_enabled({}) is False
    assert winter_gifts_enabled({"winter": {"enabled": True}}) is False
    assert winter_gifts_enabled({"winter": {"enabled": True, "gifts": True}}) is True


def _conn(flag, exit_area, entrance_area, entrance_gate="g"):
    return {
        "exit_area": exit_area,
        "exit_gate": "x",
        "entrance_area": entrance_area,
        "entrance_gate": entrance_gate,
        "flag_id": flag,
    }


def _types(conns, cluster_type="boss_arena", **overrides):
    """Every entrance area of ``conns`` typed ``cluster_type``, but ``overrides``."""
    types = {c["entrance_area"]: cluster_type for c in conns}
    types.update(overrides)
    return types


def _draw(conns, cat, seed, *, start_areas=(), area_types=None):
    if area_types is None:
        area_types = _types(conns)
    return draw_gifts(conns, cat, seed, start_areas=start_areas, area_types=area_types)


def test_draw_is_deterministic_and_keyed_by_flag():
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [_conn(1050294000, "a", "b"), _conn(1050294001, "b", "c")]
    assert _draw(conns, cat, 42) == _draw(conns, cat, 42)
    assert set(_draw(conns, cat, 42)) == {"1050294000", "1050294001"}


def test_draw_covers_every_kind_over_many_seeds():
    # A boss arena allows every shipped gift.
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [_conn(1050294000 + i, "a", f"z{i}") for i in range(20)]
    seen = {k for s in range(50) for k in _draw(conns, cat, s).values()}
    assert seen == {g.key for g in cat.gifts}


def test_draw_follows_the_weights(tmp_path):
    gifts = [_gift("heavy", weight=1000)] + [
        _gift(f"light{i}", weight=1) for i in range(3)
    ]
    cat = load_winter_gifts_catalog(_write(tmp_path, *gifts))
    conns = [_conn(1050294000 + i, "a", f"z{i}") for i in range(200)]
    drawn = list(_draw(conns, cat, 3).values())
    # 1000/1003 of the draws; a uniform draw would give about a quarter.
    assert drawn.count("heavy") >= 190


def test_shared_entrance_gets_one_draw():
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [
        _conn(1050294000, "a", "c", "gate"),
        _conn(1050294001, "b", "c", "gate"),
        _conn(1050294002, "c", "d"),
    ]
    plan = _draw(conns, cat, 7)
    assert plan["1050294000"] == plan["1050294001"]
    # the shared pair consumes one draw: same plan as a graph with the pair collapsed
    collapsed = _draw([conns[0], conns[2]], cat, 7)
    assert plan["1050294002"] == collapsed["1050294002"]


def test_a_gift_is_drawn_only_in_its_cluster_types(tmp_path):
    gifts = [
        _gift("only_boss", weight=1000, clusters=["boss_arena"]),
        _gift("any", weight=1),
    ]
    cat = load_winter_gifts_catalog(_write(tmp_path, *gifts))
    conns = [_conn(1050294000 + i, "a", f"z{i}") for i in range(200)]
    in_dungeons = _draw(conns, cat, 3, area_types=_types(conns, "mini_dungeon"))
    assert set(in_dungeons.values()) == {"any"}
    in_arenas = list(_draw(conns, cat, 3, area_types=_types(conns)).values())
    assert in_arenas.count("only_boss") >= 190


def _kinds(cat):
    return {g.key: g.kind for g in cat.gifts}


def test_entrances_behind_the_start_draw_only_bonuses():
    # The first gift a racer opens shows that gifts can help.
    cat = load_winter_gifts_catalog(SHIPPED)
    kind = _kinds(cat)
    # Two start zones, as the real start cluster (the Chapel and the merged
    # Roundtable Hold), each with an exit.
    first = [_conn(1050294000 + i, "chapel", f"first{i}") for i in range(2)]
    first.append(_conn(1050294002, "roundtable", "first2"))
    later = [_conn(1050294100 + i, "a", f"z{i}") for i in range(20)]
    seen_later = set()
    for seed in range(50):
        plan = _draw(first + later, cat, seed, start_areas={"chapel", "roundtable"})
        assert {kind[plan[str(c["flag_id"])]] for c in first} == {"bonus"}
        seen_later |= {kind[plan[str(c["flag_id"])]] for c in later}
    # the other entrances keep the full draw
    assert seen_later == {"bonus", "malus", "neutral"}


def test_a_start_bonus_draws_among_every_bonus_by_weight(tmp_path):
    gifts = [_gift("heavy", weight=1000), _gift("light", weight=1)]
    gifts += [_gift("bad", kind="malus", weight=100000)]
    cat = load_winter_gifts_catalog(_write(tmp_path, *gifts))
    first = [_conn(1050294000 + i, "chapel", f"z{i}") for i in range(200)]
    drawn = list(_draw(first, cat, 3, start_areas={"chapel"}).values())
    assert drawn.count("heavy") >= 190
    assert "bad" not in drawn


def test_a_shared_entrance_reached_from_the_start_is_a_bonus():
    cat = load_winter_gifts_catalog(SHIPPED)
    kind = _kinds(cat)
    # The start connection second: any connection of the group counts.
    conns = [
        _conn(1050294000, "b", "c", "gate"),
        _conn(1050294001, "chapel", "c", "gate"),
    ]
    for seed in range(50):
        plan = _draw(conns, cat, seed, start_areas={"chapel"})
        assert plan["1050294000"] == plan["1050294001"]
        assert kind[plan["1050294000"]] == "bonus"


def test_start_bonuses_leave_the_other_draws_unchanged():
    # One random number per entrance either way: the seed's other gifts
    # stay what they were before the rule.
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [_conn(1050294000, "chapel", "first")] + [
        _conn(1050294100 + i, "a", f"z{i}") for i in range(10)
    ]
    with_rule = _draw(conns, cat, 9, start_areas={"chapel"})
    without = _draw(conns, cat, 9)
    assert {f: k for f, k in with_rule.items() if f != "1050294000"} == {
        f: k for f, k in without.items() if f != "1050294000"
    }


def test_start_bonus_without_a_bonus_gift_fails(tmp_path):
    cat = load_winter_gifts_catalog(_write(tmp_path, _gift("bad", kind="malus")))
    conns = [_conn(1050294000, "chapel", "z")]
    with pytest.raises(ValueError, match="bonus"):
        _draw(conns, cat, 1, start_areas={"chapel"})


def test_entrances_into_the_final_boss_draw_combat_bonuses():
    # Runes are no use past the final boss's fog: no Candy Cane, no Gold Coins.
    cat = load_winter_gifts_catalog(SHIPPED)
    kind = _kinds(cat)
    final = [_conn(1050294000 + i, f"a{i}", "end", f"gate{i}") for i in range(3)]
    later = [_conn(1050294100 + i, "a", f"z{i}") for i in range(20)]
    conns = final + later
    types = _types(conns, end="final_boss")
    drawn_final = set()
    for seed in range(50):
        plan = _draw(conns, cat, seed, area_types=types)
        drawn_final |= {plan[str(c["flag_id"])] for c in final}
    assert {kind[k] for k in drawn_final} == {"bonus"}
    assert drawn_final.isdisjoint({"candy_cane", "gold_coins"})


def test_a_final_entrance_behind_the_start_uses_the_final_pool(tmp_path):
    gifts = [
        _gift("runes", weight=1000, clusters=["boss_arena"]),
        _gift("combat", weight=1),
    ]
    cat = load_winter_gifts_catalog(_write(tmp_path, *gifts))
    conns = [_conn(1050294000 + i, "chapel", "end", f"g{i}") for i in range(50)]
    plan = _draw(
        conns,
        cat,
        3,
        start_areas={"chapel"},
        area_types=_types(conns, "final_boss"),
    )
    assert set(plan.values()) == {"combat"}


def test_forced_final_bonus_leaves_the_other_draws_unchanged():
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [_conn(1050294000, "a", "end")] + [
        _conn(1050294100 + i, "a", f"z{i}") for i in range(10)
    ]
    with_rule = _draw(conns, cat, 9, area_types=_types(conns, end="final_boss"))
    without = _draw(conns, cat, 9)
    assert {f: k for f, k in with_rule.items() if f != "1050294000"} == {
        f: k for f, k in without.items() if f != "1050294000"
    }


def test_final_bonus_without_an_allowed_bonus_fails(tmp_path):
    gifts = [_gift("runes", clusters=["boss_arena"]), _gift("bad", kind="malus")]
    cat = load_winter_gifts_catalog(_write(tmp_path, *gifts))
    conns = [_conn(1050294000, "a", "end")]
    with pytest.raises(ValueError, match="final_boss"):
        _draw(conns, cat, 1, area_types=_types(conns, "final_boss"))


def test_a_cluster_type_without_any_gift_fails(tmp_path):
    cat = load_winter_gifts_catalog(
        _write(tmp_path, _gift("only_boss", clusters=["boss_arena"]))
    )
    conns = [_conn(1050294000, "a", "z")]
    with pytest.raises(ValueError, match="mini_dungeon"):
        _draw(conns, cat, 1, area_types=_types(conns, "mini_dungeon"))


def test_an_entrance_area_without_a_type_fails():
    cat = load_winter_gifts_catalog(SHIPPED)
    conns = [_conn(1050294000, "a", "z")]
    with pytest.raises(ValueError, match="'z'"):
        _draw(conns, cat, 1, area_types={})


@pytest.mark.parametrize(
    ("constant", "value"),
    [
        ("WinterGiftGoodsId", WINTER_GIFT_GOODS_ID),
        ("WinterGiftMaxKinds", WINTER_GIFT_MAX_KINDS),
        ("WinterGiftEffectIdMin", WINTER_GIFT_EFFECT_ID_MIN),
        ("WinterGiftEffectIdMax", WINTER_GIFT_EFFECT_ID_MAX),
        ("WinterGiftIconId", WINTER_GIFT_ICON_ID),
    ],
)
def test_reserved_ranges_match_the_csharp_ones(constant, value):
    match = re.search(rf"\b{constant}\s*=\s*(\d+)", CS_IDS.read_text(encoding="utf-8"))
    assert match and int(match.group(1)) == value


def test_gift_icon_is_outside_the_race_items_icon_range():
    # One overlay, textures replaced by name: the ids must not meet.
    assert WINTER_GIFT_ICON_ID == 60415
    assert WINTER_GIFT_ICON_ID not in RACE_ITEM_ICON_ID_RANGE


def test_spoiler_section_lists_one_line_per_connection(tmp_path):
    spoiler = tmp_path / "spoiler.txt"
    spoiler.write_text("x\n")
    graph = {
        "connections": [_conn(1050294000, "limgrave", "stormveil")],
        "winter_gifts": {"1050294000": "coal"},
    }
    append_winter_gifts_to_spoiler(spoiler, graph, load_winter_gifts_catalog(SHIPPED))
    text = spoiler.read_text()
    assert "WINTER GIFTS" in text
    assert "limgrave -> stormveil: Coal (neutral)" in text


def test_spoiler_section_skipped_without_block(tmp_path):
    spoiler = tmp_path / "spoiler.txt"
    spoiler.write_text("x\n")
    append_winter_gifts_to_spoiler(
        spoiler, {"connections": []}, load_winter_gifts_catalog(SHIPPED)
    )
    assert spoiler.read_text() == "x\n"
