"""Command line entry point: python -m sorter <截圖資料夾> --out <輸出資料夾>."""

import argparse
import sys
from pathlib import Path

from sorter.article_topics import TOPICS_FILE_NAME, TopicStore, classify_articles
from sorter.pipeline import (
    DELETE_DIR_NAME,
    RESULTS_FILE_NAME,
    SortRequest,
    build_report,
    discard_articles_by_topic,
    move_deletable,
    run_sort,
)
from sorter.result_store import ResultStore
from sorter.server import create_server
from sorter.vision_client import DEFAULT_MODEL, OllamaUnavailableError, OllamaVisionClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m sorter", description="用本機 AI 模型分類手機截圖並產生整理網頁。"
    )
    parser.add_argument("source_dir", type=Path, nargs="?", help="放截圖的資料夾（辨識時必填）")
    parser.add_argument("--out", type=Path, required=True, help="輸出資料夾（結果、縮圖、網頁）")
    parser.add_argument("--limit", type=_positive_int, help="只處理前 N 張尚未處理的截圖（試跑用）")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama 模型名稱（預設 {DEFAULT_MODEL}）")
    parser.add_argument("--report-only", action="store_true", help="不辨識，只用既有結果重新產生網頁")
    parser.add_argument(
        "--move-deletable",
        action="store_true",
        help=f"不辨識，把要刪除的截圖（含網頁上的勾選）搬到輸出資料夾的「{DELETE_DIR_NAME}」（不會真的刪除）",
    )
    parser.add_argument(
        "--classify-articles",
        action="store_true",
        help="不辨識圖片，用已抓到的標題與摘要把「文章／知識」再分成食譜、理財等子分類；股票與對話紀錄直接刪除",
    )
    parser.add_argument(
        "--serve", action="store_true", help="開啟本機網頁，可勾選要保留／刪除的項目（存進資料庫）"
    )
    parser.add_argument("--port", type=_positive_int, default=8765, help="--serve 使用的連接埠")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    is_sorting = not (args.report_only or args.move_deletable or args.serve or args.classify_articles)
    if is_sorting and args.source_dir is None:
        parser.error("辨識截圖時必須指定截圖資料夾")
    if args.serve:
        return _serve(args)
    if args.move_deletable:
        moved = move_deletable(args.out)
        print(f"已把 {len(moved)} 張可刪除的截圖搬到 {args.out / DELETE_DIR_NAME}，確認後再自行刪除。")
    try:
        if is_sorting:
            _sort(args)
        if args.classify_articles:
            _classify_articles(args)
    except (OllamaUnavailableError, FileNotFoundError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中斷。已完成的結果都有保存，下次執行會接著處理。", file=sys.stderr)
    report_path = build_report(args.out)
    print(f"網頁：{report_path}")
    return 0


def _sort(args: argparse.Namespace) -> None:
    client = OllamaVisionClient(model=args.model)
    client.check_ready()
    request = SortRequest(source_dir=args.source_dir, output_dir=args.out, limit=args.limit)
    summary = run_sort(request, client, report_progress=print)
    print(
        f"本次處理 {summary.recognised} 張（待確認 {summary.needs_review} 張），"
        f"先前已完成 {summary.already_done} 張，尚未處理 {summary.remaining} 張。"
    )


def _classify_articles(args: argparse.Namespace) -> None:
    client = OllamaVisionClient(model=args.model)
    client.check_ready()
    records = ResultStore(args.out / RESULTS_FILE_NAME).load_all()
    store = TopicStore(args.out / TOPICS_FILE_NAME)
    summary = classify_articles(records, client, store, report_progress=print)
    discarded = discard_articles_by_topic(args.out, summary.new_topics)
    print(
        f"本次分類 {summary.classified} 篇文章（失敗歸為其他 {summary.fallback} 篇），"
        f"先前已分類 {summary.already_done} 篇；股票與對話紀錄 {len(discarded)} 篇已直接刪除。"
    )


def _serve(args: argparse.Namespace) -> int:
    report_path = build_report(args.out)
    server = create_server(args.out, args.port, RESULTS_FILE_NAME)
    print(f"已開啟：http://localhost:{args.port}/{report_path.name}")
    print("勾選的項目會存在", args.out / "selections.db", "；按 Ctrl+C 結束。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已結束。")
    finally:
        server.server_close()
    return 0


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("必須是正整數")
    return value
