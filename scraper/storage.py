from __future__ import annotations

import json
import os
import tempfile
from typing import Optional

from . import config


def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def load_products() -> list[dict]:
    products = _read_json(config.PRODUCTS_FILE, [])
    if not isinstance(products, list):
        raise ValueError("data/products.json must contain a list")
    return products


def state_path(nm_id: str) -> str:
    return os.path.join(config.DATA_DIR, f"{nm_id}.json")


def load_state(nm_id: str) -> Optional[dict]:
    return _read_json(state_path(nm_id), None)


def save_state(nm_id: str, state: dict) -> None:
    _write_json(state_path(nm_id), state)


def upsert_snapshot(state: dict, snapshot: dict) -> bool:
    history = state.setdefault("history", [])
    changed = True
    if history:
        last = history[-1]
        changed = last.get("price") != snapshot.get("price") or last.get("in_stock") != snapshot.get("in_stock")
    if changed:
        history.append(snapshot)
    return changed


def new_state(nm_id: str, product: dict) -> dict:
    return {
        "id": nm_id,
        "platform": product.get("platform", "wildberries"),
        "title": product.get("title") or f"WB {nm_id}",
        "currency": "RUB",
        "url": product.get("url", ""),
        "current": None,
        "stats": None,
        "alerts": {"last_price": None, "last_ts": None, "last_min": None},
        "history": [],
    }
