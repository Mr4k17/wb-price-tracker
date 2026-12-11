from __future__ import annotations

import argparse
import json
import logging
import sys
from urllib.parse import urlparse

import httpx

from . import config
from .adapters import wildberries as wb
from .adapters.base import AdapterError

log = logging.getLogger("probe")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnose WB price access from current host")
    parser.add_argument("nm_id", nargs="?", default="137731719")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    nm_id = args.nm_id
    adapter = wb.WildberriesAdapter()
    client = adapter._client
    report: dict = {"nm_id": nm_id, "region": config.DEFAULT_REGION}

    try:
        report["dest"] = wb.resolve_dest(client)
        print(f"[ok] dest = {report['dest']}")
    except Exception as exc:
        report["dest_error"] = str(exc)
        print(f"[fail] dest: {exc}")

    try:
        meta = adapter._fetch_metadata(nm_id)
        report["metadata"] = meta
        print(f"[ok] basket metadata: {meta.get('title', '')[:80]}")
    except Exception as exc:
        report["metadata_error"] = str(exc)
        print(f"[fail] metadata: {exc}")

    for url, extra in wb.CARD_HOSTS:
        params = {"appType": "1", "curr": "rub", "dest": report.get("dest", ""), "spp": "30", "nm": nm_id}
        params.update(extra)
        try:
            r = client.get(url, params=params, timeout=config.HTTP_TIMEOUT)
            host = urlparse(url).hostname
            entry = {"status": r.status_code, "bytes": len(r.content)}
            if r.status_code == 200 and r.content:
                try:
                    entry["parsed"] = wb._parse_products_json(r.json())
                    print(f"[ok] {host} -> {entry['parsed']}")
                except Exception as exc:
                    entry["parse_error"] = str(exc)
                    print(f"[warn] {host} 200 but parse failed: {exc}")
            else:
                print(f"[fail] {host} HTTP {r.status_code}")
            report.setdefault("json_endpoints", []).append({"url": host, **entry})
        except Exception as exc:
            print(f"[fail] {urlparse(url).hostname}: {exc}")
            report.setdefault("json_endpoints", []).append({"url": url, "error": str(exc)})

    if config.RELAY_URL:
        try:
            parsed = adapter._fetch_relay(nm_id, report.get("dest", "-1257786"))
            report["relay"] = parsed
            print(f"[ok] relay -> {parsed}")
        except Exception as exc:
            report["relay_error"] = str(exc)
            print(f"[fail] relay: {exc}")

    if config.USE_PLAYWRIGHT:
        try:
            parsed = adapter._fetch_playwright(nm_id, report.get("dest", "-1257786"), None)
            report["playwright"] = parsed
            print(f"[ok] playwright -> {parsed}")
        except Exception as exc:
            report["playwright_error"] = str(exc)
            print(f"[fail] playwright: {exc}")

    try:
        result = adapter.fetch({"id": nm_id, "platform": "wildberries"})
        report["final"] = {"price": result.snapshot.price, "source": result.source, "in_stock": result.snapshot.in_stock}
        print(f"[ok] fetch succeeded via {result.source}: {result.snapshot.price} RUB")
    except AdapterError as exc:
        report["final_error"] = str(exc)
        print(f"[fail] fetch: {exc}")

    print("\n=== REPORT (json) ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("final") else 1


if __name__ == "__main__":
    sys.exit(main())
