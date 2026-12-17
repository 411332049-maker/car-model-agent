from stats import garage, leaderboard, times_for, user_summary
from validate import make_car_key

_seq = [0]


def rec(user, brand, model, status="counted", brand_zh="", model_zh="", at=None):
    _seq[0] += 1
    return {
        "user_id": user,
        "status": status,
        "brand_en": brand,
        "brand_zh": brand_zh,
        "model_en": model,
        "model_zh": model_zh,
        "car_key": make_car_key(brand, model),
        "created_at": at or f"2026-12-17T10:00:{_seq[0]:02d}+08:00",
    }


def test_nth_time_counts_same_user_same_car_including_this_one():
    rows = [rec("A", "Toyota", "Corolla") for _ in range(3)]
    assert times_for(rows, "A", make_car_key("Toyota", "Corolla")) == 3


def test_car_key_variants_count_as_same_car():
    rows = [rec("A", "Mazda", "CX-5"), rec("A", "mazda", "cx 5")]
    assert times_for(rows, "A", "mazda|cx 5") == 2
    assert user_summary(rows, "A") == (1, 1, 2)


def test_models_and_brands_count():
    rows = [
        rec("A", "Toyota", "Corolla"),
        rec("A", "Toyota", "RAV4"),
        rec("A", "Toyota", "Corolla"),
        rec("A", "Mazda", "CX-5"),
    ]
    # (幾款, 幾個品牌, 幾次)
    assert user_summary(rows, "A") == (3, 2, 4)


def test_users_are_independent():
    rows = [rec("A", "Toyota", "Corolla"), rec("A", "Toyota", "Corolla"), rec("B", "Toyota", "Corolla")]
    key = make_car_key("Toyota", "Corolla")
    assert times_for(rows, "A", key) == 2
    assert times_for(rows, "B", key) == 1
    assert user_summary(rows, "B") == (1, 1, 1)
    assert user_summary(rows, "C") == (0, 0, 0)


def test_non_counted_statuses_are_ignored_everywhere():
    rows = [rec("A", "Ferrari", "F40", status=s) for s in ["low_confidence", "not_car", "error", "excluded"]]
    rows.append(rec("A", "Toyota", "Corolla"))
    assert times_for(rows, "A", make_car_key("Ferrari", "F40")) == 0
    assert user_summary(rows, "A") == (1, 1, 1)
    assert [g["brand_en"] for g in garage(rows, "A")] == ["Toyota"]
    assert [r["model_en"] for r in leaderboard(rows)] == ["Corolla"]


def test_leaderboard_top10_only():
    rows = [rec("A", "Brand", f"M{i}") for i in range(12)]
    assert len(leaderboard(rows)) == 10


def test_leaderboard_counts_and_users():
    rows = [rec("A", "Toyota", "Corolla"), rec("A", "Toyota", "Corolla"), rec("B", "Toyota", "Corolla")]
    top = leaderboard(rows)[0]
    assert (top["count"], top["users"]) == (3, 2)


def test_leaderboard_tie_break_users_then_earliest():
    rows = [
        # X：2 次 1 人，最早
        rec("A", "Brand", "X", at="2026-12-01T00:00:00+08:00"),
        rec("A", "Brand", "X", at="2026-12-02T00:00:00+08:00"),
        # Y：2 次 2 人
        rec("A", "Brand", "Y", at="2026-12-05T00:00:00+08:00"),
        rec("B", "Brand", "Y", at="2026-12-06T00:00:00+08:00"),
        # Z：2 次 1 人，比 X 晚
        rec("A", "Brand", "Z", at="2026-12-03T00:00:00+08:00"),
        rec("A", "Brand", "Z", at="2026-12-04T00:00:00+08:00"),
        # W：3 次
        rec("C", "Brand", "W"), rec("C", "Brand", "W"), rec("C", "Brand", "W"),
    ]
    assert [r["model_en"] for r in leaderboard(rows)] == ["W", "Y", "X", "Z"]


def test_garage_grouped_by_brand_and_sorted():
    rows = [
        rec("A", "Mazda", "CX-5"),
        rec("A", "Toyota", "Corolla", brand_zh="豐田", model_zh="卡羅拉"),
        rec("A", "Toyota", "Corolla", brand_zh="豐田", model_zh="卡羅拉"),
        rec("A", "Toyota", "RAV4", brand_zh="豐田"),
        rec("B", "BMW", "X5"),
    ]
    groups = garage(rows, "A")
    assert [g["brand_en"] for g in groups] == ["Toyota", "Mazda"]
    assert groups[0]["brand_zh"] == "豐田"
    assert [(m["model_en"], m["count"]) for m in groups[0]["models"]] == [("Corolla", 2), ("RAV4", 1)]
    assert groups[0]["models"][0]["model_zh"] == "卡羅拉"


def test_empty_inputs():
    assert garage([], "A") == []
    assert leaderboard([]) == []
