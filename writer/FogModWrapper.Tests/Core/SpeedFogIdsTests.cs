using Xunit;

namespace FogModWrapper.Tests.Core;

public class SpeedFogIdsTests
{
    // FogMod allocates its own entities/regions from this base upward
    // (SpeedFogIds.FogModEntityMin); SpeedFog event IDs must stay below.
    private const int FogModEntityMin = 755890000;

    [Fact]
    public void EventRanges_AreDisjoint()
    {
        var ordered = SpeedFogIds.EventRanges.OrderBy(r => r.Base).ToList();
        for (int i = 1; i < ordered.Count; i++)
        {
            var prev = ordered[i - 1];
            var curr = ordered[i];
            Assert.True(
                prev.End <= curr.Base,
                $"Range overlap: {prev.Owner} [{prev.Base}, {prev.End}) collides " +
                $"with {curr.Owner} [{curr.Base}, {curr.End})");
        }
    }

    [Fact]
    public void EventRanges_StayBelowFogModEntityBase()
    {
        foreach (var range in SpeedFogIds.EventRanges)
        {
            Assert.True(
                range.End <= FogModEntityMin,
                $"{range.Owner} range ends at {range.End}, past FogMod base {FogModEntityMin}");
        }
    }

    [Fact]
    public void EventRanges_HavePositiveCapacityAndUniqueOwners()
    {
        Assert.All(SpeedFogIds.EventRanges, r => Assert.True(r.Capacity > 0));
        Assert.Equal(
            SpeedFogIds.EventRanges.Count,
            SpeedFogIds.EventRanges.Select(r => r.Owner).Distinct().Count());
    }

    [Fact]
    public void EventRanges_ListEveryDeclaredRange()
    {
        // A range missing from EventRanges escapes the disjointness checks
        // above. Every IdRange is an event range unless listed here as
        // living in another id namespace, so a forgotten one fails.
        var otherNamespaces = new[] { nameof(SpeedFogIds.BossNameFmgIds) };
        var declared = typeof(SpeedFogIds)
            .GetFields(System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Static)
            .Where(f => f.FieldType == typeof(SpeedFogIds.IdRange) && !otherNamespaces.Contains(f.Name))
            .Select(f => (SpeedFogIds.IdRange)f.GetValue(null)!)
            .ToList();
        Assert.NotEmpty(declared);
        Assert.All(declared, r => Assert.Contains(r, SpeedFogIds.EventRanges));
    }

    [Fact]
    public void AuxiliaryFlags_AreUniqueAndOutsideFogModAllocations()
    {
        Assert.Equal(
            SpeedFogIds.AuxiliaryFlags.Count,
            SpeedFogIds.AuxiliaryFlags.Distinct().Count());
        // The shared finger-pickup flag is FogMod's, not one of ours
        Assert.DoesNotContain(SpeedFogIds.FingerPickupFlag, SpeedFogIds.AuxiliaryFlags);
    }

    [Fact]
    public void JumpscareLayerFlags_AreSavedModStateFlagsClearOfTheOthers()
    {
        var flags = Enumerable.Range(
            SpeedFogIds.HalloweenJumpscareLayerFlagBase,
            SpeedFogIds.HalloweenJumpscareLayerFlagCount).ToList();
        // Saved category 1050290, offsets 0-99 (docs/event-flags.md): a
        // played layer must survive deaths and quit-outs.
        Assert.All(flags, f => Assert.InRange(f, 1050290000, 1050290099));
        // Offset 0 is items_spawned_flag (allocated Python-side), offset 1
        // the RUN COMPLETE banner guard.
        Assert.DoesNotContain(1050290000, flags);
        Assert.DoesNotContain(SpeedFogIds.BannerShownFlag, flags);
    }

    [Fact]
    public void RaceItems_AreRegisteredAndTheirFlagsClearOfHalloweenAndTheBase()
    {
        Assert.Contains(SpeedFogIds.RaceItemEvents, SpeedFogIds.EventRanges);

        var use = Enumerable.Range(SpeedFogIds.RaceItemUseFlagBase, 100).ToHashSet();
        var remove = Enumerable.Range(SpeedFogIds.RaceItemRemoveFlagBase, 100).ToHashSet();
        Assert.Empty(use.Intersect(remove));

        var others = new HashSet<int> { SpeedFogIds.BannerShownFlag, 1050290000 };
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareLayerFlagBase, SpeedFogIds.HalloweenJumpscareLayerFlagCount));
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareLeftFlagBase, SpeedFogIds.HalloweenJumpscareLeftFlagCount));
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareEnteredFlagBase, SpeedFogIds.HalloweenJumpscareEnteredFlagCount));
        Assert.Empty(use.Intersect(others));
        Assert.Empty(remove.Intersect(others));

        // Saved category 1050290 (flags 1050290000-1050290999).
        Assert.All(use.Concat(remove), f => Assert.Equal(1050290, f / 1000));

        // Param ids: clear of the Phantom skin range right below.
        Assert.True(SpeedFogIds.RaceItemParamIdMin > PhantomCatalogLoader.IdRangeEnd);
    }

    [Fact]
    public void TalismanRemovalFlags_HaveOneEventEachAndStayClearOfEveryOtherSavedFlag()
    {
        Assert.Contains(SpeedFogIds.RaceItemTalismanEvents, SpeedFogIds.EventRanges);
        Assert.Equal(SpeedFogIds.RaceItemTalismanEvents.Capacity, SpeedFogIds.RaceItemTalismanRemoveFlagCount);

        var talismans = Enumerable.Range(
            SpeedFogIds.RaceItemTalismanRemoveFlagBase, SpeedFogIds.RaceItemTalismanRemoveFlagCount).ToHashSet();
        var others = new HashSet<int> { SpeedFogIds.BannerShownFlag, 1050290000 };
        others.UnionWith(Enumerable.Range(SpeedFogIds.RaceItemUseFlagBase, 100));
        others.UnionWith(Enumerable.Range(SpeedFogIds.RaceItemRemoveFlagBase, 100));
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareLayerFlagBase, SpeedFogIds.HalloweenJumpscareLayerFlagCount));
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareLeftFlagBase, SpeedFogIds.HalloweenJumpscareLeftFlagCount));
        others.UnionWith(Enumerable.Range(SpeedFogIds.HalloweenJumpscareEnteredFlagBase, SpeedFogIds.HalloweenJumpscareEnteredFlagCount));
        Assert.Empty(talismans.Intersect(others));

        // Saved category 1050290 (flags 1050290000-1050290999).
        Assert.All(talismans, f => Assert.Equal(1050290, f / 1000));
    }

    [Fact]
    public void TalismanGifts_HaveAFlagAnEventAndALotPerTalismanInTheirOwnRanges()
    {
        int count = SpeedFogIds.RaceItemTalismanRemoveFlagCount;
        Assert.Contains(SpeedFogIds.RaceItemTalismanGiftEvents, SpeedFogIds.EventRanges);
        Assert.Contains(SpeedFogIds.RaceItemTalismanPageEvents, SpeedFogIds.EventRanges);
        Assert.Equal(count, SpeedFogIds.RaceItemTalismanGiftEvents.Capacity);

        // Category 1050290 is full (the relay holds its top); the give flags
        // and the page flag that makes the game allocate it have saved
        // category 1050299 to themselves, the page flag above the give flags.
        int firstFlag = SpeedFogIds.RaceItemTalismanGiveFlagBase;
        int lastFlag = firstFlag + count - 1;
        Assert.Equal(1050299, firstFlag / 1000);
        Assert.Equal(1050299, lastFlag / 1000);
        Assert.Equal(1050299, SpeedFogIds.RaceItemTalismanPageFlag / 1000);
        Assert.True(SpeedFogIds.RaceItemTalismanPageFlag > lastFlag);

        // Lot n at base + 2n, each followed by an empty id, above the winter
        // gift's lot and the empty id it needs.
        Assert.True(SpeedFogIds.RaceItemTalismanItemLotBase > SpeedFogIds.WinterGiftItemLotId + 1);
    }

    [Fact]
    public void SpeedFogSavedFlags_SitOnSavedOffsets()
    {
        // The fourth-from-last digit of a flag id sets its kind: 0, 4, 7, 8
        // and 9 are saved, 2 and 5 temporary, 1, 3 and 6 no flag at all (the
        // game never allocates such a category, so a write is a silent no-op;
        // see docs/event-flags.md). Every flag range SpeedFog owns, first and
        // last flag.
        var ranges = new (string Name, int First, int Count)[]
        {
            ("banner", SpeedFogIds.BannerShownFlag, 1),
            ("jumpscare layers", SpeedFogIds.HalloweenJumpscareLayerFlagBase, SpeedFogIds.HalloweenJumpscareLayerFlagCount),
            ("jumpscare left", SpeedFogIds.HalloweenJumpscareLeftFlagBase, SpeedFogIds.HalloweenJumpscareLeftFlagCount),
            ("jumpscare entered", SpeedFogIds.HalloweenJumpscareEnteredFlagBase, SpeedFogIds.HalloweenJumpscareEnteredFlagCount),
            ("race item use", SpeedFogIds.RaceItemUseFlagBase, 100),
            ("race item removal", SpeedFogIds.RaceItemRemoveFlagBase, 100),
            ("talisman removal", SpeedFogIds.RaceItemTalismanRemoveFlagBase, SpeedFogIds.RaceItemTalismanRemoveFlagCount),
            ("talisman give", SpeedFogIds.RaceItemTalismanGiveFlagBase, SpeedFogIds.RaceItemTalismanRemoveFlagCount),
            ("talisman page", SpeedFogIds.RaceItemTalismanPageFlag, 1),
            ("zone tracking", SpeedFogIds.ZoneFlagBase, 1000),
            ("relay single", SpeedFogIds.RelayLockFlag, 5),
            ("relay warps", SpeedFogIds.RelayWarpFlagBase, SpeedFogIds.RelayWarpFlagCount),
            ("relay loot", SpeedFogIds.RelayLootFlagBase, SpeedFogIds.RelayLootFlagCount),
            ("relay token", SpeedFogIds.RelayTokenFlagBase, SpeedFogIds.RelayTokenBits),
            ("relay page", SpeedFogIds.RelayPageFlag, 1),
            ("winter arrival", SpeedFogIds.WinterGiftArrivalFlagBase, SpeedFogIds.WinterGiftArrivalFlagCount),
            ("winter active", SpeedFogIds.WinterGiftActiveFlagBase, SpeedFogIds.WinterGiftActiveFlagCount),
            ("winter wrapped", SpeedFogIds.WinterGiftWrappedFlagBase, SpeedFogIds.WinterGiftWrappedFlagCount),
            ("winter delivered", SpeedFogIds.WinterGiftDeliveredFlagBase, SpeedFogIds.WinterGiftDeliveredFlagCount),
        };
        var saved = new[] { 0, 4, 7, 8, 9 };
        foreach (var (name, first, count) in ranges)
            foreach (int flag in new[] { first, first + count - 1 })
                Assert.True(saved.Contains(flag / 1000 % 10), $"{name}: flag {flag} is not on a saved offset");
    }

    [Fact]
    public void RelayFlags_HaveAnEventPerWarpFlagAndStayClearOfEveryOtherSavedFlag()
    {
        Assert.Contains(SpeedFogIds.RelayEvents, SpeedFogIds.EventRanges);
        // Slot 0: Chapel warp; slots 10+: one per warp flag.
        Assert.True(10 + SpeedFogIds.RelayWarpFlagCount <= SpeedFogIds.RelayEvents.Capacity);

        var relay = Enumerable.Range(SpeedFogIds.RelayWarpFlagBase, SpeedFogIds.RelayWarpFlagCount).ToHashSet();
        Assert.DoesNotContain(SpeedFogIds.RelayLockFlag, relay);
        Assert.DoesNotContain(SpeedFogIds.RelayChapelWarpFlag, relay);
        Assert.NotEqual(SpeedFogIds.RelayLockFlag, SpeedFogIds.RelayChapelWarpFlag);
        Assert.DoesNotContain(SpeedFogIds.RelayFastTravelFlag, relay);
        Assert.DoesNotContain(SpeedFogIds.RelayTravelLockFlag, relay);
        Assert.DoesNotContain(SpeedFogIds.RelayRoundtableWarpFlag, relay);
        var single = new[]
        {
            SpeedFogIds.RelayLockFlag, SpeedFogIds.RelayChapelWarpFlag, SpeedFogIds.RelayFastTravelFlag,
            SpeedFogIds.RelayTravelLockFlag, SpeedFogIds.RelayRoundtableWarpFlag,
        };
        Assert.Equal(5, single.Distinct().Count());
        relay.UnionWith(single);

        // Everything below the relay flags in the category is taken by the
        // other features; the relay flags sit above the last of them.
        int lastOther = SpeedFogIds.RaceItemTalismanRemoveFlagBase + SpeedFogIds.RaceItemTalismanRemoveFlagCount - 1;
        Assert.All(relay, f => Assert.True(f > lastOther));

        // Saved category 1050290 (flags 1050290000-1050290999).
        Assert.All(relay, f => Assert.Equal(1050290, f / 1000));
    }

    [Fact]
    public void RelayFlags_OfTheSecondCategoryStayInsideItAndApart()
    {
        int lootEnd = SpeedFogIds.RelayLootFlagBase + SpeedFogIds.RelayLootFlagCount;
        int tokenEnd = SpeedFogIds.RelayTokenFlagBase + SpeedFogIds.RelayTokenBits;
        Assert.True(lootEnd <= SpeedFogIds.RelayTokenFlagBase);
        Assert.True(tokenEnd <= SpeedFogIds.RelayPageFlag);
        foreach (int f in new[] { SpeedFogIds.RelayLootFlagBase, lootEnd - 1,
                     SpeedFogIds.RelayTokenFlagBase, tokenEnd - 1, SpeedFogIds.RelayPageFlag })
            Assert.Equal(1050297, f / 1000);
    }

    [Fact]
    public void WinterGiftFlags_StayClearOfEveryOtherSavedFlagAndHaveAnEventPerSlot()
    {
        int arrivalFirst = SpeedFogIds.WinterGiftArrivalFlagBase;
        int arrivalLast = arrivalFirst + SpeedFogIds.WinterGiftArrivalFlagCount - 1;
        int activeFirst = SpeedFogIds.WinterGiftActiveFlagBase;
        int activeLast = activeFirst + SpeedFogIds.WinterGiftActiveFlagCount - 1;
        int wrappedFirst = SpeedFogIds.WinterGiftWrappedFlagBase;
        int wrappedLast = wrappedFirst + SpeedFogIds.WinterGiftWrappedFlagCount - 1;
        int deliveredFirst = SpeedFogIds.WinterGiftDeliveredFlagBase;
        int deliveredLast = deliveredFirst + SpeedFogIds.WinterGiftDeliveredFlagCount - 1;
        Assert.Equal(1050298000, arrivalFirst);
        Assert.Equal(1050298399, arrivalLast);
        Assert.Equal(1050298500, activeFirst);
        Assert.Equal(1050298549, activeLast);
        Assert.Equal(1050298550, wrappedFirst);
        Assert.Equal(1050298599, wrappedLast);
        Assert.Equal(1050298600, deliveredFirst);
        Assert.Equal(1050298999, deliveredLast);
        Assert.True(arrivalLast < activeFirst);
        Assert.True(activeLast < wrappedFirst);
        Assert.True(wrappedLast < deliveredFirst);
        // One wrapped flag per gift kind, like the active flags.
        Assert.Equal(SpeedFogIds.WinterGiftMaxKinds, SpeedFogIds.WinterGiftWrappedFlagCount);
        // One delivered flag per arrival flag, inside the category.
        Assert.Equal(SpeedFogIds.WinterGiftArrivalFlagCount, SpeedFogIds.WinterGiftDeliveredFlagCount);
        Assert.Equal(1050298, deliveredLast / 1000);

        foreach (int other in new[] {
                     SpeedFogIds.ResourcesGivenFlag, SpeedFogIds.BannerShownFlag,
                     SpeedFogIds.RaceItemUseFlagBase, SpeedFogIds.RaceItemRemoveFlagBase,
                     SpeedFogIds.RaceItemTalismanRemoveFlagBase, SpeedFogIds.RelayLockFlag,
                     SpeedFogIds.RelayWarpFlagBase + SpeedFogIds.RelayWarpFlagCount - 1,
                     SpeedFogIds.ZoneFlagBase, SpeedFogIds.ZoneFlagBase + 999,
                     SpeedFogIds.RelayLootFlagBase, SpeedFogIds.RelayLootFlagBase + SpeedFogIds.RelayLootFlagCount - 1,
                     SpeedFogIds.RelayTokenFlagBase, SpeedFogIds.RelayTokenFlagBase + SpeedFogIds.RelayTokenBits - 1,
                     SpeedFogIds.RelayPageFlag })
        {
            Assert.False(other >= arrivalFirst && other <= arrivalLast, $"{other}");
            Assert.False(other >= activeFirst && other <= activeLast, $"{other}");
            Assert.False(other >= wrappedFirst && other <= wrappedLast, $"{other}");
            Assert.False(other >= deliveredFirst && other <= deliveredLast, $"{other}");
        }

        Assert.Equal(SpeedFogIds.WinterGiftArrivalFlagCount, SpeedFogIds.WinterGiftArrivalEvents.Capacity);
        Assert.Equal(SpeedFogIds.WinterGiftActiveFlagCount, SpeedFogIds.WinterGiftUseEvents.Capacity);
        Assert.Equal(SpeedFogIds.WinterGiftActiveFlagCount, SpeedFogIds.WinterGiftLoopEvents.Capacity);
        Assert.Equal(SpeedFogIds.WinterGiftMaxKinds, SpeedFogIds.WinterGiftActiveFlagCount);

        // The relay's events end right before the gifts' first range.
        Assert.True(SpeedFogIds.RelayEvents.Base + SpeedFogIds.RelayEvents.Capacity <= SpeedFogIds.WinterGiftArrivalEvents.Base);
        Assert.Contains(SpeedFogIds.WinterGiftArrivalEvents, SpeedFogIds.EventRanges);
        Assert.Contains(SpeedFogIds.WinterGiftUseEvents, SpeedFogIds.EventRanges);
        Assert.Contains(SpeedFogIds.WinterGiftLoopEvents, SpeedFogIds.EventRanges);
    }

    [Fact]
    public void RelayMusicFlags_SitOnATemporaryCategoryAndStayApart()
    {
        var named = new[] { SpeedFogIds.RelayMusicHeatFlag1, SpeedFogIds.RelayMusicHeatFlag2, SpeedFogIds.RelayMusicPageFlag };
        var last = SpeedFogIds.RelayMusicFlagBase + SpeedFogIds.RelayMusicFlagCount - 1;
        foreach (var flag in named.Append(SpeedFogIds.RelayMusicFlagBase).Append(last))
        {
            Assert.Equal(1050292, flag / 1000);          // one category
            Assert.Equal(2, flag / 1000 % 10);           // 2xxx: temporary, reset at a reload and at a rest
        }
        Assert.Equal(named.Length, named.Distinct().Count());
        Assert.All(named, flag => Assert.True(flag > last));
    }

    [Fact]
    public void RelayMusicEvents_HoldThePageEventAndThreeEventsPerTheme()
    {
        Assert.True(1 + 3 * SpeedFogIds.RelayMusicFlagCount <= SpeedFogIds.RelayMusicEvents.Capacity);
    }

    [Fact]
    public void WinterGiftParamIds_StayClearOfTheRaceItems()
    {
        Assert.True(SpeedFogIds.WinterGiftGoodsId > SpeedFogIds.RaceItemParamIdMax);
        Assert.True(SpeedFogIds.WinterGiftMarkerId > SpeedFogIds.RaceItemParamIdMax);
        Assert.True(SpeedFogIds.WinterGiftMarkerId < SpeedFogIds.WinterGiftEffectIdMin);
        Assert.True(SpeedFogIds.WinterGiftEffectIdMin <= SpeedFogIds.WinterGiftEffectIdMax);
        Assert.True(SpeedFogIds.WinterGiftGoodsId > PhantomCatalogLoader.IdRangeEnd
                    || SpeedFogIds.WinterGiftEffectIdMax < PhantomCatalogLoader.IdRangeStart);
    }

    [Fact]
    public void IconIds_DoNotOverlap()
    {
        // One namespace, one 05_dummy overlay: ItemIconPatcher replaces
        // textures by name, so two features on one id would share a texture.
        var raceItems = Enumerable.Range(
            SpeedFogIds.RaceItemIconIdMin,
            SpeedFogIds.RaceItemIconIdMax - SpeedFogIds.RaceItemIconIdMin + 1).ToHashSet();
        var singles = new[]
        {
            SpeedFogIds.HalloweenGoldenSeedIcon,
            SpeedFogIds.HalloweenSacredTearIcon,
            SpeedFogIds.WinterGiftIconId,
            SpeedFogIds.WinterGoldenSeedIcon,
            SpeedFogIds.WinterSacredTearIcon,
        };
        Assert.Equal(singles.Length, singles.Distinct().Count());
        Assert.All(singles, id => Assert.DoesNotContain(id, raceItems));
        Assert.Equal(60415, SpeedFogIds.WinterGiftIconId);
    }

    [Fact]
    public void RelayRuneSpEffects_StayClearOfEveryOtherSpEffectRow()
    {
        int first = SpeedFogIds.RelayRuneSpEffectBase;
        int last = first + SpeedFogIds.RelayRuneSpEffectCount - 1;
        foreach (int other in new[] { SpeedFogIds.UntouchableBossSpEffectRow, SpeedFogIds.DecorativeAmbusherSpEffectRow,
                     SpeedFogIds.UntouchableBrokenSpEffectRow, SpeedFogIds.UntouchableNearWarpMarkerSpEffect,
                     SpeedFogIds.RaceItemParamIdMin, SpeedFogIds.RaceItemParamIdMax,
                     PhantomCatalogLoader.IdRangeStart, PhantomCatalogLoader.IdRangeEnd })
            Assert.False(other >= first && other <= last, $"{other}");
    }

    [Fact]
    public void RaceItemEffectRange_SitsInsideTheParamRange()
    {
        Assert.True(SpeedFogIds.RaceItemEffectIdMin <= SpeedFogIds.RaceItemEffectIdMax);
        Assert.True(SpeedFogIds.RaceItemEffectIdMin >= SpeedFogIds.RaceItemParamIdMin);
        Assert.True(SpeedFogIds.RaceItemEffectIdMax <= SpeedFogIds.RaceItemParamIdMax);
        // Goods ids (and their marker SpEffects) sit below the effect slice.
        Assert.True(SpeedFogIds.RaceItemGoodsIdMax < SpeedFogIds.RaceItemEffectIdMin);
        Assert.True(SpeedFogIds.RaceItemGoodsIdMax >= SpeedFogIds.RaceItemParamIdMin);
    }

    [Fact]
    public void RaceItemImpactRange_SitsAboveTheEffectsInsideTheParamRange()
    {
        Assert.True(SpeedFogIds.RaceItemImpactIdMin <= SpeedFogIds.RaceItemImpactIdMax);
        Assert.True(SpeedFogIds.RaceItemEffectIdMax < SpeedFogIds.RaceItemImpactIdMin);
        Assert.True(SpeedFogIds.RaceItemImpactIdMax <= SpeedFogIds.RaceItemParamIdMax);
    }

    [Fact]
    public void JumpscareMirrorFlags_AreSavedModStateFlagsDisjointFromTheLayerFlags()
    {
        // The mirror flags replace the zone-tracking flags the racing mod
        // clears: they must sit in the saved mod-state category the mod
        // never polls (1050290xxx, offsets 0-99), clear of every other
        // flag of that category.
        var left = Enumerable.Range(
            SpeedFogIds.HalloweenJumpscareLeftFlagBase, SpeedFogIds.HalloweenJumpscareLeftFlagCount);
        var entered = Enumerable.Range(
            SpeedFogIds.HalloweenJumpscareEnteredFlagBase, SpeedFogIds.HalloweenJumpscareEnteredFlagCount);
        var layer = Enumerable.Range(
            SpeedFogIds.HalloweenJumpscareLayerFlagBase, SpeedFogIds.HalloweenJumpscareLayerFlagCount);
        var all = left.Concat(entered).Concat(layer).Append(1050290000).Append(SpeedFogIds.BannerShownFlag).ToList();

        Assert.Equal(all.Count, all.Distinct().Count());
        Assert.All(all, f => Assert.InRange(f, 1050290000, 1050290099));
        // One left flag per possible chosen layer.
        Assert.Equal(SpeedFogIds.HalloweenJumpscareLayerFlagCount, SpeedFogIds.HalloweenJumpscareLeftFlagCount);
    }

    [Fact]
    public void MsbEntityBands_AreDisjointAndOrdered()
    {
        // Three consecutive MSB entity id bands, each owned by a different
        // injector: FogMod itself, DeathMarkerInjector's bloodstains, and
        // GateDecorInjector's Halloween decorations. Each base must be
        // strictly below the next so none of the three ever hands out an id
        // another one already claims.
        Assert.True(
            SpeedFogIds.FogModEntityMin < SpeedFogIds.DeathMarkerEntityBase,
            $"FogModEntityMin ({SpeedFogIds.FogModEntityMin}) must be below " +
            $"DeathMarkerEntityBase ({SpeedFogIds.DeathMarkerEntityBase})");
        Assert.True(
            SpeedFogIds.DeathMarkerEntityBase < SpeedFogIds.HalloweenDecorEntityBase,
            $"DeathMarkerEntityBase ({SpeedFogIds.DeathMarkerEntityBase}) must be below " +
            $"HalloweenDecorEntityBase ({SpeedFogIds.HalloweenDecorEntityBase})");
        // The vanilla-part filters (SpeedFogIds.IsModManagedEntity) only
        // exclude the managed band: a base outside it would let SpeedFog's
        // own parts pass as vanilla clone sources or ground evidence.
        Assert.True(SpeedFogIds.IsModManagedEntity(SpeedFogIds.DeathMarkerEntityBase));
        Assert.True(SpeedFogIds.IsModManagedEntity(SpeedFogIds.HalloweenDecorEntityBase));
        Assert.True(
            SpeedFogIds.HalloweenDecorEntityBase < SpeedFogIds.HalloweenJumpscareEntityBase,
            $"HalloweenDecorEntityBase ({SpeedFogIds.HalloweenDecorEntityBase}) must be below " +
            $"HalloweenJumpscareEntityBase ({SpeedFogIds.HalloweenJumpscareEntityBase})");
        // The whole jumpscare block (one id per event slot) stays managed.
        Assert.True(SpeedFogIds.IsModManagedEntity(SpeedFogIds.HalloweenJumpscareEntityBase));
        Assert.True(SpeedFogIds.IsModManagedEntity(
            SpeedFogIds.HalloweenJumpscareEntityBase + (uint)SpeedFogIds.HalloweenJumpscareEvents.Capacity - 1));
    }

    [Theory]
    [InlineData(0u, false)]          // unset
    [InlineData(30040800u, false)]   // dungeon map (8 digits)
    [InlineData(755889999u, false)]  // just below the band
    [InlineData(755890000u, true)]   // FogModEntityMin, inclusive
    [InlineData(755999999u, true)]   // last managed id
    [InlineData(756000000u, false)]  // ModEntityMaxExclusive, exclusive
    [InlineData(1043300200u, false)] // m60 open-world tile (10 digits)
    [InlineData(2052430800u, false)] // m61 open-world tile (10 digits)
    public void IsModManagedEntity_CoversOnlyTheManagedBand(uint entityId, bool managed)
    {
        Assert.Equal(managed, SpeedFogIds.IsModManagedEntity(entityId));
    }

    [Fact]
    public void BehaviorRowId_MatchesTheGamesCompositeKey()
    {
        // Vanilla c5280: variation 52800, judge 100 is row 252800100.
        Assert.Equal(252800100, SpeedFogIds.BehaviorRowId(52800, 100));
        // The boss's beam row lands in its own 275589xxx band.
        Assert.Equal(275589150, SpeedFogIds.BehaviorRowId(
            SpeedFogIds.UntouchableBossBehaviorVariation, SpeedFogIds.UntouchableBeamJudge));
    }

    [Fact]
    public void NpcParamRows_DoNotCollide()
    {
        // All NpcParam rows (one namespace), written into the same
        // regulation when the boss, the greeters and the ambushers coexist.
        var rows = new[]
        {
            SpeedFogIds.UntouchableBossNpcRow,
            SpeedFogIds.DecorativeAmbusherNpcRow,
            SpeedFogIds.HostileGreeterNpcRow,
            SpeedFogIds.HalloweenJumpscareNpcRow,
        };
        Assert.Equal(rows.Length, rows.Distinct().Count());
    }

    [Fact]
    public void NpcThinkParamRows_DoNotCollide()
    {
        // Both are NpcThinkParam rows (one namespace): the greeters and the
        // boss must not share an id.
        Assert.NotEqual(SpeedFogIds.HostileGreeterThinkRow, SpeedFogIds.UntouchableBossThinkRow);
    }

    [Fact]
    public void SpEffectParamRows_DoNotCollide()
    {
        // All SpEffectParam rows (one namespace), written into the same
        // regulation when the boss and the Halloween ambushers coexist.
        var rows = new[]
        {
            SpeedFogIds.UntouchableBossSpEffectRow,
            SpeedFogIds.DecorativeAmbusherSpEffectRow,
            SpeedFogIds.UntouchableBrokenSpEffectRow,
            SpeedFogIds.UntouchableNearWarpMarkerSpEffect,
        };
        Assert.Equal(rows.Length, rows.Distinct().Count());
    }

    [Fact]
    public void HunterRows_FitTheirReservedRange()
    {
        Assert.True(SpeedFogIds.RaceItemNpcParamIdMin >= SpeedFogIds.RaceItemParamIdMin);
        Assert.True(SpeedFogIds.RaceItemNpcParamIdMax <= SpeedFogIds.RaceItemParamIdMax);
        Assert.True(SpeedFogIds.RaceItemNpcParamIdMin + SpeedFogIds.RaceItemHunterTierCount - 1
            <= SpeedFogIds.RaceItemNpcParamIdMax);
        // Clear of the vanilla ids the enemy randomizer walks upward from.
        Assert.True(SpeedFogIds.RaceItemNpcParamIdMin > 1300000);
    }
}
