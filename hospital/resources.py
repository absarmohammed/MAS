"""Resource helpers shared across hospital agents."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Optional


@dataclass(slots=True)
class Bed:
    bed_id: str
    ward: str
    is_clean: bool = True
    occupied_by: Optional[int] = None

    def assign(self, patient_id: int) -> None:
        self.occupied_by = patient_id

    def release(self) -> None:
        self.occupied_by = None

    def mark_dirty(self) -> None:
        self.is_clean = False

    def mark_clean(self) -> None:
        self.is_clean = True


class BedManager:
    """Tracks beds, cleanliness, and occupancy."""

    def __init__(self, beds: Iterable[Bed]):
        self._beds: Dict[str, Bed] = {bed.bed_id: bed for bed in beds}

    def find_available(self, ward: Optional[str] = None) -> Optional[Bed]:
        for bed in self._beds.values():
            if not bed.is_clean or bed.occupied_by is not None:
                continue
            if ward and bed.ward != ward:
                continue
            return bed
        return None

    def assign(self, bed_id: str, patient_id: int) -> Optional[Bed]:
        bed = self._beds.get(bed_id)
        if bed and bed.is_clean and bed.occupied_by is None:
            bed.assign(patient_id)
            return bed
        return None

    def release(self, bed_id: str) -> Optional[Bed]:
        bed = self._beds.get(bed_id)
        if bed:
            bed.release()
            bed.mark_dirty()
        return bed

    def mark_clean(self, bed_id: str) -> Optional[Bed]:
        bed = self._beds.get(bed_id)
        if bed:
            bed.mark_clean()
        return bed

    def status_summary(self) -> Dict[str, Dict[str, int]]:
        summary: Dict[str, Dict[str, int]] = {}
        for bed in self._beds.values():
            ward_summary = summary.setdefault(bed.ward, {"available": 0, "occupied": 0, "dirty": 0})
            if bed.occupied_by:
                ward_summary["occupied"] += 1
            elif not bed.is_clean:
                ward_summary["dirty"] += 1
            else:
                ward_summary["available"] += 1
        return summary


@dataclass(slots=True)
class LabOrder:
    order_id: str
    patient_id: int
    order_type: str
    priority: int = 0
    eta: int = 0


class LabQueue:
    def __init__(self) -> None:
        self._queue: list[LabOrder] = []

    def submit(self, order: LabOrder) -> None:
        self._queue.append(order)
        self._queue.sort(key=lambda o: (-o.priority, o.eta))

    def next_ready(self) -> Optional[LabOrder]:
        if not self._queue:
            return None
        return self._queue.pop(0)

    def __len__(self) -> int:  # pragma: no cover - trivial
        return len(self._queue)
