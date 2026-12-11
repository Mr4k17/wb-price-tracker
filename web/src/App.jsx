import React, { useEffect, useMemo, useState } from "react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  ReferenceLine,
} from "recharts";
import { formatDate, historyPoints, loadProducts, money } from "./api.js";

function useHashRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

function scoreClass(score) {
  if (score >= 65) return "score high";
  if (score >= 35) return "score mid";
  return "score low";
}

function PriceChart({ points, threshold, height = 220 }) {
  if (!points.length) return <div className="empty">Нет данных истории</div>;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={points} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
        <XAxis
          dataKey="time"
          type="number"
          domain={["dataMin", "dataMax"]}
          tickFormatter={(v) => new Date(v).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })}
          tick={{ fontSize: 11, fill: "#8a93a6" }}
        />
        <YAxis
          domain={["auto", "auto"]}
          tickFormatter={(v) => `${Math.round(v / 100) / 10}k`}
          tick={{ fontSize: 11, fill: "#8a93a6" }}
          width={44}
        />
        <Tooltip
          labelFormatter={(v) => formatDate(new Date(v).toISOString())}
          formatter={(v) => [money(v), "Цена"]}
          contentStyle={{ background: "#171b26", border: "1px solid #2a3142", borderRadius: 8 }}
        />
        {threshold ? (
          <ReferenceLine y={threshold} stroke="#e0632b" strokeDasharray="4 4" label={{ value: "порог", fill: "#e0632b", fontSize: 10 }} />
        ) : null}
        <Line type="monotone" dataKey="price" stroke="#4f8cff" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

function ProductCard({ product, state }) {
  const points = historyPoints(state);
  const current = state?.current;
  const stats = state?.stats;
  const price = current?.price ?? points.at(-1)?.price;

  return (
    <a className="card" href={`#/p/${product.id}`}>
      <div className="card-top">
        <span className="tags">
          <span className="platform">WB</span>
          {state?.demo ? <span className="demo-badge">демо</span> : null}
        </span>
        {stats ? <span className={scoreClass(stats.score)}>{stats.score}</span> : null}
      </div>
      <div className="card-title">{state?.title || product.title}</div>
      <div className="card-price">
        {money(price)}
        {stats?.verdict ? <span className="verdict">{stats.verdict}</span> : null}
      </div>
      <div className="spark">
        {points.length > 1 ? <PriceChart points={points.slice(-40)} height={64} /> : <span className="muted">мало данных</span>}
      </div>
      <div className="card-foot">
        <span>{stats?.median_90 ? `медиана ${money(stats.median_90)}` : "—"}</span>
        <span>{current?.in_stock === false ? "нет в наличии" : "в наличии"}</span>
      </div>
    </a>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
    </div>
  );
}

function Detail({ product, state }) {
  const points = historyPoints(state);
  const stats = state?.stats;
  const current = state?.current;

  return (
    <div className="detail">
      <a className="back" href="#/">
        ← Все товары
      </a>
      <h1>{state?.title || product.title}</h1>
      {state?.demo ? (
        <div className="demo-note">Демо-данные: история сгенерирована для примера. Реальные цены появятся после подключения источника.</div>
      ) : null}
      <div className="detail-head">
        <div className="big-price">{money(current?.price ?? points.at(-1)?.price)}</div>
        {stats ? <span className={scoreClass(stats.score)}>{stats.score} / 100 · {stats.verdict}</span> : null}
      </div>

      <div className="chart-wrap">
        <PriceChart points={points} threshold={product.threshold} height={280} />
      </div>

      <div className="stats">
        <Stat label="Минимум" value={money(stats?.min)} />
        <Stat label="Медиана 30д" value={money(stats?.median_30)} />
        <Stat label="Медиана 90д" value={money(stats?.median_90)} />
        <Stat label="Скидка к медиане" value={stats ? `${stats.discount_pct}%` : "—"} />
        <Stat label="Порог алерта" value={product.threshold != null ? money(product.threshold) : "—"} />
        <Stat label="Обновлено" value={current ? formatDate(current.ts) : "—"} />
      </div>

      <div className="detail-actions">
        <a className="btn" href={product.url} target="_blank" rel="noreferrer">
          Открыть на Wildberries
        </a>
        <span className="muted">История: {points.length} точек</span>
      </div>
    </div>
  );
}

export default function App() {
  const hash = useHashRoute();
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    loadProducts()
      .then(setItems)
      .catch((e) => setError(e.message));
  }, []);

  const route = useMemo(() => {
    const m = hash.match(/^#\/p\/(.+)$/);
    return m ? { name: "detail", id: m[1] } : { name: "list" };
  }, [hash]);

  if (error) {
    return (
      <div className="page">
        <h1>WB Price Tracker</h1>
        <div className="empty">Не удалось загрузить данные: {error}</div>
      </div>
    );
  }

  if (!items) {
    return (
      <div className="page">
        <div className="empty">Загрузка…</div>
      </div>
    );
  }

  if (route.name === "detail") {
    const item = items.find((x) => String(x.product.id) === route.id);
    if (!item) {
      return (
        <div className="page">
          <a className="back" href="#/">← Все товары</a>
          <div className="empty">Товар не найден</div>
        </div>
      );
    }
    return (
      <div className="page">
        <Detail product={item.product} state={item.state} />
      </div>
    );
  }

  return (
    <div className="page">
      <header className="header">
        <h1>WB Price Tracker</h1>
        <span className="muted">Ульяновск · обновление каждые 6 ч</span>
      </header>
      {items.some(({ state }) => state?.demo) ? (
        <div className="demo-note">Показаны демо-данные: история сгенерирована для примера.</div>
      ) : null}
      <div className="grid">
        {items.map(({ product, state }) => (
          <ProductCard key={product.id} product={product} state={state} />
        ))}
      </div>
      {items.length === 0 ? <div className="empty">Список товаров пуст</div> : null}
    </div>
  );
}
