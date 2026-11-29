using System.Text.Json;
using FogModWrapper.Common;
using FogModWrapper.Models;
using FogModWrapper.Pipeline;
using FogModWrapper.Plugins.Themes;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// [plugin.winter]: the FogModWrapper side of the winter theme. The static
/// mod itself is built by StaticModBuilder at bootstrap; here live the text
/// theme (data/plugins/winter.toml), the icons of the two goods it renames
/// (the speedfog-icons overlay ships them) and, when <c>gifts = true</c>, the
/// winter gifts (a wrapped gift after every forward fog gate). The only setting is
/// <c>gifts</c> (absent or false: off). The catalogue is loaded once, on first
/// use, because the data dir comes from the Context.
/// </summary>
internal sealed class WinterPlugin : SpeedFogPlugin
{
    // (goods row, winter icon id): Golden Seed and Sacred Tear, which the
    // text theme renames to match.
    private static readonly (int Row, int IconId)[] IconRedirects =
    {
        (10010, SpeedFogIds.WinterGoldenSeedIcon),
        (10020, SpeedFogIds.WinterSacredTearIcon),
    };

    private WinterGiftsCatalog? _catalog;
    private IReadOnlyList<GiftArrival>? _plan;
    private bool _rowsWritten;

    public bool Gifts { get; }

    public override string? TextThemeName => "winter";

    public WinterPlugin(PluginConfig config)
    {
        foreach (var (key, value) in config.Extra)
        {
            if (key != "gifts")
                throw new InvalidDataException($"winter: unknown parameter '{key}'");
            Gifts = value.ValueKind switch
            {
                JsonValueKind.True => true,
                JsonValueKind.False => false,
                _ => throw new InvalidDataException($"winter: 'gifts' must be a boolean, got {value}"),
            };
        }
    }

    private WinterGiftsCatalog Catalog(Context ctx) =>
        _catalog ??= WinterGiftsCatalog.Load(Path.Combine(ctx.Config.DataDir, "plugins", "winter_gifts.toml"));

    public override void AfterFogModWrite(Context ctx)
    {
        if (!Gifts)
            return;
        var regionToFlags = ctx.InjectionResult.RegionToFlags;
        _plan = WinterGiftsPlan.Build(regionToFlags, ctx.GraphData.EventMap, ctx.GraphData.WinterGifts, Catalog(ctx));
        WinterGiftsPlan.AddArrivalFlags(regionToFlags, _plan);
        Console.WriteLine($"winter: {_plan.Count} gift arrivals");
    }

    public override void OnRegulation(Context ctx, RegulationEditor reg)
    {
        ThemeIconRedirect.ApplyTo(reg, "Winter", IconRedirects);
        if (!Gifts)
            return;
        WinterGiftsRegulationInjector.Inject(reg, Catalog(ctx));
        _rowsWritten = true;
    }

    public override void OnCommonEmevd(Context ctx)
    {
        if (!Gifts)
            return;
        var plan = _plan ?? throw new InvalidOperationException("winter: AfterFogModWrite did not run");
        WinterGiftsEmevdInjector.Inject(ctx.CommonEmevd, ctx.Events, Catalog(ctx), plan);
    }

    public override void OnModDirLate(Context ctx)
    {
        if (!Gifts)
            return;
        // RegulationPhase skips every OnRegulation when regulation.bin is missing.
        if (!_rowsWritten)
            throw new InvalidOperationException(
                "winter: gifts need regulation.bin for their goods and SpEffect rows, and it was unavailable");
        WinterGiftsTextInjector.Apply(ctx.ModDir, ctx.Config.GameDir, Catalog(ctx));
    }
}
