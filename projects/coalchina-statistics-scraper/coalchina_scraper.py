#!/usr/bin/env python3
"""Download and normalize four CoalChina statistical series (2012-2025).

The crawler deliberately keeps every original response and attachment. Parsed
tables are additionally exported as per-table CSV files and as a lossless cell
ledger, so tables with different shapes, headers, rowspans, or colspans can be
combined without inventing a common schema.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.cookiejar
import json
import logging
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag
from openpyxl import Workbook


BASE_URL = "https://www.coalchina.org.cn/"
LIST_URL = urljoin(BASE_URL, "index.php?m=content&c=index&a=lists&catid=67")
USER_AGENT = "CoalChinaStatisticsResearch/1.0 (polite archival crawler)"
DOWNLOAD_EXTENSIONS = {
    ".csv", ".doc", ".docx", ".gif", ".jpeg", ".jpg", ".pdf", ".png",
    ".rar", ".xls", ".xlsx", ".zip",
}

# Ordered from more specific to less specific. Historical wording varies.
SERIES_PATTERNS = (
    ("掘进工作面月均单进", re.compile(r"大型(?:煤炭)?企业.*掘进工作面.*(?:月均)?单进")),
    ("回采工作面月均单产", re.compile(r"大型(?:煤炭)?企业.*(?:回采|采煤)工作面.*(?:月均)?单产")),
    ("洗煤总产量", re.compile(r"大型(?:煤炭)?企业.*(?:洗煤|洗精煤|选煤).*(?:总)?产量")),
    ("原煤产量", re.compile(r"大型(?:煤炭)?企业.*原煤产量")),
)


@dataclass(frozen=True)
class ArticleRef:
    article_id: str
    title: str
    url: str
    published_date: str
    title_year: int
    period: str
    series: str


class LoginRequiredError(RuntimeError):
    """The site returned its login prompt instead of article data."""


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("\u3000", " ")).strip()


def classify_title(title: str) -> str | None:
    compact = re.sub(r"\s+", "", title)
    for name, pattern in SERIES_PATTERNS:
        if pattern.search(compact):
            if name == "原煤产量" and re.search(r"前(?:十|10)名|排名", compact):
                return None
            return name
    return None


def title_year(title: str) -> int | None:
    match = re.search(r"(?<!\d)(20\d{2})年", title)
    return int(match.group(1)) if match else None


def title_period(title: str) -> str:
    match = re.search(r"20\d{2}年\s*([^大]*?月)", title)
    return normalize_space(match.group(1)) if match else ""


def article_id_from_url(url: str) -> str:
    query_id = parse_qs(urlparse(url).query).get("id", [""])[0]
    if query_id:
        return query_id
    match = re.search(r"(?:show-|/)(\d+)(?:[-./]|$)", url)
    return match.group(1) if match else hashlib.sha256(url.encode()).hexdigest()[:12]


def soup_from_bytes(body: bytes) -> BeautifulSoup:
    # The production site is GBK/GB18030, while fixtures and a few migrated
    # pages are UTF-8. Decode strictly so malformed guesses cannot silently
    # turn the document into an empty tree.
    try:
        decoded = body.decode("utf-8")
    except UnicodeDecodeError:
        decoded = body.decode("gb18030", errors="replace")
    return BeautifulSoup(decoded, "lxml")


def is_login_required(body: bytes) -> bool:
    return b"m=member&c=index&a=login" in body and b"showMsg" in body


def parse_listing(body: bytes, start_year: int, end_year: int) -> list[ArticleRef]:
    soup = soup_from_bytes(body)
    listing = soup.select_one("ul.list")
    if listing is None:
        raise ValueError("Could not find the statistics list (ul.list)")

    found: list[ArticleRef] = []
    for item in listing.select("li"):
        link = item.find("a", href=True)
        if not link:
            continue
        title = normalize_space(link.get_text(" ", strip=True))
        year = title_year(title)
        series = classify_title(title)
        if year is None or series is None or not start_year <= year <= end_year:
            continue
        date_node = item.select_one("span.rt")
        url = urljoin(BASE_URL, link["href"])
        found.append(
            ArticleRef(
                article_id=article_id_from_url(url),
                title=title,
                url=url,
                published_date=normalize_space(date_node.get_text()) if date_node else "",
                title_year=year,
                period=title_period(title),
                series=series,
            )
        )
    return found


def max_page_from_listing(body: bytes) -> int:
    soup = soup_from_bytes(body)
    pages = [1]
    for link in soup.select("#pages a[href]"):
        values = parse_qs(urlparse(link["href"]).query).get("page", [])
        pages.extend(int(value) for value in values if value.isdigit())
    return max(pages)


def find_article_content(soup: BeautifulSoup) -> Tag:
    selectors = (
        "#Article .content",
        "#Article td.content",
        "#Zoom",
        ".article-content",
        ".content",
    )
    for selector in selectors:
        node = soup.select_one(selector)
        if isinstance(node, Tag):
            return node
    raise ValueError("Could not locate article content")


def iter_table_cells(table: Tag) -> Iterable[dict[str, object]]:
    """Yield source cells plus spans; this is lossless for irregular tables."""
    row_number = 0
    for tr in table.find_all("tr"):
        # Ignore rows belonging to a nested table.
        if tr.find_parent("table") is not table:
            continue
        row_number += 1
        column_number = 0
        for cell in tr.find_all(["th", "td"], recursive=False):
            column_number += 1
            yield {
                "source_row": row_number,
                "source_column": column_number,
                "cell_type": cell.name,
                "rowspan": int(cell.get("rowspan", 1) or 1),
                "colspan": int(cell.get("colspan", 1) or 1),
                "value": normalize_space(cell.get_text(" ", strip=True)),
            }


def safe_filename(name: str, fallback: str) -> str:
    clean = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", name).strip(" ._")
    return clean[:150] or fallback


class CoalChinaCrawler:
    def __init__(
        self,
        output_dir: Path,
        delay: float,
        timeout: float,
        retries: int,
        batch_size: int,
        batch_pause: float,
        block_backoff: float,
        cookies_file: Path | None,
    ):
        self.output_dir = output_dir
        self.delay = delay
        self.timeout = timeout
        self.retries = retries
        self.batch_size = batch_size
        self.batch_pause = batch_pause
        self.block_backoff = block_backoff
        self.request_count = 0
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
        })
        adapter = requests.adapters.HTTPAdapter(max_retries=retries)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.has_auth_cookies = cookies_file is not None
        if cookies_file is not None:
            jar = http.cookiejar.MozillaCookieJar(str(cookies_file))
            jar.load(ignore_discard=True, ignore_expires=True)
            self.session.cookies.update(jar)

    def get(self, url: str) -> bytes:
        if self.batch_size > 0 and self.request_count and self.request_count % self.batch_size == 0:
            logging.info("Polite batch pause for %.1f seconds", self.batch_pause)
            time.sleep(self.batch_pause)
        for attempt in range(self.retries + 1):
            response = self.session.get(url, timeout=self.timeout)
            self.request_count += 1
            if response.status_code not in {403, 429}:
                response.raise_for_status()
                time.sleep(self.delay)
                return response.content
            retry_after = response.headers.get("Retry-After", "")
            wait = float(retry_after) if retry_after.isdigit() else self.block_backoff * (attempt + 1)
            logging.warning(
                "Server returned %s; waiting %.1f seconds before retry %s/%s",
                response.status_code,
                wait,
                attempt + 1,
                self.retries,
            )
            response.close()
            if attempt < self.retries:
                time.sleep(wait)
        response.raise_for_status()
        raise AssertionError("unreachable")

    def discover(
        self, start_year: int, end_year: int, max_list_pages: int | None = None
    ) -> list[ArticleRef]:
        first = self.get(LIST_URL)
        total_pages = max_page_from_listing(first)
        if max_list_pages is not None:
            total_pages = min(total_pages, max_list_pages)
        logging.info("Statistics listing has %s page(s) to inspect", total_pages)

        refs: dict[str, ArticleRef] = {}
        for page in range(1, total_pages + 1):
            body = first if page == 1 else self.get(f"{LIST_URL}&page={page}")
            for ref in parse_listing(body, start_year, end_year):
                refs[ref.article_id] = ref
            logging.info("Listing %s/%s: %s matching article(s)", page, total_pages, len(refs))
        return sorted(refs.values(), key=lambda ref: (ref.title_year, ref.published_date, ref.article_id))

    def download_asset(self, url: str, target_dir: Path, sequence: int) -> tuple[str, str]:
        body = self.get(url)
        url_name = Path(urlparse(url).path).name
        filename = safe_filename(url_name, f"asset_{sequence:03d}")
        target = target_dir / filename
        if target.exists() and hashlib.sha256(target.read_bytes()).digest() != hashlib.sha256(body).digest():
            target = target.with_name(f"{target.stem}_{sequence:03d}{target.suffix}")
        target.write_bytes(body)
        return str(target.relative_to(self.output_dir)), hashlib.sha256(body).hexdigest()

    def archive_article(self, ref: ArticleRef) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]]]:
        html_dir = self.output_dir / "raw" / "html" / str(ref.title_year)
        asset_dir = self.output_dir / "raw" / "assets" / ref.article_id
        table_dir = self.output_dir / "parsed" / "tables"
        for directory in (html_dir, asset_dir, table_dir):
            directory.mkdir(parents=True, exist_ok=True)

        html_path = html_dir / f"{ref.article_id}.html"
        if html_path.exists():
            body = html_path.read_bytes()
            if is_login_required(body) and self.has_auth_cookies:
                body = self.get(ref.url)
                html_path.write_bytes(body)
        else:
            body = self.get(ref.url)
            html_path.write_bytes(body)

        if is_login_required(body):
            raise LoginRequiredError("The article requires a logged-in CoalChina session")

        soup = soup_from_bytes(body)
        content = find_article_content(soup)
        text_path = html_dir / f"{ref.article_id}.txt"
        text_path.write_text(normalize_space(content.get_text("\n", strip=True)), encoding="utf-8")

        assets: list[dict[str, object]] = []
        seen_urls: set[str] = set()
        candidates: list[str] = []
        candidates.extend(node["src"] for node in content.select("img[src]"))
        candidates.extend(node["href"] for node in content.select("a[href]"))
        for raw_url in candidates:
            url = urljoin(ref.url, raw_url)
            if url in seen_urls:
                continue
            suffix = Path(urlparse(url).path).suffix.lower()
            if suffix not in DOWNLOAD_EXTENSIONS:
                continue
            seen_urls.add(url)
            try:
                local_path, sha256 = self.download_asset(url, asset_dir, len(assets) + 1)
                assets.append({
                    "article_id": ref.article_id,
                    "source_url": url,
                    "local_path": local_path,
                    "sha256": sha256,
                    "status": "ok",
                    "error": "",
                })
            except Exception as exc:  # retain the failed URL in the manifest
                assets.append({
                    "article_id": ref.article_id,
                    "source_url": url,
                    "local_path": "",
                    "sha256": "",
                    "status": "error",
                    "error": str(exc),
                })

        cell_records: list[dict[str, object]] = []
        for table_index, table in enumerate(content.find_all("table"), start=1):
            rows = list(iter_table_cells(table))
            if not rows:
                continue
            for row in rows:
                cell_records.append({
                    "article_id": ref.article_id,
                    "series": ref.series,
                    "title_year": ref.title_year,
                    "period": ref.period,
                    "table_index": table_index,
                    **row,
                })
            table_path = table_dir / f"{ref.article_id}_table_{table_index:02d}.csv"
            with table_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(cell_records[-1].keys()))
                writer.writeheader()
                writer.writerows(cell_records[-len(rows):])

        article = {
            **asdict(ref),
            "html_path": str(html_path.relative_to(self.output_dir)),
            "text_path": str(text_path.relative_to(self.output_dir)),
            "html_sha256": hashlib.sha256(body).hexdigest(),
            "table_count": len({record["table_index"] for record in cell_records}),
            "asset_count": len(assets),
            "status": "ok",
            "error": "",
        }
        return article, cell_records, assets


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows and not fieldnames:
        return
    columns = fieldnames or list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_workbook(path: Path, datasets: dict[str, list[dict[str, object]]]) -> None:
    workbook = Workbook(write_only=True)
    for sheet_name, rows in datasets.items():
        sheet = workbook.create_sheet(sheet_name)
        if not rows:
            continue
        columns = list(rows[0].keys())
        sheet.append(columns)
        for row in rows:
            sheet.append([row.get(column, "") for column in columns])
    # Remove the automatically created empty sheet if present.
    if "Sheet" in workbook.sheetnames:
        del workbook["Sheet"]
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=2012)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    parser.add_argument("--delay", type=float, default=1.0, help="seconds after every request")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--max-list-pages", type=int)
    parser.add_argument("--max-articles", type=int)
    parser.add_argument("--discover-only", action="store_true")
    parser.add_argument("--refresh-index", action="store_true", help="ignore an existing discovery index")
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--batch-pause", type=float, default=30.0)
    parser.add_argument("--block-backoff", type=float, default=120.0)
    parser.add_argument(
        "--cookies-file",
        type=Path,
        help="Netscape-format cookies.txt exported from a logged-in browser",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.start_year > args.end_year:
        raise SystemExit("--start-year cannot be greater than --end-year")

    crawler = CoalChinaCrawler(
        args.output_dir,
        args.delay,
        args.timeout,
        args.retries,
        args.batch_size,
        args.batch_pause,
        args.block_backoff,
        args.cookies_file,
    )
    cached_index = args.output_dir / "index" / "discovered_articles.json"
    if cached_index.exists() and not args.refresh_index and args.max_list_pages is None:
        cached_rows = json.loads(cached_index.read_text(encoding="utf-8"))
        refs = [ArticleRef(**row) for row in cached_rows]
        refs = [ref for ref in refs if args.start_year <= ref.title_year <= args.end_year]
        logging.info("Reused %s article reference(s) from the discovery index", len(refs))
    else:
        refs = crawler.discover(args.start_year, args.end_year, args.max_list_pages)
    if args.max_articles is not None:
        refs = refs[: args.max_articles]
    manifest_rows = [asdict(ref) for ref in refs]
    write_csv(args.output_dir / "index" / "discovered_articles.csv", manifest_rows)
    (args.output_dir / "index" / "discovered_articles.json").write_text(
        json.dumps(manifest_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logging.info("Discovered %s target article(s)", len(refs))
    if args.discover_only:
        return 0

    articles: list[dict[str, object]] = []
    cells: list[dict[str, object]] = []
    assets: list[dict[str, object]] = []
    for index, ref in enumerate(refs, start=1):
        try:
            article, article_cells, article_assets = crawler.archive_article(ref)
            articles.append(article)
            cells.extend(article_cells)
            assets.extend(article_assets)
        except LoginRequiredError as exc:
            logging.warning("Login required for article %s (%s)", ref.article_id, ref.title)
            articles.append({
                **asdict(ref),
                "html_path": f"raw/html/{ref.title_year}/{ref.article_id}.html",
                "text_path": "",
                "html_sha256": "",
                "table_count": 0,
                "asset_count": 0,
                "status": "login_required",
                "error": str(exc),
            })
        except Exception as exc:
            logging.exception("Failed article %s (%s)", ref.article_id, ref.title)
            articles.append({
                **asdict(ref),
                "html_path": "",
                "text_path": "",
                "html_sha256": "",
                "table_count": 0,
                "asset_count": 0,
                "status": "error",
                "error": str(exc),
            })
        logging.info("Article %s/%s complete", index, len(refs))

    output = args.output_dir / "output"
    write_csv(output / "articles.csv", articles)
    write_csv(output / "table_cells.csv", cells)
    write_csv(
        output / "assets.csv",
        assets,
        ["article_id", "source_url", "local_path", "sha256", "status", "error"],
    )
    write_workbook(output / f"coalchina_{args.start_year}_{args.end_year}.xlsx", {
        "articles": articles,
        "table_cells": cells,
        "assets": assets,
    })
    run_meta = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "start_year": args.start_year,
        "end_year": args.end_year,
        "articles": len(articles),
        "successful_articles": sum(row["status"] == "ok" for row in articles),
        "login_required_articles": sum(row["status"] == "login_required" for row in articles),
        "table_cells": len(cells),
        "assets": len(assets),
    }
    (output / "run_summary.json").write_text(
        json.dumps(run_meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logging.info("Finished: %s", json.dumps(run_meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
