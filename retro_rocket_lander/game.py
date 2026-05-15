"""Pygame implementation for Retro Rocket Lander."""

from __future__ import annotations

import math
import sys
from array import array
from pathlib import Path
from random import Random
from typing import Any

import pygame

from .config import DEFAULT_CONFIG_PATH, load_config, save_config
from .physics import FlightControls, FlightState, PhysicsModel, RocketParameters, clamp


ACTIONS = ["Select", "ESC", "Up", "Down", "Left", "Right", "Fire", "Abort"]
MENU_OPTIONS = ["Start Game", "Settings", "Quit"]
PALETTE = {
    "cream": (242, 222, 157),
    "orange": (234, 111, 38),
    "red": (198, 42, 42),
    "deep_red": (92, 28, 42),
    "purple": (49, 33, 73),
    "dark": (18, 18, 32),
    "black": (4, 5, 10),
    "green": (78, 205, 83),
    "grey": (124, 128, 138),
    "white": (245, 245, 225),
    "cyan": (95, 205, 228),
}


class InputManager:
    """Maps keyboard and USB arcade/joystick events onto game actions."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.keyboard_down: set[int] = set()
        self.joy_buttons: set[tuple[int, int]] = set()
        self.joy_hats: dict[tuple[int, int], tuple[int, int]] = {}
        self.joy_axes: dict[tuple[int, int], float] = {}
        self.previous: dict[str, bool] = {action: False for action in ACTIONS}
        self.current: dict[str, bool] = {action: False for action in ACTIONS}
        pygame.joystick.init()
        self.joysticks = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
        for joystick in self.joysticks:
            joystick.init()

    def update(self, events: list[pygame.event.Event]) -> None:
        self.previous = self.current.copy()
        for event in events:
            if event.type == pygame.KEYDOWN:
                self.keyboard_down.add(event.key)
            elif event.type == pygame.KEYUP:
                self.keyboard_down.discard(event.key)
            elif event.type == pygame.JOYBUTTONDOWN:
                self.joy_buttons.add((event.instance_id, event.button))
            elif event.type == pygame.JOYBUTTONUP:
                self.joy_buttons.discard((event.instance_id, event.button))
            elif event.type == pygame.JOYHATMOTION:
                self.joy_hats[(event.instance_id, event.hat)] = tuple(event.value)
            elif event.type == pygame.JOYAXISMOTION:
                self.joy_axes[(event.instance_id, event.axis)] = event.value
        self.current = {action: self._is_action_down(action) for action in ACTIONS}

    def down(self, action: str) -> bool:
        return self.current.get(action, False)

    def pressed(self, action: str) -> bool:
        return self.current.get(action, False) and not self.previous.get(action, False)

    def capture_binding(self, events: list[pygame.event.Event]) -> tuple[str, dict[str, Any]] | None:
        for event in events:
            if event.type == pygame.KEYDOWN:
                return "keyboard", {"key": pygame.key.name(event.key)}
            if event.type == pygame.JOYBUTTONDOWN:
                return "joystick", {"type": "button", "id": event.button}
            if event.type == pygame.JOYHATMOTION and tuple(event.value) != (0, 0):
                return "joystick", {"type": "hat", "id": event.hat, "value": list(event.value)}
            if event.type == pygame.JOYAXISMOTION and abs(event.value) >= 0.65:
                return "joystick", {"type": "axis", "id": event.axis, "direction": 1 if event.value > 0 else -1}
        return None

    def assign(self, action: str, binding_type: str, binding: dict[str, Any]) -> None:
        if binding_type == "keyboard":
            self.config.setdefault("input", {}).setdefault("keyboard", {})[action] = binding["key"]
            return
        self.config.setdefault("input", {}).setdefault("joystick", {})[action] = binding

    def binding_label(self, action: str) -> str:
        keyboard = self.config.get("input", {}).get("keyboard", {}).get(action, "-")
        joystick = self.config.get("input", {}).get("joystick", {}).get(action)
        joy_label = "-"
        if joystick:
            if joystick.get("type") == "button":
                joy_label = f"button {joystick.get('id')}"
            elif joystick.get("type") == "hat":
                joy_label = f"hat {joystick.get('id')} {tuple(joystick.get('value', [0, 0]))}"
            elif joystick.get("type") == "axis":
                sign = "+" if joystick.get("direction", 1) > 0 else "-"
                joy_label = f"axis {joystick.get('id')} {sign}"
        return f"key: {keyboard} | usb: {joy_label}"

    def _is_action_down(self, action: str) -> bool:
        keyboard_name = self.config.get("input", {}).get("keyboard", {}).get(action)
        if keyboard_name:
            try:
                if pygame.key.key_code(keyboard_name) in self.keyboard_down:
                    return True
            except ValueError:
                pass

        binding = self.config.get("input", {}).get("joystick", {}).get(action)
        if not binding:
            return False
        binding_type = binding.get("type")
        if binding_type == "button":
            return any(button_id == binding.get("id") for _, button_id in self.joy_buttons)
        if binding_type == "hat":
            expected = tuple(binding.get("value", [0, 0]))
            return any(value == expected for (instance_id, hat_id), value in self.joy_hats.items() if hat_id == binding.get("id"))
        if binding_type == "axis":
            axis_id = binding.get("id")
            direction = binding.get("direction", 1)
            for (_, current_axis_id), value in self.joy_axes.items():
                if current_axis_id == axis_id and value * direction >= 0.65:
                    return True
        return False


class AudioBank:
    def __init__(self) -> None:
        self.enabled = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        try:
            pygame.mixer.pre_init(22050, -16, 1, 512)
            pygame.mixer.init()
            self.enabled = True
        except pygame.error:
            self.enabled = False
        if self.enabled:
            self.sounds = {
                "theme": make_melody([(196, 0.16), (247, 0.16), (294, 0.16), (392, 0.32), (370, 0.16), (294, 0.16), (247, 0.16), (196, 0.32)]),
                "menu": make_tone(660, 0.045, "square", 0.35),
                "ignite": make_sweep(90, 320, 0.45, 0.75),
                "target": make_melody([(523, 0.08), (659, 0.08), (784, 0.16)], 0.55),
                "success": make_melody([(392, 0.12), (523, 0.12), (659, 0.12), (784, 0.25)], 0.65),
                "failure": make_melody([(220, 0.15), (175, 0.18), (131, 0.28)], 0.65),
                "explosion": make_noise(0.75, 0.9),
                "touchdown": make_tone(120, 0.16, "square", 0.5),
            }

    def play(self, name: str, loops: int = 0) -> None:
        if self.enabled and name in self.sounds:
            self.sounds[name].play(loops=loops)

    def stop(self, name: str) -> None:
        if self.enabled and name in self.sounds:
            self.sounds[name].stop()


def make_tone(freq: float, duration_s: float, wave: str = "square", volume: float = 0.5) -> pygame.mixer.Sound:
    sample_rate = 22050
    samples = array("h")
    for i in range(int(sample_rate * duration_s)):
        phase = (i * freq / sample_rate) % 1.0
        if wave == "saw":
            value = 2.0 * phase - 1.0
        else:
            value = 1.0 if phase < 0.5 else -1.0
        envelope = min(1.0, i / 250) * max(0.0, 1.0 - i / (sample_rate * duration_s))
        samples.append(int(value * 32767 * volume * envelope))
    return pygame.mixer.Sound(buffer=samples.tobytes())


def make_melody(notes: list[tuple[float, float]], volume: float = 0.45) -> pygame.mixer.Sound:
    sample_rate = 22050
    samples = array("h")
    for freq, duration in notes:
        count = int(sample_rate * duration)
        for i in range(count):
            phase = (i * freq / sample_rate) % 1.0
            overtone = (1.0 if phase < 0.48 else -1.0) + 0.35 * (1.0 if (i * freq * 2 / sample_rate) % 1.0 < 0.5 else -1.0)
            envelope = min(1.0, i / 150) * max(0.0, 1.0 - i / count)
            samples.append(int(overtone * 16000 * volume * envelope))
    return pygame.mixer.Sound(buffer=samples.tobytes())


def make_sweep(start_freq: float, end_freq: float, duration_s: float, volume: float) -> pygame.mixer.Sound:
    sample_rate = 22050
    samples = array("h")
    for i in range(int(sample_rate * duration_s)):
        t = i / (sample_rate * duration_s)
        freq = start_freq + (end_freq - start_freq) * t
        phase = (i * freq / sample_rate) % 1.0
        value = 1.0 if phase < 0.5 else -1.0
        samples.append(int(value * 32767 * volume * (1.0 - t * 0.35)))
    return pygame.mixer.Sound(buffer=samples.tobytes())


def make_noise(duration_s: float, volume: float) -> pygame.mixer.Sound:
    sample_rate = 22050
    rng = Random(7)
    samples = array("h")
    for i in range(int(sample_rate * duration_s)):
        t = i / (sample_rate * duration_s)
        value = rng.uniform(-1.0, 1.0) * (1.0 - t)
        samples.append(int(value * 32767 * volume))
    return pygame.mixer.Sound(buffer=samples.tobytes())


class RetroRocketGame:
    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
        self.config_path = config_path
        self.config = load_config(config_path)
        display = self.config["display"]
        flags = pygame.FULLSCREEN if display.get("fullscreen") else 0
        self.screen = pygame.display.set_mode((display["width"], display["height"]), flags)
        pygame.display.set_caption("Retro Rocket Lander")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 28)
        self.small_font = pygame.font.Font(None, 22)
        self.big_font = pygame.font.Font(None, 56)
        self.pixel_font = pygame.font.Font(None, 36)
        self.input = InputManager(self.config)
        self.audio = AudioBank()
        self.params = RocketParameters.from_config(self.config["rocket"])
        self.physics = PhysicsModel(self.params)
        self.state_name = "loading"
        self.loading_time = 0.0
        self.menu_index = 0
        self.settings_index = 0
        self.waiting_for_binding: str | None = None
        self.flight: FlightState | None = None
        self.round_done_timer = 0.0
        self.target_sound_played = False
        self.terminal_sound_played = False
        self.rng = Random()

    def run(self) -> None:
        running = True
        self.audio.play("theme", loops=-1)
        while running:
            dt = self.clock.tick(self.config["display"]["fps"]) / 1000.0
            events = pygame.event.get()
            for event in events:
                if event.type == pygame.QUIT:
                    running = False
            self.input.update(events)

            if self.state_name == "loading":
                running = self.update_loading(dt)
            elif self.state_name == "menu":
                running = self.update_menu()
            elif self.state_name == "settings":
                self.update_settings(events)
            elif self.state_name == "game":
                self.update_game(dt)

            pygame.display.flip()
        save_config(self.config, self.config_path)
        pygame.quit()

    def update_loading(self, dt: float) -> bool:
        self.loading_time += dt
        progress = min(1.0, self.loading_time / 3.5)
        self.draw_loading(progress)
        if progress >= 1.0 or self.input.pressed("Select"):
            self.state_name = "menu"
        return True

    def update_menu(self) -> bool:
        if self.input.pressed("Up"):
            self.menu_index = (self.menu_index - 1) % len(MENU_OPTIONS)
            self.audio.play("menu")
        if self.input.pressed("Down"):
            self.menu_index = (self.menu_index + 1) % len(MENU_OPTIONS)
            self.audio.play("menu")
        if self.input.pressed("Select") or self.input.pressed("Fire"):
            choice = MENU_OPTIONS[self.menu_index]
            self.audio.play("menu")
            if choice == "Start Game":
                self.start_round()
                self.state_name = "game"
            elif choice == "Settings":
                self.state_name = "settings"
            elif choice == "Quit":
                return False
        if self.input.pressed("ESC"):
            return False
        self.draw_menu()
        return True

    def update_settings(self, events: list[pygame.event.Event]) -> None:
        if self.waiting_for_binding:
            captured = self.input.capture_binding(events)
            if captured:
                binding_type, binding = captured
                self.input.assign(self.waiting_for_binding, binding_type, binding)
                save_config(self.config, self.config_path)
                self.waiting_for_binding = None
                self.audio.play("menu")
            self.draw_settings()
            return

        if self.input.pressed("ESC"):
            save_config(self.config, self.config_path)
            self.state_name = "menu"
        elif self.input.pressed("Up"):
            self.settings_index = (self.settings_index - 1) % len(ACTIONS)
            self.audio.play("menu")
        elif self.input.pressed("Down"):
            self.settings_index = (self.settings_index + 1) % len(ACTIONS)
            self.audio.play("menu")
        elif self.input.pressed("Select") or self.input.pressed("Fire"):
            self.waiting_for_binding = ACTIONS[self.settings_index]
            self.audio.play("menu")
        self.draw_settings()

    def start_round(self) -> None:
        self.physics = PhysicsModel(self.params)
        self.flight = self.physics.create_round()
        self.round_done_timer = 0.0
        self.target_sound_played = False
        self.terminal_sound_played = False

    def update_game(self, dt: float) -> None:
        if self.flight is None:
            self.start_round()
        assert self.flight is not None

        if self.input.pressed("ESC"):
            self.state_name = "menu"
            return
        if self.input.pressed("Abort"):
            self.physics.abort(self.flight)
        if self.flight.result == "flying":
            if self.input.pressed("Fire"):
                self.physics.ignite_or_cutoff(self.flight)
                self.audio.play("ignite")
            controls = FlightControls(
                left=self.input.down("Left"),
                right=self.input.down("Right"),
                throttle_up=self.input.down("Up"),
                throttle_down=self.input.down("Down"),
            )
            was_target = self.flight.reached_target
            self.physics.step(self.flight, controls, dt)
            if self.flight.reached_target and not was_target:
                self.audio.play("target")
            if self.flight.result != "flying" and not self.terminal_sound_played:
                self.play_terminal_sound(self.flight)
                self.terminal_sound_played = True
        else:
            self.round_done_timer += dt
            if self.round_done_timer >= 3.0:
                self.start_round()
        self.draw_game()

    def play_terminal_sound(self, state: FlightState) -> None:
        if state.result == "success":
            self.audio.play("touchdown")
            self.audio.play("success")
        else:
            if "Touchdown" in state.result_reason or "Rocket tipped" in state.result_reason or "Propellant" in state.result_reason:
                self.audio.play("explosion")
            self.audio.play("failure")

    def draw_loading(self, progress: float) -> None:
        self.screen.fill(PALETTE["black"])
        canvas = pygame.Surface((320, 180))
        canvas.fill((20, 15, 35))
        draw_epic_loading_art(canvas, self.loading_time)
        scaled = pygame.transform.scale(canvas, (self.screen.get_width(), int(self.screen.get_height() * 0.72)))
        self.screen.blit(scaled, (0, 0))
        title = self.big_font.render("DESERT ROCKET RUN", False, PALETTE["cream"])
        self.screen.blit(title, title.get_rect(center=(self.screen.get_width() // 2, 405)))
        bar_rect = pygame.Rect(180, 455, self.screen.get_width() - 360, 28)
        pygame.draw.rect(self.screen, PALETTE["dark"], bar_rect)
        pygame.draw.rect(self.screen, PALETTE["cream"], bar_rect, 3)
        fill = bar_rect.copy()
        fill.width = int(bar_rect.width * progress)
        pygame.draw.rect(self.screen, PALETTE["orange"], fill.inflate(-6, -6))
        text = self.small_font.render("LOADING 8-BIT PROPULSION SYSTEMS...", False, PALETTE["cyan"])
        self.screen.blit(text, text.get_rect(center=(self.screen.get_width() // 2, 508)))

    def draw_menu(self) -> None:
        draw_sunset_background(self.screen, 0.0, 0.0, 0.0, 0.0, self.config["display"].get("sidebar_width_fraction", 0.15))
        title_shadow = self.big_font.render("RETRO ROCKET LANDER", False, PALETTE["deep_red"])
        title = self.big_font.render("RETRO ROCKET LANDER", False, PALETTE["cream"])
        self.screen.blit(title_shadow, (self.screen.get_width() // 2 - title.get_width() // 2 + 4, 78))
        self.screen.blit(title, (self.screen.get_width() // 2 - title.get_width() // 2, 74))
        panel = pygame.Rect(315, 175, 330, 205)
        pygame.draw.rect(self.screen, (23, 18, 38), panel)
        pygame.draw.rect(self.screen, PALETTE["orange"], panel, 4)
        for index, option in enumerate(MENU_OPTIONS):
            selected = index == self.menu_index
            color = PALETTE["green"] if selected else PALETTE["cream"]
            prefix = "> " if selected else "  "
            text = self.pixel_font.render(prefix + option, False, color)
            self.screen.blit(text, (panel.x + 42, panel.y + 42 + index * 52))
        hint = self.small_font.render("UP/DOWN to choose, SELECT/ENTER to confirm", False, PALETTE["white"])
        self.screen.blit(hint, hint.get_rect(center=(self.screen.get_width() // 2, 438)))

    def draw_settings(self) -> None:
        self.screen.fill((14, 12, 27))
        title = self.big_font.render("CONTROL SETTINGS", False, PALETTE["cream"])
        self.screen.blit(title, (42, 28))
        subtitle = "Choose an action, press SELECT, then press the desired USB button, joystick direction, or key."
        self.screen.blit(self.small_font.render(subtitle, False, PALETTE["cyan"]), (44, 88))
        if self.waiting_for_binding:
            wait = self.font.render(f"Waiting for new binding for {self.waiting_for_binding}...", False, PALETTE["green"])
            self.screen.blit(wait, (44, 118))
        for index, action in enumerate(ACTIONS):
            y = 158 + index * 40
            selected = index == self.settings_index and not self.waiting_for_binding
            pygame.draw.rect(self.screen, (36, 30, 58) if selected else (22, 19, 38), pygame.Rect(44, y - 5, 870, 32))
            color = PALETTE["green"] if selected else PALETTE["cream"]
            self.screen.blit(self.font.render(action, False, color), (62, y))
            self.screen.blit(self.small_font.render(self.input.binding_label(action), False, PALETTE["white"]), (240, y + 4))
        footer = self.small_font.render("ESC returns to menu and saves mappings. Rocket constants live in config/game_config.json.", False, PALETTE["grey"])
        self.screen.blit(footer, (44, self.screen.get_height() - 38))

    def draw_game(self) -> None:
        assert self.flight is not None
        width, height = self.screen.get_size()
        sidebar_width = int(width * self.config["display"].get("sidebar_width_fraction", 0.15))
        play_width = width - sidebar_width
        camera_altitude = max(0.0, self.flight.altitude_m - 45.0)
        camera_x = self.flight.x_m
        scale = 3.6
        ground_y = int(height - 72 + camera_altitude * scale)
        rocket_x = play_width // 2
        rocket_y = int(ground_y - self.flight.altitude_m * scale)

        draw_sunset_background(self.screen.subsurface((0, 0, play_width, height)), camera_x, camera_altitude, self.flight.wind_m_s, self.flight.elapsed_s, 0.0)
        self.draw_world_layers(play_width, height, camera_x, camera_altitude, scale, ground_y)
        target_y = int(ground_y - self.params.target_altitude_m * scale)
        draw_target_line(self.screen, play_width, target_y, self.flight.reached_target)
        draw_launchpad(self.screen, play_width // 2 - int(camera_x * scale), ground_y, self.flight.elapsed_s, self.flight.wind_m_s)
        draw_rocket(self.screen, rocket_x, rocket_y, self.flight, scale)
        if self.flight.result != "flying":
            self.draw_result_overlay(play_width, height)
        self.draw_sidebar(pygame.Rect(play_width, 0, sidebar_width, height), self.flight)

    def draw_world_layers(self, play_width: int, height: int, camera_x: float, camera_altitude: float, scale: float, ground_y: int) -> None:
        horizon = int(height * 0.68 + camera_altitude * 0.25)
        draw_mountains(self.screen, play_width, horizon - 95, camera_x * 0.12, (67, 54, 87), 55)
        draw_mountains(self.screen, play_width, horizon - 42, camera_x * 0.28, (119, 72, 71), 42)
        draw_mountains(self.screen, play_width, horizon + 7, camera_x * 0.52, (171, 100, 61), 30)
        pygame.draw.rect(self.screen, (168, 103, 49), pygame.Rect(0, ground_y, play_width, height - ground_y))
        for i in range(-8, 18):
            x = int((i * 87 - camera_x * scale * 0.95) % (play_width + 160) - 80)
            y = ground_y + 22 + (i % 4) * 9
            pygame.draw.line(self.screen, (203, 137, 69), (x, y), (x + 52, y - 5), 3)
        for i in range(-5, 10):
            x = int((i * 155 - camera_x * scale) % (play_width + 240) - 120)
            draw_cactus(self.screen, x, ground_y - 34 + (i % 3) * 6)

    def draw_result_overlay(self, play_width: int, height: int) -> None:
        assert self.flight is not None
        overlay = pygame.Surface((play_width, height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 115))
        self.screen.blit(overlay, (0, 0))
        color = PALETTE["green"] if self.flight.result == "success" else PALETTE["red"]
        heading = "MISSION SUCCESS" if self.flight.result == "success" else "MISSION FAILURE"
        text = self.big_font.render(heading, False, color)
        reason = self.font.render(self.flight.result_reason, False, PALETTE["cream"])
        retry = self.small_font.render("Next round starts automatically. ESC returns to menu.", False, PALETTE["white"])
        self.screen.blit(text, text.get_rect(center=(play_width // 2, height // 2 - 38)))
        self.screen.blit(reason, reason.get_rect(center=(play_width // 2, height // 2 + 18)))
        self.screen.blit(retry, retry.get_rect(center=(play_width // 2, height // 2 + 58)))
        if self.flight.result == "failure":
            draw_explosion(self.screen, play_width // 2, height // 2 - 120, self.flight.elapsed_s)

    def draw_sidebar(self, rect: pygame.Rect, state: FlightState) -> None:
        pygame.draw.rect(self.screen, (15, 14, 26), rect)
        pygame.draw.line(self.screen, PALETTE["orange"], rect.topleft, rect.bottomleft, 3)
        x = rect.x + 12
        y = 16
        lines = [
            ("TIME", f"{state.ignition_elapsed_s:5.1f}s"),
            ("ALT", f"{state.altitude_m:6.1f}m"),
            ("FUEL", f"{state.fuel_mass_kg:6.1f}kg"),
            ("OX", f"{state.oxidizer_mass_kg:6.1f}kg"),
            ("WIND", f"{state.wind_m_s:+5.1f}m/s"),
            ("DIST", f"{state.x_m:+6.1f}m"),
            ("VEL", f"{math.hypot(state.velocity_x_m_s, state.velocity_y_m_s):5.1f}m/s"),
            ("TILT", f"{state.tilt_deg:+5.1f}deg"),
            ("THR", f"{int(state.throttle * 100):3d}%"),
        ]
        for label, value in lines:
            self.screen.blit(self.small_font.render(label, False, PALETTE["grey"]), (x, y))
            self.screen.blit(self.small_font.render(value, False, PALETTE["cream"]), (x, y + 18))
            y += 42
        draw_cross_section(self.screen, pygame.Rect(rect.x + 20, rect.bottom - 170, rect.width - 40, 145), state, self.params)


def draw_epic_loading_art(surface: pygame.Surface, tick: float) -> None:
    w, h = surface.get_size()
    pygame.draw.rect(surface, (35, 19, 52), (0, 0, w, h))
    pygame.draw.circle(surface, (229, 94, 39), (260, 42), 29)
    pygame.draw.rect(surface, (70, 48, 67), (0, 122, w, 58))
    draw_mountains(surface, w, 119, tick * 10, (107, 63, 78), 20)
    pygame.draw.polygon(surface, (48, 54, 66), [(72, 112), (183, 84), (266, 116), (250, 136), (82, 136)])
    pygame.draw.polygon(surface, (28, 30, 42), [(89, 94), (176, 73), (223, 92), (182, 106), (103, 115)])
    pygame.draw.rect(surface, (21, 21, 29), (73, 111, 180, 23))
    pygame.draw.circle(surface, (8, 8, 12), (112, 137), 17)
    pygame.draw.circle(surface, (8, 8, 12), (220, 137), 17)
    pygame.draw.circle(surface, (155, 155, 145), (112, 137), 7)
    pygame.draw.circle(surface, (155, 155, 145), (220, 137), 7)
    pygame.draw.polygon(surface, (63, 95, 121), [(117, 88), (168, 80), (178, 105), (108, 109)])
    pygame.draw.circle(surface, (238, 191, 127), (145, 93), 8)
    pygame.draw.rect(surface, (240, 240, 225), (137, 100, 18, 20))
    pygame.draw.line(surface, (238, 191, 127), (154, 107), (176, 99), 4)
    pygame.draw.arc(surface, (56, 20, 18), (140, 91, 12, 9), 0.2, 2.8, 2)
    pygame.draw.rect(surface, (33, 28, 38), (251, 121, 40, 8))
    pygame.draw.rect(surface, (57, 57, 69), (290, 115, 21, 17))
    pygame.draw.polygon(surface, (198, 42, 42), [(235, 111), (291, 108), (306, 113), (291, 119)])
    pygame.draw.rect(surface, (217, 218, 205), (244, 107, 45, 11))
    pygame.draw.polygon(surface, (248, 211, 94), [(306, 113), (320, 108), (320, 118)])
    pygame.draw.line(surface, (242, 222, 157), (0, 157), (320, 149), 1)


def draw_sunset_background(surface: pygame.Surface, camera_x: float, camera_altitude: float, wind: float, elapsed: float, sidebar_fraction: float) -> None:
    width, height = surface.get_size()
    for y in range(height):
        t = y / max(1, height - 1)
        color = (
            int(34 + 112 * t),
            int(28 + 57 * t),
            int(65 + 9 * t),
        )
        pygame.draw.line(surface, color, (0, y), (width, y))
    pygame.draw.circle(surface, (236, 127, 49), (int(width * 0.78), int(height * 0.23 + camera_altitude * 0.06)), 42)
    for i in range(4):
        x = int((90 + i * 210 + elapsed * wind * 2.2 - camera_x * 0.08) % (width + 190) - 95)
        y = int(66 + i * 25 + math.sin(elapsed * 0.4 + i) * 5)
        draw_cloud(surface, x, y, (236, 175, 129))


def draw_cloud(surface: pygame.Surface, x: int, y: int, color: tuple[int, int, int]) -> None:
    pygame.draw.rect(surface, color, (x, y + 8, 62, 10))
    pygame.draw.rect(surface, color, (x + 14, y, 22, 22))
    pygame.draw.rect(surface, color, (x + 36, y + 4, 20, 16))


def draw_mountains(surface: pygame.Surface, width: int, base_y: int, offset: float, color: tuple[int, int, int], height: int) -> None:
    points = []
    step = 88
    for i in range(-2, width // step + 4):
        x = int(i * step - offset % step)
        peak = base_y - height - (i % 3) * 13
        points.extend([(x, base_y), (x + step // 2, peak), (x + step, base_y)])
    pygame.draw.polygon(surface, color, points + [(width + 100, surface.get_height()), (-100, surface.get_height())])


def draw_target_line(surface: pygame.Surface, play_width: int, y: int, reached: bool) -> None:
    if y < -40 or y > surface.get_height() + 40:
        return
    color = PALETTE["green"] if reached else PALETTE["grey"]
    for x in range(0, play_width, 32):
        pygame.draw.line(surface, color, (x, y), (x + 18, y), 2)
    text = pygame.font.Font(None, 22).render("TARGET 100m", False, color)
    surface.blit(text, (play_width - 126, y - 24))


def draw_launchpad(surface: pygame.Surface, x: int, ground_y: int, elapsed: float, wind: float) -> None:
    pygame.draw.rect(surface, (105, 100, 91), (x - 48, ground_y - 8, 96, 12))
    pygame.draw.rect(surface, (66, 62, 62), (x - 58, ground_y + 4, 116, 8))
    light_color = PALETTE["red"] if int(elapsed * 5) % 2 == 0 else PALETTE["deep_red"]
    pygame.draw.circle(surface, light_color, (x + 68, ground_y - 18), 6)
    pygame.draw.line(surface, (60, 52, 43), (x - 74, ground_y), (x - 74, ground_y - 44), 3)
    flag_tip_x = x - 74 + int(clamp(wind, -20, 20) * 1.5)
    pygame.draw.polygon(surface, (232, 232, 232), [(x - 72, ground_y - 42), (flag_tip_x - 38, ground_y - 33), (x - 72, ground_y - 24)])
    pygame.draw.line(surface, (63, 116, 190), (x - 72, ground_y - 34), (flag_tip_x - 28, ground_y - 30), 3)
    pygame.draw.line(surface, (63, 116, 190), (x - 72, ground_y - 29), (flag_tip_x - 29, ground_y - 29), 3)


def draw_cactus(surface: pygame.Surface, x: int, y: int) -> None:
    color = (64, 117, 65)
    pygame.draw.rect(surface, color, (x, y, 8, 34))
    pygame.draw.rect(surface, color, (x - 10, y + 12, 8, 6))
    pygame.draw.rect(surface, color, (x - 12, y + 5, 5, 13))
    pygame.draw.rect(surface, color, (x + 8, y + 18, 9, 6))
    pygame.draw.rect(surface, color, (x + 14, y + 10, 5, 14))


def draw_rocket(surface: pygame.Surface, x: int, y: int, state: FlightState, scale: float) -> None:
    rocket_height = int(5.0 * scale * 5)
    rocket_width = max(20, int(0.7 * scale * 8))
    canvas = pygame.Surface((90, 130), pygame.SRCALPHA)
    body = pygame.Rect(36, 20, 18, 76)
    pygame.draw.polygon(canvas, (224, 224, 214), [(36, 20), (45, 4), (54, 20)])
    pygame.draw.rect(canvas, (224, 224, 214), body)
    pygame.draw.rect(canvas, (190, 45, 44), (36, 46, 18, 11))
    pygame.draw.circle(canvas, (70, 170, 205), (45, 34), 5)
    pygame.draw.line(canvas, (178, 178, 168), (39, 96), (23, 118), 4)
    pygame.draw.line(canvas, (178, 178, 168), (51, 96), (67, 118), 4)
    pygame.draw.line(canvas, (178, 178, 168), (45, 96), (45, 121), 4)
    pygame.draw.line(canvas, (45, 45, 55), (41, 96), (41 + int(math.sin(state.gimbal_rad) * 14), 111), 3)
    pygame.draw.line(canvas, (45, 45, 55), (49, 96), (49 + int(math.sin(state.gimbal_rad) * 14), 111), 3)
    if state.engines_on:
        plume = int(14 + state.throttle * 28)
        offset = int(math.sin(state.gimbal_rad) * 18)
        pygame.draw.polygon(canvas, (255, 236, 90), [(38, 105), (52, 105), (45 + offset, 105 + plume)])
        pygame.draw.polygon(canvas, (241, 94, 43), [(40, 105), (50, 105), (45 + offset, 100 + plume)])
    rotated = pygame.transform.rotate(canvas, -math.degrees(state.angle_rad))
    rect = rotated.get_rect(center=(x, y))
    surface.blit(rotated, rect)


def draw_explosion(surface: pygame.Surface, x: int, y: int, elapsed: float) -> None:
    radius = 32 + int((math.sin(elapsed * 18) + 1) * 8)
    for color, factor in [((255, 235, 118), 1.0), ((232, 91, 41), 0.75), ((118, 39, 50), 0.45)]:
        pygame.draw.circle(surface, color, (x, y), int(radius * factor))
    for i in range(12):
        angle = i * math.tau / 12 + elapsed
        pygame.draw.line(surface, (255, 220, 90), (x, y), (x + int(math.cos(angle) * radius * 1.6), y + int(math.sin(angle) * radius * 1.6)), 3)


def draw_cross_section(surface: pygame.Surface, rect: pygame.Rect, state: FlightState, params: RocketParameters) -> None:
    pygame.draw.rect(surface, (28, 25, 42), rect)
    pygame.draw.rect(surface, PALETTE["grey"], rect, 2)
    body = pygame.Rect(rect.centerx - 22, rect.y + 8, 44, rect.height - 34)
    pygame.draw.rect(surface, (216, 216, 204), body, 2)
    fuel_fraction = state.fuel_mass_kg / params.fuel_mass_kg
    fuel_rect = pygame.Rect(body.x + 5, body.y + 54, 12, 42)
    pygame.draw.rect(surface, (55, 60, 80), fuel_rect, 1)
    fill = fuel_rect.copy()
    fill.height = int(fuel_rect.height * fuel_fraction)
    fill.y = fuel_rect.bottom - fill.height
    pygame.draw.rect(surface, (231, 166, 49), fill)
    ox_fraction = state.oxidizer_mass_kg / params.oxidizer_mass_kg
    for i in range(3):
        tank = pygame.Rect(body.x + 22, body.y + 12 + i * 28, 14, 22)
        pygame.draw.rect(surface, (55, 60, 80), tank, 1)
        tank_fill = tank.copy()
        tank_fill.height = int(tank.height * ox_fraction)
        tank_fill.y = tank.bottom - tank_fill.height
        pygame.draw.rect(surface, (91, 197, 229), tank_fill)
    surface.blit(pygame.font.Font(None, 18).render("F", False, PALETTE["cream"]), (fuel_rect.x, fuel_rect.bottom + 2))
    surface.blit(pygame.font.Font(None, 18).render("OX", False, PALETTE["cream"]), (body.x + 20, body.bottom + 2))
    for engine_x in (body.centerx - 9, body.centerx + 9):
        end_x = engine_x + int(math.sin(state.gimbal_rad) * 18)
        pygame.draw.line(surface, PALETTE["orange"], (engine_x, body.bottom + 3), (end_x, body.bottom + 24), 3)


def main() -> None:
    pygame.init()
    try:
        RetroRocketGame().run()
    except KeyboardInterrupt:
        pygame.quit()
        sys.exit(130)


if __name__ == "__main__":
    main()
