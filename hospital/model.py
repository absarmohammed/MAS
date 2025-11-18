"""Mesa-based hospital patient flow model."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Deque, Dict, Iterable, List, Optional

from mesa import Model
from mesa.time import BaseScheduler

from .agents import (
    AdmissionAgent,
    CleaningAgent,
    DischargeAgent,
    DoctorAgent,
    LabAgent,
    NurseAgent,
    PatientAgent,
    PharmacyAgent,
    TransportAgent,
)
from .messages import Message, MessageType
from .resources import Bed, BedManager


class HospitalModel(Model):
    """Agent-based coordination model for hospital patient flow."""

    def __init__(
        self,
        arrival_plan: Optional[List[Dict[str, object]]] = None,
        seed: Optional[int] = None,
    ) -> None:
        super().__init__(seed)
        self.current_step: int = 0
        self.schedule = BaseScheduler(self)
        self.message_queues: Dict[str, Deque[Message]] = defaultdict(deque)
        self.arrival_plan = sorted(arrival_plan or [], key=lambda item: item["step"])
        self._arrival_index = 0
        self.next_patient_id = 1
        self.patients: Dict[int, PatientAgent] = {}

        self.bed_manager = BedManager(self._default_beds())

        self.admission = AdmissionAgent(self, self.bed_manager)
        self.doctor = DoctorAgent(self)
        self.nurse = NurseAgent(self)
        self.lab = LabAgent(self)
        self.transport = TransportAgent(self)
        self.pharmacy = PharmacyAgent(self)
        self.discharge = DischargeAgent(self)
        self.cleaning = CleaningAgent(self)

        for agent in [
            self.admission,
            self.doctor,
            self.nurse,
            self.lab,
            self.transport,
            self.pharmacy,
            self.discharge,
            self.cleaning,
        ]:
            self.schedule.add(agent)

    def _default_beds(self) -> Iterable[Bed]:
        beds: List[Bed] = []
        for ward, count in {"A": 4, "B": 3}.items():
            for idx in range(1, count + 1):
                beds.append(Bed(bed_id=f"{ward}-{idx:02d}", ward=ward))
        return beds

    # Messaging utilities -------------------------------------------------
    def send_message(self, message: Message) -> None:
        self.message_queues[message.recipient].append(message)

    def drain_messages(self, recipient: str) -> List[Message]:
        queue = self.message_queues.get(recipient)
        if not queue:
            return []
        messages = list(queue)
        queue.clear()
        return messages

    # Patient lifecycle ---------------------------------------------------
    def spawn_patient(self, ward: str, acuity: str) -> PatientAgent:
        patient_id = self.next_patient_id
        self.next_patient_id += 1
        patient = PatientAgent(patient_id, self, ward=ward, acuity=acuity)
        self.patients[patient_id] = patient
        self.schedule.add(patient)
        return patient

    # Simulation loop -----------------------------------------------------
    def step(self) -> None:  # pragma: no cover - orchestrates other agents
        self._inject_arrivals()
        self.schedule.step()
        self.current_step += 1

    def run(self, steps: int) -> None:
        for _ in range(steps):
            self.step()

    def _inject_arrivals(self) -> None:
        while self._arrival_index < len(self.arrival_plan):
            arrival = self.arrival_plan[self._arrival_index]
            if arrival["step"] > self.current_step:
                break
            payload = {
                "ward": arrival.get("ward", "A"),
                "acuity": arrival.get("acuity", "standard"),
            }
            self.send_message(
                Message(
                    sender="System",
                    recipient="Admission",
                    msg_type=MessageType.PATIENT_ARRIVAL,
                    payload=payload,
                )
            )
            self._arrival_index += 1

    def summary(self) -> Dict[str, object]:
        return {
            "step": self.current_step,
            "beds": self.bed_manager.status_summary(),
            "patients": {pid: patient.state.value for pid, patient in self.patients.items()},
            "patient_details": [
                {
                    "id": pid,
                    "state": patient.state.value,
                    "bed_id": patient.bed_id,
                    "ward": patient.ward,
                    "acuity": patient.acuity,
                }
                for pid, patient in self.patients.items()
            ],
            "queues": {
                "admission_waiting": self.admission.waiting_count,
                "lab_backlog": len(self.lab.queue),
                "transport_pending": self.transport.pending_count,
                "pharmacy_pending": self.pharmacy.pending_count,
            },
        }
