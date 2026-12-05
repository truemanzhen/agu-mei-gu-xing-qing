# A股美股行情页

每天自动更新的静态行情页，由 Cloudflare Pages 部署在
https://agu-mei-gu-xing-qing.pages.dev/ 。

## 怎么自动更新的

- `index.html`：页面本身（单文件，样式和数据都在里面）。
- `.github/workflows/daily-update.yml`：GitHub Actions 定时任务，
  每周一至周五 UTC 09:05（北京时间 17:05，A股收盘后）运行一次。
- `scripts/update.py`：更新脚本（只用 Python 标准库，不用装任何包）。
  拉取最新一个交易日的收盘价，替换 `index.html` 里的对应数字和日期，
  有变化才提交；没变化（非交易日、节假日）就不提交。
- Cloudflare Pages 项目接了这个仓库（生产分支 `main`），
  检测到提交就自动部署，链接不变。

## 行情来源（公开接口，不用 key）

主用新浪财经公开接口 `hq.sinajs.cn`：A股 5 个指数、10 只观察股、
美股三大指数（道琼斯、纳斯达克、纳斯达克100）与费城半导体、
美股热门股（NVDA、AAPL、MSFT、TSLA、GOOGL、AMZN）。
标普500 与罗素2000 在新浪没有公开代码，走东财日 K 线接口
`push2his.eastmoney.com` 兜底；东财接口在 GitHub Runner 上若不可达，
这两张卡就保持上一版数字，脚本绝不编造。

## 更新范围与已知局限

- 每天更新：A股/美股指数、热门个股、观察池 10 只的价格与涨跌幅、
  沪深两市成交额、分组平均涨跌幅、数据日期。
- 不更新：涨跌家数（没有接免费的盘后统计接口，页面里会写“暂不自动更新”）、
  PE / 股息率（仍为 2026-12-04 的 Finnhub 口径）、文字复盘（写的是 12月4日那天的事）。
- 页面内容为一般性研究，不是买卖建议。

## 手动触发一次

仓库 → Actions → “每日更新行情页” → Run workflow。
