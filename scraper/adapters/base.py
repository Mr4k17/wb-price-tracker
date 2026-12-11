from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, Protocol, runtime_checkable


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class Snapshot:
    ts: str
    price: float
    in_stock: bool
    rating: Optional[float] = None
    old_price: Optional[float] = None

    def as_dict(self) -> dict:
        data = {"ts": self.ts, "price": round(self.price, 2), "in_stock": self.in_stock}
        if self.rating is not None:
            data["rating"] = round(self.rating, 2)
        if self.old_price is not None:
            data["old_price"] = round(self.old_price, 2)
        return data


@dataclass(slots=True)
class FetchResult:
    product_id: str
    title: str
    snapshot: Snapshot
    source: str
    warnings: list[str] = field(default_factory=list)


class AdapterError(Exception):
    pass


@runtime_checkable
class Adapter(Protocol):
    platform: str

    def fetch(self, product: dict) -> FetchResult:
        ...
