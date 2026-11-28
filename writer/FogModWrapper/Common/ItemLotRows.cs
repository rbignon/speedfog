using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.Common;

/// <summary>
/// ItemLotParam_map rows an EMEVD <c>AwardItemLot</c> gives one item through.
/// An awarded lot shows the pickup popup; <c>DirectlyGivePlayerItem</c> and
/// the racing mod's func_item_inject give silently (both seen in game).
/// Shared by the winter gift and the Talisman Thief's talismans.
/// </summary>
public static class ItemLotRows
{
    /// <summary>Lot cloned, as FogRando's Bell of Passage lot: one goods
    /// (9100) in slot 1.</summary>
    public const int TemplateId = 50000;

    /// <summary>ITEMLOT_ITEMCATEGORY of a goods (vanilla lot 50000 holds goods
    /// 9100 with it).</summary>
    public const int CategoryGoods = 1;

    /// <summary>ITEMLOT_ITEMCATEGORY of a talisman (vanilla lot 100600 holds
    /// talisman 6070 with it).</summary>
    public const int CategoryAccessory = 4;

    /// <summary>Adds lot <paramref name="lotId"/>, which gives one
    /// <paramref name="itemId"/> of <paramref name="category"/> on every award
    /// (no flag). Refuses a row at the id and at the next one: the game awards
    /// the row after a lot with it. <paramref name="prefix"/> and
    /// <paramref name="owner"/> start the error messages, as for
    /// <see cref="ParamCells.SetExact"/>.</summary>
    public static PARAM.Row AddSingleItem(
        PARAM lots, int lotId, int itemId, int category, string prefix, string owner)
    {
        if (lots[lotId] != null)
            throw new InvalidOperationException(
                $"{prefix} {owner}: ItemLotParam_map row {lotId} exists already");
        if (lots[lotId + 1] != null)
            throw new InvalidOperationException(
                $"{prefix} {owner}: ItemLotParam_map row {lotId + 1} exists: "
                + $"awarding the lot {lotId} would award it too");
        var row = GameEditor.AddRow(lots, lotId, TemplateId);
        void Set(string field, double value) =>
            ParamCells.SetExact(row, "ItemLotParam", field, value, prefix, owner);

        Set("lotItemId01", itemId);
        Set("lotItemCategory01", category);
        Set("lotItemNum01", 1);
        Set("lotItemBasePoint01", 1000);
        // No flag: every award gives the item again.
        Set("getItemFlagId", 0);
        Set("getItemFlagId01", 0);
        return row;
    }
}
