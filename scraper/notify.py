from __future__ import annotations

import logging

import httpx

from . import config

log = logging.getLogger(__name__)


def telegram_configured() -> bool:
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)


def _fmt_money(value) -> str:
    try:
        return f"{int(round(float(value))):,}".replace(",", " ") + " ₽"
    except (TypeError, ValueError):
        return "—"


def build_alert_message(title: str, price: float, product: dict, state: dict, reason: str) -> str:
    lines = [f"*{title}*", ""]
    if reason == "threshold":
        lines.append(f"Цена упала до *{_fmt_money(price)}*")
        if product.get("threshold") is not None:
            lines.append(f"Порог: {_fmt_money(product['threshold'])}")
    elif reason == "historical_min":
        lines.append(f"Новый исторический минимум: *{_fmt_money(price)}*")
    else:
        lines.append(f"Текущая цена: *{_fmt_money(price)}*")

    stats = state.get("stats") or {}
    if stats.get("median_90"):
        lines.append(f"Медиана 90д: {_fmt_money(stats['median_90'])}")
    if stats.get("min") is not None:
        lines.append(f"Минимум: {_fmt_money(stats['min'])}")

    url = state.get("url") or product.get("url")
    if url:
        lines.extend(["", url])
    return "\n".join(lines)


def send_telegram(text: str) -> bool:
    if not telegram_configured():
        log.warning("telegram not configured, skip alert")
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False,
    }
    try:
        r = httpx.post(url, json=payload, timeout=20)
        if r.status_code != 200:
            log.error("telegram HTTP %s: %s", r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as exc:
        log.error("telegram send failed: %s", exc)
        return False
