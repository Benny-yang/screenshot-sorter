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
# Categories with a concrete name: each gets a name list in the report. Once the name is in
# the list the screenshot itself has done its job and can be deleted.
NAMED_CATEGORY_CODES = ("book", "video", "music", "restaurant", "place", "shopping")
RESPONSE_KEYS = ("category", "fields", "is_confident", "is_deletable", "delete_reason")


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
            "is_deletable": {"type": "boolean"},
            "delete_reason": {"type": "string"},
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
        "可刪除規則（is_deletable）：寧可多標，使用者會再確認。\n"
        "- 填 true：\n"
        "  a. 不知所云：看不出為什麼要截圖、沒有可用資訊（心理測驗、活動或宣傳頁、App 介紹頁、"
        "只截到網頁開頭）；\n"
        "  b. 誤觸或沒有內容（桌面、鎖定畫面、全黑全白、載入中、只有鍵盤）；\n"
        "  c. 過期的一次性資訊（驗證碼、取貨碼、物流進度、付款或轉帳成功、天氣、導航）；\n"
        "  d. 系統畫面（設定、電量、錯誤訊息、更新通知）；\n"
        "  e. 對話紀錄（工作群組、私人聊天、Email 往來），除非裡面推薦了特定的書、店、歌、影劇、商品或地點；\n"
        "  f. 社群留言、網友討論、吵架或八卦；\n"
        "  g. 梗圖、迷因、搞笑圖、笑話或娛樂性貼文（看完笑一笑就沒用了）；\n"
        "  h. 時事新聞、股價、盤勢或投資分析，依截圖日期都已過時。\n"
        "- 填 false：有長期價值的知識、教學或食譜。書、店、歌、影劇、商品與地點會另外記到清單，"
        "由程式決定是否可刪除。\n"
        "- delete_reason：is_deletable 為 true 時用一句話說明理由，否則填空字串。\n"
        "只回傳 JSON。"
    )


def _describe_category(category: Category) -> str:
    fields = "、".join(f"{field.key}（{field.label}）" for field in category.fields)
    return f"- {category.code}（{category.label}）：{fields}"
