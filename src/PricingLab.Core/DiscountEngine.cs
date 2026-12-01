namespace PricingLab.Core;

/// <summary>
/// Works out the volume discount for an order line.
/// A line earns the discount of the highest tier in its category whose
/// minimum quantity it reaches. Lines below every tier get no discount.
/// </summary>
public static class DiscountEngine
{
    public static int GetDiscountPercent(string category, int quantity, IEnumerable<DiscountTier> tiers)
    {
        var best = 0;
        var bestMinQuantity = 0;

        foreach (var tier in tiers)
        {
            if (!string.Equals(tier.Category, category, StringComparison.OrdinalIgnoreCase))
                continue;

            if (quantity > tier.MinQuantity && tier.MinQuantity >= bestMinQuantity)
            {
                best = tier.DiscountPercent;
                bestMinQuantity = tier.MinQuantity;
            }
        }

        return best;
    }
}
