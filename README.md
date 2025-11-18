# Hospital Patient Flow Multi-Agent System

This project demonstrates how a hospital can use a Mesa-based multi-agent system to coordinate patient flow from admission to discharge. Each agent represents a hospital department (admissions, doctor, nurse, lab, transport, discharge, cleaning) plus individual patient agents. Agents communicate on a message bus to negotiate resources like beds, lab slots, transport schedules, and cleaning crews so that patients move smoothly through their care pipeline.

## Features

- Agent-per-patient lifecycle with state tracking (`waiting_for_bed`, `in_room`, `waiting_for_results`, `ready_for_discharge`, `discharged`).
- Admission agent that matches incoming patients to clean beds using an acuity-aware priority queue.
- Doctor, nurse, lab, transport, discharge, pharmacy, and cleaning agents that coordinate orders, transport windows, prescriptions, paperwork, and turnover tasks.
- Lab and transport agents negotiate imaging slots with per-order processing times and transport capacity prioritization.
- Configurable arrival plan so you can model different patient loads, plus live queue metrics (admissions, lab, transport, pharmacy) surfaced in both dashboards.

## Getting Started

1. **Install dependencies**

   ```bash
   python -m venv .venv
   .venv\Scripts\activate  # Windows
   pip install -r requirements.txt
   ```

2. **Run the sample simulation (CLI)**

   ```bash
   python main.py
   ```

   Each simulation step prints a summary snapshot including the per-ward bed status and every patient\'s current state.

3. **Launch an interactive dashboard (frontends)**

   - **Solara (browser UI with React-like components)**

     ```bash
     solara run dashboard.py
     ```

     Gives you buttons for stepping/resetting plus live tables and a trend chart.

   - **Streamlit (data-app style UI)**

     ```bash
     streamlit run streamlit_app.py
     ```

     Renders metric cards, tables, and a throughput line chart with the same controls.

4. **Customize**
   - Update `hospital/plans.py` (used by the CLI and dashboard) to change arrival patterns.
   - Extend `hospital/agents.py` to add more detailed behaviors (e.g., multiple doctor teams, priority queues, probabilistic lab times).

## Project Structure

- `hospital/messages.py` – shared message envelope & message types
- `hospital/resources.py` – resource helpers (beds, lab orders/queue)
- `hospital/agents.py` – concrete Mesa agents for each hospital role
- `hospital/model.py` – Mesa model orchestrating scheduling & arrivals
- `hospital/plans.py` – reusable patient-arrival scenarios
- `main.py` – sample CLI runner
- `dashboard.py` – Solara-powered frontend dashboard
- `streamlit_app.py` – Streamlit-based dashboard

## Next Steps

- Add dashboards or data collectors to visualize throughput and bottlenecks.
- Model multiple wards and specialty-specific resource pools.
- Introduce stochastic durations and service times to stress-test scheduling policies.
