"""Rocket dynamics for the retro lander game.

The game uses a deliberately compact 2D model: altitude is positive upward,
horizontal distance is positive to the right of the launchpad, and rocket angle
is positive clockwise. The model is tuned for arcade play, but every meaningful
constant comes from the JSON configuration.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, degrees, radians, sin
from random import Random
from typing import Literal


Result = Literal["flying", "success", "failure"]


@dataclass(frozen=True)
class RocketParameters:
    dry_mass_kg: float
    height_m: float
    diameter_m: float
    moment_of_inertia_kg_m2: float
    number_of_engines: int
    target_altitude_m: float
    fuel_mass_kg: float
    oxidizer_mass_kg: float
    tvc_max_deflection_deg: float
    tvc_max_rate_deg_s: float
    max_thrust_per_engine_n: float
    min_thrust_per_engine_n: float
    gravity_m_s2: float
    wind_max_m_s: float
    fuel_burn_time_min_thrust_s: float
    fuel_burn_time_max_thrust_s: float
    aero_side_area_m2: float
    aero_force_coeff: float
    air_density_kg_m3: float
    launchpad_half_width_m: float
    soft_landing_max_vertical_speed_m_s: float
    soft_landing_max_horizontal_speed_m_s: float
    soft_landing_max_tilt_deg: float
    out_of_bounds_altitude_m: float

    @classmethod
    def from_config(cls, config: dict[str, float]) -> "RocketParameters":
        return cls(**config)

    @property
    def max_gimbal_rad(self) -> float:
        return radians(self.tvc_max_deflection_deg)

    @property
    def max_gimbal_rate_rad_s(self) -> float:
        return radians(self.tvc_max_rate_deg_s)

    @property
    def oxidizer_to_fuel_ratio(self) -> float:
        return self.oxidizer_mass_kg / self.fuel_mass_kg


@dataclass(frozen=True)
class FlightControls:
    left: bool = False
    right: bool = False
    throttle_up: bool = False
    throttle_down: bool = False


@dataclass
class FlightState:
    x_m: float
    altitude_m: float
    velocity_x_m_s: float
    velocity_y_m_s: float
    angle_rad: float
    angular_velocity_rad_s: float
    gimbal_rad: float
    throttle: float
    fuel_mass_kg: float
    oxidizer_mass_kg: float
    wind_m_s: float
    engines_on: bool = False
    has_launched: bool = False
    reached_target: bool = False
    elapsed_s: float = 0.0
    ignition_elapsed_s: float = 0.0
    result: Result = "flying"
    result_reason: str = ""

    @property
    def tilt_deg(self) -> float:
        return degrees(self.angle_rad)

    @property
    def mass_kg(self) -> float:
        raise AttributeError("Use PhysicsModel.total_mass(state) for configured mass")


class PhysicsModel:
    """Mutable simulation wrapper around a ``FlightState``."""

    def __init__(self, params: RocketParameters, rng: Random | None = None) -> None:
        self.params = params
        self.rng = rng or Random()

    def create_round(self) -> FlightState:
        wind = self.rng.uniform(-self.params.wind_max_m_s, self.params.wind_max_m_s)
        return FlightState(
            x_m=0.0,
            altitude_m=0.0,
            velocity_x_m_s=0.0,
            velocity_y_m_s=0.0,
            angle_rad=0.0,
            angular_velocity_rad_s=0.0,
            gimbal_rad=0.0,
            throttle=1.0,
            fuel_mass_kg=self.params.fuel_mass_kg,
            oxidizer_mass_kg=self.params.oxidizer_mass_kg,
            wind_m_s=wind,
        )

    def total_mass(self, state: FlightState) -> float:
        return self.params.dry_mass_kg + state.fuel_mass_kg + state.oxidizer_mass_kg

    def thrust_per_engine(self, throttle: float) -> float:
        clamped = clamp(throttle, 0.0, 1.0)
        thrust_span = self.params.max_thrust_per_engine_n - self.params.min_thrust_per_engine_n
        return self.params.min_thrust_per_engine_n + thrust_span * clamped

    def fuel_flow_kg_s(self, throttle: float) -> float:
        min_flow = self.params.fuel_mass_kg / self.params.fuel_burn_time_min_thrust_s
        max_flow = self.params.fuel_mass_kg / self.params.fuel_burn_time_max_thrust_s
        return min_flow + (max_flow - min_flow) * clamp(throttle, 0.0, 1.0)

    def ignite_or_cutoff(self, state: FlightState) -> None:
        if state.result != "flying":
            return
        if state.engines_on:
            state.engines_on = False
            return
        if state.fuel_mass_kg > 0.0 and state.oxidizer_mass_kg > 0.0:
            state.engines_on = True
            state.has_launched = True
            state.throttle = 1.0

    def abort(self, state: FlightState) -> None:
        if state.result == "flying":
            state.engines_on = False
            state.result = "failure"
            state.result_reason = "Mission aborted"

    def step(self, state: FlightState, controls: FlightControls, dt_s: float) -> FlightState:
        if state.result != "flying":
            return state

        p = self.params
        dt_s = min(dt_s, 0.05)
        state.elapsed_s += dt_s
        if state.has_launched:
            state.ignition_elapsed_s += dt_s

        self._update_controls(state, controls, dt_s)

        fuel_flow = 0.0
        thrust_total = 0.0
        if state.engines_on and state.fuel_mass_kg > 0.0 and state.oxidizer_mass_kg > 0.0:
            fuel_flow = self.fuel_flow_kg_s(state.throttle)
            oxidizer_flow = fuel_flow * p.oxidizer_to_fuel_ratio
            max_dt_by_fuel = state.fuel_mass_kg / fuel_flow if fuel_flow > 0.0 else dt_s
            max_dt_by_ox = state.oxidizer_mass_kg / oxidizer_flow if oxidizer_flow > 0.0 else dt_s
            burn_dt = min(dt_s, max_dt_by_fuel, max_dt_by_ox)
            state.fuel_mass_kg = max(0.0, state.fuel_mass_kg - fuel_flow * burn_dt)
            state.oxidizer_mass_kg = max(0.0, state.oxidizer_mass_kg - oxidizer_flow * burn_dt)
            thrust_total = self.thrust_per_engine(state.throttle) * p.number_of_engines * (burn_dt / dt_s)

        if state.engines_on and state.has_launched and (state.fuel_mass_kg <= 0.0 or state.oxidizer_mass_kg <= 0.0):
            state.engines_on = False
            state.result = "failure"
            state.result_reason = "Propellant depleted"
            return state

        mass = self.total_mass(state)
        thrust_angle = state.angle_rad + state.gimbal_rad
        thrust_x = sin(thrust_angle) * thrust_total
        thrust_y = cos(thrust_angle) * thrust_total

        relative_wind_x = state.wind_m_s - state.velocity_x_m_s
        aero_x = 0.5 * p.air_density_kg_m3 * p.aero_force_coeff * p.aero_side_area_m2 * relative_wind_x * abs(relative_wind_x)

        acceleration_x = (thrust_x + aero_x) / mass
        acceleration_y = (thrust_y / mass) - p.gravity_m_s2
        state.velocity_x_m_s += acceleration_x * dt_s
        state.velocity_y_m_s += acceleration_y * dt_s
        state.x_m += state.velocity_x_m_s * dt_s
        state.altitude_m += state.velocity_y_m_s * dt_s

        engine_lever_m = p.height_m * 0.25
        aero_lever_m = p.height_m * 0.25
        tvc_torque = thrust_total * engine_lever_m * sin(state.gimbal_rad)
        wind_torque = aero_x * aero_lever_m
        angular_accel = (tvc_torque + wind_torque) / p.moment_of_inertia_kg_m2
        state.angular_velocity_rad_s += angular_accel * dt_s
        state.angle_rad += state.angular_velocity_rad_s * dt_s

        if state.altitude_m >= p.target_altitude_m:
            state.reached_target = True

        self._evaluate_terminal_conditions(state)
        return state

    def _update_controls(self, state: FlightState, controls: FlightControls, dt_s: float) -> None:
        p = self.params
        if controls.left and not controls.right:
            state.gimbal_rad = clamp(state.gimbal_rad - p.max_gimbal_rate_rad_s * dt_s, -p.max_gimbal_rad, p.max_gimbal_rad)
        elif controls.right and not controls.left:
            state.gimbal_rad = clamp(state.gimbal_rad + p.max_gimbal_rate_rad_s * dt_s, -p.max_gimbal_rad, p.max_gimbal_rad)

        throttle_rate = 0.65
        if controls.throttle_up and not controls.throttle_down:
            state.throttle = clamp(state.throttle + throttle_rate * dt_s, 0.0, 1.0)
        elif controls.throttle_down and not controls.throttle_up:
            state.throttle = clamp(state.throttle - throttle_rate * dt_s, 0.0, 1.0)

    def _evaluate_terminal_conditions(self, state: FlightState) -> None:
        p = self.params
        if not state.has_launched:
            state.altitude_m = max(0.0, state.altitude_m)
            state.velocity_y_m_s = max(0.0, state.velocity_y_m_s)
            return

        if state.altitude_m < p.out_of_bounds_altitude_m:
            state.result = "failure"
            state.result_reason = "Rocket fell below safe altitude"
            return

        if state.altitude_m > 0.0:
            return

        state.altitude_m = 0.0
        after_grace_period = state.ignition_elapsed_s >= 1.0
        if not after_grace_period:
            return

        on_pad = abs(state.x_m) <= p.launchpad_half_width_m
        slow_vertical = abs(state.velocity_y_m_s) <= p.soft_landing_max_vertical_speed_m_s
        slow_horizontal = abs(state.velocity_x_m_s) <= p.soft_landing_max_horizontal_speed_m_s
        upright = abs(degrees(state.angle_rad)) <= p.soft_landing_max_tilt_deg

        if state.reached_target and on_pad and slow_vertical and slow_horizontal and upright:
            state.result = "success"
            state.result_reason = "Mission success"
        elif not state.reached_target:
            state.result = "failure"
            state.result_reason = "Target altitude was not reached"
        elif not on_pad:
            state.result = "failure"
            state.result_reason = "Missed the launchpad"
        elif not upright:
            state.result = "failure"
            state.result_reason = "Rocket tipped over"
        else:
            state.result = "failure"
            state.result_reason = "Touchdown was too hard"


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))
