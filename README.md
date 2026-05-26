# clienter-tas

A global command-line tool for recording, editing, executing, and managing
Tool-Assisted Speedrun (TAS) inputs — frame by frame.

Think of it as `git` for TAS inputs — install once, use everywhere.

```bash
C:\Users\you> cTas record "0:ENTER" "10:DOWN,ENTER" "30:A,RIGHT"
D:\projects> cTas exec output.tas 5 hold
E:\> cTas push output.tas tas
E:\> cTas storage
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
  - [Delete](#delete)
  - [Convert](#convert)
  - [Storage](#storage)
  - [Push / Pull / Commit / Rollback](#push--pull--commit--rollback)
- [Interactive Mode](#interactive-mode)
- [The `.tas` File Format](#the-tas-file-format)
- [Storage System](#storage-system)
- [Execution Modes](#execution-modes)
- [Button Reference](#button-reference)
- [Directory Structure](#directory-structure)
- [Troubleshooting](#troubleshooting)
- [Upgrading](#upgrading)
- [Uninstallation](#uninstallation)
- [Project Structure](#project-structure)
- [License](#license)

---

# Features

- **Global CLI** — works from any directory, like `git`, `winget`, or `npm`
- **Frame-by-frame recording** — type any key name per frame and save to `.tas`
- **No aliases** — what you type is exactly what gets saved and executed
- **Auto-executable `.tas` files** — generated `.tas` files are standalone Python scripts
- **Two execution modes** — `tap` and `hold`
- **Storage system** — centralized `~/.clienter-tas/` structure
- **Push / Pull / Commit / Rollback** — manage TAS files between storage and current directory
- **Bidirectional conversion** — `.tas ↔ .txt`
- **Interactive editing** — undo, copy/paste, goto, skip, rename, delete
- **Automatic `pynput` installation** — generated scripts install dependencies automatically

---

# Requirements

- Python 3.8+
- Windows, macOS, or Linux
- Internet connection on first `.tas` execution (to install `pynput`)

## Runtime Dependency

| Package | Purpose |
|----------|----------|
| `pynput` | Simulates keyboard and mouse input |

The CLI itself uses only the Python standard library.

---

# Installation

## Via pip (recommended)

```bash
# Clone the repository
git clone https://github.com/yourname/clienter-tas.git

cd clienter-tas

# Install globally
pip install -e .

# Verify installation
cTas --version
```

## Manual Installation

### Linux / macOS

```bash
cp ctas.py /usr/local/bin/ctas
```

### Windows (Administrator)

```bat
copy ctas.py C:\Windows\System32\ctas
```

---

# First-Time Setup

On first execution, cTas automatically creates:

```text
~/.clienter-tas/
├── tas/
├── exe/
└── sh/
```

No manual setup is required.

---

# Quick Start

```bash
# Show help
cTas help

# Interactive recording
cTas record

# Inline recording
cTas record "0:ENTER" "10:DOWN,ENTER" "30:A,RIGHT"

# Execute TAS
cTas exec output.tas 3

# Execute in hold mode
cTas exec output.tas 5 hold

# Convert TAS to TXT
cTas convert output.tas report.txt

# Convert TXT to TAS
cTas convert report.txt restored.tas

# Show storage
cTas storage

# Push file to storage
cTas push output.tas tas

# Pull file from storage
cTas pull output.tas tas
```

---

# Command Reference

# General

| Command | Description |
|----------|-------------|
| `cTas help` | Show help |
| `cTas help COMMAND` | Show detailed command help |
| `cTas --version` | Show version |
| `cTas storage` | Show storage contents |

---

# Record

```bash
cTas record [options] [frames...]
```

Records frame-by-frame inputs and saves them as `.tas`.

## Options

| Flag | Description | Default |
|------|-------------|----------|
| `-m`, `--mode` | Input mode (`keyboard`, `controller`, `misto`) | `keyboard` |
| `-s`, `--save` | Save mode (`executable`, `data`) | `executable` |
| `-o`, `--output` | Output filename | `output.tas` |

## Inline Examples

```bash
cTas record "0:ENTER" "10:DOWN,ENTER"
cTas record -o speedrun.tas "0:W" "1:W" "2:D"
```

## Interactive Example

```bash
cTas record
```

```text
Frame[0] = ENTER
  └─ ENTER

Frame[1] = DOWN,ENTER
  └─ DOWN,ENTER

Frame[2] = ?
```

---

# Edit

```bash
cTas edit FILE [FROM] [TO] [options]
```

Edit an existing `.tas` file interactively.

## Examples

```bash
cTas edit output.tas
cTas edit output.tas 10 50
cTas edit output.tas 0 -o new.tas
```

---

# Exec

```bash
cTas exec FILE [TIMER] [MODE]
```

Execute a `.tas` file.

## Arguments

| Argument | Description | Default |
|----------|-------------|----------|
| `FILE` | TAS file | required |
| `TIMER` | Countdown in seconds | `3` |
| `MODE` | `tap` or `hold` | `tap` |

## Examples

```bash
cTas exec output.tas
cTas exec output.tas 5
cTas exec output.tas 0 hold
```

---

# Delete

```bash
cTas delete FILE [MODE]
```

## Modes

| Mode | Deletes |
|------|----------|
| `tas` | Only `.tas` |
| `all` | `.tas`, `.bat`, and `.sh` |

## Examples

```bash
cTas delete output.tas
cTas delete output.tas all
```

---

# Convert

```bash
cTas convert INPUT OUTPUT [MODE]
```

## Modes

| Mode | Description |
|------|-------------|
| `auto` | Detect automatically |
| `tas2txt` | `.tas → .txt` |
| `txt2tas` | `.txt → .tas` |

## Examples

```bash
cTas convert output.tas report.txt
cTas convert notes.txt game.tas
```

---

# Storage

```bash
cTas storage
```

Displays all files inside:

```text
~/.clienter-tas/
```

Example:

```text
═══ Storage: C:\Users\you\.clienter-tas ═══

tas/
  output.tas
  speedrun.tas

exe/
  output.tas.bat

sh/
  output.tas.sh
```

---

# Push / Pull / Commit / Rollback

```bash
cTas push FILE FOLDER
cTas pull FILE FOLDER
cTas commit FILE FOLDER
cTas rollback FILE FOLDER
```

## Folder Types

- `tas`
- `exe`
- `sh`

## Examples

```bash
cTas push output.tas tas
cTas pull output.tas tas
cTas commit output.tas tas
cTas rollback output.tas tas
```

## Flow

```text
CWD ─── push ───→ storage
CWD ←── pull ─── storage

CWD ─── commit ─→ storage
CWD ←── rollback ─ storage
```

---

# Interactive Mode

Interactive commands available while recording/editing:

| Command | Description |
|----------|-------------|
| `help` / `?` | Show help |
| `undo` / `u` | Undo last change |
| `goto N` | Jump to frame |
| `del [N]` | Delete frame |
| `copy [N]` | Copy frame |
| `paste` | Paste copied frame |
| `skip [N]` | Skip frames |
| `list` / `ls` | Show frames |
| `save` | Save |
| `info` | Show statistics |
| `rename N B` | Rename buttons |
| `quit` / `q` | Save and exit |

---

# The `.tas` File Format

## Simple `.tas`

```text
#clienter-tas v4.0
#input:keyboard
#created:2025-05-26T14:30:00
#total_frames:30

0:ENTER
10:DOWN,ENTER
25:RIGHT,A
```

## Executable `.tas`

Executable `.tas` files:

1. Auto-install `pynput`
2. Show countdown
3. Simulate input at 60 FPS

```bash
python output.tas 3 hold
```

---

# Storage System

```text
~/.clienter-tas/
├── tas/
├── exe/
└── sh/
```

## Custom Storage Path

### Linux / macOS

```bash
export CTAS_HOME=/custom/path
```

### Windows PowerShell

```powershell
$env:CTAS_HOME = "D:\my-tas-data"
```

---

# Execution Modes

# tap mode

Presses and releases keys every frame.

Best for:

- Text automation
- Browsers
- Menus

```bash
cTas exec output.tas 3 tap
```

# hold mode

Keeps keys pressed across frames.

Best for:

- Games
- Emulator TAS
- Continuous movement

```bash
cTas exec output.tas 3 hold
```

---

# Button Reference

## Movement

| Button | Key |
|--------|-----|
| `UP` | Arrow Up |
| `DOWN` | Arrow Down |
| `LEFT` | Arrow Left |
| `RIGHT` | Arrow Right |

## Face Buttons

| Button | Key |
|--------|-----|
| `A` | `z` |
| `B` | `x` |
| `X` | `u` |
| `Y` | `i` |

## Special Keys

| Button | Key |
|--------|-----|
| `ENTER` | Enter |
| `SPACE` | Space |
| `ESC` | Escape |
| `SHIFT` | Shift |
| `CTRL` | Ctrl |
| `ALT` | Alt |
| `TAB` | Tab |
| `F1-F12` | Function keys |

## Mouse

| Button | Action |
|--------|--------|
| `MOUSE1` | Left click |
| `MOUSE2` | Right click |
| `MOUSE3` | Middle click |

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

## `cTas` is not recognized

```bash
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

Add the displayed directory to your PATH.

---

## `pynput` fails to install

```bash
pip install pynput
```

Linux users may also need:

```bash
sudo apt install python3-xlib
```

---

## Keys are not being pressed

- Ensure the target window is focused
- Linux may require X11
- macOS may require accessibility permissions

---

# Upgrading

```bash
git pull
pip install -e . --force-reinstall --no-deps
```

---

# Uninstallation

```bash
pip uninstall clienter-tas
```

Optional storage cleanup:

### Windows

```bat
rmdir /s /q "%USERPROFILE%\.clienter-tas"
```

### Linux / macOS

```bash
rm -rf ~/.clienter-tas
```

---

# Project Structure

```text
ctas.py
```

| Section | Responsibility |
|----------|----------------|
| `get_home()` | Detect user home directory |
| `ensure_storage()` | Create storage folders |
| `TasData` | Load/save TAS data |
| `interactive_record()` | Interactive recorder |
| `run_executor()` | Execute TAS inputs |
| `cmd_record()` | Record handler |
| `cmd_edit()` | Edit handler |
| `cmd_exec()` | Execution handler |
| `cmd_convert()` | Conversion handler |
| `cmd_storage()` | Storage viewer |

---

# License

This project is licensed under the MIT License.

See `LICENSE` for details.