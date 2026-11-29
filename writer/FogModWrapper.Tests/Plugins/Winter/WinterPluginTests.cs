using System.Text.Json;
using FogModWrapper.Models;
using FogModWrapper.Common;
using FogModWrapper.Pipeline;
using FogModWrapper.Plugins.Winter;
using SoulsFormats;
using Xunit;
using static FogModWrapper.Tests.ParamTestHelper;

namespace FogModWrapper.Tests.Plugins.Winter;

public class WinterPluginTests
{
    [Fact]
    public void OnCommonEmevd_without_AfterFogModWrite_fails_loudly()
    {
        var plugin = new WinterPlugin(new PluginConfig
        {
            Enabled = true,
            Extra = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>("""{"gifts": true}""")!,
        });

        var ex = Assert.Throws<InvalidOperationException>(() => plugin.OnCommonEmevd(new Context(new Config())));
        Assert.Contains("AfterFogModWrite did not run", ex.Message);
    }

    private static WinterPlugin Plugin(string json) => new(new PluginConfig
    {
        Enabled = true,
        Extra = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(json)!,
    });

    [Fact]
    public void OnModDirLate_with_gifts_fails_when_the_regulation_rows_were_not_written()
    {
        var plugin = Plugin("""{"gifts": true}""");

        var ex = Assert.Throws<InvalidOperationException>(() => plugin.OnModDirLate(new Context(new Config())));
        Assert.Contains("gifts need regulation.bin", ex.Message);
    }

    [Fact]
    public void OnModDirLate_without_gifts_does_nothing()
    {
        Plugin("{}").OnModDirLate(new Context(new Config()));
    }

    [Fact]
    public void OnRegulation_without_gifts_still_repoints_the_theme_icons()
    {
        // The text theme renames Golden Seed and Sacred Tear whatever gifts says:
        // their icons follow it.
        var goods = BuildParamFromDef("EquipParamGoods", templateId: 10010);
        AddRowFromTemplate(goods, 10020);
        var bnd = new BND4();
        bnd.Files.Add(ParamFile("EquipParamGoods", goods));
        var reg = new RegulationEditor(bnd, DefsDir());

        Plugin("{}").OnRegulation(new Context(new Config()), reg);

        var edited = reg.GetParam("EquipParamGoods")!;
        Assert.Equal((ushort)SpeedFogIds.WinterGoldenSeedIcon, (ushort)edited[10010]!["iconId"].Value);
        Assert.Equal((ushort)SpeedFogIds.WinterSacredTearIcon, (ushort)edited[10020]!["iconId"].Value);
    }
}
