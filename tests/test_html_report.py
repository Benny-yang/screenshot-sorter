import json
import re
import unittest

from sorter.html_report import ReportExtras, render_report
from sorter.result_store import SortedRecord


def make_record(content_hash="h1", category="restaurant", fields=None, **overrides):
    values = dict(
        content_hash=content_hash,
        file_name=f"{content_hash}.png",
        source_path=f"/shots/{content_hash}.png",
        captured_on="2024-05-12",
        category=category,
        fields=fields if fields is not None else {"name": "一蘭拉麵", "location": "信義區"},
        is_confident=True,
        error="",
    )
    values.update(overrides)
    return SortedRecord(**values)


def embedded_data(html: str) -> dict:
    match = re.search(
        r'<script id="sorter-data" type="application/json">(.*?)</script>', html, re.S
    )
    return json.loads(match.group(1))


class RenderReportTest(unittest.TestCase):
    def test_every_record_is_embedded_with_labels(self):
        html = render_report([make_record("h1"), make_record("h2", category="book",
                                                             fields={"title": "原子習慣"})], "thumbs")

        data = embedded_data(html)

        self.assertEqual([item["hash"] for item in data["items"]], ["h1", "h2"])
        first = data["items"][0]
        self.assertEqual(first["categoryLabel"], "餐廳／美食")
        self.assertEqual(first["fields"], [["店名", "一蘭拉麵"], ["位置", "信義區"]])
        self.assertEqual(first["thumbnail"], "thumbs/h1.jpg")
        self.assertTrue(first["original"].startswith("file://"))

    def test_book_card_links_to_bookstore_search(self):
        record = make_record("h1", category="book", fields={"title": "原子習慣 & 你"})

        item = embedded_data(render_report([record], "thumbs"))["items"][0]

        self.assertEqual(item["storeUrl"],
                         "https://search.books.com.tw/search/query/key/%E5%8E%9F%E5%AD%90%E7%BF%92%E6%85%A3%20%26%20%E4%BD%A0/cat/all")

    def test_non_book_and_untitled_book_have_no_store_link(self):
        records = [make_record("h1"), make_record("h2", category="book", fields={"title": "  "})]

        items = embedded_data(render_report(records, "thumbs"))["items"]

        self.assertEqual([item["storeUrl"] for item in items], ["", ""])

    def test_article_topic_is_attached_to_items(self):
        records = [make_record("h1", category="article", fields={"title": "紅燒肉做法"}),
                   make_record("h2", category="article", fields={"title": "x"}),
                   make_record("h3")]

        data = embedded_data(render_report(records, "thumbs",
                                           ReportExtras(article_topics={"h1": "recipe", "h2": "bogus"})))

        self.assertEqual([item["topic"] for item in data["items"]], ["recipe", "", ""])
        self.assertIn({"code": "recipe", "label": "食譜／料理"}, data["topics"])
        self.assertNotIn("stock", [topic["code"] for topic in data["topics"]])

    def test_guide_file_is_absent_by_default(self):
        self.assertIsNone(embedded_data(render_report([], "thumbs"))["guideFile"])

    def test_guide_file_name_is_embedded_when_given(self):
        data = embedded_data(render_report([], "thumbs", ReportExtras(guide_file_name="books.html")))

        self.assertEqual(data["guideFile"], "books.html")

    def test_categories_with_counts_are_listed(self):
        html = render_report([make_record("h1"), make_record("h2")], "thumbs")

        categories = {c["code"]: c["count"] for c in embedded_data(html)["categories"]}

        self.assertEqual(categories["restaurant"], 2)
        self.assertEqual(categories["book"], 0)

    def test_unconfident_and_failed_records_need_review(self):
        records = [
            make_record("ok"),
            make_record("unsure", is_confident=False),
            make_record("failed", error="壞檔"),
        ]

        items = embedded_data(render_report(records, "thumbs"))["items"]

        self.assertEqual([item["needsReview"] for item in items], [False, True, True])

    def test_script_breaking_text_is_escaped(self):
        record = make_record(fields={"name": "</script><b>x</b>", "location": ""})

        html = render_report([record], "thumbs")

        self.assertNotIn("</script><b>", html)
        self.assertEqual(embedded_data(html)["items"][0]["fields"][0][1], "</script><b>x</b>")

    def test_report_has_no_lists_or_delete_verdict(self):
        data = embedded_data(render_report([make_record()], "thumbs"))

        self.assertNotIn("lists", data)
        self.assertNotIn("isDeletable", data["items"][0])

    def test_empty_report_still_renders(self):
        html = render_report([], "thumbs")

        self.assertEqual(embedded_data(html)["items"], [])
        self.assertIn("<html", html)


if __name__ == "__main__":
    unittest.main()
