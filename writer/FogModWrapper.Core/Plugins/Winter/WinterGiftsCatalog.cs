using Tomlyn;
using Tomlyn.Model;

namespace FogModWrapper.Plugins.Winter;

public enum GiftDurationKind { Zone, Timed, Instant }

/// <summary>How long a gift lasts: until the next fog gate, a number of
/// seconds (<see cref="Seconds"/>), or no time at all (an instant action).</summary>
public sealed record GiftDuration(GiftDurationKind Kind, double Seconds);

/// <summary>A SpEffectParam row cloned from <see cref="Template"/> with
/// <see cref="Fields"/> (paramdef field name to value) overridden.</summary>
public sealed record WinterGiftEffect(int Id, int Template, IReadOnlyDictionary<string, double> Fields);

/// <summary>One gift kind. <see cref="Index"/> is its position in the
/// catalogue; its active and wrapped flags and its reveal text id follow from
/// it. Every kind shares the one gift goods (<see cref="SpeedFogIds.WinterGiftGoodsId"/>):
/// the wrapped flag says which kind the held goods holds.</summary>
public sealed record WinterGift(
    int Index, string Key, string Name, string? NameFr, string Kind, int Weight,
    GiftDuration Duration, string Reveal, string? RevealFr, WinterGiftEffect? Effect, string? Extra)
{
    public int ActiveFlag => SpeedFogIds.WinterGiftActiveFlagBase + Index;
    public int WrappedFlag => SpeedFogIds.WinterGiftWrappedFlagBase + Index;
    public int RevealTextId => SpeedFogIds.WinterGiftRevealTextIdBase + Index;
    public bool IsDarkness => Extra == "darkness";
}

/// <summary>The texts of the gift goods row.</summary>
public sealed record WinterGiftGoodsTexts(
    string Name, string Info, string Caption, string? NameFr, string? InfoFr, string? CaptionFr);

/// <summary>
/// The winter gifts catalogue (data/plugins/winter_gifts.toml), validated as
/// the Python loader (speedfog/winter_gifts.py) does: strict keys, kinds,
/// durations, effect id range and uniqueness, positive effect templates, the
/// darkness gift lasting the zone without an effect, the cluster types of
/// <c>clusters</c>, at most <see cref="SpeedFogIds.WinterGiftMaxKinds"/> gifts.
/// <c>clusters</c> (where a gift can be drawn) only matters to the Python
/// draw: it is validated here, not kept.
/// </summary>
public sealed record WinterGiftsCatalog(
    int IconId, string IconPng, WinterGiftGoodsTexts Goods, IReadOnlyList<WinterGift> Gifts)
{
    private const string Prefix = "winter_gifts:";
    private static readonly string[] Kinds = { "bonus", "malus", "neutral" };
    private static readonly string[] Extras = { "darkness" };
    // The effective types of an entered cluster (GIFT_CLUSTER_TYPES in
    // speedfog/winter_gifts.py).
    private static readonly string[] ClusterTypes =
        { "boss_arena", "mini_dungeon", "legacy_dungeon", "major_boss", "final_boss" };

    public static WinterGiftsCatalog Load(string path)
    {
        var catalog = Parse(File.ReadAllText(path));
        Console.WriteLine($"{Prefix} loaded {catalog.Gifts.Count} gifts from {path}");
        return catalog;
    }

    public WinterGift ByKey(string key) =>
        Gifts.FirstOrDefault(g => g.Key == key)
        ?? throw new InvalidDataException($"{Prefix} unknown gift '{key}'");

    public static WinterGiftsCatalog Parse(string toml)
    {
        var model = Toml.ToModel(toml);
        if (model is not TomlTable root)
            throw new InvalidDataException($"{Prefix} top-level TOML must be a table");
        TomlHelpers.CheckKeys(root, "catalogue", Prefix, "icon", "goods", "gift");

        var icon = Table(root, "icon");
        TomlHelpers.CheckKeys(icon, "[icon]", Prefix, "id", "png");
        int iconId = TomlHelpers.ToInt(icon, "id", Prefix);
        if (iconId != SpeedFogIds.WinterGiftIconId)
            throw new InvalidDataException(
                $"{Prefix} [icon]: id {iconId} must be {SpeedFogIds.WinterGiftIconId}");
        string iconPng = NonEmpty(icon, "png", "[icon]");

        var goods = Table(root, "goods");
        TomlHelpers.CheckKeys(goods, "[goods]", Prefix,
            "id", "name", "info", "caption", "fr_name", "fr_info", "fr_caption");
        int goodsId = TomlHelpers.ToInt(goods, "id", Prefix);
        if (goodsId != SpeedFogIds.WinterGiftGoodsId)
            throw new InvalidDataException(
                $"{Prefix} [goods]: id {goodsId} must be {SpeedFogIds.WinterGiftGoodsId}");
        var texts = new WinterGiftGoodsTexts(
            NonEmpty(goods, "name", "[goods]"), NonEmpty(goods, "info", "[goods]"),
            NonEmpty(goods, "caption", "[goods]"),
            OptionalString(goods, "fr_name", "[goods]"), OptionalString(goods, "fr_info", "[goods]"),
            OptionalString(goods, "fr_caption", "[goods]"));

        var entries = TomlHelpers.Tables(root, "gift", Prefix);
        if (entries.Count == 0)
            throw new InvalidDataException($"{Prefix} no [[gift]] entry");
        if (entries.Count > SpeedFogIds.WinterGiftMaxKinds)
            throw new InvalidDataException(
                $"{Prefix} {entries.Count} gifts, at most {SpeedFogIds.WinterGiftMaxKinds}");

        var gifts = new List<WinterGift>();
        var keys = new HashSet<string>();
        var effectIds = new HashSet<int>();
        foreach (var e in entries)
        {
            string key = NonEmpty(e, "key", "[[gift]]");
            string where = $"gift '{key}'";
            TomlHelpers.CheckKeys(e, where, Prefix,
                "key", "name", "fr_name", "kind", "weight", "duration", "reveal", "fr_reveal", "effect", "extra",
                "clusters");
            if (!keys.Add(key))
                throw new InvalidDataException($"{Prefix} duplicate gift key '{key}'");

            string kind = NonEmpty(e, "kind", where);
            if (!Kinds.Contains(kind))
                throw new InvalidDataException(
                    $"{Prefix} {where}: kind must be one of {string.Join(", ", Kinds)}, got '{kind}'");
            int weight = TomlHelpers.ToInt(e, "weight", Prefix);
            if (weight <= 0)
                throw new InvalidDataException($"{Prefix} {where}: weight must be positive");

            WinterGiftEffect? effect = null;
            if (e.ContainsKey("effect"))
            {
                effect = ParseEffect(e["effect"], where);
                if (!effectIds.Add(effect.Id))
                    throw new InvalidDataException($"{Prefix} {where}: duplicate effect id {effect.Id}");
            }

            var duration = ParseDuration(e, where);
            ValidateClusters(e, where);
            string? extra = null;
            if (e.TryGetValue("extra", out var xObj))
            {
                extra = xObj as string;
                if (extra == null || !Extras.Contains(extra))
                    throw new InvalidDataException(
                        $"{Prefix} {where}: extra must be one of {string.Join(", ", Extras)}, got '{xObj}'");
            }
            // The darkness has its own loop, driven by the active flag until
            // the next fog gate: nothing else to apply, nothing timed.
            if (extra == "darkness")
            {
                if (duration.Kind != GiftDurationKind.Zone)
                    throw new InvalidDataException(
                        $"{Prefix} {where}: extra \"darkness\" must have duration = \"zone\"");
                if (effect != null)
                    throw new InvalidDataException($"{Prefix} {where}: extra \"darkness\" must have no effect");
            }

            gifts.Add(new WinterGift(
                gifts.Count, key, NonEmpty(e, "name", where), OptionalString(e, "fr_name", where), kind, weight,
                duration, NonEmpty(e, "reveal", where), OptionalString(e, "fr_reveal", where),
                effect, extra));
        }

        return new WinterGiftsCatalog(iconId, iconPng, texts, gifts);
    }

    private static TomlTable Table(TomlTable root, string name) =>
        root.TryGetValue(name, out var o) && o is TomlTable t
            ? t
            : throw new InvalidDataException($"{Prefix} missing [{name}] table");

    private static string NonEmpty(TomlTable t, string field, string where)
    {
        if (!t.TryGetValue(field, out var v))
            throw new InvalidDataException($"{Prefix} {where}: missing field '{field}'");
        return v is string s && s.Length > 0
            ? s
            : throw new InvalidDataException($"{Prefix} {where}: '{field}' must be a non-empty string");
    }

    private static string? OptionalString(TomlTable t, string field, string where) =>
        t.ContainsKey(field) ? NonEmpty(t, field, where) : null;

    private static GiftDuration ParseDuration(TomlTable e, string where)
    {
        if (!e.TryGetValue("duration", out var v))
            throw new InvalidDataException($"{Prefix} {where}: missing field 'duration'");
        switch (v)
        {
            case "zone": return new GiftDuration(GiftDurationKind.Zone, 0);
            case "instant": return new GiftDuration(GiftDurationKind.Instant, 0);
        }
        if (AsNumber(v) is double seconds && seconds > 0)
            return new GiftDuration(GiftDurationKind.Timed, seconds);
        throw new InvalidDataException(
            $"{Prefix} {where}: duration must be \"zone\", \"instant\" or a positive number, got {v}");
    }

    private static void ValidateClusters(TomlTable e, string where)
    {
        if (!e.TryGetValue("clusters", out var obj))
            return;
        if (obj is not TomlArray types || types.Count == 0)
            throw new InvalidDataException($"{Prefix} {where}: clusters must be a non-empty list");
        foreach (var t in types)
            if (t is not string type || !ClusterTypes.Contains(type))
                throw new InvalidDataException(
                    $"{Prefix} {where}: clusters must hold {string.Join(", ", ClusterTypes)}, got '{t}'");
    }

    private static WinterGiftEffect ParseEffect(object? obj, string where)
    {
        if (obj is not TomlTable t)
            throw new InvalidDataException($"{Prefix} {where}: 'effect' must be a table");
        TomlHelpers.CheckKeys(t, $"{where}: effect", Prefix, "id", "template", "fields");
        int id = TomlHelpers.ToInt(t, "id", Prefix);
        int template = TomlHelpers.ToInt(t, "template", Prefix);
        // GameEditor.AddRow skips the copy for a negative template id and
        // writes a default row; 0 is no template either.
        if (template <= 0)
            throw new InvalidDataException($"{Prefix} {where}: effect template must be a positive integer");
        if (id < SpeedFogIds.WinterGiftEffectIdMin || id > SpeedFogIds.WinterGiftEffectIdMax)
            throw new InvalidDataException(
                $"{Prefix} {where}: effect id {id} outside "
                + $"{SpeedFogIds.WinterGiftEffectIdMin}-{SpeedFogIds.WinterGiftEffectIdMax}");

        var fields = new Dictionary<string, double>();
        if (t.TryGetValue("fields", out var fObj))
        {
            if (fObj is not TomlTable fTable)
                throw new InvalidDataException($"{Prefix} {where}: 'effect.fields' must be a table");
            foreach (var (name, value) in fTable)
                fields[name] = AsNumber(value) ?? throw new InvalidDataException(
                    $"{Prefix} {where}: 'effect.fields.{name}' must be numeric");
        }
        return new WinterGiftEffect(id, template, fields);
    }

    private static double? AsNumber(object? value) => value switch
    {
        double d when double.IsFinite(d) => d,
        long l => l,
        int i => i,
        _ => null
    };
}
