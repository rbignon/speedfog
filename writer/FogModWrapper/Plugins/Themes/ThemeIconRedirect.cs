using FogModWrapper.Common;
using SoulsFormats;

namespace FogModWrapper.Plugins.Themes;

/// <summary>
/// Repoints EquipParamGoods.iconId of the goods a theme renames to the icons
/// the speedfog-icons overlay ships for it (the 05_dummy.tpf.dcx superset
/// StaticModBuilder's ItemIconPatcher builds). The engine resolves the new
/// MENU_ItemIcon_&lt;id&gt; names through its loaded-TPF fallback lookup; see
/// docs/plugins/halloween-icons.md. Shared by the Halloween theme
/// (HalloweenIconInjector) and the winter theme (WinterPlugin), each with its
/// own (goods row, icon id) pairs; when both plugins are enabled, winter runs
/// last and its icons win, as its texts do.
/// </summary>
public static class ThemeIconRedirect
{
    /// <summary>Applies the redirects to the regulation's EquipParamGoods,
    /// logging under "&lt;theme&gt; icons"; without that param the icons stay
    /// vanilla.</summary>
    public static void ApplyTo(RegulationEditor reg, string theme, IReadOnlyList<(int Row, int IconId)> redirects)
    {
        var goods = reg.GetParam("EquipParamGoods");
        if (goods == null)
        {
            Console.WriteLine($"{theme} icons: EquipParamGoods unavailable, icons stay vanilla");
            return;
        }
        int changed = Apply(goods, theme, redirects);
        Console.WriteLine($"{theme} icons: repointed {changed} item icon id(s)");
    }

    /// <summary>Sets each row's iconId; a missing row is logged and skipped.
    /// Returns the number of rows changed.</summary>
    public static int Apply(PARAM goods, string theme, IReadOnlyList<(int Row, int IconId)> redirects)
    {
        int changed = 0;
        foreach (var (rowId, iconId) in redirects)
        {
            var row = goods[rowId];
            if (row == null)
            {
                Console.WriteLine($"{theme} icons: EquipParamGoods row {rowId} missing, skipping");
                continue;
            }
            row["iconId"].Value = (ushort)iconId; // u16 per Defs
            changed++;
        }
        return changed;
    }
}
