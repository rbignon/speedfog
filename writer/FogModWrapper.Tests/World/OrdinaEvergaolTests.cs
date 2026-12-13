using FogMod;
using FogModWrapper.World;
using Xunit;

namespace FogModWrapper.Tests.World;

public class OrdinaEvergaolTests
{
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
