from __future__ import annotations

import math
import unittest
from random import Random

from retro_rocket_lander.config import load_config
from retro_rocket_lander.physics import FlightControls, RocketParameters, PhysicsModel


class PhysicsModelTest(unittest.TestCase):
    def setUp(self) -> None:
        config = load_config()
        self.params = RocketParameters.from_config(config["rocket"])
        self.model = PhysicsModel(self.params, rng=Random(1))

    def test_full_throttle_can_lift_initial_vehicle(self) -> None:
        state = self.model.create_round()
        total_thrust = self.model.thrust_per_engine(1.0) * self.params.number_of_engines
        initial_weight = self.model.total_mass(state) * self.params.gravity_m_s2
        self.assertGreater(total_thrust, initial_weight)

    def test_fuel_flow_matches_configured_burn_times(self) -> None:
        self.assertAlmostEqual(
            self.model.fuel_flow_kg_s(0.0),
            self.params.fuel_mass_kg / self.params.fuel_burn_time_min_thrust_s,
        )
        self.assertAlmostEqual(
            self.model.fuel_flow_kg_s(1.0),
            self.params.fuel_mass_kg / self.params.fuel_burn_time_max_thrust_s,
        )

    def test_gimbal_respects_tvc_limits(self) -> None:
        state = self.model.create_round()
        for _ in range(300):
            self.model.step(state, FlightControls(right=True), 1 / 60)
        self.assertLessEqual(state.gimbal_rad, self.params.max_gimbal_rad)
        self.assertTrue(math.isclose(state.gimbal_rad, self.params.max_gimbal_rad))

    def test_soft_pad_landing_after_target_is_success(self) -> None:
        state = self.model.create_round()
        state.has_launched = True
        state.reached_target = True
        state.ignition_elapsed_s = 12.0
        state.altitude_m = 0.0
        state.velocity_y_m_s = -1.0
        state.velocity_x_m_s = 0.2
        self.model._evaluate_terminal_conditions(state)
        self.assertEqual(state.result, "success")

    def test_tilted_touchdown_fails(self) -> None:
        state = self.model.create_round()
        state.has_launched = True
        state.reached_target = True
        state.ignition_elapsed_s = 12.0
        state.altitude_m = 0.0
        state.velocity_y_m_s = -1.0
        state.angle_rad = math.radians(12)
        self.model._evaluate_terminal_conditions(state)
        self.assertEqual(state.result, "failure")
        self.assertEqual(state.result_reason, "Rocket tipped over")


if __name__ == "__main__":
    unittest.main()
