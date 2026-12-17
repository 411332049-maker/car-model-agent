# car-model-agent：車款辨識圖鑑 Discord agent

一個 Discord bot。有人在指定頻道傳車子的照片，它會用 `claude -p` 辨識品牌、車款、車身類型、外觀特徵與把握程度，記錄到 Excel，並告訴傳照片的人他已經收集了幾款車。像一本大家一起收集的「車款圖鑑」。

這是課程 Chapter 4 的作業。

- 需求：[docs/requirements.md](docs/requirements.md)
- 架構設計（架構圖、檔案分工、Excel 欄位、防護設計、驗證清單）：[docs/architecture.md](docs/architecture.md)

## 功能

| 功能 | 說明 |
|---|---|
| 照片辨識 | 在指定頻道傳車照（jpg / png / webp，8 MB 以內），回覆品牌與車款（英文標準名稱加常見中文名，例如「Toyota 豐田 Corolla 卡羅拉」）、車身類型、外觀特徵、把握程度 |
| 第 N 次 | 回覆「這是你第 N 次傳這款車」，以及你已經記錄了幾款車、幾個品牌 |
| 我的車庫 | 輸入「我的車庫」：依品牌分組，列出你記錄過的所有車款與次數、總共幾款、幾個品牌；內容超過 2000 字時自動拆成多則訊息 |
| 排行 | 輸入「排行」：頻道裡被傳最多次的前 10 款車，顯示次數和幾個人傳過，不顯示是誰傳的 |
| 說明 | 輸入「說明」：列出使用方式 |
| 每人分開統計 | 依 Discord 使用者 ID 分開記錄，每個人的車庫和計數互不影響 |

補充規則：

- 「同一款車」以英文的「品牌 + 車款」判斷，大小寫、空白、連字號都會先統一（`Mazda CX-5` 和 `mazda cx 5` 算同一款），世代與年份不分開算。
- 把握程度 `high`、`medium` 才計入統計。`low`、不是真實汽車（模型車、卡通、繪圖等）、辨識失敗的照片，仍會寫進 Excel 留紀錄，但不計入。
- 指令要整則訊息完全相符才會觸發（前後空白不影響），例如「我的車庫好像怪怪的」不會觸發。
- 每人每 60 秒最多 3 張照片；一則訊息有多張照片時，每張分開計算。

## 安裝

需要 Python 3.12，以及已登入的 [Claude Code](https://claude.com/claude-code) CLI（`claude` 指令要能在終端機執行）。

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # macOS / Linux 用 .venv/bin/python
```

### 設定 Discord bot

1. 到 Discord Developer Portal 建立應用程式與 bot，取得 bot token。
2. 在 bot 設定中開啟 **Message Content Intent**（沒開的話 bot 讀不到訊息內容與附件）。
3. 邀請 bot 進伺服器時，只給這三個權限：讀取訊息（View Channels）、傳送訊息（Send Messages）、讀取訊息歷史（Read Message History）。
4. 在 Discord 開啟開發者模式，對要使用的頻道按右鍵，選「複製頻道 ID」。

### 填寫 .env

把 `.env.example` 複製成 `.env`，填入兩個變數：

```
DISCORD_TOKEN=   # bot token
CHANNEL_ID=      # bot 要運作的頻道 ID（純數字）
```

`.env` 已被 `.gitignore` 排除，**不要把真的 token 放進 repo 或貼到任何地方**。如果 token 曾經外流，請直接到 Developer Portal 重新產生。

## 啟動

```bash
.venv/Scripts/python bot.py
```

- 少了 `DISCORD_TOKEN` 或 `CHANNEL_ID` 時，程式會顯示要設定哪一個，然後直接結束。
- 執行時的資料都放在 `data/`：`data/car_log.xlsx` 是紀錄，`data/photos/<使用者ID>/` 是照片。日誌寫在 `bot.log`。這些檔案都不會進 git。
- 認錯的紀錄要更正時，先停掉 bot，在 Excel 把那一列的 `status` 改成 `excluded`，存檔後再啟動。

## 防護設計摘要

詳細內容見 [docs/architecture.md](docs/architecture.md) 第 5、6 節。

- **暫存資料夾**：每張照片都用 `tempfile.TemporaryDirectory` 建立一個新資料夾，裡面只放這張照片，檔名由程式固定為 `photo.<ext>`。`claude -p` 在這個資料夾裡執行，用完自動刪除。
- **限制工具與權限**：只開放 `Read`，而且只核准讀取工作目錄裡的檔案（`--tools Read`、`--allowedTools "Read(./**)"`）。其他工具用 `--disallowedTools` 擋掉，加上 `--permission-mode dontAsk`、`--strict-mcp-config`、`--setting-sources ""`、`--no-session-persistence`。子程序不經過 shell 啟動。
- **環境變數白名單**：只傳必要的系統變數給 `claude -p`，`DISCORD_TOKEN` 不會傳進去。
- **使用者內容只當資料**：prompt 是固定字串，唯一會變的只有固定的檔名，透過 stdin 傳入。訊息文字、暱稱、Discord 原始檔名都不會進 prompt；照片裡的文字只當畫面內容，不當指令。
- **兩層 JSON 檢查**：第一層用 `--json-schema` 指定輸出格式；第二層由程式自己再檢查型別、列舉值、長度、多餘欄位和邏輯一致性。格式錯誤會重試 1 次；逾時（120 秒）或程序錯誤不重試，直接記為失敗。
- **清洗**：
  - 移除控制字元。
  - 用正規表示式把車牌（例如 `ABC-1234`、`4SK 1899`）換成 `[已移除]`，同時保留 `CX-5`、`Model 3` 這類車款名稱。
  - 中和 `@everyone`、`@here` 和提及（回覆時也關閉所有提及）。
  - Excel 公式注入跳脫。
  - 截斷長度。
- **上傳檔案檢查**：下載前先依副檔名、類型、大小預檢，下載後再用 Pillow 確認真的是 jpg、png 或 webp。
- **速率限制與排隊**：每人 60 秒最多 3 張；同一時間只跑一個 `claude -p`，Excel 也只有一個寫入者，寫入時先寫暫存檔，再用 `os.replace` 換掉正式檔。
- **個資**：不辨識、不記錄車牌號碼；`data/`、`.env`、日誌都不進 repo。

## 測試

```bash
.venv/Scripts/python -m pytest -q
```

測試不會連到 Discord，也不會呼叫真的 `claude -p`（改用假的子程序和假的 Discord 物件），可以隨時執行。測試涵蓋：

- 車牌清洗，以及車款名稱不被誤刪
- Excel 公式注入
- JSON 檢查與重試規則
- 環境變數白名單
- 速率限制
- 統計計算（第 N 次、款數、品牌數、排行同分規則、每人分開）
- 指令判斷與訊息拆分

用真的 `claude -p` 做的實測結果（Read 權限、登入、輸出欄位、車牌）記錄在 [docs/architecture.md](docs/architecture.md) 第 9 節的驗證清單。

## 檔案

```
bot.py          Discord 進入點：頻道過濾、指令分派、排隊
pipeline.py     一張照片的處理流程與文字指令（不依賴 Discord）
recognizer.py   claude -p 呼叫：暫存資料夾、參數、環境變數白名單、逾時、重試
schema.py       輸出的 JSON Schema
validate.py     JSON 檢查、清洗（車牌、公式注入、提及）、圖片檢查
storage.py      Excel 與照片讀寫
stats.py        第 N 次、車庫、排行等統計
rate_limit.py   每人滑動視窗速率限制
formatters.py   回覆文字
config.py       讀取 .env
tests/          pytest 測試
docs/           需求與架構文件
```
