"""claude -p 輸出的 JSON 格式：同一份定義同時給 --json-schema 和 validate.py 使用。"""

import json

NOT_CAR_REASONS = ["", "not_vehicle", "toy_or_model", "drawing_or_render", "too_unclear"]
BODY_TYPES = ["sedan", "suv", "hatchback", "coupe", "sports", "wagon",
              "pickup", "mpv", "van", "convertible", "other", ""]
CONFIDENCES = ["high", "medium", "low"]

# 文字欄位的最大長度
MAX_LEN = {
    "brand_en": 40,
    "brand_zh": 20,
    "model_en": 60,
    "model_zh": 30,
    "features": 200,
}

ENUMS = {
    "not_car_reason": NOT_CAR_REASONS,
    "body_type": BODY_TYPES,
    "confidence": CONFIDENCES,
}

FIELDS = ["is_car", "not_car_reason", "brand_en", "brand_zh", "model_en", "model_zh",
          "body_type", "features", "confidence"]

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": FIELDS,
    "properties": {
        "is_car": {"type": "boolean"},
        **{name: {"type": "string", "enum": values} for name, values in ENUMS.items()},
        **{name: {"type": "string", "maxLength": n} for name, n in MAX_LEN.items()},
    },
}


def schema_json() -> str:
    return json.dumps(SCHEMA, ensure_ascii=False, separators=(",", ":"))
