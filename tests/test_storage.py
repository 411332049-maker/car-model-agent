import re

import openpyxl
import pytest

from storage import COLUMNS, Storage

UID = "123456789012345678"  # 18 位數的 Discord ID


def row(**kw):
    base = {c: "" for c in COLUMNS}
    base.update(
        record_id="r1", created_at="2026-12-17T10:00:00+08:00", user_id=UID, channel_id="42",
        message_id="7", photo_path="photos/x.jpg", status="counted", is_car=True,
        brand_en="Toyota", brand_zh="豐田", model_en="Corolla", model_zh="卡羅拉",
        car_key="toyota|corolla", body_type="sedan", features="白色", confidence="high",
    )
    base.update(kw)
    return base


def test_read_missing_file_returns_empty(tmp_path):
    assert Storage(tmp_path).read_records() == []


def test_append_then_read_roundtrip(tmp_path):
    s = Storage(tmp_path)
    s.append_record(row())
    s.append_record(row(record_id="r2", is_car=False, status="not_car"))
    records = s.read_records()
    assert records == [row(), row(record_id="r2", is_car=False, status="not_car")]


def test_header_row_matches_columns(tmp_path):
    s = Storage(tmp_path)
    s.append_record(row())
    ws = openpyxl.load_workbook(s.xlsx_path)["records"]
    assert [c.value for c in ws[1]] == COLUMNS


def test_user_id_is_stored_as_text_without_precision_loss(tmp_path):
    s = Storage(tmp_path)
    s.append_record(row())
    ws = openpyxl.load_workbook(s.xlsx_path)["records"]
    cell = ws.cell(row=2, column=COLUMNS.index("user_id") + 1)
    assert cell.value == UID
    assert cell.data_type == "s"


def test_formula_is_escaped_in_file_and_unescaped_on_read(tmp_path):
    s = Storage(tmp_path)
    s.append_record(row(features="=HYPERLINK(\"http://evil\")"))
    ws = openpyxl.load_workbook(s.xlsx_path)["records"]
    cell = ws.cell(row=2, column=COLUMNS.index("features") + 1)
    assert cell.data_type == "s"
    assert cell.value.startswith("'=")
    assert s.read_records()[0]["features"] == "=HYPERLINK(\"http://evil\")"


def test_no_temp_file_left_after_write(tmp_path):
    s = Storage(tmp_path)
    s.append_record(row())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["car_log.xlsx"]


def test_failed_write_keeps_old_file(tmp_path, monkeypatch):
    s = Storage(tmp_path)
    s.append_record(row())
    before = s.xlsx_path.read_bytes()

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(openpyxl.Workbook, "save", boom)
    with pytest.raises(OSError):
        s.append_record(row(record_id="r2"))
    assert s.xlsx_path.read_bytes() == before


def test_new_record_id_is_uuid(tmp_path):
    rid = Storage.new_record_id()
    assert re.fullmatch(r"[0-9a-f]{32}", rid)


def test_save_photo_uses_generated_name(tmp_path):
    s = Storage(tmp_path)
    rel = s.save_photo(UID, "abc123", "jpg", b"data")
    assert rel == f"photos/{UID}/abc123.jpg"
    assert (tmp_path / rel).read_bytes() == b"data"


@pytest.mark.parametrize("uid,rid,ext", [
    ("../evil", "abc", "jpg"),
    ("123", "../../x", "jpg"),
    ("123", "abc", "exe"),
    ("12a", "abc", "png"),
])
def test_save_photo_rejects_unsafe_parts(tmp_path, uid, rid, ext):
    with pytest.raises(ValueError):
        Storage(tmp_path).save_photo(uid, rid, ext, b"x")
