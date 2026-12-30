# Experiments

Autonomous prototyping workspace. Ideas go in, working prototypes come out.

## Active Projects

| Project | Status | Description |
|---------|--------|-------------|
| `multi-workout-tracker/` | Feature-Rich | Expo app for running multiple workouts simultaneously — 65+ exercise library, editable custom templates, personal records, exercise history bar charts, suggested weight pre-fill, configurable rest timers, workout frequency heatmap calendar with streak tracking, JSON export |
| `ttrpg-dice/` | Feature-Rich | TTRPG dice roller with notation parsing, exploding dice, saved macros, modifier stepper, animated results, roll history, tap-to-reroll individual dice, probability distribution panel, GM mode |
| `dungeon-gen/` | Feature-Rich | Procedural dungeon generator — BSP rooms + cellular automata caves, room roles (boss, library, throne, armory, shrine, etc.), multi-floor dungeons, named monster population (stat blocks, dispositions, factions, boss encounters, NPCs), pixel art sprite PNG renderer, ASCII/PNG/JSON/Godot/SVG output |
| `dungeon-viewer/` | MVP Complete | Interactive browser viewer for dungeon-gen JSON — pan/zoom canvas, color-coded tiles, room roles, click-to-inspect encounter blocks, faction colors, single self-contained HTML file |
| `chargen/` | Feature-Rich | TTRPG character generator CLI — 9 races with subraces, 12 classes with full level 1-20 progression and spellcasting, 8 backgrounds, 4 stat methods, fantasy name gen, formatted character sheets, party generation |
| `chargen-app/` | Feature-Rich | Expo React Native app port of the chargen CLI — multi-step creation wizard, full character sheet, quick-random button, party generator, persistent roster, search/filter/sort, JSON + text export, **Dungeon NPCs screen** (load dungeon-gen JSON → auto-generate characters for every named monster + NPC) |
| `sprite-gen/` | Full-Featured | Procedural pixel art generator — 8 archetypes, 12 creature types, 8 item types, 5 terrain types, 29 palettes, boss-size 32x32 sprites, encounter sheet mode (dungeon JSON -> sprite sheet), ASCII preview, Godot tileset export |

## Idea Backlog

| Idea | Category | Notes |
|------|----------|-------|
| Game Dev Tools | Tooling | Anything that simplifies game development — asset pipelines, level editors, procedural generation, playtesting |
| Godot Tooling | Tooling | Godot plugins, editor tools, debug utilities, scene management (GDScript) |
| Blender Tooling | Tooling | Blender add-ons, asset pipeline scripts, procedural generation, automation (Python) |
| TTRPG Tools | App/Tooling | More tabletop RPG utilities — encounter generators, campaign managers, map tools |

## Tech Stack

| Layer | Stack |
|-------|-------|
| Web & Mobile Apps | Expo React Native + TypeScript |
| Backend APIs | Node.js + TypeScript or Python |
| Infrastructure | Terraform + AWS |
| Scripting & Tooling | Python |
| Godot | GDScript |
| Blender | Python (add-ons & scripts) |

## Workspace Conventions

- Each project is a self-contained directory under `experiments/`.
- Every project has a `README.md` (what it is, how to run it) and a `STATUS.md` (current state, what's next).
- This file is kept up to date as projects are added, completed, or abandoned.
- See `AGENTS.md` for AI agent behavior guidelines.
