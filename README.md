# clienter-tas

A global command-line tool for recording, editing, executing, and managing
Tool-Assisted Speedrun (TAS) inputs — frame by frame.

Think of it as `git` for TAS inputs — install once, use everywhere.

---

## Quick Examples

```bash
C:\Users\you> cTas record -d keyboard "0:ENTER" "10:DOWN,ENTER" "30:A,RIGHT"

D:\projects> cTas exec output.tas 5 hold -d vgamepad

E:\> cTas stats output.tas --heatmap

E:\> cTas push output.tas tas
```

---

# Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Command Reference](#command-reference)
  - [General](#general)
  - [Record](#record)
  - [Edit](#edit)
  - [Exec](#exec)
  - [Timeline](#timeline)
  - [Stats](#stats)
  - [Backends](#backends)
  - [RecMouse](#recmouse)
  - [Macros](#macros)
  - [Delete](#delete)
  - [Convert](#convert)
  - [Storage](#storage)
  - [Push / Pull / Commit / Rollback](#push--pull--commit--rollback)
- [Multi-Device Backends](#multi-device-backends)
- [Interactive Mode](#interactive-mode)
- [The .tas File Format](#the-tas-file-format)
- [Macros System](#macros-system)
- [Controller Button Reference](#controller-button-reference)
- [Storage System](#storage-system)
- [Execution Modes](#execution-modes)
- [Deterministic Timing](#deterministic-timing)
- [Keyboard Button Reference](#keyboard-button-reference)
- [Directory Structure](#directory-structure)
- [Troubleshooting](#troubleshooting)
- [Upgrading](#upgrading)
- [Uninstallation](#uninstallation)
- [Project Structure](#project-structure)
- [License](#license)

---

# Features

- Global CLI — works from any directory, like `git`, `winget`, or `npm`
- Frame-by-frame recording — type any key name per frame and save to `.tas`
- No aliases — what you type is exactly what gets saved and executed
- Auto-executable `.tas` files — generated `.tas` files are standalone Python scripts
- Multi-device backends:
  - Keyboard
  - Xbox controller (XInput)
  - Virtual gamepad (ViGEm)
  - SDL controllers
  - Mixed keyboard/gamepad mode
- Two execution modes:
  - `tap`
  - `hold`
- Deterministic timing with `--sync`
- Replay analytics with:
  - heatmaps
  - combos
  - hold duration
  - input density
- Visual timeline renderer
- Mouse recording with `MOUSEMOVE(x,y)`
- Macro system with `#import` and `@macro`
- Centralized storage system
- Push / Pull / Commit / Rollback workflow
- `.tas ↔ .txt` conversion
- Interactive editing system
- Automatic dependency installation

---

# Requirements

- Python 3.8+
- Windows, macOS, or Linux
- Internet connection on first `.tas` execution (for dependency installation)

---

## Runtime Dependencies

| Package | Purpose | When Needed |
|---|---|---|
| `pynput` | Keyboard input simulation & recording | Always |
| `pyautogui` | Mouse movement & clicks | Mouse features |
| `vgamepad` | Virtual Xbox 360 / DualShock 4 | `vgamepad` / `vigem` |
| `ViGEmBus` | Virtual controller driver (Windows) | `vgamepad` / `vigem` |
| `pygame` | SDL controller support | `sdl` backend |

The CLI itself uses only the Python standard library.

---

# Installation

## Via pip (recommended)

```bash
git clone https://github.com/yourname/clienter-tas.git

cd clienter-tas

pip install -e .

cTas --version
```

---

## Optional: Virtual Gamepad Backends

```bash
pip install vgamepad
pip install pygame
```

ViGEmBus (Windows):

- Download from:
  https://github.com/ViGEm/ViGEmBus/releases

---

# First-Time Setup

On first execution, cTas automatically creates:

```text
~/.clienter-tas/
├── tas/
├── exe/
├── sh/
└── macros/
```

No manual setup is required.

---

# Quick Start

```bash
# Show help
cTas help

# List input backends
cTas backends

# Interactive recording
cTas record

# Inline recording
cTas record "0:ENTER" "10:DOWN,ENTER"

# Controller recording
cTas record -d xinput -o xbox_run.tas

# Execute TAS
cTas exec output.tas 3

# Execute with virtual controller
cTas exec output.tas 5 hold -d vgamepad

# Deterministic timing
cTas exec output.tas 3 --sync

# Replay analytics
cTas stats output.tas --heatmap

# Timeline renderer
cTas timeline output.tas -g

# Mouse recorder
cTas recmouse

# Convert
cTas convert output.tas report.txt

# Storage
cTas storage

# Push to storage
cTas push output.tas tas
```

---

# Command Reference

# General

| Command | Description |
|---|---|
| `cTas help` | Show help |
| `cTas help COMMAND` | Show command help |
| `cTas --version` | Show version |
| `cTas storage` | Show storage contents |
| `cTas backends` | List available backends |

---

# Record

```bash
cTas record [-d DEVICE] [options] [frames...]
```

Records frame-by-frame inputs and saves them as `.tas`.

---

## Options

| Flag | Description | Default |
|---|---|---|
| `-d, --device` | Input device | `keyboard` |
| `-m, --mode` | Input mode | `keyboard` |
| `-s, --save` | Save mode | `executable` |
| `-o, --output` | Output filename | `output.tas` |

---

## Examples

```bash
cTas record "0:ENTER" "10:DOWN,ENTER"

cTas record "0:MOUSEMOVE(500,300),MOUSE1"

cTas record "0:A,B" "10:LSTICK(0.5,0.0),LT(0.8)"
```

---

# Edit

```bash
cTas edit FILE [FROM] [TO] [options]
```

Edit an existing `.tas` interactively.

---

# Exec

```bash
cTas exec FILE [TIMER] [MODE] [-d DEVICE] [--sync]
```

Execute a `.tas` file with countdown timer.

---

## Examples

```bash
cTas exec output.tas

cTas exec output.tas 5 hold

cTas exec output.tas 3 -d vgamepad

cTas exec output.tas 3 --sync
```

---

# Timeline

```bash
cTas timeline FILE [--from N] [--to N] [-g] [-c]
```

Visual color-coded timeline renderer.

---

# Stats

```bash
cTas stats FILE [--heatmap]
```

Replay analytics and statistics.

---

## Includes

- Overview
- Input metrics
- Button frequency
- Hold duration
- Combos
- Heatmaps
- Mouse movement analysis

---

# Backends

```bash
cTas backends
```

Lists all input backends with availability status.

---

# RecMouse

```bash
cTas recmouse
```

Live mouse position recorder.

---

## Hotkeys

| Key | Action |
|---|---|
| `Ctrl + Alt + C` | Capture mouse position |
| `Esc` | Finish recording |

---

# Macros

```bash
cTas macros

cTas macro create NAME [frames...]

cTas macro record NAME
```

Reusable frame sequences.

---

# Delete

```bash
cTas delete FILE [MODE]
```

---

# Convert

```bash
cTas convert INPUT OUTPUT [MODE]
```

Converts between `.tas` and `.txt`.

---

# Storage

```bash
cTas storage
```

Displays all files inside:

```text
~/.clienter-tas/
```

---

# Push / Pull / Commit / Rollback

```bash
cTas push FILE FOLDER

cTas pull FILE FOLDER

cTas commit FILE FOLDER

cTas rollback FILE FOLDER
```

---

# Multi-Device Backends

```text
InputBackend (ABC)
├── KeyboardBackend
├── XInputBackend
├── VGamepadBackend
├── SDLBackend
├── ViGEmBackend
└── MistoBackend
```

---

## Backend Matrix

| Backend | Record | Execute | Platform |
|---|---|---|---|
| keyboard | Yes | Yes | All |
| xinput | Yes | No | Windows |
| vgamepad | No | Yes | Windows |
| sdl | Yes | No | All |
| vigem | No | Yes | Windows |
| misto | No | Yes | All |

---

# Interactive Mode

---

## Navigation

| Command | Description |
|---|---|
| `goto N` | Jump to frame |
| `skip [N]` | Skip frames |

---

## Editing

| Command | Description |
|---|---|
| `del [N]` | Delete frame |
| `copy [N]` | Copy frame |
| `paste` | Paste frame |
| `undo` | Undo last change |

---

## Recording

| Command | Description |
|---|---|
| `pass` | Keep existing frame |
| `pos` | Capture mouse position |
| `pos click` | Position + click |

---

# The `.tas` File Format

## Simple `.tas`

```text
#clienter-tas v4.6
#input:keyboard
#created:2025-05-27T14:30:00

0:ENTER
10:DOWN,ENTER
120:MOUSEMOVE(500,300),MOUSE1
```

---

## With Macros

```text
#import movement.tas

0:ENTER
10:@movement
```

---

## Frame Format

```text
FRAME_NUMBER:BUTTON1,BUTTON2,...
```

---

# Macros System

Macros are reusable frame sequences stored in:

```text
~/.clienter-tas/macros/
```

---

# Controller Button Reference

## Digital Buttons

| Button | Description |
|---|---|
| `A` | A / Cross |
| `B` | B / Circle |
| `X` | X / Square |
| `Y` | Y / Triangle |

---

## Analog Inputs

| Input | Format |
|---|---|
| Left Stick | `LSTICK(x,y)` |
| Right Stick | `RSTICK(x,y)` |
| Left Trigger | `LT(v)` |
| Right Trigger | `RT(v)` |

---

# Storage System

```text
~/.clienter-tas/
├── tas/
├── exe/
├── sh/
└── macros/
```

---

# Execution Modes

## tap mode

Presses and releases keys every frame.

Best for:
- text automation
- browsers
- menus

```bash
cTas exec output.tas 3 tap
```

---

## hold mode

Keeps keys pressed across frames.

Best for:
- games
- emulator TAS
- continuous movement

```bash
cTas exec output.tas 3 hold
```

---

# Deterministic Timing

The `--sync` flag enables deterministic frame execution using:

- `time.perf_counter()`
- hybrid spin-wait
- drift correction

---

## Example

```bash
cTas exec output.tas 3 --sync
```

---

# Keyboard Button Reference

## Movement

| Button | Key |
|---|---|
| `UP` | Arrow Up |
| `DOWN` | Arrow Down |
| `LEFT` | Arrow Left |
| `RIGHT` | Arrow Right |

---

## Mouse

| Button | Action |
|---|---|
| `MOUSE1` | Left click |
| `MOUSE2` | Right click |
| `MOUSEMOVE(x,y)` | Move mouse |

---

# Directory Structure

```text
clienter-tas/
├── ctas.py
├── setup.py
├── README.md
├── LICENSE
└── .gitignore
```

---

# Troubleshooting

## cTas is not recognized

```bash
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

Add the displayed directory to your PATH.

---

## pynput fails to install

```bash
pip install pynput
```

Linux users may also need:

```bash
sudo apt install python3-xlib
```

---

## Virtual gamepad not working

- Install ViGEmBus
- Run `cTas backends`
- Restart the system if needed

---

# Upgrading

```bash
cd clienter-tas

git pull

pip install -e . --force-reinstall --no-deps
```

---

# Uninstallation

```bash
pip uninstall clienter-tas
```

Optional cleanup:

```bash
rm -rf ~/.clienter-tas
```

---

# Project Structure

| Section | Responsibility |
|---|---|
| `TasData` | Load/save `.tas` data |
| `InputBackend` | Backend abstraction |
| `KeyboardBackend` | Keyboard + mouse |
| `XInputBackend` | Xbox controller |
| `VGamepadBackend` | Virtual Xbox |
| `SDLBackend` | SDL controllers |
| `ViGEmBackend` | Virtual DualShock 4 |
| `MistoBackend` | Mixed execution |

---

# License

This project is licensed under the MIT License.

See `LICENSE` for details.