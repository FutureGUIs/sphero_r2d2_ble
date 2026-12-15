"""Turn a drawn route into timed drive steps.

Coordinates are in centimetres on a top-down plan: +x is to the droid's right
and +y is *away* from the droid (forward) at the start of the route, so the
droid's starting direction is heading 0. Headings follow the Sphero
convention: 0 is forward, 90 is right, 180 is back, 270 is left.

The planner is open loop: each leg's duration is distance / speed, where speed
in cm/s is estimated linearly from the 0-255 speed value and a calibration of
how fast the droid goes at full speed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math

MAX_SPEED_VALUE = 255
MIN_LEG_CM = 1.0
# Points closer together than this are treated as hand-drawing wobble.
MIN_POINT_SPACING_CM = 4.0
# Bends at least this sharp stop and turn in place; gentler ones are taken
# while moving, so curves drive as smooth arcs.
TURN_IN_PLACE_DEGREES = 60
# The first leg starts from a standstill, so it turns in place at a lower angle.
START_TURN_DEGREES = 20


@dataclass(frozen=True, slots=True)
class DriveStep:
    """Drive at ``speed`` toward ``heading`` for ``duration`` seconds.

    ``turn_first`` means the heading changed enough that the droid should
    turn in place before moving off.
    """

    heading: int
    speed: int
    duration: float
    distance_cm: float
    turn_first: bool


def heading_between(start: Sequence[float], end: Sequence[float]) -> int:
    """Heading in whole degrees from ``start`` to ``end`` (0 = +y, 90 = +x)."""
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    return round(math.degrees(math.atan2(dx, dy))) % 360


def heading_change(a: int, b: int) -> int:
    """Smallest absolute angle between two headings."""
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def cm_per_second(speed: int, full_speed_cm_s: float) -> float:
    """Estimated ground speed for a 0-255 speed value."""
    return full_speed_cm_s * speed / MAX_SPEED_VALUE


def plan_route(
    points: Sequence[Sequence[float]],
    *,
    speed: int,
    full_speed_cm_s: float,
    turn_threshold: int = TURN_IN_PLACE_DEGREES,
) -> list[DriveStep]:
    """Plan drive steps that follow ``points`` in order.

    Points closer than 4 cm to the previous kept point are skipped (the final
    point is kept if it is at least 1 cm away), consecutive legs with nearly
    the same heading are merged, and only bends of ``turn_threshold`` degrees
    or more stop to turn in place (20 degrees for the first leg, which starts
    from a standstill).
    """
    if not 1 <= speed <= MAX_SPEED_VALUE:
        raise ValueError("speed must be between 1 and 255")
    if full_speed_cm_s <= 0:
        raise ValueError("full_speed_cm_s must be positive")
    velocity = cm_per_second(speed, full_speed_cm_s)

    legs: list[tuple[int, float]] = []
    if not points:
        return []
    start = points[0]
    last_index = len(points) - 1
    for index, end in enumerate(points[1:], start=1):
        distance = math.dist(start[:2], end[:2])
        minimum = MIN_LEG_CM if index == last_index else MIN_POINT_SPACING_CM
        if distance < minimum:
            continue  # Too short; measure the next leg from ``start``.
        heading = heading_between(start, end)
        start = end
        if legs and heading_change(legs[-1][0], heading) < 3:
            prev_heading, prev_distance = legs[-1]
            legs[-1] = (prev_heading, prev_distance + distance)
        else:
            legs.append((heading, distance))

    steps: list[DriveStep] = []
    current_heading = 0
    for index, (heading, distance) in enumerate(legs):
        # From a standstill even a moderate angle is worth turning for first.
        threshold = START_TURN_DEGREES if index == 0 else turn_threshold
        turn_first = heading_change(current_heading, heading) >= threshold
        steps.append(
            DriveStep(
                heading=heading,
                speed=speed,
                duration=distance / velocity,
                distance_cm=distance,
                turn_first=turn_first,
            )
        )
        current_heading = heading
    return steps


def route_duration(steps: Sequence[DriveStep], turn_delay: float) -> float:
    """Total seconds the route will take, including turns."""
    return sum(step.duration + (turn_delay if step.turn_first else 0) for step in steps)
