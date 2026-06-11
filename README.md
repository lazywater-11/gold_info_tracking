# gold_info_tracking

黄金价格与各国央行黄金储备追踪 / Gold price & central-bank gold reserves tracking dashboard.

## 内容

| 文件 | 作用 |
|---|---|
| `fetch_indicators_v8.py` | 抓取全球宏观黄金相关指标(FRED 数据源) |
| `fetch_cb_gold.py` | 抓取各国央行黄金储备数据(IMF IFS) |
| `build_dashboard.py` | 生成可视化看板 |
| `gold_dashboard.html` | 输出的看板页面 |
| `cb_gold_*.csv` | 各国 / 全球央行黄金储备月度数据 |
| `*_IFS*.xlsx` | IMF IFS 官方黄金持有量原始数据 |
| `lib/` | Chart.js 图表库(本地引用) |

## 使用

`fetch_indicators_v8.py` 需要一个 FRED API key,通过环境变量传入:

```bash
export FRED_API_KEY="你的_fred_api_key"   # 免费申请: https://fred.stlouisfed.org/docs/api/api_key.html
python3 fetch_indicators_v8.py
python3 fetch_cb_gold.py
python3 build_dashboard.py
```

然后打开 `gold_dashboard.html` 查看看板。

## 依赖

```bash
pip install fredapi pandas openpyxl
```
