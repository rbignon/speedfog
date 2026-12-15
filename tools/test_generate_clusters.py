"""Tests for generate_clusters.py"""

from __future__ import annotations

from pathlib import Path

import pytest
from generate_clusters import (
    KEY_ITEMS,
    AreaData,
    Cluster,
    FogData,
    FogSide,
    WorldConnection,
    WorldGraph,
    ZoneFogs,
    _is_side_core,
    _pick_display_name,
    _resolve_zone_type,
    _validate_map_splits,
    apply_cluster_merges,
    apply_map_splits_side_roles,
    build_world_graph,
    build_zone_conflicts,
    classify_fogs,
    clusters_to_json,
    compute_allow_entry_as_exit,
    compute_cluster_fogs,
    extract_no_drop_to,
    extract_opensplit_warp_ids,
    filter_and_enrich_clusters,
    find_defeat_flag,
    generate_clusters,
    get_evergaol_zones,
    get_primary_zone,
    get_zone_type,
    inject_map_splits,
    is_condition_guaranteed,
    is_warp_edge_active,
    load_map_splits,
    load_metadata,
    parse_area,
    parse_fog,
    parse_fog_txt,
    parse_tags,
    should_exclude_area,
)

# =============================================================================
# Parser Tests
# =============================================================================


class TestParseTags:
    """Tests for parse_tags function."""

    def test_parse_string_tags(self):
        """Tags as space-separated string."""
        assert parse_tags("legacy major") == ["legacy", "major"]

    def test_parse_list_tags(self):
        """Tags as list."""
        assert parse_tags(["legacy", "major"]) == ["legacy", "major"]

    def test_parse_empty_tags(self):
        """Empty or None tags."""
        assert parse_tags(None) == []
        assert parse_tags("") == []
        assert parse_tags([]) == []


class TestParseArea:
    """Tests for parse_area function."""

    def test_parse_basic_area(self):
        """Parse a basic area entry."""
        area_data = {
            "Name": "stormveil_start",
            "Text": "Stormveil Castle before Gate",
            "Maps": "m10_00_00_00",
            "Tags": "legacy_dungeon",
        }
        area = parse_area(area_data)

        assert area.name == "stormveil_start"
        assert area.text == "Stormveil Castle before Gate"
        assert area.maps == ["m10_00_00_00"]
        assert area.tags == ["legacy_dungeon"]

    def test_parse_area_with_to_connections(self):
        """Parse area with To: connections."""
        area_data = {
            "Name": "stormveil_start",
            "Text": "Stormveil Castle before Gate",
            "Maps": "m10_00_00_00",
            "To": [
                {
                    "Area": "stormveil",
                    "Text": "with Rusty Key",
                    "Cond": "OR scalepass rustykey",
                    "Tags": "noscalecond",
                }
            ],
        }
        area = parse_area(area_data)

        assert len(area.to_connections) == 1
        conn = area.to_connections[0]
        assert conn.target_area == "stormveil"
        assert conn.cond == "OR scalepass rustykey"
        assert "noscalecond" in conn.tags

    def test_parse_area_with_drop(self):
        """Parse area with drop connection."""
        area_data = {
            "Name": "academy_courtyard",
            "Text": "Academy Courtyard",
            "Maps": "m14_00_00_00",
            "To": [
                {
                    "Area": "academy_redwolf",
                    "Text": "dropping down",
                    "Tags": "drop",
                }
            ],
        }
        area = parse_area(area_data)

        conn = area.to_connections[0]
        assert conn.is_drop is True


class TestParseFog:
    """Tests for parse_fog function."""

    def test_parse_basic_entrance(self):
        """Parse a basic entrance."""
        fog_data = {
            "Name": "AEG099_002_9000",
            "ID": 10001800,
            "Text": "Godrick front",
            "ASide": {
                "Area": "stormveil",
                "Text": "before Godrick's arena",
            },
            "BSide": {
                "Area": "stormveil_godrick",
                "Text": "at the front of Godrick's arena",
                "Tags": "main",
            },
            "Tags": "major",
        }
        fog = parse_fog(fog_data)

        assert fog.name == "AEG099_002_9000"
        assert fog.fog_id == 10001800
        assert fog.text == "Godrick front"
        assert fog.aside.area == "stormveil"
        assert fog.bside.area == "stormveil_godrick"
        assert fog.tags == ["major"]
        assert fog.is_unique is False

    def test_parse_fog_without_text(self):
        """Fog without Text field defaults to empty string."""
        fog_data = {
            "Name": "AEG099_001_9000",
            "ID": 99999,
            "ASide": {"Area": "a"},
            "BSide": {"Area": "b"},
        }
        fog = parse_fog(fog_data)
        assert fog.text == ""

    def test_parse_unique_fog(self):
        """Parse a unique (one-way) fog."""
        fog_data = {
            "Name": "11002697",
            "ID": 11002697,
            "ASide": {"Area": "peninsula", "Text": "Tower of Return"},
            "BSide": {"Area": "leyndell_divinebridge", "Text": "arriving"},
            "Tags": "unique legacy",
        }
        fog = parse_fog(fog_data)

        assert fog.is_unique is True
        assert fog.is_norandom is False

    def test_parse_norandom_fog(self):
        """Parse a non-randomizable fog."""
        fog_data = {
            "Name": "test",
            "ID": 12345,
            "ASide": {"Area": "a"},
            "BSide": {"Area": "b"},
            "Tags": "norandom",
        }
        fog = parse_fog(fog_data)

        assert fog.is_norandom is True

    def test_parse_baseonly_fog(self):
        """Baseonly fogs are NOT excluded — FogMod includes them unless ExcludeMode==Base.

        SpeedFog doesn't set ExcludeMode, so baseonly entrances create valid edges.
        e.g., 12052021 (Pureblood Knight's Medal -> mohgwyn).
        See Graph.cs:1279-1283.
        """
        fog_data = {
            "Name": "test",
            "ID": 12345,
            "ASide": {"Area": "a"},
            "BSide": {"Area": "b"},
            "Tags": "unique baseonly",
        }
        fog = parse_fog(fog_data)

        assert fog.is_norandom is False

    def test_parse_openremove_fog(self):
        """Openremove fogs are excluded (FogMod removes in crawl mode)."""
        fog_data = {
            "Name": "test",
            "ID": 12345,
            "ASide": {"Area": "a"},
            "BSide": {"Area": "b"},
            "Tags": "uniquegate critical openremove",
        }
        fog = parse_fog(fog_data)

        assert fog.is_norandom is True


class TestFogSideRequiresOwnZone:
    """Tests for FogSide.requires_own_zone method."""

    def test_no_condition_returns_false(self):
        """No Cond field means not a self-requirement."""
        side = FogSide(area="volcano_town", text="", tags=[], cond=None)
        assert side.requires_own_zone() is False

    def test_different_zone_condition_returns_false(self):
        """Cond with different zone is not a self-requirement."""
        side = FogSide(area="volcano_abductors", text="", tags=[], cond="volcano_town")
        assert side.requires_own_zone() is False

    def test_same_zone_condition_returns_true(self):
        """Cond with same zone as Area is a self-requirement (e.g., drops)."""
        # Real example: AEG099_002_9000 ASide has Area=volcano_town, Cond=volcano_town
        # This indicates a one-way drop - you must already be in volcano_town to use it
        side = FogSide(area="volcano_town", text="", tags=[], cond="volcano_town")
        assert side.requires_own_zone() is True

    def test_complex_condition_with_own_zone_returns_true(self):
        """Complex condition containing own zone is a self-requirement."""
        side = FogSide(
            area="test_zone",
            text="",
            tags=[],
            cond="OR test_zone other_zone",
        )
        assert side.requires_own_zone() is True

    def test_complex_condition_without_own_zone_returns_false(self):
        """Complex condition not containing own zone is not a self-requirement."""
        side = FogSide(
            area="test_zone",
            text="",
            tags=[],
            cond="OR zone_a zone_b",
        )
        assert side.requires_own_zone() is False

    def test_case_insensitive(self):
        """Zone name matching is case-insensitive."""
        side = FogSide(area="Volcano_Town", text="", tags=[], cond="volcano_town")
        assert side.requires_own_zone() is True


# =============================================================================
# World Graph Tests
# =============================================================================


class TestIsConditionGuaranteed:
    """Tests for is_condition_guaranteed function."""

    def test_no_condition(self):
        """No condition is always guaranteed."""
        assert is_condition_guaranteed(None, set()) is True

    def test_single_key_item(self):
        """Single key item condition is guaranteed."""
        key_items = {"rustykey", "academyglintstonekey"}
        assert is_condition_guaranteed("rustykey", key_items) is True

    def test_or_key_items(self):
        """OR condition with key items is guaranteed."""
        key_items = {"scalepass", "rustykey"}
        assert is_condition_guaranteed("OR scalepass rustykey", key_items) is True

    def test_complex_condition_with_items(self):
        """Complex nested condition with items is guaranteed."""
        key_items = {"scalepass", "logicpass", "imbued_base", "imbued_base_any"}
        cond = "OR ( AND scalepass imbued_base ) ( AND logicpass imbued_base_any )"
        assert is_condition_guaranteed(cond, key_items) is True

    def test_zone_condition_not_guaranteed(self):
        """Zone condition is NOT guaranteed."""
        key_items = {"rustykey"}
        # "academy_entrance" is a zone, not a key item
        assert is_condition_guaranteed("academy_entrance", key_items) is False


class TestWorldGraph:
    """Tests for WorldGraph class."""

    def test_add_bidirectional_edge(self):
        """Bidirectional edge adds both directions."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)

        assert ("b", True) in graph.edges["a"]
        assert ("a", True) in graph.edges["b"]

    def test_add_unidirectional_edge(self):
        """Unidirectional edge only adds one direction."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=False)

        assert ("b", False) in graph.edges["a"]
        assert "b" not in graph.edges or ("a", False) not in graph.edges["b"]

    def test_has_unidirectional_edge(self):
        """Check unidirectional edge detection."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=False)
        graph.add_edge("c", "d", bidirectional=True)

        assert graph.has_unidirectional_edge("a", "b") is True
        assert graph.has_unidirectional_edge("b", "a") is False
        assert graph.has_unidirectional_edge("c", "d") is False

    def test_get_reachable(self):
        """Test flood-fill reachability."""
        graph = WorldGraph()
        # a -> b (drop)
        # b <-> c (bidirectional)
        graph.add_edge("a", "b", bidirectional=False)
        graph.add_edge("b", "c", bidirectional=True)

        # From a: can reach b and c
        assert graph.get_reachable("a") == {"b", "c"}

        # From b: can reach c (and back from c)
        assert graph.get_reachable("b") == {"c"}

        # From c: can reach b
        assert graph.get_reachable("c") == {"b"}

    def test_get_reachable_within(self):
        """Flood-fill scoped to allowed zones only."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)
        graph.add_edge("b", "c", bidirectional=False)
        graph.add_edge("c", "d", bidirectional=False)

        # Scoped to {a, b, c}: d is excluded even though c->d exists
        result = graph.get_reachable_within({"a"}, frozenset({"a", "b", "c"}))
        assert result == {"a", "b", "c"}

        # Scoped to {a, b}: c is excluded
        result = graph.get_reachable_within({"a"}, frozenset({"a", "b"}))
        assert result == {"a", "b"}

        # Multiple starts
        result = graph.get_reachable_within({"a", "d"}, frozenset({"a", "b", "c", "d"}))
        assert result == {"a", "b", "c", "d"}


class TestBuildWorldGraph:
    """Tests for build_world_graph function."""

    def test_bidirectional_connection(self):
        """Two areas with mutual connections are bidirectional."""
        areas = {
            "a": AreaData(
                name="a",
                text="Area A",
                maps=[],
                tags=[],
                to_connections=[WorldConnection(target_area="b", text="", tags=[])],
            ),
            "b": AreaData(
                name="b",
                text="Area B",
                maps=[],
                tags=[],
                to_connections=[WorldConnection(target_area="a", text="", tags=[])],
            ),
        }
        graph = build_world_graph(areas, set())

        # Both directions should exist and be bidirectional
        assert ("b", True) in graph.edges["a"]
        assert ("a", True) in graph.edges["b"]

    def test_drop_connection(self):
        """Drop tag creates unidirectional connection."""
        areas = {
            "top": AreaData(
                name="top",
                text="Top",
                maps=[],
                tags=[],
                to_connections=[
                    WorldConnection(target_area="bottom", text="", tags=["drop"])
                ],
            ),
            "bottom": AreaData(name="bottom", text="Bottom", maps=[], tags=[]),
        }
        graph = build_world_graph(areas, set())

        assert graph.has_unidirectional_edge("top", "bottom") is True

    @staticmethod
    def _reciprocal_areas():
        return {
            "top": AreaData(
                name="top",
                text="Top",
                maps=[],
                tags=[],
                to_connections=[
                    WorldConnection(target_area="bottom", text="", tags=[])
                ],
            ),
            "bottom": AreaData(
                name="bottom",
                text="Bottom",
                maps=[],
                tags=[],
                to_connections=[WorldConnection(target_area="top", text="", tags=[])],
            ),
        }

    def test_no_drop_to_cuts_outgoing_edge(self):
        """A no_drop_to entry removes the outgoing connection entirely."""
        graph = build_world_graph(
            self._reciprocal_areas(), set(), no_drop_to={"top": {"bottom"}}
        )
        assert ("bottom", True) not in graph.edges["top"]
        assert ("bottom", False) not in graph.edges["top"]

    def test_no_drop_to_demotes_reverse_to_unidirectional(self):
        """Cutting top->bottom leaves bottom->top as a one-way edge."""
        graph = build_world_graph(
            self._reciprocal_areas(), set(), no_drop_to={"top": {"bottom"}}
        )
        assert ("top", False) in graph.edges["bottom"]
        assert ("top", True) not in graph.edges["bottom"]


class TestExtractNoDropTo:
    """Tests for extract_no_drop_to function."""

    def test_extract_no_drop_to(self):
        metadata = {"zones": {"top": {"no_drop_to": ["bottom", "side"]}, "other": {}}}
        assert extract_no_drop_to(metadata) == {"top": {"bottom", "side"}}

    def test_empty_metadata(self):
        assert extract_no_drop_to({}) == {}


# =============================================================================
# Fog Classification Tests
# =============================================================================


class TestClassifyFogs:
    """Tests for classify_fogs function."""

    def test_bidirectional_fog(self):
        """Normal fog is entry+exit on both sides."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=[],
        )
        zone_fogs = classify_fogs([fog], [])

        assert fog in zone_fogs["zone_a"].entry_fogs
        assert fog in zone_fogs["zone_a"].exit_fogs
        assert fog in zone_fogs["zone_b"].entry_fogs
        assert fog in zone_fogs["zone_b"].exit_fogs

    def test_unique_fog(self):
        """Unique fog: ASide=exit only, BSide=entry (one-way warp destination)."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique"],
        )
        zone_fogs = classify_fogs([fog], [])

        # ASide is exit only - FogMod can redirect where the warp sends you
        assert fog not in zone_fogs["zone_a"].entry_fogs
        assert fog in zone_fogs["zone_a"].exit_fogs

        # BSide is always an entry — filtering happens downstream
        assert fog in zone_fogs["zone_b"].entry_fogs

    def test_unique_fog_bside_always_entry(self):
        """Unique fog BSide is entry regardless of boss status."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique"],
        )
        areas = {
            "zone_a": AreaData(name="zone_a", text="", maps=["m10_00_00_00"], tags=[]),
            "zone_b": AreaData(
                name="zone_b", text="", maps=["m10_00_00_00"], tags=[], has_boss=False
            ),
        }
        zone_fogs = classify_fogs([fog], [], areas=areas)

        # BSide is entry — unwanted zones filtered downstream
        assert fog in zone_fogs["zone_b"].entry_fogs

    def test_unique_fog_bside_cross_zone_cond_no_entry(self):
        """Unique fog BSide excluded when it has a cross-zone condition."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text="", cond="OR other_zone"),
            tags=["unique"],
        )
        zone_fogs = classify_fogs([fog], [])

        assert "zone_b" not in zone_fogs or fog not in zone_fogs["zone_b"].entry_fogs

    def test_norandom_fog_excluded(self):
        """Norandom fogs are excluded entirely."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["norandom"],
        )
        zone_fogs = classify_fogs([fog], [])

        assert (
            "zone_a" not in zone_fogs
            or fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        )
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).entry_fogs
        )

    def test_segmentonly_fog_excluded(self):
        """Segmentonly fogs are excluded (only valid in segmented modes).

        These are warps like Fortissax dream entry/exit that only work in
        FogRando's Segmented modes (Boss Rush, Endless). SpeedFog doesn't
        use segmented mode, so these must be excluded.
        """
        fog = FogData(
            name="12032858",
            fog_id=12032858,
            aside=FogSide(area="deeproot_dream", text="finishing Fortissax fight"),
            bside=FogSide(area="deeproot_boss", text="arriving at throne"),
            tags=["return", "segmentonly", "underground"],
        )
        zone_fogs = classify_fogs([], [fog])

        # Segmentonly fogs should be excluded from all zones
        assert (
            "deeproot_dream" not in zone_fogs
            or fog not in zone_fogs.get("deeproot_dream", ZoneFogs()).entry_fogs
        )
        assert (
            "deeproot_boss" not in zone_fogs
            or fog not in zone_fogs.get("deeproot_boss", ZoneFogs()).entry_fogs
        )

    def test_return_warp_exit_only(self):
        """Return warps are exit-only from ASide, no entry anywhere.

        Return warps (tagged 'return' but not 'returnpair') are post-boss
        return mechanisms, not fog gates for random connections. They should
        only create an exit from ASide, similar to 'unique' warps.
        """
        fog = FogData(
            name="34142852",
            fog_id=34142852,
            aside=FogSide(area="leyndell_tower_boss", text="finishing Fell Twins"),
            bside=FogSide(area="leyndell_tower", text="arriving at tower"),
            tags=["divine", "return"],
        )
        zone_fogs = classify_fogs([], [fog])

        # ASide should have exit only
        assert fog in zone_fogs["leyndell_tower_boss"].exit_fogs
        assert fog not in zone_fogs.get("leyndell_tower_boss", ZoneFogs()).entry_fogs

        # BSide should have nothing (no entry, no exit)
        assert (
            "leyndell_tower" not in zone_fogs
            or fog not in zone_fogs["leyndell_tower"].entry_fogs
        )
        assert (
            "leyndell_tower" not in zone_fogs
            or fog not in zone_fogs["leyndell_tower"].exit_fogs
        )

    def test_uniquegate_pair_coupled(self):
        """Uniquegate fogs connecting same zones are coupled as one bidirectional."""
        # Two uniquegate warps connecting the same zones (like academy gates)
        fog1 = FogData(
            name="gate_a_to_b",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["uniquegate"],
        )
        fog2 = FogData(
            name="gate_b_to_a",
            fog_id=2,
            aside=FogSide(area="zone_b", text=""),
            bside=FogSide(area="zone_a", text=""),
            tags=["uniquegate"],
        )
        zone_fogs = classify_fogs([], [fog1, fog2])

        # Should be coupled as ONE bidirectional connection, not two
        # Only the first fog should be added as representative
        assert len(zone_fogs["zone_a"].entry_fogs) == 1
        assert len(zone_fogs["zone_a"].exit_fogs) == 1
        assert len(zone_fogs["zone_b"].entry_fogs) == 1
        assert len(zone_fogs["zone_b"].exit_fogs) == 1

        # The representative fog should be the first one
        assert zone_fogs["zone_a"].entry_fogs[0] == fog1

    def test_minorwarp_on_bside(self):
        """Minorwarp tag on BSide means ASide=exit only, BSide=nothing.

        BSide destinations are not added as entry_fogs because they can't
        be used as DAG connection entrances (FogMod handles arrival internally).
        """
        # Example: Auriza Side Tomb chest 30132216
        # ASide = dupejail (use the chest), BSide = dupehallway (arrive) with minorwarp
        fog = FogData(
            name="30132216",
            fog_id=30132216,
            aside=FogSide(area="zone_a", text="using the chest"),
            bside=FogSide(area="zone_b", text="arriving", tags=["minorwarp"]),
            tags=["dungeon", "catacomb"],  # No minorwarp at fog level
        )
        zone_fogs = classify_fogs([], [fog])

        # ASide is exit only
        assert (
            "zone_a" not in zone_fogs
            or fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        )
        assert fog in zone_fogs["zone_a"].exit_fogs

        # BSide has nothing (not usable as connection entrance)
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).entry_fogs
        )
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).exit_fogs
        )

    def test_minorwarp_on_aside(self):
        """Minorwarp tag on ASide means ASide=exit only, BSide=nothing."""
        # Example: Auriza Side Tomb chest 30132217
        # ASide = dupehallway (use the chest) with minorwarp, BSide = dupejail (arrive)
        fog = FogData(
            name="30132217",
            fog_id=30132217,
            aside=FogSide(area="zone_a", text="using the chest", tags=["minorwarp"]),
            bside=FogSide(area="zone_b", text="arriving"),
            tags=["dungeon", "catacomb"],  # No minorwarp at fog level
        )
        zone_fogs = classify_fogs([], [fog])

        # ASide is exit only
        assert (
            "zone_a" not in zone_fogs
            or fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        )
        assert fog in zone_fogs["zone_a"].exit_fogs

        # BSide has nothing
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).entry_fogs
        )
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).exit_fogs
        )

    def test_minorwarp_paired_provides_exits_only(self):
        """Paired minorwarp chests provide exits from both zones, no entries.

        Each zone gets an exit (the chest), but neither gets an entry_fog
        since minorwarp destinations can't be DAG connection targets.
        """
        # Two chests that PairWith each other (like Auriza Side Tomb 30132216/30132217)
        fog1 = FogData(
            name="30132216",
            fog_id=30132216,
            aside=FogSide(area="dupejail", text="using the chest"),
            bside=FogSide(area="dupehallway", text="arriving", tags=["minorwarp"]),
            tags=["dungeon", "catacomb"],
        )
        fog2 = FogData(
            name="30132217",
            fog_id=30132217,
            aside=FogSide(
                area="dupehallway", text="using the chest", tags=["minorwarp"]
            ),
            bside=FogSide(area="dupejail", text="arriving"),
            tags=["dungeon", "catacomb"],
        )
        zone_fogs = classify_fogs([], [fog1, fog2])

        # dupejail has: exit via fog1, no entry from minorwarps
        assert fog1 in zone_fogs["dupejail"].exit_fogs
        assert fog2 not in zone_fogs["dupejail"].entry_fogs

        # dupehallway has: exit via fog2, no entry from minorwarps
        assert fog2 in zone_fogs["dupehallway"].exit_fogs
        assert fog1 not in zone_fogs["dupehallway"].entry_fogs

    def test_minorwarp_at_fog_level(self):
        """Fog-level minorwarp tag follows same logic: ASide=exit, BSide=nothing."""
        # Example: Auriza Side Tomb chest 30132210 has minorwarp at fog level
        # ASide = hallway (use the chest), BSide = sidetomb (arrive)
        fog = FogData(
            name="30132210",
            fog_id=30132210,
            aside=FogSide(area="zone_a", text="using the chest"),
            bside=FogSide(area="zone_b", text="arriving"),
            tags=["dungeon", "minorwarp", "catacomb"],  # minorwarp at fog level
        )
        zone_fogs = classify_fogs([], [fog])

        # ASide is exit only
        assert fog in zone_fogs["zone_a"].exit_fogs
        assert (
            "zone_a" not in zone_fogs
            or fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        )

        # BSide has nothing
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).entry_fogs
        )
        assert (
            "zone_b" not in zone_fogs
            or fog not in zone_fogs.get("zone_b", ZoneFogs()).exit_fogs
        )

    def test_door_fog_excluded(self):
        """Door fogs (Morgott barriers) are excluded.

        Door fogs (tagged 'door') are pre-connected in FogMod's vanilla graph
        and cannot be redirected. They connect internal areas (e.g., sewer_mohg
        to sewer_preflame) and attempting to use them as exit fogs causes
        "Already matched" errors in FogMod.
        """
        # Real example: AEG099_002_9000 in sewers - Morgott barrier
        fog = FogData(
            name="AEG099_002_9000",
            fog_id=35001504,
            aside=FogSide(area="sewer_mohg", text="after Mohg's arena"),
            bside=FogSide(area="sewer_preflame", text="before Frenzied Flame"),
            tags=["door"],
        )
        zone_fogs = classify_fogs([fog], [])

        # Door fogs should be excluded from all zones
        assert (
            "sewer_mohg" not in zone_fogs
            or fog not in zone_fogs.get("sewer_mohg", ZoneFogs()).entry_fogs
        )
        assert (
            "sewer_mohg" not in zone_fogs
            or fog not in zone_fogs.get("sewer_mohg", ZoneFogs()).exit_fogs
        )
        assert (
            "sewer_preflame" not in zone_fogs
            or fog not in zone_fogs.get("sewer_preflame", ZoneFogs()).entry_fogs
        )
        assert (
            "sewer_preflame" not in zone_fogs
            or fog not in zone_fogs.get("sewer_preflame", ZoneFogs()).exit_fogs
        )

    def test_door_open_fog_excluded(self):
        """Door fogs with 'open' variant are also excluded.

        Some doors have 'door open' tags (e.g., Leyndell entrance barrier).
        These should also be excluded.
        """
        fog = FogData(
            name="AEG099_002_9000",
            fog_id=1045521500,
            aside=FogSide(area="outskirts_rampart", text="to Capital Rampart"),
            bside=FogSide(area="leyndell_start", text="to Leyndell"),
            tags=["door", "open"],
        )
        zone_fogs = classify_fogs([fog], [])

        # Door fogs should be excluded from all zones
        assert (
            "outskirts_rampart" not in zone_fogs
            or fog not in zone_fogs.get("outskirts_rampart", ZoneFogs()).entry_fogs
        )
        assert (
            "leyndell_start" not in zone_fogs
            or fog not in zone_fogs.get("leyndell_start", ZoneFogs()).entry_fogs
        )

    def test_split_fog_excluded(self):
        """Split fogs (ashen alternates) are excluded.

        Split fogs (e.g., ashen capital versions with SplitFrom) share the same
        logical connection as their canonical counterpart in FogMod's graph.
        They should not be used as separate entry/exit points.
        """
        # Canonical fog (normal version)
        fog_normal = FogData(
            name="AEG099_230_9000",
            fog_id=755894103,
            aside=FogSide(area="sidetomb", text="at entrance"),
            bside=FogSide(area="outskirts", text="at dungeon entrance"),
            tags=["dungeon", "catacomb"],
        )
        # Split fog (ashen version) - has split_from set
        fog_ashen = FogData(
            name="AEG099_230_9502",
            fog_id=755894107,
            aside=FogSide(area="sidetomb", text="at ashen entrance"),
            bside=FogSide(area="outskirts", text="at ashen dungeon entrance"),
            tags=["dungeon", "catacomb"],
            split_from="m60_45_52_00_AEG099_230_9000",  # Ashen split of canonical
        )
        zone_fogs = classify_fogs([fog_normal, fog_ashen], [])

        # Canonical fog should be included
        assert fog_normal in zone_fogs["sidetomb"].entry_fogs
        assert fog_normal in zone_fogs["sidetomb"].exit_fogs
        assert fog_normal in zone_fogs["outskirts"].entry_fogs
        assert fog_normal in zone_fogs["outskirts"].exit_fogs

        # Split fog should be excluded (not in any zone's fogs)
        assert fog_ashen not in zone_fogs.get("sidetomb", ZoneFogs()).entry_fogs
        assert fog_ashen not in zone_fogs.get("sidetomb", ZoneFogs()).exit_fogs
        assert fog_ashen not in zone_fogs.get("outskirts", ZoneFogs()).entry_fogs
        assert fog_ashen not in zone_fogs.get("outskirts", ZoneFogs()).exit_fogs

    def test_crawlonly_fog_included(self):
        """Crawlonly fogs are valid in SpeedFog (crawl=true).

        FogMod only marks crawlonly warps as unused when !crawl.
        Since SpeedFog uses crawl=true, they create valid graph edges.
        """
        fog = FogData(
            name="AEG099_230_9000",
            fog_id=12345,
            aside=FogSide(area="zone_a", text="at gate"),
            bside=FogSide(area="zone_b", text="at gate"),
            tags=["crawlonly"],
        )
        zone_fogs = classify_fogs([fog], [])
        # crawlonly fogs should be included as bidirectional
        assert fog in zone_fogs["zone_a"].exit_fogs
        assert fog in zone_fogs["zone_b"].exit_fogs

    @pytest.mark.parametrize(
        "tag", ["caveonly", "catacombonly", "forgeonly", "gaolonly"]
    )
    def test_dungeon_only_fog_excluded(self, tag):
        """Dungeon-entrance-only fogs are excluded.

        FogMod marks caveonly/catacombonly/forgeonly/gaolonly warps as unused
        in crawl mode with req_backportal=true (SpeedFog's standard config).
        They don't create graph edges. See Graph.cs:1069-1076.
        """
        fog = FogData(
            name="AEG099_232_9000",
            fog_id=42032840,
            aside=FogSide(area="zone_a", text="at entrance"),
            bside=FogSide(area="zone_b", text="at gate"),
            tags=[tag],
        )
        zone_fogs = classify_fogs([fog], [])
        assert fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        assert fog not in zone_fogs.get("zone_a", ZoneFogs()).exit_fogs
        assert fog not in zone_fogs.get("zone_b", ZoneFogs()).entry_fogs
        assert fog not in zone_fogs.get("zone_b", ZoneFogs()).exit_fogs

    def test_backportal_selfwarp(self):
        """Backportal warps become selfwarps, added to ASide only.

        With req_backportal=true, FogMod reassigns BSide.Area = ASide.Area
        (Graph.cs:1079-1095). They're added to both entry and exit fogs
        for the ASide zone only.
        """
        fog = FogData(
            name="42032840",
            fog_id=42032840,
            aside=FogSide(area="rauhbase_forge", text="return to entrance"),
            bside=FogSide(area="rauhbase_forge", text="arriving at entrance"),
            tags=["backportal", "dungeon", "alwaysback", "forge"],
        )
        zone_fogs = classify_fogs([], [fog])
        assert fog in zone_fogs["rauhbase_forge"].entry_fogs
        assert fog in zone_fogs["rauhbase_forge"].exit_fogs

    def test_returnpair_warp_unidirectional(self):
        """Returnpair warps are unidirectional: ASide=exit, BSide=entry only.

        FogMod creates warps with ASide as To edge (exit) and BSide as From
        edge (entrance only). BSide is NOT a To edge, so it cannot be used
        as an exit. Example: 34142851 (Fell Twins) ASide=leyndell_tower ->
        BSide=leyndell_tower_boss.
        """
        fog = FogData(
            name="34142851",
            fog_id=34142851,
            aside=FogSide(area="leyndell_tower", text="approaching the gate"),
            bside=FogSide(area="leyndell_tower_boss", text="inside the arena"),
            tags=["divine", "returnpair"],
        )
        zone_fogs = classify_fogs([], [fog])
        # ASide is exit only (no entry — it's a one-way warp)
        assert fog in zone_fogs["leyndell_tower"].exit_fogs
        assert fog not in zone_fogs.get("leyndell_tower", ZoneFogs()).entry_fogs
        # BSide is entry only (NOT exit — FogMod has no To edge for this)
        assert fog in zone_fogs["leyndell_tower_boss"].entry_fogs
        assert fog not in zone_fogs["leyndell_tower_boss"].exit_fogs

    def test_zone_cond_excludes_side_from_exit(self):
        """Side with zone-based Cond is excluded from exit fogs.

        Real case: Redmane sending gate (1050360600) has ASide Cond
        'OR altus outskirts gelmir caelid_radahn'. The vanilla sending gate
        is controlled by the festival flag — if conditions aren't met, it's
        disabled in-game, causing a softlock.
        """
        fog = FogData(
            name="1050360600",
            fog_id=1050360600,
            aside=FogSide(
                area="caelid_redmane",
                text="using the sending gate in Redmane Castle",
                tags=["neveropen"],
                cond="OR altus outskirts gelmir caelid_radahn",
            ),
            bside=FogSide(
                area="caelid",
                text="arriving at Impassable Greatbridge",
                tags=["open"],
            ),
            tags=["uniqueminor", "minorwarp"],
        )
        zone_fogs = classify_fogs([fog], [])

        # ASide has zone Cond → not a valid exit (sending gate may be disabled)
        assert fog not in zone_fogs.get("caelid_redmane", ZoneFogs()).exit_fogs

    def test_zone_cond_excludes_side_from_entry(self):
        """Side with zone-based Cond is excluded from entry fogs too."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(
                area="zone_a",
                text="",
                cond="OR other_zone another_zone",
            ),
            bside=FogSide(area="zone_b", text=""),
            tags=[],
        )
        zone_fogs = classify_fogs([fog], [])

        # ASide has zone Cond → not a valid entry either
        assert fog not in zone_fogs.get("zone_a", ZoneFogs()).entry_fogs
        # BSide has no Cond → still valid
        assert fog in zone_fogs["zone_b"].entry_fogs
        assert fog in zone_fogs["zone_b"].exit_fogs

    def test_self_referencing_cond_still_valid_exit(self):
        """Self-referencing Cond (drop indicator) does NOT exclude from exits.

        Example: catacomb ASide with cond=own_zone means you must already
        be there to use it (a drop). It's not a valid entry, but IS a
        valid exit — you can drop down to leave the zone.
        """
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(
                area="my_catacomb",
                text="dropping down",
                cond="my_catacomb",
            ),
            bside=FogSide(area="overworld", text=""),
            tags=[],
        )
        zone_fogs = classify_fogs([fog], [])

        # ASide with self-referencing cond: NOT a valid entry, but IS a valid exit
        assert fog not in zone_fogs.get("my_catacomb", ZoneFogs()).entry_fogs
        assert fog in zone_fogs.get("my_catacomb", ZoneFogs()).exit_fogs

    def test_key_item_cond_not_excluded(self):
        """Side with key-item-only Cond is NOT excluded (items are given)."""
        fog = FogData(
            name="test",
            fog_id=1,
            aside=FogSide(
                area="zone_a",
                text="",
                cond="rustykey",
            ),
            bside=FogSide(area="zone_b", text=""),
            tags=[],
        )
        zone_fogs = classify_fogs([fog], [])

        # Key item cond is guaranteed → still valid
        assert fog in zone_fogs["zone_a"].entry_fogs
        assert fog in zone_fogs["zone_a"].exit_fogs

    def test_runes_leyndell_cond_not_excluded(self):
        """ConfigVar alias runes_leyndell is guaranteed (all runes given).

        Real case: Deeproot→Leyndell sending gate (11002500) has ASide
        Cond 'runes_leyndell'. This expands to OR2 of Great Runes, all
        of which SpeedFog gives at start.
        """
        fog = FogData(
            name="11002500",
            fog_id=11002500,
            aside=FogSide(
                area="deeproot_boss",
                text="using the sending gate after Fia's Champions",
                cond="runes_leyndell",
            ),
            bside=FogSide(
                area="leyndell",
                text="arriving at Leyndell from Deeproot",
                tags=["neveropen"],
            ),
            tags=["unique", "underground"],
        )
        zone_fogs = classify_fogs([fog], [])

        # runes_leyndell is guaranteed → ASide is a valid exit
        assert fog in zone_fogs["deeproot_boss"].exit_fogs

    def test_treekindling_cond_not_excluded(self):
        """treekindling is guaranteed at start: warp 20012020's sides stay usable."""
        fog = FogData(
            name="20012020",
            fog_id=20012020,
            aside=FogSide(area="rauhruins_postromina", text="", cond="treekindling"),
            bside=FogSide(area="enirilim", text="", cond="treekindling"),
            tags=["unique"],
        )
        zone_fogs = classify_fogs([], [fog])
        # unique warp: treekindling guaranteed -> BSide is a valid entry
        assert fog in zone_fogs["enirilim"].entry_fogs


# =============================================================================
# Cluster Generation Tests
# =============================================================================


class TestGenerateClusters:
    """Tests for generate_clusters function."""

    def test_single_zone_cluster(self):
        """Zone with no connections forms singleton cluster."""
        graph = WorldGraph()
        zones = {"lonely"}

        clusters = generate_clusters(zones, graph)

        assert len(clusters) == 1
        assert clusters[0].zones == frozenset({"lonely"})

    def test_connected_zones_same_cluster(self):
        """Connected zones form one cluster."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)
        zones = {"a", "b"}

        clusters = generate_clusters(zones, graph)

        # Both starting from a or b should give same cluster
        assert len(clusters) == 1
        assert clusters[0].zones == frozenset({"a", "b"})

    def test_drop_creates_multiple_clusters(self):
        """Drop connection creates multiple entry points = multiple clusters."""
        graph = WorldGraph()
        graph.add_edge("top", "bottom", bidirectional=False)
        zones = {"top", "bottom"}

        clusters = generate_clusters(zones, graph)

        # Starting from top: reaches bottom -> cluster {top, bottom}
        # Starting from bottom: no reachable -> cluster {bottom}
        cluster_sets = {c.zones for c in clusters}
        assert frozenset({"top", "bottom"}) in cluster_sets
        assert frozenset({"bottom"}) in cluster_sets


class TestComputeClusterFogs:
    """Tests for compute_cluster_fogs function."""

    def test_entry_zones_all_bidirectional(self):
        """All zones are entry zones when all connections bidirectional."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)

        zone_fogs = {
            "a": ZoneFogs(
                entry_fogs=[FogData("f1", 1, FogSide("a", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f1", 1, FogSide("a", ""), FogSide("x", ""))],
            ),
            "b": ZoneFogs(
                entry_fogs=[FogData("f2", 2, FogSide("b", ""), FogSide("y", ""))],
                exit_fogs=[FogData("f2", 2, FogSide("b", ""), FogSide("y", ""))],
            ),
        }

        cluster = Cluster(zones=frozenset({"a", "b"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # Both zones are entry zones, so entry_fogs from both
        assert len(cluster.entry_fogs) == 2

    def test_entry_zones_with_drop(self):
        """Only top zone is entry zone when drop exists."""
        graph = WorldGraph()
        graph.add_edge("top", "bottom", bidirectional=False)

        zone_fogs = {
            "top": ZoneFogs(
                entry_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
            ),
            "bottom": ZoneFogs(
                entry_fogs=[
                    FogData("f_bot", 2, FogSide("bottom", ""), FogSide("y", ""))
                ],
                exit_fogs=[
                    FogData("f_bot", 2, FogSide("bottom", ""), FogSide("y", ""))
                ],
            ),
        }

        cluster = Cluster(zones=frozenset({"top", "bottom"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # Only top is entry zone
        entry_zones = {f["zone"] for f in cluster.entry_fogs}
        assert "top" in entry_zones
        assert "bottom" not in entry_zones

        # Both are in exit_fogs
        exit_zones = {f["zone"] for f in cluster.exit_fogs}
        assert "top" in exit_zones
        assert "bottom" in exit_zones

    def test_oneway_entry_zones_with_drop(self):
        """One-way drop marks entry zone as oneway_entry_zone."""
        graph = WorldGraph()
        graph.add_edge("top", "bottom", bidirectional=False)

        zone_fogs = {
            "top": ZoneFogs(
                entry_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
            ),
            "bottom": ZoneFogs(
                entry_fogs=[
                    FogData("f_bot", 2, FogSide("bottom", ""), FogSide("y", ""))
                ],
                exit_fogs=[
                    FogData("f_bot", 2, FogSide("bottom", ""), FogSide("y", ""))
                ],
            ),
        }

        cluster = Cluster(zones=frozenset({"top", "bottom"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert cluster.oneway_entry_zones == frozenset({"top"})

    def test_oneway_entry_zones_bidirectional(self):
        """No oneway entry zones when links are bidirectional."""
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)

        zone_fogs = {
            "a": ZoneFogs(
                entry_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
            ),
            "b": ZoneFogs(
                entry_fogs=[FogData("f_b", 2, FogSide("b", ""), FogSide("y", ""))],
                exit_fogs=[FogData("f_b", 2, FogSide("b", ""), FogSide("y", ""))],
            ),
        }

        cluster = Cluster(zones=frozenset({"a", "b"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert cluster.oneway_entry_zones == frozenset()

    def test_oneway_entry_zones_with_return_path(self):
        """If deep zone has bidirectional back, entry zone is NOT oneway."""
        graph = WorldGraph()
        graph.add_edge("top", "bottom", bidirectional=False)
        graph.add_edge("bottom", "top", bidirectional=True)

        zone_fogs = {
            "top": ZoneFogs(
                entry_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
            ),
            "bottom": ZoneFogs(
                entry_fogs=[FogData("f_b", 2, FogSide("bottom", ""), FogSide("y", ""))],
                exit_fogs=[FogData("f_b", 2, FogSide("bottom", ""), FogSide("y", ""))],
            ),
        }

        cluster = Cluster(zones=frozenset({"top", "bottom"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert cluster.oneway_entry_zones == frozenset()

    def test_same_fog_id_different_zones_creates_separate_entries(self):
        """Same fog_id in different zones creates separate exit entries.

        This tests the fix for multi-zone clusters where a fog gate
        connects two zones within the cluster. Each side of the gate
        should be listed as a separate exit.
        """
        graph = WorldGraph()
        graph.add_edge("boss_room", "post_boss", bidirectional=True)

        # The fog "shared_gate" exists in both zones (two sides of same gate)
        zone_fogs = {
            "boss_room": ZoneFogs(
                entry_fogs=[
                    FogData(
                        "shared_gate",
                        100,
                        FogSide("boss_room", ""),
                        FogSide("post_boss", ""),
                    )
                ],
                exit_fogs=[
                    FogData(
                        "shared_gate",
                        100,
                        FogSide("boss_room", ""),
                        FogSide("post_boss", ""),
                    ),
                    FogData("exit_a", 101, FogSide("boss_room", ""), FogSide("x", "")),
                ],
            ),
            "post_boss": ZoneFogs(
                entry_fogs=[
                    FogData(
                        "shared_gate",
                        100,
                        FogSide("post_boss", ""),
                        FogSide("boss_room", ""),
                    )
                ],
                exit_fogs=[
                    FogData(
                        "shared_gate",
                        100,
                        FogSide("post_boss", ""),
                        FogSide("boss_room", ""),
                    ),
                    FogData("exit_b", 102, FogSide("post_boss", ""), FogSide("y", "")),
                ],
            ),
        }

        cluster = Cluster(zones=frozenset({"boss_room", "post_boss"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # Should have 4 exits: shared_gate from boss_room, shared_gate from post_boss,
        # exit_a from boss_room, exit_b from post_boss
        assert len(cluster.exit_fogs) == 4

        # Verify we have shared_gate from both zones
        shared_exits = [f for f in cluster.exit_fogs if f["fog_id"] == "shared_gate"]
        assert len(shared_exits) == 2
        shared_zones = {f["zone"] for f in shared_exits}
        assert shared_zones == {"boss_room", "post_boss"}

    def test_fog_text_propagated_to_cluster_fogs(self):
        """Gate-level Text propagates into cluster entry/exit fog dicts."""
        graph = WorldGraph()

        fog = FogData(
            "gate1",
            1,
            FogSide("zone_a", "side A"),
            FogSide("zone_b", "side B"),
            text="Main Gate",
            tags=[],
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[fog], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert cluster.entry_fogs[0]["text"] == "Main Gate"
        assert cluster.exit_fogs[0]["text"] == "Main Gate"
        # Side text from ASide (zone_a matches ASide area)
        assert cluster.entry_fogs[0]["side_text"] == "side A"
        assert cluster.exit_fogs[0]["side_text"] == "side A"

    def test_fog_without_text_omits_key(self):
        """Fog without text does not add text key to cluster fog dicts."""
        graph = WorldGraph()

        fog = FogData("gate1", 1, FogSide("zone_a", ""), FogSide("zone_b", ""), tags=[])
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[fog], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert "text" not in cluster.entry_fogs[0]
        assert "text" not in cluster.exit_fogs[0]
        assert "side_text" not in cluster.entry_fogs[0]
        assert "side_text" not in cluster.exit_fogs[0]

    def test_side_text_matches_zone(self):
        """Side text uses the text from the side matching the fog's zone."""
        graph = WorldGraph()

        fog = FogData(
            "gate1",
            1,
            FogSide("zone_a", "from zone A side"),
            FogSide("zone_b", "from zone B side"),
            text="Gate Name",
            tags=[],
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[fog], exit_fogs=[fog]),
            "zone_b": ZoneFogs(entry_fogs=[fog], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a", "zone_b"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # Find entry/exit by zone
        entry_a = next(e for e in cluster.entry_fogs if e["zone"] == "zone_a")
        entry_b = next(e for e in cluster.entry_fogs if e["zone"] == "zone_b")
        exit_a = next(e for e in cluster.exit_fogs if e["zone"] == "zone_a")
        exit_b = next(e for e in cluster.exit_fogs if e["zone"] == "zone_b")

        assert entry_a["side_text"] == "from zone A side"
        assert entry_b["side_text"] == "from zone B side"
        assert exit_a["side_text"] == "from zone A side"
        assert exit_b["side_text"] == "from zone B side"

    def test_main_tag_propagated_from_bside(self):
        """Main tag on BSide propagates to entry dict when BSide is the entry zone."""
        graph = WorldGraph()

        fog = FogData(
            "boss_gate",
            1,
            FogSide("outside", ""),
            FogSide("boss_room", "", tags=["main"]),
            tags=[],
        )
        zone_fogs = {
            "boss_room": ZoneFogs(entry_fogs=[fog], exit_fogs=[]),
        }

        cluster = Cluster(zones=frozenset({"boss_room"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.entry_fogs) == 1
        assert cluster.entry_fogs[0].get("main") is True

    def test_main_tag_propagated_from_aside(self):
        """Main tag on ASide propagates when ASide is the entry zone."""
        graph = WorldGraph()

        fog = FogData(
            "boss_gate",
            1,
            FogSide("boss_room", "", tags=["Main"]),  # case-insensitive
            FogSide("outside", ""),
            tags=[],
        )
        zone_fogs = {
            "boss_room": ZoneFogs(entry_fogs=[fog], exit_fogs=[]),
        }

        cluster = Cluster(zones=frozenset({"boss_room"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.entry_fogs) == 1
        assert cluster.entry_fogs[0].get("main") is True

    def test_main_tag_absent_when_no_main(self):
        """Entry dict has no main key when neither side has main tag."""
        graph = WorldGraph()

        fog = FogData(
            "side_gate",
            2,
            FogSide("outside", ""),
            FogSide("boss_room", ""),
            tags=[],
        )
        zone_fogs = {
            "boss_room": ZoneFogs(entry_fogs=[fog], exit_fogs=[]),
        }

        cluster = Cluster(zones=frozenset({"boss_room"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.entry_fogs) == 1
        assert "main" not in cluster.entry_fogs[0]

    def test_main_tag_not_set_from_wrong_side(self):
        """Main tag on the opposite side (not entering this zone) is ignored."""
        graph = WorldGraph()

        # Main is on ASide (outside), but we're entering boss_room via BSide
        fog = FogData(
            "gate",
            3,
            FogSide("outside", "", tags=["main"]),
            FogSide("boss_room", ""),
            tags=[],
        )
        zone_fogs = {
            "boss_room": ZoneFogs(entry_fogs=[fog], exit_fogs=[]),
        }

        cluster = Cluster(zones=frozenset({"boss_room"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.entry_fogs) == 1
        assert "main" not in cluster.entry_fogs[0]

    def test_prune_unreachable_zones(self):
        """Zones unreachable from entry fog zones are pruned."""
        # Pattern: C --drop--> B <--bidir--> A (entry fog), C --> D (exit fog)
        # Cluster {A, B, C, D} from flood-fill starting at C
        # Entry fogs only at A -> reachable = {A, B} -> prune C, D
        graph = WorldGraph()
        graph.add_edge("c", "b", bidirectional=False)  # drop
        graph.add_edge("a", "b", bidirectional=True)
        graph.add_edge("c", "d", bidirectional=False)

        zone_fogs = {
            "a": ZoneFogs(
                entry_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
            ),
            "d": ZoneFogs(
                entry_fogs=[],
                exit_fogs=[FogData("f_d", 2, FogSide("d", ""), FogSide("y", ""))],
            ),
        }

        cluster = Cluster(zones=frozenset({"a", "b", "c", "d"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert cluster.zones == frozenset({"a", "b"})
        exit_zones = {f["zone"] for f in cluster.exit_fogs}
        assert "d" not in exit_zones
        assert "a" in exit_zones

    def test_no_pruning_when_all_reachable(self):
        """No zones pruned when all are reachable from entry fog zones."""
        graph = WorldGraph()
        graph.add_edge("top", "bottom", bidirectional=False)  # drop

        zone_fogs = {
            "top": ZoneFogs(
                entry_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_top", 1, FogSide("top", ""), FogSide("x", ""))],
            ),
            "bottom": ZoneFogs(
                entry_fogs=[],
                exit_fogs=[
                    FogData("f_bot", 2, FogSide("bottom", ""), FogSide("y", ""))
                ],
            ),
        }

        cluster = Cluster(zones=frozenset({"top", "bottom"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # top is entry zone and has entry fog, bottom reachable via drop
        assert cluster.zones == frozenset({"top", "bottom"})
        exit_zones = {f["zone"] for f in cluster.exit_fogs}
        assert "bottom" in exit_zones

    def test_same_fog_id_different_zones_creates_separate_entries_for_entries(self):
        """Same fog_id in different zones creates separate entry entries."""
        graph = WorldGraph()
        graph.add_edge("zone_a", "zone_b", bidirectional=True)

        # Both zones have the same fog as entry
        zone_fogs = {
            "zone_a": ZoneFogs(
                entry_fogs=[
                    FogData(
                        "shared_entry",
                        200,
                        FogSide("zone_a", ""),
                        FogSide("zone_b", ""),
                    )
                ],
                exit_fogs=[],
            ),
            "zone_b": ZoneFogs(
                entry_fogs=[
                    FogData(
                        "shared_entry",
                        200,
                        FogSide("zone_b", ""),
                        FogSide("zone_a", ""),
                    )
                ],
                exit_fogs=[],
            ),
        }

        cluster = Cluster(zones=frozenset({"zone_a", "zone_b"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        # Should have 2 entries: shared_entry from zone_a, shared_entry from zone_b
        assert len(cluster.entry_fogs) == 2

        entry_zones = {f["zone"] for f in cluster.entry_fogs}
        assert entry_zones == {"zone_a", "zone_b"}

    def test_pruning_creates_deduplication_opportunity(self):
        """Two clusters with different zones become identical after pruning."""
        # Cluster 1: {a, b, c} where c is unreachable from a
        # Cluster 2: {a, b}
        # After pruning cluster 1 -> {a, b} = same as cluster 2
        graph = WorldGraph()
        graph.add_edge("a", "b", bidirectional=True)
        graph.add_edge("c", "b", bidirectional=False)  # drop, c unreachable from a

        zone_fogs = {
            "a": ZoneFogs(
                entry_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
                exit_fogs=[FogData("f_a", 1, FogSide("a", ""), FogSide("x", ""))],
            ),
            "b": ZoneFogs(
                entry_fogs=[],
                exit_fogs=[FogData("f_b", 2, FogSide("b", ""), FogSide("y", ""))],
            ),
        }

        cluster1 = Cluster(zones=frozenset({"a", "b", "c"}))
        cluster2 = Cluster(zones=frozenset({"a", "b"}))
        compute_cluster_fogs(cluster1, graph, zone_fogs)
        compute_cluster_fogs(cluster2, graph, zone_fogs)

        # After pruning, cluster1.zones == cluster2.zones
        assert cluster1.zones == cluster2.zones
        assert cluster1.zones == frozenset({"a", "b"})


# =============================================================================
# Filter Tests
# =============================================================================


class TestGetEvergaolZones:
    """Tests for get_evergaol_zones function."""

    def test_evergaol_zones_from_warps(self):
        """Zones connected by evergaol warps are collected."""
        # Entry warp into evergaol
        entry_warp = FogData(
            name="1033452805",
            fog_id=1033452805,
            aside=FogSide(area="liurnia", text="entering evergaol"),
            bside=FogSide(area="liurnia_evergaol_bols", text="arriving"),
            tags=["evergaol", "returnpair"],
        )
        # Return warp from evergaol
        return_warp = FogData(
            name="1033452806",
            fog_id=1033452806,
            aside=FogSide(area="liurnia_evergaol_bols", text="exiting"),
            bside=FogSide(area="liurnia", text="arriving outside"),
            tags=["evergaol", "return"],
        )

        evergaol_zones = get_evergaol_zones([], [entry_warp, return_warp])

        # Both the evergaol zone and the connected overworld zone are collected
        assert "liurnia_evergaol_bols" in evergaol_zones
        assert "liurnia" in evergaol_zones

    def test_non_evergaol_warps_ignored(self):
        """Warps without evergaol tag don't contribute zones."""
        normal_warp = FogData(
            name="normal_warp",
            fog_id=12345,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["dungeon"],
        )

        evergaol_zones = get_evergaol_zones([], [normal_warp])

        assert len(evergaol_zones) == 0

    def test_evergaol_entrances_also_checked(self):
        """Entrances with evergaol tag are also processed."""
        evergaol_entrance = FogData(
            name="evergaol_fog",
            fog_id=99999,
            aside=FogSide(area="overworld", text=""),
            bside=FogSide(area="evergaol_arena", text=""),
            tags=["evergaol"],
        )

        evergaol_zones = get_evergaol_zones([evergaol_entrance], [])

        assert "overworld" in evergaol_zones
        assert "evergaol_arena" in evergaol_zones


class TestShouldExcludeArea:
    """Tests for should_exclude_area function."""

    def test_exclude_dlc(self):
        """DLC areas excluded when exclude_dlc=True."""
        area = AreaData(name="dlc_area", text="", maps=[], tags=["dlc"])
        assert (
            should_exclude_area(area, exclude_dlc=True, exclude_overworld=False) is True
        )
        assert (
            should_exclude_area(area, exclude_dlc=False, exclude_overworld=False)
            is False
        )

    def test_exclude_overworld(self):
        """Overworld areas excluded when exclude_overworld=True."""
        area = AreaData(name="limgrave", text="", maps=[], tags=["overworld"])
        assert (
            should_exclude_area(area, exclude_dlc=False, exclude_overworld=True) is True
        )
        assert (
            should_exclude_area(area, exclude_dlc=False, exclude_overworld=False)
            is False
        )

    def test_exclude_unused(self):
        """Unused areas always excluded."""
        area = AreaData(name="unused_area", text="", maps=[], tags=["unused"])
        assert (
            should_exclude_area(area, exclude_dlc=False, exclude_overworld=False)
            is True
        )

    def test_crawlclosed_bypasses_overworld_filter(self):
        """Overworld areas tagged `crawlclosed` are kept even when overworld is excluded.

        `crawlclosed` marks overworld zones bounded by fog gates that behave
        like closed dungeons (the Rauh ruins). FogMod itself does not read the
        tag, but it captures the property we need at the area-filter level.
        """
        area = AreaData(
            name="rauhruins_west",
            text="",
            maps=[],
            tags=["dlc", "overworld", "crawlclosed"],
        )
        assert (
            should_exclude_area(area, exclude_dlc=False, exclude_overworld=True)
            is False
        )
        # Sanity: a plain overworld area without crawlclosed is still excluded.
        plain = AreaData(name="limgrave", text="", maps=[], tags=["overworld"])
        assert (
            should_exclude_area(plain, exclude_dlc=False, exclude_overworld=True)
            is True
        )
        # Sanity: `crawlclosed` without `overworld` does not change anything
        # (the bypass only applies inside the overworld branch).
        no_overworld = AreaData(
            name="hypothetical", text="", maps=[], tags=["crawlclosed"]
        )
        assert (
            should_exclude_area(no_overworld, exclude_dlc=False, exclude_overworld=True)
            is False
        )


class TestGetZoneType:
    """Tests for get_zone_type function."""

    def test_start_zone(self):
        """Zone with start tag."""
        area = AreaData(
            name="chapel_start", text="", maps=["m10_01_00_00"], tags=["start"]
        )
        assert get_zone_type(area) == "start"

    def test_legacy_dungeon(self):
        """Zone on legacy dungeon map."""
        area = AreaData(name="stormveil", text="", maps=["m10_00_00_00"], tags=[])
        assert get_zone_type(area) == "legacy_dungeon"

    def test_catacomb(self):
        """Zone on catacomb map returns mini_dungeon."""
        area = AreaData(name="test_catacomb", text="", maps=["m30_01_00_00"], tags=[])
        assert get_zone_type(area) == "mini_dungeon"

    def test_cave(self):
        """Zone on cave map returns mini_dungeon."""
        area = AreaData(name="test_cave", text="", maps=["m31_01_00_00"], tags=[])
        assert get_zone_type(area) == "mini_dungeon"

    def test_tunnel(self):
        """Zone on tunnel map returns mini_dungeon."""
        area = AreaData(name="test_tunnel", text="", maps=["m32_01_00_00"], tags=[])
        assert get_zone_type(area) == "mini_dungeon"

    def test_gaol(self):
        """Zone on gaol map returns mini_dungeon."""
        area = AreaData(name="test_gaol", text="", maps=["m39_01_00_00"], tags=[])
        assert get_zone_type(area) == "mini_dungeon"


class TestResolveZoneType:
    """Tests for _resolve_zone_type function."""

    def test_metadata_type_override(self):
        """Metadata type override takes precedence over heuristic."""
        area = AreaData(name="my_zone", text="", maps=["m10_00_00_00"], tags=[])
        zones_meta = {"my_zone": {"type": "final_boss"}}
        result = _resolve_zone_type(
            "my_zone", zones_meta, {"my_zone": area}, set(), set()
        )
        assert result == "final_boss"

    def test_heuristic_fallback(self):
        """Falls back to heuristic when no metadata override."""
        area = AreaData(
            name="my_boss", text="", maps=["m10_00_00_00"], tags=[], has_boss=True
        )
        result = _resolve_zone_type(
            "my_boss", {}, {"my_boss": area}, {"my_boss"}, set()
        )
        assert result == "major_boss"

    def test_unknown_zone_returns_other(self):
        """Unknown zone (not in meta or areas) returns 'other'."""
        result = _resolve_zone_type("missing", {}, {}, set(), set())
        assert result == "other"


class TestGetPrimaryZone:
    """Tests for get_primary_zone function."""

    def test_single_zone(self):
        """Single zone is always primary."""
        area = AreaData(name="only_zone", text="", maps=["m10_00_00_00"], tags=[])
        result = get_primary_zone(
            frozenset({"only_zone"}), {}, {"only_zone": area}, set(), set()
        )
        assert result == "only_zone"

    def test_higher_type_wins(self):
        """Zone with higher type priority becomes primary."""
        areas = {
            "dungeon": AreaData(
                name="dungeon", text="", maps=["m30_01_00_00"], tags=[]
            ),
            "boss": AreaData(
                name="boss", text="", maps=["m10_00_00_00"], tags=[], has_boss=True
            ),
        }
        result = get_primary_zone(
            frozenset({"dungeon", "boss"}), {}, areas, {"boss"}, set()
        )
        assert result == "boss"

    def test_alphabetical_tiebreak(self):
        """Same type priority breaks tie alphabetically."""
        areas = {
            "zone_b": AreaData(name="zone_b", text="", maps=["m10_00_00_00"], tags=[]),
            "zone_a": AreaData(name="zone_a", text="", maps=["m10_00_00_00"], tags=[]),
        }
        result = get_primary_zone(
            frozenset({"zone_b", "zone_a"}), {}, areas, set(), set()
        )
        assert result == "zone_a"

    def test_metadata_override_affects_priority(self):
        """Metadata type override changes which zone is primary."""
        areas = {
            "plain_zone": AreaData(
                name="plain_zone", text="", maps=["m10_00_00_00"], tags=[]
            ),
            "overridden": AreaData(
                name="overridden", text="", maps=["m10_00_00_00"], tags=[]
            ),
        }
        # Without override, both are "other" -> alphabetical wins
        result_no_meta = get_primary_zone(
            frozenset({"plain_zone", "overridden"}), {}, areas, set(), set()
        )
        assert result_no_meta == "overridden"  # alphabetical

        # With override, overridden becomes major_boss
        zones_meta = {"overridden": {"type": "major_boss"}}
        result_with_meta = get_primary_zone(
            frozenset({"plain_zone", "overridden"}), zones_meta, areas, set(), set()
        )
        assert result_with_meta == "overridden"  # by priority


# =============================================================================
# Filter and Enrich Tests (metadata overrides)
# =============================================================================


def _make_cluster_with_fogs(zones: frozenset[str]) -> Cluster:
    """Helper: create a cluster with minimal entry/exit fogs."""
    primary = sorted(zones)[0]
    return Cluster(
        zones=zones,
        entry_fogs=[{"fog_id": f"entry_{primary}", "zone": primary}],
        exit_fogs=[{"fog_id": f"exit_{primary}", "zone": primary}],
    )


class TestClusterWeightAggregation:
    """Tests for the cluster weight computed by filter_and_enrich_clusters."""

    @staticmethod
    def _areas(*names: str) -> dict[str, AreaData]:
        return {
            n: AreaData(name=n, text=n.title(), maps=["m10_00_00_00"], tags=[])
            for n in names
        }

    @staticmethod
    def _enrich(clusters, areas, metadata):
        return filter_and_enrich_clusters(
            clusters,
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

    def test_multi_zone_weight_uses_log_aggregation(self):
        """Two zones at weight 2 aggregate to 2 * (1 + 0.5 ln 2) = 2.69,
        kept at one decimal (the raw value, not a coarser grid)."""
        metadata = {
            "defaults": {"legacy_dungeon": 10},
            "zones": {"stormveil": {"weight": 2}, "liurnia": {"weight": 2}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"stormveil", "liurnia"}))

        result = self._enrich([cluster], self._areas("stormveil", "liurnia"), metadata)

        assert len(result) == 1
        assert result[0].weight == 2.7

    BANDS = {"early": 1.13, "mid": 1.88, "late": 2.32}

    def test_band_table_on_a_major_boss_zone(self):
        """A {early, mid, late} weight is kept per band; the scalar weight
        is the mid value."""
        metadata = {
            "defaults": {},
            "zones": {"mohg": {"type": "major_boss", "weight": self.BANDS}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"mohg"}))

        result = self._enrich([cluster], self._areas("mohg"), metadata)

        assert result[0].weights == (1.13, 1.88, 2.32)
        assert result[0].weight == 1.88

    def test_flat_weight_has_no_bands(self):
        metadata = {
            "defaults": {},
            "zones": {"mohg": {"type": "major_boss", "weight": 2}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"mohg"}))

        result = self._enrich([cluster], self._areas("mohg"), metadata)

        assert result[0].weights is None
        assert result[0].weight == 2

    def test_band_table_on_a_dungeon_is_rejected(self):
        metadata = {
            "defaults": {},
            "zones": {"stormveil": {"type": "legacy_dungeon", "weight": self.BANDS}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))

        with pytest.raises(ValueError, match=r"\[zones\.stormveil\].*legacy_dungeon"):
            self._enrich([cluster], self._areas("stormveil"), metadata)

    @pytest.mark.parametrize(
        "table",
        [
            {"early": 1, "mid": 2},
            {"early": 1, "mid": 2, "late": 3, "final": 4},
            {"early": 1, "mid": 0, "late": 3},
            {"early": 1, "mid": "2", "late": 3},
        ],
    )
    def test_malformed_band_table_is_rejected(self, table):
        metadata = {
            "defaults": {},
            "zones": {"mohg": {"type": "major_boss", "weight": table}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"mohg"}))

        with pytest.raises(ValueError, match=r"\[zones\.mohg\]"):
            self._enrich([cluster], self._areas("mohg"), metadata)

    def test_multi_zone_bands_aggregate_per_band(self):
        """A banded zone (1, 2, 3) with a flat zone (1): per band,
        avg * (1 + 0.5 ln 2), kept at two decimals."""
        metadata = {
            "defaults": {},
            "zones": {
                "boss": {
                    "type": "major_boss",
                    "weight": {"early": 1, "mid": 2, "late": 3},
                },
                "runup": {"type": "major_boss", "weight": 1},
            },
        }
        cluster = _make_cluster_with_fogs(frozenset({"boss", "runup"}))

        result = self._enrich([cluster], self._areas("boss", "runup"), metadata)

        assert result[0].weights == (1.35, 2.02, 2.69)
        assert result[0].weight == 2.02

    def test_cluster_override_with_bands(self):
        """A banded [clusters.<id>] weight replaces the aggregation; a flat
        one clears the bands the zones declared."""
        areas = self._areas("mohg")
        zones = {
            "mohg": {"type": "major_boss", "weight": {"early": 9, "mid": 9, "late": 9}}
        }
        probe = _make_cluster_with_fogs(frozenset({"mohg"}))
        self._enrich([probe], areas, {"defaults": {}, "zones": zones})
        cid = probe.cluster_id

        banded = self._enrich(
            [_make_cluster_with_fogs(frozenset({"mohg"}))],
            areas,
            {"defaults": {}, "zones": zones, "clusters": {cid: {"weight": self.BANDS}}},
        )
        flat = self._enrich(
            [_make_cluster_with_fogs(frozenset({"mohg"}))],
            areas,
            {"defaults": {}, "zones": zones, "clusters": {cid: {"weight": 3}}},
        )

        assert banded[0].weights == (1.13, 1.88, 2.32)
        assert (flat[0].weights, flat[0].weight) == (None, 3)

    def test_cluster_override_with_bands_on_a_dungeon_is_rejected(self):
        areas = self._areas("stormveil")
        metadata = {"defaults": {"legacy_dungeon": 10}, "zones": {}}
        probe = _make_cluster_with_fogs(frozenset({"stormveil"}))
        self._enrich([probe], areas, metadata)
        metadata["clusters"] = {probe.cluster_id: {"weight": self.BANDS}}

        with pytest.raises(ValueError, match=r"\[clusters\."):
            self._enrich(
                [_make_cluster_with_fogs(frozenset({"stormveil"}))], areas, metadata
            )

    def test_cluster_override_applied_verbatim(self, capsys):
        """An explicit [clusters.<id>] weight replaces the computed one
        as declared, without rounding or warning."""
        areas = self._areas("stormveil")
        metadata = {"defaults": {"legacy_dungeon": 10}, "zones": {}}
        # First pass to learn the generated cluster_id (set by enrichment)
        probe = _make_cluster_with_fogs(frozenset({"stormveil"}))
        self._enrich([probe], areas, metadata)
        metadata["clusters"] = {probe.cluster_id: {"weight": 2.7}}

        result = self._enrich(
            [_make_cluster_with_fogs(frozenset({"stormveil"}))], areas, metadata
        )

        assert result[0].weight == 2.7
        captured = capsys.readouterr()
        assert "Warning" not in captured.out + captured.err


class TestFilterAndEnrichMetadataTypeOverride:
    """Tests for metadata type overrides in filter_and_enrich_clusters."""

    def test_metadata_type_override(self):
        """Metadata 'type' field overrides heuristic zone type."""
        areas = {
            "belurat": AreaData(
                name="belurat", text="Belurat", maps=["m20_00_00_00"], tags=["dlc"]
            ),
        }
        metadata = {
            "defaults": {"legacy_dungeon": 10, "other": 2},
            "zones": {"belurat": {"type": "legacy_dungeon", "weight": 12}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"belurat"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "legacy_dungeon"

    def test_heuristic_type_when_no_metadata(self):
        """Without metadata override, heuristic type is used."""
        areas = {
            "stormveil": AreaData(
                name="stormveil", text="Stormveil", maps=["m10_00_00_00"], tags=[]
            ),
        }
        metadata = {"defaults": {"legacy_dungeon": 10}, "zones": {}}
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "legacy_dungeon"

    def test_orphan_cluster_declaration_warns(self, capsys):
        """Declarations under [clusters.<id>] that match no cluster warn.

        Cluster IDs are content-addressed by zone set; if a zone set changes
        (e.g., after a generator fix), the old ID stops matching and its
        overrides silently no-op. The generator emits a warning to surface
        these drifts.
        """
        areas = {
            "stormveil": AreaData(
                name="stormveil", text="Stormveil", maps=["m10_00_00_00"], tags=[]
            ),
        }
        metadata = {
            "defaults": {"legacy_dungeon": 10},
            "zones": {},
            "clusters": {"does_not_exist_zzzz": {"weight": 99}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))

        filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )
        # Warnings go to stderr so bootstrap.py can surface them while
        # keeping the tool's stdout progress quiet.
        captured = capsys.readouterr()
        assert "does_not_exist_zzzz" in captured.err
        assert "Warning" in captured.err

    def test_matched_cluster_declaration_does_not_warn(self, capsys):
        """A declaration matching a real cluster ID does not trigger a warning."""
        areas = {
            "stormveil": AreaData(
                name="stormveil", text="Stormveil", maps=["m10_00_00_00"], tags=[]
            ),
        }
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))
        metadata = {
            "defaults": {"legacy_dungeon": 10},
            "zones": {},
        }
        # First pass to learn the generated cluster_id, then rebuild metadata
        filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )
        metadata["clusters"] = {cluster.cluster_id: {"weight": 42}}
        cluster2 = _make_cluster_with_fogs(frozenset({"stormveil"}))

        filter_and_enrich_clusters(
            [cluster2],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )
        captured = capsys.readouterr()
        assert "Warning" not in captured.out + captured.err


class TestFilterAndEnrichDisplayNameOverride:
    """Tests for the [clusters.<id>] display_name override."""

    def test_display_name_override_used_in_json(self):
        """A display_name override lands on the cluster and in clusters_to_json,
        superseding _pick_display_name's heuristic result."""
        areas = {
            "stormveil": AreaData(
                name="stormveil",
                text="Stormveil Castle",
                maps=["m10_00_00_00"],
                tags=[],
            ),
        }
        metadata = {"defaults": {"legacy_dungeon": 10}, "zones": {}}
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))

        # First pass to learn the generated (content-addressed) cluster_id,
        # then rebuild metadata keyed on it (see
        # test_matched_cluster_declaration_does_not_warn above).
        filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )
        metadata["clusters"] = {cluster.cluster_id: {"display_name": "Custom Name"}}
        cluster2 = _make_cluster_with_fogs(frozenset({"stormveil"}))

        result = filter_and_enrich_clusters(
            [cluster2],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert result[0].display_name_override == "Custom Name"

        json_out = clusters_to_json(result, areas)
        assert json_out["clusters"][0]["display_name"] == "Custom Name"

    def test_display_name_override_absent_falls_back(self):
        """Without a display_name override, clusters_to_json still uses
        _pick_display_name's heuristic result."""
        areas = {
            "stormveil": AreaData(
                name="stormveil",
                text="Stormveil Castle",
                maps=["m10_00_00_00"],
                tags=[],
            ),
        }
        metadata = {"defaults": {"legacy_dungeon": 10}, "zones": {}}
        cluster = _make_cluster_with_fogs(frozenset({"stormveil"}))

        filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )
        metadata["clusters"] = {cluster.cluster_id: {"weight": 5}}
        cluster2 = _make_cluster_with_fogs(frozenset({"stormveil"}))

        result = filter_and_enrich_clusters(
            [cluster2],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert result[0].display_name_override == ""

        json_out = clusters_to_json(result, areas)
        assert json_out["clusters"][0]["display_name"] == "Stormveil Castle"


class TestFilterAndEnrichMetadataExclude:
    """Tests for metadata exclude flag in filter_and_enrich_clusters."""

    def test_exclude_flag_removes_cluster(self):
        """Cluster with excluded zone is filtered out."""
        areas = {
            "fissure_boss": AreaData(
                name="fissure_boss", text="", maps=["m20_01_00_00"], tags=["dlc"]
            ),
        }
        metadata = {
            "defaults": {"other": 2},
            "zones": {"fissure_boss": {"exclude": True}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"fissure_boss"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 0

    def test_no_exclude_flag_keeps_cluster(self):
        """Cluster without exclude flag is kept."""
        areas = {
            "ensis": AreaData(
                name="ensis", text="Ensis", maps=["m20_02_00_00"], tags=["dlc"]
            ),
        }
        metadata = {
            "defaults": {"legacy_dungeon": 10},
            "zones": {"ensis": {"type": "legacy_dungeon"}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"ensis"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1

    def test_exclude_multi_zone_cluster(self):
        """Cluster excluded when ANY zone has exclude flag."""
        areas = {
            "fissure_boss": AreaData(
                name="fissure_boss", text="", maps=["m20_01_00_00"], tags=["dlc"]
            ),
            "fissure_depths": AreaData(
                name="fissure_depths", text="", maps=["m20_01_00_00"], tags=["dlc"]
            ),
        }
        metadata = {
            "defaults": {"other": 2},
            "zones": {"fissure_boss": {"exclude": True}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"fissure_boss", "fissure_depths"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 0

    def test_leyndell2_erdtree_excluded_leyndell_erdtree_kept(self):
        """leyndell2_erdtree is excluded (no entry fogs), leyndell_erdtree is kept.

        leyndell2_erdtree has no usable entry fogs in FogMod's graph because
        its fog gate BSide has AlternateOf + altlogic tags, causing
        Graph.Construct() to skip it. The Maliketh condition on the world
        edge leyndell_erdtree → leyndell2_erdtree is removed in Program.cs.
        """
        areas = {
            "leyndell_erdtree": AreaData(
                name="leyndell_erdtree",
                text="Leyndell - Erdtree Entrance",
                maps=["m11_00_00_00"],
                tags=["trivial"],
            ),
            "leyndell2_erdtree": AreaData(
                name="leyndell2_erdtree",
                text="Ashen Leyndell - Erdtree Entrance",
                maps=["m11_05_00_00"],
                tags=["trivial"],
            ),
        }
        metadata = {
            "defaults": {"final_boss": 4},
            "zones": {
                "leyndell2_erdtree": {"exclude": True},
            },
        }
        cluster_pre = _make_cluster_with_fogs(frozenset({"leyndell_erdtree"}))
        cluster_ashen = _make_cluster_with_fogs(frozenset({"leyndell2_erdtree"}))

        result = filter_and_enrich_clusters(
            [cluster_pre, cluster_ashen],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        result_zones = {z for c in result for z in c.zones}
        assert "leyndell2_erdtree" not in result_zones
        assert "leyndell_erdtree" in result_zones


# =============================================================================
# DefeatFlag Tests
# =============================================================================


class TestParseAreaDefeatFlag:
    """Tests for DefeatFlag parsing in parse_area."""

    def test_parse_area_with_defeat_flag(self):
        """Area with DefeatFlag gets parsed correctly."""
        area_data = {
            "Name": "erdtree",
            "Text": "Erdtree",
            "Maps": "m11_10_00_00",
            "Tags": "final",
            "DefeatFlag": 19000800,
        }
        area = parse_area(area_data)
        assert area.defeat_flag == 19000800

    def test_parse_area_without_defeat_flag(self):
        """Area without DefeatFlag defaults to 0."""
        area_data = {
            "Name": "leyndell_erdtree",
            "Text": "Leyndell Erdtree",
            "Maps": "m11_00_00_00",
            "Tags": "trivial",
        }
        area = parse_area(area_data)
        assert area.defeat_flag == 0

    def test_parse_area_defeat_flag_string(self):
        """DefeatFlag as string (YAML parsing) is converted to int."""
        area_data = {
            "Name": "boss_zone",
            "Text": "Boss",
            "Maps": "m10_00_00_00",
            "DefeatFlag": "12345678",
        }
        area = parse_area(area_data)
        assert area.defeat_flag == 12345678


class TestFindDefeatFlag:
    """Tests for find_defeat_flag traversal function."""

    def test_direct_defeat_flag(self):
        """Zone with DefeatFlag returns it directly."""
        areas = {
            "boss_zone": AreaData(
                name="boss_zone", text="", maps=[], tags=[], defeat_flag=19000800
            ),
        }
        assert find_defeat_flag("boss_zone", areas, []) == 19000800

    def test_no_defeat_flag(self):
        """Zone with no reachable DefeatFlag returns 0."""
        areas = {
            "empty_zone": AreaData(name="empty_zone", text="", maps=[], tags=[]),
        }
        assert find_defeat_flag("empty_zone", areas, []) == 0

    def test_traversal_via_area_to(self):
        """DefeatFlag found via Area.To transition."""
        areas = {
            "zone_a": AreaData(
                name="zone_a",
                text="",
                maps=[],
                tags=[],
                to_connections=[WorldConnection(target_area="zone_b", text="")],
            ),
            "zone_b": AreaData(
                name="zone_b",
                text="",
                maps=[],
                tags=[],
                defeat_flag=99999,
            ),
        }
        assert find_defeat_flag("zone_a", areas, []) == 99999

    def test_traversal_via_norandom_fog(self):
        """DefeatFlag found via norandom fog gate."""
        areas = {
            "zone_a": AreaData(name="zone_a", text="", maps=[], tags=[]),
            "zone_b": AreaData(
                name="zone_b", text="", maps=[], tags=[], defeat_flag=88888
            ),
        }
        norandom_fog = FogData(
            name="norandom_gate",
            fog_id=1,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["norandom"],
        )
        assert find_defeat_flag("zone_a", areas, [norandom_fog]) == 88888

    def test_leyndell_erdtree_traversal(self):
        """Simulate leyndell_erdtree → leyndell2_erdtree → erdtree chain.

        This is the real-world case: leyndell_erdtree has no DefeatFlag,
        but erdtree (DefeatFlag=19000800) is reachable via Area.To +
        norandom fog gate.
        """
        areas = {
            "leyndell_erdtree": AreaData(
                name="leyndell_erdtree",
                text="Erdtree Sanctuary",
                maps=["m11_00_00_00"],
                tags=["trivial"],
                to_connections=[
                    WorldConnection(
                        target_area="leyndell2_erdtree",
                        text="to ashen capital",
                        cond="farumazula_maliketh",
                    )
                ],
            ),
            "leyndell2_erdtree": AreaData(
                name="leyndell2_erdtree",
                text="Erdtree Sanctuary (Ashen)",
                maps=["m11_00_00_00"],
                tags=[],
            ),
            "erdtree": AreaData(
                name="erdtree",
                text="Erdtree",
                maps=["m11_10_00_00"],
                tags=["final"],
                defeat_flag=19000800,
            ),
        }
        norandom_fog = FogData(
            name="erdtree_fog",
            fog_id=999,
            aside=FogSide(area="leyndell2_erdtree", text=""),
            bside=FogSide(area="erdtree", text=""),
            tags=["norandom"],
        )
        result = find_defeat_flag("leyndell_erdtree", areas, [norandom_fog])
        assert result == 19000800

    def test_depth_limit(self):
        """Traversal respects max_depth."""
        # Create a chain of 10 zones, defeat_flag at the end
        areas = {}
        for i in range(10):
            conns = (
                [WorldConnection(target_area=f"zone_{i + 1}", text="")] if i < 9 else []
            )
            areas[f"zone_{i}"] = AreaData(
                name=f"zone_{i}",
                text="",
                maps=[],
                tags=[],
                to_connections=conns,
                defeat_flag=77777 if i == 9 else 0,
            )

        # With depth 5, should not reach zone_9
        assert find_defeat_flag("zone_0", areas, [], max_depth=5) == 0
        # With depth 10, should reach it
        assert find_defeat_flag("zone_0", areas, [], max_depth=10) == 77777


class TestClusterDefeatFlag:
    """Tests for defeat_flag propagation to clusters."""

    def test_cluster_with_direct_defeat_flag(self):
        """Cluster zone with DefeatFlag gets it set."""
        areas = {
            "boss_zone": AreaData(
                name="boss_zone",
                text="Boss",
                maps=["m10_00_00_00"],
                tags=[],
                has_boss=True,
                defeat_flag=12345678,
            ),
        }
        metadata = {"defaults": {"boss_arena": 2}, "zones": {}}
        cluster = _make_cluster_with_fogs(frozenset({"boss_zone"}))

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert result[0].defeat_flag == 12345678

    def test_cluster_defeat_flag_via_traversal(self):
        """Cluster without direct DefeatFlag gets it via traversal."""
        areas = {
            "trivial_zone": AreaData(
                name="trivial_zone",
                text="Trivial",
                maps=["m11_00_00_00"],
                tags=["trivial"],
                to_connections=[WorldConnection(target_area="boss_zone", text="")],
            ),
            "boss_zone": AreaData(
                name="boss_zone",
                text="Boss",
                maps=["m11_10_00_00"],
                tags=["final"],
                defeat_flag=19000800,
            ),
        }
        metadata = {
            "defaults": {"other": 2, "final_boss": 4},
            "zones": {"trivial_zone": {"type": "final_boss"}},
        }
        cluster = _make_cluster_with_fogs(frozenset({"trivial_zone"}))

        # Need all_fogs for traversal (empty here since we traverse via Area.To)
        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            all_fogs=[],
        )

        assert len(result) == 1
        assert result[0].defeat_flag == 19000800


# =============================================================================
# IsCore / is_warp_edge_active Tests
# =============================================================================


class TestIsSideCore:
    """Tests for _is_side_core helper."""

    def test_no_optional_tags_is_core(self):
        """Side with no optional tags is core by default."""
        fog = FogData(
            name="13002500",
            fog_id=13002500,
            aside=FogSide(area="flamepeak_firegiant", text=""),
            bside=FogSide(area="flamepeak_erdtree", text=""),
            tags=["unique", "major"],
        )
        assert _is_side_core(fog, fog.aside) is True
        assert _is_side_core(fog, fog.bside) is True

    def test_divine_tag_not_core(self):
        """Side with 'divine' tag is not core (no req_divine option)."""
        fog = FogData(
            name="34152692",
            fog_id=34152692,
            aside=FogSide(area="leyndell_tower", text=""),
            bside=FogSide(area="leyndell_divinebridge", text=""),
            tags=["unique", "divine"],
        )
        # Both sides inherit 'divine' from fog-level tags
        assert _is_side_core(fog, fog.aside) is False
        assert _is_side_core(fog, fog.bside) is False

    def test_open_tag_not_core_in_crawl(self):
        """Side with 'open' tag is not core in crawl mode."""
        fog = FogData(
            name="1037462650",
            fog_id=1037462650,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text="", tags=["open"]),
            tags=["unique"],
        )
        assert _is_side_core(fog, fog.aside) is True
        assert _is_side_core(fog, fog.bside) is False

    def test_neveropen_without_open_is_core(self):
        """'neveropen' tag makes side core when 'open' is absent."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "neveropen"],
        )
        assert _is_side_core(fog, fog.aside) is True
        assert _is_side_core(fog, fog.bside) is True

    def test_open_takes_precedence_over_neveropen(self):
        """'open' takes precedence over 'neveropen' (matches FogMod Graph.cs:1167-1176)."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "open", "neveropen"],
        )
        # FogMod checks open first (else-if neveropen), so open wins
        assert _is_side_core(fog, fog.aside) is False
        assert _is_side_core(fog, fog.bside) is False

    def test_cave_tag_core_with_req(self):
        """Side with 'cave' tag is core (req_cave is in SpeedFog options)."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="cave_zone", text="", tags=["cave"]),
            tags=["unique"],
        )
        assert _is_side_core(fog, fog.bside) is True

    def test_colosseum_tag_not_core(self):
        """Side with 'colosseum' tag is not core (no req_colosseum option)."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="colosseum", text="", tags=["colosseum"]),
            tags=["unique"],
        )
        assert _is_side_core(fog, fog.bside) is False

    def test_rauhruins_tag_core_with_req(self):
        """Side with 'rauhruins' tag is core (req_rauhruins is in SpeedFog options)."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="scadualtus", text="", tags=["open"]),
            bside=FogSide(area="rauhruins_limited", text="", tags=["rauhruins"]),
            tags=["unique", "critical", "opensplit"],
        )
        assert _is_side_core(fog, fog.bside) is True

    def test_side_tags_combined_with_fog_tags(self):
        """Side tags and fog-level tags are combined for IsCore check."""
        # divine at fog level, cave at side level
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text="", tags=["cave"]),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "divine"],
        )
        # ASide has divine+cave → cave has req_cave → at least one → core
        assert _is_side_core(fog, fog.aside) is True
        # BSide has divine only → no req_divine → not core
        assert _is_side_core(fog, fog.bside) is False


class TestIsWarpEdgeActive:
    """Tests for is_warp_edge_active function."""

    def test_both_sides_core_is_active(self):
        """Warp with both sides core → edge active (usable exit)."""
        # 13002500: Melina's hand warp. Tags: unique major.
        # Neither unique nor major is an optional tag → both sides core.
        fog = FogData(
            name="13002500",
            fog_id=13002500,
            aside=FogSide(area="flamepeak_firegiant", text="Melina's hand"),
            bside=FogSide(area="flamepeak_erdtree", text="arriving"),
            tags=["unique", "major"],
        )
        assert is_warp_edge_active(fog) is True

    def test_divine_tower_inactive(self):
        """Divine tower warp → edge inactive (divine tag, no req_divine)."""
        fog = FogData(
            name="34152692",
            fog_id=34152692,
            aside=FogSide(area="leyndell_tower", text=""),
            bside=FogSide(area="leyndell_divinebridge", text=""),
            tags=["unique", "divine"],
        )
        assert is_warp_edge_active(fog) is False

    def test_bside_open_inactive(self):
        """Warp with BSide 'open' tag → edge inactive (crawl mode)."""
        fog = FogData(
            name="1037462650",
            fog_id=1037462650,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text="", tags=["open"]),
            tags=["unique"],
        )
        assert is_warp_edge_active(fog) is False

    def test_one_side_non_core_is_inactive(self):
        """Warp inactive if only one side is non-core."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="colosseum", text="", tags=["colosseum"]),
            tags=["unique"],
        )
        assert is_warp_edge_active(fog) is False

    def test_both_sides_have_enabled_optional_tags(self):
        """Warp active when both sides have optional tags with req_* enabled."""
        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text="", tags=["cave"]),
            bside=FogSide(area="zone_b", text="", tags=["tunnel"]),
            tags=["unique"],
        )
        assert is_warp_edge_active(fog) is True


class TestClassifyFogsOpensplitOverride:
    """Tests for opensplit override on unique warps with one open side.

    FogMod's `opensplit` tag (Graph.cs:1257-1266) allows a unique warp where
    one side is `open` (non-core in crawl mode) to keep its core side as a
    usable graph edge. The non-core side is dropped (added to Ignore).

    SpeedFog mirrors this via a per-warp override (zone_metadata.toml
    `[warps."<id>"] opensplit = true`) so we can promote warps that FogRando
    did not tag opensplit upstream (e.g., Sending Gate to Haligtree).
    """

    @staticmethod
    def _haligtree_warp() -> FogData:
        # 15002600: snowfield (open, ASide) -> haligtree (core, BSide)
        return FogData(
            name="15002600",
            fog_id=15002600,
            aside=FogSide(
                area="snowfield",
                text="using the Sending Gate in Ordina",
                tags=["open"],
            ),
            bside=FogSide(area="haligtree", text="arriving at the start of Haligtree"),
            tags=["unique", "legacy"],
        )

    def test_without_override_warp_is_skipped(self):
        """Without override, a unique warp with an open side is filtered out
        (current FogMod-parity behavior: the entire warp is marked unused)."""
        fog = self._haligtree_warp()

        zone_fogs = classify_fogs([], [fog])

        assert (
            "haligtree" not in zone_fogs or fog not in zone_fogs["haligtree"].entry_fogs
        )
        assert (
            "snowfield" not in zone_fogs or fog not in zone_fogs["snowfield"].exit_fogs
        )

    def test_override_makes_core_bside_an_entry(self):
        """With override, BSide (core) becomes a valid entry into haligtree."""
        fog = self._haligtree_warp()

        zone_fogs = classify_fogs([], [fog], opensplit_warp_ids={"15002600"})

        assert fog in zone_fogs["haligtree"].entry_fogs

    def test_override_does_not_make_non_core_aside_an_exit(self):
        """With override, ASide (open, non-core) is dropped — no exit from snowfield.

        This mirrors FogMod's `Ignore.Add((e.FullName, side3.Area))` for the
        non-core side under opensplit (Graph.cs:1259-1261).
        """
        fog = self._haligtree_warp()

        zone_fogs = classify_fogs([], [fog], opensplit_warp_ids={"15002600"})

        assert (
            "snowfield" not in zone_fogs or fog not in zone_fogs["snowfield"].exit_fogs
        )

    def test_override_does_not_make_core_bside_an_exit(self):
        """BSide is an entry only, never an exit (one-way warp semantics)."""
        fog = self._haligtree_warp()

        zone_fogs = classify_fogs([], [fog], opensplit_warp_ids={"15002600"})

        assert (
            "haligtree" not in zone_fogs or fog not in zone_fogs["haligtree"].exit_fogs
        )

    def test_override_with_unrelated_id_does_not_affect_warp(self):
        """An override id that doesn't match any warp leaves the filter unchanged."""
        fog = self._haligtree_warp()

        zone_fogs = classify_fogs([], [fog], opensplit_warp_ids={"99999999"})

        assert (
            "haligtree" not in zone_fogs or fog not in zone_fogs["haligtree"].entry_fogs
        )

    def test_override_aside_core_makes_aside_an_exit(self):
        """Symmetric case: when ASide is core and BSide carries 'open',
        opensplit promotes ASide as a valid exit_fog (no entry on either side)."""
        # Hypothetical: ASide.zone_a (core), BSide.zone_b ('open').
        fog = FogData(
            name="hypothetical",
            fog_id=88888888,
            aside=FogSide(area="zone_a", text="leaving zone_a"),
            bside=FogSide(area="zone_b", text="arriving in zone_b", tags=["open"]),
            tags=["unique", "legacy"],
        )

        zone_fogs = classify_fogs([], [fog], opensplit_warp_ids={"hypothetical"})

        assert fog in zone_fogs["zone_a"].exit_fogs
        # Non-core BSide is dropped — no entry to zone_b via this warp.
        assert "zone_b" not in zone_fogs or fog not in zone_fogs["zone_b"].entry_fogs

    def test_aside_core_opensplit_exit_not_filtered_as_unique(self):
        """An opensplit-overridden warp in exit_fogs must not be marked
        ``unique: true`` by compute_cluster_fogs.

        Regression guard for a latent bug: ``is_warp_edge_active`` still
        returns False for an opensplit warp (one side is non-core), so the
        unique-disabled branch in compute_cluster_fogs would otherwise tag
        the fog and downstream pruning would drop it from exit_fogs.
        """
        graph = WorldGraph()
        fog = FogData(
            name="hypothetical",
            fog_id=88888888,
            aside=FogSide(area="zone_a", text="leaving zone_a"),
            bside=FogSide(area="zone_b", text="arriving", tags=["open"]),
            tags=["unique", "legacy"],
            location=88888888,
        )
        zone_fogs = {"zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog])}

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(
            cluster, graph, zone_fogs, opensplit_warp_ids={"hypothetical"}
        )

        assert len(cluster.exit_fogs) == 1
        assert "unique" not in cluster.exit_fogs[0]


class TestExtractOpensplitWarpIds:
    """Tests for extract_opensplit_warp_ids metadata helper."""

    def test_empty_metadata(self):
        """No [warps] section yields an empty set."""
        assert extract_opensplit_warp_ids({}) == set()

    def test_single_opensplit_warp(self):
        """[warps."<id>"] opensplit=true yields the id."""
        meta = {"warps": {"15002600": {"opensplit": True}}}
        assert extract_opensplit_warp_ids(meta) == {"15002600"}

    def test_opensplit_false_excluded(self):
        """[warps."<id>"] opensplit=false is not in the set."""
        meta = {"warps": {"12052020": {"opensplit": False}}}
        assert extract_opensplit_warp_ids(meta) == set()

    def test_warp_without_opensplit_key_excluded(self):
        """A warp entry without an opensplit key is not in the set."""
        meta = {"warps": {"12052020": {"note": "kept for future use"}}}
        assert extract_opensplit_warp_ids(meta) == set()

    def test_multiple_warps_filtered(self):
        """Only warps with opensplit=true are returned."""
        meta = {
            "warps": {
                "15002600": {"opensplit": True},
                "12052020": {"opensplit": False},
                "99999999": {"opensplit": True},
            }
        }
        assert extract_opensplit_warp_ids(meta) == {"15002600", "99999999"}


class TestComputeClusterFogsUniqueClassification:
    """Tests for compute_cluster_fogs unique exit classification."""

    def test_usable_unique_exit_not_marked_unique(self):
        """Usable unique exits (both sides core) are NOT marked as 'unique'."""
        graph = WorldGraph()

        # Unique warp with no optional tags → both sides core → active
        fog = FogData(
            name="13002500",
            fog_id=13002500,
            aside=FogSide(area="zone_a", text="Melina's hand"),
            bside=FogSide(area="zone_b", text="arriving"),
            tags=["unique", "major"],
            location=13002500,
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.exit_fogs) == 1
        exit_fog = cluster.exit_fogs[0]
        assert "unique" not in exit_fog  # NOT marked unique
        assert exit_fog["location"] == 13002500  # Location preserved

    def test_disabled_unique_exit_marked_unique(self):
        """Disabled unique exits (non-core side) ARE marked as 'unique'."""
        graph = WorldGraph()

        # Unique warp with divine tag → non-core → inactive
        fog = FogData(
            name="34152692",
            fog_id=34152692,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "divine"],
            location=34152692,
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.exit_fogs) == 1
        exit_fog = cluster.exit_fogs[0]
        assert exit_fog.get("unique") is True  # Marked unique
        assert exit_fog["location"] == 34152692  # Location preserved

    def test_usable_unique_exit_without_location(self):
        """Usable unique exit without location has no location key."""
        graph = WorldGraph()

        fog = FogData(
            name="test",
            fog_id=999,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "major"],
            location=None,
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.exit_fogs) == 1
        assert "unique" not in cluster.exit_fogs[0]
        assert "location" not in cluster.exit_fogs[0]

    def test_warp_bonfire_propagated_to_exit_fogs(self):
        """WarpBonfire on ASide sets warp_bonfire=True in exit_fogs."""
        graph = WorldGraph()

        fog = FogData(
            name="test_warp",
            fog_id=888,
            aside=FogSide(area="zone_a", text="", warp_bonfire=12345),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "major"],
            location=99999,
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.exit_fogs) == 1
        assert cluster.exit_fogs[0]["warp_bonfire"] is True

    def test_no_warp_bonfire_when_absent(self):
        """Exit fog without WarpBonfire does NOT get warp_bonfire key."""
        graph = WorldGraph()

        fog = FogData(
            name="test_normal",
            fog_id=777,
            aside=FogSide(area="zone_a", text=""),
            bside=FogSide(area="zone_b", text=""),
            tags=["unique", "major"],
            location=88888,
        )
        zone_fogs = {
            "zone_a": ZoneFogs(entry_fogs=[], exit_fogs=[fog]),
        }

        cluster = Cluster(zones=frozenset({"zone_a"}))
        compute_cluster_fogs(cluster, graph, zone_fogs)

        assert len(cluster.exit_fogs) == 1
        assert "warp_bonfire" not in cluster.exit_fogs[0]


# =============================================================================
# Fog Reuse Default Tests
# =============================================================================


class TestComputeAllowEntryAsExit:
    """Tests for compute_allow_entry_as_exit function."""

    def test_boss_arena_with_two_exits(self):
        """boss_arena with 2+ exit fogs gets allow_entry_as_exit=True."""
        exit_fogs = [
            {"fog_id": "fog_a", "zone": "z1"},
            {"fog_id": "fog_b", "zone": "z1"},
        ]
        result = compute_allow_entry_as_exit(
            "boss_arena", exit_fogs, {}, frozenset({"z1"})
        )
        assert result is True

    def test_boss_arena_with_one_exit(self):
        """boss_arena with 1 exit fog still gets allow_entry_as_exit=True."""
        exit_fogs = [{"fog_id": "fog_a", "zone": "z1"}]
        result = compute_allow_entry_as_exit(
            "boss_arena", exit_fogs, {}, frozenset({"z1"})
        )
        assert result is True

    def test_major_boss_with_two_exits(self):
        """major_boss with 2+ exit fogs gets allow_entry_as_exit=True."""
        exit_fogs = [
            {"fog_id": "fog_a", "zone": "z1"},
            {"fog_id": "fog_b", "zone": "z1"},
        ]
        result = compute_allow_entry_as_exit(
            "major_boss", exit_fogs, {}, frozenset({"z1"})
        )
        assert result is True

    def test_major_boss_with_one_exit(self):
        """major_boss with 1 exit fog still gets allow_entry_as_exit=True."""
        exit_fogs = [{"fog_id": "fog_a", "zone": "z1"}]
        result = compute_allow_entry_as_exit(
            "major_boss", exit_fogs, {}, frozenset({"z1"})
        )
        assert result is True

    def test_mini_dungeon_with_two_exits(self):
        """mini_dungeon with 2+ exits gets allow_entry_as_exit=False."""
        exit_fogs = [
            {"fog_id": "fog_a", "zone": "z1"},
            {"fog_id": "fog_b", "zone": "z1"},
        ]
        result = compute_allow_entry_as_exit(
            "mini_dungeon", exit_fogs, {}, frozenset({"z1"})
        )
        assert result is False

    def test_override_false_on_boss_arena(self):
        """zone_metadata.toml can disable allow_entry_as_exit on a boss_arena."""
        exit_fogs = [
            {"fog_id": "fog_a", "zone": "z1"},
            {"fog_id": "fog_b", "zone": "z1"},
        ]
        zones_meta = {"z1": {"allow_entry_as_exit": False}}
        result = compute_allow_entry_as_exit(
            "boss_arena", exit_fogs, zones_meta, frozenset({"z1"})
        )
        assert result is False

    def test_override_true_on_mini_dungeon(self):
        """zone_metadata.toml can force allow_entry_as_exit on non-boss_arena."""
        exit_fogs = [
            {"fog_id": "fog_a", "zone": "z1"},
            {"fog_id": "fog_b", "zone": "z1"},
        ]
        zones_meta = {"z1": {"allow_entry_as_exit": True}}
        result = compute_allow_entry_as_exit(
            "mini_dungeon", exit_fogs, zones_meta, frozenset({"z1"})
        )
        assert result is True


class TestEntryAsExitInFilterAndEnrich:
    """Tests for entry-as-exit flag flowing through filter_and_enrich_clusters."""

    def test_boss_arena_type_override_with_two_exits(self):
        """boss_arena with type override and 2+ exits gets allow_entry_as_exit=True."""
        areas = {
            "zone_a": AreaData(
                name="zone_a", text="Zone A", maps=["m10_00_00_00"], tags=[]
            ),
        }
        metadata = {
            "defaults": {"boss_arena": 3},
            "zones": {"zone_a": {"type": "boss_arena"}},
        }
        cluster = Cluster(
            zones=frozenset({"zone_a"}),
            entry_fogs=[{"fog_id": "entry_a", "zone": "zone_a"}],
            exit_fogs=[
                {"fog_id": "exit_a", "zone": "zone_a"},
                {"fog_id": "entry_a", "zone": "zone_a"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert result[0].allow_entry_as_exit is True

    def test_boss_arena_one_exit_gets_true(self):
        """boss_arena with 1 exit still gets allow_entry_as_exit=True."""
        areas = {
            "zone_a": AreaData(
                name="zone_a", text="Zone A", maps=["m10_00_00_00"], tags=[]
            ),
        }
        metadata = {
            "defaults": {"boss_arena": 3},
            "zones": {"zone_a": {"type": "boss_arena"}},
        }
        cluster = Cluster(
            zones=frozenset({"zone_a"}),
            entry_fogs=[{"fog_id": "entry_a", "zone": "zone_a"}],
            exit_fogs=[{"fog_id": "exit_a", "zone": "zone_a"}],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert result[0].allow_entry_as_exit is True


class TestBossArenaOnewayExitPruning:
    """Boss arena clusters should exclude exits from oneway entry zones."""

    def test_boss_arena_prunes_exits_from_oneway_entry_zone(self):
        """Boss arena with one-way drop: exits in entry zone are removed."""
        areas = {
            "preboss": AreaData(
                name="preboss", text="Above Boss", maps=["m31_21_00_00"], tags=[]
            ),
            "boss": AreaData(
                name="boss",
                text="Boss Arena",
                maps=["m31_21_00_00"],
                tags=[],
                defeat_flag=31210800,
            ),
        }
        metadata = {
            "defaults": {"boss_arena": 3},
            "zones": {"boss": {"type": "boss_arena"}},
        }
        cluster = Cluster(
            zones=frozenset({"preboss", "boss"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "preboss"}],
            exit_fogs=[
                {"fog_id": "entry_fog", "zone": "preboss"},
                {"fog_id": "other_exit", "zone": "preboss"},
                {"fog_id": "boss_exit", "zone": "boss"},
                {"fog_id": "boss_warp", "zone": "boss"},
            ],
            oneway_entry_zones=frozenset({"preboss"}),
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        exit_fogs = {(f["fog_id"], f["zone"]) for f in result[0].exit_fogs}
        # All preboss exits removed (both entry fog and other_exit)
        assert ("entry_fog", "preboss") not in exit_fogs
        assert ("other_exit", "preboss") not in exit_fogs
        # Boss zone exits preserved
        assert ("boss_exit", "boss") in exit_fogs
        assert ("boss_warp", "boss") in exit_fogs

    def test_non_boss_cluster_keeps_all_exits(self):
        """Legacy dungeon with one-way drop: all exits preserved."""
        areas = {
            "courtyard": AreaData(
                name="courtyard",
                text="Courtyard",
                maps=["m14_00_00_00"],
                tags=[],
            ),
            "arena": AreaData(
                name="arena", text="Arena", maps=["m14_00_00_00"], tags=[]
            ),
        }
        metadata = {
            "defaults": {"legacy_dungeon": 10},
            "zones": {"courtyard": {"type": "legacy_dungeon"}},
        }
        cluster = Cluster(
            zones=frozenset({"courtyard", "arena"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "courtyard"}],
            exit_fogs=[
                {"fog_id": "entry_fog", "zone": "courtyard"},
                {"fog_id": "gate", "zone": "courtyard"},
                {"fog_id": "arena_exit", "zone": "arena"},
            ],
            oneway_entry_zones=frozenset({"courtyard"}),
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        # All exits preserved for non-boss cluster
        exit_fogs = {(f["fog_id"], f["zone"]) for f in result[0].exit_fogs}
        assert ("entry_fog", "courtyard") in exit_fogs
        assert ("gate", "courtyard") in exit_fogs
        assert ("arena_exit", "arena") in exit_fogs

    def test_boss_arena_with_oneway_to_postboss_keeps_entry_exits(self):
        """Boss in entry zone with one-way to postboss: entry exits preserved."""
        areas = {
            "boss": AreaData(
                name="boss",
                text="Boss Arena",
                maps=["m43_01_00_00"],
                tags=[],
                defeat_flag=43010800,
            ),
            "postboss": AreaData(
                name="postboss",
                text="After Boss",
                maps=["m43_01_00_00"],
                tags=[],
            ),
        }
        metadata = {
            "defaults": {"boss_arena": 3},
            "zones": {"boss": {"type": "boss_arena"}},
        }
        cluster = Cluster(
            zones=frozenset({"boss", "postboss"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "boss"}],
            exit_fogs=[
                {"fog_id": "entry_fog", "zone": "boss"},
                {"fog_id": "boss_warp", "zone": "boss"},
                {"fog_id": "post_exit", "zone": "postboss"},
            ],
            oneway_entry_zones=frozenset({"boss"}),
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        exit_fogs = {(f["fog_id"], f["zone"]) for f in result[0].exit_fogs}
        # Boss is in entry zone - player is NOT forced to take one-way
        # All exits preserved
        assert ("entry_fog", "boss") in exit_fogs
        assert ("boss_warp", "boss") in exit_fogs
        assert ("post_exit", "postboss") in exit_fogs

    def test_boss_arena_without_oneway_keeps_all_exits(self):
        """Boss arena without one-way links: all exits preserved."""
        areas = {
            "zone_a": AreaData(
                name="zone_a",
                text="Zone A",
                maps=["m10_00_00_00"],
                tags=[],
                defeat_flag=10000800,
            ),
        }
        metadata = {
            "defaults": {"boss_arena": 3},
            "zones": {"zone_a": {"type": "boss_arena"}},
        }
        cluster = Cluster(
            zones=frozenset({"zone_a"}),
            entry_fogs=[{"fog_id": "entry", "zone": "zone_a"}],
            exit_fogs=[
                {"fog_id": "entry", "zone": "zone_a"},
                {"fog_id": "back", "zone": "zone_a"},
            ],
            # No oneway entry zones (single zone or bidirectional)
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert len(result[0].exit_fogs) == 2


class TestMajorBossDowngrade:
    """Tests for downgrading major_boss clusters with skippable bosses.

    Multi-zone major_boss clusters where exits are reachable without passing
    through a boss zone should be downgraded to legacy_dungeon.
    """

    @staticmethod
    def _make_areas(**zone_defs: dict) -> dict[str, AreaData]:
        """Helper: create AreaData entries. Each value is a dict with optional
        keys: maps, tags, has_boss, defeat_flag."""
        areas = {}
        for name, opts in zone_defs.items():
            areas[name] = AreaData(
                name=name,
                text=opts.get("text", name),
                maps=opts.get("maps", ["m10_00_00_00"]),
                tags=opts.get("tags", []),
                has_boss=opts.get("has_boss", False),
                defeat_flag=opts.get("defeat_flag", 0),
            )
        return areas

    def test_skippable_boss_downgraded(self):
        """Cluster with exits reachable without passing through boss is downgraded."""
        # Layout: entry_zone -> boss_zone (one-way drop)
        #         entry_zone -> exploration_zone (bidirectional)
        # Entry in entry_zone, boss in boss_zone, exits in exploration_zone
        # → boss is skippable → downgrade to legacy_dungeon
        areas = self._make_areas(
            entry_zone={"maps": ["m10_00_00_00"]},
            boss_zone={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 999},
            exploration_zone={"maps": ["m10_00_00_00"]},
        )
        wg = WorldGraph()
        wg.add_edge("entry_zone", "boss_zone", bidirectional=False)
        wg.add_edge("entry_zone", "exploration_zone", bidirectional=True)

        cluster = Cluster(
            zones=frozenset({"entry_zone", "boss_zone", "exploration_zone"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "entry_zone"}],
            exit_fogs=[
                {"fog_id": "boss_exit", "zone": "boss_zone"},
                {"fog_id": "explore_exit", "zone": "exploration_zone"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4, "legacy_dungeon": 5}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "legacy_dungeon"

    def test_downgraded_cluster_drops_the_boss_zone_bands(self):
        """Bands describe the boss arena cluster. In a cluster downgraded to a
        dungeon, a banded boss zone counts for its mid value and the cluster
        keeps one weight, at one decimal."""
        areas = self._make_areas(
            entry_zone={"maps": ["m10_00_00_00"]},
            boss_zone={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 999},
            exploration_zone={"maps": ["m10_00_00_00"]},
        )
        wg = WorldGraph()
        wg.add_edge("entry_zone", "boss_zone", bidirectional=False)
        wg.add_edge("entry_zone", "exploration_zone", bidirectional=True)
        cluster = Cluster(
            zones=frozenset({"entry_zone", "boss_zone", "exploration_zone"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "entry_zone"}],
            exit_fogs=[
                {"fog_id": "boss_exit", "zone": "boss_zone"},
                {"fog_id": "explore_exit", "zone": "exploration_zone"},
            ],
        )
        metadata = {
            "defaults": {"other": 2, "legacy_dungeon": 2},
            "zones": {"boss_zone": {"weight": {"early": 1, "mid": 2, "late": 9}}},
        }

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            metadata,
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=wg,
        )

        assert result[0].cluster_type == "legacy_dungeon"
        assert result[0].weights is None
        # three zones at 2 (the boss zone's mid): 2 * (1 + 0.5 ln 3) = 3.1
        assert result[0].weight == 3.1

    def test_unskippable_boss_entry_in_boss_zone(self):
        """Cluster with entry directly in boss zone stays major_boss.

        Non-boss zone exits (post_boss) are pruned — only boss zone exits remain.
        """
        # Entry fog is in the boss zone itself → can't avoid the boss
        areas = self._make_areas(
            boss_zone={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 999},
            post_boss={"maps": ["m10_00_00_00"]},
        )
        wg = WorldGraph()
        wg.add_edge("boss_zone", "post_boss", bidirectional=False)

        cluster = Cluster(
            zones=frozenset({"boss_zone", "post_boss"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "boss_zone"}],
            exit_fogs=[
                {"fog_id": "boss_exit", "zone": "boss_zone"},
                {"fog_id": "post_exit", "zone": "post_boss"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "post_boss" not in exit_zones
        assert "boss_zone" in exit_zones

    def test_unskippable_boss_only_entry_fog_as_exit(self):
        """Cluster where only non-boss exit is the entry fog itself stays major_boss.

        Models Godskin Duo: entry on balcony, drop to boss arena. The balcony
        fog is both entry and exit, but taking that exit just goes back through
        the entrance gate — not an alternate route bypassing the boss.
        Non-boss balcony exit is pruned, only boss arena exits remain.
        """
        areas = self._make_areas(
            balcony={"maps": ["m13_00_00_00"]},
            boss_arena={"maps": ["m13_00_00_00"], "has_boss": True, "defeat_flag": 888},
        )
        wg = WorldGraph()
        wg.add_edge("balcony", "boss_arena", bidirectional=False)

        cluster = Cluster(
            zones=frozenset({"balcony", "boss_arena"}),
            entry_fogs=[{"fog_id": "balcony_fog", "zone": "balcony"}],
            exit_fogs=[
                {"fog_id": "balcony_fog", "zone": "balcony"},  # same fog as entry
                {"fog_id": "arena_exit", "zone": "boss_arena"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_arena"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "balcony" not in exit_zones
        assert "boss_arena" in exit_zones

    def test_bidi_entry_fogs_leading_outside_downgrade(self):
        """Multi-zone major_boss downgrades when bidi entries lead outside.

        Models academy_redwolf_8733: a small hub cluster {courtyard, redwolf}
        whose only entries are bidirectional fog gates in courtyard. Each
        gate's other side is a zone outside the cluster (rennala, rooftops),
        so the player can traverse the cluster (enter by one gate, leave by
        another) without fighting the boss. The boss becomes optional, which
        is the definition of legacy_dungeon.
        """
        areas = self._make_areas(
            courtyard={"maps": ["m14_00_00_00"]},
            redwolf={"maps": ["m14_00_00_00"], "has_boss": True, "defeat_flag": 999},
        )
        wg = WorldGraph()
        wg.add_edge("courtyard", "redwolf", bidirectional=False)

        # Three bidi fogs in courtyard, each connecting to a zone outside.
        all_fogs = [
            FogData(
                name="gate_rennala",
                fog_id=1,
                aside=FogSide(area="courtyard", text=""),
                bside=FogSide(area="rennala", text=""),
            ),
            FogData(
                name="gate_rooftops",
                fog_id=2,
                aside=FogSide(area="courtyard", text=""),
                bside=FogSide(area="rooftops", text=""),
            ),
            FogData(
                name="gate_back",
                fog_id=3,
                aside=FogSide(area="rooftops", text=""),
                bside=FogSide(area="courtyard", text=""),
            ),
        ]
        cluster = Cluster(
            zones=frozenset({"courtyard", "redwolf"}),
            entry_fogs=[
                {"fog_id": "gate_rennala", "zone": "courtyard"},
                {"fog_id": "gate_rooftops", "zone": "courtyard"},
                {"fog_id": "gate_back", "zone": "courtyard"},
            ],
            exit_fogs=[
                {"fog_id": "redwolf_front", "zone": "redwolf"},
                {"fog_id": "gate_rennala", "zone": "courtyard"},
                {"fog_id": "gate_rooftops", "zone": "courtyard"},
                {"fog_id": "gate_back", "zone": "courtyard"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4, "legacy_dungeon": 5}, "zones": {}},
            {"redwolf"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            all_fogs=all_fogs,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "legacy_dungeon"
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "redwolf" not in exit_zones
        # All three bidi courtyard fogs are preserved as exits
        exit_fog_ids = {f["fog_id"] for f in result[0].exit_fogs}
        assert exit_fog_ids == {"gate_rennala", "gate_rooftops", "gate_back"}

    def test_bidi_entry_single_fog_stays_major_boss(self):
        """Cardinality guard: cluster with a single bidi entry stays major_boss.

        Models farumazula_godskinduo_3b41: entry = single bidi fog on the
        balcony whose other side is the wider temple (outside the cluster).
        Without the guard this would spuriously downgrade to legacy_dungeon,
        but post-prune the cluster would have only one fog_id for both entry
        and exit — the DAG planner couldn't pick a meaningful (entry, exit)
        pair since allow_entry_as_exit defaults to False for legacy_dungeon.
        """
        areas = self._make_areas(
            balcony={"maps": ["m13_00_00_00"]},
            boss_arena={"maps": ["m13_00_00_00"], "has_boss": True, "defeat_flag": 888},
        )
        wg = WorldGraph()
        wg.add_edge("balcony", "boss_arena", bidirectional=False)

        all_fogs = [
            FogData(
                name="balcony_fog",
                fog_id=1,
                aside=FogSide(area="balcony", text=""),
                bside=FogSide(area="temple", text=""),  # outside cluster
            ),
        ]
        cluster = Cluster(
            zones=frozenset({"balcony", "boss_arena"}),
            entry_fogs=[{"fog_id": "balcony_fog", "zone": "balcony"}],
            exit_fogs=[
                {"fog_id": "balcony_fog", "zone": "balcony"},
                {"fog_id": "arena_exit_1", "zone": "boss_arena"},
                {"fog_id": "arena_exit_2", "zone": "boss_arena"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_arena"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            all_fogs=all_fogs,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"

    def test_bidi_entry_fog_back_inside_cluster_stays_major_boss(self):
        """Bidi entry whose other side is inside the cluster is not an exit.

        If the "other side" of an entry gate lands in another cluster zone,
        taking that gate still keeps the player inside the cluster (no
        bypass). The downgrade must not trigger on such a fog.
        """
        areas = self._make_areas(
            hall={"maps": ["m10_00_00_00"]},
            antechamber={"maps": ["m10_00_00_00"]},
            boss_arena={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 777},
        )
        wg = WorldGraph()
        wg.add_edge("hall", "antechamber", bidirectional=True)
        wg.add_edge("antechamber", "boss_arena", bidirectional=False)

        # Only bidi gate connects hall <-> antechamber, both inside cluster.
        all_fogs = [
            FogData(
                name="internal_gate",
                fog_id=1,
                aside=FogSide(area="hall", text=""),
                bside=FogSide(area="antechamber", text=""),
            ),
        ]
        cluster = Cluster(
            zones=frozenset({"hall", "antechamber", "boss_arena"}),
            entry_fogs=[{"fog_id": "internal_gate", "zone": "hall"}],
            exit_fogs=[
                {"fog_id": "internal_gate", "zone": "hall"},
                {"fog_id": "arena_exit", "zone": "boss_arena"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_arena"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            all_fogs=all_fogs,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"

    def test_no_world_graph_no_downgrade(self):
        """Without world_graph, skippability check is skipped but exits still pruned."""
        areas = self._make_areas(
            entry_zone={"maps": ["m10_00_00_00"]},
            boss_zone={
                "maps": ["m10_00_00_00"],
                "has_boss": True,
                "defeat_flag": 999,
            },
            exploration_zone={"maps": ["m10_00_00_00"]},
        )
        cluster = Cluster(
            zones=frozenset({"entry_zone", "boss_zone", "exploration_zone"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "entry_zone"}],
            exit_fogs=[
                {"fog_id": "boss_exit", "zone": "boss_zone"},
                {"fog_id": "explore_exit", "zone": "exploration_zone"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4, "legacy_dungeon": 5}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            # world_graph intentionally not passed
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"
        # Non-boss exits pruned even without world_graph
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "exploration_zone" not in exit_zones
        assert "boss_zone" in exit_zones

    def test_single_zone_major_boss_not_affected(self):
        """Single-zone major_boss cluster is never downgraded."""
        areas = self._make_areas(
            boss_zone={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 777},
        )

        cluster = Cluster(
            zones=frozenset({"boss_zone"}),
            entry_fogs=[{"fog_id": "entry", "zone": "boss_zone"}],
            exit_fogs=[{"fog_id": "exit", "zone": "boss_zone"}],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=WorldGraph(),
        )

        assert len(result) == 1
        assert result[0].cluster_type == "major_boss"

    def test_downgraded_cluster_exit_fogs_pruned(self):
        """Downgraded legacy_dungeon should not have exit fogs in boss zones.

        When a multi-zone major_boss is downgraded because the boss is
        skippable, exit fogs in boss zones must be removed. Otherwise
        the DAG generator may randomly select only boss-zone exits,
        forcing a mandatory boss fight in what should be a traversal cluster.
        """
        areas = self._make_areas(
            entry_zone={"maps": ["m10_00_00_00"]},
            boss_zone={"maps": ["m10_00_00_00"], "has_boss": True, "defeat_flag": 999},
            exploration_zone={"maps": ["m10_00_00_00"]},
        )
        wg = WorldGraph()
        wg.add_edge("entry_zone", "boss_zone", bidirectional=False)
        wg.add_edge("entry_zone", "exploration_zone", bidirectional=True)

        cluster = Cluster(
            zones=frozenset({"entry_zone", "boss_zone", "exploration_zone"}),
            entry_fogs=[{"fog_id": "entry_fog", "zone": "entry_zone"}],
            exit_fogs=[
                {"fog_id": "boss_exit", "zone": "boss_zone"},
                {"fog_id": "explore_exit", "zone": "exploration_zone"},
                {"fog_id": "entry_fog", "zone": "entry_zone"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4, "legacy_dungeon": 5}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
            world_graph=wg,
        )

        assert len(result) == 1
        assert result[0].cluster_type == "legacy_dungeon"
        # Boss-zone exits must be pruned
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "boss_zone" not in exit_zones
        assert "exploration_zone" in exit_zones
        assert "entry_zone" in exit_zones


# =============================================================================
# Boss Cluster Non-Boss Exit Pruning Tests
# =============================================================================


class TestBossClusterNonBossExitPruning:
    """Multi-zone boss clusters should only have exits from boss zones."""

    def test_major_boss_prunes_non_boss_exits(self):
        """Models volcano_temple: exits in non-boss zones are removed."""
        areas = {
            "boss_zone": AreaData(
                name="boss_zone",
                text="Boss",
                maps=["m16_00_00_00"],
                tags=[],
                has_boss=True,
                defeat_flag=16000850,
            ),
            "post_boss": AreaData(
                name="post_boss", text="Post", maps=["m16_00_00_00"], tags=[]
            ),
            "side_area": AreaData(
                name="side_area", text="Side", maps=["m16_00_00_00"], tags=[]
            ),
        }
        cluster = Cluster(
            zones=frozenset({"boss_zone", "post_boss", "side_area"}),
            entry_fogs=[{"fog_id": "entry", "zone": "boss_zone"}],
            exit_fogs=[
                {"fog_id": "entry", "zone": "boss_zone"},
                {"fog_id": "boss_back", "zone": "boss_zone"},
                {"fog_id": "post_exit", "zone": "post_boss"},
                {"fog_id": "side_exit", "zone": "side_area"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss_zone"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        exit_fogs = result[0].exit_fogs
        exit_zones = {f["zone"] for f in exit_fogs}
        assert exit_zones == {"boss_zone"}
        assert len(exit_fogs) == 2

    def test_boss_arena_prunes_non_boss_exits(self):
        """boss_arena clusters also get non-boss exits pruned."""
        areas = {
            "boss": AreaData(
                name="boss",
                text="Boss",
                maps=["m43_01_00_00"],
                tags=[],
                has_boss=True,
                defeat_flag=43010800,
            ),
            "postboss": AreaData(
                name="postboss", text="After", maps=["m43_01_00_00"], tags=[]
            ),
        }
        cluster = Cluster(
            zones=frozenset({"boss", "postboss"}),
            entry_fogs=[{"fog_id": "front", "zone": "boss"}],
            exit_fogs=[
                {"fog_id": "front", "zone": "boss"},
                {"fog_id": "postboss_exit", "zone": "postboss"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"boss_arena": 3}, "zones": {"boss": {"type": "boss_arena"}}},
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert "postboss" not in exit_zones
        assert "boss" in exit_zones

    def test_single_zone_boss_not_affected(self):
        """Single-zone boss clusters are not touched by pruning."""
        areas = {
            "boss": AreaData(
                name="boss",
                text="Boss",
                maps=["m10_00_00_00"],
                tags=[],
                has_boss=True,
                defeat_flag=10000800,
            ),
        }
        cluster = Cluster(
            zones=frozenset({"boss"}),
            entry_fogs=[{"fog_id": "gate", "zone": "boss"}],
            exit_fogs=[{"fog_id": "gate", "zone": "boss"}],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        assert len(result[0].exit_fogs) == 1

    def test_no_pruning_when_no_boss_zone_exits(self):
        """If no boss-zone exits exist, non-boss exits are kept as fallback."""
        areas = {
            "boss": AreaData(
                name="boss",
                text="Boss",
                maps=["m10_00_00_00"],
                tags=[],
                has_boss=True,
                defeat_flag=10000800,
            ),
            "other": AreaData(
                name="other", text="Other", maps=["m10_00_00_00"], tags=[]
            ),
        }
        cluster = Cluster(
            zones=frozenset({"boss", "other"}),
            entry_fogs=[{"fog_id": "entry", "zone": "boss"}],
            exit_fogs=[
                {"fog_id": "other_exit", "zone": "other"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {"defaults": {"major_boss": 4}, "zones": {}},
            {"boss"},
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        # Fallback: non-boss exit kept because no boss-zone exits exist
        assert len(result[0].exit_fogs) == 1
        assert result[0].exit_fogs[0]["zone"] == "other"

    def test_legacy_dungeon_not_affected(self):
        """Non-boss cluster types are not affected by pruning."""
        areas = {
            "main": AreaData(name="main", text="Main", maps=["m10_00_00_00"], tags=[]),
            "side": AreaData(name="side", text="Side", maps=["m10_00_00_00"], tags=[]),
        }
        cluster = Cluster(
            zones=frozenset({"main", "side"}),
            entry_fogs=[{"fog_id": "entry", "zone": "main"}],
            exit_fogs=[
                {"fog_id": "main_exit", "zone": "main"},
                {"fog_id": "side_exit", "zone": "side"},
            ],
        )

        result = filter_and_enrich_clusters(
            [cluster],
            areas,
            {
                "defaults": {"legacy_dungeon": 10},
                "zones": {"main": {"type": "legacy_dungeon"}},
            },
            set(),
            set(),
            exclude_dlc=False,
            exclude_overworld=False,
        )

        assert len(result) == 1
        exit_zones = {f["zone"] for f in result[0].exit_fogs}
        assert exit_zones == {"main", "side"}


# =============================================================================
# Cluster Constraints Serialization Tests
# =============================================================================


class TestClusterConstraintsSerialization:
    """Tests for proximity_groups/allowed_entries/allowed_exits serialization."""

    def test_proximity_groups_serialized(self):
        """proximity_groups appear in JSON output when non-empty."""
        cluster = Cluster(
            zones=frozenset({"z1"}),
            entry_fogs=[{"fog_id": "e1", "zone": "z1"}],
            exit_fogs=[{"fog_id": "x1", "zone": "z1"}],
            cluster_id="test_1234",
            cluster_type="mini_dungeon",
            weight=5,
            proximity_groups=[["e1", "x1"]],
        )
        areas = {
            "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
        }
        result = clusters_to_json([cluster], areas)
        c = result["clusters"][0]
        assert c["proximity_groups"] == [["e1", "x1"]]

    def test_allowed_entries_serialized(self):
        """allowed_entries appear in JSON output when non-empty."""
        cluster = Cluster(
            zones=frozenset({"z1"}),
            entry_fogs=[{"fog_id": "e1", "zone": "z1"}],
            exit_fogs=[{"fog_id": "x1", "zone": "z1"}],
            cluster_id="test_1234",
            cluster_type="mini_dungeon",
            weight=5,
            allowed_entries=["e1"],
        )
        areas = {
            "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
        }
        result = clusters_to_json([cluster], areas)
        c = result["clusters"][0]
        assert c["allowed_entries"] == ["e1"]

    def test_allowed_exits_serialized(self):
        """allowed_exits appear in JSON output when non-empty."""
        cluster = Cluster(
            zones=frozenset({"z1"}),
            entry_fogs=[{"fog_id": "e1", "zone": "z1"}],
            exit_fogs=[{"fog_id": "x1", "zone": "z1"}],
            cluster_id="test_1234",
            cluster_type="mini_dungeon",
            weight=5,
            allowed_exits=["x1"],
        )
        areas = {
            "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
        }
        result = clusters_to_json([cluster], areas)
        c = result["clusters"][0]
        assert c["allowed_exits"] == ["x1"]

    def test_empty_constraints_omitted(self):
        """Empty constraint fields are omitted from JSON output."""
        cluster = Cluster(
            zones=frozenset({"z1"}),
            entry_fogs=[{"fog_id": "e1", "zone": "z1"}],
            exit_fogs=[{"fog_id": "x1", "zone": "z1"}],
            cluster_id="test_1234",
            cluster_type="mini_dungeon",
            weight=5,
        )
        areas = {
            "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
        }
        result = clusters_to_json([cluster], areas)
        c = result["clusters"][0]
        assert "proximity_groups" not in c
        assert "allowed_entries" not in c
        assert "allowed_exits" not in c

    def test_band_weights_emitted_only_for_banded_clusters(self):
        def entry(weights):
            cluster = Cluster(
                zones=frozenset({"z1"}),
                cluster_id="test_1234",
                cluster_type="major_boss",
                weight=1.88,
                weights=weights,
            )
            areas = {
                "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
            }
            return clusters_to_json([cluster], areas)["clusters"][0]

        assert entry((1.13, 1.88, 2.32))["weights"] == {
            "early": 1.13,
            "mid": 1.88,
            "late": 2.32,
        }
        assert "weights" not in entry(None)
        assert entry(None)["weight"] == 1.88

    def test_version_is_1_11(self):
        """clusters.json version bumped to 1.11 (per-band weights)."""
        cluster = Cluster(
            zones=frozenset({"z1"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="test_1234",
            cluster_type="mini_dungeon",
            weight=5,
        )
        areas = {
            "z1": AreaData(name="z1", text="Zone 1", maps=["m10_00_00_00"], tags=[])
        }
        result = clusters_to_json([cluster], areas)
        assert result["version"] == "1.11"
        assert result["zone_conflicts"] == {}


class TestPickDisplayName:
    """Tests for _pick_display_name — choosing cluster display names."""

    def test_legacy_dungeon_prefers_non_boss_zone(self):
        """Legacy dungeon with a boss zone uses the non-boss zone name.

        Defensive coverage of _pick_display_name: the function picks the
        non-boss zone when a multi-zone legacy_dungeon cluster includes a
        boss arena (via drop connections or mini-fortress downgrades). Uses
        synthetic zone names to decouple the test from cluster generator
        invariants.
        """
        cluster = Cluster(
            zones=frozenset({"boss_zone", "normal_zone"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="test_cluster_0000",
            cluster_type="legacy_dungeon",
            weight=3,
            primary_zone="boss_zone",
        )
        areas = {
            "boss_zone": AreaData(
                name="boss_zone",
                text="Boss Name",
                maps=["m10_00_00_00"],
                tags=[],
                has_boss=True,
            ),
            "normal_zone": AreaData(
                name="normal_zone",
                text="Dungeon Location",
                maps=["m10_00_00_00"],
                tags=[],
            ),
        }
        zone_names = {
            "boss_zone": "Boss Name",
            "normal_zone": "Dungeon Location",
        }
        result = _pick_display_name(cluster, areas, zone_names)
        assert result == "Dungeon Location"

    def test_legacy_dungeon_single_non_boss_zone(self):
        """Legacy dungeon with only non-boss zones uses primary zone."""
        cluster = Cluster(
            zones=frozenset({"stormveil"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="stormveil_db4a",
            cluster_type="legacy_dungeon",
            weight=8,
            primary_zone="stormveil",
        )
        areas = {
            "stormveil": AreaData(
                name="stormveil",
                text="Stormveil Castle after Gate",
                maps=["m10_00_00_00"],
                tags=[],
            ),
        }
        zone_names = {"stormveil": "Stormveil Castle after Gate"}
        result = _pick_display_name(cluster, areas, zone_names)
        assert result == "Stormveil Castle after Gate"

    def test_boss_arena_uses_boss_name(self):
        """Boss arena cluster uses boss name (primary zone)."""
        cluster = Cluster(
            zones=frozenset({"godrick_arena"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="godrick_arena_1234",
            cluster_type="boss_arena",
            weight=3,
            primary_zone="godrick_arena",
        )
        areas = {
            "godrick_arena": AreaData(
                name="godrick_arena",
                text="Godrick the Grafted",
                maps=["m10_00_00_00"],
                tags=[],
                has_boss=True,
            ),
        }
        zone_names = {"godrick_arena": "Godrick the Grafted"}
        result = _pick_display_name(cluster, areas, zone_names)
        assert result == "Godrick the Grafted"

    def test_major_boss_uses_boss_name(self):
        """Major boss cluster uses boss name."""
        cluster = Cluster(
            zones=frozenset({"radahn"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="radahn_5678",
            cluster_type="major_boss",
            weight=5,
            primary_zone="radahn",
        )
        areas = {
            "radahn": AreaData(
                name="radahn",
                text="Starscourge Radahn",
                maps=["m60_00_00_00"],
                tags=[],
                has_boss=True,
            ),
        }
        zone_names = {"radahn": "Starscourge Radahn"}
        result = _pick_display_name(cluster, areas, zone_names)
        assert result == "Starscourge Radahn"

    def test_legacy_dungeon_all_boss_zones_uses_primary(self):
        """Legacy dungeon where all zones are boss zones falls back to primary."""
        cluster = Cluster(
            zones=frozenset({"boss_a", "boss_b"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="boss_a_abcd",
            cluster_type="legacy_dungeon",
            weight=3,
            primary_zone="boss_a",
        )
        areas = {
            "boss_a": AreaData(
                name="boss_a", text="Boss A", maps=[], tags=[], has_boss=True
            ),
            "boss_b": AreaData(
                name="boss_b", text="Boss B", maps=[], tags=[], has_boss=True
            ),
        }
        zone_names = {"boss_a": "Boss A", "boss_b": "Boss B"}
        result = _pick_display_name(cluster, areas, zone_names)
        assert result == "Boss A"

    def test_clusters_to_json_includes_display_name(self):
        """clusters_to_json output includes display_name per cluster."""
        cluster = Cluster(
            zones=frozenset({"z_boss", "z_area"}),
            entry_fogs=[],
            exit_fogs=[],
            cluster_id="z_boss_1234",
            cluster_type="legacy_dungeon",
            weight=5,
            primary_zone="z_boss",
        )
        areas = {
            "z_boss": AreaData(
                name="z_boss", text="Big Boss", maps=["m10"], tags=[], has_boss=True
            ),
            "z_area": AreaData(
                name="z_area", text="Nice Dungeon Area", maps=["m10"], tags=[]
            ),
        }
        result = clusters_to_json([cluster], areas)
        cluster_entry = result["clusters"][0]
        assert cluster_entry["display_name"] == "Nice Dungeon Area"


class TestApplyClusterMerges:
    """Tests for apply_cluster_merges function."""

    def test_basic_merge(self):
        """Merging zone A's cluster into zone B's cluster unions their zones."""
        cluster_a = Cluster(zones=frozenset({"zone_a"}))
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        metadata = {"zones": {"zone_a": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_a, cluster_b], metadata)

        assert len(result) == 1
        assert result[0].zones == frozenset({"zone_a", "zone_b"})

    def test_no_merges(self):
        """Without merge_into, clusters remain unchanged."""
        cluster_a = Cluster(zones=frozenset({"zone_a"}))
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        metadata = {"zones": {}}

        result = apply_cluster_merges([cluster_a, cluster_b], metadata)

        assert len(result) == 2

    def test_merge_target_not_found(self):
        """merge_into referencing unknown zone logs warning, keeps cluster."""
        cluster_a = Cluster(zones=frozenset({"zone_a"}))
        metadata = {"zones": {"zone_a": {"merge_into": "nonexistent"}}}

        result = apply_cluster_merges([cluster_a], metadata)

        # Cluster kept as-is when target not found
        assert len(result) == 1
        assert result[0].zones == frozenset({"zone_a"})

    def test_merge_multizone_source(self):
        """Source cluster with multiple zones merges all into target."""
        cluster_a = Cluster(zones=frozenset({"zone_a", "zone_a2"}))
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        metadata = {"zones": {"zone_a": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_a, cluster_b], metadata)

        assert len(result) == 1
        assert result[0].zones == frozenset({"zone_a", "zone_a2", "zone_b"})

    def test_merge_does_not_affect_other_clusters(self):
        """Unrelated clusters are preserved."""
        cluster_a = Cluster(zones=frozenset({"zone_a"}))
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        cluster_c = Cluster(zones=frozenset({"zone_c"}))
        metadata = {"zones": {"zone_a": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_a, cluster_b, cluster_c], metadata)

        assert len(result) == 2
        merged = next(c for c in result if "zone_b" in c.zones)
        assert merged.zones == frozenset({"zone_a", "zone_b"})
        other = next(c for c in result if "zone_c" in c.zones)
        assert other.zones == frozenset({"zone_c"})

    def test_duplicate_clusters_containing_merged_zone_are_removed(self):
        """If zone_a appears in multiple clusters, all are consumed by merge."""
        cluster_a1 = Cluster(zones=frozenset({"zone_a"}))
        cluster_a2 = Cluster(zones=frozenset({"zone_a", "zone_extra"}))
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        metadata = {"zones": {"zone_a": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_a1, cluster_a2, cluster_b], metadata)

        merged = next(c for c in result if "zone_b" in c.zones)
        assert "zone_a" in merged.zones
        assert "zone_extra" in merged.zones
        assert len(result) == 1
        # No leftover cluster containing zone_a
        assert all("zone_a" not in c.zones or "zone_b" in c.zones for c in result)

    def test_already_same_cluster_is_noop(self):
        """If source and target are already in the same cluster, nothing changes."""
        cluster_ab = Cluster(zones=frozenset({"zone_a", "zone_b"}))
        metadata = {"zones": {"zone_a": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_ab], metadata)

        assert len(result) == 1
        assert result[0].zones == frozenset({"zone_a", "zone_b"})

    def test_source_zone_not_in_any_cluster(self):
        """If source zone doesn't exist in any cluster, merge is silently skipped."""
        cluster_b = Cluster(zones=frozenset({"zone_b"}))
        metadata = {"zones": {"zone_missing": {"merge_into": "zone_b"}}}

        result = apply_cluster_merges([cluster_b], metadata)

        assert len(result) == 1
        assert result[0].zones == frozenset({"zone_b"})


class TestApplyClusterMergesIntegration:
    """Integration tests using real fog.txt data (skipped if unavailable)."""

    @pytest.fixture
    def real_data(self):
        """Load real fog.txt and metadata if available."""
        from pathlib import Path

        fog_txt = Path(__file__).parent.parent / "data" / "fog.txt"
        metadata_path = Path(__file__).parent.parent / "data" / "zone_metadata.toml"
        if not fog_txt.exists():
            pytest.skip("data/fog.txt not available")

        parsed = parse_fog_txt(fog_txt)
        areas = parsed["areas"]
        key_items = parsed["key_items"] | KEY_ITEMS
        zones_to_process = {
            name
            for name, area in areas.items()
            if not should_exclude_area(area, exclude_dlc=False, exclude_overworld=True)
            and name not in get_evergaol_zones(parsed["entrances"], parsed["warps"])
        }
        world_graph = build_world_graph(
            areas, key_items, allowed_zones=zones_to_process
        )
        zone_fogs = classify_fogs(parsed["entrances"], parsed["warps"], areas)
        metadata = load_metadata(metadata_path)

        clusters = generate_clusters(zones_to_process, world_graph)
        return clusters, metadata, world_graph, zone_fogs

    def test_no_merge_declarations_is_noop(self, real_data):
        """apply_cluster_merges is a no-op when no merge_into declarations exist."""
        clusters, metadata, world_graph, zone_fogs = real_data

        original_count = len(clusters)
        merged = apply_cluster_merges(clusters, metadata, zone_fogs=zone_fogs)
        assert len(merged) == original_count


class TestBuildZoneConflicts:
    """Tests for build_zone_conflicts extraction from metadata."""

    def test_zone_conflicts_extracted(self):
        """zone_conflicts from metadata are extracted correctly."""
        metadata = {
            "zones": {
                "zone_a": {"conflicts_with": ["zone_b"]},
                "zone_b": {"conflicts_with": ["zone_a"]},
            }
        }
        result = build_zone_conflicts(metadata)
        assert result == {"zone_a": ["zone_b"], "zone_b": ["zone_a"]}

    def test_empty_metadata(self):
        """No conflicts when metadata has no conflicts_with."""
        metadata = {"zones": {"zone_a": {"weight": 5}}}
        result = build_zone_conflicts(metadata)
        assert result == {}

    def test_no_zones_section(self):
        """No conflicts when metadata has no zones section."""
        result = build_zone_conflicts({})
        assert result == {}


class TestParseBossNames:
    def test_parses_defeat_flag_to_extra_name(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Classes:\n"
            "- Class: Boss\n"
            "Categories:\n"
            "- Name: AllEnemies\n"
            "  Classes:\n  - Boss\n"
            "Enemies:\n"
            "- ID: 10000800\n"
            "  Class: Boss\n"
            "  DefeatFlag: 10000800\n"
            "  ExtraName: Godrick the Grafted\n"
            "- ID: 11050850\n"
            "  Class: Boss\n"
            "  DefeatFlag: 11050850\n"
            "  ExtraName: Sir Gideon Ofnir, the All-Knowing\n"
        )
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt)

        assert result[10000800] == "Godrick the Grafted"
        assert result[11050850] == "Sir Gideon Ofnir, the All-Knowing"

    def test_prefers_names_key_over_extra_name(self, tmp_path):
        # The post-update enemy.txt carries the canonical name under
        # Important.Names.Key; it is cleaner than ExtraName (here the Key fixes
        # the "Goldfrey" typo). Key wins; ExtraName remains the fallback.
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Enemies:\n"
            "- ID: 11000850\n"
            "  Class: Boss\n"
            "  DefeatFlag: 11000850\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Godfrey, First Elden Lord\n"
            "  ExtraName: Goldfrey, First Elden Lord\n"
        )
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt)

        assert result[11000850] == "Godfrey, First Elden Lord"

    def test_group_fight_takes_its_tag_name(self, tmp_path):
        # A boss fought alongside a named helper is named after the fight
        # (boss_arena_tags.json), not after its first entity. A helper with
        # no name (summoned spirits) or a source missing from the tags keeps
        # the boss's own name.
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Enemies:\n"
            "- ID: 1049390800\n"
            "  Class: MinorBoss\n"
            "  DefeatFlag: 1049390800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Nox Monk\n"
            "- ID: 1049390801\n"
            "  Class: Helper\n"
            "  OwnedBy: 1049390800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Nox Swordstress\n"
            "- ID: 30030800\n"
            "  Class: MinorBoss\n"
            "  DefeatFlag: 30030800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Spiritcaller Snail\n"
            "- ID: 30030801\n"
            "  Class: Helper\n"
            "  OwnedBy: 30030800\n"
            "- ID: 31070800\n"
            "  Class: MinorBoss\n"
            "  DefeatFlag: 31070800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Kindred of Rot\n"
            "- ID: 31070801\n"
            "  Class: Helper\n"
            "  OwnedBy: 31070800\n"
            "  Important:\n"
            "    Names:\n"
            "      Key: Kindred of Rot\n"
        )
        tag_names = {
            1049390800: "Nox Duo",
            30030800: "Crucible Spiritcaller Snail",
        }
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt, tag_names)

        assert result[1049390800] == "Nox Duo"
        assert result[30030800] == "Spiritcaller Snail"
        assert result[31070800] == "Kindred of Rot"

    def test_strips_phase_suffix(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Classes:\n"
            "- Class: Boss\n"
            "Categories:\n"
            "- Name: AllEnemies\n  Classes:\n  - Boss\n"
            "Enemies:\n"
            "- ID: 1052520800\n"
            "  Class: Boss\n"
            "  DefeatFlag: 1252520800\n"
            "  ExtraName: Fire Giant 2\n"
        )
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt)

        assert result[1252520800] == "Fire Giant"

    def test_skips_non_boss_class(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Classes:\n"
            "- Class: Boss\n"
            "- Class: None\n"
            "Categories:\n"
            "- Name: AllEnemies\n  Classes:\n  - Boss\n"
            "Enemies:\n"
            "- ID: 99999\n"
            "  Class: None\n"
            "  DefeatFlag: 99999\n"
            "  ExtraName: Some NPC\n"
        )
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt)

        assert len(result) == 0

    def test_skips_boss_without_defeat_flag(self, tmp_path):
        enemy_txt = tmp_path / "enemy.txt"
        enemy_txt.write_text(
            "Classes:\n"
            "- Class: Boss\n"
            "Categories:\n"
            "- Name: AllEnemies\n  Classes:\n  - Boss\n"
            "Enemies:\n"
            "- ID: 88888\n"
            "  Class: Boss\n"
            "  ExtraName: Nameless Boss\n"
        )
        from generate_clusters import parse_boss_names

        result = parse_boss_names(enemy_txt)

        assert len(result) == 0

    def test_missing_file_returns_empty(self, tmp_path):
        from generate_clusters import parse_boss_names

        result = parse_boss_names(tmp_path / "nonexistent.txt")

        assert result == {}


class TestBossNameInClustersJson:
    def test_boss_name_added_to_matching_cluster(self):
        """Cluster with defeat_flag matching boss_names gets boss_name field."""
        from generate_clusters import Cluster, clusters_to_json

        cluster = Cluster(
            zones=frozenset({"boss_zone"}),
            cluster_type="major_boss",
            weight=2,
            cluster_id="boss_zone_ab12",
            defeat_flag=10000800,
            primary_zone="boss_zone",
        )
        areas = {
            "boss_zone": AreaData(
                name="boss_zone", text="Godrick", maps=["m10_00_00_00"], tags=[]
            ),
        }
        boss_names = {10000800: "Godrick the Grafted"}

        result = clusters_to_json([cluster], areas, boss_names=boss_names)

        entry = result["clusters"][0]
        assert entry["boss_name"] == "Godrick the Grafted"

    def test_no_boss_name_when_no_match(self):
        """Cluster without matching defeat_flag gets no boss_name."""
        from generate_clusters import Cluster, clusters_to_json

        cluster = Cluster(
            zones=frozenset({"dungeon_zone"}),
            cluster_type="legacy_dungeon",
            weight=3,
            cluster_id="dungeon_ab12",
            defeat_flag=0,
            primary_zone="dungeon_zone",
        )
        areas = {
            "dungeon_zone": AreaData(
                name="dungeon_zone", text="Some Dungeon", maps=["m10_00_00_00"], tags=[]
            ),
        }

        result = clusters_to_json([cluster], areas, boss_names={})

        entry = result["clusters"][0]
        assert "boss_name" not in entry

    def test_downgraded_cluster_strips_boss_fields(self):
        """Multi-zone major_boss clusters demoted to legacy_dungeon keep
        their defeat_flag on the Cluster object, but it must not leak into
        clusters.json. Same rule for boss_name.
        """
        from generate_clusters import Cluster, clusters_to_json

        cluster = Cluster(
            zones=frozenset({"leyndell", "leyndell_sanctuary"}),
            cluster_type="legacy_dungeon",
            weight=2,
            cluster_id="leyndell_sanctuary_25d4",
            defeat_flag=11000850,
            primary_zone="leyndell",
        )
        areas = {
            "leyndell": AreaData(
                name="leyndell", text="Leyndell", maps=["m11_00_00_00"], tags=[]
            ),
            "leyndell_sanctuary": AreaData(
                name="leyndell_sanctuary",
                text="Sanctuary",
                maps=["m11_00_00_00"],
                tags=[],
            ),
        }
        boss_names = {11000850: "Godfrey, First Elden Lord"}

        result = clusters_to_json([cluster], areas, boss_names=boss_names)

        entry = result["clusters"][0]
        assert "defeat_flag" not in entry
        assert "boss_name" not in entry


# =============================================================================
# Map Splits Tests
# =============================================================================


class TestMapSplits:
    @staticmethod
    def _splits():
        return {
            "zones": [
                {
                    "name": "upper",
                    "map": "m99_00_00_00",
                    "display_name": "Upper Half",
                    "tags": ["dlc"],
                    "split_from": "lower",
                    "cols": [],
                }
            ],
            "fogs": [
                {
                    "name": "AEG099_002_9900",
                    "map": "m99_00_00_00",
                    "id": 990001,
                    "text": "Split gate",
                    "make_from": "AEG099_002 AEG099_002_9000 1.0 2.0 3.0 90.0",
                    "aside": {"area": "lower", "text": "going up"},
                    "bside": {"area": "upper", "text": "arriving up"},
                }
            ],
        }

    def test_inject_adds_area_and_one_way_fog(self):
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, self._splits())
        assert "upper" in parsed["areas"]
        assert parsed["areas"]["upper"].maps == ["m99_00_00_00"]
        fog = parsed["entrances"][-1]
        zone_fogs = classify_fogs(parsed["entrances"], [])
        # one-way "unique" semantics: aside = exit only, bside = entry only
        assert fog in zone_fogs["lower"].exit_fogs
        assert fog not in zone_fogs["lower"].entry_fogs
        assert fog in zone_fogs["upper"].entry_fogs
        assert fog not in zone_fogs["upper"].exit_fogs

    def test_inject_rejects_existing_zone(self):
        parsed = {
            "areas": {"upper": AreaData(name="upper", text="X", maps=["m99"], tags=[])},
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        with pytest.raises(ValueError):
            inject_map_splits(parsed, self._splits())

    def test_inject_rejects_fog_name_collision_in_same_areas(self):
        parsed = {
            "areas": {"lower": AreaData(name="lower", text="L", maps=["m99"], tags=[])},
            "entrances": [
                FogData(
                    name="AEG099_002_9900",
                    fog_id=1,
                    aside=FogSide(area="lower", text=""),
                    bside=FogSide(area="elsewhere", text=""),
                )
            ],
            "warps": [],
            "key_items": set(),
        }
        with pytest.raises(ValueError):
            inject_map_splits(parsed, self._splits())

    def test_inject_allows_same_fog_name_in_other_map(self):
        parsed = {
            "areas": {"lower": AreaData(name="lower", text="L", maps=["m99"], tags=[])},
            "entrances": [
                FogData(
                    name="AEG099_002_9900",
                    fog_id=1,
                    aside=FogSide(area="unrelated_zone_a", text=""),
                    bside=FogSide(area="unrelated_zone_b", text=""),
                )
            ],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, self._splits())  # must not raise
        assert any(
            f.name == "AEG099_002_9900" and f.aside.area == "lower"
            for f in parsed["entrances"]
        )

    def test_inject_rejects_fog_name_collision_against_warp(self):
        parsed = {
            "areas": {"lower": AreaData(name="lower", text="L", maps=["m99"], tags=[])},
            "entrances": [],
            "warps": [
                FogData(
                    name="AEG099_002_9900",
                    fog_id=1,
                    aside=FogSide(area="lower", text=""),
                    bside=FogSide(area="elsewhere", text=""),
                )
            ],
            "key_items": set(),
        }
        with pytest.raises(ValueError):
            inject_map_splits(parsed, self._splits())

    def test_inject_rejects_collision_between_two_synthetic_fogs(self):
        """Two synthetic fogs sharing a name/area within the same
        map_splits.toml must collide, mirroring the C# side which rechecks
        against its own growing Entrances list as it injects."""
        parsed = {
            "areas": {"lower": AreaData(name="lower", text="L", maps=["m99"], tags=[])},
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        splits = self._splits()
        splits["zones"] = []  # avoid the "upper" zone being added twice
        duplicate_fog = dict(splits["fogs"][0])
        splits["fogs"] = [splits["fogs"][0], duplicate_fog]
        with pytest.raises(ValueError):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_fog_missing_required_key(self):
        parsed = {
            "areas": {"lower": AreaData(name="lower", text="L", maps=["m99"], tags=[])},
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        splits = self._splits()
        del splits["fogs"][0]["make_from"]
        with pytest.raises(ValueError, match="make_from"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_zone_missing_required_key(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        del splits["zones"][0]["split_from"]
        with pytest.raises(ValueError, match="split_from"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_empty_string_value(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["text"] = ""
        with pytest.raises(ValueError, match="text"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_fog_missing_side_table(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        del splits["fogs"][0]["aside"]
        with pytest.raises(ValueError, match="aside"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_non_bool_side_entry_flag(self):
        """aside.entry / bside.exit are optional role-grant booleans; a
        non-bool value must be rejected, mirroring the other typed keys."""
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["aside"]["entry"] = "yes"
        with pytest.raises(ValueError, match="entry"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_non_bool_side_exit_flag(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["bside"]["exit"] = "yes"
        with pytest.raises(ValueError, match="exit"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_exit_key_on_aside(self):
        """'exit' only means something on 'bside'; on 'aside' it would
        silently do nothing (apply_map_splits_side_roles never reads it), so
        it must be rejected rather than silently ignored."""
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["aside"]["exit"] = True
        with pytest.raises(ValueError, match="not applicable"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_entry_key_on_bside(self):
        """'entry' only means something on 'aside'; on 'bside' it would
        silently do nothing, so it must be rejected rather than silently
        ignored."""
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["bside"]["entry"] = True
        with pytest.raises(ValueError, match="not applicable"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_fog_non_integer_id(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["fogs"][0]["id"] = (
            True  # bool is a Python int subclass, must be rejected
        )
        with pytest.raises(ValueError, match="id"):
            inject_map_splits(parsed, splits)

    def test_inject_rejects_zone_non_list_cols(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = self._splits()
        splits["zones"][0]["cols"] = "h001800"
        with pytest.raises(ValueError, match="cols"):
            inject_map_splits(parsed, splits)

    def test_load_map_splits_missing_file(self, tmp_path):
        assert load_map_splits(tmp_path / "absent.toml") == {
            "zones": [],
            "fogs": [],
            "barriers": [],
            "arrivals": [],
            "waygates": [],
        }

    def test_load_map_splits_real_file(self):
        # Drift guard on the tracked data file: exact fog set, parity with
        # the C# twin (MapSplitsInjectorTests.RealDataFile_ParsesAndInjects).
        splits = load_map_splits(
            Path(__file__).parent.parent / "data" / "map_splits.toml"
        )
        names = {f["name"] for f in splits["fogs"]}
        assert names == {
            "AEG099_002_9100",  # Enir-Ilim Spiral Rise ascent
            "AEG099_002_9101",  # Enir-Ilim before Leda
            "AEG099_003_9100",  # Fort of Reprimand gate
            "AEG099_090_9101",  # Fort of Reprimand, before Edredd
            "AEG099_002_9102",  # Frenzied Flame Proscription, Morgott barrier
            "AEG099_002_9103",  # Frenzied Flame Proscription, illusory wall
            "AEG099_002_9104",  # Godrick's rear door
            "AEG099_003_9105",  # Godskin Noble's upper lift
        }
        parsed = {
            "areas": {},
            "entrances": [
                FogData(
                    name="AEG099_002_9000",
                    fog_id=1049391800,
                    aside=FogSide(area="caelid", text="", tags=["open"], cond="caelid"),
                    bside=FogSide(area="caelid_crypt_boss", text="", tags=["main"]),
                    map_id="m60_49_39_00",
                )
            ],
            "warps": [
                FogData(
                    name="15002600",
                    fog_id=15002600,
                    aside=FogSide(
                        area="snowfield",
                        text="",
                        tags=["open"],
                        cond="snowfield_evergaol",
                    ),
                    bside=FogSide(area="haligtree", text=""),
                    tags=["unique", "legacy"],
                    location=1048571500,
                )
            ],
        }
        inject_map_splits(parsed, splits)
        arrival = splits["arrivals"][0]
        fogs = classify_fogs(
            parsed["entrances"],
            parsed["warps"],
            parsed["areas"],
            opensplit_warp_ids={str(arrival["id"])},
        )
        assert [f.name for f in fogs["ordina"].entry_fogs] == ["1048571960"]
        assert [f.name for f in fogs["ordina"].exit_fogs] == ["15002600"]
        assert [f.name for f in fogs["haligtree"].entry_fogs] == ["15002600"]
        assert [f.name for f in fogs["stormveil_godrick"].exit_fogs] == [
            "AEG099_002_9104"
        ]
        assert fogs["stormveil_godrick"].entry_fogs == []
        assert parsed["areas"]["caelid_sellia"].maps == [
            "m60_49_39_00",
            "m60_50_39_00",
            "m60_50_38_00",
        ]
        for sellia_fogs in (
            fogs["caelid_sellia"].entry_fogs,
            fogs["caelid_sellia"].exit_fogs,
        ):
            assert {f.name for f in sellia_fogs} == {"AEG099_002_9000", "1050391960"}
        assert [f.name for f in fogs["caelid_crypt_boss"].entry_fogs] == [
            "AEG099_002_9000"
        ]
        assert "caelid" not in fogs
        apply_map_splits_side_roles(
            fogs, splits, {f.name: [f] for f in parsed["entrances"]}
        )
        assert [f.name for f in fogs["volcano_temple"].exit_fogs] == ["AEG099_003_9105"]
        assert fogs["volcano_posttemple"].entry_fogs == []
        assert {(b["map"], b["name"]) for b in splits["barriers"]} == {
            ("m11_00_00_00", "AEG099_230_9100"),  # Leyndell sanctuary arch
            ("m11_05_00_00", "AEG099_230_9100"),  # Ashen Leyndell sanctuary arch
            ("m20_01_00_00", "AEG099_230_9102"),  # Enir-Ilim window to Belurat
        }

    def test_drops_to_creates_overlapping_clusters(self):
        """A drops_to link floods the lower zone into the upper cluster (academy pattern)."""
        splits = self._splits()
        splits["zones"][0]["drops_to"] = ["lower"]
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        graph = build_world_graph(parsed["areas"], set())
        clusters = generate_clusters({"lower", "upper"}, graph)
        zone_sets = {c.zones for c in clusters}
        assert frozenset({"lower"}) in zone_sets
        assert frozenset({"upper", "lower"}) in zone_sets

    def test_drops_to_merged_cluster_exits_both_fog_sides(self):
        """Merged {upper, lower} cluster: entry comes only from the synthetic
        gate's bside into 'upper' (the drop itself has no fog gate). Exits
        include both the lower-side exit of the first gate and the
        upper-side exit of a second gate, mirroring the real Enir-Ilim
        topology where fog 9100 exits via 'enirilim' and fog 9101 exits via
        'enirilim_upper'."""
        splits = self._splits()
        splits["zones"][0]["drops_to"] = ["lower"]
        splits["fogs"].append(
            {
                "name": "AEG099_002_9901",
                "map": "m99_00_00_00",
                "id": 990002,
                "text": "Second gate",
                "make_from": "AEG099_002 AEG099_002_9000 4.0 5.0 6.0 90.0",
                "aside": {"area": "upper", "text": "leaving before the tail"},
                "bside": {"area": "tail", "text": "arriving at the tail"},
            }
        )
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        graph = build_world_graph(parsed["areas"], set())
        clusters = generate_clusters({"lower", "upper"}, graph)
        merged = next(c for c in clusters if c.zones == frozenset({"upper", "lower"}))

        zone_fogs = classify_fogs(parsed["entrances"], [])
        compute_cluster_fogs(merged, graph, zone_fogs)

        entry_keys = {(f["fog_id"], f["zone"]) for f in merged.entry_fogs}
        assert entry_keys == {("AEG099_002_9900", "upper")}

        exit_keys = {(f["fog_id"], f["zone"]) for f in merged.exit_fogs}
        assert exit_keys == {
            ("AEG099_002_9900", "lower"),
            ("AEG099_002_9901", "upper"),
        }

    @staticmethod
    def _fogs_by_name(entrances: list[FogData]) -> dict[str, list[FogData]]:
        fogs_by_name: dict[str, list[FogData]] = {}
        for f in entrances:
            fogs_by_name.setdefault(f.name, []).append(f)
        return fogs_by_name

    def test_apply_side_roles_bside_exit_grant(self):
        """bside.exit=true makes bside ALSO an exit of its area, on top of
        its default entry-only role."""
        splits = self._splits()
        splits["fogs"][0]["bside"]["exit"] = True
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        fog = parsed["entrances"][-1]
        zone_fogs = classify_fogs(parsed["entrances"], [])
        assert fog not in zone_fogs["upper"].exit_fogs  # default, before grant

        apply_map_splits_side_roles(
            zone_fogs, splits, self._fogs_by_name(parsed["entrances"])
        )

        assert fog in zone_fogs["upper"].exit_fogs
        assert fog in zone_fogs["upper"].entry_fogs  # default role kept

    def test_apply_side_roles_aside_entry_grant(self):
        """aside.entry=true makes aside ALSO an entry of its area, on top of
        its default exit-only role."""
        splits = self._splits()
        splits["fogs"][0]["aside"]["entry"] = True
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        fog = parsed["entrances"][-1]
        zone_fogs = classify_fogs(parsed["entrances"], [])
        assert fog not in zone_fogs["lower"].entry_fogs  # default, before grant

        apply_map_splits_side_roles(
            zone_fogs, splits, self._fogs_by_name(parsed["entrances"])
        )

        assert fog in zone_fogs["lower"].entry_fogs
        assert fog in zone_fogs["lower"].exit_fogs  # default role kept

    def test_apply_side_roles_defaults_unchanged_without_keys(self):
        """Without entry/exit keys on the side tables, applying side roles
        is a no-op: strictly one-way semantics are preserved."""
        splits = self._splits()
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        zone_fogs = classify_fogs(parsed["entrances"], [])
        before_lower_entries = list(zone_fogs["lower"].entry_fogs)
        before_upper_exits = list(zone_fogs["upper"].exit_fogs)

        apply_map_splits_side_roles(
            zone_fogs, splits, self._fogs_by_name(parsed["entrances"])
        )

        assert zone_fogs["lower"].entry_fogs == before_lower_entries
        assert zone_fogs["upper"].exit_fogs == before_upper_exits

    def test_apply_side_roles_exit_only_drops_bside_entry(self):
        """exit_only=true removes the bside's default entry role: the gate
        stays an exit of its aside area and opens no entrance."""
        splits = self._splits()
        splits["fogs"][0]["exit_only"] = True
        parsed = {
            "areas": {
                "lower": AreaData(
                    name="lower", text="Lower", maps=["m99_00_00_00"], tags=["dlc"]
                )
            },
            "entrances": [],
            "warps": [],
            "key_items": set(),
        }
        inject_map_splits(parsed, splits)
        fog = parsed["entrances"][-1]
        zone_fogs = classify_fogs(parsed["entrances"], [])
        assert fog in zone_fogs["upper"].entry_fogs  # default, before override

        apply_map_splits_side_roles(
            zone_fogs, splits, self._fogs_by_name(parsed["entrances"])
        )

        assert fog not in zone_fogs["upper"].entry_fogs
        assert fog in zone_fogs["lower"].exit_fogs

    def test_validate_rejects_non_bool_exit_only(self):
        splits = self._splits()
        splits["fogs"][0]["exit_only"] = "yes"
        with pytest.raises(ValueError, match="exit_only"):
            _validate_map_splits(splits)

    # --- [[barriers]]: validated here, placed by the C# side only ---

    @staticmethod
    def _barrier() -> dict:
        return {
            "name": "AEG099_230_9900",
            "map": "m99_00_00_00",
            "id": 990010,
            "make_from": "AEG099_230 AEG099_002_9000 1.0 2.0 3.0 0",
        }

    def test_inject_validates_barrier_and_adds_no_fog(self):
        parsed = {"areas": {}, "entrances": [], "warps": [], "key_items": set()}
        splits = {"zones": [], "fogs": [], "barriers": [self._barrier()]}
        inject_map_splits(parsed, splits)
        assert parsed["entrances"] == []
        assert parsed["warps"] == []

    def test_validate_rejects_barrier_golden_model(self):
        barrier = self._barrier()
        barrier["make_from"] = "AEG099_002 AEG099_002_9000 1.0 2.0 3.0 0"
        with pytest.raises(ValueError, match="grey fog model"):
            _validate_map_splits({"barriers": [barrier]})

    @pytest.mark.parametrize("bad_id", [0, -1, 2**31, True, "990010"])
    def test_validate_rejects_barrier_bad_id(self, bad_id):
        barrier = self._barrier()
        barrier["id"] = bad_id
        with pytest.raises(ValueError, match="positive integer 'id'"):
            _validate_map_splits({"barriers": [barrier]})

    def test_validate_rejects_barrier_missing_key(self):
        barrier = self._barrier()
        del barrier["map"]
        with pytest.raises(
            ValueError, match=r"\[\[barriers\]\] 'AEG099_230_9900' missing 'map'"
        ):
            _validate_map_splits({"barriers": [barrier]})

    # --- [[arrivals]] ---

    @staticmethod
    def _arrival_splits() -> dict:
        return {
            "zones": [
                {
                    "name": "town",
                    "map": "m99_00_00_00",
                    "display_name": "Town",
                    "split_from": "field",
                }
            ],
            "fogs": [],
            "arrivals": [
                {
                    "zone": "town",
                    "id": 990020,
                    "text": "Arrival in Town",
                    "side_text": "arriving in Town",
                    "spawn": "1.0 2.0 3.0 -90.0",
                    "exit_warp": "990030",
                }
            ],
        }

    @staticmethod
    def _arrival_parsed(open_source: bool = True) -> dict:
        exit_warp = FogData(
            name="990030",
            fog_id=990030,
            aside=FogSide(
                area="field",
                text="",
                tags=["open"] if open_source else [],
                cond="field_gate",
            ),
            bside=FogSide(area="beyond", text=""),
            tags=["unique"],
        )
        return {
            "areas": {
                "field": AreaData(
                    name="field", text="Field", maps=["m99_00_00_00"], tags=[]
                ),
                "beyond": AreaData(
                    name="beyond", text="Beyond", maps=["m98_00_00_00"], tags=[]
                ),
            },
            "entrances": [],
            "warps": [exit_warp],
            "key_items": set(),
        }

    def test_inject_arrival_adds_entry_and_takes_over_exit_source(self):
        """The arrival becomes the split zone's only entry; the exit warp's
        open source moves into the split zone, so the zone exits through it
        and its destination keeps its entry."""
        parsed = self._arrival_parsed()
        splits = self._arrival_splits()
        inject_map_splits(parsed, splits)

        arrival = next(w for w in parsed["warps"] if w.name == "990020")
        assert arrival.tags == ["unique", "opensplit"]
        assert (arrival.aside.area, arrival.aside.tags) == ("field", ["open"])
        assert (arrival.bside.area, arrival.bside.text) == ("town", "arriving in Town")
        exit_warp = next(w for w in parsed["warps"] if w.name == "990030")
        assert exit_warp.aside.area == "town"
        assert "open" not in exit_warp.aside.tags
        assert exit_warp.aside.cond is None

        zone_fogs = classify_fogs(
            parsed["entrances"],
            parsed["warps"],
            parsed["areas"],
            opensplit_warp_ids={"990020"},
        )
        assert [f.name for f in zone_fogs["town"].entry_fogs] == ["990020"]
        assert [f.name for f in zone_fogs["town"].exit_fogs] == ["990030"]
        assert [f.name for f in zone_fogs["beyond"].entry_fogs] == ["990030"]
        assert "field" not in zone_fogs or not zone_fogs["field"].exit_fogs

    def test_inject_rejects_arrival_unknown_zone(self):
        splits = self._arrival_splits()
        splits["arrivals"][0]["zone"] = "elsewhere"
        with pytest.raises(ValueError, match="not a \\[\\[zones\\]\\] entry"):
            inject_map_splits(self._arrival_parsed(), splits)

    def test_inject_rejects_arrival_without_open_source(self):
        with pytest.raises(ValueError, match="exactly one unique warp '990030'"):
            inject_map_splits(
                self._arrival_parsed(open_source=False), self._arrival_splits()
            )

    def test_validate_rejects_arrival_missing_key_naming_the_zone(self):
        splits = self._arrival_splits()
        del splits["arrivals"][0]["side_text"]
        with pytest.raises(
            ValueError, match=r"\[\[arrivals\]\] 'town' missing 'side_text'"
        ):
            _validate_map_splits(splits)

    # The C# loader (float.TryParse, NumberStyles.Float, invariant culture,
    # finite) refuses every one of these, so cluster generation must too:
    # Python's float() alone would take the digit separator, "inf"/"nan",
    # the Arabic-Indic digit and the value beyond the float32 range.
    @pytest.mark.parametrize(
        "spawn",
        [
            "1 2 3",
            "1 2 3 4 5",
            "1 2 3 x",
            "1 2 3 nan",
            "1 2 3 inf",
            "1  2 3 4",
            "1 2 3 1_0",
            "1 2 3 \u0663",
            "1e39 0 0 0",
        ],
    )
    def test_validate_rejects_arrival_bad_spawn(self, spawn):
        splits = self._arrival_splits()
        splits["arrivals"][0]["spawn"] = spawn
        with pytest.raises(ValueError, match="'spawn' must be four numbers"):
            _validate_map_splits(splits)

    def test_validate_accepts_arrival_spawn_forms_csharp_parses(self):
        splits = self._arrival_splits()
        splits["arrivals"][0]["spawn"] = "+1 .5 -2. 1.5e2"
        _validate_map_splits(splits)

    @pytest.mark.parametrize("bad_id", [0, 2**31, True])
    def test_validate_rejects_arrival_bad_id(self, bad_id):
        splits = self._arrival_splits()
        splits["arrivals"][0]["id"] = bad_id
        with pytest.raises(ValueError, match="positive integer 'id'"):
            _validate_map_splits(splits)

    def test_validate_accepts_enemies_list(self):
        splits = self._splits()
        splits["zones"][0]["enemies"] = ["c5651_9000", "c5980_9001"]
        _validate_map_splits(splits)  # must not raise

    def test_validate_rejects_enemies_wrong_shape(self):
        splits = self._splits()
        splits["zones"][0]["enemies"] = ["c5651_9000", 12]
        with pytest.raises(ValueError, match="enemies"):
            _validate_map_splits(splits)

    def test_validate_rejects_enemies_bad_format(self):
        splits = self._splits()
        splits["zones"][0]["enemies"] = ["AEG099_002_9000"]
        with pytest.raises(ValueError, match="entity name"):
            _validate_map_splits(splits)

    def test_validate_accepts_area_qualified_enemies(self):
        splits = self._splits()
        splits["zones"][0]["enemies"] = ["scadualtus_high:c5401_9020"]
        _validate_map_splits(splits)  # must not raise

    def test_validate_rejects_bad_area_qualifier(self):
        splits = self._splits()
        splits["zones"][0]["enemies"] = ["Bad-Area:c5401_9020"]
        with pytest.raises(ValueError, match="entity name"):
            _validate_map_splits(splits)
