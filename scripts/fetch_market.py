"""每天收盤後抓加權指數、櫃買指數、台積電收盤，算出漲跌幅存成 market.json。

資料來源：鉅亨網日線（加權指數與證交所公布的收盤一致）。
漲跌幅 = 今天收盤 / 前一個交易日收盤 - 1，取到小數第二位。
已經存在的日子會用最新抓到的數字更新；抓不到的標的會保留舊資料。
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=8))
SYMBOLS = {"twse": "TWS:TSE01:INDEX", "tpex": "TWS:OTC01:INDEX", "tsmc": "TWS:2330:STOCK"}
START = datetime(2026, 6, 25, tzinfo=TZ)  # 往前多抓幾天，7/1 才算得出漲跌
OUT = os.path.join(os.path.dirname(__file__), "..", "market.json")


def fetch(symbol):
    to_ts = int(START.timestamp())
    from_ts = int(time.time()) + 86400
    url = f"https://ws.api.cnyes.com/ws/api/v1/charting/history?resolution=D&symbol={symbol}&from={from_ts}&to={to_ts}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (asset-ledger daily updater)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)["data"]
    closes = {}
    for t, c in zip(data["t"], data["c"]):
        if c is None:
            continue
        closes[datetime.fromtimestamp(t, TZ).strftime("%Y-%m-%d")] = float(c)
    return closes


def to_pct(closes):
    # 收盤 13:30 之後還有盤後交易與最終收盤價更新，14:00 以前不採用「今天」那根 K 棒，避免存到盤中數字
    now = datetime.now(TZ)
    today = now.strftime("%Y-%m-%d")
    if now.hour < 14 and today in closes:
        closes = {d: c for d, c in closes.items() if d != today}
    days = sorted(closes)
    return {d: round((closes[d] / closes[p] - 1) * 100, 2) for p, d in zip(days, days[1:])}


def main():
    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    except FileNotFoundError:
        old = {"days": {}}
    days = json.loads(json.dumps(old.get("days", {})))  # 複製一份，才比得出有沒有變動
    ok = 0
    for key, sym in SYMBOLS.items():
        try:
            pct = to_pct(fetch(sym))
        except Exception as e:  # 單一標的失敗不影響其他標的
            print(f"[warn] {key} 抓取失敗：{e}", file=sys.stderr)
            continue
        ok += 1
        for d, v in pct.items():
            days.setdefault(d, {})[key] = v
        print(f"{key}: {len(pct)} 天，最新 {max(pct)} = {pct[max(pct)]}%")
    if not ok:
        sys.exit("三個標的都抓不到，這次不更新")
    days = {d: days[d] for d in sorted(days) if d >= "2026-07-01"}
    new = {"updated": datetime.now(TZ).strftime("%Y-%m-%d %H:%M"), "source": "鉅亨網日線收盤", "days": days}
    if new["days"] == old.get("days"):
        print("資料沒有變動")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
    print(f"已更新 market.json，共 {len(days)} 天")


if __name__ == "__main__":
    main()
