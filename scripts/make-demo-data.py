#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scraper import analytics, config  # noqa: E402

BASE_PRICES = {
    "137731719": 890,
    "184777219": 15400,
    "175583381": 1290,
    "199389613": 740,
    "206866888": 3990,
}

SCENARIOS = {
    "137731719": (0.20, True),
    "184777219": (0.28, True),
    "175583381": (0.34, True),
    "199389613": (0.15, False),
    "206866888": (0.08, True),
}


def build_history(nm_id: str, base: float, rng: random.Random, recent_dip: float, last_in_stock: bool) -> list[dict]:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    history = []
    days = 120
    for i in range(days, -1, -1):
        ts = now - timedelta(days=i)
        wave = math.sin(i / 11.0) * 0.06
        noise = rng.uniform(-0.02, 0.02)
        dip = 0.0
        if i <= 4:
            dip = -recent_dip
        elif 30 <= i <= 36:
            dip = -0.08
        price = max(50, round(base * (1 + wave + noise + dip)))
        in_stock = rng.random() > 0.05
        if i == 0:
            in_stock = last_in_stock
        rating = round(rng.uniform(4.2, 4.9), 1)
        history.append({
            "ts": ts.isoformat().replace("+00:00", "Z"),
            "price": price,
            "in_stock": in_stock,
            "rating": rating,
        })
    return history


def main() -> None:
    rng = random.Random(42)
    with open(config.PRODUCTS_FILE, "r", encoding="utf-8") as fh:
        products = json.load(fh)
    os.makedirs(config.DATA_DIR, exist_ok=True)
    for product in products:
        nm_id = str(product["id"])
        base = BASE_PRICES.get(nm_id, 1000)
        recent_dip, last_in_stock = SCENARIOS.get(nm_id, (0.15, True))
        history = build_history(nm_id, base, rng, recent_dip, last_in_stock)
        last = history[-1]
        stats = analytics.compute_stats(history, float(last["price"]), bool(last["in_stock"]))
        state = {
            "id": nm_id,
            "platform": product.get("platform", "wildberries"),
            "title": product.get("title") or f"WB {nm_id}",
            "currency": "RUB",
            "url": product.get("url", ""),
            "demo": True,
            "current": {**last, "source": "demo"},
            "stats": stats,
            "alerts": {"last_price": None, "last_ts": None, "last_min": None},
            "history": history,
        }
        path = os.path.join(config.DATA_DIR, f"{nm_id}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print(f"demo: {nm_id} {len(history)} точек, цена {last['price']}, score {stats['score']}, {stats['verdict']}")


if __name__ == "__main__":
    main()
