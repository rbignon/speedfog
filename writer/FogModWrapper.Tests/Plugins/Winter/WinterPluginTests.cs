using System.Text.Json;
using FogModWrapper.Models;
using FogModWrapper.Pipeline;
using FogModWrapper.Plugins.Winter;
using Xunit;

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
}
