"""Tests for route planning in route.py; no Home Assistant needed."""

import importlib.util
from pathlib import Path
import sys
import unittest

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "sphero_r2d2_ble"
_spec = importlib.util.spec_from_file_location("_r2d2_route", COMPONENT / "route.py")
route = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = route
_spec.loader.exec_module(route)


class RouteTests(unittest.TestCase):
    def test_headings_follow_sphero_convention(self):
        origin = (0, 0)
        self.assertEqual(route.heading_between(origin, (0, 10)), 0)  # forward
        self.assertEqual(route.heading_between(origin, (10, 0)), 90)  # right
        self.assertEqual(route.heading_between(origin, (0, -10)), 180)  # back
        self.assertEqual(route.heading_between(origin, (-10, 0)), 270)  # left
        self.assertEqual(route.heading_between(origin, (10, 10)), 45)

    def test_heading_change_wraps(self):
        self.assertEqual(route.heading_change(350, 10), 20)
        self.assertEqual(route.heading_change(10, 350), 20)
        self.assertEqual(route.heading_change(0, 180), 180)

    def test_square_route(self):
        steps = route.plan_route(
            [(0, 0), (0, 50), (50, 50), (50, 0), (0, 0)], speed=255, full_speed_cm_s=100,
        )
        self.assertEqual([s.heading for s in steps], [0, 90, 180, 270])
        self.assertEqual([s.turn_first for s in steps], [False, True, True, True])
        for step in steps:
            self.assertAlmostEqual(step.duration, 0.5)
            self.assertEqual(step.speed, 255)

    def test_duration_scales_with_speed(self):
        (step,) = route.plan_route([(0, 0), (0, 100)], speed=51, full_speed_cm_s=100)
        self.assertAlmostEqual(step.duration, 5.0)  # 20 cm/s

    def test_collinear_points_merge_and_tiny_legs_drop(self):
        steps = route.plan_route(
            [(0, 0), (0, 10), (0, 10.2), (0.1, 20), (0, 30)], speed=255, full_speed_cm_s=100,
        )
        self.assertEqual(len(steps), 1)
        self.assertAlmostEqual(steps[0].distance_cm, 30, delta=0.1)

    def test_small_heading_changes_do_not_stop_to_turn(self):
        steps = route.plan_route([(0, 0), (0, 50), (5, 100)], speed=100, full_speed_cm_s=100)
        self.assertEqual(len(steps), 2)
        self.assertFalse(steps[1].turn_first)

    def test_first_leg_turns_when_not_straight_ahead(self):
        (step,) = route.plan_route([(0, 0), (-30, 0)], speed=100, full_speed_cm_s=100)
        self.assertEqual(step.heading, 270)
        self.assertTrue(step.turn_first)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            route.plan_route([(0, 0), (0, 10)], speed=0, full_speed_cm_s=100)
        with self.assertRaises(ValueError):
            route.plan_route([(0, 0), (0, 10)], speed=10, full_speed_cm_s=0)
        self.assertEqual(route.plan_route([(0, 0), (0, 0.5)], speed=10, full_speed_cm_s=100), [])

    def test_route_duration_includes_turns(self):
        steps = route.plan_route([(0, 0), (0, 50), (50, 50)], speed=255, full_speed_cm_s=100)
        self.assertAlmostEqual(route.route_duration(steps, turn_delay=0.8), 1.8)


if __name__ == "__main__":
    unittest.main()
