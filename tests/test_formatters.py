from formatters import (
    HELP_TEXT,
    MAX_MESSAGE,
    car_name,
    format_garage,
    format_leaderboard,
    format_rate_limited,
    format_recognition,
    split_messages,
)


def test_car_name_with_and_without_chinese():
    assert car_name("Toyota", "豐田") == "Toyota 豐田"
    assert car_name("RAV4", "") == "RAV4"


def result(**kw):
    base = {
        "is_car": True, "not_car_reason": "", "brand_en": "Toyota", "brand_zh": "豐田",
        "model_en": "Corolla", "model_zh": "卡羅拉", "body_type": "sedan",
        "features": "白色車身", "confidence": "high",
    }
    return base | kw


def test_counted_reply_has_all_parts():
    text = format_recognition("counted", result(), nth=3, models=7, brands=4)
    for part in ["Toyota 豐田", "Corolla 卡羅拉", "轎車", "白色車身", "高", "第 3 次", "7 款車", "4 個品牌"]:
        assert part in text


def test_low_confidence_reply_says_not_counted():
    text = format_recognition("low_confidence", result(confidence="low"), nth=0, models=2, brands=1)
    assert "Corolla" in text
    assert "不算" in text
    assert "第 0 次" not in text


def test_not_car_reply_explains_reason():
    data = result(is_car=False, not_car_reason="toy_or_model", brand_en="", model_en="")
    text = format_recognition("not_car", data, nth=0, models=0, brands=0)
    assert "模型" in text


def test_error_reply_has_no_details():
    text = format_recognition("error", None, nth=0, models=0, brands=0)
    assert "辨識失敗" in text


def test_rate_limited_message():
    assert "等 30 秒" in format_rate_limited(30)


def test_split_messages_respects_limit_and_keeps_everything():
    lines = [f"• 車款{i} ×{i}" for i in range(500)]
    chunks = split_messages(lines)
    assert len(chunks) > 1
    assert all(len(c) <= MAX_MESSAGE for c in chunks)
    joined = "\n".join(chunks)
    for line in lines:
        assert line in joined


def test_split_messages_hard_splits_overlong_line():
    chunks = split_messages(["x" * 4500])
    assert all(len(c) <= MAX_MESSAGE for c in chunks)
    assert "".join(chunks) == "x" * 4500


def test_garage_format():
    groups = [
        {"brand_en": "Toyota", "brand_zh": "豐田", "models": [
            {"model_en": "Corolla", "model_zh": "卡羅拉", "count": 4},
            {"model_en": "RAV4", "model_zh": "", "count": 2},
        ]},
    ]
    chunks = format_garage(groups, models=2, brands=1, total=6)
    text = "\n".join(chunks)
    assert "共 2 款車、1 個品牌、總計 6 次" in text
    assert "Toyota 豐田（2 款）" in text
    assert "Corolla 卡羅拉 ×4" in text
    assert "RAV4 ×2" in text


def test_garage_empty():
    assert "還是空的" in format_garage([], 0, 0, 0)[0]


def test_garage_huge_is_split_without_loss():
    groups = [{"brand_en": f"Brand{b}", "brand_zh": "", "models": [
        {"model_en": f"Model{b}-{m}", "model_zh": "", "count": 1} for m in range(30)
    ]} for b in range(20)]
    chunks = format_garage(groups, models=600, brands=20, total=600)
    assert all(len(c) <= MAX_MESSAGE for c in chunks)
    text = "\n".join(chunks)
    assert "Model19-29" in text and "Model0-0" in text


def test_leaderboard_format_has_no_user_ids():
    rows = [{"brand_en": "Toyota", "brand_zh": "豐田", "model_en": "Corolla", "model_zh": "卡羅拉",
             "count": 12, "users": 5}]
    text = format_leaderboard(rows)
    assert "1. Toyota 豐田 Corolla 卡羅拉：12 次，5 人" in text


def test_leaderboard_empty():
    assert "圖鑑還是空的" in format_leaderboard([])


def test_help_lists_commands():
    for word in ["我的車庫", "排行", "說明"]:
        assert word in HELP_TEXT
