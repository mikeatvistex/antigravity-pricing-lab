using PricingLab.Api.Data;
using PricingLab.Core;

var builder = WebApplication.CreateBuilder(args);

// Default database location is <repo>/data/pricinglab.db. Override with Database:Path
// in appsettings.json or the Database__Path environment variable.
var dbPath = builder.Configuration["Database:Path"];
if (string.IsNullOrWhiteSpace(dbPath))
{
    dbPath = Path.GetFullPath(
        Path.Combine(builder.Environment.ContentRootPath, "..", "..", "data", "pricinglab.db"));
}

Directory.CreateDirectory(Path.GetDirectoryName(dbPath)!);

var database = new Database(dbPath);
database.Initialize();

builder.Services.AddSingleton(database);
builder.Services.AddSingleton<PricingRepository>();

var app = builder.Build();

app.MapGet("/health", (PricingRepository repository) =>
    Results.Ok(new { status = "ok", database = database.FilePath, counts = repository.GetCounts() }));

app.MapGet("/customers", (PricingRepository repository, int? skip, int? take) =>
    repository.GetCustomers(Math.Max(skip ?? 0, 0), Math.Clamp(take ?? 50, 1, 500)));

app.MapGet("/products", (PricingRepository repository, int? skip, int? take) =>
    repository.GetProducts(Math.Max(skip ?? 0, 0), Math.Clamp(take ?? 50, 1, 500)));

app.MapPost("/quotes", (QuoteRequest request, PricingRepository repository) =>
{
    if (string.IsNullOrWhiteSpace(request.CustomerId) || request.Lines is null || request.Lines.Count == 0)
        return Results.BadRequest(new { error = "customerId and at least one line are required." });

    if (!repository.CustomerExists(request.CustomerId))
        return Results.NotFound(new { error = $"Unknown customer '{request.CustomerId}'." });

    var products = new Dictionary<string, Product>();
    var tiers = new List<DiscountTier>();
    var categories = new HashSet<string>();

    foreach (var line in request.Lines)
    {
        if (line.Sku is null || products.ContainsKey(line.Sku))
            continue;

        var product = repository.GetProduct(line.Sku);
        if (product is null)
            continue;

        products[line.Sku] = product;
        if (categories.Add(product.Category))
            tiers.AddRange(repository.GetTiers(product.Category));
    }

    try
    {
        return Results.Ok(QuoteCalculator.Calculate(request.CustomerId, request.Lines, products, tiers));
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
});

app.MapGet("/customers/{customerId}/summary", (string customerId, PricingRepository repository) =>
    repository.CustomerExists(customerId)
        ? Results.Ok(repository.GetCustomerSummary(customerId))
        : Results.NotFound(new { error = $"Unknown customer '{customerId}'." }));

app.Run();
