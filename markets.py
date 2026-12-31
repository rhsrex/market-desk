"""Collect a fixed set of public, non-personal indicators and Korean RSS headlines."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import math
import sys
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

UTC = timezone.utc
QUOTES = {
    "kospi200": ("^KS200", "INDEX", "KRW"),
    "usdkrw": ("KRW=X", "CURRENCY", "KRW"),
    "wti": ("CL=F", "FUTURE", "USD"),
    "us10y": ("^TNX", "INDEX", "USD"),
}
NEWS = {
    "KR": ("국내 증시 OR 코스피 OR 코스닥", "증권 OR 특징주 OR 원달러 OR 한국은행"),
    "US": ("미국 증시 OR 뉴욕증시 OR 나스닥", "연준 OR 미국 국채 OR 국제유가 OR 미국 빅테크"),
}


def in_session(now):
    for zone, start, last in (("Asia/Seoul", 540, 940), ("America/New_York", 570, 970)):
        local = now.astimezone(ZoneInfo(zone))
        if local.weekday() < 5 and start <= local.hour * 60 + local.minute <= last:
            return True
    return False


def read(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; MarketDesk/1.0)", "Accept": "*/*"})
    with urlopen(req, timeout=8) as response:
        return response.read(1_500_000)


def observation(symbol, kind, currency, window):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(symbol, safe="")
    result = json.loads(read(url + "?range=" + window + "&interval=5m"))["chart"]["result"][0]
    fields = result["meta"]
    if (fields["symbol"], fields["instrumentType"]) != (symbol, kind):
        raise ValueError("Instrument mismatch")
    # Some regional endpoints leave the currency blank for this point index.
    unit = fields.get("currency")
    if unit != currency:
        verified_points = (
            symbol == "^KS200" and kind == "INDEX" and unit in ("", None)
            and fields.get("exchangeName") == "KSC"
            and fields.get("exchangeTimezoneName") == "Asia/Seoul"
            and "KOSPI 200 Index" in (fields.get("shortName"), fields.get("longName"))
        )
        if not verified_points:
            raise ValueError("Unverified unit")
    price = fields["regularMarketPrice"]
    if type(price) not in (int, float) or not math.isfinite(price) or (currency == "KRW" and price <= 0):
        raise ValueError("Invalid price")
    at = datetime.fromtimestamp(fields["regularMarketTime"], UTC)
    age = datetime.now(UTC) - at
    if not -timedelta(minutes=2) <= age <= timedelta(days=10):
        raise ValueError("Invalid observation time")
    return {"symbol": symbol, "value": price, "time": at.isoformat()}


def market(symbol, kind, currency):
    # Same instrument and observation field even when a one-day chart is unavailable.
    try:
        return observation(symbol, kind, currency, "1d")
    except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        return observation(symbol, kind, currency, "5d")


def articles(query):
    search = urlencode({"q": "(" + query + ") when:6h", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    items = ET.fromstring(read("https://news.google.com/rss/search?" + search))
    now = datetime.now(UTC)
    news = []
    for item in items.iter("item"):
        try:
            at = parsedate_to_datetime(item.findtext("pubDate")).astimezone(UTC)
        except (ValueError, TypeError, OverflowError):
            continue
        href = (item.findtext("link") or "").strip()
        publisher = (item.findtext("source") or "Google 뉴스").strip()[:90]
        name = (item.findtext("title") or "").strip().removesuffix(" - " + publisher)[:320]
        if not (name and href.startswith("https://news.google.com/") and len(href) <= 3000):
            continue
        if now - timedelta(hours=12) <= at <= now + timedelta(minutes=2):
            news.append({"title": name, "url": href, "source": publisher, "date": at.isoformat()})
    return news


def gather():
    prices, news, issues = {}, {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        prices_pending = {k: pool.submit(market, *args) for k, args in QUOTES.items()}
        batches = {k: [pool.submit(articles, word) for word in words] for k, words in NEWS.items()}
        for key, job in prices_pending.items():
            try:
                prices[key] = job.result()
            except Exception as exc:
                print("Unavailable", key, type(exc).__name__, getattr(exc, "code", ""), file=sys.stderr)
                issues.append(key)
        for region, jobs in batches.items():
            unique = {}
            for job in jobs:
                try:
                    batch = job.result()
                except Exception:
                    issues.append(region)
                    continue
                for row in batch:
                    signature = "".join(c for c in row["title"] if c.isalnum()).casefold()
                    if signature and (signature not in unique or row["date"] > unique[signature]["date"]):
                        unique[signature] = row
            news[region] = sorted(unique.values(), key=lambda row: row["date"], reverse=True)[:18]
            if not news[region]:
                issues.append(region)
    if not prices and not any(news.values()):
        raise RuntimeError("No market data available")
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    return {"version": 1, "checked": stamp, "prices": prices, "news": news,
            "newsChecked": {k: stamp if rows else None for k, rows in news.items()}, "missed": sorted(set(issues))}


if __name__ == "__main__":
    if "--scheduled" in sys.argv and not in_session(datetime.now(UTC)):
        print("Outside trading hours; skipping delayed trigger.", file=sys.stderr)
    else:
        print(json.dumps(gather(), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
