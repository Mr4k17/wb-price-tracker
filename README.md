# WB Price Tracker

Личный serverless-трекер цен Wildberries: GitHub Actions снимает цены по расписанию, пишет историю в `data/*.json`, статический сайт на GitHub Pages строит графики и buy-score, падения цены приходят в Telegram.

## Статус и важное ограничение

MVP-архитектура готова, но **WB режет доступ к эндпоинту цен (`card.wb.ru`) с датацентровых IP**:

| Проверка | Результат |
|---|---|
| `card.wb.ru/cards/*/detail` | `403` (анти-бот) |
| `search.wb.ru` | `403` |
| `www.wildberries.ru` | `498` (JS-челлендж) |
| `card.json` на `wbbasket.ru` | `200` (название товара) |
| geo-эндпоинт | `200` (регион → `dest`) |

Поэтому адаптер многослойный: **JSON → Playwright (реальный Chromium) → metadata**. На GitHub Actions браузер может пройти JS-челлендж, но IP-фильтр Azure всё равно может блокировать. Первый шаг после заливки — запустить workflow **Probe WB access** и посмотреть, что получится с раннера.

Если Playwright не поможет — варианты: прокси (`WB_PROXY_URL`), self-hosted runner, сторонний API. Адаптер изолирован, менять придётся только его.

## Архитектура

```
GitHub Actions (каждые 6 ч)
  └─ Python: scraper.main
       ├─ adapter: geo dest → card.wb.ru JSON → Playwright → metadata
       ├─ data/<nmId>.json  (история, дедуп по цене/наличию)
       └─ при пороге / новом минимуме → Telegram Bot API

GitHub Pages
  └─ Vite + React + Recharts ← data/*.json
```

## Структура

```
scraper/
  main.py              оркестратор
  config.py            env + регион (Ульяновск по умолчанию)
  analytics.py         медианы 30/90, минимум, buy-score
  storage.py           чтение/запись data/*.json + дедуп
  notify.py            Telegram
  probe.py             диагностика доступа к WB
  adapters/
    base.py            Snapshot / FetchResult / Adapter
    wildberries.py     geo, basket, JSON-эндпоинты, Playwright
data/
  products.json        отслеживаемые товары + пороги
  <nmId>.json          история
web/                   статический сайт (Vite + React)
.github/workflows/
  scrape.yml           cron + ручной запуск + коммит data
  probe.yml            ручная диагностика
  pages.yml            сборка и деплой сайта
```

## Локальный запуск

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m playwright install --with-deps chromium   # для fallback

cp .env.example .env        # заполнить токены при необходимости
export $(grep -v '^#' .env | xargs)

python -m scraper.probe 137731719     # диагностика доступа
python -m scraper.main --dry-run      # без записи и без алертов
python -m scraper.main                # запись data/*.json + алерты
```

Сайт локально:

```bash
cd web
npm install
mkdir -p public && cp -r ../data public/data
npm run dev
```

## Добавить товар

1. Узнайте `nmId` из ссылки: `https://www.wildberries.ru/catalog/<nmId>/detail.aspx`.
2. Добавьте запись в `data/products.json`:

```json
{
  "id": "137731719",
  "platform": "wildberries",
  "url": "https://www.wildberries.ru/catalog/137731719/detail.aspx",
  "title": "Название",
  "threshold": 1990,
  "alert_on_historical_min": true,
  "added_at": "2026-12-11T00:00:00Z"
}
```

3. Запустите workflow **Scrape Wildberries prices** вручную.

`threshold: null` — алерт по порогу отключён, но новый исторический минимум продолжит триггерить.

## Формат истории

```json
{
  "id": "137731719",
  "platform": "wildberries",
  "title": "Название",
  "currency": "RUB",
  "url": "https://www.wildberries.ru/catalog/137731719/detail.aspx",
  "current": { "ts": "2026-12-11T06:00:00Z", "price": 2490, "in_stock": true, "rating": 4.7, "source": "json" },
  "stats": { "min": 2290, "median_30": 2600, "median_90": 2700, "baseline": 2700, "discount_pct": 7.8, "score": 41, "verdict": "Можно подождать" },
  "alerts": { "last_price": 2490, "last_ts": "2026-12-11T06:00:00Z", "last_min": 2290 },
  "history": [ { "ts": "2026-12-11T06:00:00Z", "price": 2490, "in_stock": true, "rating": 4.7 } ]
}
```

Снапшот добавляется только если изменились цена или наличие.

## GitHub: настройка

1. Создайте **публичный** репозиторий и запушьте проект.
2. **Settings → Secrets and variables → Actions → Secrets**: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (и опционально `WB_PROXY_URL`).
3. **Variables** (опционально, регион): `WB_REGION_NAME=Ульяновск`, `WB_REGION_LAT=54.3142`, `WB_REGION_LON=48.4031`.
4. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
5. Запустите **Probe WB access** — проверить, видит ли раннер цены.
6. Запустите **Scrape Wildberries prices** (можно с `dry_run=true`).
7. Сайт появится на `https://<user>.github.io/<repo>/`.

Если цены с раннера недоступны — задайте `WB_PROXY_URL` (residential proxy). Адаптер использует его и в HTTP, и в Playwright.

## Алерты

- Цена `<= threshold` (если `in_stock`).
- Новый исторический минимум при `alert_on_historical_min: true`.
- Антиспам: повторно по той же цене не шлём (`alerts.last_price`).
- Если отправка Telegram не удалась, алерт повторится на следующем запуске (состояние не помечается).

## Buy-score

- Baseline — медиана за 90 дней (fallback 30 дней / всё).
- Скор = 70% от скидки к медиане + 30% от близости к историческому минимуму.
- Вердикты: «Брать сейчас» (≥65), «Можно подождать» (≥35), «Обычная цена».
- Нет в наличии → «Нет в наличии», score 0.

## Ограничения

- Парсинг витрин нарушает ToS площадок; коммерческое использование — только через официальные API.
- Эндпоинты и анти-бот WB нестабильны: всё изолировано в `scraper/adapters/wildberries.py`.
- Публичный репозиторий = публичный вишлист. Для приватности — приватный репо или Supabase.
- Ozon / Яндекс Маркет почти наверняка потребуют прокси/сторонний API (следующие фазы).
- Лимит GitHub Actions: 2000 мин/мес; 4 запуска/сутки с Playwright укладываются с запасом.
