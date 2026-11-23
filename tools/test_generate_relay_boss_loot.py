"""Tests for generate_relay_boss_loot.py."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from generate_relay_boss_loot import (
    build_table,
    cluster_defeat_flags,
    parse_boss_lots,
)

DATA_DIR = Path(__file__).parent.parent / "data"
TABLE_PATH = DATA_DIR / "plugins" / "relay_boss_loot.json"
OVERRIDES_PATH = DATA_DIR / "plugins" / "relay_boss_loot_overrides.toml"
CLUSTERS_PATH = DATA_DIR / "clusters.json"

SAMPLE = """\
- Key: '110500,0:0000510060::'
  DebugText:
  - Scepter - lot 10060[event enemy c0000_9020 (Sir Gideon Ofnir - id 11050850 - group 11055850,11055102 - [x]) in m11_05_00_00 (y), event 1100 in common] Scepter
  - Helm - lot 10061[event enemy c0000_9020 (Sir Gideon Ofnir - id 11050850 - group 11055850 - [x]) in m11_05_00_00 (y), event 1100 in common] Helm
  - Stone - shop 100018[enemy c1000_9005 (Talk Dummy - id 11100700 - [z]) in m11_10_00_00 (w)] 1x
"""


def test_parse_boss_lots_reads_lot_and_entity():
    assert parse_boss_lots(SAMPLE) == {11050850: [10060, 10061]}


def test_parse_boss_lots_ignores_enemy_param_lots():
    """An `enemy lot` is an ItemLotParam_enemy row: its id names another row in
    ItemLotParam_map, so it must not be attributed."""
    text = (
        "  - Seal - enemy lot 301000010[enemy c3010_9000 (Banished Knight"
        " - id 18000330) in m18_00_00_00 (g)] Seal\n"
    )
    assert parse_boss_lots(text) == {}


def test_parse_boss_lots_gives_a_lot_to_each_enemy_named_and_to_no_other_entity():
    text = (
        "  - Talisman - lot 20330[unknown entity event 31032800 in m31_03_00_00,"
        " event enemy c3970_9000 (Beastman - id 31030800 - group 31035100 - [b])"
        " in m31_03_00_00 (c), enemy c3970_9001 (Beastman - id 31030801 - [b])"
        " in m31_03_00_00 (c), event asset AEG099_990_9009 (Shiny Item"
        " - id 31031700) in m31_03_00_00 (c), event 1200 in common] Talisman\n"
        "  - Curse - lot 11000850[asset AEG099_990_9004 (Shiny Item) in m11_00_00_00"
        " (d)] Curse, lot 11050852[event enemy c0000_9020 (Gideon - id 11050850"
        " - [e]) in m11_05_00_00 (f)] Curse\n"
    )
    assert parse_boss_lots(text) == {
        31030800: [20330],
        31030801: [20330],
        11050850: [11050852],
    }


def test_cluster_defeat_flags_keeps_positive_flags_with_their_cluster():
    clusters = {
        "clusters": [
            {"id": "a", "defeat_flag": 11050850},
            {"id": "b", "defeat_flag": 0},
            {"id": "c", "defeat_flag": True},
            {"id": "d"},
        ]
    }
    assert cluster_defeat_flags(clusters) == {11050850: "a"}


def test_build_table_reports_a_flag_with_no_lot_and_no_override():
    table, missing = build_table(
        {11050850: [10060]}, {11050850: "a", 14000800: "b"}, {}
    )
    assert table == {"11050850": {"lots": [10060]}}
    assert missing == [14000800]


def test_build_table_applies_overrides():
    overrides = {
        "lots": {"14000800": [10030]},
        "rune_row": {"11050850": 999},
        "no_loot": {"19000800": "final boss in every pool"},
    }
    table, missing = build_table(
        {11050850: [10060]}, {11050850: "a", 14000800: "b", 19000800: "c"}, overrides
    )
    assert table == {
        "11050850": {"lots": [10060], "rune_row": 999},
        "14000800": {"lots": [10030]},
    }
    assert missing == []


def test_build_table_refuses_a_no_loot_boss_that_has_lots():
    overrides = {"no_loot": {"11050850": "gives nothing"}}
    with pytest.raises(ValueError, match="11050850"):
        build_table({11050850: [10060]}, {11050850: "a"}, overrides)


def test_checked_in_table_covers_every_boss_of_the_clusters():
    """The invariant the build relies on: no boss of any cluster is silently
    without loot."""
    if not CLUSTERS_PATH.exists():
        pytest.skip("clusters.json not found")
    table = json.loads(TABLE_PATH.read_text())
    overrides = tomllib.loads(OVERRIDES_PATH.read_text())
    flags = cluster_defeat_flags(json.loads(CLUSTERS_PATH.read_text()))
    known = set(map(int, table)) | set(map(int, overrides.get("no_loot", {})))
    assert set(flags) - known == set()
    assert all(entry["lots"] for entry in table.values())
    lots = [lot for entry in table.values() for lot in entry["lots"]]
    assert len(lots) == len(set(lots))
