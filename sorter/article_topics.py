"""Sub-topics for 文章／知識 screenshots, classified from the text already extracted by the model.

Re-reading the images is unnecessary: the title, source and summary are enough to tell a recipe
from an investment note, and a text-only request is several times faster.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from sorter.result_store import SortedRecord
from sorter.vision_client import OllamaRequestError

logger = logging.getLogger(__name__)

ARTICLE_CATEGORY_CODE = "article"
TOPICS_FILE_NAME = "article_topics.jsonl"


@dataclass(frozen=True)
class Topic:
    code: str
    label: str
    hint: str


TOPICS: tuple[Topic, ...] = (
    Topic("recipe", "食譜／料理", "食譜、料理做法、烘焙、調飲"),
    Topic("health", "健康／醫療", "疾病、飲食營養、運動健身、醫療保健"),
    Topic("stock", "股票／盤勢", "個股、盤勢分析、技術線圖、財報、ETF、券商持股或下單畫面"),
    Topic("finance", "理財／保險", "存錢、信用卡、保險、退休規劃、房貸（不含股票）"),
    Topic("tech", "科技／3C", "手機電腦、軟體 App、AI、程式、科技產業"),
    Topic("home", "居家／設計", "室內設計、裝潢、收納、家具、平面或品牌設計"),
    Topic("life_tips", "生活技巧", "清潔、生活小撇步、旅行準備、各種實用技巧"),
    Topic("mind", "心理／人際", "心理學、情緒、感情、人際關係、勵志"),
    Topic("career", "學習／職場", "工作、職涯、讀書方法、語言學習、創業"),
    Topic("news", "新聞／時事", "社會新聞、政治、國際時事、公共議題"),
    Topic("chat", "對話紀錄", "LINE、Messenger、群組或私訊的聊天對話"),
    Topic("misc", "其他", "以上都不是"),
)
TOPIC_BY_CODE: dict[str, Topic] = {topic.code: topic for topic in TOPICS}
FALLBACK_TOPIC_CODE = "misc"
# The user's rule: stock material and chat logs are discarded outright, as if 刪除 was pressed.
DISCARDED_TOPIC_CODES = frozenset({"stock", "chat"})


class InvalidTopicResponse(ValueError):
    """The model's answer was not one of the known topic codes."""


class TextClient(Protocol):
    def complete_json(self, prompt: str, schema: dict) -> str:
        """Return the model's raw JSON text for a text-only prompt."""


def build_topic_schema() -> dict:
    return {
        "type": "object",
        "properties": {"topic": {"type": "string", "enum": [topic.code for topic in TOPICS]}},
        "required": ["topic"],
    }


def build_topic_prompt(record: SortedRecord) -> str:
    choices = "\n".join(f"- {topic.code}：{topic.label}（{topic.hint}）" for topic in TOPICS)
    article = "\n".join(
        f"{label}：{record.fields.get(key, '').strip() or '（無）'}"
        for key, label in (("title", "標題"), ("source", "來源"), ("summary", "重點摘要"))
    )
    return (
        "下面是一張手機截圖裡的文章資訊。請判斷文章主題，從清單選一個最符合的代碼。\n\n"
        f"{choices}\n\n{article}\n\n"
        '只回 JSON，例如 {"topic": "recipe"}。'
    )


def parse_topic_response(raw_text: str) -> str:
    try:
        topic_code = json.loads(raw_text).get("topic")
    except (json.JSONDecodeError, AttributeError) as error:
        raise InvalidTopicResponse(f"不是 JSON 物件：{raw_text[:80]!r}") from error
    if topic_code not in TOPIC_BY_CODE:
        raise InvalidTopicResponse(f"未知的主題：{topic_code!r}")
    return topic_code


class TopicStore:
    """Append-only JSON Lines of {hash, topic}; a later line for the same hash wins."""

    def __init__(self, path: Path):
        self._path = path

    def append(self, content_hash: str, topic_code: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"hash": content_hash, "topic": topic_code}, ensure_ascii=False)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def load_all(self) -> dict[str, str]:
        if not self._path.exists():
            return {}
        topics: dict[str, str] = {}
        with self._path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                entry = self._parse_line(line, line_number)
                if entry is not None:
                    topics[entry[0]] = entry[1]
        return topics

    def _parse_line(self, line: str, line_number: int) -> tuple[str, str] | None:
        if not line.strip():
            return None
        try:
            entry = json.loads(line)
            content_hash, topic_code = entry["hash"], entry["topic"]
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            logger.warning("略過 %s 第 %d 行（無法解析：%s）", self._path, line_number, error)
            return None
        if topic_code not in TOPIC_BY_CODE:
            logger.warning("略過 %s 第 %d 行（未知的主題 %r）", self._path, line_number, topic_code)
            return None
        return content_hash, topic_code


def hashes_to_discard(topics: dict[str, str], kept_by_user: set[str]) -> list[str]:
    """Screenshots whose topic the user discards, except ones the user explicitly chose to keep."""
    return sorted(
        content_hash
        for content_hash, topic_code in topics.items()
        if topic_code in DISCARDED_TOPIC_CODES and content_hash not in kept_by_user
    )


@dataclass(frozen=True)
class TopicSummary:
    classified: int
    fallback: int
    already_done: int
    # Only this run's results: a screenshot the user restored is not discarded again on a rerun.
    new_topics: dict[str, str] = field(default_factory=dict)


def classify_articles(
    records: list[SortedRecord],
    client: TextClient,
    store: TopicStore,
    report_progress: Callable[[str], None],
) -> TopicSummary:
    """Give every article screenshot without a topic one; failures fall back to 其他."""
    done = store.load_all()
    pending = [r for r in records if r.category == ARTICLE_CATEGORY_CODE and r.content_hash not in done]
    schema = build_topic_schema()
    fallback = 0
    new_topics: dict[str, str] = {}
    for position, record in enumerate(pending, start=1):
        topic_code, error = _classify_one(record, client, schema)
        if error:
            fallback += 1
            logger.warning("%s 主題判斷失敗，歸為其他：%s", record.file_name, error)
        store.append(record.content_hash, topic_code)
        new_topics[record.content_hash] = topic_code
        title = record.fields.get("title", "") or record.file_name
        report_progress(f"[{position}/{len(pending)}] {title} → {TOPIC_BY_CODE[topic_code].label}")
    return TopicSummary(
        classified=len(pending), fallback=fallback, already_done=len(done), new_topics=new_topics
    )


def _classify_one(record: SortedRecord, client: TextClient, schema: dict) -> tuple[str, str]:
    """Return (topic code, error message); the error is empty on success."""
    try:
        return parse_topic_response(client.complete_json(build_topic_prompt(record), schema)), ""
    except (OllamaRequestError, InvalidTopicResponse) as error:
        return FALLBACK_TOPIC_CODE, str(error)
