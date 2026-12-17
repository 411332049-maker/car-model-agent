import asyncio

from pipeline import decide_status, handle_command, process_photo
from recognizer import Outcome
from storage import Storage

A = "111111111111111111"
B = "222222222222222222"

CAR = {
    "is_car": True, "not_car_reason": "", "brand_en": "Toyota", "brand_zh": "豐田",
    "model_en": "Corolla", "model_zh": "卡羅拉", "body_type": "sedan",
    "features": "白色", "confidence": "high",
}


def fake(outcome):
    async def recognize(image, ext):
        return outcome
    return recognize


def photo(storage, user, outcome):
    return asyncio.run(process_photo(storage, fake(outcome), user, "42", "7", b"IMG", "jpg"))


def test_decide_status():
    assert decide_status(Outcome(CAR, None)) == "counted"
    assert decide_status(Outcome(CAR | {"confidence": "medium"}, None)) == "counted"
    assert decide_status(Outcome(CAR | {"confidence": "low"}, None)) == "low_confidence"
    assert decide_status(Outcome(CAR | {"is_car": False, "not_car_reason": "not_vehicle"}, None)) == "not_car"
    assert decide_status(Outcome(None, "timeout")) == "error"


def test_nth_increases_and_summary(tmp_path):
    s = Storage(tmp_path)
    assert "第 1 次" in photo(s, A, Outcome(CAR, None))
    reply = photo(s, A, Outcome(CAR, None))
    assert "第 2 次" in reply and "1 款車、1 個品牌" in reply
    reply = photo(s, A, Outcome(CAR | {"brand_en": "Mazda", "brand_zh": "馬自達", "model_en": "CX-5", "model_zh": ""}, None))
    assert "第 1 次" in reply and "2 款車、2 個品牌" in reply


def test_users_are_separate(tmp_path):
    s = Storage(tmp_path)
    photo(s, A, Outcome(CAR, None))
    photo(s, A, Outcome(CAR, None))
    assert "第 1 次" in photo(s, B, Outcome(CAR, None))


def test_low_confidence_is_recorded_but_not_counted(tmp_path):
    s = Storage(tmp_path)
    reply = photo(s, A, Outcome(CAR | {"confidence": "low"}, None))
    assert "不算" in reply and "0 款車" in reply
    rec = s.read_records()[0]
    assert rec["status"] == "low_confidence"
    assert rec["car_key"] == "toyota|corolla"


def test_error_is_recorded_with_code_and_photo(tmp_path):
    s = Storage(tmp_path)
    reply = photo(s, A, Outcome(None, "timeout"))
    assert "辨識失敗" in reply
    rec = s.read_records()[0]
    assert (rec["status"], rec["error_code"], rec["car_key"]) == ("error", "timeout", "")
    assert (tmp_path / rec["photo_path"]).read_bytes() == b"IMG"


def test_not_car_recorded(tmp_path):
    s = Storage(tmp_path)
    data = CAR | {"is_car": False, "not_car_reason": "drawing_or_render", "brand_en": "", "model_en": "",
                  "brand_zh": "", "model_zh": "", "body_type": ""}
    reply = photo(s, A, Outcome(data, None))
    assert "繪圖" in reply
    assert s.read_records()[0]["status"] == "not_car"


def test_commands_exact_match_only(tmp_path):
    s = Storage(tmp_path)
    assert handle_command(s, A, "我的車庫好像怪怪的") is None
    assert handle_command(s, A, "看排行") is None
    assert handle_command(s, A, "  說明 ")[0].startswith("📖")


def test_garage_and_leaderboard_commands(tmp_path):
    s = Storage(tmp_path)
    photo(s, A, Outcome(CAR, None))
    photo(s, B, Outcome(CAR, None))
    garage = "\n".join(handle_command(s, A, "我的車庫"))
    assert "共 1 款車、1 個品牌、總計 1 次" in garage
    board = "\n".join(handle_command(s, A, "排行"))
    assert "1. Toyota 豐田 Corolla 卡羅拉：2 次，2 人" in board
    assert A not in board and B not in board
