const UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";

export default {
  async fetch(request, env) {
    const reqUrl = new URL(request.url);
    const target = reqUrl.searchParams.get("url");
    const key = reqUrl.searchParams.get("key");

    if (env.RELAY_KEY && key !== env.RELAY_KEY) {
      return new Response("forbidden", { status: 403 });
    }
    if (!target || !/^https:\/\/(card|u-card)\.wb\.ru\/cards\//.test(target)) {
      return new Response("bad target", { status: 400 });
    }

    const upstream = await fetch(target, {
      headers: {
        "User-Agent": UA,
        Accept: "application/json, text/plain, */*",
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        Origin: "https://www.wildberries.ru",
        Referer: "https://www.wildberries.ru/",
      },
    });

    const body = await upstream.text();
    return new Response(body, {
      status: upstream.status,
      headers: {
        "content-type": "application/json; charset=utf-8",
        "access-control-allow-origin": "*",
      },
    });
  },
};
