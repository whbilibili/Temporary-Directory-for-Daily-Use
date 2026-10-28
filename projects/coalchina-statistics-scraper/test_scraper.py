import unittest

from coalchina_scraper import (
    classify_title,
    is_login_required,
    max_page_from_listing,
    parse_listing,
    title_period,
)


class ScraperTests(unittest.TestCase):
    def test_classifies_all_four_series_and_variants(self):
        self.assertEqual(classify_title("2025年1-2月大型企业原煤产量（万吨）"), "原煤产量")
        self.assertEqual(classify_title("2012年1-9月大型煤炭企业洗煤总产量"), "洗煤总产量")
        self.assertEqual(classify_title("2012年1-9月大型企业洗精煤产量（万吨）"), "洗煤总产量")
        self.assertEqual(classify_title("大型煤炭企业掘进工作面单进"), "掘进工作面月均单进")
        self.assertEqual(classify_title("大型煤炭企业采煤工作面月均单产"), "回采工作面月均单产")
        self.assertIsNone(classify_title("2012年秦皇岛煤炭价格"))
        self.assertIsNone(classify_title("2017年全国大型煤炭企业原煤产量前十名完成情况"))

    def test_period(self):
        self.assertEqual(title_period("2025年1-2月大型企业原煤产量"), "1-2月")
        self.assertEqual(title_period("2024年11月大型企业原煤产量"), "11月")

    def test_listing_is_scoped_and_deduplicable(self):
        html = """
        <ul class="list lh24 f14">
          <li><span class="rt">2025-05-06</span>·<a href="/index.php?m=content&amp;a=show&amp;id=157588">2025年1-2月大型煤炭企业回采工作面月均单产（吨）</a></li>
          <li><span class="rt">2011-01-01</span>·<a href="/index.php?id=1">2011年大型企业原煤产量</a></li>
          <li><span class="rt">2024-01-01</span>·<a href="/index.php?id=2">2024年煤炭价格</a></li>
        </ul>
        <div id="pages"><a href="?page=45">45</a></div>
        """.encode()
        rows = parse_listing(html, 2012, 2025)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].article_id, "157588")
        self.assertEqual(max_page_from_listing(html), 45)

    def test_missing_list_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "ul.list"):
            parse_listing(b"<html></html>", 2012, 2025)

    def test_detects_login_prompt_that_uses_http_200(self):
        prompt = b'<div class="showMsg"><a href="?m=member&c=index&a=login">login</a></div>'
        self.assertTrue(is_login_required(prompt))
        self.assertFalse(is_login_required(b"<div id='Article'>data</div>"))


if __name__ == "__main__":
    unittest.main()
