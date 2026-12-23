from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt


EARTH_RADIUS_METERS = 6_371_000.0


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two latitude/longitude pairs."""
    values = (lat1, lon1, lat2, lon2)
    if not all(-90 <= v <= 90 for v in (lat1, lat2)) or not all(-180 <= v <= 180 for v in (lon1, lon2)):
        raise ValueError("Coordinates are outside valid ranges")
    p1, p2 = radians(lat1), radians(lat2)
    dp, dl = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_METERS * asin(sqrt(min(1.0, a)))


@dataclass
class GeofenceTracker:
    debounce_count: int = 2
    state: str = "unknown"
    candidate: str | None = None
    candidate_count: int = 0

    def observe(self, distance_meters: float, radius_meters: float, hysteresis_meters: float = 15) -> str | None:
        """Return entered/exited only after stable samples beyond a hysteresis band."""
        if distance_meters < 0 or radius_meters <= 0 or hysteresis_meters < 0:
            raise ValueError("Invalid geofence distances")
        if self.state in {"inside", "unknown"}:
            proposed = "outside" if distance_meters > radius_meters + hysteresis_meters else "inside"
        else:
            proposed = "inside" if distance_meters < max(0, radius_meters - hysteresis_meters) else "outside"
        if proposed == self.state:
            self.candidate, self.candidate_count = None, 0
            return None
        if proposed != self.candidate:
            self.candidate, self.candidate_count = proposed, 1
        else:
            self.candidate_count += 1
        if self.candidate_count < max(1, self.debounce_count):
            return None
        previous, self.state = self.state, proposed
        self.candidate, self.candidate_count = None, 0
        if previous == "unknown":
            return None
        return "entered" if proposed == "inside" else "exited"
