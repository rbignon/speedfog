using FogMod;
using FogModWrapper.World;
using SoulsFormats;
using SoulsIds;
using Xunit;

namespace FogModWrapper.Tests.World;

/// <summary>
/// PatchCompletion builds its instructions through FogMod's Events.ParseAdd,
/// so that test needs a real SoulsIds.Events instance backed by the
/// gitignored data/er-common.emedf.json; it skips (early return) when it is
/// absent, like RaceItemsEmevdInjectorTests.
/// </summary>
public class OrdinaEvergaolTests
{
    private static string? FindDataDir()
    {
        var envDir = Environment.GetEnvironmentVariable("DATA_DIR");
        if (!string.IsNullOrEmpty(envDir) && File.Exists(Path.Combine(envDir, "er-common.emedf.json")))
            return envDir;

        var baseDir = AppDomain.CurrentDomain.BaseDirectory;
        var candidate = Path.GetFullPath(Path.Combine(baseDir, "../../../../..", "data"));
        if (File.Exists(Path.Combine(candidate, "er-common.emedf.json")))
            return candidate;

        return null;
    }

    [Fact]
    public void PatchCompletion_ReplacesOnlyTheFourChecksWithAThresholdOfTwo()
    {
        var dataDir = FindDataDir();
        if (dataDir == null)
            return;

        var events = new Events(Path.Combine(dataDir, "er-common.emedf.json"), darkScriptMode: true, paramAwareMode: true);
        var emevd = new EMEVD();
        var completion = new EMEVD.Event(1048572350);
        emevd.Events.Add(completion);
        var ownWorld = events.ParseAdd("IfPlayerIsInWorldType(AND_01, WorldType.OwnWorld)");
        var wait = events.ParseAdd("IfConditionGroup(MAIN, PASS, AND_01)");
        var solved = events.ParseAdd("SetEventFlag(TargetEventFlagType.EventFlag, 1048570350, ON)");
        completion.Instructions.Add(ownWorld);
        for (int flag = 1048570370; flag <= 1048570373; flag++)
            completion.Instructions.Add(events.ParseAdd($"IfEventFlag(AND_01, ON, TargetEventFlagType.EventFlag, {flag})"));
        completion.Instructions.AddRange([wait, solved]);

        OrdinaEvergaol.PatchCompletion(emevd, events);
        OrdinaEvergaol.PatchCompletion(emevd, events);

        Assert.Collection(completion.Instructions,
            i => Assert.Same(ownWorld, i),
            i =>
            {
                Assert.Equal(3, i.Bank);
                Assert.Equal(10, i.ID);
                Assert.Equal(new byte[] { 1, 0, 0, 0 }, i.ArgData[..4]);
                Assert.Equal(1048570370, BitConverter.ToInt32(i.ArgData, 4));
                Assert.Equal(1048570373, BitConverter.ToInt32(i.ArgData, 8));
                Assert.Equal(4, i.ArgData[12]); // GreaterOrEqual
                Assert.Equal(2, BitConverter.ToInt32(i.ArgData, 16));
            },
            i => Assert.Same(wait, i),
            i => Assert.Same(solved, i));
    }

    [Fact]
    public void PreserveVanillaEvents_KeepsTheSendingGateWarpTemplateWithoutTheFlameLock()
    {
        var warp = new EventConfig.EventTemplate
        {
            WarpID = "X8_4 15002600 12052020",
            ExtraNameID = "X0_4",
            Custom = "ordinagate",
            Instance = true,
        };
        var sendingGate = new EventConfig.EventSpec
        {
            ID = 90005605,
            Map = "common_func",
            Template = [warp],
        };
        var config = new EventConfig
        {
            Events =
            [
                new() { ID = 1048572300, Map = OrdinaEvergaol.Map },
                new() { ID = 1048572350, Map = OrdinaEvergaol.Map },
                sendingGate,
            ],
        };

        OrdinaEvergaol.PreserveVanillaEvents(config);

        Assert.Same(sendingGate, Assert.Single(config.Events));
        Assert.Null(warp.Custom);
        Assert.Equal("X8_4 15002600 12052020", warp.WarpID);
        Assert.Equal("X0_4", warp.ExtraNameID);
        Assert.True(warp.Instance);
    }
}
