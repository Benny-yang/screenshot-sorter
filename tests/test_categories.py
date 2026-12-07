import unittest
from datetime import date

from sorter.categories import CATEGORIES, CATEGORY_BY_CODE, build_prompt, build_response_schema


class BuildResponseSchemaTest(unittest.TestCase):
    def test_one_option_per_category_in_order(self):
        options = build_response_schema()["anyOf"]

        codes = [option["properties"]["category"]["enum"] for option in options]

        self.assertEqual(codes, [[category.code] for category in CATEGORIES])

    def test_each_option_requires_exactly_its_category_fields(self):
        for option, category in zip(build_response_schema()["anyOf"], CATEGORIES):
            fields_schema = option["properties"]["fields"]
            expected = [field.key for field in category.fields]
            self.assertEqual(list(fields_schema["properties"]), expected)
            self.assertEqual(fields_schema["required"], expected)

    def test_top_level_keys_are_required_in_every_option(self):
        for option in build_response_schema()["anyOf"]:
            self.assertEqual(
                set(option["required"]),
                {"category", "fields", "is_confident", "is_deletable", "delete_reason"},
            )


class CategoryDefinitionTest(unittest.TestCase):
    def test_book_and_shopping_have_single_field(self):
        self.assertEqual([f.key for f in CATEGORY_BY_CODE["book"].fields], ["title"])
        self.assertEqual([f.key for f in CATEGORY_BY_CODE["shopping"].fields], ["product"])

    def test_restaurant_has_name_and_location_only(self):
        self.assertEqual(
            [f.key for f in CATEGORY_BY_CODE["restaurant"].fields], ["name", "location"]
        )


class BuildPromptTest(unittest.TestCase):
    def test_prompt_mentions_every_category_code_and_field_key(self):
        prompt = build_prompt(captured_on=date(2017, 4, 12), today=date(2026, 12, 2))

        for category in CATEGORIES:
            self.assertIn(category.code, prompt)
            for field in category.fields:
                self.assertIn(field.key, prompt)

    def test_prompt_tells_model_to_classify_by_subject_not_website(self):
        prompt = build_prompt(captured_on=date(2017, 4, 12), today=date(2026, 12, 2))

        self.assertIn("依截圖的主角分類", prompt)
        self.assertIn("介紹一本書就是 book", prompt)

    def test_prompt_leaves_named_deletion_to_the_program(self):
        prompt = build_prompt(captured_on=date(2017, 4, 12), today=date(2026, 12, 2))

        self.assertIn("由程式決定是否可刪除", prompt)

    def test_prompt_includes_capture_and_today_dates(self):
        prompt = build_prompt(captured_on=date(2017, 4, 12), today=date(2026, 12, 2))

        self.assertIn("截圖日期：2017-04-12", prompt)
        self.assertIn("今天日期：2026-12-02", prompt)

    def test_prompt_explains_deletable_rules(self):
        prompt = build_prompt(captured_on=date(2017, 4, 12), today=date(2026, 12, 2))

        for phrase in ("驗證碼", "不知所云", "對話紀錄", "社群留言", "梗圖", "盤勢", "delete_reason"):
            self.assertIn(phrase, prompt)


if __name__ == "__main__":
    unittest.main()
