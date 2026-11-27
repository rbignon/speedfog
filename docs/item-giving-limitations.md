# Item Giving Limitations

**Date:** 2026-02-15
**Status:** Active

How Elden Ring's EMEVD system constrains item delivery, and how SpeedFog works around them.

## EMEVD Item Types

The EMEVD instruction `DirectlyGivePlayerItem` (bank 2003, index 43) accepts an `ItemType` enum:

| EMEDF Value | Name | Param Table | Examples |
|-------------|------|-------------|----------|
| 0 | Weapon | EquipParamWeapon | Swords, shields, catalysts |
| 1 | Armor | EquipParamProtector | Head, body, arm, leg pieces |
| 2 | Ring | EquipParamAccessory | Talismans |
| 3 | Goods | EquipParamGoods | Sorceries, incantations, key items, consumables |

**There is no type 4 (Gem/Ash of War) in the EMEDF enum.** The enum stops at 3.

## What Happens with Type 4

Attempting to use `DirectlyGivePlayerItem` with raw type value 4:
- The instruction interprets 4 as an unknown/invalid type
- The game gives an item with display name `?WeaponName?`
- The actual Ash of War is never granted

## Alternative: AwardItemLot

`AwardItemLot` (bank 2003, index 4) uses ItemLotParam rows. ItemLotParam has its own category enum
(Paramdex `ER/Tdfs/ITEMLOT_ITEMCATEGORY.tdf`, checked 2026-11-27; vanilla lot 50000 holds goods 9100
with category 1):

| ITEMLOT_ITEMCATEGORY | Name |
|----------------------|------|
| 0 | None |
| 1 | Goods |
| 2 | Weapon |
| 3 | Protector |
| 4 | Accessory |
| 5 | **Gem** |
| 6 | Custom weapon (a CustomWeaponParam row; the paramdef's maximum, not in the Paramdex enum; `RelayBossLoot.LotCustomWeapon`) |

An ItemLotParam row with category=4 and `AwardItemLot` gave the wrong item. This table used to list 4 as
Gem: that test used the Accessory category, and a lot with category 5 (Gem) has not been tried.

### Pickup popup

`DirectlyGivePlayerItem` gives silently: no pickup dialog and no pickup log (seen in game with the winter
gifts, 2026-11-27). `AwardItemLot` shows them as a pickup does, as FogRando's Bell of Passage lot at game
start does. Whether the dialog shows is the goods' `showDialogCondType` (2, the default: only for an item
the player never had; 0 on six hidden goods, 9006, 9012-9015 and 9031; 1, which no vanilla goods uses, is
assumed to mean always), the log its `showLogCondType`. The winter gifts
award a flagless ItemLotParam_map row on every arrival for this (`docs/plugins/winter.md`, "Gifts").

## Solution: ShopLineupParam

`ShopLineupParam` has a broader type enum that includes Gems:

| SHOP_LINEUP_EQUIPTYPE | Name |
|-----------------------|------|
| 0 | Weapon |
| 1 | Protector |
| 2 | Accessory |
| 3 | Goods |
| 4 | **Gem** |

Adding a row to ShopLineupParam with `equipType=4`, `price=0` makes the Ash of War appear for free in the Twin Maiden Husks shop at Roundtable Hold.

## SpeedFog Implementation

### Care Package Items (types 0-3)

`StartingItemInjector.cs` gives weapons, armor, talismans, and spells via EMEVD:

```
Event 755860000 (common.emevd):
  Wait for flag 1040292051 (start trigger)
  Skip if flag 1040299001 already set
  For each item with type < 4:
    DirectlyGivePlayerItem(type, id, 6001, 1)
  SetEventFlag(1040299001)  // prevent re-giving
```

### Care Package Ashes of War (type 4)

Items with type >= 4 are skipped by `StartingItemInjector` with a log message. There is no mechanism to give Ashes of War at game start — the default `ashes_of_war` count is 0 for this reason.

### Smithing Stones

`ShopInjector.cs` uses the same ShopLineupParam mechanism with `equipType=3` (Goods) for smithing stones and `equipType=0` (Weapon) for the Sentry's Torch. Shop IDs: 101800-101818 (8 normal + 9 somber + 1 Ancient Dragon + 1 Sentry's Torch). The Sentry's Torch (weapon ID 24070000, 10,000 runes) is configurable via `sentry_torch_shop` in `[run]`.

### Starting Resources

`StartingResourcesInjector.cs` gives consumables via `DirectlyGivePlayerItem` with type=3 (Goods):
- Golden Seeds (10010), Sacred Tears (10020), Larval Tears (8185)

## Weapon Upgrade Encoding

Weapon param IDs encode upgrade level directly: `final_id = base_id + upgrade_level`.

Standard vs. somber conversion: `somber_level = floor(standard_level / 2.5)`.

Examples:
- Uchigatana base=1130000, +8 → 1130008
- Moonveil base=4020000 (somber), standard +8 → somber +3 → 4020003

## Key Takeaways

1. **EMEVD cannot give Gems** — the instruction enum simply doesn't support it
2. **ItemLotParam category 4 is Accessory, not Gem**: the Gem category is 5, untried
3. **ShopLineupParam supports Gems** — equipType=4 (Gem) works, but SpeedFog does not use this
4. **SpeedFog skips Gems** — care package `ashes_of_war` count defaults to 0; type >= 4 items are logged and skipped
5. **RandoCalypse mod** uses runtime memory injection for gems — a different approach entirely
6. **`DirectlyGivePlayerItem` is silent**: `AwardItemLot` shows the pickup dialog and log

## References

- EMEVD instruction definitions: `data/er-common.emedf.json`
- StartingItemInjector: `writer/FogModWrapper/Start/StartingItemInjector.cs`
- ShopInjector: `writer/FogModWrapper/Start/ShopInjector.cs`
- Care package sampling: `speedfog/care_package.py`
- Item pool definitions: `data/care_package_items.toml`
