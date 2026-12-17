"""一張照片從辨識到回覆的流程，以及文字指令。不依賴 Discord，方便測試。"""

from datetime import datetime, timedelta, timezone

import stats
from formatters import HELP_TEXT, format_garage, format_leaderboard, format_recognition
from recognizer import Outcome
from storage import Storage
from validate import make_car_key

TAIPEI = timezone(timedelta(hours=8))


def decide_status(outcome: Outcome) -> str:
    if outcome.data is None:
        return "error"
    if not outcome.data["is_car"]:
        return "not_car"
    if outcome.data["confidence"] == "low":
        return "low_confidence"
    return "counted"


async def process_photo(storage: Storage, recognize, user_id: str, channel_id: str, message_id: str,
                        image: bytes, ext: str) -> str:
    """呼叫端必須持有全域鎖：同一時間只跑一個辨識、只有一個 Excel 寫入者。"""
    record_id = storage.new_record_id()
    photo_path = storage.save_photo(user_id, record_id, ext, image)
    outcome = await recognize(image, ext)
    status = decide_status(outcome)
    data = outcome.data or {}

    record = {
        "record_id": record_id,
        "created_at": datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "user_id": user_id,
        "channel_id": channel_id,
        "message_id": message_id,
        "photo_path": photo_path,
        "status": status,
        "is_car": bool(data.get("is_car", False)),
        "error_code": outcome.error_code or "",
        "car_key": make_car_key(data["brand_en"], data["model_en"]) if data.get("is_car") else "",
    }
    for col in ["not_car_reason", "brand_en", "brand_zh", "model_en", "model_zh",
                "body_type", "features", "confidence"]:
        record[col] = data.get(col, "")
    storage.append_record(record)

    records = storage.read_records()
    nth = stats.times_for(records, user_id, record["car_key"]) if status == "counted" else 0
    models, brands, _ = stats.user_summary(records, user_id)
    return format_recognition(status, outcome.data, nth=nth, models=models, brands=brands)


def handle_command(storage: Storage, user_id: str, text: str) -> list[str] | None:
    """整則訊息完全等於指令才觸發。回傳要送出的訊息清單；不是指令回傳 None。"""
    cmd = text.strip()
    if cmd == "說明":
        return [HELP_TEXT]
    if cmd == "我的車庫":
        records = storage.read_records()
        models, brands, total = stats.user_summary(records, user_id)
        return format_garage(stats.garage(records, user_id), models, brands, total)
    if cmd == "排行":
        return [format_leaderboard(stats.leaderboard(storage.read_records()))]
    return None
