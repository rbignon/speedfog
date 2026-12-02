using FogModWrapper.Models;
using SoulsFormats;

namespace FogModWrapper.Plugins.Relay;

/// <summary>
/// Reads the boss music of a built seed from each map's compiled events:
/// the standard music events (common events 9005822, 9005823 and 9005824)
/// are started with the boss's key flag, its music id and its heat-up
/// flags as arguments. Two bosses the standard events do not cover are
/// described by a small table, one of them proven against the built events.
/// Pure logic over <see cref="EMEVD"/> objects.
/// </summary>
public sealed class RelayMusicScanner
{
    private const int MaleniaFlag = 15000800;
    private const int MaleniaKey = 15002800;
    private const int MidraFlag = 28000800;
    private const int MidraMusicId = 505000;
    private const int MidraEvent = 28002830;
    private const int MidraSecondFlag = 28002802;
    private const int MidraThirdFlag = 28002823;

    private readonly Dictionary<int, MusicInstance> _instances = new();
    private readonly HashSet<int> _disagreements = new();

    /// <summary>Instances by key flag; the last scanned wins.</summary>
    public IReadOnlyDictionary<int, MusicInstance> Instances => _instances;

    /// <summary>Keys that two scanned files gave different instances.</summary>
    public IReadOnlyCollection<int> Disagreements => _disagreements;

    /// <summary>True once a scanned file proved the table's entry for Midra.</summary>
    public bool MidraProven { get; private set; }

    /// <summary>Reads one map's compiled events, in every event and not
    /// only event 0.</summary>
    public void Scan(EMEVD emevd)
    {
        var found = new Dictionary<int, MusicInstance>();
        bool startsMidra = false;
        bool midraEventOk = false;

        foreach (var evt in emevd.Events)
        {
            foreach (var instr in evt.Instructions)
            {
                var data = instr.ArgData;
                if (instr.Bank == 2000 && instr.ID == 6 && data.Length >= 8)
                {
                    int eventId = BitConverter.ToInt32(data, 4);
                    if (eventId is 9005822 or 9005823 or 9005824)
                        ReadInstance(found, eventId, data);
                }
                else if (instr.Bank == 2000 && instr.ID == 0 && data.Length >= 32
                    && BitConverter.ToInt32(data, 4) == MidraEvent
                    && BitConverter.ToInt32(data, 8) == MidraFlag
                    && BitConverter.ToInt32(data, 12) == MidraMusicId
                    && BitConverter.ToInt32(data, 28) == MidraSecondFlag)
                {
                    startsMidra = true;
                }
            }

            if (evt.ID == MidraEvent)
                midraEventOk |= ProvesMidraEvent(evt);
        }

        if (startsMidra && midraEventOk)
            MidraProven = true;

        foreach (var (key, instance) in found)
        {
            if (_instances.TryGetValue(key, out var known) && !Same(known, instance))
                _disagreements.Add(key);
            _instances[key] = instance;
        }
    }

    private static void ReadInstance(Dictionary<int, MusicInstance> found, int eventId, byte[] data)
    {
        int Arg(int n) => data.Length >= 8 + 4 * (n + 1) ? BitConverter.ToInt32(data, 8 + 4 * n) : 0;

        int key = Arg(0);
        int musicId = Arg(1);
        if (musicId <= 0)
            return;

        var flags = new List<int>();
        int first = Arg(5);
        if (first != 0)
        {
            flags.Add(first);
            int second = eventId == 9005822 ? 0 : Arg(6);
            if (second != 0)
                flags.Add(second);
        }
        found[key] = new MusicInstance(musicId, flags);
    }

    /// <summary>Midra's local event sets its boss music states 1 and 2 (the
    /// music id is an event parameter), never 0, and waits on the flag of
    /// its third movement.</summary>
    private static bool ProvesMidraEvent(EMEVD.Event evt)
    {
        bool state1 = false, state2 = false, state0 = false, waits = false;
        foreach (var instr in evt.Instructions)
        {
            var data = instr.ArgData;
            if (instr.Bank == 2010 && instr.ID == 10 && data.Length >= 8)
            {
                int state = BitConverter.ToInt32(data, 4);
                state0 |= state == 0;
                state1 |= state == 1;
                state2 |= state == 2;
            }
            else if (instr.Bank == 3 && instr.ID == 0 && data.Length >= 8
                && BitConverter.ToInt32(data, 4) == MidraThirdFlag)
            {
                waits = true;
            }
        }
        return state1 && state2 && !state0 && waits;
    }

    private static bool Same(MusicInstance a, MusicInstance b) =>
        a.MusicId == b.MusicId && a.HeatUpFlags.SequenceEqual(b.HeatUpFlags);

    /// <summary>The defeat flag of every boss node of the graph, the final
    /// boss included, each once.</summary>
    public static IReadOnlyCollection<int> BossFlags(GraphData graph) =>
        graph.Nodes.Values
            .Where(n => n.DefeatFlag is > 0)
            .Select(n => n.DefeatFlag!.Value)
            .Distinct()
            .ToList();

    /// <summary>Turns the graph's boss flags into the table of themes. A
    /// boss with no music found is reported and left out; a table entry
    /// whose proof is missing from the built events fails the build.</summary>
    public RelayMusic Build(IReadOnlyCollection<int> bossFlags, Action<string> report)
    {
        var entries = new Dictionary<int, (int MusicId, IReadOnlyList<int> Flags, bool HeatOnly)>();
        foreach (var flag in bossFlags)
        {
            int key = flag;
            if (flag == MaleniaFlag)
            {
                key = MaleniaKey;
                if (!_instances.ContainsKey(key))
                    throw new InvalidDataException(
                        $"relay: Malenia's music instance ({MaleniaKey}) is not in the built events");
            }
            else if (flag == MidraFlag)
            {
                if (!MidraProven)
                    throw new InvalidDataException(
                        $"relay: Midra's music event ({MidraFlag}) no longer reads as the plugin's table says");
                entries[flag] = (MidraMusicId, new[] { MidraSecondFlag, MidraThirdFlag }, true);
                continue;
            }

            if (!_instances.TryGetValue(key, out var instance))
            {
                report($"no boss music found for {flag}");
                continue;
            }
            if (_disagreements.Contains(key))
                report($"boss music of {flag} differs between two maps");
            entries[flag] = (instance.MusicId, instance.HeatUpFlags, false);
        }

        var ids = entries.Values.Select(e => e.MusicId).Distinct().OrderBy(id => id).ToList();
        if (ids.Count > SpeedFogIds.RelayMusicFlagCount)
            throw new InvalidDataException(
                $"relay: {ids.Count} boss themes, the music flags hold {SpeedFogIds.RelayMusicFlagCount}");

        var themes = new List<MusicTheme>();
        var bosses = new Dictionary<int, MusicBoss>();
        for (int k = 0; k < ids.Count; k++)
        {
            int id = ids[k];
            int themeFlag = SpeedFogIds.RelayMusicFlagBase + k;
            var members = entries.Where(e => e.Value.MusicId == id).ToList();
            themes.Add(new MusicTheme(
                id, themeFlag,
                members.Any(m => m.Value.HeatOnly),
                members.Any(m => m.Value.Flags.Count >= 1),
                members.Any(m => m.Value.Flags.Count >= 2)));
            foreach (var (flag, entry) in members)
                bosses[flag] = new MusicBoss(themeFlag, entry.Flags);
        }
        return new RelayMusic(themes, bosses);
    }
}
