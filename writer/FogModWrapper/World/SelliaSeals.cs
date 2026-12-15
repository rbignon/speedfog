namespace FogModWrapper.World;

internal static class SelliaSeals
{
    public const string Zone = "caelid_sellia";
    private const string WestMap = "m60_49_39_00";
    private const int NoxBrazierFlag = 1049390201;

    public static void OpenNoxSeal(string modDir, string vanillaDir, string? mergeDir)
    {
        VanillaMapPinner.Pin(modDir, vanillaDir, [WestMap], mergeDir);
        if (!File.Exists(Path.Combine(modDir, "event", $"{WestMap}.emevd.dcx")))
            throw new InvalidDataException($"Sellia: cannot open the Nox seal without the events for {WestMap}");

        // Event 1049392301 uses this brazier flag to open seal 1049391651.
        StartupFlagInjector.Inject(modDir, [(WestMap, NoxBrazierFlag, true)]);
    }
}
