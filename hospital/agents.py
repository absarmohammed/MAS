"""Agent implementations for the hospital patient-flow MAS."""
from __future__ import annotations

import logging
import uuid
import heapq
from enum import Enum
from typing import Dict, List, Optional, Set, TYPE_CHECKING

from mesa import Agent

from .messages import Message, MessageType
from .resources import BedManager, LabOrder, LabQueue

if TYPE_CHECKING:  # pragma: no cover
    from .model import HospitalModel

logger = logging.getLogger(__name__)

ACUITY_PRIORITIES = {
    "critical": 3,
    "urgent": 2,
    "standard": 1,
    "elective": 0,
}

CARE_PLANS = {
    "critical": ["blood", "xray", "ct"],
    "urgent": ["blood", "xray", "ct"],
    "standard": ["blood", "xray"],
    "elective": ["blood"],
}

IMAGING_ORDERS = {"xray", "ct"}


class PatientState(str, Enum):
    WAITING_FOR_BED = "waiting_for_bed"
    IN_ROOM = "in_room"
    WAITING_FOR_TESTS = "waiting_for_tests"
    WAITING_FOR_RESULTS = "waiting_for_results"
    READY_FOR_DISCHARGE = "ready_for_discharge"
    DISCHARGED = "discharged"


class HospitalAgent(Agent):
    """Base agent that provides message helpers."""

    def __init__(self, unique_id: str, model: "HospitalModel") -> None:
        super().__init__(unique_id, model)
        self.name = unique_id

    def inbox(self) -> List[Message]:
        return self.model.drain_messages(self.name)

    def send(self, recipient: str, msg_type: MessageType, **payload) -> None:
        self.model.send_message(
            Message(
                sender=self.name,
                recipient=recipient,
                msg_type=msg_type,
                payload=payload,
            )
        )

    def broadcast(self, recipients: List[str], msg_type: MessageType, **payload) -> None:
        for recipient in recipients:
            self.send(recipient, msg_type, **payload)


class PatientAgent(HospitalAgent):
    """Represents an individual patient journey."""

    def __init__(self, patient_id: int, model: "HospitalModel", ward: str, acuity: str) -> None:
        super().__init__(f"Patient-{patient_id}", model)
        self.patient_id = patient_id
        self.ward = ward
        self.acuity = acuity
        self.state: PatientState = PatientState.WAITING_FOR_BED
        self.bed_id: Optional[str] = None
        self.required_orders: List[str] = list(self._plan_orders())
        self.completed_orders: Set[str] = set()
        self.lab_results: Dict[str, Dict[str, str]] = {}

    @property
    def outstanding_orders(self) -> Set[str]:
        return set(self.required_orders) - self.completed_orders

    @property
    def priority(self) -> int:
        return ACUITY_PRIORITIES.get(self.acuity, ACUITY_PRIORITIES["standard"])

    def _plan_orders(self) -> List[str]:
        return CARE_PLANS.get(self.acuity, CARE_PLANS["standard"])

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.BED_ASSIGNED:
                self._handle_bed_assigned(message)
            elif message.msg_type == MessageType.LAB_RESULT:
                self._handle_lab_result(message)
            elif message.msg_type == MessageType.DISCHARGED:
                self._handle_discharge(message)

    def _handle_bed_assigned(self, message: Message) -> None:
        self.bed_id = message.payload["bed_id"]
        self.state = PatientState.IN_ROOM
        self.send(
            "Doctor",
            MessageType.STATE_UPDATE,
            patient_id=self.patient_id,
            state=self.state.value,
            bed_id=self.bed_id,
            acuity=self.acuity,
            outstanding=list(self.outstanding_orders),
        )
        self.send(
            "Nurse",
            MessageType.STATE_UPDATE,
            patient_id=self.patient_id,
            state=self.state.value,
            bed_id=self.bed_id,
            acuity=self.acuity,
        )

    def _handle_lab_result(self, message: Message) -> None:
        order_type = message.payload["order_type"]
        self.completed_orders.add(order_type)
        self.lab_results[order_type] = message.payload["result"]
        if self.outstanding_orders:
            self.state = PatientState.WAITING_FOR_RESULTS
        else:
            self.state = PatientState.READY_FOR_DISCHARGE
            self.send(
                "Doctor",
                MessageType.STATE_UPDATE,
                patient_id=self.patient_id,
                state=self.state.value,
                bed_id=self.bed_id,
                acuity=self.acuity,
                lab_results=self.lab_results,
            )

    def _handle_discharge(self, message: Message) -> None:
        self.state = PatientState.DISCHARGED
        self.send(
            "Cleaning",
            MessageType.CLEANING_REQUEST,
            patient_id=self.patient_id,
            bed_id=self.bed_id,
            priority="now",
        )


class AdmissionAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel", bed_manager: BedManager) -> None:
        super().__init__("Admission", model)
        self.bed_manager = bed_manager
        self.waiting_patients: List[tuple[int, int, int]] = []
        self._arrival_counter = 0

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.PATIENT_ARRIVAL:
                self._create_patient(message.payload)
            elif message.msg_type == MessageType.BED_RELEASED:
                self._release_bed(message.payload)
            elif message.msg_type == MessageType.CLEANING_COMPLETE:
                bed_id = message.payload["bed_id"]
                self.bed_manager.mark_clean(bed_id)

        self._assign_beds()

    def _create_patient(self, payload: Dict[str, str]) -> None:
        patient = self.model.spawn_patient(payload["ward"], payload["acuity"])
        heapq.heappush(
            self.waiting_patients,
            (-patient.priority, self._arrival_counter, patient.patient_id),
        )
        self._arrival_counter += 1
        logger.info("Patient %s waiting for bed", patient.patient_id)

    def _release_bed(self, payload: Dict[str, str]) -> None:
        bed_id = payload["bed_id"]
        self.bed_manager.release(bed_id)
        logger.info("Bed %s released", bed_id)

    def _assign_beds(self) -> None:
        if not self.waiting_patients:
            return
        requeue: List[tuple[int, int, int]] = []
        while self.waiting_patients:
            priority, order, patient_id = heapq.heappop(self.waiting_patients)
            patient = self.model.patients.get(patient_id)
            if not patient:
                continue
            bed = self.bed_manager.find_available(ward=patient.ward)
            if bed:
                bed.assign(patient_id)
                self.send(patient.name, MessageType.BED_ASSIGNED, bed_id=bed.bed_id)
                self.send(
                    "Nurse",
                    MessageType.STATE_UPDATE,
                    patient_id=patient_id,
                    state=PatientState.IN_ROOM.value,
                    bed_id=bed.bed_id,
                )
            else:
                requeue.append((priority, order, patient_id))
        for item in requeue:
            heapq.heappush(self.waiting_patients, item)

    @property
    def waiting_count(self) -> int:
        return len(self.waiting_patients)


class DoctorAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Doctor", model)
        self.patients_with_plans: Set[int] = set()

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.STATE_UPDATE:
                self._handle_state_update(message.payload)
            elif message.msg_type == MessageType.LAB_RESULT:
                self._handle_lab_result(message.payload)

    def _handle_state_update(self, payload: Dict[str, str]) -> None:
        patient_id = payload["patient_id"]
        patient = self.model.patients.get(patient_id)
        raw_state = payload["state"]
        state = raw_state if isinstance(raw_state, PatientState) else PatientState(raw_state)
        acuity = payload.get("acuity") or (patient.acuity if patient else "standard")
        if state == PatientState.IN_ROOM and patient:
            self._create_plan(patient, payload["bed_id"], payload.get("outstanding", []))
        elif state == PatientState.READY_FOR_DISCHARGE:
            self.send(
                "Discharge",
                MessageType.DISCHARGE_READY,
                patient_id=patient_id,
                bed_id=payload["bed_id"],
                acuity=acuity,
            )
            self.send(
                "Nurse",
                MessageType.DISCHARGE_READY,
                patient_id=patient_id,
                bed_id=payload["bed_id"],
                acuity=acuity,
            )
            self.send(
                "Cleaning",
                MessageType.CLEANING_REQUEST,
                patient_id=patient_id,
                bed_id=payload["bed_id"],
                priority="pending",
            )
            self.send(
                "Pharmacy",
                MessageType.PHARMACY_REQUEST,
                patient_id=patient_id,
                bed_id=payload["bed_id"],
                acuity=acuity,
            )

    def _create_plan(self, patient: PatientAgent, bed_id: str, outstanding: List[str]) -> None:
        patient_id = patient.patient_id
        if patient_id in self.patients_with_plans:
            return
        self.patients_with_plans.add(patient_id)
        order_priority = patient.priority
        for order_type in outstanding:
            order_id = f"{patient_id}-{order_type}-{uuid.uuid4().hex[:5]}"
            requires_transport = order_type in IMAGING_ORDERS
            self.send(
                "Lab",
                MessageType.LAB_ORDER,
                patient_id=patient_id,
                order_type=order_type,
                priority=order_priority,
                order_id=order_id,
                requires_transport=requires_transport,
            )
            if requires_transport:
                self.send(
                    "Transport",
                    MessageType.TRANSPORT_REQUEST,
                    patient_id=patient_id,
                    bed_id=bed_id,
                    order_id=order_id,
                    priority=order_priority,
                )

    def _handle_lab_result(self, payload: Dict[str, str]) -> None:
        # When all orders resolved, patient agent notifies us with READY state
        pass


class NurseAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Nurse", model)
        self.active_patients: Set[int] = set()

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.STATE_UPDATE:
                self.active_patients.add(message.payload["patient_id"])
            elif message.msg_type == MessageType.DISCHARGE_READY:
                patient_id = message.payload["patient_id"]
                bed_id = message.payload["bed_id"]
                self.send(
                    "Discharge",
                    MessageType.STATE_UPDATE,
                    patient_id=patient_id,
                    bed_id=bed_id,
                    note="Nurse complete",
                )
            elif message.msg_type == MessageType.DISCHARGED:
                patient_id = message.payload["patient_id"]
                self.active_patients.discard(patient_id)
            elif message.msg_type == MessageType.PHARMACY_READY:
                logger.info("Pharmacy complete for patient %s", message.payload["patient_id"])


class LabAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Lab", model)
        self.queue = LabQueue()
        self.transport_status: Dict[str, Dict[str, object]] = {}
        self.order_lookup: Dict[str, LabOrder] = {}
        self.order_durations = {"blood": 1, "xray": 2, "ct": 3}

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.LAB_ORDER:
                self._handle_order(message.payload)
            elif message.msg_type == MessageType.TRANSPORT_CONFIRM:
                self._handle_transport_confirmation(message.payload)

        self._process_orders()

    def _handle_order(self, payload: Dict[str, object]) -> None:
        duration = self.order_durations.get(payload["order_type"], 1)
        order = LabOrder(
            order_id=payload["order_id"],
            patient_id=payload["patient_id"],
            order_type=payload["order_type"],
            priority=int(payload.get("priority", 0)),
            eta=self.model.current_step + duration,
        )
        self.queue.submit(order)
        self.order_lookup[order.order_id] = order
        if payload.get("requires_transport"):
            self.transport_status[order.order_id] = {"confirmed": False}
        else:
            self.transport_status[order.order_id] = {"confirmed": True, "scheduled_step": order.eta}

    def _handle_transport_confirmation(self, payload: Dict[str, object]) -> None:
        order_id = payload["order_id"]
        status = self.transport_status.setdefault(order_id, {})
        status.update(payload)
        status["confirmed"] = True
        order = self.order_lookup.get(order_id)
        if order:
            order.eta = max(order.eta, int(payload["scheduled_step"]))

    def _process_orders(self) -> None:
        processed = 0
        capacity = 2  # simple lab capacity per step
        while processed < capacity and len(self.queue):
            order = self.queue.next_ready()
            if not order:
                break
            status = self.transport_status.get(order.order_id, {"confirmed": True})
            if order.eta > self.model.current_step or not status.get("confirmed"):
                # Not ready yet; push back and stop for now
                self.queue.submit(order)
                break
            result = {"value": "normal", "completed_step": self.model.current_step}
            self.send(
                f"Patient-{order.patient_id}",
                MessageType.LAB_RESULT,
                order_type=order.order_type,
                result=result,
            )
            self.send(
                "Doctor",
                MessageType.LAB_RESULT,
                patient_id=order.patient_id,
                order_type=order.order_type,
                result=result,
            )
            self.order_lookup.pop(order.order_id, None)
            self.transport_status.pop(order.order_id, None)
            processed += 1


class TransportAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Transport", model)
        self.pending_requests: List[Dict[str, object]] = []
        self.capacity_per_step = 2

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.TRANSPORT_REQUEST:
                self.pending_requests.append(message.payload)
        self._dispatch_requests()

    def _dispatch_requests(self) -> None:
        if not self.pending_requests:
            return
        self.pending_requests.sort(
            key=lambda payload: (-int(payload.get("priority", 0)), payload.get("patient_id", 0))
        )
        assignments = min(self.capacity_per_step, len(self.pending_requests))
        for _ in range(assignments):
            payload = self.pending_requests.pop(0)
            self.send(
                "Lab",
                MessageType.TRANSPORT_CONFIRM,
                order_id=payload["order_id"],
                patient_id=payload["patient_id"],
                scheduled_step=self.model.current_step + 1,
                confirmed=True,
            )

    @property
    def pending_count(self) -> int:
        return len(self.pending_requests)


class PharmacyAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Pharmacy", model)
        self.queue: List[Dict[str, object]] = []

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.PHARMACY_REQUEST:
                self._enqueue(message.payload)
        self._process_queue()

    def _enqueue(self, payload: Dict[str, object]) -> None:
        acuity = payload.get("acuity", "standard")
        prep_time = 1 if acuity in {"standard", "elective"} else 2
        self.queue.append(
            {
                "patient_id": payload["patient_id"],
                "bed_id": payload["bed_id"],
                "ready_step": self.model.current_step + prep_time,
            }
        )

    def _process_queue(self) -> None:
        remaining: List[Dict[str, object]] = []
        for task in self.queue:
            if task["ready_step"] <= self.model.current_step:
                self.send(
                    "Discharge",
                    MessageType.PHARMACY_READY,
                    patient_id=task["patient_id"],
                    bed_id=task["bed_id"],
                )
                self.send(
                    "Nurse",
                    MessageType.PHARMACY_READY,
                    patient_id=task["patient_id"],
                    bed_id=task["bed_id"],
                )
            else:
                remaining.append(task)
        self.queue = remaining

    @property
    def pending_count(self) -> int:
        return len(self.queue)


class DischargeAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Discharge", model)
        self.pending: Dict[int, Dict[str, str]] = {}

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.DISCHARGE_READY:
                self._start_discharge(message.payload)
            elif message.msg_type == MessageType.PHARMACY_READY:
                self._mark_pharmacy_ready(message.payload)
            elif message.msg_type == MessageType.STATE_UPDATE:
                pass

        self._complete_ready()

    def _start_discharge(self, payload: Dict[str, str]) -> None:
        patient_id = payload["patient_id"]
        self.pending[patient_id] = {
            "bed_id": payload["bed_id"],
            "ready_step": self.model.current_step + 1,
            "pharmacy_ready": False,
        }

    def _mark_pharmacy_ready(self, payload: Dict[str, object]) -> None:
        patient_id = payload["patient_id"]
        if patient_id in self.pending:
            self.pending[patient_id]["pharmacy_ready"] = True

    def _complete_ready(self) -> None:
        done = []
        for patient_id, meta in self.pending.items():
            if (
                meta["ready_step"] <= self.model.current_step
                and meta.get("pharmacy_ready", False)
            ):
                bed_id = meta["bed_id"]
                self.send(
                    f"Patient-{patient_id}",
                    MessageType.DISCHARGED,
                    patient_id=patient_id,
                    bed_id=bed_id,
                )
                self.send(
                    "Nurse",
                    MessageType.DISCHARGED,
                    patient_id=patient_id,
                    bed_id=bed_id,
                )
                self.send(
                    "Admission",
                    MessageType.BED_RELEASED,
                    bed_id=bed_id,
                )
                done.append(patient_id)
        for patient_id in done:
            self.pending.pop(patient_id, None)


class CleaningAgent(HospitalAgent):
    def __init__(self, model: "HospitalModel") -> None:
        super().__init__("Cleaning", model)
        self.queue: List[Dict[str, str]] = []

    def step(self) -> None:
        for message in self.inbox():
            if message.msg_type == MessageType.CLEANING_REQUEST:
                self.queue.append(message.payload)
        if not self.queue:
            return
        # prioritize immediate requests
        self.queue.sort(key=lambda item: 0 if item.get("priority") == "now" else 1)
        task = self.queue.pop(0)
        self.send(
            "Admission",
            MessageType.CLEANING_COMPLETE,
            bed_id=task["bed_id"],
        )
