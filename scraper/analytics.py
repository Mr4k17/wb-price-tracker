from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Iterable, Optional


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def window_prices(history: Iterable[dict], days: int, now: Optional[datetime] = None) -> list[float]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    prices = []
    for item in history:
        try:
            ts = _parse_ts(item["ts"])
        except (KeyError, ValueError):
            continue
        if ts >= cutoff:
            price = item.get("price")
            if isinstance(price, (int, float)):
                prices.append(float(price))
    return prices


def compute_stats(history: list[dict], price: float, in_stock: bool) -> dict:
    all_prices = [float(h["price"]) for h in history if isinstance(h.get("price"), (int, float))]
    p30 = window_prices(history, 30)
    p90 = window_prices(history, 90)

    def med(values: list[float]) -> Optional[float]:
        return round(median(values), 2) if values else None

    med30 = med(p30)
    med90 = med(p90)
    hist_min = round(min(all_prices), 2) if all_prices else None
    baseline = med90 or med30 or (median(all_prices) if all_prices else price)

    discount_pct = round((baseline - price) / baseline * 100, 1) if baseline else 0.0

    if hist_min is not None and baseline and baseline > hist_min:
        proximity = max(0.0, min(1.0, (price - hist_min) / (baseline - hist_min)))
    else:
        proximity = 0.0

    score = 0.0
    if in_stock:
        discount_component = max(0.0, min(100.0, discount_pct)) * 0.7
        proximity_component = (1.0 - proximity) * 30.0
        score = round(max(0.0, min(100.0, discount_component + proximity_component)))

    if not in_stock:
        verdict = "Нет в наличии"
    elif score >= 65:
        verdict = "Брать сейчас"
    elif score >= 35:
        verdict = "Можно подождать"
    else:
        verdict = "Обычная цена"

    return {
        "min": hist_min,
        "median_30": med30,
        "median_90": med90,
        "baseline": round(baseline, 2) if baseline else None,
        "discount_pct": discount_pct,
        "score": int(score),
        "verdict": verdict,
    }
