using FogModWrapper.Common;
using SoulsFormats;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// Writes the winter gift texts for engus and frafr: the one name, info and
/// caption shared by every gift goods row (FMG entry id = goods id, base
/// GoodsName / GoodsInfo / GoodsCaption of item_dlc02.msgbnd.dcx) and one
/// reveal message per gift (EventTextForMap of menu_dlc02.msgbnd.dcx, id =
/// goods id, the id the use event passes to DisplayBlinkingMessage). Same
/// add-or-replace pattern as RaceItemsTextInjector.
/// </summary>
public static class WinterGiftsTextInjector
{
    public const string ItemBnd = "item_dlc02.msgbnd.dcx";
    public const string MenuBnd = "menu_dlc02.msgbnd.dcx";

    /// <summary>The FMG of MenuBnd holding text 4200 ("Somewhere, a heavy door
    /// has opened"), which DisplayBlinkingMessage reads (see HeavyDoorMessagePatcher).</summary>
    public const string RevealFmg = "EventTextForMap.fmg";

    public static void Apply(string modDir, string gameDir, WinterGiftsCatalog catalog)
    {
        var gameMsgDir = Path.Combine(gameDir, "msg");
        if (!Directory.Exists(gameMsgDir))
        {
            Console.WriteLine("winter: game msg directory not found, skipping gift texts");
            return;
        }

        foreach (var langDir in Directory.GetDirectories(gameMsgDir))
        {
            var lang = Path.GetFileName(langDir);
            if (!MsgBndEditor.TargetLanguages.Contains(lang))
                continue;

            var goods = catalog.Goods;
            var goodsIds = catalog.Gifts.Select(g => g.GoodsId).ToList();

            MsgBndEditor.EditBnd(modDir, langDir, lang, ItemBnd, bnd =>
            {
                int n = 0;
                n += SetEntries(bnd, "GoodsName.fmg", goodsIds.Select(id =>
                    (id, MsgBndEditor.LocalizedText(lang, goods.Name, goods.NameFr))));
                n += SetEntries(bnd, "GoodsInfo.fmg", goodsIds.Select(id =>
                    (id, MsgBndEditor.LocalizedText(lang, goods.Info, goods.InfoFr))));
                n += SetEntries(bnd, "GoodsCaption.fmg", goodsIds.Select(id =>
                    (id, MsgBndEditor.LocalizedText(lang, goods.Caption, goods.CaptionFr))));
                return n;
            });

            MsgBndEditor.EditBnd(modDir, langDir, lang, MenuBnd, bnd =>
                SetEntries(bnd, RevealFmg, catalog.Gifts.Select(g =>
                    (g.GoodsId, MsgBndEditor.LocalizedText(lang, g.Reveal, g.RevealFr)))));
        }
    }

    private static int SetEntries(BND4 bnd, string fmgName, IEnumerable<(int Id, string Text)> entries)
    {
        // Exact file name: GoodsName_dlc01.fmg etc. also contain the base name.
        var file = bnd.Files.Find(f =>
            Path.GetFileName(f.Name.Replace('\\', '/')) == fmgName);
        if (file == null)
            return 0;

        var fmg = FMG.Read(file.Bytes);
        int n = 0;
        foreach (var (id, text) in entries)
        {
            var existing = fmg.Entries.Find(e => e.ID == id);
            if (existing != null)
                existing.Text = text;
            else
                fmg.Entries.Add(new FMG.Entry(id, text));
            n++;
        }
        file.Bytes = fmg.Write();
        return n;
    }
}
