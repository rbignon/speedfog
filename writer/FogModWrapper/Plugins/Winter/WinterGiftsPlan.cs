namespace FogModWrapper.Plugins.Winter;

/// <summary>One gift handed over when the player arrives in an entrance
/// region: the region, the saved flag that signals the arrival, the gift.
/// <see cref="DeliveredFlag"/>, the saved flag raised once the gift was
/// given, has the arrival flag's index in its own range.</summary>
public sealed record GiftArrival(int Region, int ArrivalFlag, WinterGift Gift)
{
    public int DeliveredFlag =>
        SpeedFogIds.WinterGiftDeliveredFlagBase + (ArrivalFlag - SpeedFogIds.WinterGiftArrivalFlagBase);
}

/// <summary>
/// The arrival plan of [plugin.winter] gifts: one arrival per entrance
/// region that holds a connection flag, each with the gift graph.json
/// <c>winter_gifts</c> drew for the connection(s) entering it.
/// </summary>
public static class WinterGiftsPlan
{
    private const string Prefix = "winter:";

    /// <summary>
    /// Only the flags that are keys of <paramref name="eventMap"/> (the
    /// connection flags) count: other plugins append their own flags to
    /// RegionToFlags before this runs. A connection whose entrance has an
    /// alternate side sits in two regions, and each gets its own arrival with
    /// the same gift. Regions are ordered by their smallest connection flag,
    /// ties by region id; region i gets <c>WinterGiftArrivalFlagBase + i</c>.
    /// </summary>
    public static IReadOnlyList<GiftArrival> Build(
        IReadOnlyDictionary<int, List<int>> regionToFlags,
        IReadOnlyDictionary<string, string> eventMap,
        IReadOnlyDictionary<string, string>? giftsByFlag,
        WinterGiftsCatalog catalog)
    {
        var regions = regionToFlags
            .Select(kv => (Region: kv.Key, Flags: kv.Value.Where(f => eventMap.ContainsKey(f.ToString())).ToList()))
            .Where(r => r.Flags.Count > 0)
            .OrderBy(r => r.Flags.Min())
            .ThenBy(r => r.Region)
            .ToList();

        if (regions.Count == 0)
            return new List<GiftArrival>();
        if (giftsByFlag == null)
            throw new InvalidDataException($"{Prefix} gifts enabled but graph.json has no winter_gifts block");
        if (regions.Count > SpeedFogIds.WinterGiftArrivalFlagCount)
            throw new InvalidDataException(
                $"{Prefix} {regions.Count} entrance regions, at most {SpeedFogIds.WinterGiftArrivalFlagCount} arrival flags");

        var plan = new List<GiftArrival>();
        foreach (var (region, flags) in regions)
        {
            string? key = null;
            foreach (int flag in flags.OrderBy(f => f))
            {
                if (!giftsByFlag.TryGetValue(flag.ToString(), out var flagKey))
                    throw new InvalidDataException(
                        $"{Prefix} connection flag {flag} has no gift in graph.json winter_gifts");
                if (key != null && key != flagKey)
                    throw new InvalidDataException(
                        $"{Prefix} entrance region {region} carries gifts '{key}' and '{flagKey}'");
                key = flagKey;
            }
            plan.Add(new GiftArrival(region, SpeedFogIds.WinterGiftArrivalFlagBase + plan.Count, catalog.ByKey(key!)));
        }
        return plan;
    }

    /// <summary>Appends each arrival flag to its region's flag list.</summary>
    public static void AddArrivalFlags(Dictionary<int, List<int>> regionToFlags, IReadOnlyList<GiftArrival> plan)
    {
        foreach (var arrival in plan)
            regionToFlags[arrival.Region].Add(arrival.ArrivalFlag);
    }
}
