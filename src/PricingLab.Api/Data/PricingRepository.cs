using PricingLab.Core;

namespace PricingLab.Api.Data;

public record Counts(long Customers, long Products, long Orders, long OrderLines);

public sealed class PricingRepository(Database database)
{
    public Counts GetCounts()
    {
        using var connection = database.Open();

        long Count(string table)
        {
            using var cmd = connection.Command($"SELECT COUNT(*) FROM {table}");
            return Convert.ToInt64(cmd.ExecuteScalar());
        }

        return new Counts(Count("customers"), Count("products"), Count("orders"), Count("order_lines"));
    }

    public List<Customer> GetCustomers(int skip, int take)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT customer_id, name, segment, country_code, parent_customer_id FROM customers ORDER BY customer_id LIMIT @take OFFSET @skip",
            ("@take", take), ("@skip", skip));
        using var reader = cmd.ExecuteReader();

        var customers = new List<Customer>();
        while (reader.Read())
        {
            customers.Add(new Customer(
                reader.GetString(0),
                reader.GetString(1),
                reader.GetString(2),
                reader.GetString(3),
                reader.IsDBNull(4) ? null : reader.GetString(4)));
        }

        return customers;
    }

    public bool CustomerExists(string customerId)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT COUNT(*) FROM customers WHERE customer_id = @id", ("@id", customerId));
        return Convert.ToInt64(cmd.ExecuteScalar()) > 0;
    }

    public List<Product> GetProducts(int skip, int take)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT sku, name, category, list_price_cents FROM products ORDER BY sku LIMIT @take OFFSET @skip",
            ("@take", take), ("@skip", skip));
        using var reader = cmd.ExecuteReader();

        var products = new List<Product>();
        while (reader.Read())
            products.Add(new Product(reader.GetString(0), reader.GetString(1), reader.GetString(2), reader.GetInt64(3)));

        return products;
    }

    public Product? GetProduct(string sku)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT sku, name, category, list_price_cents FROM products WHERE sku = @sku", ("@sku", sku));
        using var reader = cmd.ExecuteReader();

        return reader.Read()
            ? new Product(reader.GetString(0), reader.GetString(1), reader.GetString(2), reader.GetInt64(3))
            : null;
    }

    public List<DiscountTier> GetTiers(string category)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT category, min_quantity, discount_percent FROM discount_tiers WHERE category = @category",
            ("@category", category));
        using var reader = cmd.ExecuteReader();

        var tiers = new List<DiscountTier>();
        while (reader.Read())
            tiers.Add(new DiscountTier(reader.GetString(0), reader.GetInt32(1), reader.GetInt32(2)));

        return tiers;
    }

    /// <summary>Totals the value of everything a customer has ordered, at current prices.</summary>
    public CustomerSummary GetCustomerSummary(string customerId)
    {
        var orderIds = new List<string>();
        using (var connection = database.Open())
        using (var cmd = connection.Command(
            "SELECT order_id FROM orders WHERE customer_id = @id", ("@id", customerId)))
        using (var reader = cmd.ExecuteReader())
        {
            while (reader.Read())
                orderIds.Add(reader.GetString(0));
        }

        long total = 0;
        foreach (var orderId in orderIds)
        {
            foreach (var (sku, quantity) in GetOrderLines(orderId))
            {
                var product = GetProduct(sku);
                if (product is null)
                    continue;

                total += QuoteCalculator.PriceLine(product, quantity, GetTiers(product.Category)).LineTotalCents;
            }
        }

        return new CustomerSummary(customerId, orderIds.Count, total);
    }

    private List<(string Sku, int Quantity)> GetOrderLines(string orderId)
    {
        using var connection = database.Open();
        using var cmd = connection.Command(
            "SELECT sku, quantity FROM order_lines WHERE order_id = @order ORDER BY line_number",
            ("@order", orderId));
        using var reader = cmd.ExecuteReader();

        var lines = new List<(string, int)>();
        while (reader.Read())
            lines.Add((reader.GetString(0), reader.GetInt32(1)));

        return lines;
    }
}
