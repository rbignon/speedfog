using FogModWrapper.Common;
using FogModWrapper.Plugins.Themes;
using SoulsFormats;

namespace FogModWrapper.Plugins.Halloween;

/// <summary>
/// Repoints Golden Seed / Sacred Tear inventory icons to
/// the Halloween icons shipped by the speedfog-icons overlay
/// (05_dummy.tpf.dcx superset built by StaticModBuilder). The engine
/// resolves the new MENU_ItemIcon_{60383,60384} names via its
/// loaded-TPF fallback lookup;
/// see docs/plugins/halloween-icons.md, including the in-game check this
/// experiment still owes and its revert path. Opt-in via
/// [plugin.halloween]; without the plugin, iconId stays vanilla. The
/// mechanism is <see cref="ThemeIconRedirect"/>, shared with the winter theme.
/// </summary>
public static class HalloweenIconInjector
{
    // (goods row, halloween icon id) pairs; vanilla ids in SpeedFogIds docs.
    private static readonly (int Row, int IconId)[] Redirects =
    {
        (10010, SpeedFogIds.HalloweenGoldenSeedIcon),
        (10020, SpeedFogIds.HalloweenSacredTearIcon),
    };

    public static void ApplyTo(RegulationEditor reg) => ThemeIconRedirect.ApplyTo(reg, "Halloween", Redirects);

    public static int Apply(PARAM goods) => ThemeIconRedirect.Apply(goods, "Halloween", Redirects);
}
