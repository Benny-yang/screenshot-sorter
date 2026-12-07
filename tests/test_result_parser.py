import json
import unittest

from sorter.result_parser import (
    InvalidModelResponse,
    fallback_recognition,
    parse_model_response,
)


def model_json(category="restaurant", fields=None, is_confident=True, **extra):
    payload = {"category": category, "fields": fields or {}, "is_confident": is_confident}
    payload.update(extra)
    return json.dumps(payload, ensure_ascii=False)


class ParseModelResponseTest(unittest.TestCase):
    def test_valid_response_keeps_category_fields(self):
        raw = model_json(fields={"name": " 一蘭拉麵 ", "location": "台北信義區"})

        recognition = parse_model_response(raw)

        self.assertEqual(recognition.category, "restaurant")
        self.assertEqual(recognition.fields, {"name": "一蘭拉麵", "location": "台北信義區"})
        self.assertTrue(recognition.is_confident)
        self.assertEqual(recognition.error, "")

    def test_fields_of_other_categories_are_dropped(self):
        raw = model_json(category="book", fields={"title": "原子習慣", "artist": "x"})

        recognition = parse_model_response(raw)

        self.assertEqual(recognition.fields, {"title": "原子習慣"})

    def test_missing_fields_become_empty_strings(self):
        raw = model_json(category="music", fields={"title": "晴天"})

        recognition = parse_model_response(raw)

        self.assertEqual(recognition.fields, {"title": "晴天", "artist": "", "album": ""})

    def test_null_and_non_string_values_are_normalised(self):
        raw = model_json(category="music", fields={"title": None, "artist": 123})

        recognition = parse_model_response(raw)

        self.assertEqual(recognition.fields["title"], "")
        self.assertEqual(recognition.fields["artist"], "123")

    def test_non_boolean_confidence_is_treated_as_not_confident(self):
        raw = model_json(is_confident="yes")

        self.assertFalse(parse_model_response(raw).is_confident)

    def test_deletable_keeps_reason(self):
        raw = model_json(category="other", is_deletable=True, delete_reason=" 驗證碼已過期 ")

        recognition = parse_model_response(raw)

        self.assertTrue(recognition.is_deletable)
        self.assertEqual(recognition.delete_reason, "驗證碼已過期")

    def test_reason_is_dropped_when_not_deletable(self):
        raw = model_json(is_deletable=False, delete_reason="不該出現")

        recognition = parse_model_response(raw)

        self.assertFalse(recognition.is_deletable)
        self.assertEqual(recognition.delete_reason, "")

    def test_named_screenshot_is_deletable_once_listed(self):
        raw = model_json(category="book", fields={"title": "原子習慣"}, is_deletable=False)

        recognition = parse_model_response(raw)

        self.assertTrue(recognition.is_deletable)
        self.assertEqual(recognition.delete_reason, "已記到「書」清單")

    def test_named_screenshot_without_name_is_kept_for_review(self):
        raw = model_json(category="restaurant", fields={"name": "", "location": "信義區"},
                         is_deletable=True, delete_reason="x")

        recognition = parse_model_response(raw)

        self.assertFalse(recognition.is_deletable)
        self.assertEqual(recognition.delete_reason, "")

    def test_unknown_response_keys_are_ignored(self):
        raw = model_json(category="other", fields={"description": "x"}, video_codes="ABC-123")

        recognition = parse_model_response(raw)

        self.assertEqual(recognition.category, "other")
        self.assertEqual(recognition.fields, {"description": "x"})

    def test_missing_deletable_means_keep(self):
        self.assertFalse(parse_model_response(model_json()).is_deletable)

    def test_unknown_category_is_rejected(self):
        with self.assertRaises(InvalidModelResponse):
            parse_model_response(model_json(category="recipe"))

    def test_non_json_is_rejected(self):
        with self.assertRaises(InvalidModelResponse):
            parse_model_response("這是一家餐廳")

    def test_non_object_json_is_rejected(self):
        with self.assertRaises(InvalidModelResponse):
            parse_model_response("[1, 2]")

    def test_fields_must_be_an_object(self):
        raw = json.dumps({"category": "book", "fields": "原子習慣", "is_confident": True})

        with self.assertRaises(InvalidModelResponse):
            parse_model_response(raw)


class FallbackRecognitionTest(unittest.TestCase):
    def test_fallback_is_other_and_not_confident_with_reason(self):
        recognition = fallback_recognition("壞檔")

        self.assertEqual(recognition.category, "other")
        self.assertEqual(recognition.fields, {"description": ""})
        self.assertFalse(recognition.is_confident)
        self.assertEqual(recognition.error, "壞檔")



if __name__ == "__main__":
    unittest.main()
