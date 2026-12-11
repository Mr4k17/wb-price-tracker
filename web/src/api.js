const BASE = import.meta.env.BASE_URL;

export function money(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${Math.round(Number(value)).toLocaleString("ru-RU")} ₽`;
}

export function formatDate(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  return d.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function getJson(path) {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status} for ${path}`);
  return res.json();
}

export async function loadProducts() {
  const products = await getJson("data/products.json");
  const enriched = await Promise.all(
    products.map(async (product) => {
      const id = String(product.id);
      let state = null;
      try {
        state = await getJson(`data/${id}.json`);
      } catch {
        state = null;
      }
      return { product, state };
    })
  );
  return enriched;
}

export function historyPoints(state) {
  if (!state || !Array.isArray(state.history)) return [];
  return state.history
    .map((h) => ({ ts: h.ts, price: Number(h.price), time: new Date(h.ts).getTime() }))
    .filter((h) => Number.isFinite(h.price))
    .sort((a, b) => a.time - b.time);
}
