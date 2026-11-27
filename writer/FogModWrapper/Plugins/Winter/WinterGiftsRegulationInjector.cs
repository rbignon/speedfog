using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// Writes the winter gifts' param rows: the one gift goods row (every kind
/// shares it, same recipe as the race items goods), the ItemLotParam_map row
/// the arrival event awards it through (the pickup popup), the goods' marker
/// SpEffect (which the use events wait on), and the effect SpEffect of each
/// gift that has one. Same pattern as the race items injector.
/// </summary>
public static class WinterGiftsRegulationInjector
{
    private const string Prefix = "winter_gifts:";

    /// <summary>Goods row cloned for the gift: Flask of Wondrous Physick.</summary>
    private const int GoodsTemplateId = 250;
    /// <summary>Marker SpEffect template, as the race items markers.</summary>
    private const int MarkerTemplateId = 10600;
    /// <summary>Item lot cloned for the gift, as FogRando's Bell of Passage
    /// lot: one goods (9100) in slot 1.</summary>
    private const int ItemLotTemplateId = 50000;
    /// <summary>ITEMLOT_ITEMCATEGORY of a goods (vanilla lot 50000 holds goods 9100 with it).</summary>
    private const int ItemLotCategoryGoods = 1;
    /// <summary>GET_DIALOG_CONDITION_TYPE, unpublished: 2 is the documented
    /// default (new items only, every vanilla goods but six), 0 sits on the six
    /// hidden goods (9006, 9012-9015, 9031), so 1 is assumed to mean always; no
    /// vanilla goods uses it (see the owed in-game pass in docs/plugins/winter.md).</summary>
    private const int DialogAlways = 1;
    /// <summary>A zone effect is permanent: the zone loop applies it when the
    /// player lacks it and the next fog's arrival clears it. A 2 s one
    /// re-applied every second made the max HP and stamina bars flicker in game.</summary>
    private const float ZoneEndurance = -1f;

    public static void Inject(RegulationEditor reg, WinterGiftsCatalog catalog)
    {
        var goods = reg.GetParam("EquipParamGoods");
        var sp = reg.GetParam("SpEffectParam", "SpEffect");
        var lots = reg.GetParam("ItemLotParam_map", "ItemLotParam");
        if (goods == null || sp == null || lots == null)
            throw new InvalidOperationException(
                $"{Prefix} EquipParamGoods, SpEffectParam or ItemLotParam_map missing from regulation.bin");
        Apply(goods, sp, lots, catalog);
    }

    /// <summary>Lower-level entry point used by tests; operates on loaded PARAMs.</summary>
    public static void Apply(PARAM goods, PARAM sp, PARAM lots, WinterGiftsCatalog catalog)
    {
        AddGoodsRow(goods, catalog.IconId);
        AddItemLotRow(lots);
        var marker = GameEditor.AddRow(sp, SpeedFogIds.WinterGiftMarkerId, MarkerTemplateId);
        ParamCells.SetExact(marker, "SpEffectParam", "effectEndurance", 1, Prefix, "gift goods marker");
        int effects = 0;
        foreach (var gift in catalog.Gifts)
        {
            if (gift.Effect != null)
            {
                AddEffectRow(sp, gift);
                effects++;
            }
        }
        Console.WriteLine($"{Prefix} injected the gift goods, its item lot and marker, and {effects} effect SpEffect row(s)");
    }

    private static void AddGoodsRow(PARAM goods, int iconId)
    {
        var row = GameEditor.AddRow(goods, SpeedFogIds.WinterGiftGoodsId, GoodsTemplateId);
        void Set(string field, double value) =>
            ParamCells.SetExact(row, "EquipParamGoods", field, value, Prefix, "gift goods");

        Set("goodsType", 0);
        Set("replaceItemId", -1);
        Set("maxNum", 1);
        Set("isOnlyOne", 1);
        Set("isDiscard", 0);
        Set("isDeposit", 0);
        Set("isDrop", 0);
        Set("sellValue", -1);
        Set("iconId", iconId);
        Set("refCategory", 2);
        Set("refId_default", SpeedFogIds.WinterGiftMarkerId);
        Set("isConsume", 1);
        Set("isAutoEquip", 1);
        // The Physick template refills at a grace and shows a tutorial: a
        // gift must not come back after resting.
        Set("isFullSuppleItem", 0);
        Set("suppleType", 0);
        Set("itemGetTutorialFlagId", 0);
        // Every gift shows the pickup dialog, not only the first one.
        Set("showDialogCondType", DialogAlways);
        Set("showLogCondType", 1);
    }

    private static void AddItemLotRow(PARAM lots)
    {
        if (lots[SpeedFogIds.WinterGiftItemLotId + 1] != null)
            throw new InvalidOperationException(
                $"{Prefix} ItemLotParam_map row {SpeedFogIds.WinterGiftItemLotId + 1} exists: "
                + $"awarding the gift lot {SpeedFogIds.WinterGiftItemLotId} would award it too");
        var row = GameEditor.AddRow(lots, SpeedFogIds.WinterGiftItemLotId, ItemLotTemplateId);
        void Set(string field, double value) =>
            ParamCells.SetExact(row, "ItemLotParam", field, value, Prefix, "gift item lot");

        Set("lotItemId01", SpeedFogIds.WinterGiftGoodsId);
        Set("lotItemCategory01", ItemLotCategoryGoods);
        Set("lotItemNum01", 1);
        Set("lotItemBasePoint01", 1000);
        // No flag: every arrival awards the lot again.
        Set("getItemFlagId", 0);
        Set("getItemFlagId01", 0);
    }

    private static void AddEffectRow(PARAM sp, WinterGift gift)
    {
        var effect = gift.Effect!;
        string owner = $"gift '{gift.Key}' effect";
        var row = GameEditor.AddRow(sp, effect.Id, effect.Template);
        foreach (var (field, value) in effect.Fields)
            ParamCells.SetExact(row, "SpEffectParam", field, value, Prefix, owner);
        switch (gift.Duration.Kind)
        {
            case GiftDurationKind.Zone:
                ParamCells.SetExact(row, "SpEffectParam", "effectEndurance", ZoneEndurance, Prefix, owner);
                break;
            case GiftDurationKind.Timed:
                ParamCells.SetExact(row, "SpEffectParam", "effectEndurance", gift.Duration.Seconds, Prefix, owner);
                break;
        }
    }
}
