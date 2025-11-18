"""Message definitions for the hospital multi-agent system."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict


class MessageType(str, Enum):
    """Enumerates the message types exchanged among agents."""

    PATIENT_ARRIVAL = "patient_arrival"
    BED_REQUEST = "bed_request"
    BED_ASSIGNED = "bed_assigned"
    BED_RELEASED = "bed_released"
    LAB_ORDER = "lab_order"
    LAB_RESULT = "lab_result"
    TRANSPORT_REQUEST = "transport_request"
    TRANSPORT_CONFIRM = "transport_confirm"
    CLEANING_REQUEST = "cleaning_request"
    CLEANING_COMPLETE = "cleaning_complete"
    DISCHARGE_READY = "discharge_ready"
    DISCHARGED = "discharged"
    PHARMACY_REQUEST = "pharmacy_request"
    PHARMACY_READY = "pharmacy_ready"
    STATE_UPDATE = "state_update"


@dataclass(slots=True)
class Message:
    """Simple message envelope used on the shared bus."""

    sender: str
    recipient: str
    msg_type: MessageType
    payload: Dict[str, Any] = field(default_factory=dict)
    priority: int = 0

    def copy_for(self, recipient: str, **updates: Any) -> "Message":
        """Create a shallow copy with a different recipient or payload."""
        payload = dict(self.payload)
        payload.update(updates)
        return Message(
            sender=self.sender,
            recipient=recipient,
            msg_type=self.msg_type,
            payload=payload,
            priority=self.priority,
        )
