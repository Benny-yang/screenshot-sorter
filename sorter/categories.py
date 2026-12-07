"""Screenshot categories, their fields, and the model prompt/schema built from them."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str


@dataclass(frozen=True)
class Category:
    code: str
    label: str
    fields: tuple[FieldSpec, ...]


CATEGORIES: tuple[Category, ...] = (
    Category("restaurant", "餐廳／美食", (FieldSpec("name", "店名"), FieldSpec("location", "位置"))),
    Category(
        "music",
        "音樂",
        (FieldSpec("title", "歌名"), FieldSpec("artist", "歌手"), FieldSpec("album", "專輯")),
    ),
    Category("book", "書", (FieldSpec("title", "書名"),)),
    Category(
        "video",
        "影劇",
        (FieldSpec("title", "片名"), FieldSpec("genre", "類型"), FieldSpec("platform", "平台")),
    ),
    Category("shopping", "購物", (FieldSpec("product", "商品名"),)),
    Category(
        "place",
        "地點／旅遊",
        (FieldSpec("name", "地名"), FieldSpec("city", "城市"), FieldSpec("place_type", "景點類型")),
    ),
    Category(
        "article",
        "文章／知識",
        (FieldSpec("title", "標題"), FieldSpec("source", "來源"), FieldSpec("summary", "重點摘要")),
    ),
    Category("other", "其他", (FieldSpec("description", "描述"),)),
)

CATEGORY_BY_CODE: dict[str, Category] = {category.code: category for category in CATEGORIES}
FALLBACK_CATEGORY_CODE = "other"
RESPONSE_KEYS = ("category", "fields", "is_confident")


def normalise_name(name: str) -> str:
    """Key that treats 「原子 習慣」 and 「原子習慣」 as the same name."""
    return "".join(name.split()).casefold()


def build_response_schema() -> dict:
    """JSON schema passed to the model; each category requires all of its own fields."""
    return {"anyOf": [_category_schema(category) for category in CATEGORIES]}


def _category_schema(category: Category) -> dict:
    field_keys = [field.key for field in category.fields]
    return {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": [category.code]},
            "fields": {
                "type": "object",
                "properties": {key: {"type": "string"} for key in field_keys},
                "required": field_keys,
            },
            "is_confident": {"type": "boolean"},
        },
        "required": list(RESPONSE_KEYS),
    }


def build_prompt(captured_on: date, today: date) -> str:
    category_lines = "\n".join(_describe_category(category) for category in CATEGORIES)
    return (
        "你會看到一張手機截圖。請先讀出截圖裡的文字，再判斷它屬於哪一個分類，"
        "並填寫該分類的欄位。\n"
        f"截圖日期：{captured_on.isoformat()}；今天日期：{today.isoformat()}。\n\n"
        f"分類與欄位：\n{category_lines}\n\n"
        "分類規則：\n"
        "1. category 只能填上面的分類代碼。依截圖的主角分類，不要依網站或 App 類型分類："
        "新聞或部落格在介紹一本書就是 book，介紹一家店就是 restaurant，介紹一部電影就是 video，"
        "介紹一個商品就是 shopping；只有沒有特定書、店、作品或商品時才用 article。\n"
        "2. fields 只填該分類的欄位；截圖裡看不到的欄位填空字串，不要猜。\n"
        "3. 店名、書名、歌名、商品名等專有名稱照截圖上的寫法抄寫。\n"
        "4. summary 與 description 用繁體中文，只寫一句話。\n"
        "5. 如果分類或主要名稱看不清楚、只是推測，is_confident 填 false。\n\n"
        "只回傳 JSON。"
    )


def _describe_category(category: Category) -> str:
    fields = "、".join(f"{field.key}（{field.label}）" for field in category.fields)
    return f"- {category.code}（{category.label}）：{fields}"
