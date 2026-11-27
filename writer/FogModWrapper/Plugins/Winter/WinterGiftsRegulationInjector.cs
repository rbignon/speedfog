using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Plugins.Winter;

/// <summary>
/// Writes the winter gifts' EquipParamGoods and SpEffectParam rows: per gift a
/// goods row (the wrapped gift, same recipe as the race items goods) and its
/// marker SpEffect (which the use event waits on), plus the effect SpEffect
/// when the gift has one. Same pattern as the race items injector.
/// </summary>
public static class WinterGiftsRegulationInjector
{
    private const string Prefix = "winter_gifts:";

    /// <summary>Goods row cloned for every gift: Flask of Wondrous Physick.</summary>
    private const int GoodsTemplateId = 250;
    /// <summary>Marker SpEffect template, as the race items markers.</summary>
    private const int MarkerTemplateId = 10600;
    /// <summary>A zone effect lives two seconds and the zone loop re-applies it every second.</summary>
    private const float ZoneEndurance = 2f;

    public static void Inject(RegulationEditor reg, WinterGiftsCatalog catalog)
    {
        var goods = reg.GetParam("EquipParamGoods");
        var sp = reg.GetParam("SpEffectParam", "SpEffect");
        if (goods == null || sp == null)
            throw new InvalidOperationException($"{Prefix} EquipParamGoods or SpEffectParam missing from regulation.bin");
        Apply(goods, sp, catalog);
    }

    /// <summary>Lower-level entry point used by tests; operates on loaded PARAMs.</summary>
    public static void Apply(PARAM goods, PARAM sp, WinterGiftsCatalog catalog)
    {
        int effects = 0;
        foreach (var gift in catalog.Gifts)
        {
            AddGoodsRow(goods, gift, catalog.IconId);
            var marker = GameEditor.AddRow(sp, gift.MarkerId, MarkerTemplateId);
            ParamCells.SetExact(marker, "SpEffectParam", "effectEndurance", 1, Prefix, $"gift '{gift.Key}' marker");
            if (gift.Effect != null)
            {
                AddEffectRow(sp, gift);
                effects++;
            }
        }
        Console.WriteLine($"{Prefix} injected {catalog.Gifts.Count} goods row(s), markers and {effects} effect SpEffect row(s)");
    }

    private static void AddGoodsRow(PARAM goods, WinterGift gift, int iconId)
    {
        var row = GameEditor.AddRow(goods, gift.GoodsId, GoodsTemplateId);
        string owner = $"gift '{gift.Key}' goods";
        void Set(string field, double value) => ParamCells.SetExact(row, "EquipParamGoods", field, value, Prefix, owner);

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
        Set("refId_default", gift.MarkerId);
        Set("isConsume", 1);
        Set("isAutoEquip", 1);
        // The Physick template refills at a grace and shows a tutorial: a
        // gift must not come back after resting.
        Set("isFullSuppleItem", 0);
        Set("suppleType", 0);
        Set("itemGetTutorialFlagId", 0);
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
