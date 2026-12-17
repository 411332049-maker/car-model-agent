"""組回覆文字。傳進來的名稱都已經過 validate.sanitize_text 清洗。"""

MAX_MESSAGE = 2000

BODY_TYPE_ZH = {
    "sedan": "轎車", "suv": "休旅車", "hatchback": "掀背車", "coupe": "雙門跑車",
    "sports": "跑車", "wagon": "旅行車", "pickup": "皮卡", "mpv": "MPV",
    "van": "廂型車", "convertible": "敞篷車", "other": "其他",
}
CONFIDENCE_ZH = {"high": "高", "medium": "中", "low": "低"}
NOT_CAR_ZH = {
    "not_vehicle": "照片裡看起來不是汽車",
    "toy_or_model": "這看起來是模型車或玩具，不是真的車",
    "drawing_or_render": "這看起來是繪圖、卡通或電腦算圖，不是真的車照片",
    "too_unclear": "照片太模糊或車子太小，看不出來是什麼",
}

HELP_TEXT = (
    "📖 車款辨識圖鑑使用說明\n"
    "• 在這個頻道傳車子的照片（jpg / png / webp，8 MB 以內），我會辨識品牌和車款並收進你的圖鑑\n"
    "• 每人每分鐘最多 3 張\n"
    "• 輸入「我的車庫」：看你收集了哪些車\n"
    "• 輸入「排行」：看頻道裡被傳最多次的前 10 款車\n"
    "• 輸入「說明」：顯示這段說明"
)


def car_name(en: str, zh: str) -> str:
    return f"{en} {zh}" if zh else en


def _title(d: dict) -> str:
    name = f"{car_name(d['brand_en'], d['brand_zh'])} {car_name(d['model_en'], d['model_zh'])}"
    body = BODY_TYPE_ZH.get(d.get("body_type", ""))
    return f"{name}（{body}）" if body else name


def format_recognition(status: str, data: dict | None, nth: int, models: int, brands: int) -> str:
    if status == "error" or data is None:
        return "⚠️ 這張辨識失敗了，不算進圖鑑，可以再傳一次。"
    if status == "not_car":
        reason = NOT_CAR_ZH.get(data["not_car_reason"], "無法辨識這張照片")
        return f"🙅 無法辨識：{reason}。這張不算進圖鑑。"

    lines = [f"🚗 {_title(data)}"]
    if data["features"]:
        lines.append(f"外觀特徵：{data['features']}")
    lines.append(f"把握程度：{CONFIDENCE_ZH[data['confidence']]}")
    if status == "low_confidence":
        lines.append("🤔 把握不夠，這次不算，換張清楚一點的照片再試。")
    else:
        lines.append(f"這是你第 {nth} 次傳這款車")
    lines.append(f"你已經記錄了 {models} 款車、{brands} 個品牌")
    return "\n".join(lines)


def format_rate_limited(wait_seconds: int) -> str:
    return f"⏳ 你這分鐘已經傳了 3 張，請等 {wait_seconds} 秒再傳。"


def split_messages(lines: list[str], limit: int = MAX_MESSAGE) -> list[str]:
    """把多行文字依序裝進每則不超過 limit 字的訊息；單行過長時硬切。"""
    pieces = []
    for line in lines:
        while len(line) > limit:
            pieces.append(line[:limit])
            line = line[limit:]
        pieces.append(line)

    chunks, current = [], ""
    for p in pieces:
        candidate = p if not current else current + "\n" + p
        if len(candidate) <= limit:
            current = candidate
        else:
            chunks.append(current)
            current = p
    if current or not chunks:
        chunks.append(current)
    return chunks


def format_garage(groups: list[dict], models: int, brands: int, total: int) -> list[str]:
    if not groups:
        return ["🏠 你的車庫還是空的，傳一張車照開始收集吧！"]
    lines = [f"🏠 你的車庫：共 {models} 款車、{brands} 個品牌、總計 {total} 次有效紀錄"]
    for g in groups:
        lines.append(f"{car_name(g['brand_en'], g['brand_zh'])}（{len(g['models'])} 款）")
        for m in g["models"]:
            lines.append(f"  • {car_name(m['model_en'], m['model_zh'])} ×{m['count']}")
    return split_messages(lines)


def format_leaderboard(rows: list[dict]) -> str:
    if not rows:
        return "🏆 圖鑑還是空的，傳第一張車照吧！"
    lines = ["🏆 頻道車款排行（前 10 名）"]
    for i, r in enumerate(rows, 1):
        name = f"{car_name(r['brand_en'], r['brand_zh'])} {car_name(r['model_en'], r['model_zh'])}"
        lines.append(f"{i}. {name}：{r['count']} 次，{r['users']} 人")
    return "\n".join(lines)
