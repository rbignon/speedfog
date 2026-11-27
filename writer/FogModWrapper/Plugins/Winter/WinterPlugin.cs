using System.Text.Json;
using FogModWrapper.Common;
using FogModWrapper.Models;
using FogModWrapper.Pipeline;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// [plugin.winter]: the FogModWrapper side of the winter theme. The static
/// mod itself is built by StaticModBuilder at bootstrap; here live the text
/// theme (data/plugins/winter.toml) and, when <c>gifts = true</c>, the winter
/// gifts (a wrapped gift after every forward fog gate). The only setting is
/// <c>gifts</c> (absent or false: off). The catalogue is loaded once, on first
/// use, because the data dir comes from the Context.
/// </summary>
internal sealed class WinterPlugin : SpeedFogPlugin
{
    private WinterGiftsCatalog? _catalog;
    private IReadOnlyList<GiftArrival> _plan = Array.Empty<GiftArrival>();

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
        if (Gifts)
            WinterGiftsRegulationInjector.Inject(reg, Catalog(ctx));
    }

    public override void OnCommonEmevd(Context ctx)
    {
        if (Gifts)
            WinterGiftsEmevdInjector.Inject(
                ctx.CommonEmevd, ctx.Events, Catalog(ctx),
                _plan ?? throw new InvalidOperationException("winter: AfterFogModWrite did not run"));
    }

    public override void OnModDirLate(Context ctx)
    {
        // Task 7
    }
}
