"""Governed monthly net-revenue forecasting with holdout backtesting."""

from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass

from analytics.metrics import GOVERNED_LINE_CTE, format_dollars


@dataclass(frozen=True)
class BacktestScore:
    model_name: str
    wape_percent: float
    mae_cents: int
    predictions: dict[str, int]


def load_monthly_net_revenue(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """Return sorted list of (YYYY-MM, net_cents) from the governed line CTE."""
    rows = conn.execute(
        GOVERNED_LINE_CTE
        + """
        SELECT order_month, SUM(net_cents)
        FROM net_lines
        GROUP BY order_month
        ORDER BY order_month ASC
        """
    ).fetchall()
    return [(str(m), int(total)) for m, total in rows]


def _score(
    model_name: str,
    actuals: dict[str, int],
    preds: dict[str, int],
) -> BacktestScore:
    months = sorted(actuals.keys())
    abs_errors = [abs(actuals[m] - preds[m]) for m in months]
    total_actual = sum(actuals[m] for m in months)
    wape = (sum(abs_errors) / total_actual * 100.0) if total_actual > 0 else 0.0
    mae = sum(abs_errors) // len(months) if months else 0
    return BacktestScore(
        model_name=model_name,
        wape_percent=wape,
        mae_cents=mae,
        predictions=preds,
    )


def _fit_linear_trend_seasonal(
    train_series: list[tuple[str, int]],
) -> tuple[float, float, dict[int, float]]:
    """Fit ordinary least-squares linear trend + additive monthly seasonal offsets."""
    n = len(train_series)
    xs = list(range(n))
    ys = [float(v) for _, v in train_series]
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom if denom else 0.0
    intercept = mean_y - slope * mean_x

    residuals_by_month: dict[int, list[float]] = {}
    for idx, (ym, val) in enumerate(train_series):
        month_num = int(ym.split("-")[1])
        trend = intercept + slope * idx
        residuals_by_month.setdefault(month_num, []).append(val - trend)

    seasonal = {
        m: sum(vals) / len(vals) for m, vals in residuals_by_month.items()
    }
    return intercept, slope, seasonal


def run_forecast(
    series: list[tuple[str, int]],
) -> tuple[list[BacktestScore], str, list[tuple[str, int]]]:
    """Backtest on 2026 H2 (2026-07..2026-12) and forecast Q1 2027 (2027-01..2027-03)."""
    by_month = dict(series)
    train = [(m, v) for m, v in series if m <= "2026-06"]
    holdout = [(m, v) for m, v in series if "2026-07" <= m <= "2026-12"]
    actuals = dict(holdout)

    # 1. Seasonal-naive baseline: same month one year earlier
    naive_preds: dict[str, int] = {}
    for m, _ in holdout:
        yr, mo = m.split("-")
        prev_key = f"{int(yr) - 1:04d}-{mo}"
        naive_preds[m] = by_month.get(prev_key, train[-1][1])
    naive_score = _score("seasonal_naive", actuals, naive_preds)

    # 2. Trailing 12-month mean baseline
    trailing_mean = sum(v for _, v in train[-12:]) // min(12, len(train))
    mean_preds = {m: trailing_mean for m, _ in holdout}
    mean_score = _score("trailing_12m_mean", actuals, mean_preds)

    # 3. Linear trend + monthly seasonality
    intercept, slope, seasonal = _fit_linear_trend_seasonal(train)
    ts_preds: dict[str, int] = {}
    for offset, (m, _) in enumerate(holdout):
        idx = len(train) + offset
        mo = int(m.split("-")[1])
        pred = round(intercept + slope * idx + seasonal.get(mo, 0.0))
        ts_preds[m] = max(0, int(pred))
    ts_score = _score("linear_trend_seasonal", actuals, ts_preds)

    scores = [naive_score, mean_score, ts_score]
    best = min(scores, key=lambda s: s.wape_percent)

    # Refit winner on full 2024-01..2026-12 history to forecast Q1 2027
    q1_months = ["2027-01", "2027-02", "2027-03"]
    q1_forecast: list[tuple[str, int]] = []
    if best.model_name == "seasonal_naive":
        for m in q1_months:
            prev_key = f"2026-{m.split('-')[1]}"
            q1_forecast.append((m, by_month[prev_key]))
    elif best.model_name == "trailing_12m_mean":
        full_mean = sum(v for _, v in series[-12:]) // min(12, len(series))
        q1_forecast = [(m, full_mean) for m in q1_months]
    else:
        f_int, f_slope, f_seas = _fit_linear_trend_seasonal(series)
        for offset, m in enumerate(q1_months):
            idx = len(series) + offset
            mo = int(m.split("-")[1])
            pred = max(0, int(round(f_int + f_slope * idx + f_seas.get(mo, 0.0))))
            q1_forecast.append((m, pred))

    return scores, best.model_name, q1_forecast


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run governed monthly revenue forecast.")
    parser.add_argument("--db", default="data/pricinglab.db", help="Path to SQLite database")
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        series = load_monthly_net_revenue(conn)
    finally:
        conn.close()

    scores, winner, q1 = run_forecast(series)

    # Annual totals for trend visibility
    by_year: dict[str, int] = {}
    for ym, val in series:
        yr = ym[:4]
        by_year[yr] = by_year.get(yr, 0) + val

    print("=== Governed Annual Net Revenue ===")
    for yr in sorted(by_year):
        print(f"  {yr}: {format_dollars(by_year[yr])}")

    print("\n=== Holdout Backtest (2026-07 .. 2026-12) ===")
    for s in scores:
        marker = " <-- selected" if s.model_name == winner else ""
        print(
            f"  {s.model_name:<22} WAPE = {s.wape_percent:5.2f}%  "
            f"MAE = {format_dollars(s.mae_cents)}{marker}"
        )

    if winner != "linear_trend_seasonal":
        print(
            "\nNote: linear_trend_seasonal did NOT beat the simpler baseline on holdout. "
            "Do not claim a strong trend or seasonality without statistical support."
        )

    print(f"\n=== Governed Q1 2027 Forecast (using {winner}) ===")
    total_q1 = 0
    for ym, pred in q1:
        total_q1 += pred
        print(f"  {ym}: {format_dollars(pred)}")
    print(f"  Q1 2027 Total: {format_dollars(total_q1)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
