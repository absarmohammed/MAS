"""Solara dashboard for the hospital patient-flow MAS."""
from __future__ import annotations

from typing import List, Dict

import matplotlib.pyplot as plt
import pandas as pd
import solara

from hospital.model import HospitalModel
from hospital.plans import build_sample_arrival_plan


def _create_model() -> HospitalModel:
    return HospitalModel(arrival_plan=build_sample_arrival_plan(), seed=123)


model_ref = solara.reactive(_create_model())
summary_ref = solara.reactive(model_ref.value.summary())
history_ref = solara.reactive([summary_ref.value])


def _record_summary() -> None:
    summary = model_ref.value.summary()
    summary_ref.set(summary)
    history = [*history_ref.value, summary]
    history_ref.set(history[-60:])


def step_simulation(steps: int = 1) -> None:
    for _ in range(steps):
        model_ref.value.step()
    _record_summary()


def reset_simulation() -> None:
    model_ref.set(_create_model())
    history_ref.set([])
    summary_ref.set(model_ref.value.summary())


def _beds_dataframe(summary: Dict[str, object]) -> pd.DataFrame:
    rows: List[Dict[str, object]] = []
    for ward, stats in summary["beds"].items():
        row = {"Ward": ward}
        row.update({label.capitalize(): value for label, value in stats.items()})
        rows.append(row)
    return pd.DataFrame(rows)


def _patients_dataframe(summary: Dict[str, object]) -> pd.DataFrame:
    rows = summary.get("patient_details", [])
    if not rows:
        return pd.DataFrame(columns=["id", "state", "bed_id", "ward"])
    return pd.DataFrame(rows).sort_values("id")


def _history_dataframe() -> pd.DataFrame:
    history = history_ref.value
    rows = []
    for snapshot in history:
        states = list(snapshot["patients"].values())
        rows.append(
            {
                "step": snapshot["step"],
                "in_rooms": sum(1 for s in states if s == "in_room"),
                "ready_for_discharge": sum(1 for s in states if s == "ready_for_discharge"),
                "discharged": sum(1 for s in states if s == "discharged"),
            }
        )
    return pd.DataFrame(rows)


@solara.component
def SummaryCards() -> None:
    summary = summary_ref.value
    total_patients = len(summary["patients"])
    available_beds = sum(stats["available"] for stats in summary["beds"].values())
    dirty_beds = sum(stats["dirty"] for stats in summary["beds"].values())
    queues = summary.get("queues", {})

    with solara.Row(gap="1rem"):
        with solara.Card("Simulation", style={"minWidth": "220px"}):
            solara.Text(f"Step: {summary['step']}")
            solara.Text(f"Patients tracked: {total_patients}")
        with solara.Card("Beds", style={"minWidth": "220px"}):
            solara.Text(f"Available beds: {available_beds}")
            solara.Text(f"Dirty beds: {dirty_beds}")
        with solara.Card("Operational Queues", style={"minWidth": "260px"}):
            solara.Text(f"Admission waiting: {queues.get('admission_waiting', 0)}")
            solara.Text(f"Lab backlog: {queues.get('lab_backlog', 0)}")
            solara.Text(f"Transport pending: {queues.get('transport_pending', 0)}")
            solara.Text(f"Pharmacy pending: {queues.get('pharmacy_pending', 0)}")


@solara.component
def ControlPanel() -> None:
    with solara.Row(gap="1rem"):
        solara.Button("Step", on_click=lambda: step_simulation(1), color="primary", icon_name="play_arrow")
        solara.Button("Step x5", on_click=lambda: step_simulation(5), color="primary", icon_name="fast_forward")
        solara.Button("Reset", on_click=reset_simulation, color="secondary", icon_name="restart_alt")


@solara.component
def BedsTable() -> None:
    df = _beds_dataframe(summary_ref.value)
    if df.empty:
        solara.Info("No bed data available.")
        return
    solara.DataFrame(df)


@solara.component
def PatientsTable() -> None:
    df = _patients_dataframe(summary_ref.value)
    if df.empty:
        solara.Info("No patients have arrived yet.")
        return
    solara.DataFrame(
        df.rename(columns={"id": "Patient", "bed_id": "Bed", "acuity": "Acuity"}),
    )


@solara.component
def HistoryChart() -> None:
    df = _history_dataframe()
    if df.empty:
        solara.Info("History will appear after the first simulation step.")
        return
    figure, ax = plt.subplots(figsize=(6, 3))
    ax.plot(df["step"], df["in_rooms"], label="In room")
    ax.plot(df["step"], df["ready_for_discharge"], label="Ready for discharge")
    ax.plot(df["step"], df["discharged"], label="Discharged")
    ax.set_xlabel("Step")
    ax.set_ylabel("Patients")
    ax.legend()
    ax.grid(True, linestyle=":", alpha=0.5)
    solara.FigureMatplotlib(figure)


@solara.component
def Page() -> None:
    solara.Markdown("# Hospital Patient Flow Dashboard")
    SummaryCards()
    solara.Div(style={"height": "0.5rem"})
    ControlPanel()
    solara.Div(style={"height": "1rem"})
    with solara.ColumnsResponsive(12, large=6):
        with solara.Card("Bed Availability"):
            BedsTable()
        with solara.Card("Patient States"):
            PatientsTable()
    solara.Div(style={"height": "1rem"})
    with solara.Card("Trend (last 60 steps)"):
        HistoryChart()
