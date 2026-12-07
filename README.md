# Screenshot Sorter

**English** | [中文](#中文說明)

Sort thousands of phone screenshots with a free vision model that runs on your own Mac. It classifies each screenshot, pulls out the book titles, restaurant names, songs and products in it, collects them into name lists, and flags the screenshots that are safe to delete. Nothing is uploaded and nothing is paid for.

## What makes it different

Most screenshot tools tag images so you can search them. This one is built to help you **finish** with a screenshot:

- **Name lists**: every book, film, song, restaurant, place and product is collected into a de-duplicated list you can copy into your notes. Book entries link to a bookstore search.
- **Delete suggestions with a reason**: once a name is in a list, its screenshot is marked deletable. Otherwise the model judges (accidental captures, verification codes, chats, memes, out-of-date news…). You confirm everything in the browser.
- **Article sub-topics**: articles are split further into recipes, health, tech, career and so on.
- **Traditional Chinese first**: prompts and the UI are written in Traditional Chinese.
- **Fully local**: [Ollama](https://ollama.com) with `qwen3-vl:8b-instruct`. About 13 seconds per screenshot on an Apple M5 with 16 GB.

## Categories

| Category | Extracted |
|---|---|
| Restaurant / food | name, location |
| Music | title, artist, album |
| Book | title |
| Film & TV | title, genre, platform |
| Shopping | product |
| Place / travel | name, city, type |
| Article / knowledge | title, source, one-line summary |
| Other | one-line description |

Edit [sorter/categories.py](sorter/categories.py) to change categories or fields.

## Install

```bash
brew install ollama
brew services start ollama
ollama pull qwen3-vl:8b-instruct      # about 6 GB

git clone https://github.com/Benny-yang/screenshot-sorter.git
git clone https://github.com/Benny-yang/screenshot-sorter.git
cd screenshot-sorter
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Use the `-instruct` model. The default `qwen3-vl:8b` "thinks" first and takes minutes per image.

## Usage

```bash
# Try 20 screenshots first
.venv/bin/python -m sorter ~/Pictures/Screenshots --out ~/Pictures/sorted --limit 20

# Then run everything (resumable: Ctrl+C any time, rerun to continue)
.venv/bin/python -m sorter ~/Pictures/Screenshots --out ~/Pictures/sorted

# Split articles into sub-topics (text only, about 1 s each)
.venv/bin/python -m sorter --out ~/Pictures/sorted --classify-articles

# Review in the browser: keep / delete, edit lists (saved to SQLite as you click)
.venv/bin/python -m sorter --out ~/Pictures/sorted --serve
# open http://localhost:8765/index.html

# Move the confirmed screenshots to <out>/待刪除/ (never deletes files)
.venv/bin/python -m sorter --out ~/Pictures/sorted --move-deletable
```

Priority when deciding what to move: your own choice on a card > a name you kept in a list > the model's judgement.

## Development

```bash
.venv/bin/python -m unittest discover -s tests
```

Tests do not need Ollama; model calls are replaced with fakes. Tested on Python 3.15. SQLAlchemy ORM for selections, standard-library HTTP server.

## License

[MIT](LICENSE)

---

<a id="中文說明"></a>

# 截圖整理工具（screenshot-sorter）

[English](#screenshot-sorter) | **中文**

用本機的免費 AI 模型讀手機截圖，自動分類，抓出店名、書名、歌名等內容，輸出成一個可以篩選、搜尋的網頁。全部在自己的 Mac 上跑，不用付費、不會上傳截圖。

## 分類與抓取的內容

| 分類 | 內容 |
|---|---|
| 餐廳／美食 | 店名、位置 |
| 音樂 | 歌名、歌手、專輯 |
| 書 | 書名 |
| 影劇 | 片名、類型、平台 |
| 購物 | 商品名 |
| 地點／旅遊 | 地名、城市、景點類型 |
| 文章／知識 | 標題、來源、重點摘要 |
| 其他 | 一句話描述 |

要增減分類或欄位，改 [sorter/categories.py](sorter/categories.py)。

## 第一次安裝

```bash
brew install ollama
brew services start ollama
ollama pull qwen3-vl:8b-instruct      # 約 6GB

cd screenshot-sorter
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

請用 `-instruct` 版本的模型。預設的 `qwen3-vl:8b` 是會先「思考」的版本，每張要好幾分鐘。

## 使用方式

1. 把手機截圖傳到 Mac 的一個資料夾，用 USB 或從 Google 相簿下載都可以。
2. （建議）先用 [czkawka](https://github.com/qarmin/czkawka) 的「相似圖片」功能刪掉重複的截圖。
3. 先試跑 20 張，看看準確度：

   ```bash
   .venv/bin/python -m sorter ~/Pictures/截圖 --out ~/Pictures/截圖整理 --limit 20
   ```

4. 打開輸出資料夾裡的 `index.html` 看結果。
5. 準確度可以接受的話，拿掉 `--limit` 跑全部：

   ```bash
   .venv/bin/python -m sorter ~/Pictures/截圖 --out ~/Pictures/截圖整理
   ```

- 速度：Apple M5 / 16GB 上，真實截圖一張約 13 秒，1,300 張大約 5 小時，建議睡前跑。
- 可以隨時按 `Ctrl+C` 中斷。已完成的結果都有保存，再執行同一個指令會從沒做過的開始。
- 之後新增截圖，再跑一次同一個指令就好，只會處理新的。
- 只想重新產生網頁：在指令後面加 `--report-only`。

## 網頁功能

- **收合篩選**：右上角「收合 ▲」把搜尋、篩選列收起來，截圖區域變大；按「展開篩選 ▼」打開。會記住上次的狀態。
- **截圖分頁**：分類篩選、搜尋；點縮圖在同一頁彈出大圖（Esc 或點旁邊關閉）。書的卡片有「博客來 →」連結（書名搜尋頁）。
- **清單分頁**：書、影劇、音樂、餐廳、地點、購物各一份名稱清單，同名只列一次；點名稱彈出視窗列出那幾張截圖（再點可看大圖），「複製清單」可貼到筆記。書單每本書旁有「博客來」搜尋連結。
- **待確認**：AI 沒把握或辨識失敗的截圖。
- **書籍／音樂分頁**：輸出資料夾裡有 `books.html`（手寫的書籍、音樂推薦頁，有 `書籍`、`音樂` 兩區）時才會出現，在同一頁內顯示；沒有這個檔案就不顯示。新增或修改 `books.html` 後要用 `--report-only` 重新產生網頁。
- **可刪除**：每張附理由。書、影劇、音樂、餐廳、地點、購物的名稱一旦記到清單，截圖就標為可刪除；其他依 AI 判斷（不知所云、誤觸、驗證碼、對話紀錄、社群留言、梗圖、過時新聞等）。

## 文章再分子分類

「文章／知識」可以再分成食譜／料理、健康／醫療、股票／盤勢、理財／保險、科技／3C、居家／設計、生活技巧、心理／人際、學習／職場、新聞／時事、對話紀錄、其他：

```bash
.venv/bin/python -m sorter --out ~/Pictures/截圖整理 --classify-articles
```

- 用已經抓到的標題、來源、摘要讓模型判斷，不重讀圖片，一篇約 1 秒。
- 結果存在輸出資料夾的 `article_topics.jsonl`；再跑一次只會處理還沒分類的文章。
- 網頁上點「文章／知識」，下面會多一排子分類可以篩；搜尋框也能搜子分類名稱（例如「食譜」）。
- **股票／盤勢、對話紀錄**的文章分類時直接刪除（等同按了「刪除」），不顯示在子分類裡；可在「已刪除」篩選裡復原。自己勾過「不刪除」的不會被動到；復原過的也不會因為再跑一次而又被刪。

## 勾選要保留／刪除的截圖

```bash
.venv/bin/python -m sorter --out ~/Pictures/截圖整理 --serve
```

用瀏覽器打開畫面上顯示的網址（預設 `http://localhost:8765/index.html`）。

- 「清單」分頁：勾選想保留的書、店、歌等，它們的截圖就不會被搬走。
- 「截圖」分頁：每張卡片下方有「刪除」勾勾，預設照 AI 判斷，可自己勾或取消（待確認的也一樣）；旁邊會標示是「AI 判斷」「清單已勾保留」或「自己勾的」，上方顯示目前會搬走幾張。
- 「刪除」按鈕：每張卡片右上角和右下角各一個（功能一樣），按了卡片馬上從預覽消失並記為要刪除（右下角可「復原」）。按了刪除的截圖也會從清單分頁拿掉（某個名稱的截圖全刪光，那一行就消失）。刪掉的都在「已刪除」篩選裡，可以再復原；檔案要等執行搬移時才會搬到 `待刪除/`。
- 從清單移除：AI 誤記進清單的截圖（例如把廣告當商品），在卡片上按「從清單移除」，或在清單分頁按該項目的 ×（一次移除這個名稱的所有截圖）。之後可在卡片上「加回」。被移出清單的截圖不再算清單保留，仍照 AI 判斷決定刪不刪。
- 優先順序：自己在截圖分頁勾的 > 清單勾選保留 > AI 判斷。
- 不用按儲存：每勾一下就存進輸出資料夾的 `selections.db`（SQLite），右下角會短暫顯示「已儲存」；失敗會跳提示並退回原狀。
- 「只看已勾選」只顯示勾過的項目，「複製已勾選」可以貼到筆記。
- 服務只在這台電腦上，其他裝置連不到。按 `Ctrl+C` 結束。
- 直接點兩下打開 `index.html` 也能瀏覽，但勾選框會停用。

## 清理可刪除的截圖

在網頁勾選確認過後執行：

```bash
.venv/bin/python -m sorter --out ~/Pictures/截圖整理 --move-deletable
```

會照網頁上的勾選（上面的優先順序）決定哪些要搬，截圖會被搬到輸出資料夾的 `待刪除/`，**不會直接刪除**。再看一次沒問題，再自己丟進垃圾桶。

## 輸出資料夾

| 檔案 | 內容 |
|---|---|
| `index.html` | 整理網頁：分類篩選、搜尋、依日期排序（預設舊到新，可切換）、點縮圖看原圖 |
| `books.html` | （選用，手動放入）書籍與音樂推薦頁，會顯示在整理網頁的「書籍」「音樂」分頁 |
| `thumbs/` | 縮圖 |
| `results.jsonl` | 每張截圖的辨識結果，一行一筆 |
| `article_topics.jsonl` | 文章的子分類（`--classify-articles` 產生） |
| `selections.db` | 清單保留勾選、截圖刪除勾選、從清單移除與按刪除的截圖（`--serve` 或搬移時建立） |

點縮圖打開原圖時，用的是截圖在電腦上的原本位置。搬移截圖資料夾後，原圖連結會失效，但縮圖和整理結果不受影響。

## 開發

```bash
.venv/bin/python -m unittest discover -s tests
```

測試不需要啟動 Ollama，模型呼叫都換成了假的回應。

| 模組 | 職責 |
|---|---|
| `categories` | 分類、欄位、給模型的提示與 JSON schema |
| `scanner` | 找圖片、計算內容雜湊、推算截圖日期 |
| `image_tools` | 縮小送模型的圖片、產生縮圖 |
| `vision_client` | 呼叫 Ollama |
| `result_parser` | 驗證模型回傳的 JSON |
| `result_store` | JSON Lines 結果檔（可中斷續跑） |
| `pipeline` | 串起整個流程 |
| `html_report` + `report_template.html` | 產生網頁 |
| `selection_store` | 勾選項目存取（SQLAlchemy ORM + SQLite） |
| `article_topics` | 文章子分類（文字判斷）與「股票、對話紀錄直接刪除」規則 |
| `deletion_policy` | 決定哪些截圖要搬到待刪除（勾選優先於 AI） |
| `server` | `--serve` 的本機網頁服務與勾選 API |
| `cli` | 指令進入點 |

設計文件：[docs/superpowers/specs/2026-12-02-screenshot-sorter-design.md](docs/superpowers/specs/2026-12-02-screenshot-sorter-design.md)

## 授權

[MIT](LICENSE)
