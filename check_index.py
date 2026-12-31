"""Run a read-only check on a feature branch, without publishing market results."""
import markets as m

symbol, kind, currency = m.QUOTES["kospi200"]
for host, params in [
        ("query1", "range=1d&interval=5m"),
        ("query1", "range=5d&interval=5m"),
        ("query1", "range=5d&interval=1d"),
        ("query2", "range=1d&interval=5m")]:
    url = f"https://{host}.finance.yahoo.com/v8/finance/chart/%5EKS200?{params}"
    try:
        meta = m.json.loads(m.read(url))["chart"]["result"][0]["meta"]
        stamp = m.datetime.fromtimestamp(meta["regularMarketTime"], m.UTC)
        age = (m.datetime.now(m.UTC) - stamp).total_seconds()
        price = meta.get("regularMarketPrice")
        status = {
            "symbol": meta.get("symbol") == symbol, "kind": meta.get("instrumentType") == kind,
            "currency": meta.get("currency") == currency, "zone": meta.get("exchangeTimezoneName") == "Asia/Seoul",
            "valid": type(price) in (int, float) and m.math.isfinite(price) and price > 0,
            "recent": age <= 10*86400, "past": age >= -120,
        }
        print("KS200", host, params, "unit", "USD" if meta.get("currency")=="USD" else "KRW" if meta.get("currency")=="KRW" else "empty" if not meta.get("currency") else "other",
              "exchange", meta.get("exchangeName")=="KSC", "name", any(meta.get(k)=="KOSPI 200 Index" for k in ["shortName","longName"]))
        print("KS200", host, params, "failed", ",".join(k for k, v in status.items() if not v) or "none")
    except Exception as exc:
        print("KS200", host, params, "unavailable", type(exc).__name__)
