using SoulsFormats;

namespace FogModWrapper.Common;

/// <summary>Param cell writing shared by the plugins that clone rows from a catalogue.</summary>
public static class ParamCells
{
    /// <summary>Writes <paramref name="value"/> converted to the cell's own
    /// type. A value the cell cannot hold exactly is rejected rather than
    /// rounded: a fraction on an integer cell (0.35 would be written as 0),
    /// a number outside the cell type's range, or one that is not finite.
    /// <paramref name="prefix"/> starts every error message (for example
    /// <c>race_items:</c>); <paramref name="owner"/> names the catalogue entry
    /// the row comes from.</summary>
    public static void SetExact(
        PARAM.Row row, string param, string field, double value, string prefix, string? owner = null)
    {
        string where = owner == null ? "" : $"{owner}: ";
        var cell = row.Cells.FirstOrDefault(c => c.Def.InternalName == field)
            ?? throw new InvalidDataException(
                $"{prefix} {where}unknown field '{field}' on {param} row {row.ID}");
        var type = cell.Value.GetType();
        bool integerCell = type != typeof(float) && type != typeof(double);
        if (!double.IsFinite(value) || (type == typeof(float) && Math.Abs(value) > float.MaxValue))
            throw new InvalidDataException(
                $"{prefix} {where}field '{field}' on {param} row {row.ID}: "
                + $"{value} does not fit a {type.Name}");
        if (integerCell && value != Math.Truncate(value))
            throw new InvalidDataException(
                $"{prefix} {where}field '{field}' on {param} row {row.ID} is an integer "
                + $"({type.Name}), got {value}");
        try
        {
            cell.Value = Convert.ChangeType(value, type);
        }
        catch (Exception e) when (e is OverflowException or InvalidCastException)
        {
            throw new InvalidDataException(
                $"{prefix} {where}field '{field}' on {param} row {row.ID}: "
                + $"{value} does not fit a {type.Name}");
        }
    }
}
