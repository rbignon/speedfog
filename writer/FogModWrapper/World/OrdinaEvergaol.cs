using FogMod;
using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.World;

/// <summary>Preserves the local four-flame puzzle and keeps its perimeter around the town.</summary>
internal static class OrdinaEvergaol
{
    public const string Zone = "ordina";
    public const string Map = "m60_48_57_00";
    private const string WallMap = "m60_12_14_02";
    private const string WallName = "m60_48_57_00-AEG110_009_2000";
    private const uint EvergaolAssetGroup = 1048576300;
    private const uint WallEntity = 1048571390;

    public static void PreserveVanillaEvents(EventConfig config)
    {
        // ForceUnlinked disables the constructors for these warp templates
        // when they have no randomized destination. Both warps are local to Ordina.
        config.Events.RemoveAll(spec => spec.Map == Map && spec.ID is 1048572300 or 1048572350);

        // FogRando's ordinagate customization sets the required flag to the
        // four-flame completion flag for this gate. Vanilla passes zero.
        // Keep the template so FogRando still redirects the warp.
        var sendingGate = config.Events.Find(spec => spec is { Map: "common_func", ID: 90005605 });
        var ordinaTemplate = sendingGate?.Template?.Find(template => template.Custom == "ordinagate");
        if (ordinaTemplate != null)
            ordinaTemplate.Custom = null;
    }

    public static void PatchPerimeter(string modDir, string? mergeDir, string vanillaDir, Events events)
    {
        var msbFile = $"{WallMap}.msb.dcx";
        var output = MsbHelper.FindMsbPath(modDir, msbFile);
        var source = output
            ?? (mergeDir == null ? null : MsbHelper.FindMsbPath(mergeDir, msbFile))
            ?? Path.Combine(vanillaDir, msbFile);
        var msb = MSBE.Read(source);
        var wall = msb.Parts.Assets.Single(a => a.Name == WallName);
        if (msb.Parts.GetEntries().Any(p => p != wall && p.EntityID == WallEntity))
            throw new InvalidDataException($"Ordina perimeter entity {WallEntity} already exists in {WallMap}");

        // Vanilla toggles this group when entering and leaving the evergaol.
        // Keep the statues on that group's normal schedule.
        wall.EntityID = WallEntity;
        var groups = wall.EntityGroupIDs;
        for (int i = 0; i < groups.Length; i++)
            if (groups[i] == EvergaolAssetGroup)
                groups[i] = 0;

        var eventPath = Path.Combine(modDir, "event", $"{Map}.emevd.dcx");
        var emevd = EMEVD.Read(eventPath);
        var constructor = emevd.Events.Single(e => e.ID == 0);
        var enable = events.ParseAdd($"ChangeAssetEnableState({WallEntity}, Enabled)");
        if (!constructor.Instructions.Any(i => i.Bank == enable.Bank && i.ID == enable.ID
                && i.ArgData.AsSpan().SequenceEqual(enable.ArgData)))
            constructor.Instructions.Add(enable);

        output ??= MsbHelper.FindOrCreateMsbDir(modDir, msbFile);
        Directory.CreateDirectory(Path.GetDirectoryName(output)!);
        msb.Write(output, DCX.Type.DCX_DFLT_11000_44_9);
        emevd.Write(eventPath);
        Console.WriteLine("Ordina: enabled the evergaol perimeter in both town states");
    }
}
