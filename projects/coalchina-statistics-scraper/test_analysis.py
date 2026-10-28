import unittest

from analyze_selected_data import parse_coverage, parse_data_rows, select_widest_titles


class AnalysisTests(unittest.TestCase):
    def test_parse_coverage_variants(self):
        self.assertEqual(parse_coverage("2024年1-11月大型企业原煤产量（万吨）"), (1, 11))
        self.assertEqual(parse_coverage("2024年1—12月大型企业原煤产量"), (1, 12))
        self.assertEqual(parse_coverage("2024年3月大型企业原煤产量"), (3, 3))

    def test_widest_title_wins_without_changing_title(self):
        short = {
            "series": "原煤产量", "title_year": "2024", "title": "2024年1-2月原标题",
            "status": "ok", "published_date": "2024-03-01", "article_id": "1",
        }
        wide = {
            "series": "原煤产量", "title_year": "2024", "title": "2024年1-11月原标题（万吨）",
            "status": "ok", "published_date": "2024-12-01", "article_id": "2",
        }
        result = select_widest_titles([short, wide])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], wide["title"])
        self.assertEqual(result[0]["coverage_end_month"], 11)

    def test_parse_realistic_table(self):
        headers, rows = parse_data_rows([
            ["2024年1-2月大型企业原煤产量（万吨）"],
            ["", "原煤产量", "同比增加", "增长率%"],
            ["2月", "100", "5", "5.3"],
        ])
        self.assertEqual(headers, ["月份", "原煤产量", "同比增加", "增长率%"])
        self.assertEqual(rows[0]["原煤产量"], "100")

    def test_rejects_invalid_month_range(self):
        with self.assertRaises(ValueError):
            parse_coverage("2024年1-13月大型企业原煤产量")


if __name__ == "__main__":
    unittest.main()

