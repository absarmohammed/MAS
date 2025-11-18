"""Entry point for running the hospital patient flow simulation."""
from __future__ import annotations

import logging
from pprint import pprint

from hospital.model import HospitalModel
from hospital.plans import build_sample_arrival_plan


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def run_simulation(steps: int = 12) -> None:
    model = HospitalModel(arrival_plan=build_sample_arrival_plan(), seed=123)
    for _ in range(steps):
        model.step()
        pprint(model.summary())


if __name__ == "__main__":
    run_simulation()
