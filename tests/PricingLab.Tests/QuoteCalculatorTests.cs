using PricingLab.Core;

namespace PricingLab.Tests;

public class QuoteCalculatorTests
{
    private static readonly Dictionary<string, Product> Products = new()
    {
        ["P-00001"] = new("P-00001", "Rack Server R2", "Hardware", 249900),
        ["P-00003"] = new("P-00003", "Barcode Scanner", "Hardware", 12999),
        ["P-00004"] = new("P-00004", "Analytics Seat (annual)", "Software", 60000),
    };

    private static readonly DiscountTier[] Tiers =
    [
        new("Hardware", 10, 5),
        new("Hardware", 50, 10),
        new("Software", 5, 10),
    ];

    [Fact]
    public void Line_below_every_tier_is_priced_at_list()
    {
        var line = QuoteCalculator.PriceLine(Products["P-00001"], 4, Tiers);

        Assert.Equal(0, line.DiscountPercent);
        Assert.Equal(999600, line.LineTotalCents);
    }

    [Fact]
    public void Discounted_line_is_rounded_to_whole_cents()
    {
        // 25 x 129.99 = 3249.75, less 5% = 3087.2625 -> 3087.26
        var line = QuoteCalculator.PriceLine(Products["P-00003"], 25, Tiers);

        Assert.Equal(5, line.DiscountPercent);
        Assert.Equal(308726, line.LineTotalCents);
    }

    [Fact]
    public void Quote_total_is_the_sum_of_its_lines()
    {
        var quote = QuoteCalculator.Calculate(
            "C-000002",
            [new("P-00001", 4), new("P-00004", 30)],
            Products,
            Tiers);

        Assert.Equal(2, quote.Lines.Count);
        Assert.Equal(999600 + 1620000, quote.TotalCents);
    }

    [Fact]
    public void Unknown_sku_is_rejected()
    {
        var ex = Assert.Throws<ArgumentException>(() =>
            QuoteCalculator.Calculate("C-000002", [new("P-99999", 1)], Products, Tiers));

        Assert.Contains("P-99999", ex.Message);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-3)]
    public void Non_positive_quantity_is_rejected(int quantity)
    {
        Assert.Throws<ArgumentException>(() =>
            QuoteCalculator.Calculate("C-000002", [new("P-00001", quantity)], Products, Tiers));
    }

    [Fact]
    public void Empty_quote_is_rejected()
    {
        Assert.Throws<ArgumentException>(() =>
            QuoteCalculator.Calculate("C-000002", [], Products, Tiers));
    }
}
