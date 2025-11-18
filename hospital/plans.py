"""Sample arrival plans for simulations."""
from __future__ import annotations

from typing import List, Dict


def build_sample_arrival_plan() -> List[Dict[str, object]]:
    return [
        {"step": 0, "ward": "A", "acuity": "standard"},
        {"step": 1, "ward": "A", "acuity": "urgent"},
        {"step": 2, "ward": "B", "acuity": "standard"},
        {"step": 4, "ward": "A", "acuity": "standard"},
    ]
