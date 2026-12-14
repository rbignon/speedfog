using FogMod;
using FogModWrapper.Common;
using SoulsFormats;
using SoulsIds;

namespace FogModWrapper.World;

/// <summary>Preserves the Ordina puzzle, shortens it to two flames and keeps its perimeter around the town.</summary>
internal static class OrdinaEvergaol
{
    public const string Zone = "ordina";
    public const string Map = "m60_48_57_00";
    private const int CompletionEvent = 1048572350;
    private const int FirstFlameFlag = 1048570370;
    private const int LastFlameFlag = 1048570373;
    private const int InscriptionId = 60100;
    private const string WallMap = "m60_12_14_02";
    private const string WallName = "m60_48_57_00-AEG110_009_2000";
    private const uint EvergaolAssetGroup = 1048576300;
    private const uint WallEntity = 1048571390;

    private static readonly Dictionary<string, string> InscriptionText = new()
    {
        ["araae"] = "ﻋﻠﻳﻙ إﺿﺎءة اﺛﻧﻳﻥ ﻣﻥ اﻟﺗﻣﺎﺛﻳﻝ اﻷرﺑﻌﺔ ﻓﻲ اﻟﺳﺟﻥ اﻷﺑﺩي",
        ["deude"] = "Erhellt zwei der vier Figuren im Siegelgefängnis.",
        ["engus"] = "Light two of the four figures in the evergaol",
        ["frafr"] = "Allumez les torches de deux des quatre statues dans la Geôle éternelle.",
        ["itait"] = "Illumina due delle quattro figure nella galera eterna",
        ["jpnjp"] = "封牢の四像のうち、二像に火を灯せ",
        ["korkr"] = "봉인감옥의 네 동상 중 두 동상에 불을 켜라",
        ["polpl"] = "Oświetl dwie z czterech figur w wiecznym więzieniu",
        ["porbr"] = "Acenda duas das quatro figuras no cárcere perpétuo.",
        ["rusru"] = "Зажгите огонь на двух из четырёх статуй в узилище",
        ["spaar"] = "Ilumina dos de las cuatro figuras de la prisión eterna.",
        ["spaes"] = "Ilumina dos de las cuatro figuras de la cárcel eterna.",
        ["thath"] = "จุด\u200Bไฟ\u200Bที\uF716\u200Bรูป\u200B\uF712\uF717น\u200Bสอง\u200Bรูป\u200Bใน\u200Bคุก\u200Bป\uF71Eด\u200Bผนึก",
        ["zhocn"] = "替封印监牢四座雕像中的两座点燃火焰。",
        ["zhotw"] = "替封印監牢四座雕像中的兩座點燃火焰。",
    };

    public static void PreserveVanillaEvents(EventConfig config)
    {
        // ForceUnlinked disables the constructors for these warp templates
        // when they have no randomized destination. Both warps are local to Ordina.
        config.Events.RemoveAll(spec => spec.Map == Map && spec.ID is 1048572300 or CompletionEvent);

        // FogRando's ordinagate customization sets the required flag to the
        // puzzle completion flag for this gate. Vanilla passes zero.
        // Keep the template so FogRando still redirects the warp.
        var sendingGate = config.Events.Find(spec => spec is { Map: "common_func", ID: 90005605 });
        var ordinaTemplate = sendingGate?.Template?.Find(template => template.Custom == "ordinagate");
        if (ordinaTemplate != null)
            ordinaTemplate.Custom = null;
    }

    public static void PatchMap(string modDir, string? mergeDir, string vanillaDir, Events events)
    {
        // The perimeter lives on the parent tile, which FogMod does not write:
        // pin it into the mod dir (FogMod's copy, else the Item Randomizer's,
        // else the snapshot's), then patch it in place. The tile has no EMEVD:
        // Pin's "not in the snapshot, skipping" line for it is expected.
        VanillaMapPinner.Pin(modDir, vanillaDir, [WallMap], mergeDir);
        var msbFile = $"{WallMap}.msb.dcx";
        var msbPath = MsbHelper.FindMsbPath(modDir, msbFile)
            ?? throw new FileNotFoundException($"Ordina: {msbFile} not in the mod dir, merge dir or snapshot ({vanillaDir})");
        var msb = MSBE.Read(msbPath);
        var wall = msb.Parts.Assets.Single(a => a.Name == WallName);
        if (msb.Parts.GetEntries().Any(p => p != wall && p.EntityID == WallEntity))
            throw new InvalidDataException($"Ordina perimeter entity {WallEntity} already exists in {WallMap}");

        // Vanilla toggles this group when entering and leaving the evergaol.
        // Keep the statues on that group's normal schedule.
        wall.EntityID = WallEntity;
        var groups = wall.EntityGroupIDs;
        for (int i = 0; i < groups.Length; i++)
            if (groups[i] == EvergaolAssetGroup)
                groups[i] = 0;

        var eventPath = Path.Combine(modDir, "event", $"{Map}.emevd.dcx");
        var emevd = EMEVD.Read(eventPath);
        var constructor = emevd.Events.Single(e => e.ID == 0);
        var enable = events.ParseAdd($"ChangeAssetEnableState({WallEntity}, Enabled)");
        if (!constructor.Instructions.Any(i => SameInstruction(i, enable)))
            constructor.Instructions.Add(enable);

        PatchCompletion(emevd, events);
        msb.Write(msbPath, DCX.Type.DCX_DFLT_11000_44_9);
        emevd.Write(eventPath);
        Console.WriteLine("Ordina: enabled the perimeter in both town states and set the puzzle threshold to two flames");
    }

    internal static void PatchCompletion(EMEVD emevd, Events events)
    {
        var completion = emevd.Events.Single(e => e.ID == CompletionEvent);
        var threshold = events.ParseAdd(
            $"IfCountEventFlags(AND_01, TargetEventFlagType.EventFlag, {FirstFlameFlag}, {LastFlameFlag}, ComparisonType.GreaterOrEqual, 2)");
        if (completion.Instructions.Any(i => SameInstruction(i, threshold)))
            return;

        var vanillaChecks = Enumerable.Range(FirstFlameFlag, LastFlameFlag - FirstFlameFlag + 1)
            .Select(flag => events.ParseAdd($"IfEventFlag(AND_01, ON, TargetEventFlagType.EventFlag, {flag})"))
            .ToArray();
        int start = completion.Instructions.FindIndex(i => SameInstruction(i, vanillaChecks[0]));
        if (completion.Parameters.Count != 0 || start < 0 ||
            completion.Instructions.Count - start < vanillaChecks.Length ||
            completion.Instructions.Skip(start).Zip(vanillaChecks, SameInstruction).Any(matches => !matches))
            throw new InvalidDataException($"Ordina: expected the vanilla flame checks in event {CompletionEvent}");

        completion.Instructions.RemoveRange(start, vanillaChecks.Length);
        completion.Instructions.Insert(start, threshold);
    }

    /// <summary>
    /// Rewrite the evergaol entrance inscription (EventTextForMap 60100,
    /// vanilla "Light the four figures in the evergaol") for the two-flame
    /// threshold in one language's menu_dlc02 binder; true when the binder
    /// changed. Each text adapts the game's own wording in that language.
    /// ModDirPhase calls it for every language, in the same binder pass as
    /// the run complete banner.
    /// </summary>
    public static bool PatchInscription(BND4 bnd, string language)
    {
        if (!InscriptionText.TryGetValue(language, out var text))
            return false;
        var file = bnd.Files.Find(f => Path.GetFileName(f.Name.Replace('\\', '/')) == "EventTextForMap.fmg");
        if (file == null)
            return false;

        var fmg = FMG.Read(file.Bytes);
        var entry = fmg.Entries.Find(e => e.ID == InscriptionId);
        if (entry == null || entry.Text == text)
            return false;
        entry.Text = text;
        file.Bytes = fmg.Write();
        return true;
    }

    private static bool SameInstruction(EMEVD.Instruction left, EMEVD.Instruction right) =>
        left.Bank == right.Bank && left.ID == right.ID && left.ArgData.AsSpan().SequenceEqual(right.ArgData);
}
