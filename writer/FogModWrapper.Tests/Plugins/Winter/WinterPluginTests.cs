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
}
