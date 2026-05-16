# AGENTS.md

## Cursor Cloud specific instructions

### Project overview

Retro Rocket Lander is a standalone 2D arcade game built with Python and Pygame. No external services, databases, or APIs are required.

All project code lives on the `cursor/retro-rocket-arcade-6f31` branch (the `main` branch contains only a bare README).

### Running tests

```bash
python3 -m unittest discover -s tests -v
```

Tests are headless and do not require a display server.

### Running the game

```bash
DISPLAY=:1 python3 -m retro_rocket_lander
```

The VM has Xvfb on `:1`. The game window renders at 960x540. ALSA audio errors in the console are expected (no sound card); the game handles missing audio gracefully.

### Controls

- **Enter** — Select / confirm
- **Escape** — Back / quit
- **Arrow keys** — Gimbal (left/right) and throttle (up/down)
- **Space** — Fire (ignite/cutoff engines)
- **A** — Abort mission

### Configuration

Rocket physics, display, and input mappings are in `config/game_config.json`. The game writes back to this file when settings are changed.
