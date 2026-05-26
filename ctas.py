#!/usr/bin/env python3
"""
cTas - clienter-tas CLI v4.3
Tool-Assisted Speedrun Input Recorder, Executor, Timeline, Macros & Storage

A global command-line tool for recording, editing, executing, and managing
Tool-Assisted Speedrun inputs — frame by frame.

Install once, use everywhere — like `git` for TAS inputs.

Storage: ~/.clienter-tas/{tas, exe, sh, macros}

Commands:
    cTas record [options] [frames...]
    cTas edit FILE [FROM] [TO]
    cTas exec FILE [TIMER] [MODE]
    cTas timeline FILE [--from N] [--to N] [-g] [-c]
    cTas delete FILE [MODE]
    cTas convert INPUT OUTPUT [MODE]
    cTas push FILE FOLDER
    cTas pull FILE FOLDER
    cTas commit FILE FOLDER
    cTas rollback FILE FOLDER
    cTas macros
    cTas macro create NAME [frames...]
    cTas macro record NAME
    cTas macro info NAME
    cTas macro delete NAME
    cTas storage
    cTas help [COMMAND]
"""

import sys
import os

# Enable ANSI escape codes on Windows terminals
if os.name == 'nt':
    try:
        os.system('')
    except Exception:
        pass

import argparse
import datetime
import shutil
import stat
import subprocess
import time
from pathlib import Path

VERSION = "4.3"


# ════════════════════════════════════════════════════════════════
#  ANSI COLORS
# ════════════════════════════════════════════════════════════════

class C:
    """ANSI escape codes for terminal coloring."""
    RST = "\033[0m"     # Reset all formatting
    B   = "\033[1m"     # Bold
    DIM = "\033[2m"     # Dim / muted
    G   = "\033[32m"    # Green
    CY  = "\033[36m"    # Cyan
    Y   = "\033[33m"    # Yellow
    RD  = "\033[31m"    # Red
    M   = "\033[35m"    # Magenta
    W   = "\033[97m"    # Bright white


def ok(message):
    """Print a success message with a green checkmark.

    Args:
        message: Text to display.
    """
    print(f"  {C.G}\u2713 {message}{C.RST}")


def err(message):
    """Print an error message with a red cross.

    Args:
        message: Text to display.
    """
    print(f"  {C.RD}\u2717 {message}{C.RST}")


def info(message):
    """Print an informational message in cyan.

    Args:
        message: Text to display.
    """
    print(f"  {C.CY}{message}{C.RST}")


def warn(message):
    """Print a warning message in yellow.

    Args:
        message: Text to display.
    """
    print(f"  {C.Y}\u26a0 {message}{C.RST}")


# ════════════════════════════════════════════════════════════════
#  HOME DIRECTORY & STORAGE SYSTEM
# ════════════════════════════════════════════════════════════════

def get_home():
    """Detect the user's home directory cross-platform.

    Attempts multiple strategies in order:
    1. ``pathlib.Path.home()`` — standard Python approach
    2. ``USERPROFILE`` or ``HOME`` environment variables (Windows)
    3. ``HOMEDRIVE + HOMEPATH`` (Windows last resort)
    4. ``os.path.expanduser('~')`` (Unix fallback)

    Returns:
        Path: The resolved home directory.
    """
    try:
        home = Path.home()
        if home.exists():
            return home
    except Exception:
        pass

    if os.name == 'nt':
        env = os.environ.get('USERPROFILE') or os.environ.get('HOME')
        if env:
            return Path(env)
        drive = os.environ.get('HOMEDRIVE', 'C:')
        path = os.environ.get('HOMEPATH', '\\Users\\Default')
        return Path(drive + path)

    return Path(os.path.expanduser('~'))


# Allow custom storage location via the CTAS_HOME environment variable.
# Example:  set CTAS_HOME=D:\my-tas-data   (Windows)
#           export CTAS_HOME=/custom/path   (Linux/macOS)
_env_home = os.environ.get('CTAS_HOME')
HOME = Path(_env_home) if _env_home else get_home()

# Storage directory structure
STORAGE_ROOT   = HOME / ".clienter-tas"
STORAGE_TAS    = STORAGE_ROOT / "tas"       # .tas data and script files
STORAGE_EXE    = STORAGE_ROOT / "exe"       # .bat Windows launchers
STORAGE_SH     = STORAGE_ROOT / "sh"        # .sh Unix launchers
STORAGE_MACROS = STORAGE_ROOT / "macros"    # Reusable macro files


def ensure_storage():
    """Create the storage directory tree if it does not exist.

    Creates the following directories:
        ~/.clienter-tas/tas/
        ~/.clienter-tas/exe/
        ~/.clienter-tas/sh/
        ~/.clienter-tas/macros/

    Returns:
        bool: ``True`` if storage exists or was created successfully,
              ``False`` on failure.
    """
    for folder in (STORAGE_TAS, STORAGE_EXE, STORAGE_SH, STORAGE_MACROS):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
    if not STORAGE_ROOT.exists():
        err(f"Could not create storage: {STORAGE_ROOT}")
        return False
    return True


def get_storage_path(name):
    """Resolve a human-readable folder name to its storage ``Path``.

    Args:
        name: Folder identifier. Accepted values (case-insensitive):
              ``'tas'``, ``'exe'``, ``'executavel'``, ``'executable'``,
              ``'exec'``, ``'windows'``, ``'bat'``, ``'sh'``, ``'shell'``,
              ``'linux'``, ``'mac'``, ``'bash'``, ``'macros'``, ``'macro'``.

    Returns:
        Path or None: The resolved directory path, or ``None`` if
        the name is not recognized.
    """
    name = name.lower().strip().lstrip('.')
    if name in ("tas",):
        return STORAGE_TAS
    if name in ("exe", "executavel", "executable", "exec", "windows", "bat"):
        return STORAGE_EXE
    if name in ("sh", "shell", "linux", "mac", "bash"):
        return STORAGE_SH
    if name in ("macros", "macro"):
        return STORAGE_MACROS
    return None


def list_storage():
    """Print the full contents of the ``~/.clienter-tas/`` storage tree.

    Displays each subfolder with its file count, file names, and sizes.
    """
    ensure_storage()
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Storage: {STORAGE_ROOT} "
          f"\u2550\u2550\u2550{C.RST}\n")
    for label, path in [
        ("tas",    STORAGE_TAS),
        ("exe",    STORAGE_EXE),
        ("sh",     STORAGE_SH),
        ("macros", STORAGE_MACROS),
    ]:
        if not path.exists():
            print(f"  {C.RD}{label}/{C.RST}  {C.DIM}(does not exist){C.RST}\n")
            continue
        files = sorted(f for f in path.iterdir() if f.is_file())
        count = len(files)
        plural = "s" if count != 1 else ""
        print(f"  {C.G}{C.B}{label}/{C.RST}  "
              f"{C.DIM}({count} file{plural}){C.RST}")
        for f in files:
            size = f.stat().st_size
            if size < 1024:
                sz = f"{size} B"
            elif size < 1024 ** 2:
                sz = f"{size / 1024:.1f} KB"
            else:
                sz = f"{size / 1024 ** 2:.1f} MB"
            print(f"    {C.W}{f.name:<35} {C.DIM}{sz}{C.RST}")
        if not files:
            print(f"    {C.DIM}(empty){C.RST}")
        print()


# ════════════════════════════════════════════════════════════════
#  PYTHON INTERPRETER DETECTION
# ════════════════════════════════════════════════════════════════

def find_python():
    """Locate the full path to the current Python interpreter.

    Tries ``python3``, ``python``, ``py`` in order, running a quick
    subprocess test for each. Falls back to ``sys.executable``.

    Returns:
        str: Absolute path to the Python executable.
    """
    for cmd in ("python3", "python", "py"):
        try:
            # CREATE_NO_WINDOW on Windows to avoid console flash
            flags = 0x08000000 if os.name == 'nt' else 0
            result = subprocess.run(
                [cmd, "-c", "import sys; print(sys.executable)"],
                capture_output=True, text=True, timeout=5,
                creationflags=flags,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except Exception:
            pass
    return sys.executable


PYTHON = find_python()


# ════════════════════════════════════════════════════════════════
#  TAS DATA — CORE DATA MODEL
# ════════════════════════════════════════════════════════════════

class TasData:
    """Represents a complete TAS (Tool-Assisted Speedrun) recording.

    A recording consists of:
    - Metadata (input method, creation date, total frames, rerecords).
    - A mapping of frame numbers to lists of button names.
    - Optional ``#import`` directives that load macro files.
    - Macro references (``@name``) inside frame button lists.

    Attributes:
        input_method (str):  Input device type (``'keyboard'``, ``'controller'``,
                             or ``'misto'``).
        created (str):       ISO-8601 timestamp of creation.
        total_frames (int):  Total frame count (highest frame + 1).
        rerecords (int):     Number of rerecords during recording.
        frames (dict):       ``{int: [str, ...]}`` — frame number to button list.
        macros (dict):       ``{str: {int: [str, ...]}}`` — loaded macro data,
                             keyed by macro name.
        imports (list):      ``[str, ...]`` — filenames that were imported.

    Example:
        >>> data = TasData()
        >>> data.frames = {0: ['ENTER'], 10: ['DOWN', 'ENTER']}
        >>> data.save_executable('demo.tas', to_storage=True)
    """

    def __init__(self):
        self.input_method = "keyboard"
        self.created = datetime.datetime.now().isoformat(timespec='seconds')
        self.total_frames = 0
        self.rerecords = 0
        self.frames = {}       # {int: [str, ...]}
        self.macros = {}       # {str: {int: [str, ...]}}
        self.imports = []      # [str, ...]

    # ── Frame manipulation ─────────────────────────────────────

    def set_frame(self, frame_number, buttons):
        """Set the buttons for a given frame.

        Args:
            frame_number (int): The frame index.
            buttons (list[str]): List of button names.  An empty list
                deletes the frame entry.
        """
        if buttons:
            self.frames[frame_number] = list(buttons)
        elif frame_number in self.frames:
            del self.frames[frame_number]

    def get_frame(self, frame_number):
        """Get the buttons for a given frame.

        Args:
            frame_number (int): The frame index.

        Returns:
            list[str]: Button names for that frame, or an empty list
            if no input is recorded.
        """
        return self.frames.get(frame_number, [])

    # ── Macro resolution ───────────────────────────────────────

    def resolve_macros(self):
        """Expand all ``@macro`` references into concrete frame data.

        For each frame whose button list contains ``@name``:
        1. The ``@name`` entry is removed from that frame's buttons.
        2. The referenced macro's frames are inserted, shifted so
           that the macro's first frame aligns with the invocation frame.

        If the same target frame already exists (from another macro or
        direct input), the button sets are merged (union).

        Returns:
            dict: A new ``{int: [str, ...]}`` mapping with all macros
            fully expanded.  Original ``self.frames`` is not modified.
        """
        resolved = {}

        for frame_number, buttons in self.frames.items():
            macro_refs = [b for b in buttons if b.startswith('@')]
            normal_buttons = [b for b in buttons if not b.startswith('@')]

            # Keep normal (non-macro) buttons at this frame
            if normal_buttons:
                resolved[frame_number] = list(normal_buttons)

            # Expand each macro reference
            for ref in macro_refs:
                macro_name = ref[1:]  # Strip the leading '@'

                if macro_name not in self.macros:
                    warn(f"Macro not defined: @{macro_name}")
                    continue

                macro_frames = self.macros[macro_name]
                if not macro_frames:
                    continue

                # Shift macro frames so that the macro's earliest frame
                # aligns with the invocation frame number.
                min_macro_frame = min(macro_frames.keys())
                for macro_frame, macro_buttons in macro_frames.items():
                    target_frame = frame_number + (macro_frame - min_macro_frame)
                    if target_frame in resolved:
                        # Merge buttons (union, no duplicates)
                        existing = set(resolved[target_frame])
                        existing.update(macro_buttons)
                        resolved[target_frame] = sorted(existing)
                    else:
                        resolved[target_frame] = list(macro_buttons)

        return resolved

    def has_macros(self):
        """Check whether any frame contains an ``@macro`` reference.

        Returns:
            bool: ``True`` if at least one frame has a button starting
            with ``'@'``.
        """
        for buttons in self.frames.values():
            if any(b.startswith('@') for b in buttons):
                return True
        return False

    # ── Save: plain-text .tas (data only) ──────────────────────

    def save_simple(self, path, to_storage=True):
        """Save the recording as a plain-text ``.tas`` file.

        The file contains only metadata headers and frame data lines.
        It is *not* a Python script and cannot be executed directly.

        Args:
            path (str):         Filename (e.g., ``'output.tas'``).
            to_storage (bool):  If ``True``, saves into
                ``~/.clienter-tas/tas/``.  If ``False``, saves to the
                exact path given (relative to CWD or absolute).
        """
        if to_storage:
            ensure_storage()
            dest = STORAGE_TAS / os.path.basename(path)
        else:
            dest = Path(path)

        with open(dest, 'w', encoding='utf-8') as f:
            self._write_header(f)
            # Write import directives so they persist across reloads
            for imp in self.imports:
                f.write(f"#import {imp}\n")
            if self.imports:
                f.write("#\n")
            # Write frame data
            for frame_number in sorted(self.frames):
                f.write(f"{frame_number}:{','.join(self.frames[frame_number])}\n")
        ok(str(dest))

    # ── Save: auto-executable .tas + .bat + .sh ────────────────

    def save_executable(self, path, to_storage=True):
        """Save as an auto-executable ``.tas`` Python script.

        Generates three files:
        - ``.tas``  — standalone Python script (auto-installs pynput).
        - ``.bat``  — Windows launcher.
        - ``.sh``   — Unix launcher.

        If the recording contains ``@macro`` references, macros are
        resolved (expanded) before writing the script.  If macros are
        referenced but not loaded, falls back to ``save_simple()``.

        Args:
            path (str):         Filename (e.g., ``'output.tas'``).
            to_storage (bool):  If ``True``, distributes files across
                the storage subfolders (``tas/``, ``exe/``, ``sh/``).
        """
        if to_storage:
            ensure_storage()
            tas_dest = STORAGE_TAS / os.path.basename(path)
            bat_dest = STORAGE_EXE / (os.path.basename(path) + ".bat")
            sh_dest  = STORAGE_SH  / (os.path.basename(path) + ".sh")
            tas_abs  = tas_dest.resolve()
        else:
            tas_dest = Path(path)
            bat_dest = Path(path + ".bat")
            sh_dest  = Path(path + ".sh")
            tas_abs  = tas_dest.resolve()

        # Resolve macros for the executable
        if self.has_macros():
            if self.macros:
                # Macros are loaded — resolve them
                resolved = self.resolve_macros()
            else:
                # @references exist but macros were never imported.
                # Cannot generate a working script — fall back to data.
                warn("Cannot generate executable: @references exist but "
                     "macros are not loaded.")
                warn("Use 'import NAME.tas' in the recorder, or save "
                     "as data format (-s data).")
                self.save_simple(path, to_storage)
                return
        else:
            resolved = self.frames

        # Build the embedded frame data string
        frame_data = '\n'.join(
            f"{n}:{','.join(resolved[n])}"
            for n in sorted(resolved)
        )
        script = (EXEC_HEADER
                  + f'_FD = """\\\n{frame_data}\n"""\n'
                  + EXEC_FOOTER)

        # Write the .tas Python script
        with open(tas_dest, 'w', encoding='utf-8', newline='\n') as f:
            f.write(script)
        # Make executable on Unix
        if os.name != 'nt':
            current_stat = os.stat(tas_dest)
            os.chmod(tas_dest,
                     current_stat.st_mode
                     | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        # Write the .bat Windows launcher
        python_exe = PYTHON.replace("/", "\\")
        tas_win = str(tas_abs).replace("/", "\\")
        with open(bat_dest, 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(f'@echo off\n')
            f.write(f'"{python_exe}" "{tas_win}" %*\n')

        # Write the .sh Unix launcher
        tas_unix = str(tas_abs)
        with open(sh_dest, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'#!/bin/bash\n')
            f.write(f'"{PYTHON}" "{tas_unix}" "$@"\n')
        if os.name != 'nt':
            current_stat = os.stat(sh_dest)
            os.chmod(sh_dest,
                     current_stat.st_mode
                     | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        # Report
        basename = os.path.basename(path)
        if to_storage:
            ok(f"{basename}      \u2192 {STORAGE_TAS}")
            ok(f"{basename}.bat  \u2192 {STORAGE_EXE}")
            ok(f"{basename}.sh   \u2192 {STORAGE_SH}")
            print()
            if os.name == 'nt':
                info(f"Run: python {STORAGE_TAS / basename} 3")
            else:
                info(f"Run: {STORAGE_TAS / basename} 3")
        else:
            ok(f"{basename} + {basename}.bat + {basename}.sh")

    # ── Header writer ──────────────────────────────────────────

    def _write_header(self, file_handle):
        """Write the ``.tas`` metadata header to an open file.

        Args:
            file_handle: A writable file object.
        """
        file_handle.write(f"#clienter-tas v{VERSION}\n")
        file_handle.write(f"#input:{self.input_method}\n")
        file_handle.write(f"#created:{self.created}\n")
        file_handle.write(f"#total_frames:{self.total_frames}\n")
        file_handle.write(f"#rerecords:{self.rerecords}\n")

    # ── Load from file ─────────────────────────────────────────

    @classmethod
    def load(cls, path, _depth=0):
        """Load a ``.tas`` file into a ``TasData`` instance.

        Handles both plain-text ``.tas`` files and polyglot
        Python/``.tas`` files (where frame data is embedded inside
        Python triple-quoted strings).

        Also processes ``#import`` directives to load macro files.

        Args:
            path (str):     Path to the ``.tas`` file.
            _depth (int):   Internal recursion depth limit.  Imports
                nested more than 5 levels deep are rejected.

        Returns:
            TasData: A populated instance.
        """
        if _depth > 5:
            warn(f"Import nesting limit reached: {path}")
            return cls()

        data = cls()
        with open(path, 'r', encoding='utf-8') as f:
            in_docstring = False
            for line in f:
                stripped = line.strip()

                # Handle Python triple-quoted docstrings.
                # In polyglot .tas files, frame data lives inside """..."""
                if stripped.startswith('"""') or stripped.startswith("'''"):
                    if in_docstring:
                        in_docstring = False
                        continue
                    in_docstring = True
                    if (stripped.count('"""') >= 2
                            or stripped.count("'''") >= 2):
                        in_docstring = False
                    continue

                if in_docstring:
                    if stripped.startswith('#') or (
                        ':' in stripped and stripped[:1].isdigit()
                    ):
                        data._parse_line(stripped, _depth)
                    continue

                # Normal lines (outside docstrings)
                if stripped.startswith('#') or (
                    ':' in stripped and stripped[:1].isdigit()
                ):
                    data._parse_line(stripped, _depth)

        return data

    def _parse_line(self, line, _depth=0):
        """Parse a single line of ``.tas`` data.

        Handles three types of lines:
        - Metadata:  ``#key:value``
        - Import:    ``#import filename.tas``
        - Frame:     ``NUMBER:BUTTON1,BUTTON2,...``

        Args:
            line (str):   The line to parse (already stripped).
            _depth (int): Recursion depth for nested imports.
        """
        line = line.strip()
        if not line:
            return

        if line.startswith('#'):
            content = line[1:]

            # Handle #import directive
            if content.startswith('import'):
                parts = content.split(None, 1)
                if len(parts) >= 2:
                    macro_file = parts[1].strip()
                    self._load_macro(macro_file, _depth)
                return

            # Handle metadata header: #key:value
            if ':' in content:
                key, val = content.split(':', 1)
                key, val = key.strip(), val.strip()
                if key == 'input':
                    self.input_method = val
                elif key == 'created':
                    self.created = val
                elif key == 'total_frames':
                    try:
                        self.total_frames = int(val)
                    except ValueError:
                        pass
                elif key == 'rerecords':
                    try:
                        self.rerecords = int(val)
                    except ValueError:
                        pass

        elif ':' in line:
            # Frame data line: NUMBER:BUTTON1,BUTTON2,...
            parts = line.split(':', 1)
            try:
                n = int(parts[0])
                btn_str = parts[1].strip()
                if btn_str:
                    self.frames[n] = [
                        x.strip() for x in btn_str.split(',') if x.strip()
                    ]
                self.total_frames = max(self.total_frames, n + 1)
            except ValueError:
                pass

    def _load_macro(self, macro_file, _depth):
        """Load a macro file and register its frames.

        Search order:
        1. Current working directory.
        2. ``~/.clienter-tas/macros/``
        3. ``~/.clienter-tas/tas/``

        If the macro file itself contains ``@references``, those
        nested macros are resolved recursively.

        Args:
            macro_file (str): Filename of the macro (e.g., ``'movement.tas'``).
            _depth (int):     Recursion depth counter (max 5).
        """
        macro_name = Path(macro_file).stem  # movement.tas -> movement

        # Ensure .tas extension
        if not macro_file.endswith('.tas'):
            search_names = [macro_file + '.tas', macro_file]
        else:
            search_names = [macro_file]

        # Build search path list
        search_dirs = [Path('.'), STORAGE_MACROS, STORAGE_TAS]
        if os.path.dirname(macro_file):
            search_dirs = [Path(os.path.dirname(macro_file))]

        # Search for the file
        macro_path = None
        for directory in search_dirs:
            for name in search_names:
                candidate = directory / name
                if candidate.exists():
                    macro_path = candidate
                    break
            if macro_path:
                break

        if macro_path is None:
            warn(f"Macro file not found: {macro_file}")
            warn(f"  Searched in: cwd, {STORAGE_MACROS}, {STORAGE_TAS}")
            return

        # Load and register the macro
        macro_data = TasData.load(str(macro_path), _depth=_depth + 1)

        if not macro_data.frames:
            warn(f"Macro is empty: {macro_file}")
            return

        # Recursively resolve any @references inside the macro itself
        if macro_data.has_macros():
            macro_data.frames = macro_data.resolve_macros()

        self.macros[macro_name] = macro_data.frames
        if macro_file not in self.imports:
            self.imports.append(macro_file)

    @staticmethod
    def list_macros():
        """Discover all macro files in ``~/.clienter-tas/macros/``.

        Returns:
            list[tuple[str, Path, dict]]: A list of
            ``(name, filepath, metadata)`` tuples where metadata
            contains ``'frames'``, ``'input'``, and ``'size'`` keys.
        """
        ensure_storage()
        results = []
        if not STORAGE_MACROS.exists():
            return results
        for f in sorted(STORAGE_MACROS.iterdir()):
            if f.is_file() and f.suffix == '.tas':
                name = f.stem
                try:
                    data = TasData.load(str(f))
                    results.append((name, f, {
                        'frames': len(data.frames),
                        'input': data.input_method,
                        'size': f.stat().st_size,
                    }))
                except Exception:
                    results.append((name, f, {
                        'frames': 0, 'input': '?', 'size': 0
                    }))
        return results


# ════════════════════════════════════════════════════════════════
#  EXECUTOR TEMPLATE
#  This code is embedded inside every auto-executable .tas file.
#  It auto-installs pynput, shows a countdown, and simulates
#  real keypresses at 60 FPS.
# ════════════════════════════════════════════════════════════════

EXEC_HEADER = r'''#!/usr/bin/env python3
import sys, time, subprocess
try:
    from pynput.keyboard import Controller as _KB, Key
    from pynput.mouse import Controller as _MB, Button
except ImportError:
    print("\n  Installing pynput...")
    try:
        subprocess.check_call([sys.executable,"-m","pip","install","pynput","-q"])
        from pynput.keyboard import Controller as _KB, Key
        from pynput.mouse import Controller as _MB, Button
    except Exception as e:
        print(f"\n  ERROR: {e}"); print("  pip install pynput"); sys.exit(1)
_KM={'UP':Key.up,'DOWN':Key.down,'LEFT':Key.left,'RIGHT':Key.right,'ENTER':Key.enter,'SPACE':Key.space,'ESC':Key.esc,'SHIFT':Key.shift,'LSHIFT':Key.shift_l,'RSHIFT':Key.shift_r,'CTRL':Key.ctrl,'LCTRL':Key.ctrl_l,'RCTRL':Key.ctrl_r,'ALT':Key.alt,'LALT':Key.alt_l,'RALT':Key.alt_r,'TAB':Key.tab,'BACKSPACE':Key.backspace,'DELETE':Key.delete,'INSERT':Key.insert,'CAPSLOCK':Key.caps_lock,'HOME':Key.home,'END':Key.end,'PAGEUP':Key.page_up,'PAGEDOWN':Key.page_down}
for _i in range(1,13):_KM[f'F{_i}']=getattr(Key,f'f{_i}')
_MM={'MOUSE1':Button.left,'MOUSE2':Button.right,'MOUSE3':Button.middle}
'''

EXEC_FOOTER = r'''
def _res(btn):
    u=btn.upper()
    if u=='MWHEELUP':return('scroll',1)
    if u=='MWHEELDOWN':return('scroll',-1)
    if u in _MM:return('m',_MM[u])
    if u in _KM:return('k',_KM[u])
    return('k',btn)
def _parse(text):
    f={}
    for line in text.strip().split('\n'):
        line=line.strip()
        if not line or line.startswith('#'):continue
        if ':' in line:
            p=line.split(':',1)
            try:
                n=int(p[0]);bs=[b.strip() for b in p[1].split(',') if b.strip()]
                if bs:f[n]=bs
            except:pass
    return f
def main():
    timer=3.0;mode="tap"
    for a in sys.argv[1:]:
        if a.lower() in("tap","hold"):mode=a.lower()
        else:
            try:timer=float(a)
            except:pass
    frames=_parse(_FD)
    if not frames:print('  No frames.');return
    mf=max(frames.keys())
    print(f'\n  cTas executor v4.3')
    print(f'  Frames:{len(frames)} | Duration:{mf/60:.2f}s | Mode:{mode}')
    if timer>0:
        print(f'\n  Switch to the game window!\n')
        t0=time.time()
        while True:
            rem=max(0,timer-(time.time()-t0));pct=1-(rem/timer) if timer>0 else 1
            fl=int(30*pct);bar=chr(9608)*fl+chr(9617)*(30-fl)
            print(f'\r  {bar} {rem:5.1f}s',end='',flush=True)
            if rem<=0:break
            time.sleep(0.05)
        print(f'\n\n  Executing ({mode})...\n')
    kb=_KB();ms=_MB();total=0;t0=time.time()
    def dp(k):
        try:
            if k[0]=='k':kb.press(k[1])
            else:ms.press(k[1])
        except:pass
    def dr(k):
        try:
            if k[0]=='k':kb.release(k[1])
            else:ms.release(k[1])
        except:pass
    if mode=="hold":
        pressed=set()
        for fr in range(mf+1):
            fs=time.time();cur=frames.get(fr,[]);need=set();scrolls=[]
            for btn in cur:
                r=_res(btn)
                if r[0]=='scroll':scrolls.append(r[1])
                else:need.add(r)
            for k in(pressed-need):dr(k)
            for k in(need-pressed):dp(k)
            for s in scrolls:
                try:ms.scroll(0,s)
                except:pass
            pressed=need
            if cur:
                el=time.time()-t0;total+=len(cur)
                bs=','.join(sorted(cur))
                print(f'  [{el:7.3f}s] Frame {fr:6d}  [{bs}]')
            dt=1.0/60.0-(time.time()-fs)
            if dt>0:time.sleep(dt)
        for k in pressed:dr(k)
    else:
        for fr in range(mf+1):
            fs=time.time();cur=frames.get(fr,[]);keys=[];scrolls=[]
            for btn in cur:
                r=_res(btn)
                if r[0]=='scroll':scrolls.append(r[1])
                else:keys.append(r)
            for k in keys:dp(k)
            for s in scrolls:
                try:ms.scroll(0,s)
                except:pass
            if cur:
                el=time.time()-t0;total+=len(cur)
                bs=','.join(sorted(cur))
                print(f'  [{el:7.3f}s] Frame {fr:6d}  [{bs}]')
            dt=1.0/60.0-(time.time()-fs)
            if dt>0:time.sleep(dt)
            for k in keys:dr(k)
    tt=time.time()-t0
    print(f'\n  Done! {total} inputs in {tt:.2f}s')
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('\n  Interrupted.')
'''


# ════════════════════════════════════════════════════════════════
#  UTILITY FUNCTIONS
# ════════════════════════════════════════════════════════════════

def validate(raw):
    """Parse a raw input string into a list of button names.

    Splits the input by commas, spaces, or ``+`` signs.
    Removes exact duplicates while preserving order.
    A leading ``\\`` escapes the next token (prevents it from being
    interpreted as a command).

    Args:
        raw (str): The user's raw input string.

    Returns:
        list[str]: De-duplicated button names.

    Example:
        >>> validate("DOWN,ENTER")
        ['DOWN', 'ENTER']
        >>> validate("A A B")
        ['A', 'B']
    """
    raw = raw.strip()
    if not raw:
        return []
    for separator in [',', '+']:
        raw = raw.replace(separator, ' ')
    result = []
    seen = []
    for token in raw.split():
        token = token.strip()
        if not token:
            continue
        # Leading backslash escapes the token
        if token.startswith('\\'):
            token = token[1:]
        if not token:
            continue
        upper = token.upper()
        if upper in seen:
            continue
        seen.append(upper)
        result.append(token)
    return result


def parse_inline_frames(strings):
    """Parse a list of inline frame strings into a ``TasData`` object.

    Args:
        strings (list[str]):  List of ``"FRAME:BUTTON1,BUTTON2,..."``
            strings, e.g. ``["0:ENTER", "10:DOWN,ENTER"]``.

    Returns:
        TasData: An instance with ``frames`` populated.
    """
    data = TasData()
    for s in strings:
        if ':' not in s:
            continue
        parts = s.split(':', 1)
        try:
            n = int(parts[0])
            btns = [b.strip() for b in parts[1].split(',') if b.strip()]
            if btns:
                data.frames[n] = btns
            data.total_frames = max(data.total_frames, n + 1)
        except ValueError:
            warn(f"Ignored (not a valid frame): {s}")
    return data


def resolve_tas_path(filename):
    """Search for a ``.tas`` file in CWD first, then in storage.

    Args:
        filename (str): Name or path of the ``.tas`` file.

    Returns:
        str or None: The resolved filesystem path, or ``None`` if
        the file was not found in either location.
    """
    # Try exact path
    if os.path.exists(filename):
        return filename
    # Try in storage/tas/
    alt = STORAGE_TAS / filename
    if alt.exists():
        return str(alt)
    # Try with .tas extension appended
    if not filename.endswith('.tas'):
        alt = STORAGE_TAS / (filename + '.tas')
        if alt.exists():
            return str(alt)
        if os.path.exists(filename + '.tas'):
            return filename + '.tas'
    return None


def clear():
    """Clear the terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def banner():
    """Print the cTas ASCII banner to stdout."""
    print(f"""{C.CY}{C.B}
   \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557
   \u2551     cTas v{VERSION}                      \u2551
   \u2551     clienter-tas CLI                  \u2551
   \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d{C.RST}
""")


def show_list(data, current_frame=None, context=10):
    """Display recorded frames with context around a highlighted frame.

    Args:
        data (TasData):     The recording data.
        current_frame (int): Frame number to highlight with ``\u25b6``.
        context (int):      How many frames to show on each side.
    """
    if not data.frames:
        print(f"  {C.DIM}(no frames){C.RST}")
        return
    sorted_frames = sorted(data.frames)

    if current_frame is not None:
        visible = [n for n in sorted_frames if abs(n - current_frame) <= context]
        if not visible:
            visible = sorted_frames[-context:]
    else:
        visible = sorted_frames[-30:]

    # Show ellipsis for earlier frames
    if visible and visible[0] > sorted_frames[0]:
        earlier = len([n for n in sorted_frames if n < visible[0]])
        print(f"  {C.DIM}  ... ({earlier} earlier){C.RST}")

    for n in visible:
        btn_str = f"{C.G}{C.B}[{','.join(data.frames[n])}]{C.RST}"
        marker = f"{C.Y} \u25b6{C.RST}" if n == current_frame else "  "
        print(f"  {marker}{C.CY}Frame[{C.B}{n}{C.RST}{C.CY}]{C.RST} = {btn_str}")

    # Show ellipsis for later frames
    if visible and visible[-1] < sorted_frames[-1]:
        later = len([n for n in sorted_frames if n > visible[-1]])
        print(f"  {C.DIM}  ... ({later} later){C.RST}")
    print(f"\n  {C.DIM}Total: {len(data.frames)} | "
          f"Last: Frame[{sorted_frames[-1]}]{C.RST}")


def show_interactive_help():
    """Print the interactive recorder mode help text."""
    print(f"\n  {C.Y}{C.B}INTERACTIVE MODE COMMANDS{C.RST}")
    for command, description in [
        ("import F  ", "Import a macro .tas file"),
        ("undo / u  ", "Undo last change"),
        ("goto N    ", "Jump to frame N"),
        ("del [N]   ", "Delete frame N (or current)"),
        ("copy [N]  ", "Copy frame N to clipboard"),
        ("paste     ", "Paste clipboard to current frame"),
        ("skip [N]  ", "Skip N frames forward"),
        ("list / ls ", "Show all recorded frames"),
        ("save      ", "Save to storage"),
        ("info      ", "Show recording statistics"),
        ("help / ?  ", "Show this help"),
        ("quit / q  ", "Exit and save"),
    ]:
        print(f"    {C.Y}{command:<11}{C.W}{description}{C.RST}")
    print()
    print(f"  {C.DIM}Enter button names: ENTER, DOWN, A, MOUSE1, F5, etc.{C.RST}")
    print(f"  {C.DIM}Multiple buttons:   DOWN,ENTER  or  DOWN ENTER{C.RST}")
    print(f"  {C.DIM}Macro reference:    @movement  (after importing){C.RST}")
    print(f"  {C.DIM}Empty line:         Lag frame (no input){C.RST}")
    print(f"  {C.DIM}Number only:        Jump to that frame{C.RST}")
    print(f"  {C.DIM}Prefix \\\\:         Escape command name (\\\\save -> SAVE){C.RST}")
    print()


def color_button(button):
    """Colorize a button name by its type for timeline display.

    Args:
        button (str): Raw button name.

    Returns:
        str: ANSI-colored button string.

    Color scheme:
        - Cyan:     D-pad arrows (UP, DOWN, LEFT, RIGHT)
        - Green:    Face buttons (A, B, X, Y)
        - Magenta:  Bumpers, triggers, function keys (L, R, F1-F12)
        - Yellow:   Mouse buttons, numbers
        - Bright:   Confirm keys (ENTER, START, SPACE)
        - Red:      Cancel keys (ESC, DELETE, BACKSPACE)
        - Dim:      Modifiers (SHIFT, CTRL, ALT, TAB)
        - White:    Everything else
    """
    upper = button.upper()
    # D-pad / arrows
    if upper in ('UP', 'DOWN', 'LEFT', 'RIGHT'):
        return f"{C.CY}{button}{C.RST}"
    # Face buttons
    if upper in ('A', 'B', 'X', 'Y'):
        return f"{C.G}{button}{C.RST}"
    # Bumpers / triggers
    if upper in ('L', 'R', 'LB', 'RB', 'LT', 'RT'):
        return f"{C.M}{button}{C.RST}"
    # Mouse
    if upper.startswith('MOUSE') or upper.startswith('MWHEEL'):
        return f"{C.Y}{button}{C.RST}"
    # Confirm actions
    if upper in ('ENTER', 'START', 'SPACE'):
        return f"{C.G}{C.B}{button}{C.RST}"
    # Cancel / destructive
    if upper in ('ESC', 'DELETE', 'BACKSPACE'):
        return f"{C.RD}{button}{C.RST}"
    # Function keys
    if upper.startswith('F') and upper[1:].isdigit():
        return f"{C.M}{button}{C.RST}"
    # Modifiers
    if upper in ('SHIFT', 'CTRL', 'ALT', 'TAB',
                 'LSHIFT', 'RSHIFT', 'LCTRL', 'RCTRL',
                 'LALT', 'RALT', 'CAPSLOCK'):
        return f"{C.DIM}{button}{C.RST}"
    # Numbers
    if upper.isdigit():
        return f"{C.Y}{button}{C.RST}"
    # Default
    return f"{C.W}{button}{C.RST}"


# ════════════════════════════════════════════════════════════════
#  INTERACTIVE RECORDER
#  Used by both 'record' (new file) and 'edit' (existing file).
# ════════════════════════════════════════════════════════════════

def interactive_record(data, start=0, end=None):
    """Run the interactive frame-by-frame recorder.

    Presents a prompt at each frame number.  The user can:
    - Type button names (e.g., ``ENTER``, ``DOWN,A``).
    - Type ``@name`` to insert a macro reference (requires prior ``import``).
    - Use commands (``help``, ``undo``, ``goto``, ``save``, etc.).
    - Press Enter on an empty line to record a lag frame.

    Args:
        data (TasData):   The recording to populate or modify.
        start (int):      Starting frame number.
        end (int or None): Ending frame number.  ``None`` means unlimited.
    """
    frame = start
    clipboard = []
    history = []  # [(frame_number, old_buttons_or_None), ...]

    print(f"  {C.G}{C.B}Interactive mode{C.RST}")
    print(f"  {C.DIM}Type 'help' or '?' for commands | "
          f"'quit' or 'q' to exit{C.RST}\n")

    while True:
        if end is not None and frame > end:
            warn(f"Frame {end} reached.")
            break

        current_buttons = data.get_frame(frame)
        current_display = (
            f" {C.DIM}[{','.join(current_buttons)}]{C.RST}"
            if current_buttons else ""
        )

        try:
            raw = input(
                f"  {C.CY}Frame[{C.B}{frame}{C.RST}{C.CY}]{C.RST}"
                f"{current_display} = "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        first_token = raw.split()[0].lower() if raw else ""
        is_escaped = raw.startswith('\\')

        # ── quit ────────────────────────────────────────────────
        if not is_escaped and first_token in ("q", "quit", "exit", "sair"):
            break

        # ── help ────────────────────────────────────────────────
        if not is_escaped and first_token in ("help", "ajuda", "h", "?"):
            show_interactive_help()
            continue

        # ── import: load a macro file ───────────────────────────
        if not is_escaped and first_token in ("import", "load"):
            parts = raw.split(None, 1)
            if len(parts) >= 2:
                macro_file = parts[1].strip()
                if not macro_file.endswith('.tas'):
                    macro_file += '.tas'
                macro_name = Path(macro_file).stem

                # Search for the file
                search_dirs = [Path('.'), STORAGE_MACROS, STORAGE_TAS]
                macro_path = None
                for directory in search_dirs:
                    candidate = directory / macro_file
                    if candidate.exists():
                        macro_path = candidate
                        break

                if macro_path:
                    macro_data = TasData.load(str(macro_path))
                    if macro_data.frames:
                        data.macros[macro_name] = macro_data.frames
                        if macro_file not in data.imports:
                            data.imports.append(macro_file)
                        print(
                            f"  {C.G}\u2713 @{macro_name} imported "
                            f"({len(macro_data.frames)} frames){C.RST}"
                        )
                    else:
                        err(f"Macro is empty: {macro_file}")
                else:
                    err(f"Not found: {macro_file}")
                    info(f"Searched in: cwd, {STORAGE_MACROS}, {STORAGE_TAS}")
            else:
                err("Usage: import FILENAME.tas")
            continue

        # ── undo ────────────────────────────────────────────────
        if not is_escaped and first_token in ("undo", "voltar", "u"):
            if history:
                old_frame, old_buttons = history.pop()
                if old_buttons:
                    data.frames[old_frame] = old_buttons
                elif old_frame in data.frames:
                    del data.frames[old_frame]
                frame = old_frame
                print(f"  {C.Y}\u21a9 Frame[{old_frame}]{C.RST}")
            else:
                err("Nothing to undo.")
            continue

        # ── list ────────────────────────────────────────────────
        if not is_escaped and first_token in ("list", "lista", "ls"):
            show_list(data, frame)
            continue

        # ── info ────────────────────────────────────────────────
        if not is_escaped and first_token == "info":
            macro_count = len(data.macros)
            macro_str = f" | Macros: {macro_count}" if macro_count else ""
            print(f"  {C.CY}Frames: {len(data.frames)} | "
                  f"Rerecords: {data.rerecords}{macro_str}{C.RST}")
            if data.imports:
                print(f"  {C.DIM}Imports: "
                      f"{', '.join(data.imports)}{C.RST}")
            continue

        # ── save ────────────────────────────────────────────────
        if not is_escaped and first_token == "save":
            name = input(
                f"  {C.CY}Filename [output.tas]: {C.RST}"
            ).strip()
            if not name:
                name = "output.tas"
            if not name.endswith('.tas'):
                name += '.tas'
            # Choose save format based on macro state
            if data.has_macros() and not data.macros:
                # @references exist but no macros were imported
                warn("You have @references but no macros imported.")
                warn("Use 'import FILENAME.tas' before using @name.")
                data.save_simple(name, to_storage=True)
            else:
                data.save_executable(name, to_storage=True)
            continue

        # ── goto ────────────────────────────────────────────────
        if not is_escaped and first_token == "goto":
            parts = raw.split()
            if len(parts) >= 2 and parts[1].isdigit():
                frame = int(parts[1])
                print(f"  {C.Y}\u2192 Frame[{frame}]{C.RST}")
            else:
                err("Usage: goto N")
            continue

        # ── delete ──────────────────────────────────────────────
        if not is_escaped and first_token in ("del", "delete", "deletar"):
            parts = raw.split()
            target = (
                int(parts[1]) if len(parts) >= 2 and parts[1].isdigit()
                else frame
            )
            if target in data.frames:
                history.append((target, data.frames[target][:]))
                del data.frames[target]
                print(f"  {C.RD}\u2715 Frame[{target}]{C.RST}")
            else:
                print(f"  {C.DIM}Empty{C.RST}")
            continue

        # ── copy ────────────────────────────────────────────────
        if not is_escaped and first_token in ("copy", "copiar"):
            parts = raw.split()
            target = (
                int(parts[1]) if len(parts) >= 2 and parts[1].isdigit()
                else frame
            )
            if target in data.frames:
                clipboard = data.frames[target][:]
                print(f"  {C.Y}\U0001f4cb {','.join(clipboard)}{C.RST}")
            else:
                clipboard = []
                print(f"  {C.Y}\U0001f4cb Empty{C.RST}")
            continue

        # ── paste ───────────────────────────────────────────────
        if not is_escaped and first_token in ("paste", "colar"):
            if clipboard:
                history.append((frame, data.get_frame(frame)[:]))
                data.set_frame(frame, clipboard[:])
                print(f"  {C.G}\U0001f4cb Pasted{C.RST}")
            else:
                err("Clipboard is empty.")
            continue

        # ── skip ────────────────────────────────────────────────
        if not is_escaped and first_token in ("skip", "pular"):
            parts = raw.split()
            amount = (
                int(parts[1]) if len(parts) >= 2 and parts[1].isdigit()
                else 1
            )
            frame += amount
            data.total_frames = max(data.total_frames, frame + 1)
            print(f"  {C.Y}\u2192 +{amount} \u2192 Frame[{frame}]{C.RST}")
            continue

        # ── rename ──────────────────────────────────────────────
        if not is_escaped and first_token in ("rename", "renomear"):
            parts = raw.split(None, 2)
            if len(parts) >= 3 and parts[1].isdigit():
                target = int(parts[1])
                if target in data.frames:
                    new_buttons = [
                        b.strip()
                        for b in parts[2].replace(',', ' ').split()
                        if b.strip()
                    ]
                    data.frames[target] = new_buttons
                    print(f"  {C.Y}\u270f {','.join(new_buttons)}{C.RST}")
                else:
                    err("Frame does not exist.")
            else:
                err("Usage: rename N BUTTON1,BUTTON2")
            continue

        # ── Pure number \u2192 jump to frame ────────────────────
        if raw.lstrip('-').isdigit():
            frame = max(0, int(raw))
            data.total_frames = max(data.total_frames, frame + 1)
            print(f"  {C.Y}\u2192 Frame[{frame}]{C.RST}")
            continue

        # ── Empty line \u2192 lag frame (no input) ──────────────
        if not raw:
            history.append((frame, data.get_frame(frame)[:]))
            if frame in data.frames:
                del data.frames[frame]
            frame += 1
            data.total_frames = max(data.total_frames, frame + 1)
            continue

        # ── Parse buttons (including @references) ───────────────
        buttons = validate(raw)
        if not buttons:
            print(f"  {C.DIM}(empty){C.RST}")
            continue

        # Warn if @reference is used without importing the macro first
        for btn in buttons:
            if btn.startswith('@') and not is_escaped:
                macro_name = btn[1:]
                if macro_name not in data.macros:
                    warn(f"@{macro_name} not imported yet. "
                         f"Use: import {macro_name}.tas")

        history.append((frame, data.get_frame(frame)[:]))
        data.set_frame(frame, buttons)
        print(f"  {C.DIM}  \u2514\u2500 {C.G}{C.B}{','.join(buttons)}{C.RST}")
        frame += 1
        data.total_frames = max(data.total_frames, frame + 1)

    data.total_frames = max(data.total_frames, frame + 1)


# ════════════════════════════════════════════════════════════════
#  INLINE EXECUTOR
#  Runs a .tas recording directly via pynput (not via the
#  generated Python script).
# ════════════════════════════════════════════════════════════════

def run_executor(data, timer=3.0, mode="tap"):
    """Execute a TAS recording by simulating keypresses via pynput.

    Args:
        data (TasData):  The recording with frames to execute.
        timer (float):   Countdown in seconds before execution begins.
            Use ``0`` to start immediately.
        mode (str):      Execution mode:

            - ``'tap'``:  Press and release each key per frame.
            - ``'hold'``: Hold keys across frames; only changed keys
              trigger press/release events.
    """
    if not data.frames:
        err("No frames to execute.")
        return

    max_frame = max(data.frames)
    print(f"\n  {C.CY}{C.B}cTas executor{C.RST}")
    print(f"  Frames: {len(data.frames)} | "
          f"Duration: {max_frame / 60:.2f}s | Mode: {mode}")

    # Import or auto-install pynput
    try:
        from pynput.keyboard import Controller as _KB, Key
        from pynput.mouse import Controller as _MB, Button
        print(f"  Engine: {C.G}pynput{C.RST}")
    except ImportError:
        warn("Installing pynput...")
        try:
            flags = 0x08000000 if os.name == 'nt' else 0
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "pynput", "-q"],
                creationflags=flags,
            )
            from pynput.keyboard import Controller as _KB, Key
            from pynput.mouse import Controller as _MB, Button
            ok("pynput installed")
        except Exception as e:
            err(f"{e}")
            err("Run: pip install pynput")
            return

    # Build key lookup tables
    KEY_MAP = {
        'UP': Key.up, 'DOWN': Key.down,
        'LEFT': Key.left, 'RIGHT': Key.right,
        'ENTER': Key.enter, 'SPACE': Key.space, 'ESC': Key.esc,
        'SHIFT': Key.shift, 'LSHIFT': Key.shift_l, 'RSHIFT': Key.shift_r,
        'CTRL': Key.ctrl, 'LCTRL': Key.ctrl_l, 'RCTRL': Key.ctrl_r,
        'ALT': Key.alt, 'LALT': Key.alt_l, 'RALT': Key.alt_r,
        'TAB': Key.tab, 'BACKSPACE': Key.backspace, 'DELETE': Key.delete,
        'INSERT': Key.insert, 'CAPSLOCK': Key.caps_lock,
        'HOME': Key.home, 'END': Key.end,
        'PAGEUP': Key.page_up, 'PAGEDOWN': Key.page_down,
    }
    for i in range(1, 13):
        KEY_MAP[f'F{i}'] = getattr(Key, f'f{i}')
    MOUSE_MAP = {
        'MOUSE1': Button.left,
        'MOUSE2': Button.right,
        'MOUSE3': Button.middle,
    }

    def resolve_button(btn):
        """Resolve a button name to a ``(type, key)`` tuple.

        Types: ``'k'`` (keyboard), ``'m'`` (mouse), ``'scroll'``.
        """
        upper = btn.upper()
        if upper == 'MWHEELUP':
            return ('scroll', 1)
        if upper == 'MWHEELDOWN':
            return ('scroll', -1)
        if upper in MOUSE_MAP:
            return ('m', MOUSE_MAP[upper])
        if upper in KEY_MAP:
            return ('k', KEY_MAP[upper])
        return ('k', btn)  # Literal character

    def press(key_tuple):
        """Press a resolved key/mouse button."""
        try:
            if key_tuple[0] == 'k':
                keyboard.press(key_tuple[1])
            else:
                mouse.press(key_tuple[1])
        except Exception:
            pass

    def release(key_tuple):
        """Release a resolved key/mouse button."""
        try:
            if key_tuple[0] == 'k':
                keyboard.release(key_tuple[1])
            else:
                mouse.release(key_tuple[1])
        except Exception:
            pass

    # Countdown timer
    if timer > 0:
        print(f"\n  {C.Y}Switch to the game window!{C.RST}\n")
        timer_start = time.time()
        while True:
            remaining = max(0, timer - (time.time() - timer_start))
            progress = 1 - (remaining / timer) if timer > 0 else 1
            filled = int(30 * progress)
            bar = '\u2588' * filled + '\u2591' * (30 - filled)
            print(f'\r  {C.Y}{bar} {remaining:5.1f}s{C.RST}',
                  end='', flush=True)
            if remaining <= 0:
                break
            time.sleep(0.05)
        print(f'\n\n  {C.G}{C.B}\u25b6 Executing ({mode})...{C.RST}\n')

    keyboard = _KB()
    mouse = _MB()
    total_inputs = 0
    execution_start = time.time()

    if mode == "hold":
        # ── HOLD MODE ───────────────────────────────────────────
        # Keys stay pressed across frames.  Only changed keys
        # trigger press/release events.
        pressed = set()
        for frame_num in range(max_frame + 1):
            frame_start = time.time()
            current = data.frames.get(frame_num, [])
            needed = set()
            scrolls = []
            for btn in current:
                resolved = resolve_button(btn)
                if resolved[0] == 'scroll':
                    scrolls.append(resolved[1])
                else:
                    needed.add(resolved)
            # Release keys no longer needed
            for key in (pressed - needed):
                release(key)
            # Press newly needed keys
            for key in (needed - pressed):
                press(key)
            # Perform scroll events
            for scroll_amount in scrolls:
                try:
                    mouse.scroll(0, scroll_amount)
                except Exception:
                    pass
            pressed = needed
            if current:
                elapsed = time.time() - execution_start
                total_inputs += len(current)
                btn_str = ','.join(sorted(current))
                print(f'  {C.DIM}[{elapsed:7.3f}s]{C.RST} '
                      f'Frame {frame_num:6d}  {C.G}[{btn_str}]{C.RST}')
            # Wait until next frame (1/60 second)
            dt = 1.0 / 60.0 - (time.time() - frame_start)
            if dt > 0:
                time.sleep(dt)
        # Release all remaining held keys
        for key in pressed:
            release(key)

    else:
        # ── TAP MODE ────────────────────────────────────────────
        # Each frame: press keys, wait, release keys independently.
        for frame_num in range(max_frame + 1):
            frame_start = time.time()
            current = data.frames.get(frame_num, [])
            keys = []
            scrolls = []
            for btn in current:
                resolved = resolve_button(btn)
                if resolved[0] == 'scroll':
                    scrolls.append(resolved[1])
                else:
                    keys.append(resolved)
            # Press all keys
            for key in keys:
                press(key)
            # Scroll
            for scroll_amount in scrolls:
                try:
                    mouse.scroll(0, scroll_amount)
                except Exception:
                    pass
            if current:
                elapsed = time.time() - execution_start
                total_inputs += len(current)
                btn_str = ','.join(sorted(current))
                print(f'  {C.DIM}[{elapsed:7.3f}s]{C.RST} '
                      f'Frame {frame_num:6d}  {C.G}[{btn_str}]{C.RST}')
            # Wait until next frame
            dt = 1.0 / 60.0 - (time.time() - frame_start)
            if dt > 0:
                time.sleep(dt)
            # Release all keys
            for key in keys:
                release(key)

    total_time = time.time() - execution_start
    print(f'\n  {C.G}{C.B}\u2713 Done!{C.RST} '
          f'{total_inputs} inputs in {total_time:.2f}s')


# ════════════════════════════════════════════════════════════════
#  CLI COMMAND HANDLERS
# ════════════════════════════════════════════════════════════════

def cmd_record(args):
    """Handler for ``cTas record``.

    If inline frame strings are provided, creates the .tas
    non-interactively.  Otherwise, enters the interactive recorder.

    Saves to storage by default.
    """
    mode = args.mode
    save = args.save
    output = args.output or "output.tas"
    if not output.endswith('.tas'):
        output += '.tas'

    if args.frames:
        # Inline mode: frames provided as arguments
        data = parse_inline_frames(args.frames)
        data.input_method = mode
        if not data.frames:
            err("No valid frames provided.")
            return
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (inline)")
        info(f"Mode: {mode} | Frames: {len(data.frames)}\n")
        if save in ('executable', 'exec', 'e'):
            data.save_executable(output, to_storage=True)
        else:
            data.save_simple(output, to_storage=True)
    else:
        # Interactive mode
        data = TasData()
        data.input_method = mode
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (interactive)")
        info(f"Mode: {mode} | Output: {output}\n")
        interactive_record(data)
        if data.frames:
            print()
            if save in ('executable', 'exec', 'e'):
                data.save_executable(output, to_storage=True)
            else:
                data.save_simple(output, to_storage=True)
        else:
            warn("No frames recorded.")


def cmd_edit(args):
    """Handler for ``cTas edit``.

    Opens an existing .tas file for interactive editing.
    Searches CWD first, then ``~/.clienter-tas/tas/``.
    """
    path = resolve_tas_path(args.tas_file)
    if path is None:
        err(f"Not found: {args.tas_file}")
        info(f"Searched in CWD and {STORAGE_TAS}")
        return

    data = TasData.load(path)
    frm = args.from_frame or 0
    to = args.to_frame
    save = args.save
    output = args.output or os.path.basename(path)

    print(f"\n  {C.CY}{C.B}cTas edit{C.RST}")
    info(f"File: {path}")
    info(f"Frames: {len(data.frames)} | "
         f"Editing: {frm}{'-' + str(to) if to else '+'}\n")
    show_list(data, frm)
    print()
    interactive_record(data, start=frm, end=to)
    if data.frames:
        print()
        if save in ('executable', 'exec', 'e'):
            data.save_executable(output, to_storage=True)
        else:
            data.save_simple(output, to_storage=True)
    else:
        warn("No frames.")


def cmd_exec(args):
    """Handler for ``cTas exec``.

    Executes a .tas file with a countdown timer.
    Macros are resolved automatically before execution.
    """
    path = resolve_tas_path(args.tas_file)
    if path is None:
        err(f"Not found: {args.tas_file}")
        info(f"Searched in CWD and {STORAGE_TAS}")
        if STORAGE_TAS.exists():
            files = sorted(f.name for f in STORAGE_TAS.iterdir()
                           if f.is_file())
            if files:
                info("Available in storage:")
                for f in files:
                    print(f"    {C.W}{f}{C.RST}")
        return

    data = TasData.load(path)

    # Resolve macros automatically
    if data.has_macros():
        resolved = data.resolve_macros()
        info(f"Macros resolved: {len(data.macros)} import(s), "
             f"{len(resolved)} total frames")
        data.frames = resolved

    timer = args.timer if args.timer is not None else 3.0
    mode = args.exec_mode or "tap"
    run_executor(data, timer, mode)


def cmd_timeline(args):
    """Handler for ``cTas timeline``.

    Displays a visual, color-coded timeline of a .tas file.
    Macros are resolved before display.
    """
    path = resolve_tas_path(args.tas_file)
    if path is None:
        err(f"Not found: {args.tas_file}")
        info(f"Searched in CWD and {STORAGE_TAS}")
        return

    data = TasData.load(path)

    # Show import info if macros are present
    if data.imports:
        print(f"\n  {C.DIM}Imports: "
              f"{', '.join(data.imports)}{C.RST}")

    # Resolve macros for display
    display_frames = data.frames
    if data.has_macros():
        display_frames = data.resolve_macros()

    if not display_frames:
        err("No frames in this file.")
        return

    sorted_frames = sorted(display_frames.keys())
    frm = args.tl_from if args.tl_from is not None else sorted_frames[0]
    to = args.tl_to if args.tl_to is not None else sorted_frames[-1]
    compact = args.compact
    show_gaps = args.gaps

    # Filter to range
    visible = [n for n in sorted_frames if frm <= n <= to]

    if not visible:
        warn(f"No frames in range {frm}-{to}")
        return

    # Column width for frame numbers
    max_frame = max(visible)
    frame_width = max(4, len(str(max_frame)))

    # Header
    basename = os.path.basename(path)
    print()
    print(f"  {C.CY}{C.B}\u2550\u2550\u2550 Timeline: {basename} "
          f"\u2550\u2550\u2550{C.RST}")
    macro_info = ""
    if data.macros:
        macro_info = f" | Macros: {len(data.macros)}"
    print(f"  {C.DIM}Range: {frm}-{to} | "
          f"Frames with input: {len(visible)} | "
          f"Total: {len(sorted_frames)}{macro_info}{C.RST}")
    print()

    # Divider
    divider = "\u2500" * (frame_width + 2)
    print(f"  {C.DIM}{divider}\u253c"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500{C.RST}")

    # Timeline rows
    last_printed = frm - 1
    for n in visible:
        buttons = display_frames[n]

        # Gap indicator (empty frames between inputs)
        gap = n - last_printed - 1
        if gap > 0 and show_gaps:
            dots = " " * frame_width
            if gap == 1:
                print(f"  {C.DIM}{dots} \u2502{C.RST}")
            else:
                print(f"  {C.DIM}{dots} \u2502  "
                      f"({gap} empty frames){C.RST}")

        last_printed = n
        frame_str = str(n).zfill(frame_width)

        if buttons:
            if compact:
                # Compact: single color
                btn_display = " ".join(buttons)
                print(f"  {C.W}{frame_str}{C.RST} {C.DIM}\u2502{C.RST} "
                      f"{C.G}{C.B}{btn_display}{C.RST}")
            else:
                # Full: color by button type
                colored = [color_button(b) for b in buttons]
                print(f"  {C.W}{frame_str}{C.RST} {C.DIM}\u2502{C.RST} "
                      f"{' '.join(colored)}")
        else:
            # Empty / lag frame
            print(f"  {C.DIM}{frame_str} \u2502{C.RST}")

    # Footer divider
    print(f"  {C.DIM}{divider}\u253c"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500{C.RST}")

    # Summary statistics
    button_counts = {}
    for n in visible:
        for b in display_frames[n]:
            button_counts[b] = button_counts.get(b, 0) + 1
    if button_counts:
        top = sorted(button_counts.items(),
                     key=lambda x: x[1], reverse=True)[:5]
        top_str = ", ".join(f"{b}({c})" for b, c in top)
        print(f"\n  {C.DIM}Top buttons: {top_str}{C.RST}")

    if len(visible) > 1:
        span = visible[-1] - visible[0] + 1
        density = len(visible) / span * 100
        print(f"  {C.DIM}Density: {density:.1f}% "
              f"({len(visible)} inputs in {span} frames){C.RST}")

    if visible:
        duration = (visible[-1] - visible[0] + 1) / 60.0
        print(f"  {C.DIM}Duration: {duration:.2f}s "
              f"@ 60fps (frames {visible[0]}-{visible[-1]}){C.RST}")
    print()


def cmd_delete(args):
    """Handler for ``cTas delete``.

    Deletes files from both CWD and storage.

    Modes:
        ``'tas'`` — delete only the ``.tas`` file.
        ``'all'`` — delete ``.tas`` + ``.bat`` + ``.sh`` everywhere.
    """
    path = args.tas_file
    mode = args.delete_mode or "tas"
    deleted = []

    # Delete from CWD
    if os.path.exists(path):
        os.remove(path)
        deleted.append(path)
    if not path.endswith('.tas'):
        p = path + '.tas'
        if os.path.exists(p):
            os.remove(p)
            deleted.append(p)

    # Delete from storage
    storage_dirs = [("tas", STORAGE_TAS)]
    if mode == "all":
        storage_dirs += [("exe", STORAGE_EXE), ("sh", STORAGE_SH)]

    for label, storage_dir in storage_dirs:
        target = storage_dir / os.path.basename(path)
        if target.exists():
            os.remove(target)
            deleted.append(str(target))
        if mode == "all":
            for ext in ('.bat', '.sh'):
                secondary = storage_dir / (os.path.basename(path) + ext)
                if secondary.exists():
                    os.remove(secondary)
                    deleted.append(str(secondary))

    for d in deleted:
        ok(f"Deleted: {d}")
    if not deleted:
        warn("No files found.")


def cmd_convert(args):
    """Handler for ``cTas convert``.

    Converts between ``.tas`` and human-readable ``.txt`` formats.

    Auto-detects direction from file extensions, or accepts
    an explicit ``--mode tas2txt`` or ``--mode txt2tas``.
    """
    inp = args.input
    out = args.output
    mode = args.convert_mode or "auto"

    if not os.path.exists(inp):
        err(f"Not found: {inp}")
        return

    # Auto-detect direction
    if mode == "auto":
        inp_lower = inp.lower()
        out_lower = out.lower()
        if inp_lower.endswith('.tas') and (
            out_lower.endswith('.txt') or out_lower.endswith('.log')
        ):
            mode = "tas2txt"
        elif (
            inp_lower.endswith('.txt') or inp_lower.endswith('.log')
        ) and out_lower.endswith('.tas'):
            mode = "txt2tas"
        else:
            err("Cannot detect direction. Use --mode tas2txt or txt2tas")
            return

    if mode == "tas2txt":
        data = TasData.load(inp)
        with open(out, 'w', encoding='utf-8') as f:
            f.write(f"# cTas export v{VERSION}\n")
            f.write(f"# input: {data.input_method}\n")
            f.write(f"# frames: {len(data.frames)}\n#\n")
            for imp in data.imports:
                f.write(f"# import: {imp}\n")
            if data.imports:
                f.write("#\n")
            for n in sorted(data.frames):
                btn_str = ', '.join(data.frames[n])
                f.write(f"Frame {n:6d}: {btn_str}\n")
        ok(f"{inp} \u2192 {out} ({len(data.frames)} frames)")

    elif mode == "txt2tas":
        data = TasData()
        data.input_method = "converted"
        count = 0
        with open(inp, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if ':' not in line:
                    continue
                # Try "Frame N:" format
                if line.lower().startswith('frame'):
                    try:
                        parts = line.split(':', 1)
                        n = int(parts[0].split()[-1])
                        btns = validate(parts[1])
                    except Exception:
                        continue
                else:
                    # Try "N:" format
                    parts = line.split(':', 1)
                    try:
                        n = int(parts[0].strip())
                        btns = validate(parts[1])
                    except Exception:
                        continue
                if btns:
                    data.frames[n] = btns
                    count += 1
                data.total_frames = max(data.total_frames, n + 1)
        if count == 0:
            warn("No frames found in .txt file.")
            return
        data.save_executable(out, to_storage=True)
        ok(f"{inp} \u2192 {out} ({count} frames)")


# ════════════════════════════════════════════════════════════════
#  STORAGE COMMANDS: push / pull / commit / rollback
# ════════════════════════════════════════════════════════════════

def cmd_push(args):
    """Handler for ``cTas push``.

    COPY a file from CWD to the storage system.
    The original file remains in CWD.

    Flow: CWD ---push (copy)---> storage
    """
    filename = args.file
    folder = args.folder

    if not os.path.exists(filename):
        # Try with common extensions
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(filename + ext):
                filename = filename + ext
                break
        else:
            err(f"Not found in CWD: {args.file}")
            return

    dest_dir = get_storage_path(folder)
    if dest_dir is None:
        err(f"Invalid folder: {folder}")
        info("Use: tas, exe, sh, or macros")
        return

    if not ensure_storage():
        return
    dest = dest_dir / os.path.basename(filename)

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' already exists in "
              f"{dest_dir.name}/{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    shutil.copy2(str(filename), str(dest))
    ok(f"Push: {os.path.basename(filename)} \u2192 {dest_dir}")


def cmd_pull(args):
    """Handler for ``cTas pull``.

    COPY a file from the storage system to CWD.
    The original remains in storage.

    Flow: CWD <--pull (copy)--- storage
    """
    filename = args.file
    folder = args.folder

    src_dir = get_storage_path(folder)
    if src_dir is None:
        err(f"Invalid folder: {folder}")
        info("Use: tas, exe, sh, or macros")
        return

    ensure_storage()
    src = src_dir / filename

    if not src.exists():
        # Try partial match
        candidates = [
            f for f in src_dir.iterdir()
            if f.is_file() and f.name.startswith(filename)
        ]
        if len(candidates) == 1:
            src = candidates[0]
        elif len(candidates) > 1:
            err("Ambiguous name:")
            for c in candidates:
                info(f"  {c.name}")
            return
        else:
            err(f"Not found in {src_dir.name}/: {filename}")
            files = sorted(f.name for f in src_dir.iterdir()
                           if f.is_file())
            if files:
                info("Available:")
                for f in files:
                    print(f"    {C.W}{f}{C.RST}")
            return

    dest = Path.cwd() / src.name

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' already exists in CWD{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    shutil.copy2(str(src), str(dest))
    ok(f"Pull: {src.name} \u2192 {os.getcwd()}")


def cmd_commit(args):
    """Handler for ``cTas commit``.

    MOVE a file from CWD into the storage system.
    The file is REMOVED from CWD after the move.

    Flow: CWD ---commit (move)---> storage
    """
    filename = args.file
    folder = args.folder

    if not os.path.exists(filename):
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(filename + ext):
                filename = filename + ext
                break
        else:
            err(f"Not found in CWD: {args.file}")
            return

    dest_dir = get_storage_path(folder)
    if dest_dir is None:
        err(f"Invalid folder: {folder}")
        info("Use: tas, exe, sh, or macros")
        return

    if not ensure_storage():
        return
    dest = dest_dir / os.path.basename(filename)

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' already exists in "
              f"{dest_dir.name}/{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    shutil.move(str(filename), str(dest))
    ok(f"Commit: {os.path.basename(filename)} \u2192 {dest_dir}")


def cmd_rollback(args):
    """Handler for ``cTas rollback``.

    MOVE a file from storage back to CWD.
    The file is REMOVED from storage after the move.

    Flow: CWD <--rollback (move)--- storage
    """
    filename = args.file
    folder = args.folder

    src_dir = get_storage_path(folder)
    if src_dir is None:
        err(f"Invalid folder: {folder}")
        info("Use: tas, exe, sh, or macros")
        return

    ensure_storage()
    src = src_dir / filename

    if not src.exists():
        candidates = [
            f for f in src_dir.iterdir()
            if f.is_file() and f.name.startswith(filename)
        ]
        if len(candidates) == 1:
            src = candidates[0]
        elif len(candidates) > 1:
            err("Ambiguous name:")
            for c in candidates:
                info(f"  {c.name}")
            return
        else:
            err(f"Not found in {src_dir.name}/: {filename}")
            files = sorted(f.name for f in src_dir.iterdir()
                           if f.is_file())
            if files:
                info("Available:")
                for f in files:
                    print(f"    {C.W}{f}{C.RST}")
            return

    dest = Path.cwd() / src.name

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' already exists in CWD{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    shutil.move(str(src), str(dest))
    ok(f"Rollback: {src.name} \u2192 {os.getcwd()}")


def cmd_storage(args):
    """Handler for ``cTas storage``.  Displays storage contents."""
    list_storage()


# ════════════════════════════════════════════════════════════════
#  MACRO COMMANDS
# ════════════════════════════════════════════════════════════════

def cmd_macros(args):
    """Handler for ``cTas macros``.  Lists all available macro files."""
    ensure_storage()
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Macros: {STORAGE_MACROS} "
          f"\u2550\u2550\u2550{C.RST}\n")

    macros = TasData.list_macros()

    if not macros:
        print(f"  {C.DIM}(no macros){C.RST}")
        print(f"\n  {C.DIM}Create a macro:{C.RST}")
        print(f"    {C.G}cTas macro create movement "
              f"\"0:UP\" \"1:UP\" \"2:RIGHT\"{C.RST}")
        print(f"    {C.G}cTas macro record movement{C.RST}")
        print(f"    {C.G}cTas push movement.tas macros{C.RST}")
        print()
        return

    name_width = max(len(m[0]) for m in macros) + 2

    print(f"  {C.DIM}{'NAME':<{name_width}} "
          f"{'FRAMES':>8}  {'METHOD':<12} {'SIZE':>10}{C.RST}")
    print(f"  {C.DIM}{'\u2500' * name_width} "
          f"{'\u2500' * 8}  {'\u2500' * 12} {'\u2500' * 10}{C.RST}")

    for name, path, meta in macros:
        frames_str = str(meta.get('frames', 0))
        input_str = meta.get('input', '?')
        size = meta.get('size', 0)
        sz = f"{size} B" if size < 1024 else f"{size / 1024:.1f} KB"

        print(f"  {C.G}{C.B}@{name:<{name_width - 1}}{C.RST} "
              f"{C.W}{frames_str:>8}  {C.DIM}{input_str:<12} "
              f"{sz:>10}{C.RST}")

    print(f"\n  {C.DIM}Total: {len(macros)} macro(s){C.RST}")
    print(f"\n  {C.DIM}Use in a .tas file:{C.RST}")
    print(f"    {C.W}#import {macros[0][0]}.tas{C.RST}")
    print(f"    {C.W}100:@{macros[0][0]}{C.RST}")
    print()


def cmd_macro_create(args):
    """Handler for ``cTas macro create NAME [frames...]``.

    Creates a macro file from inline frame strings.
    """
    name = args.name
    frames = args.frames

    if not name:
        err("Macro name is required.")
        return

    if name.endswith('.tas'):
        name = name[:-4]

    ensure_storage()
    dest = STORAGE_MACROS / f"{name}.tas"

    if dest.exists():
        print(f"  {C.Y}Macro '{name}' already exists{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    if frames:
        data = parse_inline_frames(frames)
        data.input_method = "macro"
        if not data.frames:
            err("No valid frames provided.")
            return

        with open(dest, 'w', encoding='utf-8') as f:
            data._write_header(f)
            f.write("#\n")
            for n in sorted(data.frames):
                f.write(f"{n}:{','.join(data.frames[n])}\n")

        ok(f"Macro @{name} created: {dest}")
        info(f"Frames: {len(data.frames)}")
        print(f"\n  {C.DIM}Use in a .tas file:{C.RST}")
        print(f"    {C.W}#import {name}.tas{C.RST}")
        print(f"    {C.W}50:@{name}{C.RST}")
        print()
    else:
        err("Provide frames: cTas macro create NAME \"0:UP\" \"1:DOWN\"")
        info("Or use: cTas macro record NAME")


def cmd_macro_record(args):
    """Handler for ``cTas macro record NAME``.

    Interactively records a new macro file.
    """
    name = args.name

    if not name:
        err("Macro name is required.")
        return

    if name.endswith('.tas'):
        name = name[:-4]

    ensure_storage()
    dest = STORAGE_MACROS / f"{name}.tas"

    if dest.exists():
        print(f"  {C.Y}Macro '{name}' already exists{C.RST}")
        response = input("  Overwrite? [y/N]: ").strip().lower()
        if response != 'y':
            warn("Cancelled.")
            return

    data = TasData()
    data.input_method = "macro"

    print(f"\n  {C.CY}{C.B}Recording macro @{name}{C.RST}")
    print(f"  {C.DIM}Will be saved to: {dest}{C.RST}\n")

    interactive_record(data)

    if data.frames:
        print()
        with open(dest, 'w', encoding='utf-8') as f:
            data._write_header(f)
            f.write("#\n")
            for n in sorted(data.frames):
                f.write(f"{n}:{','.join(data.frames[n])}\n")

        ok(f"Macro @{name} created: {dest}")
        info(f"Frames: {len(data.frames)}")
        print(f"\n  {C.DIM}Use in a .tas file:{C.RST}")
        print(f"    {C.W}#import {name}.tas{C.RST}")
        print(f"    {C.W}50:@{name}{C.RST}")
        print()
    else:
        warn("No frames recorded.")


def cmd_macro_delete(args):
    """Handler for ``cTas macro delete NAME``.

    Deletes a macro file from storage.
    """
    name = args.name
    if not name:
        err("Macro name is required.")
        return
    if name.endswith('.tas'):
        name = name[:-4]

    ensure_storage()
    target = STORAGE_MACROS / f"{name}.tas"

    if target.exists():
        os.remove(target)
        ok(f"Macro @{name} deleted: {target}")
    else:
        err(f"Macro not found: @{name}")
        macros = TasData.list_macros()
        if macros:
            info("Available macros:")
            for macro_name, _, _ in macros:
                print(f"    {C.W}@{macro_name}{C.RST}")


def cmd_macro_info(args):
    """Handler for ``cTas macro info NAME``.

    Shows detailed information about a macro, including its
    frame-by-frame timeline.
    """
    name = args.name
    if not name:
        err("Macro name is required.")
        return
    if name.endswith('.tas'):
        name = name[:-4]

    ensure_storage()
    target = STORAGE_MACROS / f"{name}.tas"

    # Search in multiple locations
    if not target.exists():
        for search_dir in [STORAGE_TAS, Path('.')]:
            candidate = search_dir / f"{name}.tas"
            if candidate.exists():
                target = candidate
                break
        else:
            err(f"Macro not found: @{name}")
            return

    data = TasData.load(str(target))
    if not data.frames:
        err(f"Macro is empty: @{name}")
        return

    sorted_frames = sorted(data.frames.keys())
    max_frame = max(sorted_frames)
    frame_width = max(4, len(str(max_frame)))

    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Macro: @{name} "
          f"\u2550\u2550\u2550{C.RST}")
    print(f"  {C.DIM}File: {target}{C.RST}")
    print(f"  {C.DIM}Method: {data.input_method} | "
          f"Frames: {len(data.frames)} | "
          f"Duration: {(max_frame - min(sorted_frames) + 1) / 60:.2f}s"
          f"{C.RST}")
    print()

    divider = "\u2500" * (frame_width + 2)
    print(f"  {C.DIM}{divider}\u253c"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500{C.RST}")

    for n in sorted_frames:
        buttons = data.frames[n]
        frame_str = str(n).zfill(frame_width)
        colored = [color_button(b) for b in buttons]
        print(f"  {C.W}{frame_str}{C.RST} {C.DIM}\u2502{C.RST} "
              f"{' '.join(colored)}")

    print(f"  {C.DIM}{divider}\u253c"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
          f"\u2500\u2500\u2500{C.RST}")

    print(f"\n  {C.DIM}Use in a .tas file:{C.RST}")
    print(f"    {C.W}#import {name}.tas{C.RST}")
    print(f"    {C.W}100:@{name}{C.RST}")
    print()


def _dispatch_macro(args):
    """Dispatch macro subcommand based on the action argument.

    Accepted actions:
        create, new, add   \u2192 ``cmd_macro_create``
        record, rec        \u2192 ``cmd_macro_record``
        delete, del, rm    \u2192 ``cmd_macro_delete``
        info, show, view   \u2192 ``cmd_macro_info``
        list, ls           \u2192 ``cmd_macros``
    """
    action = args.macro_action.lower()
    if action in ('create', 'new', 'add'):
        cmd_macro_create(args)
    elif action in ('record', 'rec', 'gravar'):
        cmd_macro_record(args)
    elif action in ('delete', 'del', 'rm', 'remove'):
        cmd_macro_delete(args)
    elif action in ('info', 'show', 'view', 'detalhes'):
        cmd_macro_info(args)
    elif action in ('list', 'ls'):
        cmd_macros(args)
    else:
        err(f"Unknown action: {action}")
        info("Use: create, record, delete, info, list")


# ════════════════════════════════════════════════════════════════
#  DETAILED HELP TEXT (one entry per command)
# ════════════════════════════════════════════════════════════════

HELP_TOPICS = {

"record": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas record \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Record frame-by-frame inputs and save as .tas in storage.{C.RST}

  {C.B}USAGE:{C.RST}
    cTas record [options] [frames...]

  {C.B}OPTIONS:{C.RST}
    -m, --mode      keyboard | controller | misto (default: keyboard)
    -s, --save      executable | data (default: executable)
    -o, --output    Output filename (default: output.tas)

  {C.B}INLINE FRAMES:{C.RST}
    Format: "FRAME:BUTTON1,BUTTON2,..."
    If omitted, enters interactive mode.

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas record{C.RST}
      Interactive mode

    {C.G}cTas record "0:ENTER" "10:DOWN,ENTER" "30:RIGHT,A"{C.RST}
      Inline frames

    {C.G}cTas record -o game.tas -s data "0:SPACE" "1:SPACE"{C.RST}
      Custom name + data-only format""",

"edit": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas edit \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Open an existing .tas file for interactive editing.
  Searches CWD first, then ~/.clienter-tas/tas/.{C.RST}

  {C.B}USAGE:{C.RST}
    cTas edit FILE [FROM] [TO] [options]

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas edit output.tas{C.RST}
    {C.G}cTas edit output.tas 10 50 -o new.tas{C.RST}""",

"exec": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas exec \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Execute a .tas file with a countdown timer.
  Macros are resolved automatically.  Searches CWD then storage.{C.RST}

  {C.B}USAGE:{C.RST}
    cTas exec FILE [TIMER] [MODE]

  {C.B}MODES:{C.RST}
    {C.G}tap{C.RST}   Press and release each frame (default)
    {C.G}hold{C.RST}  Hold keys across frames (for games)

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas exec output.tas{C.RST}          3s timer, tap
    {C.G}cTas exec output.tas 5 hold{C.RST}   5s timer, hold
    {C.G}cTas exec output.tas 0 hold{C.RST}   no timer, hold""",

"timeline": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas timeline \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Display a visual, color-coded timeline of a .tas file.
  Macros are resolved before display.{C.RST}

  {C.B}USAGE:{C.RST}
    cTas timeline FILE [options]

  {C.B}OPTIONS:{C.RST}
    --from N        Start frame (default: first with input)
    --to N          End frame (default: last with input)
    -c, --compact   No per-type coloring
    -g, --gaps      Show empty frame indicators

  {C.B}COLORS:{C.RST}
    {C.CY}cyan{C.RST}       Arrows (UP DOWN LEFT RIGHT)
    {C.G}green{C.RST}       Actions (A B X Y ENTER SPACE)
    {C.M}magenta{C.RST}     Shoulders / F-keys (L R F1-F12)
    {C.Y}yellow{C.RST}      Mouse / Numbers
    {C.RD}red{C.RST}        Cancel (ESC DELETE BACKSPACE)
    {C.DIM}dim{C.RST}        Modifiers (SHIFT CTRL ALT TAB)
    {C.W}white{C.RST}       Other

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas timeline output.tas{C.RST}
    {C.G}cTas timeline output.tas --from 10 --to 50{C.RST}
    {C.G}cTas timeline output.tas -g{C.RST}
    {C.G}cTas timeline output.tas -c -g{C.RST}""",

"delete": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas delete \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Delete files from CWD AND storage.{C.RST}

  {C.B}MODES:{C.RST}
    {C.G}tas{C.RST}   Only the .tas file (default)
    {C.G}all{C.RST}   .tas + .bat + .sh everywhere

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas delete output.tas{C.RST}
    {C.G}cTas delete output.tas all{C.RST}""",

"convert": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas convert \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Convert between .tas and human-readable .txt formats.{C.RST}

  {C.B}MODES:{C.RST}
    {C.G}auto{C.RST}     Detect from file extensions
    {C.G}tas2txt{C.RST}  .tas \u2192 .txt
    {C.G}txt2tas{C.RST}  .txt \u2192 .tas (executable)

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas convert output.tas report.txt{C.RST}
    {C.G}cTas convert report.txt output.tas{C.RST}""",

"macros": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas macros \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}List all available macros in ~/.clienter-tas/macros/{C.RST}

  {C.B}USAGE:{C.RST}
    cTas macros

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas macros{C.RST}""",

"macro": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas macro \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Manage macros \u2014 reusable sequences of frames.{C.RST}

  {C.B}USAGE:{C.RST}
    cTas macro create  NAME [frames...]    Create macro inline
    cTas macro record  NAME               Create macro interactively
    cTas macro delete  NAME               Delete a macro
    cTas macro info    NAME               Show macro details

  {C.B}HOW IT WORKS:{C.RST}
    1. Create a macro (a reusable sequence of frames)
    2. In any .tas recording, type: import NAME.tas
    3. Then use: @NAME at any frame

  {C.B}CREATING MACROS:{C.RST}
    {C.G}cTas macro create movement "0:UP" "1:UP" "2:RIGHT,UP" "3:RIGHT"{C.RST}
    {C.G}cTas macro record attack{C.RST}       (interactive)

  {C.B}USING IN A .TAS (interactive recorder):{C.RST}
    Frame[0] = ENTER
    Frame[1] = import movement.tas       \u2190 IMPORT FIRST
    Frame[2] = import attack.tas
    Frame[50] = @movement                \u2190 THEN use @name
    Frame[100] = A
    Frame[105] = @attack
    Frame[150] = @movement               \u2190 reuse any number of times

  {C.B}USING IN A .TAS (file editor):{C.RST}
    {C.W}#import movement.tas{C.RST}
    {C.W}#import attack.tas{C.RST}
    {C.W}#{C.RST}
    {C.W}0:ENTER{C.RST}
    {C.W}50:@movement{C.RST}
    {C.W}100:A{C.RST}
    {C.W}105:@attack{C.RST}
    {C.W}150:@movement{C.RST}

  {C.B}RESOLUTION:{C.RST}
    If movement.tas has: 0:UP  1:UP  2:RIGHT,UP  3:RIGHT
    And we use 50:@movement, then:
      Frame 50 = UP
      Frame 51 = UP
      Frame 52 = RIGHT,UP
      Frame 53 = RIGHT

  {C.B}COMMANDS:{C.RST}
    {C.G}cTas macros{C.RST}                   List all macros
    {C.G}cTas macro create NAME [frames]{C.RST}  Create inline
    {C.G}cTas macro record NAME{C.RST}        Create interactively
    {C.G}cTas macro info NAME{C.RST}          Show details
    {C.G}cTas macro delete NAME{C.RST}        Delete

  {C.B}STORAGE:{C.RST}
    Macros live in: {STORAGE_MACROS}
    Any .tas file can be imported as a macro.""",

"push": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas push \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}COPY a file from CWD to storage (keeps the original in CWD).{C.RST}

  {C.B}FOLDERS:{C.RST}
    tas, exe, sh, macros

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas push output.tas tas{C.RST}
    {C.G}cTas push movement.tas macros{C.RST}
    {C.G}cTas push output.tas.bat exe{C.RST}""",

"pull": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas pull \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}COPY a file from storage to CWD (keeps the original in storage).{C.RST}

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas pull output.tas tas{C.RST}
    {C.G}cTas pull movement.tas macros{C.RST}""",

"commit": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas commit \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}MOVE a file from CWD into storage (REMOVES from CWD).{C.RST}

  {C.B}DIFFERENCE:{C.RST}
    push   = copy (keeps in CWD)
    commit = move (removes from CWD)

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas commit output.tas tas{C.RST}
    {C.G}cTas commit movement.tas macros{C.RST}""",

"rollback": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas rollback \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}MOVE a file from storage to CWD (REMOVES from storage).{C.RST}

  {C.B}DIFFERENCE:{C.RST}
    pull     = copy (keeps in storage)
    rollback = move (removes from storage)

  {C.B}EXAMPLES:{C.RST}
    {C.G}cTas rollback output.tas tas{C.RST}
    {C.G}cTas rollback movement.tas macros{C.RST}""",

"storage": f"""{C.CY}{C.B}
  \u2550\u2550\u2550 cTas storage \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550{C.RST}

  {C.W}Display the full contents of the storage system.{C.RST}

  {C.B}LOCATION:{C.RST}
    {STORAGE_ROOT}

  {C.B}STRUCTURE:{C.RST}
    {STORAGE_ROOT}/
    \u251c\u2500\u2500 tas/        .tas data and script files
    \u251c\u2500\u2500 exe/        .bat Windows launchers
    \u251c\u2500\u2500 sh/         .sh Unix launchers
    \u2514\u2500\u2500 macros/     Reusable macro files

  {C.B}FILE FLOW:{C.RST}
    CWD ---push (copy)---> storage
    CWD <--pull (copy)---- storage
    CWD ---commit (move)-> storage
    CWD <--rollback (move) storage

  {C.B}USAGE:{C.RST}
    cTas storage""",
}


# ════════════════════════════════════════════════════════════════
#  HELP SYSTEM
# ════════════════════════════════════════════════════════════════

def show_general_help():
    """Print the main help text shown by ``cTas help``."""
    print(f"""{C.CY}{C.B}
   \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557
   \u2551     cTas v{VERSION}                      \u2551
   \u2551     clienter-tas CLI                  \u2551
   \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d{C.RST}

  {C.W}Tool-Assisted Speedrun Input Recorder, Executor & Storage{C.RST}

  {C.B}COMMANDS:{C.RST}

    {C.G}record{C.RST}      Record frame-by-frame inputs
    {C.G}edit{C.RST}        Edit an existing .tas file
    {C.G}exec{C.RST}        Execute a .tas with countdown timer
    {C.G}timeline{C.RST}    Visual timeline of a .tas file
    {C.G}delete{C.RST}      Delete files
    {C.G}convert{C.RST}     Convert .tas <-> .txt

    {C.G}macros{C.RST}      List available macros
    {C.G}macro{C.RST}       Create / delete / info for macros

    {C.G}push{C.RST}        Copy CWD -> storage (keeps CWD)
    {C.G}pull{C.RST}        Copy storage -> CWD (keeps storage)
    {C.G}commit{C.RST}      Move CWD -> storage (removes CWD)
    {C.G}rollback{C.RST}    Move storage -> CWD (removes storage)
    {C.G}storage{C.RST}     Show storage contents

  {C.B}STORAGE:{C.RST}

    {C.DIM}{STORAGE_ROOT}/{C.RST}
    {C.DIM}\u251c\u2500\u2500 tas/       .tas files{C.RST}
    {C.DIM}\u251c\u2500\u2500 exe/       .bat launchers{C.RST}
    {C.DIM}\u251c\u2500\u2500 sh/        .sh launchers{C.RST}
    {C.DIM}\u2514\u2500\u2500 macros/    Reusable macros{C.RST}

  {C.B}EXAMPLES:{C.RST}

    {C.DIM}# Record{C.RST}
    {C.G}cTas record "0:ENTER" "10:DOWN,ENTER" "30:A,RIGHT"{C.RST}

    {C.DIM}# Edit{C.RST}
    {C.G}cTas edit output.tas 10{C.RST}

    {C.DIM}# Execute{C.RST}
    {C.G}cTas exec output.tas 5 hold{C.RST}

    {C.DIM}# Timeline{C.RST}
    {C.G}cTas timeline output.tas{C.RST}
    {C.G}cTas timeline output.tas --from 0 --to 30 -g{C.RST}

    {C.DIM}# Macros{C.RST}
    {C.G}cTas macro create movement "0:UP" "1:UP" "2:RIGHT"{C.RST}
    {C.G}cTas macro record attack{C.RST}
    {C.G}cTas macros{C.RST}
    {C.G}cTas macro info movement{C.RST}

    {C.DIM}# In a .tas file:{C.RST}
    {C.DIM}#import movement.tas{C.RST}
    {C.DIM}#import attack.tas{C.RST}
    {C.DIM}50:@movement{C.RST}
    {C.DIM}100:@attack{C.RST}

    {C.DIM}# Convert{C.RST}
    {C.G}cTas convert output.tas output.txt{C.RST}

    {C.DIM}# Storage{C.RST}
    {C.G}cTas push output.tas tas{C.RST}
    {C.G}cTas pull output.tas tas{C.RST}
    {C.G}cTas commit output.tas tas{C.RST}
    {C.G}cTas rollback output.tas tas{C.RST}
    {C.G}cTas storage{C.RST}

    {C.DIM}# Help{C.RST}
    {C.G}cTas help{C.RST}
    {C.G}cTas help timeline{C.RST}
    {C.G}cTas help macro{C.RST}
""")


def show_detailed_help(command):
    """Print detailed help for a specific command.

    Args:
        command (str): Command name (e.g., ``'record'``, ``'timeline'``).
    """
    command = command.lower().strip()
    if command in HELP_TOPICS:
        print(HELP_TOPICS[command])
    else:
        err(f"Unknown command: {command}")
        info(f"Available: {', '.join(sorted(HELP_TOPICS.keys()))}")


# ════════════════════════════════════════════════════════════════
#  ARGPARSE CLI DEFINITION
# ════════════════════════════════════════════════════════════════

def create_parser():
    """Build the ``argparse`` parser with all subcommands.

    Returns:
        argparse.ArgumentParser: The fully configured parser.
    """
    parser = argparse.ArgumentParser(
        prog='cTas',
        add_help=False,
        description=f'cTas v{VERSION} - Tool-Assisted Speedrun CLI',
    )
    parser.add_argument(
        '--version', action='version', version=f'cTas v{VERSION}',
    )
    parser.add_argument(
        '-h', '--help', nargs='?', const='__general__', default=None,
    )

    sub = parser.add_subparsers(dest='command')

    # record
    rec = sub.add_parser('record', add_help=False)
    rec.add_argument('-m', '--mode', default='keyboard')
    rec.add_argument('-s', '--save', default='executable')
    rec.add_argument('-o', '--output', default=None)
    rec.add_argument('frames', nargs='*')
    rec.set_defaults(func=cmd_record)

    # edit
    ed = sub.add_parser('edit', add_help=False)
    ed.add_argument('tas_file')
    ed.add_argument('from_frame', type=int, nargs='?', default=0)
    ed.add_argument('to_frame', type=int, nargs='?', default=None)
    ed.add_argument('-s', '--save', default='executable')
    ed.add_argument('-o', '--output', default=None)
    ed.set_defaults(func=cmd_edit)

    # exec
    ex = sub.add_parser('exec', add_help=False)
    ex.add_argument('tas_file')
    ex.add_argument('timer', type=float, nargs='?', default=3.0)
    ex.add_argument('exec_mode', nargs='?', default='tap')
    ex.set_defaults(func=cmd_exec)

    # timeline
    tl = sub.add_parser('timeline', add_help=False)
    tl.add_argument('tas_file')
    tl.add_argument('--from', dest='tl_from', type=int, default=None)
    tl.add_argument('--to', dest='tl_to', type=int, default=None)
    tl.add_argument('-c', '--compact', action='store_true')
    tl.add_argument('-g', '--gaps', action='store_true')
    tl.set_defaults(func=cmd_timeline)

    # delete
    dl = sub.add_parser('delete', add_help=False)
    dl.add_argument('tas_file')
    dl.add_argument('delete_mode', nargs='?', default='tas')
    dl.set_defaults(func=cmd_delete)

    # convert
    cv = sub.add_parser('convert', add_help=False)
    cv.add_argument('input')
    cv.add_argument('output')
    cv.add_argument('convert_mode', nargs='?', default='auto')
    cv.set_defaults(func=cmd_convert)

    # push
    pu = sub.add_parser('push', add_help=False)
    pu.add_argument('file')
    pu.add_argument('folder')
    pu.set_defaults(func=cmd_push)

    # pull
    pl = sub.add_parser('pull', add_help=False)
    pl.add_argument('file')
    pl.add_argument('folder')
    pl.set_defaults(func=cmd_pull)

    # commit
    cm = sub.add_parser('commit', add_help=False)
    cm.add_argument('file')
    cm.add_argument('folder')
    cm.set_defaults(func=cmd_commit)

    # rollback
    rb = sub.add_parser('rollback', add_help=False)
    rb.add_argument('file')
    rb.add_argument('folder')
    rb.set_defaults(func=cmd_rollback)

    # storage
    st = sub.add_parser('storage', add_help=False)
    st.set_defaults(func=cmd_storage)

    # macros
    ml = sub.add_parser('macros', add_help=False)
    ml.set_defaults(func=cmd_macros)

    # macro
    mc = sub.add_parser('macro', add_help=False)
    mc.add_argument('macro_action')
    mc.add_argument('name', nargs='?', default=None)
    mc.add_argument('frames', nargs='*')
    mc.set_defaults(func=lambda a: _dispatch_macro(a))

    # help
    hp = sub.add_parser('help', add_help=False)
    hp.add_argument('topic', nargs='?', default=None)
    hp.set_defaults(
        func=lambda a: show_detailed_help(a.topic)
        if a.topic else show_general_help()
    )

    return parser


# ════════════════════════════════════════════════════════════════
#  MAIN ENTRY POINT
# ════════════════════════════════════════════════════════════════

def main():
    """Main entry point for the cTas CLI.

    Handles argument parsing and command dispatch.

    Special handling:
    - ``--version`` is handled *before* argparse to work around
      silent-fail bugs with ``argparse``'s ``version`` action on
      Anaconda/Windows.
    - ``--help [COMMAND]`` and ``help [COMMAND]`` route to the
      detailed help system.
    - ``SystemExit`` from argparse is caught silently.
    """
    argv = sys.argv[1:]

    # Handle --version BEFORE argparse (Anaconda/Windows compatibility)
    if '--version' in argv:
        sys.stdout.write(f'cTas v{VERSION}\n')
        sys.stdout.flush()
        return

    # Handle --help [command]
    if '--help' in argv or '-h' in argv:
        flag = '--help' if '--help' in argv else '-h'
        idx = argv.index(flag)
        if idx + 1 < len(argv) and argv[idx + 1] in HELP_TOPICS:
            show_detailed_help(argv[idx + 1])
            return
        show_general_help()
        return

    # Handle 'help [command]'
    if argv and argv[0] == 'help':
        if len(argv) >= 2:
            show_detailed_help(argv[1])
        else:
            show_general_help()
        return

    # No arguments: show help
    if not argv:
        show_general_help()
        return

    # Parse and dispatch
    try:
        parser = create_parser()
        args = parser.parse_args(argv)
    except SystemExit:
        # argparse calls sys.exit() on parse errors
        return
    except Exception as e:
        err(f"Parser error: {e}")
        show_general_help()
        return

    if hasattr(args, 'func'):
        try:
            args.func(args)
        except KeyboardInterrupt:
            print(f"\n  {C.DIM}Interrupted.{C.RST}")
        except Exception as e:
            err(str(e))
            sys.exit(1)
    else:
        show_general_help()


if __name__ == '__main__':
    main()
