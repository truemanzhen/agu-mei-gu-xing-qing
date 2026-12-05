#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每天收盘后更新 index.html 里的行情数字（只改数字和日期，不改文字复盘）。

数据源（公开接口，无需 key，只用标准库）：
  1. 新浪 hq.sinajs.cn（主用，已验证）：A股指数/个股、美股指数 DJI/IXIC/NDX/SOX、美股个股
  2. 东财 push2his 日 K 线（备选）：标普500 / 罗素2000（新浪无此代码），以及新浪失败时的兜底
原则：拉不到、或数值不合理，就不动那一项，绝不编数字。
      拿到的交易日没有比页面现有日期新，就不改数字（非交易日、节假日自然不提交）。

运行：python scripts/update.py  （在仓库根目录）
"""
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta

HTML = "index.html"
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}

# ---------------- 行情抓取 ----------------

def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_sina(symbols):
    """返回 {symbol: dict}；dict 含 close/prev/pct/change/date（A股）或 close/pct/change/us_date（美股）。"""
    out = {}
    if not symbols:
        return out
    url = "https://hq.sinajs.cn/list=" + ",".join(symbols)
    try:
        raw = http_get(url).decode("gbk", errors="ignore")
    except Exception as e:
        print(f"[sina] 请求失败: {e}")
        return out
    for m in re.finditer(r'var hq_str_(\w+)="([^"]*)";', raw):
        sym, body = m.group(1), m.group(2)
        if not body:
            continue
        f = body.split(",")
        try:
            if sym.startswith("gb_"):
                close = float(f[1]); pct = float(f[2]); chg = float(f[4])
                # 美股交易日：优先解析 "Dec 4 04:48PM EST" 这段，其次用北京时间减 12 小时
                us_date = None
                mm = re.search(r"([A-Za-z]{3}) (\d{1,2})[^,]*EST", body)
                dt = datetime.strptime(f[3], "%Y-%m-%d %H:%M:%S")
                if mm:
                    mon = datetime.strptime(mm.group(1), "%b").month
                    us_date = date(dt.year, mon, int(mm.group(2)))
                else:
                    us_date = (dt - timedelta(hours=12)).date()
                out[sym] = {"close": close, "prev": close - chg, "pct": pct,
                            "change": chg, "date": us_date}
            else:
                close = float(f[3]); prev = float(f[2])
                d = datetime.strptime(f[30], "%Y-%m-%d").date()
                out[sym] = {"close": close, "prev": prev,
                            "pct": (close - prev) / prev * 100 if prev else 0.0,
                            "change": close - prev, "date": d,
                            "amount": float(f[9]) if f[9] else 0.0}
        except (ValueError, IndexError):
            continue
    return out


def fetch_eastmoney_kline(secid):
    """东财日 K 线兜底。返回 dict(close/prev/pct/change/date) 或 None。"""
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
           f"?secid={secid}&klt=101&fqt=1&lmt=2&end=20500101"
           "&fields1=f1,f2,f3,f4,f5&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61")
    try:
        data = json.loads(http_get(url))
        klines = (data.get("data") or {}).get("klines") or []
        if not klines:
            return None
        # f51日期 f52开 f53收 f54高 f55低 f56量 f57额 f58振幅 f59涨跌幅 f60涨跌额 f61换手率
        parts = klines[-1].split(",")
        d = datetime.strptime(parts[0], "%Y-%m-%d").date()
        close = float(parts[2]); pct = float(parts[8]); chg = float(parts[9])
        return {"close": close, "prev": close - chg, "pct": pct,
                "change": chg, "date": d}
    except Exception as e:
        print(f"[eastmoney] {secid} 失败: {e}")
        return None


# ---------------- 代码映射 ----------------
# A股指数：页面代码 -> 新浪代码
A_INDICES = {"000001": "sh000001", "399001": "sz399001", "399006": "sz399006",
             "000300": "sh000300", "000688": "sh000688"}
# 10 只观察股：页面代码 -> 新浪代码
A_STOCKS = {"600519": "sh600519", "300750": "sz300750", "002594": "sz002594",
            "600036": "sh600036", "601318": "sh601318", "300308": "sz300308",
            "300502": "sz300502", "688981": "sh688981", "688256": "sh688256",
            "000333": "sz000333"}
# 美股指数：页面名 -> 新浪代码（标普500/罗素2000 新浪无代码，走东财）
US_INDICES_SINA = {"道琼斯工业": "gb_dji", "纳斯达克综合": "gb_ixic",
                   "纳斯达克100": "gb_ndx", "费城半导体": "gb_sox"}
US_INDICES_EM = {"标普500": "100.SPX", "罗素2000": "100.RUT"}
# 美股热门股：页面代码 -> 新浪代码
US_STOCKS = {"NVDA": "gb_nvda", "AAPL": "gb_aapl", "MSFT": "gb_msft",
             "TSLA": "gb_tsla", "GOOGL": "gb_googl", "AMZN": "gb_amzn"}

EM_SECID = {}  # 东财 secid 兜底：新浪代码 -> secid
for _code, _s in list(A_INDICES.items()) + list(A_STOCKS.items()):
    EM_SECID[_s] = ("1." if _s.startswith("sh") else "0.") + _code
for _name, _s in US_INDICES_SINA.items():
    EM_SECID[_s] = "100." + _s[3:].upper()
for _t, _s in US_STOCKS.items():
    EM_SECID[_s] = "105." + _t  # 纳斯达克


def sane(q):
    """数值合理性检查：价格>0，涨跌幅在 ±25% 以内（个股 ±20% 涨跌停放宽到 25%）。"""
    if not q:
        return False
    return q["close"] > 0 and q["prev"] > 0 and abs(q["pct"]) < 25


def fetch_all():
    """按新浪主用、东财兜底拉全量数据，返回 (a_data, us_data)。
    a_data: {页面代码: quote}；us_data: {页面名/代码: quote}。"""
    sina_syms = list(A_INDICES.values()) + list(A_STOCKS.values()) \
        + list(US_INDICES_SINA.values()) + list(US_STOCKS.values())
    sina = fetch_sina(sina_syms)
    a_data, us_data = {}, {}
    for code, sym in A_INDICES.items():
        q = sina.get(sym)
        if not sane(q):
            q = fetch_eastmoney_kline(EM_SECID[sym])
        if sane(q):
            a_data[code] = q
    for code, sym in A_STOCKS.items():
        q = sina.get(sym)
        if not sane(q):
            q = fetch_eastmoney_kline(EM_SECID[sym])
        if sane(q):
            a_data[code] = q
    for name, sym in US_INDICES_SINA.items():
        q = sina.get(sym)
        if not sane(q):
            q = fetch_eastmoney_kline(EM_SECID[sym])
        if sane(q):
            us_data[name] = q
    for name, secid in US_INDICES_EM.items():
        q = fetch_eastmoney_kline(secid)
        if sane(q):
            us_data[name] = q
    for tick, sym in US_STOCKS.items():
        q = sina.get(sym)
        if not sane(q):
            q = fetch_eastmoney_kline(EM_SECID[sym])
        if sane(q):
            us_data[tick] = q
    return a_data, us_data


# ---------------- HTML 替换 ----------------

def fmt_price(v):
    return f"{v:,.2f}"


def fmt_change(v):
    return f"{v:+.2f}"


def fmt_pct(v):
    return f"{v:+.2f}%"


def arrow(pct):
    return ("up", "▲") if pct >= 0 else ("down", "▼")


def find_article(html, needle, cls=None):
    """找到包含 needle 的 <article ...>...</article> 块，返回 (start, end, text)。
    cls 给出时只匹配 class="cls" 的 article（如 idx / stock / watch，同代码会出现在多类卡片里）。"""
    for m in re.finditer(r"<article\b.*?</article>", html, re.S):
        if cls and f'class="{cls}"' not in m.group(0)[:80]:
            continue
        if needle in m.group(0):
            return m.start(), m.end(), m.group(0)
    return None


def replace_once(text, pattern, repl):
    new, n = re.subn(pattern, repl, text, count=1)
    return new if n else text


def update_idx_card(html, code_or_name, q, is_sox=False):
    hit = find_article(html, code_or_name, cls="idx")
    if not hit:
        return html, False
    s, e, art = hit
    cls, arr = arrow(q["pct"])
    # 价格
    if is_sox:
        art = replace_once(art, r'<div class="idx-price mono">[^<]*</div>',
                           f'<div class="idx-price mono">{fmt_pct(q["pct"])}</div>')
    else:
        art = replace_once(art, r'<div class="idx-price mono">[^<]*</div>',
                           f'<div class="idx-price mono">{fmt_price(q["close"])}</div>')
    # 涨跌幅（含点数变化；没有点数的卡片只换百分比；费半卡片的文字说明不动）
    if not is_sox:
        def _chg(m):
            inner = m.group(2)
            if "&nbsp;" in inner:
                return (f'<span class="idx-change {cls}">{arr} {fmt_pct(q["pct"])}'
                        f' &nbsp;{fmt_change(q["change"])}</span>')
            return f'<span class="idx-change {cls}">{arr} {fmt_pct(q["pct"])}</span>'
        art = re.sub(r'<span class="idx-change (up|down)">(.*?)</span>', _chg, art, count=1)
    # 前收
    art = replace_once(art, r"前收 [\d,]+\.\d+",
                       f"前收 {fmt_price(q['prev'])}")
    # 幅度条：宽度 ≈ |涨跌幅| × 20，上限 100
    w = min(100, round(abs(q["pct"]) * 20))
    art = replace_once(art, r'<i style="width:\d+%;', f'<i style="width:{w}%;')
    return html[:s] + art + html[e:], True


def update_stock_card(html, code, q, currency):
    hit = find_article(html, code, cls="stock")
    if not hit:
        return html, False
    s, e, art = hit
    cls, arr = arrow(q["pct"])
    art = replace_once(art, r'<div class="stock-price mono">[^<]*</div>',
                       f'<div class="stock-price mono">{currency}{fmt_price(q["close"])}</div>')
    art = replace_once(art, r'<div class="stock-pct (up|down)">[^<]*</div>',
                       f'<div class="stock-pct {cls}">{arr} {fmt_pct(q["pct"])}</div>')
    # 涨跌额：只换 amt 开头的 "+28.00" 这类数字，后面的市值等文字不动；没有数字的（如“盘中报价”）不动
    art = re.sub(r'(<div class="stock-amt mono">)[+-][\d,]+\.\d{2}',
                 r'\g<1>' + fmt_change(q["change"]), art, count=1)
    return html[:s] + art + html[e:], True


def update_watch_card(html, code, q):
    hit = find_article(html, code, cls="watch")
    if not hit:
        return html, False
    s, e, art = hit
    cls, arr = arrow(q["pct"])
    art = replace_once(art, r'<div class="p mono">[^<]*</div>',
                       f'<div class="p mono">¥{fmt_price(q["close"])}</div>')
    art = replace_once(
        art, r'<div class="c" style="color:var\(--(up|down)\)">[^<]*</div>',
        f'<div class="c" style="color:var(--{cls})">{arr} {fmt_pct(q["pct"])}</div>')
    return html[:s] + art + html[e:], True


def page_date(html, pattern):
    m = re.search(pattern, html)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def main():
    with open(HTML, encoding="utf-8") as f:
        html = f.read()
    orig = html

    a_data, us_data = fetch_all()
    print(f"[拉取] A股 {len(a_data)}/15 项，美股 {len(us_data)}/10 项")
    if not a_data and not us_data:
        print("[退出] 一项都没拉到，不改文件")
        return 0

    # 页面现有数据日期（A股看 pill，美股看美股指数标题）
    a_md = page_date(html, r"数据截至 (\d+)月(\d+)日收盘")
    us_md = page_date(html, r"美股指数 · (\d+)月(\d+)日收盘")
    year = datetime.now().year
    a_page_date = date(year, *a_md) if a_md else None
    us_page_date = date(year, *us_md) if us_md else None

    # A股最新交易日（以任一指数的日期为准）
    a_dates = [q["date"] for q in a_data.values()]
    a_new_date = max(a_dates) if a_dates else None
    us_dates = [q["date"] for q in us_data.values()]
    us_new_date = max(us_dates) if us_dates else None

    a_advance = bool(a_new_date and (a_page_date is None or a_new_date > a_page_date))
    us_advance = bool(us_new_date and (us_page_date is None or us_new_date > us_page_date))
    print(f"[日期] 页面 A股 {a_page_date} -> 最新 {a_new_date}（更新：{a_advance}）"
          f"；页面美股 {us_page_date} -> 最新 {us_new_date}（更新：{us_advance}）")

    # ---- A股指数卡 + 跌幅最大标签 ----
    if a_advance:
        for code, q in a_data.items():
            if code in A_INDICES:
                html, _ = update_idx_card(html, code, q)
        # 跌幅最大标签：移到当日跌幅最大的 A股指数卡，其余恢复类别标签
        idx_cards = [(c, a_data[c]["pct"]) for c in A_INDICES if c in a_data]
        if idx_cards:
            worst = min(idx_cards, key=lambda kv: kv[1])[0]
            cat = {"000001": "大盘", "399001": "深市", "399006": "成长",
                   "000300": "蓝筹", "000688": "科创"}
            for code in A_INDICES:
                hit = find_article(html, code, cls="idx")
                if not hit:
                    continue
                s, e, art = hit
                tag_m = re.search(r'<span class="tag[^"]*"[^>]*>([^<]*)</span>', art)
                if not tag_m:
                    continue
                want = "跌幅最大" if code == worst else cat[code]
                if tag_m.group(1) == want:
                    continue
                if want == "跌幅最大":
                    art = art.replace(tag_m.group(0),
                                      '<span class="tag hot" style="background:var(--down-bg);color:var(--down)">跌幅最大</span>', 1)
                else:
                    art = art.replace(tag_m.group(0), f'<span class="tag">{want}</span>', 1)
                html = html[:s] + art + html[e:]
        # A股热门 + 观察池
        for code, q in a_data.items():
            if code in A_STOCKS:
                html, _ = update_stock_card(html, code + (".SH" if code in ("600519", "600036", "601318", "688981", "688256") else ".SZ"), q, "¥")
                html, _ = update_watch_card(html, code, q)

    # ---- 美股指数卡 ----
    if us_advance:
        for name, q in us_data.items():
            if name in US_INDICES_SINA or name in US_INDICES_EM:
                html, _ = update_idx_card(html, name, q, is_sox=(name == "费城半导体"))
        for tick, q in us_data.items():
            if tick in US_STOCKS:
                html, _ = update_stock_card(html, tick, q, "$")
        # NVDA KPI 卡
        if "NVDA" in us_data:
            q = us_data["NVDA"]
            m = re.search(r'<div class="kpi"><label>英伟达 NVDA</label>.*?</div>\s*</div>', html, re.S)
            if m:
                block = m.group(0)
                block = replace_once(block, r'<div class="val mono">\$[^<]*</div>',
                                     f'<div class="val mono">${fmt_price(q["close"])}</div>')
                block = re.sub(r'<div class="sub"[^>]*>[^<]*</div>',
                               f'<div class="sub" style="color:var(--{"up" if q["pct"] >= 0 else "down"});font-weight:700">{fmt_pct(q["pct"])} · ${fmt_change(q["change"])}</div>',
                               block, count=1)
                html = html[:m.start()] + block + html[m.end():]
        # 费半 KPI 卡
        if "费城半导体" in us_data:
            q = us_data["费城半导体"]
            m = re.search(r'<div class="kpi"><label>费城半导体指数</label>.*?</div>\s*</div>', html, re.S)
            if m:
                block = replace_once(m.group(0), r'<div class="val mono"[^>]*>[^<]*</div>',
                                     f'<div class="val mono" style="color:var(--{"up" if q["pct"] >= 0 else "down"})">{fmt_pct(q["pct"])}</div>')
                html = html[:m.start()] + block + html[m.end():]

    # ---- 成交额 KPI（A股）----
    if a_advance and "000001" in a_data and "399001" in a_data:
        total = (a_data["000001"]["amount"] + a_data["399001"]["amount"]) / 1e12
        sh_e = a_data["000001"]["amount"] / 1e8
        sz_e = a_data["399001"]["amount"] / 1e8
        m = re.search(r'<div class="kpi"><label>A股成交额 · .*?</label>.*?</div>\s*</div>', html, re.S)
        if m:
            block = m.group(0)
            block = re.sub(r"<label>A股成交额 · [^<]*</label>",
                           f"<label>A股成交额 · {a_new_date.month}/{a_new_date.day} 沪深两市</label>", block, count=1)
            block = replace_once(block, r'<div class="val mono">[\d.]+ <span[^<]*>万亿</span></div>',
                                 f'<div class="val mono">{total:.2f} <span style="font-size:14px">万亿</span></div>')
            block = re.sub(r'<div class="sub">[^<]*</div>',
                           f'<div class="sub">沪深两市合计 · 上证 {sh_e:,.0f} 亿 + 深证 {sz_e:,.0f} 亿</div>', block, count=1)
            html = html[:m.start()] + block + html[m.end():]

    # ---- 涨跌家数：接不到自动数据时，日期推进就把它中性化，绝不拿旧数字冒充新数字 ----
    if a_advance:
        m = re.search(r'<div class="kpi"><label>A股涨 / 跌家数</label>.*?</div>\s*</div>', html, re.S)
        if m and "暂不自动更新" not in m.group(0):
            block = m.group(0)
            block = re.sub(r'<span style="color:var\(--up\)">[^<]*</span>', '<span style="color:var(--muted)">—</span>', block, count=1)
            block = re.sub(r'<span style="color:var\(--down\)">[^<]*</span>', '<span style="color:var(--muted)">—</span>', block, count=1)
            block = re.sub(r'<div class="sub">[^<]*</div>', '<div class="sub">涨跌家数暂不自动更新</div>', block, count=1)
            html = html[:m.start()] + block + html[m.end():]
        m = re.search(r'<strong>A股市场宽度 · [^<]*</strong><span[^>]*>[^<]*</span>', html)
        if m and "暂不自动更新" not in m.group(0):
            html = html[:m.start()] + (f'<strong>A股市场宽度 · {a_new_date.month}/{a_new_date.day}</strong>'
                                       '<span style="font-size:13px;color:var(--muted)">涨跌家数暂不自动更新（见交易所盘后统计）</span>') + html[m.end():]
            html = re.sub(r'<span>🔴 上涨 <b>[^<]*</b></span>', '<span>🔴 上涨 <b>—</b></span>', html, count=1)
            html = re.sub(r'<span>🟢 下跌 <b>[^<]*</b></span>', '<span>🟢 下跌 <b>—</b></span>', html, count=1)
            html = re.sub(r'<span>近 [^<]*</span>', '<span>涨停数暂不自动更新</span>', html, count=1)

    # ---- 分组平均（防御/成长/周期，按观察池当日涨跌幅简单平均）----
    if a_advance:
        groups = {"def": ["600519", "000333", "600036", "601318"],
                  "gro": ["300308", "300502", "688256", "688981"],
                  "cyc": ["300750", "002594"]}
        avgs = {}
        for g, codes in groups.items():
            vals = [a_data[c]["pct"] for c in codes if c in a_data]
            avgs[g] = sum(vals) / len(vals) if vals else None
        frames = list(re.finditer(r'<div class="avg mono"[^>]*>[^<]*</div>', html))
        for (g, frame) in zip(["def", "gro", "cyc"], frames):
            if avgs[g] is None:
                continue
            cls, arr = arrow(avgs[g])
            new = (f'<div class="avg mono" style="color:var(--{cls})">'
                   f'{fmt_pct(avgs[g])}</div>')
            html = html[:frame.start()] + new + html[frame.end():]
        # 分析区引言里的分组平均与日期
        if all(v is not None for v in avgs.values()):
            html = re.sub(r"防御组平均 <b[^>]*>[^<]*</b>",
                          f"防御组平均 <b style=\"color:var(--{'up' if avgs['def'] >= 0 else 'down'})\">{fmt_pct(avgs['def'])}</b>", html, count=1)
            html = re.sub(r"AI 成长组平均 <b[^>]*>[^<]*</b>",
                          f"AI 成长组平均 <b style=\"color:var(--{'up' if avgs['gro'] >= 0 else 'down'})\">{fmt_pct(avgs['gro'])}</b>", html, count=1)
        html = re.sub(r"(\d+)月(\d+)日这一天恰好是一次压力测试",
                      f"{a_new_date.month}月{a_new_date.day}日这一天恰好是一次压力测试", html, count=1)

    # ---- 日期与说明文字 ----
    def set_dates():
        nonlocal html
        if a_advance:
            html = re.sub(r"数据截至 \d+月\d+日收盘",
                          f"数据截至 {a_new_date.month}月{a_new_date.day}日收盘", html, count=1)
            html = re.sub(r"A股指数 · \d+月\d+日收盘",
                          f"A股指数 · {a_new_date.month}月{a_new_date.day}日收盘", html, count=1)
            html = re.sub(r"A股选股分析 · 观察池与框架（\d+/\d+ 收盘）",
                          f"A股选股分析 · 观察池与框架（{a_new_date.month}/{a_new_date.day} 收盘）", html, count=1)
            html = re.sub(r"价格均为 <b>\d+年\d+月\d+日收盘价（Finnhub 核实口径）</b>",
                          f"价格均为 <b>{a_new_date.year}年{a_new_date.month}月{a_new_date.day}日收盘价（新浪公开行情口径）</b>", html, count=1)
        if us_advance:
            html = re.sub(r"美股指数 · \d+月\d+日收盘（美东）",
                          f"美股指数 · {us_new_date.month}月{us_new_date.day}日收盘（美东）", html, count=1)
    set_dates()

    # 快照说明 -> 自动更新说明（只在旧文案还在时改一次）
    if "这是静态快照页，不是实时行情。" in html:
        a_s = f"{a_new_date.month}月{a_new_date.day}日" if a_new_date else "最新交易日"
        us_s = f"{us_new_date.month}月{us_new_date.day}日" if us_new_date else "最新交易日"
        new_note = (f"<div><b>本页由 GitHub Actions 每天收盘后自动更新。</b>"
                    f"最新数据为 A股 {a_s}收盘、美股 {us_s}收盘（美东），由新浪财经公开行情接口抓取；"
                    f"指数、热门个股与观察池的价格每天更新，涨跌家数、PE 等暂不自动更新。"
                    f"下方“为什么跌”等文字复盘写的是 12月4日那天的事，仅供参考。"
                    f"本页内容为一般性研究，不是买卖建议。</div>")
        html = re.sub(r"<div><b>这是静态快照页，不是实时行情。</b>.*?</div>",
                      new_note, html, count=1, flags=re.S)
    # Cloudflare 三步说明 -> GitHub 自动部署说明（只在旧文案还在时改一次）
    if "每天更新 = 覆盖上传" in html:
        html = re.sub(
            r'<div class="step"><div class="step-num">2</div><h4>Cloudflare Pages 直传</h4><p>.*?</p></div>',
            '<div class="step"><div class="step-num">2</div><h4>Cloudflare Pages 接 GitHub</h4><p>Pages 项目已接本仓库（生产分支 main），检测到提交就自动部署，链接不变。</p></div>',
            html, count=1, flags=re.S)
        html = re.sub(
            r'<div class="step"><div class="step-num">3</div><h4>每天更新 = 覆盖上传</h4><p>.*?</p></div>',
            '<div class="step"><div class="step-num">3</div><h4>每天自动更新</h4><p>GitHub Actions 在每个交易日北京时间 17:05 左右拉取收盘价、更新本页并提交，Cloudflare 随后自动部署，全程不用手动点。</p></div>',
            html, count=1, flags=re.S)
        html = re.sub(
            r'<p style="font-size:13px;color:var\(--muted\);line-height:1.6;margin-top:10px">想要真正.*?</p>',
            '<p style="font-size:13px;color:var(--muted);line-height:1.6;margin-top:10px">自动更新由仓库里的 .github/workflows/daily-update.yml 与 scripts/update.py 实现，行情来自新浪财经公开接口（标普500 / 罗素2000 走东财接口兜底）。非交易日不提交；接口拉不到数时当天的数字保持上一版，绝不编造。</p>',
            html, count=1, flags=re.S)
    # 页脚数据来源口径
    if a_advance or us_advance:
        a_txt = f"{a_new_date.year}年{a_new_date.month}月{a_new_date.day}日" if a_new_date else "最新交易日"
        us_txt = f"{us_new_date.year}年{us_new_date.month}月{us_new_date.day}日" if us_new_date else "最新交易日"
        html = re.sub(r"均为 2026年12月4日收盘口径，抓取于 2026年12月5日",
                      f"A股为 {a_txt}收盘口径，美股为 {us_txt}收盘口径，由 GitHub Actions 自动抓取更新",
                      html, count=1)

    if html == orig:
        print("[结果] 没有任何改动，不提交")
        return 0
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(html)
    print("[结果] index.html 已更新")
    return 0


if __name__ == "__main__":
    sys.exit(main())
