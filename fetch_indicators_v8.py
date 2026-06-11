import os
"""
全球宏观黄金相关指标数据获取脚本 v8
============================================
相对 v7 的修复：
  • GLD 持仓吨数：SPDR 官网 CSV 已挂 Akamai 反爬，国内下不到。
    改用 akshare 封装的「金十数据-SPDR Gold Trust 持仓报告」，国内直连稳定。
  • 黄金/白银价格：同样改用 akshare（底层走新浪国际期货接口，解析逻辑由库维护），
    若 akshare 不可用则回退到自带的新浪/腾讯实现。
  • CFTC / FRED 部分保持不变（已验证可用）。

依赖： pip install fredapi akshare pandas requests
说明：akshare 较大但国内财经数据最省心；金价/银价/GLD吨数三列都靠它。
"""

import io
import json
import pandas as pd
import requests
import warnings
warnings.filterwarnings("ignore")

from fredapi import Fred

FRED_API_KEY = os.environ.get("FRED_API_KEY", "")
START_DATE   = "2020-01-01"

fred    = Fred(api_key=FRED_API_KEY)
results = {}
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                         "AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}

try:
    import akshare as ak
    HAS_AK = True
except Exception:
    HAS_AK = False
    print("⚠️  未安装 akshare，金价/银价/GLD吨数将尝试备用源。"
          "建议 pip install akshare\n")


def _report(name, s):
    s = s.dropna()
    if s.empty:
        print(f"  ❌ {name} 无数据\n")
    else:
        print(f"  ✅ 最新: {float(s.iloc[-1]):.4g}  ({s.index[-1].date()})\n")


def safe_fred(code, start=START_DATE):
    try:
        s = fred.get_series(code, observation_start=start)
        _report(code, s)
        return s
    except Exception as e:
        print(f"  ⚠️  FRED [{code}] 失败: {e}\n")
        return pd.Series(dtype=float)


def _pick(cols, *keys):
    """在列名里找第一个包含任一关键字的列。"""
    for c in cols:
        for k in keys:
            if k in str(c).lower() or k in str(c):
                return c
    return None


# ── 金属价格：akshare(新浪国际期货) → 自带新浪/腾讯兜底 ────────────────
def metal_akshare(symbol):
    df = ak.futures_foreign_hist(symbol=symbol)      # XAU=伦敦金 XAG=伦敦银
    df = pd.DataFrame(df)
    dcol = _pick(df.columns, "date", "日期")
    ccol = _pick(df.columns, "close", "收盘")
    df[dcol] = pd.to_datetime(df[dcol])
    return df.set_index(dcol)[ccol].astype(float).sort_index()


def metal_sina(symbol):
    url = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
           "var%20t=/GlobalFuturesService.getGlobalFuturesDailyKLine")
    r = requests.get(url, params={"symbol": symbol}, headers=HEADERS, timeout=30)
    r.encoding = "gbk"
    txt = r.text
    arr = json.loads(txt[txt.find("["): txt.rfind("]") + 1])
    df = pd.DataFrame(arr)
    dcol = _pick(df.columns, "date", "d")
    ccol = _pick(df.columns, "close", "c")
    df["__d"] = pd.to_datetime(df[dcol])
    return df.set_index("__d")[ccol].astype(float).sort_index()


def tencent_spot(code):
    r = requests.get(f"https://qt.gtimg.cn/q={code}", headers=HEADERS, timeout=15)
    r.encoding = "gbk"
    f = r.text.split('"')[1].split(",")
    return pd.Series([float(f[0])], index=[pd.to_datetime(f[12])])


def get_metal(name, sina_sym, tencent_code):
    attempts = []
    if HAS_AK:
        attempts.append(("akshare", lambda: metal_akshare(sina_sym)))
    attempts += [("新浪", lambda: metal_sina(sina_sym)),
                 ("腾讯实时", lambda: tencent_spot(tencent_code))]
    for src, fn in attempts:
        try:
            s = fn().sort_index()
            s = s[s.index >= START_DATE]
            if not s.empty:
                print(f"  （来源: {src}）", end="")
                _report(name, s)
                return s
        except Exception as e:
            print(f"  ⚠️  {src} 取 {name} 失败: {e}")
    print(f"  ❌ {name} 全部来源失败\n")
    return pd.Series(dtype=float)


# ── GLD 持仓吨数：akshare(金十-SPDR持仓报告)──────────────────────────
def get_gld_tonnes():
    # 新版合并函数 → 旧版分函数，逐一尝试
    g = None
    for fname in ("macro_cons_gold", "macro_cons_gold_volume"):
        fn = getattr(ak, fname, None)
        if fn is None:
            continue
        try:
            g = fn()
            break
        except Exception as e:
            print(f"  ⚠️  ak.{fname} 失败: {e}")
    if g is None:
        raise RuntimeError("akshare 未提供可用的 SPDR 持仓函数")
    g = pd.DataFrame(g)
    if isinstance(g.index, pd.DatetimeIndex):       # 旧版返回 Series/索引为日期
        g = g.reset_index()
    dcol = _pick(g.columns, "日期", "date") or g.columns[0]
    tcol = _pick(g.columns, "总库存", "库存", "tonne")
    g[dcol] = pd.to_datetime(g[dcol], errors="coerce")
    g[tcol] = pd.to_numeric(g[tcol], errors="coerce")
    s = g.dropna(subset=[dcol]).set_index(dcol)[tcol].sort_index().dropna()
    return s[s.index >= START_DATE]


# ════════════════════════════════════════════════════════════════════
print("1️⃣  TIPS 10年期实际利率 (DFII10)...")
results["TIPS_10Y(%)"] = safe_fred("DFII10")

print("2️⃣  CPI 同比 (CPIAUCSL)...")
cpi_raw = safe_fred("CPIAUCSL", start="2019-01-01")
if not cpi_raw.empty:
    s = (cpi_raw.pct_change(12) * 100)[lambda x: x.index >= START_DATE]
    results["CPI_YoY(%)"] = s

print("3️⃣  联邦基金利率 (FEDFUNDS)...")
results["Fed_Funds(%)"] = safe_fred("FEDFUNDS")

print("4️⃣  DXY 美元指数 (DTWEXBGS)...")
results["DXY"] = safe_fred("DTWEXBGS")

print("5️⃣  VIX 恐慌指数 (VIXCLS)...")
results["VIX"] = safe_fred("VIXCLS")

print("6️⃣  黄金价格 (akshare/新浪 XAU)...")
gold = get_metal("黄金", "XAU", "hf_XAU")
results["Gold_Price($)"] = gold

print("7️⃣  白银价格 (akshare/新浪 XAG)...")
silver = get_metal("白银", "XAG", "hf_XAG")
results["Silver_Price($)"] = silver

print("8️⃣  黄金/白银比...")
if not gold.empty and not silver.empty:
    ratio = (gold / silver).dropna()
    results["Gold_Silver_Ratio"] = ratio
    _report("金银比", ratio)
else:
    print("  ⚠️  金价或银价缺失，跳过\n")

# ── CFTC 黄金净多头：官方公开数据 API ───────────────────────────────
print("9️⃣  CFTC 黄金净多头 (Managed Money, COMEX GOLD)...")
try:
    url = "https://publicreporting.cftc.gov/resource/kh3c-gbw2.json"
    params = {
        "$where": "cftc_contract_market_code='088691' "
                  f"and report_date_as_yyyy_mm_dd >= '{START_DATE}T00:00:00'",
        "$select": "report_date_as_yyyy_mm_dd,"
                   "m_money_positions_long_all,m_money_positions_short_all",
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": 5000,
    }
    data = requests.get(url, params=params, headers=HEADERS, timeout=30).json()
    cf = pd.DataFrame(data)
    cf["date"] = pd.to_datetime(cf["report_date_as_yyyy_mm_dd"])
    cf["net"]  = (pd.to_numeric(cf["m_money_positions_long_all"],  errors="coerce")
                - pd.to_numeric(cf["m_money_positions_short_all"], errors="coerce"))
    s = cf.set_index("date")["net"].sort_index().dropna()
    results["CFTC_Gold_MgdMoney_Net(张)"] = s
    print(f"  ✅ 最新: {float(s.iloc[-1]):.0f} 张  ({s.index[-1].date()})\n")
except Exception as e:
    print(f"  ⚠️  CFTC 失败: {e}\n")

# ── GLD ETF 持仓吨数 ────────────────────────────────────────────────
print("🔟  GLD ETF 持仓吨数 (akshare-金十 SPDR持仓报告)...")
if HAS_AK:
    try:
        s = get_gld_tonnes()
        results["GLD_Tonnes"] = s
        _report("GLD吨数", s)
    except Exception as e:
        print(f"  ⚠️  GLD 持仓获取失败: {e}\n")
else:
    print("  ⏭️  跳过（需 pip install akshare）\n")

# ── 美联储资产负债表 ────────────────────────────────────────────────
print("1️⃣1️⃣  美联储资产负债表 (WALCL)...")
s = safe_fred("WALCL")
if not s.empty:
    s = s / 1e6   # 百万美元 → 万亿美元
results["Fed_BS(万亿$)"] = s

# ── 合并输出 ────────────────────────────────────────────────────────
df = pd.DataFrame({k: v for k, v in results.items()
                   if isinstance(v, pd.Series) and not v.empty})
df.index.name = "date"
df = df.sort_index()
df.to_csv("macro_gold_indicators.csv", float_format="%.4f")

print("=" * 55)
print("✅ 完成！已保存至 macro_gold_indicators.csv")
print(f"   {len(df)} 行 × {len(df.columns)} 列")
print(f"   时间范围: {df.index.min().date()} → {df.index.max().date()}")
print(f"   列名: {list(df.columns)}")
