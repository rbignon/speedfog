using FogModWrapper.Plugins.Winter;
using SoulsFormats;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Winter;

public class WinterGiftsTextInjectorTests : IDisposable
{
    private readonly string _root = Path.Combine(Path.GetTempPath(), "speedfog-wintergifts-" + Guid.NewGuid().ToString("N"));

    public void Dispose()
    {
        if (Directory.Exists(_root))
            Directory.Delete(_root, true);
    }

    private static BinderFile FmgFile(int id, string name, params (int Id, string Text)[] entries)
    {
        var fmg = new FMG();
        foreach (var (eid, text) in entries)
            fmg.Entries.Add(new FMG.Entry(eid, text));
        return new BinderFile(Binder.FileFlags.Flag1, id, name, fmg.Write());
    }

    private static void WriteBnd(string gameDir, string lang, string bndName, params string[] fmgNames)
    {
        var bnd = new BND4();
        int id = 0;
        foreach (var name in fmgNames)
            bnd.Files.Add(FmgFile(id++, $"N:\\GR\\data\\Msg\\{name}", (1, "vanilla")));
        var dir = Path.Combine(gameDir, "msg", lang);
        Directory.CreateDirectory(dir);
        bnd.Write(Path.Combine(dir, bndName));
    }

    private static void WriteVanilla(string gameDir, string lang)
    {
        WriteBnd(gameDir, lang, WinterGiftsTextInjector.ItemBnd,
            "GoodsName.fmg", "GoodsName_dlc01.fmg", "GoodsInfo.fmg", "GoodsCaption.fmg");
        WriteBnd(gameDir, lang, WinterGiftsTextInjector.MenuBnd,
            WinterGiftsTextInjector.RevealFmg, "EventTextForMap_dlc01.fmg");
    }

    private static WinterGiftsCatalog Catalog()
    {
        var goods = new WinterGiftGoodsTexts("Gift", "A wrapped gift.", "Open it.", "Cadeau", null, "Ouvrez-le.");
        var gifts = new[]
        {
            new WinterGift(0, "a", "A", null, "bonus", 10, new GiftDuration(GiftDurationKind.Instant, 0),
                "You feel better", "Vous allez mieux", null, null),
            new WinterGift(1, "b", "B", null, "malus", 10, new GiftDuration(GiftDurationKind.Instant, 0),
                "You feel worse", null, null, null),
        };
        return new WinterGiftsCatalog(60415, "winter_icon_gift.png", goods, gifts);
    }

    private static FMG ReadFmg(string path, string fileName)
    {
        var bnd = BND4.Read(path);
        return FMG.Read(bnd.Files.Single(f => Path.GetFileName(f.Name.Replace('\\', '/')) == fileName).Bytes);
    }

    private (string Game, string Mod) Setup()
    {
        var game = Path.Combine(_root, "game");
        WriteVanilla(game, "engus");
        WriteVanilla(game, "frafr");
        return (game, Path.Combine(_root, "mod"));
    }

    [Fact]
    public void Apply_writes_name_info_and_caption_of_the_one_goods_in_both_languages()
    {
        var (game, mod) = Setup();
        var catalog = Catalog();

        WinterGiftsTextInjector.Apply(mod, game, catalog);

        var expected = new Dictionary<string, (string Name, string Info, string Caption)>
        {
            ["engus"] = ("Gift", "A wrapped gift.", "Open it."),
            ["frafr"] = ("Cadeau", "A wrapped gift.", "Ouvrez-le."),
        };
        foreach (var (lang, texts) in expected)
        {
            var path = Path.Combine(mod, "msg", lang, WinterGiftsTextInjector.ItemBnd);
            var names = ReadFmg(path, "GoodsName.fmg").Entries.Where(e => e.ID >= 1450900 && e.ID < 1451000).ToList();
            Assert.Equal(1450900, Assert.Single(names).ID);
            Assert.Equal(texts.Name, names[0].Text);
            Assert.Equal(texts.Info, ReadFmg(path, "GoodsInfo.fmg").Entries.Single(e => e.ID == 1450900).Text);
            Assert.Equal(texts.Caption, ReadFmg(path, "GoodsCaption.fmg").Entries.Single(e => e.ID == 1450900).Text);
            Assert.DoesNotContain(ReadFmg(path, "GoodsName_dlc01.fmg").Entries, e => e.ID == 1450900);
        }
    }

    [Fact]
    public void Apply_writes_one_reveal_message_per_gift()
    {
        var (game, mod) = Setup();
        var catalog = Catalog();

        WinterGiftsTextInjector.Apply(mod, game, catalog);

        var en = ReadFmg(Path.Combine(mod, "msg", "engus", WinterGiftsTextInjector.MenuBnd), WinterGiftsTextInjector.RevealFmg);
        var fr = ReadFmg(Path.Combine(mod, "msg", "frafr", WinterGiftsTextInjector.MenuBnd), WinterGiftsTextInjector.RevealFmg);
        Assert.Equal(1450901, catalog.Gifts[1].RevealTextId);
        Assert.Equal("You feel better", en.Entries.Single(e => e.ID == catalog.Gifts[0].RevealTextId).Text);
        Assert.Equal("You feel worse", en.Entries.Single(e => e.ID == catalog.Gifts[1].RevealTextId).Text);
        Assert.Equal("Vous allez mieux", fr.Entries.Single(e => e.ID == catalog.Gifts[0].RevealTextId).Text);
        Assert.Equal("You feel worse", fr.Entries.Single(e => e.ID == catalog.Gifts[1].RevealTextId).Text);
        Assert.Equal(3, en.Entries.Count);
    }

    [Fact]
    public void Apply_throws_without_a_game_msg_dir()
    {
        var mod = Path.Combine(_root, "mod");

        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsTextInjector.Apply(mod, Path.Combine(_root, "nogame"), Catalog()));

        Assert.StartsWith("winter:", ex.Message);
        Assert.False(Directory.Exists(mod));
    }

    [Fact]
    public void Apply_throws_when_a_bnd_lacks_its_fmg()
    {
        var game = Path.Combine(_root, "game");
        WriteVanilla(game, "engus");
        // frafr's menu bnd has no EventTextForMap.fmg (only the dlc01 one).
        WriteBnd(game, "frafr", WinterGiftsTextInjector.ItemBnd,
            "GoodsName.fmg", "GoodsInfo.fmg", "GoodsCaption.fmg");
        WriteBnd(game, "frafr", WinterGiftsTextInjector.MenuBnd, "EventTextForMap_dlc01.fmg");

        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsTextInjector.Apply(Path.Combine(_root, "mod"), game, Catalog()));

        Assert.StartsWith("winter:", ex.Message);
        Assert.Contains(WinterGiftsTextInjector.RevealFmg, ex.Message);
        Assert.Contains("frafr", ex.Message);
    }

    [Fact]
    public void Apply_throws_when_a_language_lacks_a_bnd()
    {
        var game = Path.Combine(_root, "game");
        WriteVanilla(game, "engus");
        WriteBnd(game, "frafr", WinterGiftsTextInjector.ItemBnd,
            "GoodsName.fmg", "GoodsInfo.fmg", "GoodsCaption.fmg");

        var ex = Assert.Throws<InvalidDataException>(
            () => WinterGiftsTextInjector.Apply(Path.Combine(_root, "mod"), game, Catalog()));

        Assert.StartsWith("winter:", ex.Message);
        Assert.Contains(WinterGiftsTextInjector.MenuBnd, ex.Message);
    }
}
