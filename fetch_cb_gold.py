"""
全球央行黄金购入/抛售数据（按月）—— 数据源：World Gold Council (Goldhub)
============================================================================
取 WGC「Changes in World Official Gold Reserves」(各国逐月储备变动，单位：吨，
源自 IMF IFS)，过滤到 2020-01 起，输出：
  1) cb_gold_by_country_monthly.csv —— 各国 × 月份 × 当月变动(吨) (long 格式)
  2) cb_gold_global_monthly.csv      —— 月份 × 全球央行净购入(吨) + 当月上报国家数

⚠️ 口径说明（重要）：
  本文件是各国【向 IMF 实际上报】的储备变动。由此求和得到的全球净购入，会明显
  低于 WGC《Gold Demand Trends》头条数字——后者额外包含 WGC/Metals Focus 对
  【未上报购金】(尤其中国等) 的估算。本脚本给的是可逐国核对的"已上报"口径。

⚠️ 关于下载：
  gold.org 下载链接有反爬(按 UA/TLS 识别)，服务器端 requests 常只拿到 HTML。
  因此【本地文件优先】：先在脚本目录 / ~/Downloads 找已下好的 "Changes...IFS.xlsx"，
  找不到才尝试自动下载(可能被拦，会提示手动下)。
  手动下载（最稳）：打开
    https://www.gold.org/goldhub/data/gold-reserves-by-country
  点 “Changes in World Official Gold Reserves” 的 Download xlsx，存到 ~/Downloads。

依赖： pip install pandas requests openpyxl
"""

import os
import re
import glob
import sys
import datetime as dt
import pandas as pd
import requests

START_DATE = "2020-01-01"
GOLDHUB_PAGE = "https://www.gold.org/goldhub/data/gold-reserves-by-country"
SEARCH_DIRS = [os.path.dirname(os.path.abspath(__file__)),
               os.path.expanduser("~/Downloads"), os.getcwd()]
# 全球求和时排除的"区域汇总"标签（Euro Area 代表 ECB，避免与单列成员国重复计）
EXCLUDE_LABELS = re.compile(r"euro area|\bworld\b|\btotal\b|of which", re.I)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none", "Sec-Fetch-User": "?1", "Referer": GOLDHUB_PAGE,
}


# ── 1. 拿到 xlsx（本地优先）─────────────────────────────────────────
def find_local_file():
    cands = []
    for d in SEARCH_DIRS:
        for pat in ("Changes*IFS*.xlsx", "Changes_latest*.xlsx",
                    "Changes*Gold*Reserves*.xlsx"):
            cands += glob.glob(os.path.join(d, pat))
    cands = sorted(set(cands), key=os.path.getmtime, reverse=True)
    return cands[0] if cands else None


def try_download():
    try:
        page = requests.get(GOLDHUB_PAGE, headers=HEADERS, timeout=30).text
        m = re.search(r'https://www\.gold\.org/download/file/\d+/[^"\']*Changes[^"\']*\.xlsx',
                      page)
        if not m:
            print("  ⚠️  页面上没找到 Changes 链接"); return None
        url = m.group(0)
        fn = os.path.join(SEARCH_DIRS[0], url.split("/")[-1])
        r = requests.get(url, headers=HEADERS, timeout=60)
        if r.content[:2] != b"PK":
            print("  ⚠️  自动下载被反爬拦截(返回非 xlsx)。请手动下载，见文件头说明。")
            return None
        open(fn, "wb").write(r.content)
        print(f"  ✅ 已自动下载: {fn}"); return fn
    except Exception as e:
        print(f"  ⚠️  自动下载失败: {e}"); return None


def get_file():
    p = find_local_file()
    if p and open(p, "rb").read(2) == b"PK":
        print(f"  ✅ 使用本地文件: {os.path.basename(p)}"); return p
    print("  本地未找到，尝试自动下载…"); return try_download()


# ── 2. 精确解析 Monthly 工作表 ───────────────────────────────────────
def _isdate(x):
    return isinstance(x, (dt.datetime, dt.date, pd.Timestamp))


def load_changes_long(path):
    raw = pd.read_excel(path, sheet_name="Monthly", header=None, engine="openpyxl")
    # 表头行：col1=="Country" 且 col2=="Comments"
    hr = next((i for i in range(len(raw))
               if str(raw.iat[i, 1]).strip().lower() == "country"
               and str(raw.iat[i, 2]).strip().lower() == "comments"), 7)
    date_cols = [c for c in range(3, raw.shape[1]) if _isdate(raw.iat[hr, c])]
    months = {c: pd.Timestamp(raw.iat[hr, c]).to_period("M").to_timestamp()
              for c in date_cols}
    print(f"  表头行={hr}  月份列={len(date_cols)}  "
          f"({months[date_cols[0]].date()} → {months[date_cols[-1]].date()})")

    recs = []
    for i in range(hr + 1, len(raw)):
        name = raw.iat[i, 1]                       # 第1列=国家名
        if not (isinstance(name, str) and name.strip()):
            continue
        name = name.strip()
        for c in date_cols:
            v = pd.to_numeric(raw.iat[i, c], errors="coerce")
            if pd.notna(v):
                recs.append((name, months[c], float(v)))
    long = pd.DataFrame(recs, columns=["country", "month", "change_tonnes"])
    long = long[long["month"] >= START_DATE].sort_values(["month", "country"])
    return long


# ── 3. 汇总 & 输出 ───────────────────────────────────────────────────
def main():
    print("📥  获取 WGC「Changes in World Official Gold Reserves」…")
    path = get_file()
    if not path:
        print("\n❌ 没拿到文件。请手动下载后放到 ~/Downloads 再运行：")
        print(f"   {GOLDHUB_PAGE}  → “Changes in World Official Gold Reserves”\n")
        sys.exit(1)

    print("\n🔧  解析中…")
    long = load_changes_long(path)
    if long.empty:
        print("❌ 解析到 0 行，请把上面打印的表头信息发我。"); sys.exit(1)

    long.to_csv("cb_gold_by_country_monthly.csv", index=False,
                float_format="%.6g", encoding="utf-8-sig")

    indiv = long[~long["country"].str.contains(EXCLUDE_LABELS)]
    g = (indiv.groupby("month")
              .agg(global_net_purchases_tonnes=("change_tonnes", "sum"),
                   n_reporting=("country", "nunique"))
              .reset_index())
    g.to_csv("cb_gold_global_monthly.csv", index=False,
             float_format="%.4f", encoding="utf-8-sig")

    print("\n" + "=" * 60)
    print("✅ 完成！输出两个文件：")
    print(f"   • cb_gold_by_country_monthly.csv  ({len(long)} 行, "
          f"{long['country'].nunique()} 国家/机构)")
    print(f"   • cb_gold_global_monthly.csv      ({len(g)} 个月)")
    print(f"   时间范围: {long['month'].min().date()} → {long['month'].max().date()}")
    gy = g.set_index("month")["global_net_purchases_tonnes"]
    print("\n  按年全球央行净购入(吨, 已上报口径):")
    print(gy.groupby(gy.index.year).sum().round(1).to_string())
    print("\n  最近 6 个月(吨):")
    print(g.tail(6).to_string(index=False))


if __name__ == "__main__":
    main()
