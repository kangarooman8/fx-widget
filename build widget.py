"""
build_widget.py

FREDから米・日・欧・英の政策金利とCPIを取得し、
docs/index.html にウィジェットのHTMLを書き出すスクリプト。
GitHub Actionsから定期実行されることを想定している。

必要な環境変数:
    FRED_API_KEY  ... FREDのAPIキー（GitHub Actionsのsecretsに設定する）
"""

from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta

import requests

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# 各通貨の「政策金利」「CPI」に使うFREDシリーズID
SERIES = {
    "USD": {"rate": "FEDFUNDS", "cpi": "CPIAUCSL", "cpi_unit": "yoy_index"},
    "JPY": {"rate": "IRSTCI01JPM156N", "cpi": "JPNCPIALLMINMEI", "cpi_unit": "yoy_index"},
    "EUR": {"rate": "ECBDFR", "cpi": "CP0000EZ19M086NEST", "cpi_unit": "yoy_index"},
    "GBP": {"rate": "IUDSOIA", "cpi": "GBRCPIALLMINMEI", "cpi_unit": "yoy_index"},
}

LABELS = {
    "USD": ("米国", "FF実効レート"),
    "JPY": ("日本", "短期政策金利"),
    "EUR": ("ユーロ圏", "ECB預金ファシリティ"),
    "GBP": ("英国", "SONIA(政策金利近似)"),
}


def fetch_observations(series_id: str, api_key: str, limit: int = 14):
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    resp = requests.get(FRED_BASE_URL, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json().get("observations", [])
    out = []
    for obs in data:
        if obs.get("value") not in (None, ".", ""):
            out.append((obs["date"], float(obs["value"])))
    return out


def latest_value(series_id: str, api_key: str):
    obs = fetch_observations(series_id, api_key, limit=6)
    return obs[0] if obs else (None, None)


def yoy_change(series_id: str, api_key: str):
    """指数系列(CPIなど)から前年比(%)を計算する。月次データを想定して12件遡る。"""
    obs = fetch_observations(series_id, api_key, limit=14)
    if len(obs) < 13:
        return None
    latest = obs[0][1]
    year_ago = obs[12][1]
    if year_ago == 0:
        return None
    return round((latest / year_ago - 1) * 100, 1)


def build_snapshot(api_key: str):
    snapshot = {}
    for ccy, ids in SERIES.items():
        rate_date, rate_val = latest_value(ids["rate"], api_key)
        try:
            cpi_yoy = yoy_change(ids["cpi"], api_key)
        except Exception:
            cpi_yoy = None
        snapshot[ccy] = {
            "rate": rate_val,
            "rate_date": rate_date,
            "cpi_yoy": cpi_yoy,
        }
    return snapshot


def render_html(snapshot: dict, updated_at: str) -> str:
    rows = []
    for ccy, info in snapshot.items():
        name, sub = LABELS[ccy]
        rate_str = "N/A" if info["rate"] is None else f"{info['rate']:.2f}%"
        if info["cpi_yoy"] is None:
            cpi_html = '<div class="cpi flat">CPI 取得不可</div>'
        else:
            cls = "up" if info["cpi_yoy"] >= 3 else ("flat" if info["cpi_yoy"] >= 2 else "down")
            cpi_html = f'<div class="cpi {cls}">CPI {info["cpi_yoy"]:+.1f}%</div>'
        rows.append(f"""
  <div class="row">
    <div class="ccy">
      <div class="flag">{ccy}</div>
      <div>
        <div class="ccy-name">{name}</div>
        <div class="ccy-sub">{sub}</div>
      </div>
    </div>
    <div class="metrics">
      <div class="rate">{rate_str}</div>
      {cpi_html}
    </div>
  </div>""")

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8" />
<meta http-equiv="refresh" content="3600" />
<title>為替ファンダメンタルズ・ウィジェット</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
  :root {{
    --bg: #0F1419; --panel: #161D27; --border: #232C38;
    --text: #E8EAED; --muted: #7C8B9B; --gold: #C9A227;
    --up: #4FB286; --down: #D1685A;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:'Inter',sans-serif;
         display:flex; justify-content:center; padding:22px 14px; }}
  .widget {{ width:100%; max-width:380px; background:var(--panel); border:1px solid var(--border);
            border-radius:14px; overflow:hidden; }}
  .header {{ padding:16px 18px 12px 18px; border-bottom:1px solid var(--border);
            display:flex; justify-content:space-between; align-items:baseline; }}
  .header .title {{ font-family:'Space Grotesk',sans-serif; font-weight:600; font-size:15px; }}
  .header .updated {{ font-family:'IBM Plex Mono',monospace; font-size:11px; color:var(--muted); }}
  .row {{ display:flex; align-items:center; justify-content:space-between; padding:13px 18px;
         border-bottom:1px solid var(--border); }}
  .row:last-child {{ border-bottom:none; }}
  .ccy {{ display:flex; align-items:center; gap:10px; }}
  .flag {{ width:26px; height:26px; border-radius:50%; display:flex; align-items:center;
          justify-content:center; font-size:12px; font-family:'IBM Plex Mono',monospace;
          font-weight:600; background:rgba(201,162,39,0.12); color:var(--gold); border:1px solid var(--border); }}
  .ccy-name {{ font-size:13px; color:var(--text); }}
  .ccy-sub {{ font-size:11px; color:var(--muted); margin-top:1px; }}
  .metrics {{ text-align:right; }}
  .rate {{ font-family:'IBM Plex Mono',monospace; font-size:15px; }}
  .cpi {{ font-size:11px; margin-top:2px; }}
  .cpi.up {{ color:var(--down); }}
  .cpi.down {{ color:var(--up); }}
  .cpi.flat {{ color:var(--muted); }}
  .footer {{ padding:10px 18px 14px 18px; font-size:10.5px; color:var(--muted); line-height:1.5; }}
</style>
</head>
<body>
<div class="widget">
  <div class="header">
    <span class="title">政策金利 &amp; インフレ</span>
    <span class="updated">{updated_at} 更新</span>
  </div>
  {"".join(rows)}
  <div class="footer">
    ※ GitHub Actionsが1日1回、自動でデータを取得して更新しています(FRED提供データ)。
  </div>
</div>
</body>
</html>
"""


def main():
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        raise SystemExit("環境変数 FRED_API_KEY が設定されていません")

    snapshot = build_snapshot(api_key)
    jst = timezone(timedelta(hours=9))
    updated_at = datetime.now(jst).strftime("%Y/%m/%d %H:%M JST")
    html = render_html(snapshot, updated_at)

    os.makedirs("docs", exist_ok=True)
    with open("docs/index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("docs/index.html を更新しました:", updated_at)


if __name__ == "__main__":
    main()
