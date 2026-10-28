# 中国煤炭工业协会四类统计数据爬虫

抓取“统计数据”栏目中 2012—2025 年以下四类标题：

- 大型企业原煤产量
- 大型煤炭企业掘进工作面月均单进
- 大型煤炭企业回采工作面月均单产
- 大型企业洗煤总产量

其中 2012—2013 年网站使用“**大型企业洗精煤产量**”这一旧标题，脚本会自动归入“洗煤总产量”；“原煤产量前十名/排名”等相近但不同的数据会排除。

脚本不会把不同年份的表格硬套进一个固定列结构。它同时保存：

1. 原始详情页 HTML、正文纯文本、图片和附件；
2. 每张表的原始单元格、行列位置、`rowspan`、`colspan`；
3. 可直接查看的 CSV 和 Excel 汇总文件。

## 运行

必须使用工作区指定的小美搭档 Python：

```bash
cd projects/coalchina-statistics-scraper
~/Library/Application\ Support/xiaomei-cowork/Python311/python/bin/python3 coalchina_scraper.py
```

首次建议只扫描目录，检查命中文章数，不下载详情页：

```bash
~/Library/Application\ Support/xiaomei-cowork/Python311/python/bin/python3 coalchina_scraper.py --discover-only
```

小范围验证：

```bash
~/Library/Application\ Support/xiaomei-cowork/Python311/python/bin/python3 coalchina_scraper.py --max-list-pages 2 --max-articles 3 --output-dir data-smoke
```

中断后可以直接用同一命令重跑。已保存的详情页 HTML 和文章索引会复用；索引和汇总文件会根据本次结果重新生成。需要重新检查网站目录时，加 `--refresh-index`。

常用参数：

```text
--start-year 2012       起始年份
--end-year 2025         结束年份
--delay 1.0             每次请求后的等待秒数
--timeout 30            单次请求超时秒数
--retries 3             网络重试次数
--output-dir data       输出目录
--discover-only         只扫描目录，不抓详情
--max-list-pages N      只扫描前 N 页（测试用）
--max-articles N        只抓前 N 篇（测试用）
--refresh-index         重新扫描网站目录
--batch-size 40         每批最多请求数
--batch-pause 30        每批之间暂停秒数
--block-backoff 120     收到 403/429 后的初始退避秒数
--cookies-file FILE     登录后导出的 Netscape 格式 cookies.txt
```

## 输出结构

```text
data/
├── index/
│   ├── discovered_articles.csv
│   └── discovered_articles.json
├── raw/
│   ├── html/<年份>/<文章ID>.html
│   └── assets/<文章ID>/...
├── parsed/tables/<文章ID>_table_XX.csv
└── output/
    ├── articles.csv
    ├── table_cells.csv
    ├── assets.csv
    ├── coalchina_2012_2025.xlsx
    └── run_summary.json
```

`table_cells.csv` 是跨年份最稳妥的统一数据层。每行是一枚原始单元格，并保留文章指标、年份、期间、表序号、原始行列号和合并跨度。由此既能统一检索，也能还原旧表结构。

## 按每年最大覆盖月份筛选并生成图表

完成抓取后运行：

```bash
~/Library/Application\ Support/xiaomei-cowork/Python311/python/bin/python3 analyze_selected_data.py
```

脚本按“自然年 × 四类指标”分类，以标题中的覆盖月份数和结束月选择最广标题；原标题不会改写。同月同名重复稿按抓取成功状态、发布日期和文章 ID 稳定去重。输出位于 `data/analysis/`：

- `selected_titles.csv`：每年每类最终保留的原标题；
- `coalchina_selected_data.csv`：所选标题下的列名和全部月份数值；
- `analysis_charts.html`：四类指标的年度期末值、增长率图表和来源表；
- `analysis_summary.json`：数据量和列结构摘要。

## 注意

- 默认设置了请求间隔，请勿把延迟调得过低。
- 站点有临时限流；脚本会分批暂停，对 403/429 长退避重试，并把最终失败写入 `articles.csv`。
- 部分详情页以 HTTP 200 返回“请先登录网站”。脚本会识别为 `login_required`，不会误当成功；如有合法会员会话，可从浏览器导出 Netscape 格式 `cookies.txt` 后用 `--cookies-file` 重跑。
- 网页内容和附件只作为数据保存，不会被脚本执行。
- 网站后续新增年份时，可修改 `--end-year`；标题分类规则集中在脚本顶部的 `SERIES_PATTERNS`。
