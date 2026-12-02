namespace FogModWrapper.Plugins.Relay;

/// <summary>One standard boss music instance read from a built map: the
/// music id it plays and the flags that mark the fight's second and third
/// movements (none, one or two, never a 0).</summary>
public sealed record MusicInstance(int MusicId, IReadOnlyList<int> HeatUpFlags);

/// <summary>What a boss of the graph gets: the music flag of its theme
/// (<see cref="Flag"/>) and the game flags that mark its movements.</summary>
public sealed record MusicBoss(int Flag, IReadOnlyList<int> HeatUpFlags);

/// <summary>One theme: a distinct music id, played while the music flag
/// <see cref="Flag"/> is raised. <see cref="HeatOnly"/> themes start at a
/// movement and not at the beginning; <see cref="Heat1"/> and
/// <see cref="Heat2"/> tell which movements some boss of the theme
/// has.</summary>
public sealed record MusicTheme(int MusicId, int Flag, bool HeatOnly, bool Heat1, bool Heat2);

/// <summary>The themes of a seed, ascending by music id, and the boss table
/// keyed by defeat flag.</summary>
public sealed record RelayMusic(
    IReadOnlyList<MusicTheme> Themes, IReadOnlyDictionary<int, MusicBoss> Bosses);
