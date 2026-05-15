# Retro Rocket Lander

A 90s-inspired 2D arcade rocket launch-and-land game built with Python and
Pygame. It is designed to run during development on Windows/Linux/macOS and on a
Raspberry Pi 3 B+ connected to USB arcade buttons or a USB keyboard.

## Current features

- Loading screen with procedural pixel art: trophy truck, grinning rocket
  scientist, trailer-mounted rocket, loading bar, and chiptune rock theme.
- Main menu with **Start Game**, **Settings**, and **Quit**.
- Settings screen for assigning each action to a keyboard key or USB
  joystick/arcade input:
  - Select
  - ESC
  - Up
  - Down
  - Left
  - Right
  - Fire
  - Abort
- 2D rocket launch/landing game with:
  - configurable rocket mass, thrust, propellant, target altitude, TVC, gravity,
    and wind parameters
  - two gimbaled engines
  - fuel and oxidizer depletion
  - random wind per round
  - parallax Israeli-desert-inspired sunset background
  - flag and clouds reacting to wind
  - target altitude marker that turns green when reached
  - live telemetry sidebar and propellant/engine cross-section
  - success/failure conditions for target altitude, pad landing, touchdown speed,
    horizontal speed, and tilt
  - synthesized ignition, menu, target, touchdown, success, failure, and
    explosion sounds

## Requirements

- Python 3.10+
- Pygame

Install dependencies:

```bash
python3 -m pip install -r requirements.txt
```

On Windows, use the Python launcher if `python3` is not available:

```powershell
py -m pip install -r requirements.txt
```

## Run on a development PC

```bash
python3 -m retro_rocket_lander
```

On Windows:

```powershell
py -m retro_rocket_lander
```

Default keyboard controls:

| Action | Key |
| --- | --- |
| Select | Enter |
| ESC | Escape |
| Up / Down | Arrow Up / Arrow Down |
| Left / Right | Arrow Left / Arrow Right |
| Fire | Space |
| Abort | A |

## Raspberry Pi 3 B+ notes

1. Install Raspberry Pi OS with desktop or another SDL/Pygame-capable image.
2. Install Python and Pygame dependencies:

   ```bash
   sudo apt update
   sudo apt install -y python3 python3-pip python3-pygame
   ```

   If you prefer a virtual environment, install dependencies with:

   ```bash
   python3 -m pip install -r requirements.txt
   ```

3. Connect the USB arcade controller/buttons before launching the game.
4. Start the game:

   ```bash
   python3 -m retro_rocket_lander
   ```

5. Open **Settings** from the main menu and assign each physical button or
   joystick direction to the desired action.

Most USB arcade encoders appear either as keyboards or joysticks. The settings
screen supports both modes.

## Tuning the rocket and display

Offline gameplay parameters live in:

```text
config/game_config.json
```

This file includes:

- display resolution/fullscreen/FPS
- default keyboard and joystick mappings
- rocket dry mass, fuel mass, oxidizer mass, dimensions, inertia, thrust limits,
  TVC limits, target altitude, gravity, wind max value, propellant burn times,
  aerodynamic coefficients, launchpad size, and landing thresholds

After changing constants, restart the game.

## Gameplay

1. Choose **Start Game**.
2. Press **Fire** to ignite or cut off the engines. The first ignition starts at
   full throttle.
3. Hold **Up/Down** to increase or reduce thrust.
4. Hold **Left/Right** to gimbal both engines.
5. Reach the 100 m target altitude.
6. Return to the launchpad before propellant runs out.
7. Land slowly, near upright, and on the pad for mission success.
8. After each success or failure, the next round starts automatically. Press
   **ESC** to return to the menu.

## Run tests

The physics tests do not need a display:

```bash
python3 -m unittest discover -s tests
```

On Windows:

```powershell
py -m unittest discover -s tests
```
