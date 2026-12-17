"""第二層檢查與清洗：不信任 claude -p 的輸出，也不信任上傳的檔案。"""

import io
import json
import re

from PIL import Image, UnidentifiedImageError

from schema import ENUMS, FIELDS, MAX_LEN

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
PLATE_MASK = "[已移除]"


class ValidationError(Exception):
    """code 會寫進 Excel 的 error_code 欄，或決定要回覆什麼。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


# ---------- 清洗 ----------

# 車牌：
#   1. 連字號兩側為「2～3 個字母」與「3～4 個數字」（順序不拘）：ABC-1234、AB-1234、1234-AB、ABC-123
#   2. 剛好 3 字母緊接 4 數字：ABC1234
#   3. 數字開頭的 3 碼（數字＋字母＋字母或數字），空格或連字號，再接 4 個數字：4SK 1899、4SK-1899、1A2 3456
# 前後不可緊貼字母、數字或連字號，以免切掉較長字串的一部分。
# 刻意不會比中 CX-5、GT-R、RAV4、Model 3、GR86、X5、MX-30、F-150、GLC300、e-208 等車款名稱。
_PLATE_RE = re.compile(
    r"(?<![A-Za-z0-9-])"
    r"(?:[A-Za-z]{2,3}-[0-9]{3,4}"
    r"|[0-9]{3,4}-[A-Za-z]{2,3}"
    r"|[A-Za-z]{3}[0-9]{4}"
    r"|[0-9][A-Za-z][A-Za-z0-9][ -][0-9]{4})"
    r"(?![A-Za-z0-9-])"
)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WS_RE = re.compile(r"[\t\r\n]+")
_ZWSP = "\u200b"


def scrub_plates(text: str) -> str:
    return _PLATE_RE.sub(PLATE_MASK, text)


def _neutralise_mentions(text: str) -> str:
    text = re.sub(r"@(everyone|here)", "@" + _ZWSP + r"\1", text, flags=re.IGNORECASE)
    return text.replace("<@", "<" + _ZWSP + "@")


def sanitize_text(text: str, max_len: int) -> str:
    """控制字元 → 換行改空白 → 車牌 → 提及 → 截斷。寫 Excel 與回覆前都要經過這裡。"""
    text = _WS_RE.sub(" ", text)
    text = _CONTROL_RE.sub("", text)
    text = scrub_plates(text)
    text = _neutralise_mentions(text)
    return text.strip()[:max_len]


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def excel_safe(value: str) -> str:
    """開頭看起來像公式的字串加上 '，讓 Excel 當純文字。"""
    if value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def excel_unescape(value: str) -> str:
    """讀回 Excel 時把 excel_safe 加上的 ' 拿掉。"""
    if value.startswith("'") and value[1:].startswith(_FORMULA_PREFIXES):
        return value[1:]
    return value


def make_car_key(brand_en: str, model_en: str) -> str:
    def norm(s: str) -> str:
        return " ".join(s.lower().replace("-", " ").replace("_", " ").split())

    return f"{norm(brand_en)}|{norm(model_en)}"


# ---------- claude -p 輸出 ----------

def parse_claude_output(stdout: str) -> dict:
    """解析 `claude -p --output-format json` 的外層結果，取出模型的結構化輸出。

    結構化輸出優先取 `structured_output`（2026-12-17 以 claude 2.1.351 實測確認此欄位存在，
    `result` 則是同一份 JSON 的字串）；沒有時退回把 `result` 字串當 JSON 解析。
    """
    try:
        envelope = json.loads(stdout)
    except (json.JSONDecodeError, TypeError) as e:
        raise ValidationError("invalid_json", f"envelope: {e}") from None
    if not isinstance(envelope, dict):
        raise ValidationError("invalid_json", "envelope is not an object")
    if envelope.get("is_error"):
        raise ValidationError("invalid_json", "claude reported is_error")

    data = envelope.get("structured_output")
    if data is None:
        result = envelope.get("result")
        if isinstance(result, dict):
            data = result
        else:
            try:
                data = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                raise ValidationError("invalid_json", "result is not JSON") from None
    if not isinstance(data, dict):
        raise ValidationError("invalid_json", "output is not an object")
    return data


def check_and_clean(data: dict) -> dict:
    """逐欄檢查型別、列舉、長度、多餘欄位與邏輯一致性，通過後回傳清洗過的新 dict。"""

    def fail(why: str):
        raise ValidationError("schema_mismatch", why)

    if not isinstance(data, dict):
        fail("not an object")
    if set(data) != set(FIELDS):
        fail(f"fields {sorted(set(data) ^ set(FIELDS))}")
    if type(data["is_car"]) is not bool:
        fail("is_car must be boolean")
    for name in FIELDS:
        if name != "is_car" and type(data[name]) is not str:
            fail(f"{name} must be string")
    for name, allowed in ENUMS.items():
        if data[name] not in allowed:
            fail(f"{name} not allowed")
    for name, n in MAX_LEN.items():
        if len(data[name]) > n:
            fail(f"{name} too long")

    if data["is_car"]:
        if not data["brand_en"].strip() or not data["model_en"].strip():
            fail("car without brand/model")
        if data["not_car_reason"]:
            fail("car with not_car_reason")
    elif not data["not_car_reason"]:
        fail("not car without reason")

    cleaned = dict(data)
    for name, n in MAX_LEN.items():
        cleaned[name] = sanitize_text(data[name], n)
    return cleaned


# ---------- 上傳的圖片 ----------

_ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
_ALLOWED_CTYPES = {"image/jpeg", "image/png", "image/webp"}


def precheck_attachment(filename: str, content_type: str | None, size: int) -> bool:
    """下載前依 Discord 宣告的資訊先擋一次；下載後仍要再用 check_image 確認實際內容。"""
    dot = filename.rfind(".")
    if dot < 0 or filename[dot:].lower() not in _ALLOWED_SUFFIXES:
        return False
    if content_type is not None and content_type.split(";")[0].strip().lower() not in _ALLOWED_CTYPES:
        return False
    return 0 < size <= MAX_IMAGE_BYTES


def check_image(data: bytes) -> str:
    """確認是 8 MB 以內的真實 jpg / png / webp，回傳程式自己決定的副檔名。"""
    if len(data) > MAX_IMAGE_BYTES:
        raise ValidationError("too_large")
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ValidationError("bad_image", "not a readable image") from None
    if fmt not in ALLOWED_FORMATS:
        raise ValidationError("bad_image", f"format {fmt}")
    return ALLOWED_FORMATS[fmt]
