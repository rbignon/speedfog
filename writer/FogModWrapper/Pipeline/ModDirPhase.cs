using FogModWrapper.Common;
using FogModWrapper.Enemies;
using FogModWrapper.Graces;
using FogModWrapper.Plugins.Themes;
using FogModWrapper.Racing;
using FogModWrapper.Start;
using FogModWrapper.World;

namespace FogModWrapper.Pipeline;

/// <summary>
/// Remaining mod-directory injectors (FMG, MSB, per-map EMEVD). Vanilla
/// stake removal is handled pre-Write via ann.RetryPoints in
/// WriteFogModPhase (FogMod reads MSBs from BHD archives and removes tagged
/// stakes during Write()).
/// </summary>
internal static class ModDirPhase
{
    public static void Run(Context ctx)
    {
        // Ship the snapshot MSB/EMEVD of maps the mod would otherwise leave to
        // the player's install (data/game_tweaks.toml [[pin_vanilla_maps]]);
        // first, so every injector of this phase sees those files. The
        // snapshot is where FogMod reads it: eldendata/Vanilla under the cwd.
        var vanillaDir = Path.GetFullPath(Path.Combine(Directory.GetCurrentDirectory(), "eldendata", "Vanilla"));
        if (Directory.Exists(vanillaDir))
            VanillaMapPinner.Pin(ctx.ModDir, vanillaDir, ctx.Tweaks.PinVanillaMaps, ctx.Config.MergeDir);
        else if (ctx.Tweaks.PinVanillaMaps.Count > 0)
            Console.WriteLine($"Warning: {vanillaDir} not found, {ctx.Tweaks.PinVanillaMaps.Count} pinned vanilla map(s) not shipped");

        // Ordina in the seed (map-splits zone): the perimeter wall around the
        // town (parent tile MSB) and the two-flame puzzle (map EMEVD). Its
        // entrance inscription is written by the menu binder pass below. See
        // docs/map-splits.md, "The Ordina Instance".
        bool hasOrdina = ctx.GraphData.AreaTiers.ContainsKey(OrdinaEvergaol.Zone);
        if (hasOrdina)
            OrdinaEvergaol.PatchMap(ctx.ModDir, ctx.Config.MergeDir, vanillaDir, ctx.Events);

        // Menu texts written in every game language: the "RUN COMPLETE"
        // banner and Ordina's inscription, both in menu_dlc02.msgbnd.dcx.
        bool hasFinishBanner = ctx.GraphData.FinishEvent > 0;
        if (hasOrdina || hasFinishBanner)
            PatchMenuBindersInEveryLanguage(ctx, hasFinishBanner, hasOrdina);

        // Class-selection equipment text: CharacterWriter wrote the
        // pre-loadout weapon names into GR_LineHelp; swap in the forced ones
        // (runs after CopyLocalizedFmgs so every language is present).
        if (ctx.LoadoutSwaps.Count > 0)
        {
            ClassLoadoutTextPatcher.Patch(ctx.ModDir, ctx.Config.MergeDir, ctx.Config.GameDir, ctx.LoadoutSwaps);
        }

        // Healthbar names of the relocated enemies (graph.json boss_names):
        // repoint the arena's DisplayBossHealthBar at the placed enemy's name
        // where the randomizer left the arena's own. Before the text themes so
        // their NpcName edits layer on the same mod copy, and so they can
        // reskin the ids it allocates by boss_name.
        IReadOnlyDictionary<string, int> bossNameIds = new Dictionary<string, int>();
        if (ctx.GraphData.BossNames.Count > 0)
        {
            bossNameIds = BossNameInjector.Inject(ctx.ModDir, ctx.Config.GameDir, ctx.GraphData.BossNames, Console.WriteLine);
        }

        // Text theme plugins: cosmetic boss/UI text reskins, one catalogue per
        // theme (SpeedFogPlugin.TextThemeName). Applied in plugin order; a later
        // theme overwrites colliding entries of an earlier one.
        var textThemes = ctx.Plugins.Select(p => p.TextThemeName).OfType<string>().ToList();
        if (textThemes.Count > 1)
            Console.WriteLine(
                $"Warning: multiple text themes enabled ({string.Join(", ", textThemes)}); later themes overwrite colliding entries");
        foreach (var theme in textThemes)
        {
            TextTheme.Apply(theme, ctx.ModDir, ctx.Config.GameDir, ctx.Config.DataDir, bossNameIds);
        }

        // Death markers at fog gates and warp exits (a warp is anchored on its
        // fog.txt Location or MakeFrom asset, see GateGeometry.FindGateAsset)
        ctx.GateSides = GateGeometry.BuildGateSideLookup(ctx.Ann);
        var warpAnchors = GateGeometry.BuildWarpAnchorLookup(ctx.Ann);
        DeathMarkerInjector.Inject(
            ctx.ModDir, ctx.Config.GameDir, ctx.GraphData.Connections, ctx.Events,
            ctx.GraphData.EventMap, ctx.GraphData.DeathFlags, ctx.GateSides, warpAnchors);

        // Plugin hook (Halloween ambient pass: gate decorations, greeters,
        // ambushes, jumpscare actors): MSB edits after the death markers and
        // before the Untouchable repoint and VanillaWarpRemover (the decor
        // ground estimate reads vanilla assets that the remover deletes).
        foreach (var plugin in ctx.Plugins)
            plugin.OnModDirMsb(ctx);

        // Aging Untouchable minor boss: repoint enemy-randomizer-placed
        // untouchables to the boss NpcParam clone (see RegulationPhase).
        // Skipped when the boss was placed but the regulation phase
        // warn-returned: the boss NpcParam row was never written, so
        // repointing parts to it would point at a nonexistent row.
        if (UntouchableBossInjector.IsBossPlaced(ctx.GraphData.EnemyAssignments) && !ctx.UntouchableBossParamsApplied)
        {
            Console.WriteLine("Untouchable boss: regulation phase did not write boss rows, skipping MSB repoint");
        }
        else
        {
            // Also patches, in each arena map's EMEVD, the wall event the
            // enemy randomizer copied for the boss: the vanilla full wall
            // becomes the partial cut row written by RegulationPhase.
            UntouchableBossInjector.Inject(
                ctx.ModDir, ctx.GraphData.EnemyAssignments, ctx.Config.MergeDir, ctx.Tweaks.FallbackArenaMaps,
                ctx.UntouchableBossMovesetApplied);
        }

        // Rebirth option at Sites of Grace
        if (ctx.GraphData.StartingLarvalTears > 0)
        {
            RebirthInjector.Inject(ctx.ModDir, ctx.Config.GameDir);
        }

        // Remove the DLC "Shadow Realm Blessing" entry from the grace menu
        // (Scadutree leveling is irrelevant under SpeedFog's tier scaling).
        ShadowRealmBlessingRemover.Inject(ctx.ModDir, ctx.Config.GameDir);

        // Set startup flags (open gates, etc.) from data/game_tweaks.toml.
        // See docs/startup-flag-injection.md for the methodology used to find these flags.
        StartupFlagInjector.Inject(ctx.ModDir, ctx.Tweaks.StartupFlags);
        if (ctx.GraphData.AreaTiers.ContainsKey(SelliaSeals.Zone))
            SelliaSeals.OpenNoxSeal(ctx.ModDir, vanillaDir, ctx.Config.MergeDir);

        // Neutralize vanilla events listed in data/game_tweaks.toml [[disable_events]]
        // (Tarnished Pack NPC invasion at Leyndell, see docs/game-patch-migration.md).
        EventDisabler.Inject(ctx.ModDir, ctx.Tweaks.DisableEvents);

        // Plugin hook (Halloween darkness fast-loop repoint): per-map EMEVD
        // edits after EventDisabler, before VanillaWarpRemover.
        foreach (var plugin in ctx.Plugins)
            plugin.OnModDirLate(ctx);

        // Remove vanilla assets that conflict with fog gates: graph.json entities
        // plus the [[remove_entities]] entries of data/game_tweaks.toml.
        var removeEntities = ctx.GraphData.RemoveEntities
            .Concat(ctx.Tweaks.RemoveEntities)
            .ToList();
        if (removeEntities.Count > 0)
        {
            VanillaWarpRemover.Remove(ctx.ModDir, removeEntities);
        }

        // Re-enable Torrent inside boss arenas where vanilla blocks it via
        // collision DisableTorrent flags. See docs/torrent-arena-patcher.md.
        TorrentArenaPatcher.Patch(ctx.ModDir, ctx.Config.GameDir, ctx.Tweaks.TorrentArenas);

        // Remove spiritspring jumps that bypass map-splits chokepoints
        // (Fort of Reprimand back ravine). See docs/map-splits.md.
        SpiritspringRemover.Patch(
            ctx.ModDir, ctx.Config.GameDir, ctx.GraphData.AreaTiers,
            ctx.Tweaks.SpiritspringRemovals);
    }

    /// <summary>
    /// One pass over menu_dlc02.msgbnd.dcx of every game language for the
    /// menu texts SpeedFog writes in all languages: the "RUN COMPLETE" banner
    /// (GR_MenuText, <see cref="RunCompleteInjector.PatchBannerText"/>) and,
    /// with Ordina in the seed, its entrance inscription (EventTextForMap,
    /// <see cref="OrdinaEvergaol.PatchInscription"/>). Both edits share one
    /// <see cref="MsgBndEditor.EditBnd"/> per language, so each binder is
    /// read, recompressed and written once, the recompression being the cost.
    /// The engus/frafr-only text injectors (BossNameInjector, TextTheme, the
    /// race item and winter gift texts) edit their binders on their own.
    /// </summary>
    private static void PatchMenuBindersInEveryLanguage(Context ctx, bool hasFinishBanner, bool hasOrdina)
    {
        var gameMsgDir = Path.Combine(ctx.Config.GameDir, "msg");
        if (!Directory.Exists(gameMsgDir))
        {
            Console.WriteLine("Warning: Game msg directory not found, skipping the run complete banner and Ordina inscription");
            return;
        }

        int banners = 0, inscriptions = 0;
        Parallel.ForEach(Directory.GetDirectories(gameMsgDir), langDir =>
        {
            var language = Path.GetFileName(langDir);
            MsgBndEditor.EditBnd(ctx.ModDir, langDir, language, "menu_dlc02.msgbnd.dcx", bnd =>
            {
                int edits = 0;
                if (hasFinishBanner && RunCompleteInjector.PatchBannerText(bnd, ctx.GraphData.RunCompleteMessage))
                {
                    Interlocked.Increment(ref banners);
                    edits++;
                }
                if (hasOrdina && OrdinaEvergaol.PatchInscription(bnd, language))
                {
                    Interlocked.Increment(ref inscriptions);
                    edits++;
                }
                return edits;
            });
        });
        if (hasFinishBanner)
            Console.WriteLine($"Run complete: banner text \"{ctx.GraphData.RunCompleteMessage}\" set in {banners} languages");
        if (hasOrdina)
            Console.WriteLine($"Ordina: two-flame inscription set in {inscriptions} languages");
    }
}
