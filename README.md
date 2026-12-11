# WB Price Tracker

Личный serverless-трекер цен Wildberries: GitHub Actions снимает цены по расписанию, пишет историю в `data/*.json`, статический сайт на GitHub Pages строит графики и buy-score, падения цены приходят в Telegram.

## Статус и важное ограничение

MVP-архитектура готова и задеплоена, но **WB блокирует облачные IP на уровне edge** — прове��ено и локально, и на GitHub Actions:

| Проверка | Локально | GitHub Actions |
|---|---|---|
| `card.wb.ru/cards/*/detail` | `403` | `403` |
| `www.wildberries.ru` (страница) | `498` | `498` (Playwright, `doc_status=498`) |
| `card.json` на `wbbasket.ru` | `200` | `200` (название товара) |
| geo-эндпоинт | `200` | `200` (регион → `dest`) |

Playwright с реальным Chromium получает ту же анти-бот страницу `498`, а in-page `fetch` к `card.wb.ru` падает (`TypeError: Failed to fetch`). Вывод: **цена с датацентрового IP не добывается никаким из бесплатных способов**. Нужен исходящий IP жилого/мобильного провайдера.

Варианты, как включить сбор цен (адаптер менять не нужно):

1. **Резидентный прокси** — задать секрет `WB_PROXY_URL` (`http://user:pass@host:port`), он используется и в `httpx`, и в Playwright. Самый простой путь; трафик трекера мизерный, прокси дешёвый.
2. **Self-hosted GitHub runner** на домашнем ПК/Raspberry Pi/Android (Termux) с жилым IP — бесплатно. Workflow переключается на `runs-on: [self-hosted]`.
3. **Сторонний API цен WB** — добавить как ещё один адаптер (`scraper/adapters/`), оркестратор не трогается.

Проверить доступ с текущего хоста: workflow **Probe WB access**. Если у вас есть прокси — добавьте `WB_PROXY_URL` и перезапустите Probe: в логе должно появиться `doc_status=200`.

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
  scrape-selfhosted.yml  cron 6 ч на self-hosted (жилой IP, без браузера)
  scrape.yml             ручной запуск на облаке (нужен прокси)
  probe-selfhosted.yml   диагностика на self-hosted
  probe.yml              диагностика на облаке
  pages.yml              сборка и деплой сайта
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

## Демо-данные

Чтобы посмотреть сайт до подключения источника цен, в `data/` лежит сгенерированная история с флагом `"demo": true` (на карточках бейдж «демо»). Пересоздать: `python scripts/make-demo-data.py`. Удалить: `git rm data/<nmId>.json` (кроме `data/products.json`). При первом успешном реальном сборе скрапер сам очищает демо-историю товара.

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
5. Настройте self-hosted runner (ниже) и запустите **Probe WB (self-hosted)**.
6. Запустите **Scrape WB (self-hosted / local IP)** (можно с `dry_run=true`).
7. Сайт появится на `https://<user>.github.io/<repo>/`.

## Self-hosted runner (режим по умолчанию)

Цены снимаются на машине с жилым/мобильным IP — там `card.wb.ru` доступен, браузер не нужен.

1. **Settings → Actions → Runners → New self-hosted runner** (Linux), скопируйте команды оттуда.
2. На машине (нужны `python3.11` и `git`):
   ```bash
   mkdir actions-runner && cd actions-runner
   curl -o actions-runner-linux-x64.tar.gz -L <URL из GitHub>
   tar xzf actions-runner-linux-x64.tar.gz
   ./config.sh --url https://github.com/Mr4k17/wb-price-tracker \
       --token <TOKEN> --labels wb --name wb-local
   ./run.sh          # или: ./svc.sh install && ./svc.sh start
   ```
3. Запустите **Probe WB (self-hosted)** — ждём `[ok] fetch succeeded via json`.
4. Дальше **Scrape WB (self-hosted / local IP)** идёт по cron каждые 6 ч и коммитит `data/`.

Android/Termux: `pkg install python git`, затем те же шаги; label `wb`.

Облачный **Scrape Wildberries prices** оставлен ручным (`workflow_dispatch`): при заданном `WB_PROXY_URL` он заработает и без runner.

Если цены с раннера недоступны — задайте `WB_PROXY_URL` (residential proxy). Адаптер использует его и в HTTP, и в Playwright.

## Termux: быстрый тест парсера

На телефоне (Termux ходит в сеть напрямую, часто с жилого/мобильного IP):

```bash
pkg update -y && pkg install -y python git curl
git clone https://github.com/Mr4k17/wb-price-tracker ~/wb-price-tracker
bash ~/wb-price-tracker/scripts/termux-test.sh
```

Скрипт ставит `httpx` (браузер не нужен), показывает публичный IP, гоняет `scraper.probe` и `scraper.main --dry-run` (без записи и алертов) и печатает вердикт: цены доступны с этой сети или нет. Можно передать свой `nmId`: `bash scripts/termux-test.sh 175583381`.

## Бесплатный релей (без платного прокси)

Если нет резидентного прокси, можно поднять бесплатный релей на своём аккаунте: он запрашивает `card.wb.ru` и отдаёт JSON, а GitHub Actions вызывает его. Код лежит в `relay/`.

**Вариант 1 — Google Apps Script (бесплатно, без карты):**
1. Открой script.google.com → новый проект → вставь `relay/apps-script.js`.
2. `Deploy` → `New deployment` → тип `Web app`, `Execute as: Me`, `Who has access: Anyone`.
3. Скопируй URL, заканчивающийся на `/exec`.
4. Добавь секрет `WB_RELAY_URL` = этот URL (и `WB_RELAY_KEY`, если задал его в скрипте).
5. Запусти **Probe WB access** и смотри `[ok] relay -> {...}`.

**Вариант 2 — Cloudflare Worker (бесплатно, 100k запросов/день):**
1. dash.cloudflare.com → Workers & Pages → Create Worker → вставь `relay/cloudflare-worker.js`.
2. Deploy, скопируй URL.
3. Добавь секрет `WB_RELAY_URL` = этот URL.
4. Запусти **Probe WB access**.

Важно: WB может блокировать и эти IP (Cloudflare/Google). Probe покажет: `[ok] relay` — работает, `[fail] relay` — egress заблокирован, пробуй второй вариант или домашний runner.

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
