from __future__ import annotations

import argparse
import logging
import sys
from typing import Optional

from . import analytics, config, notify, storage
from .adapters.base import AdapterError
from .adapters.wildberries import WildberriesAdapter

log = logging.getLogger("scraper")

ADAPTERS = {
    "wildberries": WildberriesAdapter,
}


def get_adapter(platform: str):
    cls = ADAPTERS.get(platform)
    if not cls:
        raise AdapterError(f"unsupported platform: {platform}")
    return cls()


def _prev_min(history: list[dict]) -> Optional[float]:
    prices = [float(h["price"]) for h in history if isinstance(h.get("price"), (int, float))]
    return min(prices) if prices else None


def process_product(adapter, product: dict, dry_run: bool) -> dict:
    result = adapter.fetch(product)
    nm_id = result.product_id

    state = storage.load_state(nm_id) or storage.new_state(nm_id, product)
    if state.get("demo"):
        state["history"] = []
        state.pop("demo", None)
    state["title"] = product.get("title") or result.title or state.get("title")
    state["url"] = product.get("url") or state.get("url")
    state["platform"] = product.get("platform", "wildberries")

    prev_min = _prev_min(state.get("history", []))
    snapshot = result.snapshot.as_dict()
    changed = storage.upsert_snapshot(state, snapshot)

    history = state.get("history", [])
    stats = analytics.compute_stats(history, result.snapshot.price, result.snapshot.in_stock)
    state["current"] = {**snapshot, "source": result.source}
    state["stats"] = stats

    alerts = state.setdefault("alerts", {"last_price": None, "last_ts": None, "last_min": None})
    reason = None
    price = result.snapshot.price
    if result.snapshot.in_stock:
        threshold = product.get("threshold")
        if threshold is not None and price <= float(threshold):
            reason = "threshold"
        elif (
            product.get("alert_on_historical_min", True)
            and prev_min is not None
            and price < prev_min
        ):
            reason = "historical_min"

    alerted = False
    if reason and alerts.get("last_price") != price:
        message = notify.build_alert_message(state["title"], price, product, state, reason)
        if dry_run:
            log.info("[dry-run] alert (%s): %s", reason, message.replace("\n", " | "))
            alerted = True
        else:
            alerted = notify.send_telegram(message)
        if alerted:
            alerts["last_price"] = price
            alerts["last_ts"] = snapshot["ts"]
            alerts["last_min"] = stats.get("min")

    state["alerts"] = alerts

    if not dry_run:
        storage.save_state(nm_id, state)

    log.info(
        "%s [%s] price=%s in_stock=%s score=%s verdict=%s changed=%s source=%s",
        nm_id, state["title"][:40], price, result.snapshot.in_stock,
        stats["score"], stats["verdict"], changed, result.source,
    )
    for warning in result.warnings:
        log.warning("%s: %s", nm_id, warning)

    return {
        "id": nm_id,
        "price": price,
        "in_stock": result.snapshot.in_stock,
        "score": stats["score"],
        "verdict": stats["verdict"],
        "source": result.source,
        "alerted": alerted,
        "changed": changed,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Wildberries price tracker scraper")
    parser.add_argument("--dry-run", action="store_true", help="fetch but do not write or alert")
    parser.add_argument("--limit", type=int, default=None, help="process only first N products")
    parser.add_argument("--only", default=None, help="process a single product id")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    products = storage.load_products()
    if args.only:
        products = [p for p in products if str(p.get("id")) == str(args.only)]
    if args.limit:
        products = products[: args.limit]

    if not products:
        log.warning("no products to process")
        return 0

    results = []
    failures = 0
    for product in products:
        platform = product.get("platform", "wildberries")
        try:
            adapter = get_adapter(platform)
            results.append(process_product(adapter, product, args.dry_run))
        except AdapterError as exc:
            failures += 1
            log.error("FAILED %s: %s", product.get("id"), exc)
        except Exception as exc:
            failures += 1
            log.exception("UNEXPECTED %s: %s", product.get("id"), exc)

    ok = len(results)
    log.info("done: ok=%d failed=%d dry_run=%s", ok, failures, args.dry_run)
    if ok == 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
