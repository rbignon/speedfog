namespace FogModWrapper.World;

internal static class SelliaSeals
{
    public const string Zone = "caelid_sellia";
    private const string WestMap = "m60_49_39_00";
    private const string EastMap = "m60_50_39_00";

    public static void Open(string modDir, string vanillaDir, string? mergeDir)
    {
        string[] maps = [WestMap, EastMap];
        // A waygate used only for arrival may leave its tile without an
        // EMEVD override. Ship both constructors before setting the flags.
        VanillaMapPinner.Pin(modDir, vanillaDir, maps, mergeDir);
        foreach (var map in maps)
        {
            if (!File.Exists(Path.Combine(modDir, "event", $"{map}.emevd.dcx")))
                throw new InvalidDataException($"Sellia: cannot open seals without the events for {map}");
        }

        StartupFlagInjector.Inject(modDir,
        [
            (WestMap, 1049390200, true),
            (WestMap, 1049390201, true),
            // The western brazier also sets 1050390200 for its eastern seals.
            (EastMap, 1050390200, true),
            (EastMap, 1050390201, true),
        ]);
    }
}
