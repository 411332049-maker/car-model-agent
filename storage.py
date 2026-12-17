"""Excel 與照片的讀寫。所有寫入都由呼叫端在全域鎖內進行。"""

import os
import re
import uuid
from pathlib import Path

import openpyxl

from validate import excel_safe, excel_unescape

COLUMNS = [
    "record_id", "created_at", "user_id", "channel_id", "message_id", "photo_path", "status",
    "is_car", "not_car_reason", "brand_en", "brand_zh", "model_en", "model_zh", "car_key",
    "body_type", "features", "confidence", "error_code",
]
SHEET = "records"
ALLOWED_EXTS = {"jpg", "png", "webp"}
_DIGITS = re.compile(r"[0-9]+")
_RECORD_ID = re.compile(r"[0-9a-zA-Z]+")


class Storage:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.xlsx_path = self.data_dir / "car_log.xlsx"
        self._tmp_path = self.data_dir / "car_log.tmp.xlsx"

    @staticmethod
    def new_record_id() -> str:
        return uuid.uuid4().hex

    # ---------- 照片 ----------

    def save_photo(self, user_id: str, record_id: str, ext: str, data: bytes) -> str:
        """檔名完全由程式產生，不使用 Discord 上的原始檔名。回傳相對於 data_dir 的路徑。"""
        if not _DIGITS.fullmatch(user_id):
            raise ValueError("user_id must be digits")
        if not _RECORD_ID.fullmatch(record_id):
            raise ValueError("bad record_id")
        if ext not in ALLOWED_EXTS:
            raise ValueError("bad ext")
        rel = f"photos/{user_id}/{record_id}.{ext}"
        path = self.data_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return rel

    # ---------- Excel ----------

    def read_records(self) -> list[dict]:
        if not self.xlsx_path.exists():
            return []
        wb = openpyxl.load_workbook(self.xlsx_path, read_only=True)
        try:
            ws = wb[SHEET]
            rows = ws.iter_rows(values_only=True)
            header = [str(h) for h in next(rows, [])]
            records = []
            for values in rows:
                raw = dict(zip(header, values))
                rec = {}
                for col in COLUMNS:
                    v = raw.get(col)
                    if col == "is_car":
                        rec[col] = bool(v)
                    else:
                        rec[col] = excel_unescape("" if v is None else str(v))
                records.append(rec)
            return records
        finally:
            wb.close()

    def append_record(self, record: dict) -> None:
        """讀進記憶體 → 新增一列 → 寫暫存檔 → os.replace。中途失敗時正式檔不受影響。"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if self.xlsx_path.exists():
            wb = openpyxl.load_workbook(self.xlsx_path)
            ws = wb[SHEET]
        else:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = SHEET
            ws.append(COLUMNS)

        values = []
        for col in COLUMNS:
            v = record.get(col, "")
            if col == "is_car":
                values.append(bool(v))
            else:
                values.append(excel_safe(str(v)))
        ws.append(values)

        try:
            wb.save(self._tmp_path)
            os.replace(self._tmp_path, self.xlsx_path)
        finally:
            if self._tmp_path.exists():
                self._tmp_path.unlink()
