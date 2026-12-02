using FogModWrapper.Common;
using FogModWrapper.Models;
using FogModWrapper.Plugins.Relay;
using SoulsFormats;
using Xunit;

namespace FogModWrapper.Tests.Plugins.Relay;

public class RelayMusicScannerTests
{
    private const int Base = SpeedFogIds.RelayMusicFlagBase;

    private static EMEVD.Instruction Init(int eventId, params int[] args) =>
        EmevdHelper.InitializeCommonEvent(eventId, args);

    private static EMEVD File(int eventHolder, params EMEVD.Instruction[] instructions)
    {
        var emevd = new EMEVD();
        var evt = new EMEVD.Event(eventHolder);
        evt.Instructions.AddRange(instructions);
        emevd.Events.Add(evt);
        return emevd;
    }

    private static EMEVD File0(params EMEVD.Instruction[] instructions) => File(0, instructions);

    private static EMEVD.Instruction Std(int key, int id, int heat1 = 0) =>
        Init(9005822, key, id, key + 2005, key + 2006, 0, heat1, 1, 1);

    private static RelayMusicScanner ScannerOf(params (int Key, int Id, int Heat1)[] instances)
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File0(instances.Select(i => Std(i.Key, i.Id, i.Heat1)).ToArray()));
        return scanner;
    }

    private static EMEVD.Instruction Bgm(int state) =>
        new(2010, 10, BitConverter.GetBytes(0).Concat(BitConverter.GetBytes(state)).ToArray());

    private static EMEVD.Instruction IfFlag(int flag) =>
        new(3, 0, new byte[] { 0, 1, 0, 0 }.Concat(BitConverter.GetBytes(flag)).ToArray());

    private static EMEVD MidraFile(
        int[] states, int waitFlag = 28002823, int musicId = 505000, int heat1 = 28002802)
    {
        var emevd = File0(EmevdHelper.InitializeEvent(
            28002830, 28000800, musicId, 28002805, 28002806, 28002801, heat1, 1, 0));
        var evt = new EMEVD.Event(28002830);
        foreach (var s in states)
            evt.Instructions.Add(Bgm(s));
        evt.Instructions.Add(IfFlag(waitFlag));
        emevd.Events.Add(evt);
        return emevd;
    }

    private static RelayMusicScanner WithMidra()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(MidraFile(new[] { 1, 2 }));
        return scanner;
    }

    [Fact]
    public void Scan_ReadsTheKeyTheIdAndTheHeatUpFlags()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File0(
            Init(9005822, 10000800, 475000, 10002805, 10002806, 0, 10002802, 1, 1),
            Init(9005824, 2050480800, 523000, 2050482805, 2050482806, 0, 2050482802, 2050482803, 0, 0),
            Init(9005822, 34130800, 356000, 34132805, 34132806, 0, 0, 0, 0)));

        Assert.Equal(475000, scanner.Instances[10000800].MusicId);
        Assert.Equal(new[] { 10002802 }, scanner.Instances[10000800].HeatUpFlags);
        Assert.Equal(523000, scanner.Instances[2050480800].MusicId);
        Assert.Equal(new[] { 2050482802, 2050482803 }, scanner.Instances[2050480800].HeatUpFlags);
        Assert.Equal(356000, scanner.Instances[34130800].MusicId);
        Assert.Empty(scanner.Instances[34130800].HeatUpFlags);
    }

    [Fact]
    public void Scan_TheLastInstanceOfAKeyWins()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File0(
            Init(9005822, 34130800, 930000, 34132805, 34132806, 0, 34132802, 0, 0),
            Init(9005822, 34130800, 356000, 34132805, 34132806, 0, 0, 0, 0)));

        Assert.Equal(356000, scanner.Instances[34130800].MusicId);
        Assert.Empty(scanner.Instances[34130800].HeatUpFlags);
        Assert.Empty(scanner.Disagreements);
    }

    [Fact]
    public void Scan_ASecondHeatUpFlagWithoutAFirstIsDropped()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File0(
            Init(9005824, 2050480800, 523000, 2050482805, 2050482806, 0, 0, 2050482803, 0, 0)));

        Assert.Equal(523000, scanner.Instances[2050480800].MusicId);
        Assert.Empty(scanner.Instances[2050480800].HeatUpFlags);
    }

    [Fact]
    public void Scan_IgnoresANullIdAndEveryOtherEvent()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File0(
            Init(9005822, 34130800, 0, 34132805, 34132806, 0, 0, 0),
            Init(90005885, 1033420800, 921100, 1033422805, 1033422806, 0, 0, 0)));

        Assert.Empty(scanner.Instances);
    }

    [Fact]
    public void Scan_ReadsAnInstanceStartedOutsideEventZero()
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(File(50, Init(9005822, 10000800, 475000, 10002805, 10002806, 0, 0, 0, 0)));

        Assert.Equal(475000, scanner.Instances[10000800].MusicId);
    }

    [Fact]
    public void Scan_TwoFilesThatDisagreeOnAKeyAreNamed()
    {
        var same = ScannerOf((1044360800, 920900, 0));
        same.Scan(File0(Std(1044360800, 920900)));
        Assert.Empty(same.Disagreements);

        var differ = ScannerOf((1044360800, 920900, 0));
        differ.Scan(File0(Std(1044360800, 921100)));
        Assert.Equal(new[] { 1044360800 }, differ.Disagreements);
        Assert.Equal(921100, differ.Instances[1044360800].MusicId);

        var lines = new List<string>();
        differ.Build(new[] { 1044360800 }, lines.Add);
        Assert.Single(lines);
        Assert.Contains("1044360800", lines[0]);
    }

    [Fact]
    public void Build_NumbersThemesByAscendingIdAndBossesOfOneThemeShareAFlag()
    {
        var scanner = ScannerOf((30150800, 930000, 0), (30140800, 930000, 0), (10000800, 475000, 0));
        var music = scanner.Build(new[] { 30150800, 30140800, 10000800 }, _ => { });

        Assert.Equal(2, music.Themes.Count);
        Assert.Equal(new MusicTheme(475000, Base, false, false, false), music.Themes[0]);
        Assert.Equal(new MusicTheme(930000, Base + 1, false, false, false), music.Themes[1]);
        Assert.Equal(Base + 1, music.Bosses[30150800].Flag);
        Assert.Equal(Base + 1, music.Bosses[30140800].Flag);
        Assert.Equal(Base, music.Bosses[10000800].Flag);
    }

    [Fact]
    public void Build_ReadsMaleniaThroughHerOwnKey()
    {
        var scanner = ScannerOf((15002800, 212000, 15002802));
        var music = scanner.Build(new[] { 15000800 }, _ => { });

        Assert.Equal(Base, music.Bosses[15000800].Flag);
        Assert.Equal(new[] { 15002802 }, music.Bosses[15000800].HeatUpFlags);
        Assert.True(music.Themes[0].Heat1);
        Assert.False(music.Themes[0].Heat2);
    }

    [Fact]
    public void Build_MaleniaWithoutHerInstanceFailsTheBuild()
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => ScannerOf((10000800, 475000, 0)).Build(new[] { 15000800 }, _ => { }));
        Assert.Contains("15002800", ex.Message);
    }

    [Fact]
    public void Build_MidraIsHeatOnlyWithBothHeatUpFlags()
    {
        var music = WithMidra().Build(new[] { 28000800 }, _ => { });

        Assert.Equal(new MusicTheme(505000, Base, true, true, true), music.Themes[0]);
        Assert.Equal(new[] { 28002802, 28002823 }, music.Bosses[28000800].HeatUpFlags);
    }

    [Fact]
    public void Build_MidraWithoutItsProofFailsTheBuild()
    {
        var ex = Assert.Throws<InvalidDataException>(
            () => new RelayMusicScanner().Build(new[] { 28000800 }, _ => { }));
        Assert.Contains("28000800", ex.Message);
    }

    [Theory]
    [InlineData(new[] { 1, 2, 0 }, 28002823, 505000)]   // a state 0 appears
    [InlineData(new[] { 1 }, 28002823, 505000)]          // no state 2
    [InlineData(new[] { 1, 2 }, 28002824, 505000)]       // not waiting on the third movement
    [InlineData(new[] { 1, 2 }, 28002823, 505001)]       // started with another music id
    [InlineData(new[] { 1, 2 }, 28002823, 505000, 28002803)] // another first heat-up flag
    public void Scan_MidraIsNotProvenWhenTheEventChanged(
        int[] states, int waitFlag, int musicId, int heat1 = 28002802)
    {
        var scanner = new RelayMusicScanner();
        scanner.Scan(MidraFile(states, waitFlag, musicId, heat1));
        Assert.False(scanner.MidraProven);
    }

    [Fact]
    public void Build_MidraOutOfTheGraphNeedsNoProof()
    {
        var music = ScannerOf((10000800, 475000, 0)).Build(new[] { 10000800 }, _ => { });
        Assert.Single(music.Bosses);
    }

    [Fact]
    public void Build_ABossWithNoMusicIsReportedAndLeftOut()
    {
        var lines = new List<string>();
        var music = ScannerOf((10000800, 475000, 0)).Build(new[] { 10000800, 99999800 }, lines.Add);

        Assert.Equal(new[] { 10000800 }, music.Bosses.Keys);
        Assert.Single(lines);
        Assert.Contains("99999800", lines[0]);
    }

    [Fact]
    public void Build_FailsPastTheFlagCapacity()
    {
        var scanner = ScannerOf(Enumerable.Range(0, 201).Select(i => (10000800 + i * 1000, 100000 + i, 0)).ToArray());
        var flags = Enumerable.Range(0, 201).Select(i => 10000800 + i * 1000).ToList();

        var ex = Assert.Throws<InvalidDataException>(() => scanner.Build(flags, _ => { }));
        Assert.Contains("201", ex.Message);
        Assert.Contains("200", ex.Message);
    }

    [Fact]
    public void BossFlags_KeepsTheFinalBossAndListsAFlagOnce()
    {
        var graph = new GraphData();
        graph.Nodes["a"] = new GraphNode { Type = "boss_arena", DefeatFlag = 10000800 };
        graph.Nodes["b"] = new GraphNode { Type = "final_boss", DefeatFlag = 19000800 };
        graph.Nodes["c"] = new GraphNode { Type = "mini_dungeon", DefeatFlag = 12345800 };
        graph.Nodes["d"] = new GraphNode { Type = "mini_dungeon", DefeatFlag = 12345800 };
        graph.Nodes["e"] = new GraphNode { Type = "mini_dungeon" };

        Assert.Equal(
            new[] { 10000800, 12345800, 19000800 },
            RelayMusicScanner.BossFlags(graph).OrderBy(f => f).ToArray());
    }
}
