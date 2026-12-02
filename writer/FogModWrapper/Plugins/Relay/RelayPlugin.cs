using FogModWrapper.Common;
using FogModWrapper.Graces;
using FogModWrapper.Models;
using FogModWrapper.Pipeline;
using FogModWrapper.Start;
using SoulsFormats;

namespace FogModWrapper.Plugins.Relay;

/// <summary>
/// [plugin.relay]: lets an outside driver (the racing mod) hold a player in
/// place and move them along the graph by raising flags, see
/// docs/plugins/relay.md; a travel lock of its own closes fast travel from
/// the Chapel and Roundtable Hold maps. The only setting is
/// <c>enabled</c>. The warp destinations are collected while
/// PatchEmevdPhase scans the EMEVD files and turned into common.emevd
/// events afterwards, with the warps to the Chapel and the Roundtable Hold,
/// the fast travel gate event and the page flag event. The same scan reads
/// each file's boss music instances (RelayMusicScanner), turned afterwards
/// into the common.emevd theme events and relay_music.json. The regulation
/// hook gates the two maps' fast travel and exports the loot of each boss of
/// the graph to relay_loot.json, see RelayLootExporter.
/// </summary>
internal sealed class RelayPlugin : SpeedFogPlugin
{
    private readonly Dictionary<int, RelayInjector.WarpTarget> _targets = new();
    private readonly RelayMusicScanner _music = new();
    private int _locks;

    public RelayPlugin(PluginConfig config)
    {
        foreach (var (key, _) in config.Extra)
            throw new InvalidDataException($"relay: unknown parameter '{key}'");
    }

    public override bool OnPatchEmevd(Context ctx, EMEVD emevd)
    {
        _music.Scan(emevd);
        int n = RelayInjector.PatchEmevdFile(
            emevd, ctx.Events, ctx.InjectionResult.RegionToFlags, _targets);
        _locks += n;
        return n > 0;
    }

    public override void OnRegulation(Context ctx, RegulationEditor reg)
    {
        var mapDefaultInfo = reg.GetParam("MapDefaultInfoParam")
            ?? throw new InvalidOperationException("relay: MapDefaultInfoParam unavailable");
        RelayInjector.ApplyFastTravelGate(mapDefaultInfo);
        Console.WriteLine($"relay: Chapel and Roundtable fast travel gated by flag {SpeedFogIds.RelayFastTravelFlag}");

        // The boss loot is read from the lots and areas as the seed ships
        // them. This hook runs after UniqueItemNeutralizer rewrites lot
        // slots, and the two patchers RegulationPhase runs after the plugin
        // hooks (PlayRegionPatcher, ScaduBlessingNeutralizer) touch neither
        // ItemLotParam_map nor GameAreaParam. ScaduBlessingNeutralizer's
        // SpEffectParam rows are not the rune rows.
        var lots = reg.GetParam("ItemLotParam_map", "ItemLotParam")
            ?? throw new InvalidOperationException("relay: ItemLotParam_map unavailable");
        var gameArea = reg.GetParam("GameAreaParam")
            ?? throw new InvalidOperationException("relay: GameAreaParam unavailable");
        var spEffect = reg.GetParam("SpEffectParam", "SpEffect")
            ?? throw new InvalidOperationException("relay: SpEffectParam unavailable");
        // Without it, each custom weapon of a boss lot is skipped with a warning.
        var customWeapons = reg.GetParam("EquipParamCustomWeapon");
        var table = RelayBossLootTable.Load(
            Path.Combine(ctx.Config.DataDir, "plugins", "relay_boss_loot.json"));
        // The flags the starting goods put up from the start (the starting
        // items event of CommonEmevdPhase, and the game's own flag of each
        // Great Rune held): a lot row carrying one is left out of the loot.
        var entries = RelayLootExporter.Build(
            RelayLootExporter.BossFlags(ctx.GraphData), table, lots, gameArea, customWeapons,
            StartingItemInjector.FlagsUpFromStart(ctx.GraphData.StartingGoods),
            line => Console.WriteLine($"relay: {line}"));
        RelayLootExporter.AddRuneRows(spEffect, entries);
        var path = Path.Combine(ctx.Config.SeedDir, "relay_loot.json");
        RelayLootExporter.Write(path, entries);
        Console.WriteLine(
            $"relay: loot of {entries.Count} boss(es) written to {path}, "
            + $"{entries.Count(e => e.RuneSpEffect != null)} rune SpEffect row(s)");
    }

    public override void OnCommonEmevd(Context ctx)
    {
        RelayInjector.InjectFastTravelEvent(ctx.CommonEmevd, ctx.Events);
        RelayInjector.InjectRoundtableWarp(ctx.CommonEmevd, ctx.Events);
        RelayInjector.InjectPageEvent(ctx.CommonEmevd, ctx.Events);
        Console.WriteLine($"relay: {_locks} graph warp(s) locked behind flag {SpeedFogIds.RelayLockFlag}");
        RelayInjector.InjectWarpEvents(
            ctx.CommonEmevd, ctx.Events,
            ctx.InjectionResult.RegionToFlags, _targets,
            ctx.GraphData.EventMap,
            ctx.GraphData.ChapelGrace
                ? new RelayInjector.ChapelTarget(
                    ChapelGraceInjector.DefaultPlayerEntity, ChapelGraceInjector.GRACE_SPAWN_REGION)
                : null);

        var music = _music.Build(
            RelayMusicScanner.BossFlags(ctx.GraphData),
            line => Console.WriteLine($"Warning: relay: {line}"));
        RelayInjector.InjectMusicEvents(ctx.CommonEmevd, ctx.Events, music);
        RelayMusicExporter.Write(Path.Combine(ctx.Config.SeedDir, "relay_music.json"), music);
        Console.WriteLine($"relay: music for {music.Bosses.Count} bosses, {music.Themes.Count} themes");
    }
}
