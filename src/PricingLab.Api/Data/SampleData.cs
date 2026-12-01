using System.Data.Common;

namespace PricingLab.Api.Data;

/// <summary>A handful of rows so the API is usable before any data is generated.</summary>
internal static class SampleData
{
    public static void Insert(DbConnection connection)
    {
        using var transaction = connection.BeginTransaction();

        (string Id, string Name, string Segment, string Country, string? Parent)[] customers =
        [
            ("C-000001", "Northwind Holdings", "Enterprise", "US", null),
            ("C-000002", "Northwind Retail", "MidMarket", "US", "C-000001"),
            ("C-000003", "Contoso GmbH", "Enterprise", "DE", null),
            ("C-000004", "Fabrikam Ltd", "SMB", "GB", null),
            ("C-000005", "Tailspin Toys", "SMB", "CA", null),
        ];

        foreach (var c in customers)
        {
            using var cmd = connection.Command(
                "INSERT INTO customers (customer_id, name, segment, country_code, parent_customer_id) VALUES (@id, @name, @segment, @country, @parent)",
                ("@id", c.Id), ("@name", c.Name), ("@segment", c.Segment), ("@country", c.Country), ("@parent", c.Parent));
            cmd.Transaction = transaction;
            cmd.ExecuteNonQuery();
        }

        (string Sku, string Name, string Category, long Cents)[] products =
        [
            ("P-00001", "Rack Server R2", "Hardware", 249900),
            ("P-00002", "Network Switch 48p", "Hardware", 89900),
            ("P-00003", "Barcode Scanner", "Hardware", 12999),
            ("P-00004", "Analytics Seat (annual)", "Software", 60000),
            ("P-00005", "Integration Connector", "Software", 150000),
            ("P-00006", "Implementation Day", "Services", 140000),
            ("P-00007", "Training Seat", "Services", 45000),
            ("P-00008", "Label Roll (box of 12)", "Supplies", 1899),
        ];

        foreach (var p in products)
        {
            using var cmd = connection.Command(
                "INSERT INTO products (sku, name, category, list_price_cents) VALUES (@sku, @name, @category, @cents)",
                ("@sku", p.Sku), ("@name", p.Name), ("@category", p.Category), ("@cents", p.Cents));
            cmd.Transaction = transaction;
            cmd.ExecuteNonQuery();
        }

        (string Category, int MinQuantity, int Percent)[] tiers =
        [
            ("Hardware", 10, 5), ("Hardware", 50, 10), ("Hardware", 100, 15),
            ("Software", 5, 10), ("Software", 25, 20),
            ("Services", 10, 5),
            ("Supplies", 20, 5), ("Supplies", 100, 12), ("Supplies", 500, 20),
        ];

        foreach (var t in tiers)
        {
            using var cmd = connection.Command(
                "INSERT INTO discount_tiers (category, min_quantity, discount_percent) VALUES (@category, @min, @percent)",
                ("@category", t.Category), ("@min", t.MinQuantity), ("@percent", t.Percent));
            cmd.Transaction = transaction;
            cmd.ExecuteNonQuery();
        }

        (string OrderId, string CustomerId, string Date, (string Sku, int Quantity)[] Lines)[] orders =
        [
            ("O-0000001", "C-000002", "2026-03-14", [("P-00003", 25), ("P-00008", 40)]),
            ("O-0000002", "C-000003", "2026-06-02", [("P-00001", 4), ("P-00004", 30), ("P-00006", 12)]),
            ("O-0000003", "C-000002", "2026-09-21", [("P-00002", 75)]),
        ];

        foreach (var o in orders)
        {
            using (var cmd = connection.Command(
                "INSERT INTO orders (order_id, customer_id, order_date) VALUES (@id, @customer, @date)",
                ("@id", o.OrderId), ("@customer", o.CustomerId), ("@date", o.Date)))
            {
                cmd.Transaction = transaction;
                cmd.ExecuteNonQuery();
            }

            for (var i = 0; i < o.Lines.Length; i++)
            {
                using var cmd = connection.Command(
                    "INSERT INTO order_lines (order_id, line_number, sku, quantity) VALUES (@order, @number, @sku, @quantity)",
                    ("@order", o.OrderId), ("@number", i + 1), ("@sku", o.Lines[i].Sku), ("@quantity", o.Lines[i].Quantity));
                cmd.Transaction = transaction;
                cmd.ExecuteNonQuery();
            }
        }

        transaction.Commit();
    }
}
