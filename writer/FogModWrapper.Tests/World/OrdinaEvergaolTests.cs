using FogMod;
using FogModWrapper.World;
using SoulsFormats;
using SoulsIds;
using Xunit;

namespace FogModWrapper.Tests.World;

public class OrdinaEvergaolTests
{
    [Fact]
    public void PatchCompletion_ReplacesOnlyTheFourChecksWithAThresholdOfTwo()
    {
        var emedf = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "../../../../..", "data", "er-common.emedf.json"));
        if (!File.Exists(emedf))
            return;

        var events = new Events(emedf, darkScriptMode: true, paramAwareMode: true);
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
