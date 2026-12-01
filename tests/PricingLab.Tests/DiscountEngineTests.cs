using PricingLab.Core;

namespace PricingLab.Tests;

public class DiscountEngineTests
{
    private static readonly DiscountTier[] Tiers =
    [
        new("Hardware", 10, 5),
        new("Hardware", 50, 10),
        new("Hardware", 100, 15),
        new("Software", 5, 10),
    ];

    [Theory]
    [InlineData(1, 0)]
    [InlineData(25, 5)]
    [InlineData(75, 10)]
    [InlineData(500, 15)]
    public void Picks_the_highest_tier_the_quantity_reaches(int quantity, int expectedPercent)
    {
        Assert.Equal(expectedPercent, DiscountEngine.GetDiscountPercent("Hardware", quantity, Tiers));
    }

    [Fact]
    public void Only_uses_tiers_from_the_same_category()
    {
        Assert.Equal(10, DiscountEngine.GetDiscountPercent("Software", 8, Tiers));
    }

    [Fact]
    public void Category_match_ignores_case()
    {
        Assert.Equal(5, DiscountEngine.GetDiscountPercent("hardware", 25, Tiers));
    }

    [Fact]
    public void No_tiers_for_the_category_means_no_discount()
    {
        Assert.Equal(0, DiscountEngine.GetDiscountPercent("Services", 1000, Tiers));
    }

    [Fact]
    public void Tier_order_does_not_matter()
    {
        var shuffled = Tiers.Reverse().ToArray();
        Assert.Equal(10, DiscountEngine.GetDiscountPercent("Hardware", 75, shuffled));
    }
}
