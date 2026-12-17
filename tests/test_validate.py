import io
import json

import pytest
from PIL import Image

from validate import (
    ValidationError,
    check_and_clean,
    check_image,
    excel_safe,
    excel_unescape,
    make_car_key,
    parse_claude_output,
    sanitize_text,
    scrub_plates,
)


# ---------- 車牌清洗 ----------

@pytest.mark.parametrize("plate", ["ABC-1234", "AB-1234", "1234-AB", "ABC-123", "ABC1234", "abc-1234"])
def test_plate_is_removed(plate):
    assert scrub_plates(plate) == "[已移除]"


def test_plate_inside_sentence_only_plate_is_replaced():
    assert scrub_plates("車牌 ABC-1234 的白色車") == "車牌 [已移除] 的白色車"


@pytest.mark.parametrize(
    "name",
    ["CX-5", "GT-R", "RAV4", "Model 3", "GR86", "X5", "MX-30", "CX-30", "F-150", "GLC300", "e-208"],
)
def test_model_names_are_not_scrubbed(name):
    assert scrub_plates(name) == name
    assert sanitize_text(name, 60) == name


def test_plate_glued_to_longer_token_is_not_partially_cut():
    # 長字串中的一段不該被切掉一半
    assert scrub_plates("XABC-12345") == "XABC-12345"


# ---------- 其他清洗 ----------

def test_control_chars_removed_and_newlines_become_spaces():
    assert sanitize_text("紅色\x00車身\x07\n霧燈\t", 200) == "紅色車身 霧燈"


@pytest.mark.parametrize("raw", ["@everyone 快看", "@here 快看", "<@123456> 快看", "<@&99> 快看"])
def test_mentions_are_neutralised(raw):
    out = sanitize_text(raw, 200)
    assert "@everyone" not in out
    assert "@here" not in out
    assert "<@" not in out


def test_sanitize_truncates_to_limit():
    assert sanitize_text("a" * 300, 200) == "a" * 200


# ---------- Excel 公式注入 ----------

@pytest.mark.parametrize("raw", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=1", "\r=1", "\n=1"])
def test_formula_prefix_is_escaped(raw):
    assert excel_safe(raw) == "'" + raw


@pytest.mark.parametrize("raw", ["Toyota", "CX-5", "", "1+1"])
def test_normal_text_is_not_escaped(raw):
    assert excel_safe(raw) == raw


def test_excel_unescape_roundtrip():
    for raw in ["=1+1", "@cmd", "Toyota", "'quoted"]:
        assert excel_unescape(excel_safe(raw)) == raw


# ---------- car_key ----------

def test_car_key_normalises_case_space_and_hyphen():
    assert make_car_key("Mazda", "CX-5") == make_car_key("mazda ", "cx  5") == "mazda|cx 5"


def test_car_key_brand_with_hyphen():
    assert make_car_key("Mercedes-Benz", "C-Class") == "mercedes benz|c class"


# ---------- JSON 檢查 ----------

def good():
    return {
        "is_car": True,
        "not_car_reason": "",
        "brand_en": "Toyota",
        "brand_zh": "豐田",
        "model_en": "Corolla",
        "model_zh": "卡羅拉",
        "body_type": "sedan",
        "features": "白色車身，LED 頭燈",
        "confidence": "high",
    }


def test_good_result_passes():
    assert check_and_clean(good()) == good()


def test_not_car_result_passes():
    data = good() | {"is_car": False, "not_car_reason": "toy_or_model", "brand_en": "", "model_en": "",
                     "brand_zh": "", "model_zh": "", "body_type": ""}
    assert check_and_clean(data)["is_car"] is False


def test_clean_scrubs_plate_in_features():
    data = good() | {"features": "車牌 ABC-1234，白色"}
    assert check_and_clean(data)["features"] == "車牌 [已移除]，白色"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("confidence"),                       # 缺欄位
        lambda d: d.update(owner="王小明"),                   # 多欄位
        lambda d: d.update(is_car="yes"),                    # 型別錯
        lambda d: d.update(confidence="very high"),          # 列舉外
        lambda d: d.update(body_type="tank"),                # 列舉外
        lambda d: d.update(features="長" * 201),             # 超長
        lambda d: d.update(brand_en=""),                     # is_car 但無品牌
        lambda d: d.update(model_en="   "),                  # is_car 但車款空白
        lambda d: d.update(not_car_reason="not_vehicle"),    # is_car 卻有原因
    ],
)
def test_schema_mismatch(mutate):
    data = good()
    mutate(data)
    with pytest.raises(ValidationError) as e:
        check_and_clean(data)
    assert e.value.code == "schema_mismatch"


def test_not_car_without_reason_is_mismatch():
    data = good() | {"is_car": False, "not_car_reason": ""}
    with pytest.raises(ValidationError) as e:
        check_and_clean(data)
    assert e.value.code == "schema_mismatch"


def test_bool_is_not_accepted_as_string_and_int_not_as_bool():
    data = good() | {"is_car": 1}
    with pytest.raises(ValidationError):
        check_and_clean(data)


# ---------- claude -p 外層輸出解析 ----------

def test_parse_structured_output_field():
    out = json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": good()})
    assert parse_claude_output(out) == good()


def test_parse_result_string_field():
    out = json.dumps({"type": "result", "is_error": False, "result": json.dumps(good())})
    assert parse_claude_output(out) == good()


@pytest.mark.parametrize("raw", ["not json", "", "[1,2]", json.dumps({"result": "我覺得是豐田"})])
def test_parse_invalid_json(raw):
    with pytest.raises(ValidationError) as e:
        parse_claude_output(raw)
    assert e.value.code == "invalid_json"


def test_parse_is_error_envelope():
    out = json.dumps({"type": "result", "is_error": True, "result": "something broke"})
    with pytest.raises(ValidationError) as e:
        parse_claude_output(out)
    assert e.value.code == "invalid_json"


# ---------- 圖片格式 ----------

def image_bytes(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.parametrize("fmt,ext", [("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")])
def test_check_image_accepts_real_images(fmt, ext):
    assert check_image(image_bytes(fmt)) == ext


def test_check_image_rejects_gif():
    with pytest.raises(ValidationError) as e:
        check_image(image_bytes("GIF"))
    assert e.value.code == "bad_image"


def test_check_image_rejects_text_renamed_as_jpg():
    with pytest.raises(ValidationError):
        check_image(b"this is not an image")


def test_check_image_rejects_too_large():
    with pytest.raises(ValidationError) as e:
        check_image(b"\xff" * (8 * 1024 * 1024 + 1))
    assert e.value.code == "too_large"


# ---------- 下載前的附件預檢（依 Discord 提供的檔名、類型、大小） ----------

from validate import precheck_attachment  # noqa: E402


@pytest.mark.parametrize("name,ctype", [
    ("car.jpg", "image/jpeg"), ("CAR.JPEG", "image/jpeg"), ("a.png", "image/png"), ("a.webp", "image/webp"),
    ("a.jpg", None),
])
def test_precheck_accepts_supported_images(name, ctype):
    assert precheck_attachment(name, ctype, 1000) is True


@pytest.mark.parametrize("name,ctype,size", [
    ("a.gif", "image/gif", 1000),
    ("a.txt", "text/plain", 10),
    ("a.jpg", "text/plain", 10),
    ("a.jpg", "image/jpeg", 8 * 1024 * 1024 + 1),
    ("noext", "image/jpeg", 10),
])
def test_precheck_rejects(name, ctype, size):
    assert precheck_attachment(name, ctype, size) is False


# ---------- 數字開頭、中間有空格或連字號的車牌（例如捷克車牌 4SK 1899） ----------

@pytest.mark.parametrize("plate", ["4SK 1899", "4SK-1899", "4sk 1899", "1A2 3456", "2AB-0001"])
def test_digit_first_plate_is_removed(plate):
    assert scrub_plates(plate) == "[已移除]"


def test_digit_first_plate_in_sentence():
    assert sanitize_text("前保桿掛著 4SK 1899 的歐規車牌", 200) == "前保桿掛著 [已移除] 的歐規車牌"


@pytest.mark.parametrize("text", [
    "Model 3", "CX-5", "GT-R", "RAV4", "GR86", "X5", "MX-30", "F-150", "GLC300", "e-208",
    "Kamiq", "Octavia RS", "3 Series 2024", "2024 款", "1.5 TSI", "A4 2020",
])
def test_names_and_years_still_kept(text):
    assert scrub_plates(text) == text
