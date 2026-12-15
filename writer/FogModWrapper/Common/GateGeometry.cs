using System.Globalization;
using System.Numerics;
using FogMod;
using SoulsFormats;

namespace FogModWrapper.Common;

/// <summary>
/// Shared fog gate geometry helpers: FullName parsing, gate-side resolution,
/// and deterministic arc offset generation around a gate. Extracted from
/// <see cref="Racing.DeathMarkerInjector"/> so other injectors placing content near
/// fog gates can reuse the same math.
/// </summary>
internal static class GateGeometry
{
    /// <summary>
    /// Parse a gate FullName like "m10_01_00_00_AEG099_001_9000" into (mapId, partName).
    /// </summary>
    internal static (string MapId, string PartName) ParseGateFullName(string fullName)
    {
        var parts = fullName.Split('_');
        if (parts.Length < 5)
            throw new ArgumentException($"Invalid gate FullName (too few segments): {fullName}");

        var mapId = string.Join("_", parts[0], parts[1], parts[2], parts[3]);
        var partName = string.Join("_", parts.Skip(4));
        return (mapId, partName);
    }

    /// <summary>
    /// Determine if the approach area is on the ASide (gate facing direction) of the gate.
    /// ASide = forward direction of the fog gate model (based on Y rotation).
    /// BSide = opposite direction (180 degrees from facing).
    /// Falls back to BSide (current behavior) if the gate or area is not found.
    /// </summary>
    internal static bool ResolveIsASide(
        string gateFullName, string approachArea,
        Dictionary<string, (string ASideArea, string BSideArea)> gateSides)
    {
        if (!gateSides.TryGetValue(gateFullName, out var sides))
            return false; // default: BSide (legacy behavior)

        if (sides.ASideArea == approachArea)
            return true;
        if (sides.BSideArea == approachArea)
            return false;

        // Area not found on either side (zone name mismatch). Fall back to BSide.
        Console.WriteLine($"Warning: Area '{approachArea}' not on either side of gate {gateFullName}" +
            $" (A={sides.ASideArea}, B={sides.BSideArea}), defaulting to BSide");
        return false;
    }

    /// <summary>
    /// Generate offsets around a gate, spread across an arc centered on
    /// arcCenterDeg. PRNG seeded on seedEntityId for deterministic placement.
    /// The per-marker draw order (angle then radius) and the sector math must
    /// stay byte-identical across callers so existing placements do not shift.
    /// </summary>
    internal static Vector3[] GenerateArcOffsets(
        uint seedEntityId, float gateRotY, float arcCenterDeg, int count,
        float minRadius, float maxRadius, float yOffset, float arcSpreadDeg = 120f)
    {
        var rng = new Random(seedEntityId.GetHashCode());
        var offsets = new Vector3[count];
        float gateRad = gateRotY * MathF.PI / 180f;

        float sectorSize = arcSpreadDeg / count;
        float arcStart = arcCenterDeg - arcSpreadDeg / 2f;

        for (int i = 0; i < count; i++)
        {
            float sectorStart = arcStart + i * sectorSize;
            float angleDeg = sectorStart + (float)(rng.NextDouble() * sectorSize);
            float angleRad = angleDeg * MathF.PI / 180f;
            float radius = minRadius + (float)(rng.NextDouble() * (maxRadius - minRadius));

            float localX = MathF.Sin(angleRad) * radius;
            float localZ = MathF.Cos(angleRad) * radius;

            float worldX = localX * MathF.Cos(gateRad) + localZ * MathF.Sin(gateRad);
            float worldZ = -localX * MathF.Sin(gateRad) + localZ * MathF.Cos(gateRad);

            offsets[i] = new Vector3(worldX, yOffset, worldZ);
        }

        return offsets;
    }

    /// <summary>
    /// Estimate the ground Y at a gate from hand-placed vanilla parts nearby.
    /// The gate origin's own Y is often not exactly at floor level (survey
    /// over every m30/m31/m32 fog gate and dungeon door: ~85% within 0.3m of
    /// the neighborhood median, outliers up to 1.7m). Takes the median Y of
    /// candidates within horizontalRadius meters of the gate; falls back to
    /// the gate's own Y with fewer than two candidates, and clamps the
    /// correction to maxCorrection.
    ///
    /// The vertical acceptance window is ASYMMETRIC ([-maxBelow, +maxAbove]):
    /// floor evidence sitting well above the gate origin is almost always
    /// wall-mounted decor, not floor (Shadow Keep gate AEG099_230_9500: two
    /// wall props at +2.3m outvoted the single floor asset and pulled
    /// decorations to mid-gate height under the old symmetric window), and
    /// the failure costs are asymmetric too: a floating prop is glaring, a
    /// slightly sunken one reads as settled. Downward corrections (the
    /// "floating bloodstain" case) stay fully allowed.
    ///
    /// The correction is applied only when the selected candidates agree
    /// within consensusSpread meters (max - min); a mixed-level neighborhood
    /// (stairs, ledges) falls back to the gate Y instead of trusting an
    /// arbitrary median between levels.
    /// </summary>
    internal static float EstimateGroundY(
        Vector3 gatePos, IEnumerable<Vector3> candidates,
        float horizontalRadius = 6f, float maxBelow = 2.5f, float maxAbove = 0.5f,
        float consensusSpread = 0.75f, float maxCorrection = 2f)
    {
        var ys = new List<float>();
        foreach (var pos in candidates)
        {
            float dx = pos.X - gatePos.X;
            float dz = pos.Z - gatePos.Z;
            if (dx * dx + dz * dz > horizontalRadius * horizontalRadius)
                continue;
            float dy = pos.Y - gatePos.Y;
            if (dy < -maxBelow || dy > maxAbove)
                continue;
            ys.Add(pos.Y);
        }
        if (ys.Count < 2)
            return gatePos.Y;

        ys.Sort();
        if (ys[^1] - ys[0] > consensusSpread)
            return gatePos.Y;

        float median = ys.Count % 2 == 1
            ? ys[ys.Count / 2]
            : (ys[ys.Count / 2 - 1] + ys[ys.Count / 2]) / 2f;
        return gatePos.Y + Math.Clamp(median - gatePos.Y, -maxCorrection, maxCorrection);
    }

    /// <summary>
    /// Deterministic yaw angles (degrees, [0, 360)) for parts placed around
    /// a gate. Seeded like GenerateArcOffsets but XORed with a fixed
    /// constant so the yaw stream never replays the arc angle/radius stream
    /// (which would correlate a part's facing with its position).
    /// </summary>
    internal static float[] GenerateYaws(uint seedEntityId, int count)
    {
        var rng = new Random(seedEntityId.GetHashCode() ^ 0x5F375A86);
        var yaws = new float[count];
        for (int i = 0; i < count; i++)
            yaws[i] = (float)(rng.NextDouble() * 360.0);
        return yaws;
    }

    /// <summary>
    /// Where the asset of a fog.txt warp is, for content placed at a warp exit.
    /// A warp is named after its arrival region, not after its asset: the asset
    /// is the warp's <c>Location</c> (an entity ID in the warp's map), or, for a
    /// warp FogMod builds itself, the <c>MakeFrom</c> model that FogMod places
    /// at the <c>MakeFrom</c> position with an entity ID from its own counter
    /// (GameDataWriterE.cs L634-676). <c>FrontYaw</c> is set only for a return
    /// portal whose ASide has a <c>CustomWarp</c>: fog.txt turns those portals'
    /// arrival, so the asset's rotation is not its front (see
    /// <see cref="ArcCenterDeg"/>).
    /// </summary>
    internal sealed record WarpAnchor(
        int Location, string? MakeFromModel, Vector3? MakeFromPosition, float? FrontYaw);

    // A MakeFrom asset sits exactly at the parsed fog.txt position (FogMod
    // writes the same float); the tolerance only absorbs rounding.
    private const float MakeFromTolerance = 0.05f;

    /// <summary>
    /// Build a lookup mapping warp FullName ("{Area}_{Name}", as in graph.json
    /// connections) to its <see cref="WarpAnchor"/>, for every fog.txt warp with
    /// a <c>Location</c> or a <c>MakeFrom</c> (map-splits waygates included:
    /// MapSplitsInjector adds them to <c>ann.Warps</c> before this runs).
    /// </summary>
    internal static Dictionary<string, WarpAnchor> BuildWarpAnchorLookup(AnnotationData ann)
    {
        var lookup = new Dictionary<string, WarpAnchor>();
        foreach (var e in ann.Warps)
        {
            if (e.Location <= 0 && e.MakeFrom == null)
                continue;

            string? model = null;
            Vector3? position = null;
            if (e.MakeFrom != null)
            {
                // "<model> <base part> x y z yaw" (6 tokens) or with pitch/roll (8)
                var tokens = SplitWarpField(e, e.MakeFrom, "MakeFrom");
                model = tokens[0];
                position = new Vector3(ParseFloat(tokens[2]), ParseFloat(tokens[3]), ParseFloat(tokens[4]));
            }

            float? frontYaw = null;
            if (e.HasTag("backportal") && e.ASide?.CustomWarp != null)
            {
                // "<map> x y z yaw". The yaw stands in for FogRando's default
                // arrival rotation, oppositeRotation(asset) (GameDataWriterE.cs
                // L698-713), so the front is the opposite of it, as the asset's
                // own rotation is the front of a portal without one.
                frontYaw = ParseFloat(SplitWarpField(e, e.ASide.CustomWarp, "CustomWarp")[4]) + 180f;
            }

            lookup[$"{e.Area}_{e.Name}"] = new WarpAnchor(e.Location, model, position, frontYaw);
        }

        Console.WriteLine($"Warp anchor lookup: {lookup.Count} entries from fog.txt");
        return lookup;
    }

    private static string[] SplitWarpField(AnnotationData.Entrance e, string value, string field)
    {
        var tokens = value.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (tokens.Length < 5)
            throw new InvalidDataException($"Warp {e.Area}_{e.Name}: malformed {field} '{value}'");
        return tokens;
    }

    private static float ParseFloat(string s) => float.Parse(s, CultureInfo.InvariantCulture);

    /// <summary>
    /// Find the asset a gate's content is placed around: the asset named like
    /// the gate (fog gates), else the asset whose entity ID is the gate name,
    /// else, for a warp, its <see cref="WarpAnchor"/> asset (the MakeFrom asset
    /// first, as FogMod builds one in place of any Location, then Location).
    /// Null when nothing matches.
    /// </summary>
    internal static MSBE.Part.Asset? FindGateAsset(MSBE msb, string partName, WarpAnchor? warp)
    {
        var asset = msb.Parts.Assets.Find(a => a.Name == partName);
        if (asset == null && uint.TryParse(partName, out uint entityId))
            asset = msb.Parts.Assets.Find(a => a.EntityID == entityId);
        if (asset != null || warp == null)
            return asset;

        if (warp.MakeFromPosition is Vector3 position)
            return msb.Parts.Assets.Find(a =>
                a.ModelName == warp.MakeFromModel
                && Vector3.Distance(a.Position, position) < MakeFromTolerance);
        if (warp.Location > 0)
            return msb.Parts.Assets.Find(a => a.EntityID == (uint)warp.Location);
        return null;
    }

    /// <summary>
    /// The LOD parents of a small overworld tile (m60/m61, last field 00), in the
    /// order FogRando searches them for a warp's Location asset: the _01 tile
    /// (coordinates halved), then the _02 tile (quartered). Some Location assets
    /// only exist there: Radahn's return portal (m60_52_38_00, asset in
    /// m60_13_09_02), Fire Giant's warp, Ordina Evergaol's return. FogMod's
    /// getAssetLocation and parentMap (GameDataWriterE.cs L5366, the former only
    /// in IL). Empty for any other map.
    /// </summary>
    internal static string[] ParentTiles(string mapId)
    {
        var (area, x, z, _) = ParseTile(mapId);
        if ((area != 60 && area != 61) || !mapId.EndsWith("_00", StringComparison.Ordinal))
            return Array.Empty<string>();
        return new[] { FormatTile(area, x / 2, z / 2, 1), FormatTile(area, x / 4, z / 4, 2) };
    }

    /// <summary>
    /// Offset that moves a position from <paramref name="fromMap"/>'s coordinates
    /// into <paramref name="toMap"/>'s, for two overworld tiles: FogMod's
    /// getMapOffset (global origin of fromMap minus global origin of toMap,
    /// EldenCoordinator.ToGlobalCoords). A tile of level L spans 2^L small tiles
    /// and is centered 128 m (L=1) or 384 m (L=2) in; heights do not change.
    /// </summary>
    internal static Vector3 TileOffset(string fromMap, string toMap) =>
        TileOrigin(fromMap) - TileOrigin(toMap);

    private static Vector3 TileOrigin(string mapId)
    {
        var (_, x, z, level) = ParseTile(mapId);
        int scale = 1 << level;
        float center = level switch { 1 => 128f, 2 => 384f, _ => 0f };
        return new Vector3(center + (x * scale - 16) * 256f, 0f, center + (z * scale - 16) * 256f);
    }

    private static (int Area, int X, int Z, int Level) ParseTile(string mapId)
    {
        var parts = mapId.TrimStart('m').Split('_');
        if (parts.Length != 4)
            throw new ArgumentException($"Invalid map id: {mapId}");
        return (int.Parse(parts[0], CultureInfo.InvariantCulture), int.Parse(parts[1], CultureInfo.InvariantCulture),
            int.Parse(parts[2], CultureInfo.InvariantCulture), int.Parse(parts[3], CultureInfo.InvariantCulture) % 10);
    }

    private static string FormatTile(int area, int x, int z, int level) =>
        $"m{area:D2}_{x:D2}_{z:D2}_{level:D2}";

    /// <summary>
    /// Center of the arc of content placed around an exit gate, in degrees
    /// relative to the asset's rotation (the <see cref="GenerateArcOffsets"/>
    /// convention, FogRando's moveInDirection: yaw 0 is +Z). A fog gate follows
    /// its side: 180 on the ASide, 0 on the BSide. A warp is used from its
    /// front: the asset's own rotation (0), or <see cref="WarpAnchor.FrontYaw"/>
    /// when fog.txt turns it. Survey of the 62 vanilla return portals with a
    /// boss placed in their map: the boss lies within 90 degrees of that front
    /// for 51, within 45 for 45 (docs/death-markers.md).
    /// </summary>
    internal static float ArcCenterDeg(bool isASide, float assetYaw, WarpAnchor? warp)
    {
        if (warp == null)
            return isASide ? 180f : 0f;
        return warp.FrontYaw is float front ? front - assetYaw : 0f;
    }

    /// <summary>
    /// Build a lookup mapping gate FullName to (ASideArea, BSideArea) from fog.txt entrances.
    /// FullName = "{entrance.Area}_{entrance.Name}" (e.g., "m10_00_00_00_AEG099_002_9000").
    /// ASide = the zone in the gate's facing direction; BSide = the opposite zone.
    /// Used by DeathMarkerInjector to place bloodstains on the correct side of fog gates,
    /// and by the Halloween ambient pass to anchor its decorations and spawns.
    /// </summary>
    internal static Dictionary<string, (string ASideArea, string BSideArea)> BuildGateSideLookup(
        AnnotationData ann)
    {
        var lookup = new Dictionary<string, (string, string)>();

        foreach (var e in ann.Entrances.Concat(ann.Warps))
        {
            if (e.ASide?.Area == null || e.BSide?.Area == null)
                continue;

            // LoadLiteConfig does not set FullName (it's [YamlIgnore]),
            // so we construct it: "{map_area}_{gate_name}"
            var fullName = $"{e.Area}_{e.Name}";
            lookup[fullName] = (e.ASide.Area, e.BSide.Area);
        }

        Console.WriteLine($"Gate side lookup: {lookup.Count} entries from fog.txt");
        return lookup;
    }
}
