"""純運算：所有統計都從 records 現算，只看 status == "counted" 的列。"""

from collections import defaultdict

COUNTED = "counted"


def _counted(records):
    return [r for r in records if r.get("status") == COUNTED]


def _brand_key(r) -> str:
    return r["car_key"].split("|", 1)[0]


def times_for(records, user_id: str, car_key: str) -> int:
    """這是你第 N 次傳這款車（包含這一次）。"""
    return sum(1 for r in _counted(records) if r["user_id"] == user_id and r["car_key"] == car_key)


def user_summary(records, user_id: str) -> tuple[int, int, int]:
    """回傳 (幾款車, 幾個品牌, 幾次有效紀錄)。"""
    mine = [r for r in _counted(records) if r["user_id"] == user_id]
    return len({r["car_key"] for r in mine}), len({_brand_key(r) for r in mine}), len(mine)


def garage(records, user_id: str) -> list[dict]:
    """依品牌分組；品牌依車款數多到少，品牌內依次數多到少。名稱取該款最早一筆。"""
    mine = sorted((r for r in _counted(records) if r["user_id"] == user_id), key=lambda r: r["created_at"])
    brands: dict[str, dict] = {}
    for r in mine:
        b = brands.setdefault(_brand_key(r), {
            "brand_en": r["brand_en"], "brand_zh": r["brand_zh"], "models": {}, "first": r["created_at"]})
        m = b["models"].setdefault(r["car_key"], {
            "model_en": r["model_en"], "model_zh": r["model_zh"], "count": 0, "first": r["created_at"]})
        m["count"] += 1

    groups = []
    for b in brands.values():
        models = sorted(b["models"].values(), key=lambda m: (-m["count"], m["first"]))
        groups.append({
            "brand_en": b["brand_en"], "brand_zh": b["brand_zh"], "first": b["first"],
            "models": [{k: m[k] for k in ("model_en", "model_zh", "count")} for m in models],
        })
    groups.sort(key=lambda g: (-len(g["models"]), g["first"]))
    for g in groups:
        del g["first"]
    return groups


def leaderboard(records, limit: int = 10) -> list[dict]:
    """排行：次數多 → 傳過的人多 → 最早被記錄。不含任何使用者資訊。"""
    rows = sorted(_counted(records), key=lambda r: r["created_at"])
    cars: dict[str, dict] = {}
    users: dict[str, set] = defaultdict(set)
    for r in rows:
        c = cars.setdefault(r["car_key"], {
            "brand_en": r["brand_en"], "brand_zh": r["brand_zh"],
            "model_en": r["model_en"], "model_zh": r["model_zh"],
            "count": 0, "first": r["created_at"]})
        c["count"] += 1
        users[r["car_key"]].add(r["user_id"])

    result = []
    for key, c in cars.items():
        result.append(c | {"users": len(users[key])})
    result.sort(key=lambda c: (-c["count"], -c["users"], c["first"]))
    for c in result:
        del c["first"]
    return result[:limit]
