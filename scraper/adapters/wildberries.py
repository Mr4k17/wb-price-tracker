from __future__ import annotations

import json
import logging
import re
import time
from typing import Optional
from urllib.parse import urlparse, parse_qs

import httpx

from .. import config
from .base import AdapterError, FetchResult, Snapshot, utc_now_iso

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

CARD_HOSTS = [
    ("https://card.wb.ru/cards/v1/detail", {}),
    ("https://card.wb.ru/cards/v2/detail", {"hide_dtype": "13"}),
    ("https://card.wb.ru/cards/v4/detail", {"hide_dtype": "13", "ab_testing": "false"}),
    ("https://u-card.wb.ru/cards/v4/detail", {"hide_dtype": "13"}),
]

BASKET_RANGES = [
    (143, 1), (287, 2), (431, 3), (719, 4), (1007, 5), (1061, 6), (1115, 7),
    (1169, 8), (1313, 9), (1601, 10), (1655, 11), (1919, 12), (2045, 13),
    (2189, 14), (2405, 15), (2621, 16), (2837, 17), (3053, 18), (3269, 19),
    (3485, 20), (3701, 21), (3917, 22), (4133, 23), (4349, 24), (4565, 25),
    (4877, 26), (5189, 27), (5501, 28), (5813, 29), (6125, 30),
]


def extract_nm_id(product: dict) -> str:
    raw_id = str(product.get("id") or "").strip()
    if raw_id.isdigit():
        return raw_id
    url = str(product.get("url") or "")
    m = re.search(r"/catalog/(\d+)", url)
    if m:
        return m.group(1)
    m = re.search(r"(\d{6,})", url)
    if m:
        return m.group(1)
    raise AdapterError(f"cannot extract nmId from product: {product!r}")


def _headers() -> dict:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        "Origin": "https://www.wildberries.ru",
        "Referer": "https://www.wildberries.ru/",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }


_dest_cache: Optional[str] = None


def resolve_dest(client: httpx.Client) -> str:
    global _dest_cache
    if config.DEFAULT_DEST:
        return config.DEFAULT_DEST
    if _dest_cache:
        return _dest_cache
    region = config.DEFAULT_REGION
    url = "https://user-geo-data.wildberries.ru/get-geo-info"
    params = {
        "currency": "RUB",
        "latitude": region["latitude"],
        "longitude": region["longitude"],
        "locale": "ru",
    }
    try:
        r = client.get(url, params=params, headers=_headers(), timeout=config.HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        dest = str(data.get("dest") or "").strip()
        if not dest:
            xinfo = parse_qs(str(data.get("xinfo") or ""))
            dest = (xinfo.get("dest") or [""])[0]
        if not dest:
            raise ValueError("empty dest")
        _dest_cache = dest
        log.info("resolved WB dest=%s for %s", dest, region["name"])
        return dest
    except Exception as exc:
        log.warning("geo resolve failed (%s), falling back to -1257786 (Moscow)", exc)
        _dest_cache = "-1257786"
        return _dest_cache


def basket_host(nm_id: str) -> str:
    vol = int(nm_id) // 100000
    for limit, num in BASKET_RANGES:
        if vol <= limit:
            return f"basket-{num:02d}.wbbasket.ru"
    return "basket-30.wbbasket.ru"


def basket_card_url(nm_id: str) -> str:
    vol = int(nm_id) // 100000
    part = int(nm_id) // 1000
    return f"https://{basket_host(nm_id)}/vol{vol}/part{part}/{nm_id}/info/ru/card.json"


def _to_rub(value) -> Optional[float]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num <= 0:
        return None
    return num / 100.0


def _parse_products_json(payload: dict) -> dict:
    products = (payload.get("data") or {}).get("products") or payload.get("products") or []
    if not products:
        raise AdapterError("no products in WB json")
    p = products[0]

    price = None
    old_price = None
    for key in ("salePriceU", "salePrice", "priceU"):
        price = _to_rub(p.get(key))
        if price:
            break
    if not price:
        for size in p.get("sizes") or []:
            pr = size.get("price") or {}
            price = _to_rub(pr.get("product") or pr.get("total"))
            old_price = _to_rub(pr.get("basic"))
            if price:
                break
    if not price:
        raise AdapterError("price not found in WB json")

    if not old_price:
        old_price = _to_rub(p.get("priceU") or p.get("basicPriceU"))
    if old_price and old_price <= price:
        old_price = None

    in_stock = bool(p.get("totalQuantity") and p["totalQuantity"] > 0)
    if not in_stock:
        for size in p.get("sizes") or []:
            for stock in size.get("stocks") or []:
                if (stock.get("qty") or 0) > 0:
                    in_stock = True
                    break
    if not in_stock and "totalQuantity" not in p:
        in_stock = bool(p.get("sizes"))

    rating = p.get("reviewRating") or p.get("rating") or (p.get("reviewRating") if p.get("reviewRating") else None)
    try:
        rating = float(rating) if rating is not None else None
    except (TypeError, ValueError):
        rating = None

    return {
        "price": price,
        "old_price": old_price,
        "in_stock": in_stock,
        "rating": rating,
    }


class WildberriesAdapter:
    platform = "wildberries"

    def __init__(self) -> None:
        self._client = httpx.Client(
            headers=_headers(),
            timeout=config.HTTP_TIMEOUT,
            follow_redirects=True,
            proxy=config.PROXY_URL,
        )

    def fetch(self, product: dict) -> FetchResult:
        nm_id = extract_nm_id(product)
        warnings: list[str] = []
        dest = resolve_dest(self._client)
        title = str(product.get("title") or "").strip()

        metadata = self._fetch_metadata(nm_id)
        if metadata.get("title"):
            title = title or metadata["title"]

        errors: list[str] = []
        if config.RELAY_URL:
            try:
                parsed = self._fetch_relay(nm_id, dest)
                return self._build(product, nm_id, title, parsed, "relay", warnings)
            except Exception as exc:
                errors.append(f"relay: {exc}")

        for attempt in range(1, config.MAX_RETRIES + 1):
            try:
                parsed = self._fetch_json(nm_id, dest)
                return self._build(product, nm_id, title, parsed, "json", warnings)
            except AdapterError as exc:
                errors.append(f"json#{attempt}: {exc}")
                if attempt < config.MAX_RETRIES:
                    time.sleep(min(2 ** attempt, 8))

        if config.USE_PLAYWRIGHT:
            try:
                parsed = self._fetch_playwright(nm_id, dest, product.get("url"))
                return self._build(product, nm_id, title, parsed, "playwright", warnings)
            except Exception as exc:
                errors.append(f"playwright: {exc}")

        raise AdapterError("; ".join(errors) or "unknown WB error")

    def _build(self, product: dict, nm_id: str, title: str, parsed: dict, source: str, warnings: list[str]) -> FetchResult:
        snap = Snapshot(
            ts=utc_now_iso(),
            price=parsed["price"],
            in_stock=bool(parsed["in_stock"]),
            rating=parsed.get("rating"),
            old_price=parsed.get("old_price"),
        )
        return FetchResult(
            product_id=nm_id,
            title=title or f"WB {nm_id}",
            snapshot=snap,
            source=source,
            warnings=warnings,
        )

    def _fetch_relay(self, nm_id: str, dest: str) -> dict:
        if not config.RELAY_URL:
            raise AdapterError("relay not configured")
        card_url = self._detail_url(nm_id, dest)
        params = {"url": card_url}
        if config.RELAY_KEY:
            params["key"] = config.RELAY_KEY
        r = self._client.get(config.RELAY_URL, params=params, timeout=config.HTTP_TIMEOUT + 20)
        if r.status_code != 200 or not r.content:
            raise AdapterError(f"relay HTTP {r.status_code}")
        data = r.json()
        if isinstance(data, str):
            data = json.loads(data)
        return _parse_products_json(data)

    def _fetch_json(self, nm_id: str, dest: str) -> dict:
        last_exc: Optional[Exception] = None
        for url, extra in CARD_HOSTS:
            params = {"appType": "1", "curr": "rub", "dest": dest, "spp": "30", "nm": nm_id}
            params.update(extra)
            try:
                r = self._client.get(url, params=params)
                if r.status_code == 200 and r.content:
                    return _parse_products_json(r.json())
                last_exc = AdapterError(f"{urlparse(url).hostname} HTTP {r.status_code}")
            except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
                last_exc = exc
        raise AdapterError(f"all json endpoints failed: {last_exc}")

    def _fetch_metadata(self, nm_id: str) -> dict:
        try:
            r = self._client.get(basket_card_url(nm_id))
            if r.status_code == 200 and r.content:
                data = r.json()
                return {
                    "title": data.get("imt_name") or data.get("subj_name") or "",
                }
        except (httpx.HTTPError, ValueError) as exc:
            log.debug("metadata fetch failed for %s: %s", nm_id, exc)
        return {}

    def _detail_url(self, nm_id: str, dest: str) -> str:
        return (
            "https://card.wb.ru/cards/v1/detail?"
            f"appType=1&curr=rub&dest={dest}&spp=30&nm={nm_id}"
        )

    def _fetch_playwright(self, nm_id: str, dest: str, url: Optional[str]) -> dict:
        try:
            from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
        except ImportError as exc:
            raise AdapterError("playwright not installed") from exc

        target = url or f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"
        detail = self._detail_url(nm_id, dest)
        captured: dict = {}

        def on_response(resp):
            if "detail" in resp.url and ("card.wb.ru" in resp.url or "u-card.wb.ru" in resp.url) and not captured.get("json"):
                try:
                    if resp.status == 200:
                        captured["json"] = resp.json()
                except Exception:
                    pass

        launch_args = [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--disable-blink-features=AutomationControlled",
        ]
        proxy = {"server": config.PROXY_URL} if config.PROXY_URL else None
        price_selector = (
            "ins.price-block__final-price, .price-block__final-price, "
            "[class*='final-price'], [class*='PriceBlock'], [data-testid*='price']"
        )

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=launch_args, proxy=proxy)
            context = browser.new_context(
                user_agent=USER_AGENT,
                locale="ru-RU",
                viewport={"width": 1280, "height": 900},
                extra_http_headers={"Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8"},
            )
            context.add_init_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
            )
            page = context.new_page()
            page.on("response", on_response)
            try:
                resp = page.goto(target, wait_until="domcontentloaded", timeout=config.PLAYWRIGHT_TIMEOUT_MS)
                doc_status = resp.status if resp else None
                log.info("playwright: doc_status=%s url=%s", doc_status, page.url)
                try:
                    page.wait_for_selector(price_selector, timeout=15000)
                except PWTimeout:
                    log.info("playwright: price selector not found after 15s")
                log.info("playwright: title=%r body_len=%d", page.title(), len(page.content() or ""))

                if not captured.get("json"):
                    try:
                        result = page.evaluate(
                            """async (u) => { const r = await fetch(u, {credentials:'include'});
                               return {status: r.status, text: await r.text()}; }""",
                            detail,
                        )
                        body = (result or {}).get("text") or ""
                        log.info("playwright: in-page fetch status=%s body=%r", (result or {}).get("status"), body[:160])
                        if (result or {}).get("status") == 200 and body:
                            captured["json"] = json.loads(body)
                    except Exception as exc:
                        log.info("playwright: in-page fetch failed: %s", exc)
                if not captured.get("json"):
                    dom = self._extract_from_dom(page)
                    if dom:
                        return dom
            finally:
                context.close()
                browser.close()

        if captured.get("json"):
            return _parse_products_json(captured["json"])
        raise AdapterError("playwright: price not captured")

    def _extract_from_dom(self, page) -> Optional[dict]:
        selectors = [
            "ins.price-block__final-price",
            ".price-block__final-price",
            "[class*='final-price']",
            "[class*='priceBlockFinalPrice']",
            "[data-testid*='price']",
        ]
        for sel in selectors:
            try:
                el = page.query_selector(sel)
                if not el:
                    continue
                text = el.inner_text() or ""
                m = re.search(r"([\d\s\u00a0]{2,})\s*[₽р]", text)
                if m:
                    digits = re.sub(r"[^\d]", "", m.group(1))
                    if digits:
                        price = float(digits)
                        return {"price": price, "old_price": None, "in_stock": True, "rating": None}
            except Exception:
                continue
        return None
