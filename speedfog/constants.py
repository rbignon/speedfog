"""Shared constants: graph.json contract, event flag allocation, cluster types.

Single source of truth for values that were previously duplicated across
modules (config, generator, planner, validator, graph_export).
"""

from __future__ import annotations

# Version of the graph.json format emitted by graph_export.dag_to_dict and
# consumed by writer/FogModWrapper.Core/GraphLoader.cs. Bump on any
# structural change and document it in docs/architecture.md.
# 4.6: optional class_loadout + torrent_skins (Tarnished showcase)
# 4.7: class_loadout reshaped to weapons/shields/armor_sets (weapon always,
#      shields once each on occupied left hands, armor per occupied slot)
# 4.8: optional boss_names (healthbar names of relocated enemies, see
#      docs/boss-healthbar-names.md)
# 4.9: optional helper_models (models of the placed bosses' helper clones per
#      arena, see docs/item-randomizer.md "Helper enemy scaling")
# 4.10: tarnished_pack ([tarnished] enabled; false removes the shop rows only
#       Tarnished Pack owners see, see docs/tarnished-showcase.md)
# 4.11: optional race_items (catalog of the race items plugin, written when
#       [plugin.race_items] is enabled)
# 4.12: race_items split into goods and items
# 4.13: per-node unused_exits (exit fogs no edge takes), read by the racing mod
# 4.14: race_items gains talismans, junk_weapons and hunter (Talisman Thief,
#       Junk Weapon and Hunter items)
# 4.15: optional relay (flag ids of the relay plugin, written when [plugin.relay] is enabled)
# 4.16: relay gains the travel lock, roundtable warp and token flags, plus the
#       boss loot merged from FogModWrapper's relay_loot.json after the build
# 4.17: optional winter_gifts ({connection flag id: gift key}, written when
#       [plugin.winter] gifts is enabled)
# 4.18: race_items items gain impact_speffect (the SpEffect the racing mod
#       applies once when the item lands, after its effect)
# 4.19: race_items talismans gain give_flag (raised by the racing mod to award
#       the stolen talisman to the thief through an item lot, with its popup)
# 4.20: relay gains music (the flags that play each boss's theme and its
#       movements, merged from FogModWrapper's relay_music.json after the build)
GRAPH_JSON_VERSION = "4.20"

# SpeedFog's dedicated flag base: 1050290000 (m60_50_29_00, unclaimed).
# Saved flags (4xxx): zone tracking, finish event, death markers.
# Saved flags persist across area reloads, unlike temporary (2xxx) flags.
EVENT_FLAG_BASE = 1050294000
EVENT_FLAG_BUDGET = 1000

# Persistent flags (0xxx, saved): mod state that must survive area reloads.
PERSISTENT_FLAG_BASE = 1050290000
# Offset 0: items_spawned_flag (racing mod runtime item spawn prevention)
ITEMS_SPAWNED_FLAG = PERSISTENT_FLAG_BASE + 0
# Relay plugin flags (mirrors SpeedFogIds.cs, pinned by tests/test_relay.py)
RELAY_LOCK_FLAG = PERSISTENT_FLAG_BASE + 500
RELAY_CHAPEL_WARP_FLAG = PERSISTENT_FLAG_BASE + 501
RELAY_TRAVEL_LOCK_FLAG = PERSISTENT_FLAG_BASE + 503
RELAY_ROUNDTABLE_WARP_FLAG = PERSISTENT_FLAG_BASE + 504
RELAY_WARP_FLAG_BASE = PERSISTENT_FLAG_BASE + 510
RELAY_WARP_FLAG_COUNT = 490
RELAY_LOOT_FLAG_BASE = PERSISTENT_FLAG_BASE + 7000
RELAY_LOOT_FLAG_COUNT = 200
RELAY_TOKEN_FLAG_BASE = PERSISTENT_FLAG_BASE + 7900
RELAY_TOKEN_BITS = 24
# Relay boss music flags (temporary 2xxx category 1050292, raised by the racing mod;
# the page flag by the plugin's own event)
RELAY_MUSIC_FLAG_BASE = 1050292000
RELAY_MUSIC_FLAG_COUNT = 200
RELAY_MUSIC_HEAT_FLAG_1 = 1050292900
RELAY_MUSIC_HEAT_FLAG_2 = 1050292901
RELAY_MUSIC_PAGE_FLAG = 1050292999
# Offset 1: banner_shown_flag (C#-side only, see RunCompleteInjector.cs)

# Cluster types the generator can place in intermediate layers (and that
# requirements/allowed_types accept). "start" and "final_boss" are structural
# endpoints, never selectable.
INTERMEDIATE_CLUSTER_TYPES = (
    "boss_arena",
    "mini_dungeon",
    "legacy_dungeon",
    "major_boss",
)

# Enemy scaling tier ceiling (SpeedFog uses tiers 1-34, vanilla's full range).
MAX_TIER = 34

# Default hard cap on weight spread (max - min) within a single layer.
DEFAULT_MAX_LAYER_SPREAD = 2.0

# Default share of each candidate pool counted as light, and as heavy,
# extremes per weight band; a layer may not hold both (see
# docs/boss-arena-constraints.md, "Layer weight balance").
DEFAULT_BOSS_EXTREME_FRACTION = 0.10

# Default cap on the heaviest-to-lightest weight ratio of a layer's minor
# bosses (band weights); 0 disables (see docs/boss-arena-constraints.md,
# "Layer weight balance").
DEFAULT_MINOR_BOSS_MAX_RATIO = 2.0

# Width of the weight matcher's anchor bands (generator.py): the first band
# is +/- this value around the anchor and widens by the same step up to
# max_weight_tolerance, which config.py requires to be a multiple of it.
WEIGHT_TOLERANCE_STEP = 0.5
