namespace PricingLab.Core;

public record Customer(
    string CustomerId,
    string Name,
    string Segment,
    string CountryCode,
    string? ParentCustomerId);

public record Product(string Sku, string Name, string Category, long ListPriceCents);

public record DiscountTier(string Category, int MinQuantity, int DiscountPercent);

public record QuoteLineRequest(string Sku, int Quantity);

public record QuoteRequest(string CustomerId, List<QuoteLineRequest> Lines);

public record QuoteLine(
    string Sku,
    int Quantity,
    long UnitPriceCents,
    int DiscountPercent,
    long LineTotalCents);

public record Quote(string CustomerId, IReadOnlyList<QuoteLine> Lines, long TotalCents);

public record CustomerSummary(string CustomerId, int OrderCount, long TotalCents);
