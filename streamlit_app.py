"""Streamlit dashboard for the hospital patient-flow MAS."""
from __future__ import annotations

from typing import Dict, List

import pandas as pd
import streamlit as st

from hospital.model import HospitalModel
from hospital.plans import build_sample_arrival_plan


st.set_page_config(page_title="Hospital Patient Flow", layout="wide")


def _create_model() -> HospitalModel:
    return HospitalModel(arrival_plan=build_sample_arrival_plan(), seed=123)


def _init_state() -> None:
    if "model" not in st.session_state:
        st.session_state.model = _create_model()
        st.session_state.summary = st.session_state.model.summary()
        st.session_state.history: List[Dict[str, object]] = []


def _update_summary() -> None:
    summary = st.session_state.model.summary()
    st.session_state.summary = summary
    st.session_state.history.append(summary)
    st.session_state.history = st.session_state.history[-100:]


def step_simulation(steps: int = 1) -> None:
    for _ in range(steps):
        st.session_state.model.step()
    _update_summary()


def reset_simulation() -> None:
    st.session_state.model = _create_model()
    st.session_state.history = []
    _update_summary()


def beds_dataframe(summary: Dict[str, object]) -> pd.DataFrame:
    rows: List[Dict[str, object]] = []
    for ward, stats in summary["beds"].items():
        row = {"Ward": ward, **{k.capitalize(): v for k, v in stats.items()}}
        rows.append(row)
    return pd.DataFrame(rows)


def patients_dataframe(summary: Dict[str, object]) -> pd.DataFrame:
    details = summary.get("patient_details", [])
    if not details:
        return pd.DataFrame(columns=["id", "state", "bed_id", "ward"])
    return pd.DataFrame(details).sort_values("id")


def history_dataframe(history: List[Dict[str, object]]) -> pd.DataFrame:
    if not history:
        return pd.DataFrame(columns=["step", "in_room", "ready_for_discharge", "discharged"])
    rows = []
    for snapshot in history:
        states = list(snapshot["patients"].values())
        rows.append(
            {
                "step": snapshot["step"],
                "in_room": sum(1 for state in states if state == "in_room"),
                "ready_for_discharge": sum(1 for state in states if state == "ready_for_discharge"),
                "discharged": sum(1 for state in states if state == "discharged"),
            }
        )
    return pd.DataFrame(rows)


def render_controls() -> None:
    col1, col2, col3 = st.columns(3)
    with col1:
        st.button("Step", on_click=lambda: step_simulation(1), use_container_width=True)
    with col2:
        st.button("Step x5", on_click=lambda: step_simulation(5), use_container_width=True)
    with col3:
        st.button("Reset", on_click=reset_simulation, use_container_width=True, type="secondary")


def render_metrics(summary: Dict[str, object]) -> None:
    total_patients = len(summary["patients"])
    available_beds = sum(stats["available"] for stats in summary["beds"].values())
    dirty_beds = sum(stats["dirty"] for stats in summary["beds"].values())
    occupied_beds = sum(stats["occupied"] for stats in summary["beds"].values())
    queues = summary.get("queues", {})

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Step", summary["step"])
    col2.metric("Patients tracked", total_patients)
    col3.metric("Beds available", available_beds)
    col4.metric("Beds occupied", occupied_beds)
    col5, col6, col7, col8 = st.columns(4)
    col5.metric("Waiting for beds", queues.get("admission_waiting", 0))
    col6.metric("Lab backlog", queues.get("lab_backlog", 0))
    col7.metric("Transport pending", queues.get("transport_pending", 0))
    col8.metric("Pharmacy pending", queues.get("pharmacy_pending", 0))
    st.caption(f"Dirty beds awaiting cleaning: {dirty_beds}")


def render_tables(summary: Dict[str, object]) -> None:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Bed availability")
        beds_df = beds_dataframe(summary)
        if beds_df.empty:
            st.info("No beds configured")
        else:
            st.dataframe(beds_df, hide_index=True)
    with col2:
        st.subheader("Patient states")
        patients_df = patients_dataframe(summary)
        if patients_df.empty:
            st.info("No patients yet")
        else:
            st.dataframe(
                patients_df.rename(
                    columns={"id": "Patient", "bed_id": "Bed", "ward": "Ward", "acuity": "Acuity"}
                ),
                hide_index=True,
            )


def render_history_chart(history: List[Dict[str, object]]) -> None:
    st.subheader("Throughput trend")
    history_df = history_dataframe(history)
    if history_df.empty:
        st.info("Run at least one step to see trends.")
        return
    st.line_chart(history_df.set_index("step"))


def main() -> None:
    _init_state()
    st.title("Hospital Patient Flow Dashboard")
    render_controls()
    render_metrics(st.session_state.summary)
    render_tables(st.session_state.summary)
    render_history_chart(st.session_state.history)


if __name__ == "__main__":
    main()
