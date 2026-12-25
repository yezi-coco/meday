from __future__ import annotations

import importlib.util
from pathlib import Path

CLI_PATH = Path("/Users/yezi/MeDay/backend/cli/meday.py")
spec = importlib.util.spec_from_file_location("meday_cli", CLI_PATH)
assert spec and spec.loader
meday_cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(meday_cli)


def test_parse_quick_foods() -> None:
    parsed = meday_cli._parse_quick_foods("悦鲜活牛奶:100ml,猕猴桃:80g，肯德基蛋挞:1份")
    assert parsed == [
        {"name": "悦鲜活牛奶", "grams": 100.0},
        {"name": "猕猴桃", "grams": 80.0},
        {"name": "肯德基蛋挞", "grams": 1.0},
    ]


def test_formatters_compact_output() -> None:
    txt = meday_cli._fmt_preview(
        {
            "committed": False,
            "draft_id": "d_123456",
            "all_matched": False,
            "unmatched": ["小象超市糯米笋"],
            "meals": [
                {
                    "date": "2026-12-28",
                    "label": "午餐",
                    "kcal": 436.0,
                    "carb_g": 58.4,
                    "protein_g": 27.1,
                    "fat_g": 23.6,
                    "foods": [
                        {"matched": True, "name": "米饭（生重）", "grams": 75, "kcal": 259.5, "source": "personal_rule"},
                        {"matched": False, "raw_name": "小象超市糯米笋", "grams": 100},
                    ],
                }
            ],
        }
    )
    assert "draft_id=d_123456" in txt
    assert "[未命中] 小象超市糯米笋" in txt
    assert "米饭（生重） 75g" in txt

    ctext = meday_cli._fmt_commit(
        {
            "draft_id": "d_123456",
            "committed_meals": 5,
            "affected_dates": ["2026-12-28", "2026-12-29"],
            "saved_to_library": ["小象超市糯米笋"],
            "today_budget": {"intake_kcal": 1638, "target_kcal": 1900, "percent": 86, "remaining_kcal": 262},
        }
    )
    assert "共 5 餐" in ctext and "小象超市糯米笋" in ctext and "剩余 262" in ctext
