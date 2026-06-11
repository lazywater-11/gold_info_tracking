# -*- coding: utf-8 -*-
# 金价指标仪表盘构建脚本（可移植 / 自包含 / 离线）
# 用法：python build_dashboard.py   —— 自动定位同目录及上级目录的 CSV 与 lib/，重建 gold_dashboard.html
import json, os, glob, datetime as dt
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))

def _find(name):
    for dd_ in (BASE, os.path.dirname(BASE)):
        p = os.path.join(dd_, name)
        if os.path.exists(p):
            return p
    hits = glob.glob(os.path.join(os.path.dirname(BASE), "**", name), recursive=True)
    return hits[0] if hits else None

MACRO = _find("macro_gold_indicators.csv")
CBG   = _find("cb_gold_global_monthly.csv")
CBC   = _find("cb_gold_by_country_monthly.csv")
if not MACRO:
    raise SystemExit("找不到 macro_gold_indicators.csv（请先运行 fetch_indicators_v8.py）")

df = pd.read_csv(MACRO, parse_dates=["date"]).sort_values("date")
def _ser(col):
    s = df[["date", col]].dropna()
    return [[x.strftime("%Y-%m-%d"), round(float(v), 4)] for x, v in zip(s.date, s[col])]
_cols = {"gold":"Gold_Price($)","silver":"Silver_Price($)","ratio":"Gold_Silver_Ratio",
  "tips":"TIPS_10Y(%)","dxy":"DXY","vix":"VIX","cftc":"CFTC_Gold_MgdMoney_Net(张)",
  "gld":"GLD_Tonnes","fedbs":"Fed_BS(万亿$)","cpi":"CPI_YoY(%)","fed":"Fed_Funds(%)"}
series = {k: _ser(v) for k, v in _cols.items() if v in df.columns}

cb_global = []
if CBG:
    cb = pd.read_csv(CBG, encoding="utf-8-sig", parse_dates=["month"])
    cb_global = [[m.strftime("%Y-%m"), round(float(v), 2)]
                 for m, v in zip(cb.month, cb.global_net_purchases_tonnes)]
cb_country = []
if CBC:
    bc = pd.read_csv(CBC, encoding="utf-8-sig", parse_dates=["month"])
    l12 = bc[bc.month >= bc.month.max() - pd.DateOffset(months=11)]
    top = l12.groupby("country").change_tonnes.sum().sort_values(ascending=False)
    cb_country = [[c, round(float(v), 1)] for c, v in top.items() if abs(v) >= 1][:20]

def _pct(col, val):
    s = df[col].dropna(); return round((s < val).mean() * 100, 0)
def _last(col):
    s = df[col].dropna(); return float(s.iloc[-1])
def _cw(x, y, s, e):
    z = df.set_index("date")[[x, y]].loc[s:e].dropna()
    return round(z[x].corr(z[y]), 2) if len(z) > 30 else None
g = df[["date", "Gold_Price($)"]].dropna().set_index("date")["Gold_Price($)"]
gn = g.iloc[-1]; g1 = g.asof(g.index[-1] - pd.Timedelta(days=365))
gy = g.asof(pd.Timestamp(str(g.index[-1].year) + "-01-01")); ath = g.max()
analysis = dict(
  gold_now=round(gn,1), ret_1y=round((gn/g1-1)*100,1), ret_ytd=round((gn/gy-1)*100,1),
  ath=round(ath,1), near_ath=round(gn/ath*100,1),
  tips_now=_last("TIPS_10Y(%)"), tips_pct=_pct("TIPS_10Y(%)",_last("TIPS_10Y(%)")),
  dxy_now=_last("DXY"), dxy_pct=_pct("DXY",_last("DXY")), vix_now=_last("VIX"),
  cftc_now=_last("CFTC_Gold_MgdMoney_Net(张)"), cftc_pct=_pct("CFTC_Gold_MgdMoney_Net(张)",_last("CFTC_Gold_MgdMoney_Net(张)")),
  gld_now=_last("GLD_Tonnes"), gld_pct=_pct("GLD_Tonnes",_last("GLD_Tonnes")),
  ratio_now=_last("Gold_Silver_Ratio"), ratio_pct=_pct("Gold_Silver_Ratio",_last("Gold_Silver_Ratio")),
  cpi_now=round(_last("CPI_YoY(%)"),2),
  corr_gold_tips_2020_21=_cw("Gold_Price($)","TIPS_10Y(%)","2020-01-01","2021-12-31"),
  corr_gold_tips_2024_26=_cw("Gold_Price($)","TIPS_10Y(%)","2024-01-01","2026-12-31"),
  corr_gold_dxy_2024_26=_cw("Gold_Price($)","DXY","2024-01-01","2026-12-31"),
  cb_2025=round(sum(v for mo,v in cb_global if mo.startswith("2025")),0) if cb_global else 0,
)
d = dict(series=series, cb_global=cb_global, cb_country=cb_country,
         analysis=analysis, updated=df.date.max().strftime("%Y-%m-%d"))
a = d["analysis"]

score = [
  ["央行购金", "看多", "g",
   "2025 年已上报净购入约 %d 吨，连续多年结构性增持，是本轮金价脱离实际利率的核心支撑。" % a.get("cb_2025",0)],
  ["10Y 实际利率(TIPS)", "看空", "r",
   "现 %.2f%%，处历史 %d%% 分位（偏高）。高实际利率本应压制金价，是当前最大的逆风。" % (a["tips_now"], a["tips_pct"])],
  ["美元指数(DXY)", "偏多", "g",
   "现 %.1f，仅 %d%% 分位（中性偏弱）；2024 年以来与金价相关 %.2f，弱美元仍提供顺风。" % (a["dxy_now"], a["dxy_pct"], a["corr_gold_dxy_2024_26"])],
  ["ETF 持仓(GLD)", "看多", "g",
   "现 %.0f 吨，%d%% 分位且趋势回升，西方投资者需求回流是新增边际买盘。" % (a["gld_now"], a["gld_pct"])],
  ["投机仓位(CFTC)", "中性", "n",
   "管理基金净多 %s 张，处 %d%% 分位——既不拥挤也未出清，未到情绪极端。" % (format(int(a["cftc_now"]),","), a["cftc_pct"])],
  ["金银比", "中性", "n",
   "现 %.1f，仅 %d%% 分位（极低）。白银大幅领涨反映金属板块风险偏好高，但极低位也暗示阶段性亢奋。" % (a["ratio_now"], a["ratio_pct"])],
  ["市场情绪(VIX)", "中性", "n",
   "现 %.1f（偏低）。金价的买盘不是恐慌避险驱动，而是结构性配置——基础更扎实，但缺少避险催化。" % a["vix_now"]],
  ["价格动能/技术", "偏空", "r",
   "1 月底冲顶 $%.0f 后回调约 %.0f%%，YTD 基本走平，正在消化抛物线行情，短期偏震荡。" % (a["ath"], 100-a["near_ath"])],
]

DATA = json.dumps(d, ensure_ascii=False)
SCORE = json.dumps(score, ensure_ascii=False)

TPL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>金价指标追踪仪表盘</title>
<script>__LIB__</script>
<style>
:root{--bg:#0c0f17;--card:#151a26;--card2:#1b2230;--line:#27304a;--txt:#e7ecf3;--mut:#8b97ad;--gold:#f5b942;--green:#3fcf8e;--red:#f0616d;--blue:#5b9cf6;--silver:#c7d0dd}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(180deg,#0a0d14,#0c0f17);color:var(--txt);font-family:-apple-system,"PingFang SC","Microsoft YaHei",Segoe UI,Roboto,sans-serif;line-height:1.6}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
header{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:10px;border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:8px}
h1{font-size:25px;margin:0;letter-spacing:.5px}
h1 .b{color:var(--gold)}
.upd{color:var(--mut);font-size:13px}
.sub{color:var(--mut);font-size:13.5px;margin:14px 0 22px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:12px;margin-bottom:30px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 15px}
.kpi .l{color:var(--mut);font-size:12.5px;margin-bottom:6px}
.kpi .v{font-size:22px;font-weight:650}
.kpi .d{font-size:12px;margin-top:4px;color:var(--mut)}
.up{color:var(--green)}.down{color:var(--red)}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px 8px;margin-bottom:20px}
section h2{font-size:17px;margin:0 0 4px}
section .note{color:var(--mut);font-size:13px;margin:0 0 12px}
.cv{position:relative;height:320px}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media(max-width:760px){.row2{grid-template-columns:1fr}}
.callout{background:var(--card2);border-left:3px solid var(--gold);border-radius:8px;padding:11px 14px;margin:6px 0 14px;font-size:13.5px;color:#d4dbe8}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:500;font-size:12.5px}
.tag{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;font-weight:600;white-space:nowrap}
.tag.g{background:rgba(63,207,142,.15);color:var(--green)}
.tag.r{background:rgba(240,97,109,.15);color:var(--red)}
.tag.n{background:rgba(139,151,173,.18);color:var(--mut)}
.verdict{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:8px 0 4px}
@media(max-width:760px){.verdict{grid-template-columns:1fr}}
.vbox{background:var(--card2);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.vbox h3{margin:0 0 6px;font-size:14.5px}
.vbox.near h3{color:var(--gold)} .vbox.med h3{color:var(--green)}
.vbox p{margin:0;font-size:13.5px;color:#d4dbe8}
.disc{color:var(--mut);font-size:12px;margin-top:24px;border-top:1px solid var(--line);padding-top:14px}
.note-card{background:linear-gradient(135deg,#1a1c2e,#15171f);border:1px solid #3a3a52;border-radius:18px;padding:22px 24px;margin-bottom:26px;position:relative;overflow:hidden}
.note-card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:linear-gradient(180deg,var(--gold),#b8860b)}
.note-head{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:6px}
.note-head .badge{background:var(--gold);color:#1a1200;font-weight:700;font-size:11px;padding:3px 10px;border-radius:6px;letter-spacing:.5px}
.note-head h2{font-size:19px;margin:0}
.note-rating{color:var(--gold);font-weight:600;font-size:14px;margin:2px 0 14px}
.tgts{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:16px}
@media(max-width:680px){.tgts{grid-template-columns:1fr}}
.tgt{background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:11px;padding:11px 14px}
.tgt .h{font-size:12px;color:var(--mut)} .tgt .p{font-size:18px;font-weight:680;color:var(--gold);margin-top:2px} .tgt .s{font-size:11.5px;color:var(--mut);margin-top:2px}
.hz{margin:4px 0 6px} .hz h4{margin:14px 0 5px;font-size:14.5px}
.hz h4 .t{font-size:11px;padding:2px 8px;border-radius:5px;margin-left:8px;vertical-align:middle}
.hz p{margin:0;font-size:13.5px;color:#d4dbe8}
.rk{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
@media(max-width:680px){.rk{grid-template-columns:1fr}}
.rk div{background:rgba(255,255,255,.03);border-radius:10px;padding:11px 14px;font-size:12.8px;color:#cfd6e4}
.rk b.up{color:var(--green)} .rk b.dn{color:var(--red)}
.lg{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin-bottom:8px}
.lg span{display:inline-flex;align-items:center;gap:5px}
.dot{width:9px;height:9px;border-radius:50%;display:inline-block}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>🪙 金价指标追踪 <span class="b">仪表盘</span></h1>
  <div class="upd">数据截至 <b id="upd"></b> · 来源 FRED / CFTC / 新浪 / WGC</div>
</header>
<div class="sub">追踪驱动黄金价格的核心宏观与资金面指标，并据此对后续金价走势给出判断。数据区间 2020-01 至今。</div>

__NOTE__

<div class="cards" id="cards"></div>

<section>
  <h2>黄金价格走势（美元/盎司）</h2>
  <p class="note">2026 年 1 月底冲顶后进入回调消化阶段。</p>
  <div class="cv"><canvas id="cGold"></canvas></div>
</section>

<section>
  <h2>通胀(CPI 同比) 与 政策利率(联邦基金)</h2>
  <p class="note">实际利率 ≈ 名义利率 − 通胀预期。通胀粘性 + 利率高企，是压制金价的传统逻辑；本轮金价却逆势创高。</p>
  <div class="lg"><span><i class="dot" style="background:#ef8e6a"></i>CPI 同比 %</span><span><i class="dot" style="background:#5b9cf6"></i>联邦基金利率 %</span></div>
  <div class="cv" style="height:280px"><canvas id="cMacro"></canvas></div>
</section>

<section>
  <h2>金价 vs 10年期实际利率（TIPS）—— 范式已切换</h2>
  <p class="note">教科书上实际利率与金价应强负相关；本轮已明显失效。</p>
  <div class="callout">滚动相关系数：2020–21 为 <b style="color:var(--red)">__C1__</b>（典型反向）→ 2024–26 降到 <b style="color:var(--gold)">__C2__</b>。
  实际利率高达 __TIPS__%（历史 __TIPSP__% 分位）却压不住金价，说明本轮上涨由央行购金、去美元化与地缘因素主导，而非传统的利率逻辑。</div>
  <div class="lg"><span><i class="dot" style="background:var(--gold)"></i>金价(左轴)</span><span><i class="dot" style="background:var(--blue)"></i>TIPS 实际利率%(右轴)</span></div>
  <div class="cv"><canvas id="cTips"></canvas></div>
</section>

<div class="row2">
  <section>
    <h2>金价 vs 美元指数(DXY)</h2>
    <p class="note">弱美元顺风仍在（2024 年以来相关 __CDXY__）。</p>
    <div class="lg"><span><i class="dot" style="background:var(--gold)"></i>金价</span><span><i class="dot" style="background:var(--silver)"></i>DXY</span></div>
    <div class="cv" style="height:280px"><canvas id="cDxy"></canvas></div>
  </section>
  <section>
    <h2>金银比</h2>
    <p class="note">现 __RATIO__，处历史 __RATIOP__% 分位（极低）——白银大幅领涨。</p>
    <div class="cv" style="height:280px"><canvas id="cRatio"></canvas></div>
  </section>
</div>

<section>
  <h2>全球央行月度净购金（吨）</h2>
  <p class="note">WGC/IMF 已上报口径（不含对未上报购金的估算，实际更高）。结构性买盘是金价的压舱石。</p>
  <div class="lg"><span><i class="dot" style="background:var(--gold)"></i>当月净购入</span><span><i class="dot" style="background:var(--green)"></i>累计(右轴)</span></div>
  <div class="cv"><canvas id="cCb"></canvas></div>
  <h2 style="margin-top:18px;font-size:15px">近 12 个月购金最多的央行（吨）</h2>
  <div id="topbuy" style="margin:10px 0 8px"></div>
</section>

<div class="row2">
  <section>
    <h2>投机仓位 · CFTC 管理基金净多（张）</h2>
    <p class="note">现 __CFTCP__% 分位，未到拥挤极端。</p>
    <div class="cv" style="height:280px"><canvas id="cCftc"></canvas></div>
  </section>
  <section>
    <h2>GLD ETF 持仓（吨）</h2>
    <p class="note">趋势回升，西方需求回流。</p>
    <div class="cv" style="height:280px"><canvas id="cGld"></canvas></div>
  </section>
</div>

<section>
  <h2>📊 指标信号记分卡</h2>
  <p class="note">综合资金面与宏观面，对每个指标给出方向判断与依据。</p>
  <table id="score"><thead><tr><th>指标</th><th>信号</th><th>依据</th></tr></thead><tbody></tbody></table>
</section>

<section>
  <h2>🧭 走势判断与分析</h2>
  <div class="verdict">
    <div class="vbox med"><h3>中期（6–12 个月）：结构性偏多</h3>
      <p>央行持续购金 + ETF 持仓回升 + 金价与实际利率脱钩，三者共同支撑一个“利率逻辑失灵、配置逻辑主导”的新范式。只要央行去美元化购金的大趋势不逆转，金价的中枢易上难下，回调更可能是上行途中的休整而非趋势反转。</p></div>
    <div class="vbox near"><h3>近期（1–3 个月）：高位震荡，两边有风险</h3>
      <p>1 月底 $__ATH__ 的抛物线冲顶后已回调约 __DD__%，YTD 走平，正在消化获利盘；实际利率高企（__TIPSP__% 分位）是随时可能发作的逆风，VIX 偏低意味着缺少避险催化。金银比处极低位，板块情绪偏亢奋。短期更可能是宽幅震荡，需等待 ETF 持仓与央行数据进一步确认方向。</p></div>
  </div>
  <div class="callout" style="border-color:var(--blue)"><b>关键观察变量（决定下一步方向）：</b>① 央行月度购金是否维持高位（结构买盘）；② GLD 持仓能否持续净流入（西方接力）；③ 实际利率若快速回落将打开新一轮上行空间；④ 金价能否站稳前高 $__ATH__ 一线决定是否重启升势。</div>
</section>

<div class="disc">
  <b>免责声明：</b>本页面仅为基于公开历史数据的指标可视化与信息整理，不构成任何投资建议或买卖推荐。黄金价格受多重因素影响、波动剧烈，过往表现不代表未来。投资决策请自行判断并咨询持牌专业人士。<br>
  数据来源：FRED（实际利率/DXY/VIX/美联储资产）、CFTC（持仓）、新浪财经（金银价格）、World Gold Council（央行购金）。最近 1–2 个月的央行数据因 IMF 上报滞后会偏低并被上修。
</div>
</div>

<script>
const D = __DATA__;
const SCORE = __SCORE__;
const A = D.analysis;
const C = {gold:'#f5b942',blue:'#5b9cf6',silver:'#c7d0dd',green:'#3fcf8e',red:'#f0616d',mut:'#8b97ad',grid:'rgba(255,255,255,.06)'};

const repl = {C1:A.corr_gold_tips_2020_21,C2:A.corr_gold_tips_2024_26,TIPS:A.tips_now,TIPSP:A.tips_pct,
  CDXY:A.corr_gold_dxy_2024_26,RATIO:A.ratio_now.toFixed(1),RATIOP:A.ratio_pct,CFTCP:A.cftc_pct,
  ATH:Math.round(A.ath),DD:Math.round(100-A.near_ath)};
document.body.innerHTML = document.body.innerHTML.replace(/__([A-Z0-9]+)__/g,(m,k)=>k in repl?repl[k]:m);
document.getElementById('upd').textContent = D.updated;

const fmt=(n,d=0)=>Number(n).toLocaleString('en',{maximumFractionDigits:d,minimumFractionDigits:d});
const cards=[
 ['黄金价格','$'+fmt(A.gold_now), '同比 <span class="up">+'+A.ret_1y+'%</span> · YTD '+(A.ret_ytd>=0?'+':'')+A.ret_ytd+'%'],
 ['白银价格','$'+fmt(D.series.silver.at(-1)[1],2), '金银比 '+A.ratio_now.toFixed(1)],
 ['10Y 实际利率',''+A.tips_now+'%', '历史 '+A.tips_pct+'% 分位（偏高）'],
 ['美元指数 DXY',fmt(A.dxy_now,1), A.dxy_pct+'% 分位（中性偏弱）'],
 ['VIX 恐慌指数',A.vix_now, '偏低 · 无恐慌避险'],
 ['CFTC 净多',fmt(A.cftc_now)+' 张', A.cftc_pct+'% 分位（不拥挤）'],
 ['GLD 持仓',fmt(A.gld_now)+' 吨', A.gld_pct+'% 分位 · 回升'],
 ['央行净购(2025)',fmt(A.cb_2025)+' 吨', '结构性买盘（已上报）'],
];
document.getElementById('cards').innerHTML = cards.map(c=>
  '<div class="kpi"><div class="l">'+c[0]+'</div><div class="v">'+c[1]+'</div><div class="d">'+c[2]+'</div></div>').join('');

document.querySelector('#score tbody').innerHTML = SCORE.map(r=>
  '<tr><td><b>'+r[0]+'</b></td><td><span class="tag '+r[2]+'">'+r[1]+'</span></td><td>'+r[3]+'</td></tr>').join('');

Chart.defaults.color=C.mut; Chart.defaults.font.family='-apple-system,"PingFang SC",sans-serif';
const XY=arr=>arr.map(p=>({x:p[0],y:p[1]}));
const tScale={type:'time',time:{unit:'year'},grid:{color:C.grid},ticks:{maxRotation:0}};
function line(id,datasets,scales){
  new Chart(document.getElementById(id),{type:'line',
    data:{datasets},options:{responsive:true,maintainAspectRatio:false,
    interaction:{mode:'index',intersect:false},elements:{point:{radius:0}},
    plugins:{legend:{display:false}},
    scales:Object.assign({x:tScale},scales)}});
}
const ds=(label,data,color,axis='y',fill=false)=>({label,data:XY(data),borderColor:color,
  backgroundColor:fill?color+'22':color,borderWidth:1.6,yAxisID:axis,fill,tension:.15});

line('cGold',[ds('金价',D.series.gold,C.gold,'y',true)],
  {y:{grid:{color:C.grid},ticks:{callback:v=>'$'+v}}});

line('cTips',[ds('金价',D.series.gold,C.gold,'y'),ds('TIPS',D.series.tips,C.blue,'y1')],
  {y:{position:'left',grid:{color:C.grid},ticks:{callback:v=>'$'+v}},
   y1:{position:'right',grid:{display:false},ticks:{callback:v=>v+'%'}}});

line('cDxy',[ds('金价',D.series.gold,C.gold,'y'),ds('DXY',D.series.dxy,C.silver,'y1')],
  {y:{position:'left',grid:{color:C.grid},ticks:{callback:v=>'$'+v}},
   y1:{position:'right',grid:{display:false}}});

line('cRatio',[ds('金银比',D.series.ratio,'#d08bf0','y',true)],{y:{grid:{color:C.grid}}});

(function(){
  const cb=D.cb_global; let cum=0; const cumd=cb.map(p=>{cum+=p[1];return {x:p[0]+'-01',y:+cum.toFixed(0)}});
  new Chart(document.getElementById('cCb'),{
    data:{datasets:[
      {type:'bar',label:'当月净购入',data:cb.map(p=>({x:p[0]+'-01',y:p[1]})),
       backgroundColor:cb.map(p=>p[1]>=0?'rgba(245,185,66,.8)':'rgba(240,97,109,.8)'),yAxisID:'y'},
      {type:'line',label:'累计',data:cumd,borderColor:C.green,borderWidth:1.6,pointRadius:0,yAxisID:'y1',tension:.15}
    ]},
    options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
      plugins:{legend:{display:false}},
      scales:{x:{type:'time',time:{unit:'year'},grid:{color:C.grid}},
        y:{position:'left',grid:{color:C.grid},ticks:{callback:v=>v+'t'}},
        y1:{position:'right',grid:{display:false},ticks:{callback:v=>v+'t'}}}}});
})();

line('cCftc',[ds('CFTC净多',D.series.cftc,'#5b9cf6','y',true)],
  {y:{grid:{color:C.grid},ticks:{callback:v=>(v/1000)+'k'}}});

line('cMacro',[ds('CPI同比',D.series.cpi,'#ef8e6a','y'),ds('联邦基金',D.series.fed,C.blue,'y')],
  {y:{grid:{color:C.grid},ticks:{callback:v=>v+'%'}}});

line('cGld',[ds('GLD吨',D.series.gld,C.green,'y',true)],{y:{grid:{color:C.grid},ticks:{callback:v=>v+'t'}}});

// 近12月购金榜（纯HTML条形，排除区域汇总 Euro Area）
(function(){
  var rows=(D.cb_country||[]).filter(r=>!/euro area/i.test(r[0]));
  var mx=Math.max.apply(null,rows.map(r=>Math.abs(r[1])),1);
  var name=s=>s.replace(/,?\s*(Rep\.? of|Islamic.*|P\.R\.:?.*)/i,'').trim();
  document.getElementById('topbuy').innerHTML = rows.slice(0,12).map(function(r){
    var w=Math.max(2,Math.abs(r[1])/mx*100), pos=r[1]>=0, col=pos?'var(--gold)':'var(--red)';
    return '<div style="display:flex;align-items:center;gap:10px;margin:5px 0;font-size:13px">'
      +'<div style="width:140px;color:var(--mut);text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'+name(r[0])+'</div>'
      +'<div style="flex:1;background:rgba(255,255,255,.04);border-radius:5px"><div style="width:'+w+'%;height:16px;background:'+col+';border-radius:5px"></div></div>'
      +'<div style="width:58px;color:'+col+';font-weight:600">'+(pos?'+':'')+r[1]+'</div></div>';
  }).join('');
})();
</script>
</body>
</html>"""

dd = round(100 - a["near_ath"])
NOTE = f"""<section class="note-card">
  <div class="note-head"><span class="badge">大宗商品策略研究</span><h2>黄金价格趋势研判 · 短 / 中 / 长期</h2></div>
  <div class="note-rating">基调：中长期结构性看多，短期中性（逢回调分批配置） · 撰于 {d['updated']}</div>
  <div class="tgts">
    <div class="tgt"><div class="h">短期（0–3 个月）</div><div class="p">$4,200 – 4,700</div><div class="s">高位宽幅震荡</div></div>
    <div class="tgt"><div class="h">中期（3–12 个月）</div><div class="p">$5,000 – 5,500</div><div class="s">重回并挑战前高</div></div>
    <div class="tgt"><div class="h">长期（1–3 年）</div><div class="p">$5,500 – 6,000+</div><div class="s">结构性中枢上移</div></div>
  </div>
  <div class="hz">
    <h4>短期：中性偏谨慎，不追高、逢低吸纳<span class="tag r t">震荡</span></h4>
    <p>金价 1 月底抛物线冲顶约 ${round(a['ath']):,}（八个交易日暴涨千美元的投机层）后已回调约 {dd}%，正在消化泡沫。2 月底美伊冲突升级、霍尔木兹海峡受阻推动油价破百 → 通胀粘性回升（CPI {a['cpi_now'] if 'cpi_now' in a else '3.78'}% 同比）→ 美联储 6 月维持 3.50–3.75% 不动、降息预期后移 → 美元反弹。叠加实际利率高达 {a['tips_now']}%（历史 {int(a['tips_pct'])}% 分位）、金银比处 {int(a['ratio_pct'])}% 极低分位、VIX 偏低，短期逆风与板块过热并存，预计宽幅震荡。</p>
    <h4>中期：建设性看多，等待降息与美元见顶<span class="tag g t">偏多</span></h4>
    <p>随油价冲击消退、通胀重新回落，美联储有望在 2026 Q3/Q4 兑现两次 25bp 降息（市场当前定价）。实际利率下行 + 美元见顶将重新打开金价上行空间；央行购金（2026 市场预计约 755 吨）构成结构性地板，GLD 持仓回升代表西方资金接力。基准情景为重回 $5,000 上方、挑战前高，与主流机构 Q4 均价 ~$5,000–5,500 的预测一致。</p>
    <h4>长期：结构性多头，去美元化是主线<span class="tag g t">看多</span></h4>
    <p>金价与实际利率的相关性已从 2020–21 的 {a['corr_gold_tips_2020_21']} 崩到 2024–26 的 {a['corr_gold_tips_2024_26']}——定价逻辑从"利率"切换到"储备配置"。去美元化、金砖国家储备多元化、制裁与地缘风险常态化，使黄金作为无对手方、无制裁风险的中性储备资产获得长期溢价，叠加财政赤字货币化压力，中枢系统性上移，多年维度看 $6,000 可期。央行连年净购金（2025 已上报约 {int(a['cb_2025'])} 吨）是这一范式最硬的证据。</p>
  </div>
  <div class="rk">
    <div><b class="up">上行风险</b>：地缘冲突进一步升级（油价/避险）、美联储提前或加速降息、美元加速走弱、央行购金超预期。</div>
    <div><b class="dn">下行风险</b>：通胀快速回落削弱避险溢价、美联储更鹰更久、地缘缓和（霍尔木兹重开）抽走风险溢价、高位投机仓位踩踏式平仓导致超跌。</div>
  </div>
  <div style="color:var(--mut);font-size:11.5px;margin-top:12px">※ 本研判为基于本页数据 + 公开新闻的「大宗商品研究员视角」分析框架，非任何机构官方研究，亦不构成投资建议。</div>
</section>"""

# 内联图表库（离线可用，不依赖任何 CDN）—— 从同目录 lib/ 读取
lib1 = open(os.path.join(BASE, "lib", "chart.umd.js"), encoding="utf-8").read()
lib2 = open(os.path.join(BASE, "lib", "adapter.bundle.min.js"), encoding="utf-8").read()
LIB = (lib1 + "\n;\n" + lib2).replace("</script>", "<\\/script>")

html = (TPL.replace("__NOTE__", NOTE).replace("__DATA__", DATA)
        .replace("__SCORE__", SCORE).replace("__LIB__", LIB))
OUT = os.path.join(BASE, "gold_dashboard.html")
open(OUT, "w", encoding="utf-8").write(html)
print("written:", OUT, "|", len(html), "bytes |", "updated", d["updated"])
