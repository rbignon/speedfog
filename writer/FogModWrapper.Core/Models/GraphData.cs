using System.Text.Json;
using System.Text.Json.Serialization;

namespace FogModWrapper.Models;

/// <summary>
/// Root structure for graph.json format.
/// </summary>
public class GraphData
{
    [JsonPropertyName("version")]
    public string Version { get; set; } = "4.2";

    [JsonPropertyName("seed")]
    public int Seed { get; set; }

    [JsonPropertyName("options")]
    public Dictionary<string, bool> Options { get; set; } = new();

    [JsonPropertyName("connections")]
    public List<Connection> Connections { get; set; } = new();

    [JsonPropertyName("area_tiers")]
    public Dictionary<string, int> AreaTiers { get; set; } = new();

    [JsonPropertyName("starting_item_lots")]
    public List<int> StartingItemLots { get; set; } = new();

    /// <summary>
    /// Good IDs to award at game start using DirectlyGivePlayerItem.
    /// Unlike ItemLots, these are not affected by Item Randomizer.
    /// </summary>
    [JsonPropertyName("starting_goods")]
    public List<int> StartingGoods { get; set; } = new();

    [JsonPropertyName("starting_runes")]
    public int StartingRunes { get; set; } = 0;

    [JsonPropertyName("starting_golden_seeds")]
    public int StartingGoldenSeeds { get; set; } = 0;

    [JsonPropertyName("starting_sacred_tears")]
    public int StartingSacredTears { get; set; } = 0;

    /// <summary>
    /// Larval Tears to give at game start for rebirth at Sites of Grace.
    /// When > 0, also injects the rebirth menu option into the grace ESD.
    /// </summary>
    [JsonPropertyName("starting_larval_tears")]
    public int StartingLarvalTears { get; set; } = 10;

    /// <summary>
    /// Stonesword Keys to give at game start for unlocking imp statue seals.
    /// </summary>
    [JsonPropertyName("starting_stonesword_keys")]
    public int StartingStoneswordKeys { get; set; } = 6;

    /// <summary>
    /// Mapping of event flag ID (as string) to cluster ID.
    /// Used by racing mod to detect zone transitions via EMEVD flags.
    /// </summary>
    [JsonPropertyName("event_map")]
    public Dictionary<string, string> EventMap { get; set; } = new();

    /// <summary>
    /// Zone-tracking flag for the first connection to the final boss node.
    /// Used to identify a connection leading to the final boss area
    /// and extract its DefeatFlag from FogMod's Graph.
    /// Other connections to the same node have different flag IDs (per-connection allocation).
    /// </summary>
    [JsonPropertyName("final_node_flag")]
    public int FinalNodeFlag { get; set; } = 0;

    /// <summary>
    /// Event flag ID set when the final boss is defeated.
    /// Separate from FinalNodeFlag: this fires on boss death, not fog gate traversal.
    /// </summary>
    [JsonPropertyName("finish_event")]
    public int FinishEvent { get; set; } = 0;

    /// <summary>
    /// DefeatFlag for the final boss, propagated from fog.txt through clusters.json.
    /// Primary source for boss death detection. When > 0, takes priority over
    /// the DefeatFlag extracted from FogMod's Graph (which may be missing for
    /// zones like leyndell_erdtree where the boss is in a linked zone).
    /// </summary>
    [JsonPropertyName("finish_boss_defeat_flag")]
    public int FinishBossDefeatFlag { get; set; } = 0;

    /// <summary>
    /// Text displayed as a golden banner after the final boss is defeated.
    /// Configurable via config.toml [run] run_complete_message.
    /// </summary>
    [JsonPropertyName("run_complete_message")]
    public string RunCompleteMessage { get; set; } = "RUN COMPLETE";

    /// <summary>
    /// Upgrade level to apply to starting class weapons in the care package.
    /// 0 means no upgrade (base level). Values correspond to Elden Ring weapon upgrade tiers.
    /// </summary>
    [JsonPropertyName("weapon_upgrade")]
    public int WeaponUpgrade { get; set; }

    /// <summary>
    /// Whether to add a Site of Grace at Chapel of Anticipation (starting location).
    /// </summary>
    [JsonPropertyName("chapel_grace")]
    public bool ChapelGrace { get; set; } = true;

    /// <summary>
    /// Whether to sell the Sentry's Torch at the Roundtable Hold shop.
    /// </summary>
    [JsonPropertyName("sentry_torch_shop")]
    public bool SentryTorchShop { get; set; } = true;

    /// <summary>
    /// Randomized starting build items (care package).
    /// Each item has a type (Weapon/Protector/Accessory/Goods), param row ID, and display name.
    /// </summary>
    [JsonPropertyName("care_package")]
    public List<CarePackageItem> CarePackage { get; set; } = new();

    /// <summary>
    /// Starting class hand items (weapons/shields) and armor sets for the
    /// Tarnished Pack showcase (graph.json v4.6, optional; null when absent).
    /// </summary>
    [JsonPropertyName("class_loadout")]
    public ClassLoadoutData? ClassLoadout { get; set; }

    /// <summary>
    /// Torrent cosmetic skin unlock configuration for the Tarnished Pack
    /// showcase (graph.json v4.6, optional; null when absent).
    /// </summary>
    [JsonPropertyName("torrent_skins")]
    public TorrentSkinsData? TorrentSkins { get; set; }

    /// <summary>
    /// Whether the seed targets Tarnished Pack owners (<c>[tarnished] enabled</c>,
    /// graph.json v4.10). False (also when absent) means pack-neutral: the
    /// shop rows only pack owners see are removed (ShopInjector.RemovePackGatedRows).
    /// </summary>
    [JsonPropertyName("tarnished_pack")]
    public bool TarnishedPack { get; set; }

    /// <summary>
    /// Vanilla warp entities to remove from MSBs.
    /// These are one-way teleporters (coffins, DLC warps) that FogMod marks for removal
    /// but can't actually delete due to a name mismatch in its removal logic.
    /// </summary>
    [JsonPropertyName("remove_entities")]
    public List<RemoveEntity> RemoveEntities { get; set; } = new();

    /// <summary>
    /// Death marker flags per cluster: cluster_id -> [flag_low, flag_med, flag_high].
    /// When empty, no death markers are placed.
    /// Allocated by Python after connection flags and finish_event.
    /// </summary>
    [JsonPropertyName("death_flags")]
    public Dictionary<string, List<int>> DeathFlags { get; set; } = new();

    /// <summary>
    /// Persistent flag for item spawn prevention (racing mod).
    /// Set by the racing mod after items are spawned to prevent duplication on area reload.
    /// Allocated from the saved flag range (1050290xxx).
    /// </summary>
    [JsonPropertyName("items_spawned_flag")]
    public int ItemsSpawnedFlag { get; set; } = 0;

    /// <summary>
    /// Opt-in plugin config blocks keyed by plugin name (graph.json "plugins").
    /// Generic passthrough of config.toml [plugin.*]; unknown params preserved.
    /// </summary>
    [JsonPropertyName("plugins")]
    public Dictionary<string, PluginConfig> Plugins { get; set; } = new();

    /// <summary>DAG nodes keyed by cluster id (graph.json v4.4). Only the
    /// cluster type is modeled; visualization-only fields are ignored.</summary>
    [JsonPropertyName("nodes")]
    public Dictionary<string, GraphNode> Nodes { get; set; } = new();

    /// <summary>Enemy-randomizer boss placements: arena entity id to
    /// source entity id, both decimal strings (graph.json v4.5, optional;
    /// empty when the item randomizer or boss randomization is off).</summary>
    [JsonPropertyName("enemy_assignments")]
    public Dictionary<string, string> EnemyAssignments { get; set; } = new();

    /// <summary>Healthbar names of the relocated enemies, one entry per
    /// enemy_assignments entry: arena entity id (decimal string) to the
    /// display name and the map whose EMEVD shows the arena's boss healthbar
    /// (graph.json v4.8, optional; empty when no boss was randomized).
    /// BossNameInjector repoints only the arenas the enemy randomizer did
    /// not name itself.</summary>
    [JsonPropertyName("boss_names")]
    public Dictionary<string, BossNameEntry> BossNames { get; set; } = new();

    /// <summary>Models (c3000) of the helper enemies the randomizer clones
    /// next to each placed boss: arena entity id (decimal string) to model
    /// names (graph.json v4.9, optional; empty when no placed source owns
    /// helpers). Consumed by HelperAreaResolver's model pass.</summary>
    [JsonPropertyName("helper_models")]
    public Dictionary<string, List<string>> HelperModels { get; set; } = new();

    /// <summary>Winter gifts plan (graph.json v4.17, optional): connection
    /// flag id (decimal string) to the key of the gift waiting behind that
    /// connection's entrance; null without [plugin.winter] gifts.</summary>
    [JsonPropertyName("winter_gifts")]
    public Dictionary<string, string>? WinterGifts { get; set; }

    /// <summary>True when the named plugin is present and enabled.</summary>
    public bool IsPluginEnabled(string name)
        => Plugins != null && Plugins.TryGetValue(name, out var p) && p.Enabled;
}

/// <summary>
/// A single [plugin.&lt;name&gt;] config block. `enabled` is typed; any other
/// params are preserved verbatim in Extra (no per-plugin schema).
/// </summary>
public class PluginConfig
{
    [JsonPropertyName("enabled")]
    public bool Enabled { get; set; }

    [JsonExtensionData]
    public Dictionary<string, JsonElement> Extra { get; set; } = new();
}

/// <summary>
/// A single care package item to give the player at game start.
/// </summary>
public class CarePackageItem
{
    /// <summary>
    /// Item type: 0=Weapon, 1=Protector, 2=Accessory, 3=Goods, 4=Gem (Ash of War).
    /// Types 0-3 map to EMEDF ItemType enum for DirectlyGivePlayerItem.
    /// Type 4 (Gem) is runtime-spawned by the racing mod (not supported by EMEVD).
    /// </summary>
    [JsonPropertyName("type")]
    public int Type { get; set; }

    /// <summary>
    /// Param row ID (with upgrade level encoded for weapons).
    /// </summary>
    [JsonPropertyName("id")]
    public int Id { get; set; }

    /// <summary>
    /// Display name for logging/spoiler.
    /// </summary>
    [JsonPropertyName("name")]
    public string Name { get; set; } = "";
}

/// <summary>
/// Starting class hand items and armor sets for the Tarnished Pack showcase.
/// </summary>
public class ClassLoadoutData
{
    /// <summary>
    /// Right-hand weapons: a covering shuffle applied to every class,
    /// wrapping by class index.
    /// </summary>
    [JsonPropertyName("weapons")]
    public List<PackItemData> Weapons { get; set; } = new();

    /// <summary>
    /// Left-hand shields: each placed exactly once, on the first classes in
    /// draw order whose left-hand slot is occupied.
    /// </summary>
    [JsonPropertyName("shields")]
    public List<PackItemData> Shields { get; set; } = new();

    /// <summary>
    /// Armor set param row IDs, each a 4-element list (head, body, arms, legs).
    /// </summary>
    [JsonPropertyName("armor_sets")]
    public List<List<int>> ArmorSets { get; set; } = new();
}

/// <summary>
/// A single starting class loadout item (weapon or shield).
/// </summary>
public class PackItemData
{
    /// <summary>
    /// Param row ID (EquipParamWeapon).
    /// </summary>
    [JsonPropertyName("id")]
    public int Id { get; set; }

    /// <summary>
    /// Display name for logging/spoiler.
    /// </summary>
    [JsonPropertyName("name")]
    public string Name { get; set; } = "";
}

/// <summary>One graph.json v4.8 boss_names entry (see GraphData.BossNames).</summary>
public class BossNameEntry
{
    /// <summary>English display name (Names.Key, ExtraName or the
    /// boss_arena_tags.json name, resolved Python-side).</summary>
    [JsonPropertyName("name")]
    public string Name { get; set; } = "";

    /// <summary>Map id (m30_01_00_00) whose EMEVD holds the arena's
    /// DisplayBossHealthBar instructions.</summary>
    [JsonPropertyName("map")]
    public string Map { get; set; } = "";
}

/// <summary>
/// Torrent cosmetic skin unlock configuration for the Tarnished Pack showcase.
/// </summary>
public class TorrentSkinsData
{
    /// <summary>
    /// Whether Torrent cosmetic skins should be unlocked.
    /// </summary>
    [JsonPropertyName("unlock")]
    public bool Unlock { get; set; }

    /// <summary>
    /// Event flag ID for the default Torrent skin. 0 means none.
    /// </summary>
    [JsonPropertyName("default_flag")]
    public int DefaultFlag { get; set; }
}

/// <summary>
/// A connection between two fog gates.
/// </summary>
public class Connection
{
    /// <summary>
    /// The area containing the exit edge.
    /// </summary>
    [JsonPropertyName("exit_area")]
    public string ExitArea { get; set; } = "";

    /// <summary>
    /// The FullName of the exit gate (e.g., "m10_01_00_00_AEG099_001_9000").
    /// </summary>
    [JsonPropertyName("exit_gate")]
    public string ExitGate { get; set; } = "";

    /// <summary>
    /// The area containing the entrance edge.
    /// </summary>
    [JsonPropertyName("entrance_area")]
    public string EntranceArea { get; set; } = "";

    /// <summary>
    /// The FullName of the entrance gate (e.g., "m31_05_00_00_AEG099_230_9001").
    /// </summary>
    [JsonPropertyName("entrance_gate")]
    public string EntranceGate { get; set; } = "";

    /// <summary>
    /// Event flag ID to set when this connection's fog gate is traversed.
    /// Maps to the destination node's flag in event_map.
    /// </summary>
    [JsonPropertyName("flag_id")]
    public int FlagId { get; set; } = 0;

    /// <summary>
    /// When true, tells FogMod to not remove the entrance edge's bidirectional pair.
    /// Used for entry-as-exit boss arenas where the entry fog's return direction
    /// serves as a forward exit to another area.
    /// </summary>
    [JsonPropertyName("ignore_pair")]
    public bool IgnorePair { get; set; } = false;

    public override string ToString()
    {
        return $"{ExitArea} --[{ExitGate}]--> {EntranceArea} via [{EntranceGate}]";
    }
}

/// <summary>
/// A vanilla warp entity to remove from an MSB.
/// </summary>
public class RemoveEntity
{
    /// <summary>
    /// Map ID where the entity exists (e.g., "m12_05_00_00").
    /// </summary>
    [JsonPropertyName("map")]
    public string Map { get; set; } = "";

    /// <summary>
    /// MSB entity ID to remove (matches Parts.Assets.EntityID).
    /// </summary>
    [JsonPropertyName("entity_id")]
    public int EntityId { get; set; }

    /// <summary>
    /// When true, EntityId is matched against the asset's EntityGroupIDs array instead
    /// of its EntityID. Use for FogMod-created assets that share a group ID but have no
    /// stable individual EntityID (e.g., the Enir-Ilim thorns barrier group 20006662).
    /// Default false keeps graph.json-sourced entries (EntityID-based) unchanged.
    /// </summary>
    [JsonPropertyName("match_group")]
    public bool MatchGroup { get; set; } = false;
}

/// <summary>
/// One DAG node (cluster); only the fields the writer needs.
/// </summary>
public class GraphNode
{
    [JsonPropertyName("type")]
    public string Type { get; set; } = "";

    /// <summary>Human-readable cluster name (e.g. "Redmane Castle"), for logs.</summary>
    [JsonPropertyName("display_name")]
    public string DisplayName { get; set; } = "";

    [JsonPropertyName("zones")]
    public List<string> Zones { get; set; } = new();

    /// <summary>DAG layer (0 = start). Edges only link consecutive
    /// layers, so every path crosses each layer exactly once.</summary>
    [JsonPropertyName("layer")]
    public int Layer { get; set; }

    /// <summary>Event flag set when the node's boss is defeated (fog.txt
    /// DefeatFlag), or null for a node without a boss.</summary>
    [JsonPropertyName("defeat_flag")]
    public int? DefeatFlag { get; set; }
}
