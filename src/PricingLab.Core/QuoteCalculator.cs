namespace PricingLab.Core;

public static class QuoteCalculator
{
    /// <summary>Prices one line: list price, less the volume discount, rounded to whole cents.</summary>
    public static QuoteLine PriceLine(Product product, int quantity, IEnumerable<DiscountTier> tiers)
    {
        if (quantity <= 0)
            throw new ArgumentException($"Quantity for {product.Sku} must be greater than zero.");

        var percent = DiscountEngine.GetDiscountPercent(product.Category, quantity, tiers);
        var gross = (decimal)product.ListPriceCents * quantity;
        var net = gross * (100 - percent) / 100m;
        var lineTotal = (long)Math.Round(net, 0, MidpointRounding.AwayFromZero);

        return new QuoteLine(product.Sku, quantity, product.ListPriceCents, percent, lineTotal);
    }

    public static Quote Calculate(
        string customerId,
        IEnumerable<QuoteLineRequest> lines,
        IReadOnlyDictionary<string, Product> productsBySku,
        IReadOnlyCollection<DiscountTier> tiers)
    {
        var quoteLines = new List<QuoteLine>();

        foreach (var line in lines)
        {
            if (!productsBySku.TryGetValue(line.Sku, out var product))
                throw new ArgumentException($"Unknown SKU '{line.Sku}'.");

            quoteLines.Add(PriceLine(product, line.Quantity, tiers));
        }

        if (quoteLines.Count == 0)
            throw new ArgumentException("A quote needs at least one line.");

        return new Quote(customerId, quoteLines, quoteLines.Sum(l => l.LineTotalCents));
    }
}
