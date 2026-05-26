#!/usr/bin/env python3
"""
cTas - clienter-tas CLI v4.6
Tool-Assisted Speedrun Input Recorder, Executor, Timeline, Stats, Macros,
Multi-Device Backends & Storage.

Storage: ~/.clienter-tas/{tas, exe, sh, macros}

Commands:
    cTas record [-d DEVICE] [options] [frames...]
    cTas edit FILE [FROM] [TO]
    cTas exec FILE [TIMER] [MODE] [-d DEVICE] [--sync]
    cTas timeline FILE [--from N] [--to N] [-g] [-c]
    cTas stats FILE [--heatmap]
    cTas backends
    cTas recmouse
    cTas delete FILE [MODE]
    cTas convert INPUT OUTPUT [MODE]
    cTas push / pull / commit / rollback
    cTas macros / macro ...
    cTas storage
    cTas help [COMMAND]

Devices:
    keyboard    pynput + pyautogui          (record + execute)
    xinput      Xbox via XInput ctypes      (record, Windows)
    vgamepad    Virtual Xbox 360             (execute, vgamepad lib)
    sdl         SDL2 / pygame               (record, cross-platform)
    vigem       Virtual DualShock 4          (execute, vgamepad lib)
    misto       keyboard + vgamepad mixed    (execute)
"""

import sys
import os

if os.name == 'nt':
    try:
        os.system('')
    except Exception:
        pass

import argparse
import ctypes
import datetime
import re
import shutil
import stat
import struct
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

VERSION = "4.6"


# ════════════════════════════════════════════════════════════════
#  ANSI COLORS
# ════════════════════════════════════════════════════════════════

class C:
    RST = "\033[0m"
    B   = "\033[1m"
    DIM = "\033[2m"
    G   = "\033[32m"
    CY  = "\033[36m"
    Y   = "\033[33m"
    RD  = "\033[31m"
    M   = "\033[35m"
    W   = "\033[97m"


def ok(msg):
    print(f"  {C.G}\u2713 {msg}{C.RST}")


def err(msg):
    print(f"  {C.RD}\u2717 {msg}{C.RST}")


def info(msg):
    print(f"  {C.CY}{msg}{C.RST}")


def warn(msg):
    print(f"  {C.Y}\u26a0 {msg}{C.RST}")


# ════════════════════════════════════════════════════════════════
#  HOME & STORAGE
# ════════════════════════════════════════════════════════════════

def get_home():
    try:
        h = Path.home()
        if h.exists():
            return h
    except Exception:
        pass
    if os.name == 'nt':
        env = os.environ.get('USERPROFILE') or os.environ.get('HOME')
        if env:
            return Path(env)
        return Path(os.environ.get('HOMEDRIVE', 'C:')
                     + os.environ.get('HOMEPATH', '\\Users\\Default'))
    return Path(os.path.expanduser('~'))


HOME = Path(os.environ.get('CTAS_HOME', '')) if os.environ.get('CTAS_HOME') else get_home()
STORAGE_ROOT   = HOME / ".clienter-tas"
STORAGE_TAS    = STORAGE_ROOT / "tas"
STORAGE_EXE    = STORAGE_ROOT / "exe"
STORAGE_SH     = STORAGE_ROOT / "sh"
STORAGE_MACROS = STORAGE_ROOT / "macros"


def ensure_storage():
    for f in (STORAGE_TAS, STORAGE_EXE, STORAGE_SH, STORAGE_MACROS):
        try:
            f.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
    return STORAGE_ROOT.exists()


def get_storage_path(name):
    n = name.lower().strip().lstrip('.')
    if n in ("tas",):                     return STORAGE_TAS
    if n in ("exe", "bat", "executable"): return STORAGE_EXE
    if n in ("sh", "shell", "bash"):      return STORAGE_SH
    if n in ("macros", "macro"):          return STORAGE_MACROS
    return None


def list_storage():
    ensure_storage()
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Storage: {STORAGE_ROOT} \u2550\u2550\u2550{C.RST}\n")
    for label, path in [("tas", STORAGE_TAS), ("exe", STORAGE_EXE),
                        ("sh", STORAGE_SH), ("macros", STORAGE_MACROS)]:
        if not path.exists():
            print(f"  {C.RD}{label}/{C.RST}  {C.DIM}(does not exist){C.RST}\n")
            continue
        files = sorted(f for f in path.iterdir() if f.is_file())
        print(f"  {C.G}{C.B}{label}/{C.RST}  {C.DIM}({len(files)} file{'s' if len(files)!=1 else ''}){C.RST}")
        for f in files:
            s = f.stat().st_size
            sz = f"{s} B" if s < 1024 else f"{s/1024:.1f} KB" if s < 1024**2 else f"{s/1024**2:.1f} MB"
            print(f"    {C.W}{f.name:<35} {C.DIM}{sz}{C.RST}")
        if not files:
            print(f"    {C.DIM}(empty){C.RST}")
        print()


def find_python():
    for cmd in ("python3", "python", "py"):
        try:
            flags = 0x08000000 if os.name == 'nt' else 0
            r = subprocess.run([cmd, "-c", "import sys;print(sys.executable)"],
                               capture_output=True, text=True, timeout=5, creationflags=flags)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    return sys.executable


PYTHON = find_python()


# ════════════════════════════════════════════════════════════════
#  TAS DATA MODEL
# ════════════════════════════════════════════════════════════════

class TasData:
    def __init__(self):
        self.input_method = "keyboard"
        self.created = datetime.datetime.now().isoformat(timespec='seconds')
        self.total_frames = 0
        self.rerecords = 0
        self.frames = {}
        self.macros = {}
        self.imports = []
        self._user_saved = False

    def set_frame(self, n, buttons):
        if buttons:
            self.frames[n] = list(buttons)
        elif n in self.frames:
            del self.frames[n]

    def get_frame(self, n):
        return self.frames.get(n, [])

    def resolve_macros(self):
        resolved = {}
        for fn, buttons in self.frames.items():
            macro_refs = [b for b in buttons if b.startswith('@')]
            normal = [b for b in buttons if not b.startswith('@')]
            if normal:
                resolved[fn] = list(normal)
            for ref in macro_refs:
                mn = ref[1:]
                if mn not in self.macros:
                    warn(f"Macro not defined: @{mn}"); continue
                mf = self.macros[mn]
                if not mf: continue
                base = min(mf.keys())
                for mfr, mb in mf.items():
                    t = fn + (mfr - base)
                    if t in resolved:
                        s = set(resolved[t]); s.update(mb); resolved[t] = sorted(s)
                    else:
                        resolved[t] = list(mb)
        return resolved

    def has_macros(self):
        return any(b.startswith('@') for buttons in self.frames.values() for b in buttons)

    def save_simple(self, path, to_storage=True):
        dest = (STORAGE_TAS / os.path.basename(path)) if to_storage else Path(path)
        if to_storage: ensure_storage()
        with open(dest, 'w', encoding='utf-8') as f:
            self._write_header(f)
            for imp in self.imports:
                f.write(f"#import {imp}\n")
            if self.imports: f.write("#\n")
            for n in sorted(self.frames):
                f.write(f"{n}:{','.join(self.frames[n])}\n")
        ok(str(dest))

    def save_executable(self, path, to_storage=True):
        if to_storage:
            ensure_storage()
            tas_d = STORAGE_TAS / os.path.basename(path)
            bat_d = STORAGE_EXE / (os.path.basename(path) + ".bat")
            sh_d  = STORAGE_SH  / (os.path.basename(path) + ".sh")
            tas_a = tas_d.resolve()
        else:
            tas_d = Path(path); bat_d = Path(path+".bat"); sh_d = Path(path+".sh")
            tas_a = tas_d.resolve()
        if self.has_macros():
            if self.macros: resolved = self.resolve_macros()
            else:
                warn("@refs exist but macros not loaded. Use 'import FILENAME.tas'.")
                self.save_simple(path, to_storage); return
        else:
            resolved = self.frames
        fd = '\n'.join(f"{n}:{','.join(resolved[n])}" for n in sorted(resolved))
        script = EXEC_HEADER + f'_FD = """\\\n{fd}\n"""\n' + EXEC_FOOTER
        with open(tas_d, 'w', encoding='utf-8', newline='\n') as f: f.write(script)
        if os.name != 'nt':
            s = os.stat(tas_d); os.chmod(tas_d, s.st_mode|stat.S_IXUSR|stat.S_IXGRP|stat.S_IXOTH)
        pe = PYTHON.replace("/","\\"); tw = str(tas_a).replace("/","\\")
        with open(bat_d, 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(f'@echo off\n"{pe}" "{tw}" %*\n')
        with open(sh_d, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'#!/bin/bash\n"{PYTHON}" "{tas_a}" "$@"\n')
        if os.name != 'nt':
            s = os.stat(sh_d); os.chmod(sh_d, s.st_mode|stat.S_IXUSR|stat.S_IXGRP|stat.S_IXOTH)
        bn = os.path.basename(path)
        if to_storage:
            ok(f"{bn} -> {STORAGE_TAS}"); ok(f"{bn}.bat -> {STORAGE_EXE}"); ok(f"{bn}.sh -> {STORAGE_SH}")
            print(); info(f"Run: python {STORAGE_TAS / bn} 3")
        else:
            ok(f"{bn} + {bn}.bat + {bn}.sh")

    def _write_header(self, fh):
        fh.write(f"#clienter-tas v{VERSION}\n#input:{self.input_method}\n")
        fh.write(f"#created:{self.created}\n#total_frames:{self.total_frames}\n")
        fh.write(f"#rerecords:{self.rerecords}\n")

    @classmethod
    def load(cls, path, _depth=0):
        if _depth > 5: warn(f"Import nesting limit: {path}"); return cls()
        data = cls()
        with open(path, 'r', encoding='utf-8') as f:
            in_doc = False
            for line in f:
                s = line.strip()
                if s.startswith('"""') or s.startswith("'''"):
                    if in_doc: in_doc = False; continue
                    in_doc = True
                    if s.count('"""') >= 2 or s.count("'''") >= 2: in_doc = False
                    continue
                if in_doc:
                    if s.startswith('#') or (':' in s and s[:1].isdigit()): data._parse_line(s, _depth)
                    continue
                if s.startswith('#') or (':' in s and s[:1].isdigit()): data._parse_line(s, _depth)
        return data

    def _parse_line(self, line, _depth=0):
        line = line.strip()
        if not line: return
        if line.startswith('#'):
            c = line[1:]
            if c.startswith('import'):
                p = c.split(None, 1)
                if len(p) >= 2: self._load_macro(p[1].strip(), _depth)
                return
            if ':' in c:
                k, v = c.split(':', 1); k, v = k.strip(), v.strip()
                if k == 'input': self.input_method = v
                elif k == 'created': self.created = v
                elif k == 'total_frames':
                    try: self.total_frames = int(v)
                    except: pass
                elif k == 'rerecords':
                    try: self.rerecords = int(v)
                    except: pass
        elif ':' in line:
            p = line.split(':', 1)
            try:
                n = int(p[0]); bs = parse_button_string(p[1].strip())
                if bs: self.frames[n] = bs
                self.total_frames = max(self.total_frames, n + 1)
            except: pass

    def _load_macro(self, mf, _depth):
        mn = Path(mf).stem
        names = [mf + '.tas', mf] if not mf.endswith('.tas') else [mf]
        dirs = [Path('.'), STORAGE_MACROS, STORAGE_TAS]
        if os.path.dirname(mf): dirs = [Path(os.path.dirname(mf))]
        mp = None
        for d in dirs:
            for n in names:
                c = d / n
                if c.exists(): mp = c; break
            if mp: break
        if mp is None: warn(f"Macro file not found: {mf}"); return
        md = TasData.load(str(mp), _depth=_depth+1)
        if not md.frames: warn(f"Macro empty: {mf}"); return
        if md.has_macros(): md.frames = md.resolve_macros()
        self.macros[mn] = md.frames
        if mf not in self.imports: self.imports.append(mf)

    @staticmethod
    def list_macros():
        ensure_storage(); results = []
        if not STORAGE_MACROS.exists(): return results
        for f in sorted(STORAGE_MACROS.iterdir()):
            if f.is_file() and f.suffix == '.tas':
                try:
                    d = TasData.load(str(f))
                    results.append((f.stem, f, {'frames': len(d.frames), 'input': d.input_method, 'size': f.stat().st_size}))
                except:
                    results.append((f.stem, f, {'frames': 0, 'input': '?', 'size': 0}))
        return results


# ════════════════════════════════════════════════════════════════
#  EXECUTOR TEMPLATE (embedded in standalone .tas files)
# ════════════════════════════════════════════════════════════════

EXEC_HEADER = """\
#!/usr/bin/env python3
import sys,time,subprocess
try:
 from pynput.keyboard import Controller as _KB,Key
except ImportError:
 print("\\n  Installing pynput...");subprocess.check_call([sys.executable,"-m","pip","install","pynput","-q"])
 from pynput.keyboard import Controller as _KB,Key
try:
 import pyautogui as _PG;_PG.FAILSAFE=False;_PG.PAUSE=0
except ImportError:
 print("\\n  Installing pyautogui...");subprocess.check_call([sys.executable,"-m","pip","install","pyautogui","-q"])
 import pyautogui as _PG;_PG.FAILSAFE=False;_PG.PAUSE=0
_KM={'UP':Key.up,'DOWN':Key.down,'LEFT':Key.left,'RIGHT':Key.right,'ENTER':Key.enter,'SPACE':Key.space,'ESC':Key.esc,'SHIFT':Key.shift,'LSHIFT':Key.shift_l,'RSHIFT':Key.shift_r,'CTRL':Key.ctrl,'LCTRL':Key.ctrl_l,'RCTRL':Key.ctrl_r,'ALT':Key.alt,'LALT':Key.alt_l,'RALT':Key.alt_r,'TAB':Key.tab,'BACKSPACE':Key.backspace,'DELETE':Key.delete,'INSERT':Key.insert,'CAPSLOCK':Key.caps_lock,'HOME':Key.home,'END':Key.end,'PAGEUP':Key.page_up,'PAGEDOWN':Key.page_down}
for _i in range(1,13):_KM[f'F{_i}']=getattr(Key,f'f{_i}')
_MM={'MOUSE1':'left','MOUSE2':'right','MOUSE3':'middle'}
"""

EXEC_FOOTER = """\
def _pb(s):
 r=[];c="";d=0
 for ch in s:
  if ch=='(':d+=1;c+=ch
  elif ch==')':d-=1;c+=ch
  elif ch==','and d==0:
   if c.strip():r.append(c.strip());c=""
  else:c+=ch
 if c.strip():r.append(c.strip())
 return r
def _pa(t):
 f={}
 for l in t.strip().split('\\n'):
  l=l.strip()
  if not l or l.startswith('#'):continue
  if ':' in l:
   p=l.split(':',1)
   try:n=int(p[0]);bs=_pb(p[1]);f[n]=bs if bs else f.get(n)
   except:pass
 return {k:v for k,v in f.items() if v}
def _mm(b):
 try:
  i=b.index('(')+1;j=b.rindex(')');p=b[i:j].split(',')
  if len(p)==2:_PG.moveTo(int(p[0].strip()),int(p[1].strip()))
 except Exception as e:print(f'  Move err: {e}')
def _pw(t):
 while True:
  r=t-time.perf_counter()
  if r<=0:return
  if r>0.004:time.sleep(r-0.002)
def main():
 timer=3.0;mode="tap";sync=False
 for a in sys.argv[1:]:
  al=a.lower()
  if al in("tap","hold"):mode=al
  elif al=="sync":sync=True
  else:
   try:timer=float(a)
   except:pass
 frames=_pa(_FD)
 if not frames:print('  No frames.');return
 mf=max(frames.keys());ms=mode+("+sync" if sync else "")
 print(f'\\n  cTas executor v4.6\\n  Frames:{len(frames)} | Duration:{mf/60:.2f}s | Mode:{ms}')
 if sync:print(f'  Timing: deterministic')
 if timer>0:
  print(f'\\n  Switch to the game window!\\n');t0=time.perf_counter()
  while True:
   rem=max(0,timer-(time.perf_counter()-t0));pct=1-(rem/timer) if timer>0 else 1
   fl=int(30*pct);print(f'\\r  {chr(9608)*fl}{chr(9617)*(30-fl)} {rem:5.1f}s',end='',flush=True)
   if rem<=0:break
   time.sleep(0.05)
  print(f'\\n\\n  Executing ({ms})...\\n')
 fd=1.0/60.0;kb=_KB();total=0;t0=time.perf_counter();drifts=[]
 def _do(cur):
  nonlocal total;kl=[];ml=[];sl=[]
  for b in cur:
   u=b.upper()
   if u.startswith('MOUSEMOVE('):_mm(b)
   elif u=='MWHEELUP':sl.append(1)
   elif u=='MWHEELDOWN':sl.append(-1)
   elif u in _MM:ml.append(_MM[u])
   elif u in _KM:kl.append(_KM[u])
   else:kl.append(b)
  for k in kl:
   try:kb.press(k)
   except:pass
  for b in ml:
   try:_PG.mouseDown(button=b)
   except:pass
  for s in sl:_PG.scroll(s)
  total+=len(cur);return kl,ml
 def _re(kl,ml):
  for k in kl:
   try:kb.release(k)
   except:pass
  for b in ml:
   try:_PG.mouseUp(button=b)
   except:pass
 if sync:
  if mode=="hold":
   pk=[];pm=[]
   for fr in range(mf+1):
    _pw(t0+fr*fd);cur=frames.get(fr,[])
    if set(cur)!=set(frames.get(fr-1,[])): _re(pk,pm);pk,pm=_do(cur)
    a=time.perf_counter()-t0;d=(a-fr*fd)*1000;drifts.append(abs(d))
    if cur:print(f'  [{a:7.3f}s] Frame {fr:6d}  [{",".join(sorted(cur))}]  {d:+.2f}ms')
   _re(pk,pm)
  else:
   for fr in range(mf+1):
    _pw(t0+fr*fd);cur=frames.get(fr,[]);kl,ml=_do(cur)
    a=time.perf_counter()-t0;d=(a-fr*fd)*1000;drifts.append(abs(d))
    if cur:print(f'  [{a:7.3f}s] Frame {fr:6d}  [{",".join(sorted(cur))}]  {d:+.2f}ms')
    _re(kl,ml)
 else:
  if mode=="hold":
   pk=[];pm=[]
   for fr in range(mf+1):
    fs=time.perf_counter();cur=frames.get(fr,[])
    if set(cur)!=set(frames.get(fr-1,[])): _re(pk,pm);pk,pm=_do(cur)
    if cur:el=time.perf_counter()-t0;print(f'  [{el:7.3f}s] Frame {fr:6d}  [{",".join(sorted(cur))}]')
    _pw(fs+fd)
   _re(pk,pm)
  else:
   for fr in range(mf+1):
    fs=time.perf_counter();cur=frames.get(fr,[]);kl,ml=_do(cur)
    if cur:el=time.perf_counter()-t0;print(f'  [{el:7.3f}s] Frame {fr:6d}  [{",".join(sorted(cur))}]')
    _pw(fs+fd);_re(kl,ml)
 tt=time.perf_counter()-t0
 print(f'\\n  Done! {total} inputs in {tt:.2f}s')
 if drifts:
  avg=sum(drifts)/len(drifts);mx=max(drifts);late=sum(1 for d in drifts if d>1.0)
  print(f'  Timing: avg={avg:.3f}ms max={mx:.3f}ms late={late}')
if __name__=='__main__':
 try:main()
 except KeyboardInterrupt:print('\\n  Interrupted.')
"""


# ════════════════════════════════════════════════════════════════
#  UTILITY FUNCTIONS
# ════════════════════════════════════════════════════════════════

def parse_button_string(btn_str):
    r = []; c = ""; d = 0
    for ch in btn_str:
        if ch == '(':    d += 1; c += ch
        elif ch == ')':  d -= 1; c += ch
        elif ch == ',' and d == 0:
            t = c.strip()
            if t: r.append(t)
            c = ""
        else: c += ch
    t = c.strip()
    if t: r.append(t)
    return r


def validate(raw):
    raw = raw.strip()
    if not raw: return []
    raw = raw.replace('+', ' ')
    mp = {}; cnt = [0]
    def prot(m):
        ph = f"\x00MM{cnt[0]}\x00"; mp[ph] = m.group(0); cnt[0] += 1; return ph
    rp = re.sub(r'MOUSEMOVE\s*$$[^)]*$$', prot, raw, flags=re.IGNORECASE)
    rp = rp.replace(',', ' ')
    r = []; seen = []
    for tok in rp.split():
        tok = tok.strip()
        if not tok: continue
        if tok.startswith('\\'): tok = tok[1:]
        if not tok: continue
        for ph, orig in mp.items():
            if ph in tok: tok = tok.replace(ph, orig)
        u = tok.upper()
        if u in seen: continue
        seen.append(u); r.append(tok)
    return r


def parse_inline_frames(strings):
    data = TasData()
    for s in strings:
        if ':' not in s: continue
        p = s.split(':', 1)
        try:
            n = int(p[0]); bs = parse_button_string(p[1])
            if bs: data.frames[n] = bs
            data.total_frames = max(data.total_frames, n + 1)
        except: warn(f"Ignored: {s}")
    return data


def resolve_tas_path(filename):
    if os.path.exists(filename): return filename
    alt = STORAGE_TAS / filename
    if alt.exists(): return str(alt)
    if not filename.endswith('.tas'):
        alt = STORAGE_TAS / (filename + '.tas')
        if alt.exists(): return str(alt)
        if os.path.exists(filename + '.tas'): return filename + '.tas'
    return None


# ── Controller button classification ───────────────────────────

CTRL_DIGITAL = {'A', 'B', 'X', 'Y', 'LB', 'RB', 'LS', 'RS',
                'BACK', 'START', 'GUIDE',
                'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT'}
CTRL_ANALOG_PREFIXES = ('LSTICK(', 'RSTICK(', 'LT(', 'RT(')
CTRL_TRIGGERS = {'LT', 'RT'}


def is_controller_button(btn):
    u = btn.upper()
    if u in CTRL_DIGITAL or u in CTRL_TRIGGERS: return True
    return u.startswith(CTRL_ANALOG_PREFIXES)


# ════════════════════════════════════════════════════════════════
#  INPUT BACKEND SYSTEM
# ════════════════════════════════════════════════════════════════

class InputBackend(ABC):
    """Abstract base for all input backends."""
    NAME = "base"
    DESCRIPTION = ""
    CAN_RECORD = False
    CAN_EXECUTE = False

    def is_available(self):
        return False

    def install_hint(self):
        return ""

    def get_capabilities(self):
        return []

    # ── Recording ──
    def poll(self):
        """Return dict: {'buttons': set, 'sticks': {'LSTICK':(x,y),...}, 'triggers': {'LT':v,...}}"""
        return {'buttons': set(), 'sticks': {}, 'triggers': {}}

    # ── Execution ──
    def execute_frame(self, buttons):
        """Execute a list of buttons. Returns (released_data,)."""
        return (None,)

    def release_frame(self, data):
        """Release what execute_frame held."""
        pass

    def reset(self):
        """Reset controller to neutral."""
        pass

    def cleanup(self):
        pass


# ── Keyboard Backend ───────────────────────────────────────────

class KeyboardBackend(InputBackend):
    NAME = "keyboard"
    DESCRIPTION = "Keyboard + mouse via pynput + pyautogui"
    CAN_RECORD = True
    CAN_EXECUTE = True

    KEY_MAP = {
        'UP': 'Key.up', 'DOWN': 'Key.down', 'LEFT': 'Key.left', 'RIGHT': 'Key.right',
        'ENTER': 'Key.enter', 'SPACE': 'Key.space', 'ESC': 'Key.esc',
        'SHIFT': 'Key.shift', 'LSHIFT': 'Key.shift_l', 'RSHIFT': 'Key.shift_r',
        'CTRL': 'Key.ctrl', 'LCTRL': 'Key.ctrl_l', 'RCTRL': 'Key.ctrl_r',
        'ALT': 'Key.alt', 'LALT': 'Key.alt_l', 'RALT': 'Key.alt_r',
        'TAB': 'Key.tab', 'BACKSPACE': 'Key.backspace', 'DELETE': 'Key.delete',
        'INSERT': 'Key.insert', 'CAPSLOCK': 'Key.caps_lock',
        'HOME': 'Key.home', 'END': 'Key.end',
        'PAGEUP': 'Key.page_up', 'PAGEDOWN': 'Key.page_down',
    }
    MOUSE_MAP = {'MOUSE1': 'left', 'MOUSE2': 'right', 'MOUSE3': 'middle'}

    def __init__(self):
        self._kb = None
        self._pga = None
        self._key_map = {}
        self._ready = False

    def is_available(self):
        try:
            from pynput.keyboard import Controller, Key
            import pyautogui
            return True
        except ImportError:
            return False

    def install_hint(self):
        return "pip install pynput pyautogui"

    def _ensure(self):
        if self._ready: return True
        try:
            from pynput.keyboard import Controller, Key
            import pyautogui as pga
            pga.FAILSAFE = False; pga.PAUSE = 0
            self._kb = Controller()
            self._pga = pga
            km = {}
            for name, attr in self.KEY_MAP.items():
                parts = attr.split('.')
                km[name] = getattr(Key, parts[1])
            for i in range(1, 13):
                km[f'F{i}'] = getattr(Key, f'f{i}')
            self._key_map = km
            self._ready = True
            return True
        except Exception:
            return False

    def get_capabilities(self):
        return ['keyboard', 'mouse', 'MOUSEMOVE', 'MWHEELUP', 'MWHEELDOWN']

    def execute_frame(self, buttons):
        if not self._ensure(): return (None,)
        kb_list = []; ms_list = []; scroll_list = []
        for btn in buttons:
            u = btn.upper()
            if u.startswith('MOUSEMOVE('):
                try:
                    inner = btn[btn.index('(')+1:btn.rindex(')')]
                    p = inner.split(',')
                    if len(p) == 2: self._pga.moveTo(int(p[0].strip()), int(p[1].strip()))
                except Exception as e: print(f"  Move err: {e}")
            elif u == 'MWHEELUP': scroll_list.append(1)
            elif u == 'MWHEELDOWN': scroll_list.append(-1)
            elif u in self.MOUSE_MAP: ms_list.append(self.MOUSE_MAP[u])
            elif u in self._key_map: kb_list.append(self._key_map[u])
            else: kb_list.append(btn)
        for k in kb_list:
            try: self._kb.press(k)
            except: pass
        for b in ms_list:
            try: self._pga.mouseDown(button=b)
            except: pass
        for s in scroll_list: self._pga.scroll(s)
        return (kb_list, ms_list)

    def release_frame(self, data):
        if not self._ready or data is None: return
        kb_list, ms_list = data
        for k in kb_list:
            try: self._kb.release(k)
            except: pass
        for b in ms_list:
            try: self._pga.mouseUp(button=b)
            except: pass

    def get_mouse_position(self):
        if not self._ensure(): return (0, 0)
        try:
            x, y = self._pga.position()
            return (int(x), int(y))
        except: return (0, 0)

    def cleanup(self):
        self._ready = False


# ── XInput Backend (Windows) ───────────────────────────────────

class XInputBackend(InputBackend):
    NAME = "xinput"
    DESCRIPTION = "Xbox controller via XInput (Windows, recording)"
    CAN_RECORD = True
    CAN_EXECUTE = False

    XINPUT_BUTTONS = {
        'DPAD_UP': 0x0001, 'DPAD_DOWN': 0x0002,
        'DPAD_LEFT': 0x0004, 'DPAD_RIGHT': 0x0008,
        'START': 0x0010, 'BACK': 0x0020,
        'LS': 0x0040, 'RS': 0x0080,
        'LB': 0x0100, 'RB': 0x0200,
        'GUIDE': 0x0400,
        'A': 0x1000, 'B': 0x2000, 'X': 0x4000, 'Y': 0x8000,
    }

    def __init__(self):
        self._lib = None
        self._state = None
        self._available = False
        self._cid = 0
        if os.name == 'nt':
            try:
                self._lib = ctypes.windll.xinput
                self._state = _XINPUT_STATE()
                self._available = True
            except: pass

    def is_available(self):
        if not self._available: return False
        r = self._lib.XInputGetState(self._cid, ctypes.byref(self._state))
        return r == 0

    def install_hint(self):
        return "Connect an Xbox controller (Windows only)"

    def get_capabilities(self):
        return ['A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT',
                'LS', 'RS', 'BACK', 'START', 'GUIDE',
                'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT',
                'LSTICK(x,y)', 'RSTICK(x,y)']

    def poll(self):
        r = self._lib.XInputGetState(self._cid, ctypes.byref(self._state))
        if r != 0: return None
        gp = self._state.Gamepad
        buttons = set()
        for name, flag in self.XINPUT_BUTTONS.items():
            if gp.wButtons & flag: buttons.add(name)
        sticks = {}
        lx = max(-1.0, min(1.0, gp.sThumbLX / 32767.0))
        ly = max(-1.0, min(1.0, gp.sThumbLY / 32767.0))
        rx = max(-1.0, min(1.0, gp.sThumbRX / 32767.0))
        ry = max(-1.0, min(1.0, gp.sThumbRY / 32767.0))
        if abs(lx) > 0.15 or abs(ly) > 0.15:
            sticks['LSTICK'] = (round(lx, 3), round(ly, 3))
        if abs(rx) > 0.15 or abs(ry) > 0.15:
            sticks['RSTICK'] = (round(rx, 3), round(ry, 3))
        triggers = {}
        lt = gp.bLeftTrigger / 255.0
        rt = gp.bRightTrigger / 255.0
        if lt > 0.1: triggers['LT'] = round(lt, 3)
        if rt > 0.1: triggers['RT'] = round(rt, 3)
        return {'buttons': buttons, 'sticks': sticks, 'triggers': triggers}


# XInput ctypes structures (Windows only)
if os.name == 'nt':
    class _XINPUT_GAMEPAD(ctypes.Structure):
        _fields_ = [
            ("wButtons", ctypes.c_ushort),
            ("bLeftTrigger", ctypes.c_ubyte),
            ("bRightTrigger", ctypes.c_ubyte),
            ("sThumbLX", ctypes.c_short),
            ("sThumbLY", ctypes.c_short),
            ("sThumbRX", ctypes.c_short),
            ("sThumbRY", ctypes.c_short),
        ]

    class _XINPUT_STATE(ctypes.Structure):
        _fields_ = [
            ("dwPacketNumber", ctypes.c_ulong),
            ("Gamepad", _XINPUT_GAMEPAD),
        ]

    class _XINPUT_VIBRATION(ctypes.Structure):
        _fields_ = [
            ("wLeftMotorSpeed", ctypes.c_ushort),
            ("wRightMotorSpeed", ctypes.c_ushort),
        ]


# ── VGamepad Backend (Virtual Xbox 360) ────────────────────────

class VGamepadBackend(InputBackend):
    NAME = "vgamepad"
    DESCRIPTION = "Virtual Xbox 360 controller via vgamepad library"
    CAN_RECORD = False
    CAN_EXECUTE = True

    def __init__(self):
        self._gp = None
        self._vg = None
        self._btn_map = {}

    def is_available(self):
        try:
            import vgamepad as vg
            return True
        except ImportError:
            return False

    def install_hint(self):
        return "pip install vgamepad && install ViGEmBus driver"

    def _ensure(self):
        if self._gp: return True
        try:
            import vgamepad as vg
            self._vg = vg
            self._gp = vg.VX360Gamepad()
            self._btn_map = {
                'A': vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
                'B': vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                'X': vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                'Y': vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
                'LB': vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
                'RB': vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
                'BACK': vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
                'START': vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
                'LS': vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
                'RS': vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
                'DPAD_UP': vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
                'DPAD_DOWN': vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
                'DPAD_LEFT': vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
                'DPAD_RIGHT': vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
                'GUIDE': vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
            }
            return True
        except: return False

    def get_capabilities(self):
        return list(self.XINPUT_BUTTONS.keys()) if hasattr(self, 'XINPUT_BUTTONS') else list(CTRL_DIGITAL) + ['LSTICK(x,y)', 'RSTICK(x,y)', 'LT(v)', 'RT(v)']

    def _parse_analog(self, btn):
        u = btn.upper()
        if u.startswith('LSTICK('):
            inner = btn[btn.index('(')+1:btn.rindex(')')].split(',')
            if len(inner) == 2:
                self._gp.left_joystick_float(x_value_float=float(inner[0].strip()),
                                              y_value_float=float(inner[1].strip()))
        elif u.startswith('RSTICK('):
            inner = btn[btn.index('(')+1:btn.rindex(')')].split(',')
            if len(inner) == 2:
                self._gp.right_joystick_float(x_value_float=float(inner[0].strip()),
                                               y_value_float=float(inner[1].strip()))
        elif u.startswith('LT('):
            inner = btn[btn.index('(')+1:btn.rindex(')')]
            self._gp.left_trigger_float(value_float=float(inner.strip()))
        elif u == 'LT':
            self._gp.left_trigger_float(value_float=1.0)
        elif u.startswith('RT('):
            inner = btn[btn.index('(')+1:btn.rindex(')')]
            self._gp.right_trigger_float(value_float=float(inner.strip()))
        elif u == 'RT':
            self._gp.right_trigger_float(value_float=1.0)

    def execute_frame(self, buttons):
        if not self._ensure(): return (None,)
        pressed = []
        for btn in buttons:
            u = btn.upper()
            if u in self._btn_map:
                self._gp.press_button(button=self._btn_map[u])
                pressed.append(u)
            elif u.startswith(('LSTICK(', 'RSTICK(', 'LT(', 'RT(')) or u in ('LT', 'RT'):
                self._parse_analog(btn)
        self._gp.update()
        return (pressed,)

    def release_frame(self, data):
        if not self._gp or data is None: return
        pressed = data
        for btn in pressed:
            if btn in self._btn_map:
                self._gp.release_button(button=self._btn_map[btn])
        self._gp.left_joystick_float(0.0, 0.0)
        self._gp.right_joystick_float(0.0, 0.0)
        self._gp.left_trigger_float(0.0)
        self._gp.right_trigger_float(0.0)
        self._gp.update()

    def reset(self):
        if self._gp:
            self._gp.reset()
            self._gp.update()

    def cleanup(self):
        if self._gp:
            try: self._gp.reset(); self._gp.update()
            except: pass
            self._gp = None


# ── SDL Backend (pygame) ───────────────────────────────────────

class SDLBackend(InputBackend):
    NAME = "sdl"
    DESCRIPTION = "Controller input via SDL2 / pygame"
    CAN_RECORD = True
    CAN_EXECUTE = False

    BUTTON_MAP = {
        0: 'A', 1: 'B', 2: 'X', 3: 'Y',
        4: 'LB', 5: 'RB',
        6: 'BACK', 7: 'START',
        9: 'LS', 10: 'RS',
    }
    AXIS_MAP = {
        0: ('LSTICK', 'x'), 1: ('LSTICK', 'y'),
        2: ('LT', None), 3: ('RSTICK', 'x'), 4: ('RSTICK', 'y'), 5: ('RT', None),
    }

    def __init__(self):
        self._joy = None
        self._pg = None

    def is_available(self):
        try:
            import pygame
            return True
        except ImportError:
            return False

    def install_hint(self):
        return "pip install pygame"

    def _ensure(self):
        if self._joy: return True
        try:
            import pygame
            self._pg = pygame
            pygame.init()
            pygame.joystick.init()
            if pygame.joystick.get_count() == 0: return False
            self._joy = pygame.joystick.Joystick(0)
            self._joy.init()
            return True
        except: return False

    def get_capabilities(self):
        return ['A', 'B', 'X', 'Y', 'LB', 'RB', 'BACK', 'START',
                'LS', 'RS', 'DPAD_UP', 'DPAD_DOWN', 'DPAD_LEFT', 'DPAD_RIGHT',
                'LSTICK(x,y)', 'RSTICK(x,y)', 'LT(v)', 'RT(v)']

    def poll(self):
        if not self._ensure(): return None
        self._pg.event.pump()
        buttons = set()
        for i in range(self._joy.get_numbuttons()):
            if self._joy.get_button(i):
                name = self.BUTTON_MAP.get(i, f'B{i}')
                buttons.add(name)
        # Hat (DPad)
        for h in range(self._joy.get_numhats()):
            hx, hy = self._joy.get_hat(h)
            if hy > 0: buttons.add('DPAD_UP')
            if hy < 0: buttons.add('DPAD_DOWN')
            if hx < 0: buttons.add('DPAD_LEFT')
            if hx > 0: buttons.add('DPAD_RIGHT')
        sticks = {}; triggers = {}
        axes = []
        for i in range(self._joy.get_numaxes()):
            axes.append(self._joy.get_axis(i))
        if len(axes) >= 2:
            lx, ly = axes[0], axes[1]
            if abs(lx) > 0.15 or abs(ly) > 0.15:
                sticks['LSTICK'] = (round(lx, 3), round(ly, 3))
        if len(axes) >= 5:
            rx, ry = axes[3], axes[4]
            if abs(rx) > 0.15 or abs(ry) > 0.15:
                sticks['RSTICK'] = (round(rx, 3), round(ry, 3))
        if len(axes) >= 3:
            lt = (axes[2] + 1.0) / 2.0  # -1..1 -> 0..1
            if lt > 0.1: triggers['LT'] = round(lt, 3)
        if len(axes) >= 6:
            rt = (axes[5] + 1.0) / 2.0
            if rt > 0.1: triggers['RT'] = round(rt, 3)
        return {'buttons': buttons, 'sticks': sticks, 'triggers': triggers}


# ── ViGEm Backend (Virtual DualShock 4) ────────────────────────

class ViGEmBackend(InputBackend):
    NAME = "vigem"
    DESCRIPTION = "Virtual DualShock 4 controller via ViGEmBus"
    CAN_RECORD = False
    CAN_EXECUTE = True

    def __init__(self):
        self._gp = None
        self._vg = None
        self._btn_map = {}
        self._dpad_map = {}

    def is_available(self):
        try:
            import vgamepad as vg
            return True
        except ImportError:
            return False

    def install_hint(self):
        return "pip install vgamepad && install ViGEmBus driver"

    def _ensure(self):
        if self._gp: return True
        try:
            import vgamepad as vg
            self._vg = vg
            self._gp = vg.VDS4Gamepad()
            self._btn_map = {
                'A': vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
                'B': vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
                'X': vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
                'Y': vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
                'LB': vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
                'RB': vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
                'BACK': vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
                'START': vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
                'LS': vg.DS4_BUTTONS.DS4_BUTTON_THUMB_LEFT,
                'RS': vg.DS4_BUTTONS.DS4_BUTTON_THUMB_RIGHT,
            }
            self._dpad_map = {
                'DPAD_UP': vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTH,
                'DPAD_DOWN': vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTH,
                'DPAD_LEFT': vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_WEST,
                'DPAD_RIGHT': vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_EAST,
            }
            return True
        except: return False

    def execute_frame(self, buttons):
        if not self._ensure(): return (None,)
        pressed = []; dpad_dirs = []
        for btn in buttons:
            u = btn.upper()
            if u in self._btn_map:
                self._gp.press_button(button=self._btn_map[u])
                pressed.append(u)
            elif u in self._dpad_map:
                dpad_dirs.append(self._dpad_map[u])
            elif u.startswith('LSTICK('):
                inner = btn[btn.index('(')+1:btn.rindex(')')].split(',')
                if len(inner) == 2:
                    self._gp.left_joystick_float(float(inner[0].strip()), float(inner[1].strip()))
            elif u.startswith('RSTICK('):
                inner = btn[btn.index('(')+1:btn.rindex(')')].split(',')
                if len(inner) == 2:
                    self._gp.right_joystick_float(float(inner[0].strip()), float(inner[1].strip()))
            elif u.startswith('LT('):
                self._gp.left_trigger_float(float(btn[btn.index('(')+1:btn.rindex(')')].strip()))
            elif u == 'LT': self._gp.left_trigger_float(1.0)
            elif u.startswith('RT('):
                self._gp.right_trigger_float(float(btn[btn.index('(')+1:btn.rindex(')')].strip()))
            elif u == 'RT': self._gp.right_trigger_float(1.0)
        if dpad_dirs:
            self._gp.directional_pad(direction=dpad_dirs[0])
        self._gp.update()
        return (pressed,)

    def release_frame(self, data):
        if not self._gp or data is None: return
        for btn in data:
            if btn in self._btn_map:
                self._gp.release_button(button=self._btn_map[btn])
        self._gp.left_joystick_float(0.0, 0.0)
        self._gp.right_joystick_float(0.0, 0.0)
        self._gp.left_trigger_float(0.0)
        self._gp.right_trigger_float(0.0)
        self._gp.update()

    def reset(self):
        if self._gp:
            self._gp.reset(); self._gp.update()

    def cleanup(self):
        if self._gp:
            try: self._gp.reset(); self._gp.update()
            except: pass
            self._gp = None


# ── Misto (mixed keyboard + virtual gamepad) ───────────────────

class MistoBackend(InputBackend):
    NAME = "misto"
    DESCRIPTION = "Keyboard + virtual Xbox 360 (mixed)"
    CAN_RECORD = False
    CAN_EXECUTE = True

    def __init__(self):
        self._kb = None
        self._ctrl = None

    def is_available(self):
        kb = KeyboardBackend()
        ctrl = VGamepadBackend()
        return kb.is_available() and ctrl.is_available()

    def install_hint(self):
        return "pip install pynput pyautogui vgamepad + ViGEmBus driver"

    def _ensure(self):
        if self._kb and self._ctrl: return True
        self._kb = KeyboardBackend()
        self._ctrl = VGamepadBackend()
        return self._kb.is_available() and self._ctrl.is_available()

    def execute_frame(self, buttons):
        if not self._ensure(): return (None,)
        kb_btns = [b for b in buttons if not is_controller_button(b)]
        ctrl_btns = [b for b in buttons if is_controller_button(b)]
        kb_data = self._kb.execute_frame(kb_btns) if kb_btns else (None,)
        ctrl_data = self._ctrl.execute_frame(ctrl_btns) if ctrl_btns else (None,)
        return (kb_data, ctrl_data)

    def release_frame(self, data):
        if not data: return
        kb_data, ctrl_data = data
        if self._kb: self._kb.release_frame(kb_data)
        if self._ctrl: self._ctrl.release_frame(ctrl_data)

    def reset(self):
        if self._ctrl: self._ctrl.reset()

    def cleanup(self):
        if self._kb: self._kb.cleanup()
        if self._ctrl: self._ctrl.cleanup()


# ── Backend Registry ───────────────────────────────────────────

BACKEND_REGISTRY = {
    'keyboard': KeyboardBackend,
    'xinput':   XInputBackend,
    'vgamepad': VGamepadBackend,
    'sdl':      SDLBackend,
    'vigem':    ViGEmBackend,
    'misto':    MistoBackend,
}


def get_backend(name):
    name = name.lower().strip()
    cls = BACKEND_REGISTRY.get(name)
    if cls is None: return None
    b = cls()
    return b if b.is_available() else None


def list_backends():
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Input Backends \u2550\u2550\u2550{C.RST}\n")
    for name, cls in BACKEND_REGISTRY.items():
        b = cls()
        avail = b.is_available()
        icon = f"{C.G}\u2713{C.RST}" if avail else f"{C.RD}\u2717{C.RST}"
        rec = f"{C.G}record{C.RST}" if b.CAN_RECORD else f"{C.DIM}-----{C.RST}"
        exe = f"{C.G}execute{C.RST}" if b.CAN_EXECUTE else f"{C.DIM}------{C.RST}"
        print(f"  {icon} {C.W}{name:<10}{C.RST} {rec}  {exe}  {C.DIM}{b.DESCRIPTION}{C.RST}")
        if not avail and b.install_hint():
            print(f"      {C.DIM}Install: {b.install_hint()}{C.RST}")
    print()
    print(f"  {C.DIM}Usage: cTas record -d <device> ... / cTas exec FILE -d <device> ...{C.RST}")
    print()


# ════════════════════════════════════════════════════════════════
#  CONTROLLER RECORDER (polling-based)
# ════════════════════════════════════════════════════════════════

def controller_record(data, backend, start=0, end=None, fps=60):
    """Record controller inputs at fixed framerate."""
    frame = start
    fd = 1.0 / fps
    stop = threading.Event()

    try:
        from pynput.keyboard import Listener as KBL, Key
        def on_key(key):
            if key == Key.esc: stop.set(); return False
        kbl = KBL(on_press=on_key); kbl.daemon = True; kbl.start()
        has_pynput = True
    except: has_pynput = False

    print(f"  {C.G}{C.B}Controller recording ({backend.NAME}){C.RST}")
    print(f"  {C.DIM}Recording at {fps}fps | Press Esc to stop{C.RST}\n")

    t0 = time.perf_counter()
    prev_btns = set()

    while not stop.is_set():
        if end is not None and frame > end: break
        fs = time.perf_counter()
        state = backend.poll()
        if state is None: time.sleep(0.1); continue

        btn_list = []
        for b in sorted(state['buttons']): btn_list.append(b)
        for sname, (x, y) in state['sticks'].items():
            btn_list.append(f"{sname}({x:.2f},{y:.2f})")
        for tname, v in state['triggers'].items():
            btn_list.append(f"{tname}({v:.2f})")

        current_set = set(btn_list)
        if btn_list and current_set != prev_btns:
            data.frames[frame] = btn_list
            data.total_frames = max(data.total_frames, frame + 1)
            el = time.perf_counter() - t0
            bs = ','.join(sorted(btn_list))
            print(f"  [{el:7.3f}s] Frame {frame:6d}  {C.G}[{bs}]{C.RST}")
        prev_btns = current_set
        frame += 1

        elapsed = time.perf_counter() - fs
        if fd - elapsed > 0: time.sleep(fd - elapsed)

    if has_pynput: kbl.stop()
    data.total_frames = max(data.total_frames, frame + 1)
    print(f"\n  {C.G}{C.B}\u2713 Recorded {len(data.frames)} inputs "
          f"across {frame} frames ({frame / fps:.2f}s){C.RST}")


# ════════════════════════════════════════════════════════════════
#  INTERACTIVE KEYBOARD RECORDER
# ════════════════════════════════════════════════════════════════

def show_interactive_help():
    print(f"\n  {C.Y}{C.B}INTERACTIVE MODE COMMANDS{C.RST}")
    for cmd, desc in [
        ("import F  ", "Import a macro .tas file"),
        ("undo / u  ", "Undo last change"),
        ("goto N    ", "Jump to frame N"),
        ("del [N]   ", "Delete frame N"),
        ("copy [N]  ", "Copy frame to clipboard"),
        ("paste     ", "Paste clipboard"),
        ("skip [N]  ", "Skip N frames"),
        ("pass      ", "Keep existing data & advance"),
        ("pos [c/r] ", "Capture mouse as MOUSEMOVE(x,y)"),
        ("list / ls ", "Show recorded frames"),
        ("save      ", "Save to storage"),
        ("info      ", "Show statistics"),
        ("help / ?  ", "Show this help"),
        ("quit / q  ", "Exit and save"),
    ]: print(f"    {C.Y}{cmd:<11}{C.W}{desc}{C.RST}")
    print()
    for hint in [
        "Enter button names: ENTER, DOWN, A, MOUSE1, F5, etc.",
        "Multiple buttons:   DOWN,ENTER  or  DOWN ENTER",
        "Macro reference:    @movement  (after importing)",
        "Mouse move:         MOUSEMOVE(500,300)",
        "Move + click:       MOUSEMOVE(500,300),MOUSE1",
        "pos:                Capture mouse as MOUSEMOVE(x,y)",
        "pos click:          Capture mouse + left click",
        "pass:               Keep existing data & advance",
        "Empty line:         Skip (advance silently)",
        "Number only:        Jump to that frame",
        "Prefix \\\\:         Escape command name",
    ]: print(f"  {C.DIM}{hint}{C.RST}")
    print()


def show_list(data, current_frame=None, context=10):
    if not data.frames: print(f"  {C.DIM}(no frames){C.RST}"); return
    sf = sorted(data.frames)
    if current_frame is not None:
        visible = [n for n in sf if abs(n - current_frame) <= context]
        if not visible: visible = sf[-context:]
    else:
        visible = sf[-30:]
    if visible and visible[0] > sf[0]:
        print(f"  {C.DIM}  ... ({len([n for n in sf if n < visible[0]])} earlier){C.RST}")
    for n in visible:
        bs = f"{C.G}{C.B}[{','.join(data.frames[n])}]{C.RST}"
        m = f"{C.Y} \u25b6{C.RST}" if n == current_frame else "  "
        print(f"  {m}{C.CY}Frame[{C.B}{n}{C.RST}{C.CY}]{C.RST} = {bs}")
    if visible and visible[-1] < sf[-1]:
        print(f"  {C.DIM}  ... ({len([n for n in sf if n > visible[-1]])} later){C.RST}")
    print(f"\n  {C.DIM}Total: {len(data.frames)} | Last: Frame[{sf[-1]}]{C.RST}")


def interactive_record(data, start=0, end=None):
    frame = start; clipboard = []; history = []; user_saved = False
    print(f"  {C.G}{C.B}Interactive mode{C.RST}")
    print(f"  {C.DIM}Type 'help' or '?' for commands | 'quit' to exit{C.RST}\n")
    while True:
        if end is not None and frame > end: warn(f"Frame {end} reached."); break
        cur = data.get_frame(frame)
        cd = f" {C.DIM}[{','.join(cur)}]{C.RST}" if cur else ""
        try: raw = input(f"  {C.CY}Frame[{C.B}{frame}{C.RST}{C.CY}]{C.RST}{cd} = ").strip()
        except (EOFError, KeyboardInterrupt): print(); break
        ft = raw.split()[0].lower() if raw else ""
        esc = raw.startswith('\\')

        if not esc and ft in ("q", "quit", "exit"): break
        if not esc and ft in ("help", "h", "?"): show_interactive_help(); continue

        if not esc and ft in ("import", "load"):
            parts = raw.split(None, 1)
            if len(parts) >= 2:
                mf = parts[1].strip()
                if not mf.endswith('.tas'): mf += '.tas'
                mn = Path(mf).stem; mp = None
                for d in [Path('.'), STORAGE_MACROS, STORAGE_TAS]:
                    c = d / mf
                    if c.exists(): mp = c; break
                if mp:
                    md = TasData.load(str(mp))
                    if md.frames: data.macros[mn] = md.frames; data.imports.append(mf) if mf not in data.imports else None; print(f"  {C.G}\u2713 @{mn} imported ({len(md.frames)} frames){C.RST}")
                    else: err(f"Empty: {mf}")
                else: err(f"Not found: {mf}")
            else: err("Usage: import FILENAME.tas")
            continue

        if not esc and ft in ("undo", "u"):
            if history:
                of, ob = history.pop()
                if ob: data.frames[of] = ob
                elif of in data.frames: del data.frames[of]
                frame = of; print(f"  {C.Y}\u21a9 Frame[{of}]{C.RST}")
            else: err("Nothing to undo.")
            continue

        if not esc and ft in ("list", "ls"): show_list(data, frame); continue
        if not esc and ft == "info":
            mc = len(data.macros); ms = f" | Macros: {mc}" if mc else ""
            print(f"  {C.CY}Frames: {len(data.frames)} | Rerecords: {data.rerecords}{ms}{C.RST}")
            if data.imports: print(f"  {C.DIM}Imports: {', '.join(data.imports)}{C.RST}")
            continue

        if not esc and ft == "save":
            name = input(f"  {C.CY}Filename [output.tas]: {C.RST}").strip() or "output.tas"
            if not name.endswith('.tas'): name += '.tas'
            data.save_executable(name, to_storage=True) if data.macros or not data.has_macros() else data.save_simple(name, to_storage=True)
            user_saved = True; continue

        if not esc and ft == "goto":
            parts = raw.split()
            if len(parts) >= 2 and parts[1].isdigit(): frame = int(parts[1]); print(f"  {C.Y}\u2192 Frame[{frame}]{C.RST}")
            else: err("Usage: goto N")
            continue

        if not esc and ft in ("del", "delete"):
            parts = raw.split()
            t = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else frame
            if t in data.frames: history.append((t, data.frames[t][:])); del data.frames[t]; print(f"  {C.RD}\u2715 Frame[{t}]{C.RST}")
            else: print(f"  {C.DIM}Empty{C.RST}")
            continue

        if not esc and ft in ("copy",):
            parts = raw.split()
            t = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else frame
            clipboard = data.frames[t][:] if t in data.frames else []
            print(f"  {C.Y}\U0001f4cb {','.join(clipboard) if clipboard else 'Empty'}{C.RST}")
            continue

        if not esc and ft in ("paste",):
            if clipboard: history.append((frame, data.get_frame(frame)[:])); data.set_frame(frame, clipboard[:]); print(f"  {C.G}\U0001f4cb Pasted{C.RST}")
            else: err("Clipboard empty.")
            continue

        if not esc and ft in ("skip",):
            parts = raw.split()
            a = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 1
            frame += a; data.total_frames = max(data.total_frames, frame + 1)
            print(f"  {C.Y}\u2192 +{a} \u2192 Frame[{frame}]{C.RST}")
            continue

        if not esc and ft in ("rename",):
            parts = raw.split(None, 2)
            if len(parts) >= 3 and parts[1].isdigit():
                t = int(parts[1])
                if t in data.frames: nb = [b.strip() for b in parts[2].replace(',',' ').split() if b.strip()]; data.frames[t] = nb; print(f"  {C.Y}\u270f {','.join(nb)}{C.RST}")
                else: err("Frame doesn't exist.")
            else: err("Usage: rename N BUTTON1,BUTTON2")
            continue

        if not esc and ft == "pos":
            try:
                import pyautogui as pga_loc; pga_loc.FAILSAFE = False
                x, y = pga_loc.position()
                bl = [f"MOUSEMOVE({int(x)},{int(y)})"]
                parts = raw.split()
                if len(parts) > 1 and parts[1].lower() in ("click","c","1","left"): bl.append("MOUSE1")
                elif len(parts) > 1 and parts[1].lower() in ("right","r","2"): bl.append("MOUSE2")
                history.append((frame, data.get_frame(frame)[:])); data.set_frame(frame, bl)
                print(f"  {C.DIM}  \u2514\u2500 {C.M}{','.join(bl)}{C.RST}")
                frame += 1; data.total_frames = max(data.total_frames, frame + 1)
            except Exception as e: err(f"Mouse error: {e}")
            continue

        if not esc and ft == "pass":
            if frame in data.frames: print(f"  {C.DIM}  \u2514\u2500 {C.G}{C.B}{','.join(data.frames[frame])}{C.RST} {C.DIM}(kept){C.RST}")
            else: print(f"  {C.DIM}  \u2514\u2500 (empty){C.RST}")
            frame += 1; data.total_frames = max(data.total_frames, frame + 1); continue

        if raw.lstrip('-').isdigit(): frame = max(0, int(raw)); data.total_frames = max(data.total_frames, frame + 1); print(f"  {C.Y}\u2192 Frame[{frame}]{C.RST}"); continue
        if not raw: frame += 1; data.total_frames = max(data.total_frames, frame + 1); continue

        buttons = validate(raw)
        if not buttons: print(f"  {C.DIM}(empty){C.RST}"); continue
        for btn in buttons:
            if btn.startswith('@') and not esc:
                mn = btn[1:]
                if mn not in data.macros: warn(f"@{mn} not imported. Use: import {mn}.tas")
        history.append((frame, data.get_frame(frame)[:]))
        data.set_frame(frame, buttons)
        print(f"  {C.DIM}  \u2514\u2500 {C.G}{C.B}{','.join(buttons)}{C.RST}")
        frame += 1; data.total_frames = max(data.total_frames, frame + 1)

    data.total_frames = max(data.total_frames, frame + 1)
    data._user_saved = user_saved


def color_button(button):
    u = button.upper()
    if u.startswith('MOUSEMOVE('):
        try:
            inner = button[button.index('(')+1:button.rindex(')')]
            p = inner.split(',')
            if len(p)==2: return f"{C.M}\u25b6{p[0].strip()},{p[1].strip()}{C.RST}"
        except: pass
        return f"{C.M}{button}{C.RST}"
    if u in ('UP','DOWN','LEFT','RIGHT'): return f"{C.CY}{button}{C.RST}"
    if u in CTRL_DIGITAL or u in CTRL_TRIGGERS: return f"{C.Y}{C.B}{button}{C.RST}"
    if u.startswith(('LSTICK(','RSTICK(')): return f"{C.Y}{button}{C.RST}"
    if u in ('A','B','X','Y'): return f"{C.G}{button}{C.RST}"
    if u in ('L','R','LB','RB'): return f"{C.M}{button}{C.RST}"
    if u.startswith('MOUSE') or u.startswith('MWHEEL'): return f"{C.Y}{button}{C.RST}"
    if u in ('ENTER','START','SPACE'): return f"{C.G}{C.B}{button}{C.RST}"
    if u in ('ESC','DELETE','BACKSPACE'): return f"{C.RD}{button}{C.RST}"
    if u.startswith('F') and u[1:].isdigit(): return f"{C.M}{button}{C.RST}"
    if u in ('SHIFT','CTRL','ALT','TAB','LSHIFT','RSHIFT','LCTRL','RCTRL','LALT','RALT','CAPSLOCK'): return f"{C.DIM}{button}{C.RST}"
    if u.isdigit(): return f"{C.Y}{button}{C.RST}"
    return f"{C.W}{button}{C.RST}"


# ════════════════════════════════════════════════════════════════
#  EXECUTOR (unified — routes to backends)
# ════════════════════════════════════════════════════════════════

def run_executor(data, timer=3.0, mode="tap", sync=False, device="keyboard"):
    if not data.frames: err("No frames to execute."); return
    max_frame = max(data.frames)
    mode_str = f"{mode}" + (" +sync" if sync else "")

    backend = get_backend(device)
    if backend is None:
        err(f"Backend '{device}' not available.")
        hint = BACKEND_REGISTRY.get(device)
        if hint: info(f"Install: {hint().install_hint()}")
        info(f"Available: {', '.join(n for n,c in BACKEND_REGISTRY.items() if c().is_available())}")
        return

    print(f"\n  {C.CY}{C.B}cTas executor{C.RST}")
    print(f"  Frames: {len(data.frames)} | Duration: {max_frame/60:.2f}s | Mode: {mode_str}")
    print(f"  Device: {C.G}{device}{C.RST} ({backend.DESCRIPTION})")
    if sync: print(f"  Timing: {C.G}deterministic (perf_counter + spin-wait){C.RST}")

    def _pw(t):
        while True:
            r = t - time.perf_counter()
            if r <= 0: return
            if r > 0.004: time.sleep(r - 0.002)

    if timer > 0:
        print(f"\n  {C.Y}Switch to the game window!{C.RST}\n")
        t0 = time.perf_counter()
        while True:
            rem = max(0, timer - (time.perf_counter()-t0))
            pct = 1 - (rem/timer) if timer > 0 else 1
            fl = int(30*pct)
            print(f'\r  {C.Y}{"█"*fl}{"░"*(30-fl)} {rem:5.1f}s{C.RST}', end='', flush=True)
            if rem <= 0: break
            time.sleep(0.05)
        print(f'\n\n  {C.G}{C.B}\u25b6 Executing ({mode_str}) on {device}...{C.RST}\n')

    fd = 1.0 / 60.0; total_inputs = 0
    t_start = time.perf_counter(); drifts = []

    def do_frame(cur):
        nonlocal total_inputs
        data = backend.execute_frame(cur)
        total_inputs += len(cur)
        return data

    def rel_frame(data):
        backend.release_frame(data)

    if sync:
        if mode == "hold":
            prev_data = None; prev_set = set()
            for fr in range(max_frame + 1):
                _pw(t_start + fr * fd)
                cur = data.frames.get(fr, [])
                cur_set = set(cur)
                if cur_set != prev_set:
                    rel_frame(prev_data); prev_data = do_frame(cur); prev_set = cur_set
                actual = time.perf_counter() - t_start
                drift = (actual - fr * fd) * 1000; drifts.append(abs(drift))
                if cur: print(f'  [{actual:7.3f}s] Frame {fr:6d}  {C.G}[{",".join(sorted(cur))}]{C.RST}  {C.DIM}{drift:+.2f}ms{C.RST}')
            rel_frame(prev_data)
        else:
            for fr in range(max_frame + 1):
                _pw(t_start + fr * fd)
                cur = data.frames.get(fr, []); fd_data = do_frame(cur)
                actual = time.perf_counter() - t_start
                drift = (actual - fr * fd) * 1000; drifts.append(abs(drift))
                if cur: print(f'  [{actual:7.3f}s] Frame {fr:6d}  {C.G}[{",".join(sorted(cur))}]{C.RST}  {C.DIM}{drift:+.2f}ms{C.RST}')
                rel_frame(fd_data)
    else:
        if mode == "hold":
            prev_data = None; prev_set = set()
            for fr in range(max_frame + 1):
                fs = time.perf_counter()
                cur = data.frames.get(fr, [])
                cur_set = set(cur)
                if cur_set != prev_set:
                    rel_frame(prev_data); prev_data = do_frame(cur); prev_set = cur_set
                if cur:
                    el = time.perf_counter() - t_start
                    print(f'  {C.DIM}[{el:7.3f}s]{C.RST} Frame {fr:6d}  {C.G}[{",".join(sorted(cur))}]{C.RST}')
                _pw(fs + fd)
            rel_frame(prev_data)
        else:
            for fr in range(max_frame + 1):
                fs = time.perf_counter()
                cur = data.frames.get(fr, []); fd_data = do_frame(cur)
                if cur:
                    el = time.perf_counter() - t_start
                    print(f'  {C.DIM}[{el:7.3f}s]{C.RST} Frame {fr:6d}  {C.G}[{",".join(sorted(cur))}]{C.RST}')
                _pw(fs + fd); rel_frame(fd_data)

    backend.reset()
    tt = time.perf_counter() - t_start
    print(f'\n  {C.G}{C.B}\u2713 Done!{C.RST} {total_inputs} inputs in {tt:.2f}s')
    if drifts:
        avg = sum(drifts)/len(drifts); mx = max(drifts); late = sum(1 for d in drifts if d > 1.0)
        print(f'  {C.DIM}Timing: avg={avg:.3f}ms max={mx:.3f}ms late={late}{C.RST}')


# ════════════════════════════════════════════════════════════════
#  MOUSE RECORDER (recmouse)
# ════════════════════════════════════════════════════════════════

def cmd_recmouse(args):
    try:
        from pynput.mouse import Listener as ML
        from pynput.keyboard import Listener as KL, Key
    except ImportError:
        warn("Installing pynput...")
        try:
            flags = 0x08000000 if os.name == 'nt' else 0
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pynput", "-q"], creationflags=flags)
            from pynput.mouse import Listener as ML
            from pynput.keyboard import Listener as KL, Key
            ok("pynput installed")
        except Exception as e: err(f"{e}"); return

    state = {'x':0,'y':0,'done':False,'snap':[],'fc':0,'ctrl':False,'alt':False}

    def _isc(key):
        try:
            ch = getattr(key,'char',None)
            if ch and (ch.lower()=='c' or ord(ch)==3): return True
        except: pass
        try:
            vk = getattr(key,'vk',None)
            if vk is not None and vk==67: return True
        except: pass
        return False

    def on_move(x, y):
        state['x']=x; state['y']=y
        if state['done']: return
        c = len(state['snap'])
        cs = f" | Captures: {C.G}{c}{C.RST}{C.DIM}" if c else ""
        sys.stdout.write(f'\r  {C.CY}\u25cf Position: ({x:5d}, {y:5d}){C.RST}  {C.DIM}Ctrl+Alt+C = capture | Esc = finish{cs}     {C.RST}')
        sys.stdout.flush()

    def on_press(key):
        if key == Key.esc: state['done']=True; return False
        if key in (Key.ctrl_l,Key.ctrl_r,Key.ctrl): state['ctrl']=True
        if key in (Key.alt_l,Key.alt_r,Key.alt): state['alt']=True
        if state['ctrl'] and state['alt'] and _isc(key):
            x,y=state['x'],state['y']; fn=state['fc']
            state['snap'].append((fn,x,y)); state['fc']+=10
            print(f'\n  {C.G}\u2713 Capture #{len(state["snap"])}: Frame {fn} \u2192 MOUSEMOVE({x},{y}){C.RST}')

    def on_release(key):
        if key in (Key.ctrl_l,Key.ctrl_r,Key.ctrl): state['ctrl']=False
        if key in (Key.alt_l,Key.alt_r,Key.alt): state['alt']=False

    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 cTas recmouse \u2550\u2550\u2550{C.RST}")
    print(f"  {C.DIM}Ctrl+Alt+C = capture | Esc = finish.{C.RST}\n")

    ml = ML(on_move=on_move); ml.daemon=True; ml.start()
    try:
        kl = KL(on_press=on_press,on_release=on_release); kl.start(); kl.join()
    except Exception as e:
        warn(f"Listener error: {e}")
        try:
            from pynput.mouse import Controller as MC; mc=MC(); state['snap'].append((0,int(mc.position[0]),int(mc.position[1])))
        except: err("Could not get position.")
    ml.stop()

    snaps = state['snap']
    if not snaps: warn("No captures."); return

    print(f"\n\n  {C.G}{C.B}\u2550\u2550\u2550 Results: {len(snaps)} capture(s) \u2550\u2550\u2550{C.RST}\n")
    for i,(f,x,y) in enumerate(snaps,1): print(f"  {C.W}#{i}  Frame {f:4d}: MOUSEMOVE({C.CY}{x}{C.W},{C.CY}{y}{C.W}){C.RST}")
    print(f"\n  {C.DIM}Frame data:{C.RST}")
    for f,x,y in snaps: print(f"    {C.G}{f}:MOUSEMOVE({x},{y}){C.RST}")
    print()
    try:
        ans = input(f"  {C.CY}Save as .tas? [y/N]: {C.RST}").strip().lower()
        if ans == 'y':
            name = input(f"  {C.CY}Filename [recmouse.tas]: {C.RST}").strip() or "recmouse.tas"
            if not name.endswith('.tas'): name += '.tas'
            d = TasData(); d.input_method = "recmouse"
            for f,x,y in snaps: d.frames[f] = [f"MOUSEMOVE({x},{y})"]
            d.total_frames = max(f for f,_,_ in snaps) + 1
            d.save_simple(name, to_storage=True)
            print(f"\n  {C.DIM}Execute: cTas exec {name} 3{C.RST}")
    except (EOFError, KeyboardInterrupt): print()


# ════════════════════════════════════════════════════════════════
#  STATS / REPLAY ANALYTICS
# ════════════════════════════════════════════════════════════════

def cmd_stats(args):
    path = resolve_tas_path(args.tas_file)
    if path is None: err(f"Not found: {args.tas_file}"); return
    data = TasData.load(path)
    df = data.resolve_macros() if data.has_macros() else data.frames
    if not df: err("No frames."); return
    sf = sorted(df.keys()); bn = os.path.basename(path)
    total_frames = len(df); total_inputs = sum(len(b) for b in df.values())
    first_f = sf[0]; last_f = sf[-1]; span = last_f - first_f + 1; dur = span / 60.0
    aps = total_inputs / dur if dur > 0 else 0
    btn_count = {}
    for n in sf:
        for b in df[n]: btn_count[b] = btn_count.get(b, 0) + 1
    btn_sorted = sorted(btn_count.items(), key=lambda x: x[1], reverse=True)

    # Hold duration
    hold_runs = {}
    for btn_name in btn_count:
        if btn_name.upper().startswith('MOUSEMOVE('): continue
        runs = []; in_run = False; rs = 0; rl = 0
        for n in range(first_f, last_f + 1):
            if btn_name in df.get(n, []):
                if not in_run: rs = n; rl = 1; in_run = True
                else: rl += 1
            else:
                if in_run: runs.append((rs, rl)); in_run = False
        if in_run: runs.append((rs, rl))
        if runs: hold_runs[btn_name] = runs

    # Heatmap buckets
    bucket_size = 60
    num_b = max(1, (span + bucket_size - 1) // bucket_size)
    buckets = [0] * num_b
    for n in sf:
        idx = (n - first_f) // bucket_size
        if 0 <= idx < num_b: buckets[idx] += len(df[n])
    multi_frames = [(n, df[n]) for n in sf if len(df[n]) >= 2]

    print()
    print(f"  {C.CY}{C.B}\u2550\u2550\u2550 Stats: {bn} \u2550\u2550\u2550{C.RST}\n")
    print(f"  {C.B}OVERVIEW{C.RST}")
    print(f"  {C.DIM}{'File:':<18}{C.W}{path}{C.RST}")
    print(f"  {C.DIM}{'Method:':<18}{C.W}{data.input_method}{C.RST}")
    print(f"  {C.DIM}{'Duration:':<18}{C.W}{dur:.2f}s ({span} frames @ 60fps){C.RST}")
    print(f"  {C.DIM}{'Range:':<18}{C.W}Frame {first_f} \u2192 {last_f}{C.RST}\n")
    print(f"  {C.B}INPUT METRICS{C.RST}")
    print(f"  {C.DIM}{'Total frames:':<18}{C.G}{total_frames}{C.RST}")
    print(f"  {C.DIM}{'Total inputs:':<18}{C.G}{total_inputs}{C.RST}")
    print(f"  {C.DIM}{'Inputs/frame:':<18}{C.W}{total_inputs/total_frames:.2f}{C.RST}")
    print(f"  {C.DIM}{'Actions/sec:':<18}{C.W}{aps:.2f}{C.RST}")
    print(f"  {C.DIM}{'Empty frames:':<18}{C.W}{span - total_frames}{C.RST}")
    print(f"  {C.DIM}{'Density:':<18}{C.W}{total_frames/span*100:.1f}%{C.RST}")
    if multi_frames: print(f"  {C.DIM}{'Combo frames:':<18}{C.W}{len(multi_frames)} ({len(multi_frames)/total_frames*100:.1f}%){C.RST}")
    print()

    print(f"  {C.B}BUTTON FREQUENCY{C.RST}")
    mc = btn_sorted[0][1] if btn_sorted else 1
    for bn2, cnt in btn_sorted:
        bar = '\u2588' * max(1, int(cnt/mc*25))
        pct = cnt/total_inputs*100
        print(f"  {color_button(bn2):<30} {C.W}{cnt:>4}{C.RST} {C.DIM}({pct:4.1f}%){C.RST} {C.G}{bar}{C.RST}")
    print()

    if hold_runs:
        print(f"  {C.B}HOLD DURATION{C.RST}")
        hi = []
        for bn2, runs in hold_runs.items():
            ls = [r[1] for r in runs]
            hi.append((bn2, len(runs), sum(ls), sum(ls)/len(ls), max(ls)))
        hi.sort(key=lambda x: x[4], reverse=True)
        for bn2, rc, th, ah, mh in hi:
            if mh < 2: continue
            print(f"  {color_button(bn2):<30} {C.DIM}runs={rc} avg={ah:.1f}f ({ah/60*1000:.0f}ms) max={mh}f ({mh/60*1000:.0f}ms){C.RST}")
        print()

    if multi_frames:
        print(f"  {C.B}COMBOS{C.RST}")
        cc = {}
        for n, btns in multi_frames: k = '+'.join(sorted(btns)); cc[k] = cc.get(k, 0) + 1
        for combo, cnt in sorted(cc.items(), key=lambda x: x[1], reverse=True)[:10]:
            dp = ' + '.join(color_button(b) for b in combo.split('+'))
            print(f"  {dp:<50} {C.W}{cnt}x{C.RST}")
        print()

    print(f"  {C.B}HEATMAP (per second){C.RST}\n")
    mb = max(buckets) if buckets and max(buckets) > 0 else 1
    max_rows = 8
    print(f"  {C.DIM}  \u2502{'\u2500' * min(num_b, 60)}{C.RST}")
    for row in range(max_rows, 0, -1):
        thr = row / max_rows; line = "  "
        for i in range(min(num_b, 60)):
            r = buckets[i] / mb
            if r >= thr:
                if thr > 0.75: line += f"{C.RD}\u2588{C.RST}"
                elif thr > 0.5: line += f"{C.Y}\u2588{C.RST}"
                elif thr > 0.25: line += f"{C.G}\u2588{C.RST}"
                else: line += f"{C.CY}\u2588{C.RST}"
            else: line += " "
        vl = f"{mb}" if row == max_rows else f"{mb//2}" if row == max_rows//2 else "1" if row == 1 else ""
        print(f"{line} {C.DIM}{vl}{C.RST}")
    xl = "  "; xt = "  "
    for i in range(0, min(num_b, 60), max(1, min(num_b, 60)//10)):
        xl += f"{i}"; xt += '\u2534'
        g = max(1, min(num_b, 60)//10) - len(str(i))
        if g > 0 and i+1 < min(num_b, 60): xl += ' '*g; xt += '\u2500'*g
    print(f"  {C.DIM}{xt}{C.RST}\n  {C.DIM}{xl} (seconds){C.RST}")

    # Heatmap line
    hl = "  "
    for i in range(num_b):
        r = buckets[i] / mb
        if buckets[i]==0: hl += f"{C.DIM}\u00b7{C.RST}"
        elif r<0.25: hl += f"{C.CY}\u2591{C.RST}"
        elif r<0.5: hl += f"{C.G}\u2592{C.RST}"
        elif r<0.75: hl += f"{C.Y}\u2593{C.RST}"
        else: hl += f"{C.RD}\u2588{C.RST}"
    print(hl)

    if num_b <= 20:
        print()
        for i in range(num_b):
            bl = max(0, int(buckets[i]/mb*20))
            print(f"  {C.DIM}{i:>3}-{i+1:<3}s {C.W}{buckets[i]:>3} inputs {C.G}{'█'*bl}{C.RST}")
    print()

    # Mouse movement
    mf = [n for n in sf if any(b.upper().startswith('MOUSEMOVE(') for b in df[n])]
    if mf:
        print(f"  {C.B}MOUSE MOVEMENT{C.RST}")
        pos = []
        for n in mf:
            for b in df[n]:
                if b.upper().startswith('MOUSEMOVE('):
                    try:
                        inner = b[b.index('(')+1:b.rindex(')')].split(',')
                        if len(inner)==2: pos.append((n, int(inner[0].strip()), int(inner[1].strip())))
                    except: pass
        if len(pos) >= 2:
            td = sum(((pos[i][1]-pos[i-1][1])**2 + (pos[i][2]-pos[i-1][2])**2)**0.5 for i in range(1,len(pos)))
            ms = max((((pos[i][1]-pos[i-1][1])**2 + (pos[i][2]-pos[i-1][2])**2)**0.5) / ((pos[i][0]-pos[i-1][0])/60) if pos[i][0]>pos[i-1][0] else 0 for i in range(1,len(pos)))
            print(f"  {C.DIM}{'Events:':<18}{C.W}{len(pos)}{C.RST}")
            print(f"  {C.DIM}{'Distance:':<18}{C.W}{td:.0f} px{C.RST}")
            print(f"  {C.DIM}{'Avg speed:':<18}{C.W}{td/dur:.0f} px/s{C.RST}")
            print(f"  {C.DIM}{'Max speed:':<18}{C.W}{ms:.0f} px/s{C.RST}")
            print(f"  {C.DIM}{'Start:':<18}{C.W}({pos[0][1]}, {pos[0][2]}){C.RST}")
            print(f"  {C.DIM}{'End:':<18}{C.W}({pos[-1][1]}, {pos[-1][2]}){C.RST}")

            if getattr(args, 'heatmap', False) and len(pos) >= 2:
                xs = [p[1] for p in pos]; ys = [p[2] for p in pos]
                mnx,mxx,mny,mxy = min(xs),max(xs),min(ys),max(ys)
                rx,ry = max(mxx-mnx,1), max(mxy-mny,1)
                gw,gh = min(40,max(10,rx//20)), min(15,max(5,ry//20))
                grid = [[0]*gw for _ in range(gh)]
                for _,px,py in pos:
                    gx = max(0,min(gw-1,int((px-mnx)/rx*(gw-1))))
                    gy = max(0,min(gh-1,int((py-mny)/ry*(gh-1))))
                    grid[gy][gx] += 1
                mc2 = max(max(r) for r in grid) or 1
                print(f"\n  {C.DIM}Mouse position heatmap:{C.RST}\n")
                for row in grid:
                    line = "  "
                    for v in row:
                        r = v / mc2
                        if v==0: line += f"{C.DIM}\u00b7{C.RST}"
                        elif r<0.25: line += f"{C.CY}\u2591{C.RST}"
                        elif r<0.5: line += f"{C.G}\u2592{C.RST}"
                        elif r<0.75: line += f"{C.Y}\u2593{C.RST}"
                        else: line += f"{C.RD}\u2588{C.RST}"
                    print(line)
                print(f"  {C.DIM}({mnx},{mny}) \u2192 ({mxx},{mxy}){C.RST}")
        print()


# ════════════════════════════════════════════════════════════════
#  TIMELINE
# ════════════════════════════════════════════════════════════════

def cmd_timeline(args):
    path = resolve_tas_path(args.tas_file)
    if path is None: err(f"Not found: {args.tas_file}"); return
    data = TasData.load(path)
    if data.imports: print(f"\n  {C.DIM}Imports: {', '.join(data.imports)}{C.RST}")
    df = data.resolve_macros() if data.has_macros() else data.frames
    if not df: err("No frames."); return
    sf = sorted(df.keys())
    frm = args.tl_from if args.tl_from is not None else sf[0]
    to = args.tl_to if args.tl_to is not None else sf[-1]
    visible = [n for n in sf if frm <= n <= to]
    if not visible: warn(f"No frames in {frm}-{to}"); return
    mf = max(visible); fw = max(4, len(str(mf)))
    bn = os.path.pathname(path) if hasattr(args, 'pathname') else os.path.basename(path)
    print()
    print(f"  {C.CY}{C.B}\u2550\u2550\u2550 Timeline: {bn} \u2550\u2550\u2550{C.RST}")
    mi = f" | Macros: {len(data.macros)}" if data.macros else ""
    print(f"  {C.DIM}Range: {frm}-{to} | With input: {len(visible)} | Total: {len(sf)}{mi}{C.RST}\n")
    dv = "\u2500" * (fw + 2)
    print(f"  {C.DIM}{dv}\u253c{'\u2500' * 40}{C.RST}")
    lp = frm - 1
    for n in visible:
        gap = n - lp - 1
        if gap > 0 and args.gaps:
            d = " " * fw
            print(f"  {C.DIM}{d} \u2502  ({gap} empty){C.RST}" if gap > 1 else f"  {C.DIM}{d} \u2502{C.RST}")
        lp = n; fs2 = str(n).zfill(fw)
        btns = df[n]
        if btns:
            if args.compact: print(f"  {C.W}{fs2}{C.RST} {C.DIM}\u2502{C.RST} {C.G}{C.B}{' '.join(btns)}{C.RST}")
            else: print(f"  {C.W}{fs2}{C.RST} {C.DIM}\u2502{C.RST} {' '.join(color_button(b) for b in btns)}")
        else: print(f"  {C.DIM}{fs2} \u2502{C.RST}")
    print(f"  {C.DIM}{dv}\u253c{'\u2500' * 40}{C.RST}")
    bc = {}
    for n in visible:
        for b in df[n]: bc[b] = bc.get(b, 0) + 1
    if bc:
        top = sorted(bc.items(), key=lambda x: x[1], reverse=True)[:5]
        print(f"\n  {C.DIM}Top: {', '.join(f'{b}({c})' for b, c in top)}{C.RST}")
    if len(visible) > 1:
        sp = visible[-1] - visible[0] + 1
        print(f"  {C.DIM}Density: {len(visible)/sp*100:.1f}% ({len(visible)} in {sp} frames){C.RST}")
    if visible:
        print(f"  {C.DIM}Duration: {(visible[-1]-visible[0]+1)/60:.2f}s @ 60fps ({visible[0]}-{visible[-1]}){C.RST}")
    print()


# ════════════════════════════════════════════════════════════════
#  CLI HANDLERS
# ════════════════════════════════════════════════════════════════

def cmd_record(args):
    device = getattr(args, 'device', 'keyboard') or 'keyboard'
    mode = args.mode; save = args.save
    output = args.output or "output.tas"
    if not output.endswith('.tas'): output += '.tas'

    # Controller recording mode
    if device != 'keyboard':
        backend = get_backend(device)
        if backend is None:
            err(f"Backend '{device}' not available.")
            hint = BACKEND_REGISTRY.get(device)
            if hint: info(f"Install: {hint().install_hint()}")
            return
        if not backend.CAN_RECORD:
            err(f"'{device}' cannot record (execute-only backend).")
            info(f"Recording backends: keyboard, xinput, sdl")
            return
        data = TasData(); data.input_method = device
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} ({device})")
        info(f"Device: {device} | Output: {output}\n")
        controller_record(data, backend)
        if data.frames:
            print()
            data.save_executable(output, to_storage=True) if save in ('executable','exec','e') else data.save_simple(output, to_storage=True)
        else: warn("No frames recorded.")
        return

    # Keyboard recording (existing)
    if args.frames:
        data = parse_inline_frames(args.frames); data.input_method = mode
        if not data.frames: err("No valid frames."); return
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (inline)"); info(f"Mode: {mode} | Frames: {len(data.frames)}\n")
        data.save_executable(output, to_storage=True) if save in ('executable','exec','e') else data.save_simple(output, to_storage=True)
    else:
        data = TasData(); data.input_method = mode
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (interactive)"); info(f"Mode: {mode} | Output: {output}\n")
        interactive_record(data)
        if data.frames:
            if not data._user_saved:
                print()
                data.save_executable(output, to_storage=True) if save in ('executable','exec','e') else data.save_simple(output, to_storage=True)
        else: warn("No frames recorded.")


def cmd_edit(args):
    path = resolve_tas_path(args.tas_file)
    if path is None: err(f"Not found: {args.tas_file}"); return
    data = TasData.load(path)
    frm = args.from_frame or 0; to = args.to_frame; save = args.save
    output = args.output or os.path.basename(path)
    print(f"\n  {C.CY}{C.B}cTas edit{C.RST}")
    info(f"File: {path}"); info(f"Frames: {len(data.frames)} | Editing: {frm}{'-'+str(to) if to else '+'}\n")
    show_list(data, frm); print()
    interactive_record(data, start=frm, end=to)
    if data.frames:
        if not data._user_saved:
            print()
            data.save_executable(output, to_storage=True) if save in ('executable','exec','e') else data.save_simple(output, to_storage=True)
    else: warn("No frames.")


def cmd_exec(args):
    path = resolve_tas_path(args.tas_file)
    if path is None:
        err(f"Not found: {args.tas_file}")
        if STORAGE_TAS.exists():
            fs = sorted(f.name for f in STORAGE_TAS.iterdir() if f.is_file())
            if fs: info("Available:"); [print(f"    {C.W}{f}{C.RST}") for f in fs]
        return
    data = TasData.load(path)
    if data.has_macros(): data.frames = data.resolve_macros()
    timer = args.timer if args.timer is not None else 3.0
    mode = args.exec_mode or "tap"
    sync = getattr(args, 'sync', False)
    device = getattr(args, 'device', 'keyboard') or 'keyboard'
    run_executor(data, timer, mode, sync, device)


def cmd_backends(args):
    list_backends()


def cmd_delete(args):
    path = args.tas_file; mode = args.delete_mode or "tas"; deleted = []
    if os.path.exists(path): os.remove(path); deleted.append(path)
    if not path.endswith('.tas'):
        p = path + '.tas'
        if os.path.exists(p): os.remove(p); deleted.append(p)
    dirs = [("tas", STORAGE_TAS)]
    if mode == "all": dirs += [("exe", STORAGE_EXE), ("sh", STORAGE_SH)]
    for _, sd in dirs:
        t = sd / os.path.basename(path)
        if t.exists(): os.remove(t); deleted.append(str(t))
        if mode == "all":
            for ext in ('.bat', '.sh'):
                s = sd / (os.path.basename(path) + ext)
                if s.exists(): os.remove(s); deleted.append(str(s))
    for d in deleted: ok(f"Deleted: {d}")
    if not deleted: warn("Not found.")


def cmd_convert(args):
    inp = args.input; out = args.output; mode = args.convert_mode or "auto"
    if not os.path.exists(inp): err(f"Not found: {inp}"); return
    if mode == "auto":
        if inp.endswith('.tas') and (out.endswith('.txt') or out.endswith('.log')): mode = "tas2txt"
        elif (inp.endswith('.txt') or inp.endswith('.log')) and out.endswith('.tas'): mode = "txt2tas"
        else: err("Can't detect direction. Use --mode tas2txt or txt2tas"); return
    if mode == "tas2txt":
        data = TasData.load(inp)
        with open(out, 'w', encoding='utf-8') as f:
            f.write(f"# cTas export v{VERSION}\n# input: {data.input_method}\n# frames: {len(data.frames)}\n#\n")
            for imp in data.imports: f.write(f"# import: {imp}\n")
            if data.imports: f.write("#\n")
            for n in sorted(data.frames): f.write(f"Frame {n:6d}: {', '.join(data.frames[n])}\n")
        ok(f"{inp} -> {out} ({len(data.frames)} frames)")
    elif mode == "txt2tas":
        data = TasData(); data.input_method = "converted"; count = 0
        with open(inp, 'r', encoding='utf-8') as f:
            for line in f:
                l = line.strip()
                if not l or l.startswith('#') or ':' not in l: continue
                if l.lower().startswith('frame'):
                    try: p = l.split(':', 1); n = int(p[0].split()[-1]); btns = validate(p[1])
                    except: continue
                else:
                    try: p = l.split(':', 1); n = int(p[0].strip()); btns = validate(p[1])
                    except: continue
                if btns: data.frames[n] = btns; count += 1
                data.total_frames = max(data.total_frames, n + 1)
        if count == 0: warn("No frames found."); return
        data.save_executable(out, to_storage=True); ok(f"{inp} -> {out} ({count} frames)")


def cmd_push(args):
    fn = args.file; folder = args.folder
    if not os.path.exists(fn):
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(fn + ext): fn = fn + ext; break
        else: err(f"Not found: {args.file}"); return
    dd = get_storage_path(folder)
    if dd is None: err(f"Invalid folder: {folder}"); info("Use: tas, exe, sh, macros"); return
    if not ensure_storage(): return
    dest = dd / os.path.basename(fn)
    if dest.exists():
        r = input(f"  {C.Y}'{dest.name}' exists in {dd.name}/{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    shutil.copy2(str(fn), str(dest)); ok(f"Push: {os.path.basename(fn)} -> {dd}")


def cmd_pull(args):
    fn = args.file; folder = args.folder
    sd = get_storage_path(folder)
    if sd is None: err(f"Invalid folder: {folder}"); return
    ensure_storage(); src = sd / fn
    if not src.exists():
        cs = [f for f in sd.iterdir() if f.is_file() and f.name.startswith(fn)]
        if len(cs) == 1: src = cs[0]
        elif len(cs) > 1: err("Ambiguous:"); [info(f"  {c.name}") for c in cs]; return
        else: err(f"Not found in {sd.name}/: {fn}"); return
    dest = Path.cwd() / src.name
    if dest.exists():
        r = input(f"  {C.Y}'{dest.name}' exists in CWD{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    shutil.copy2(str(src), str(dest)); ok(f"Pull: {src.name} -> {os.getcwd()}")


def cmd_commit(args):
    fn = args.file; folder = args.folder
    if not os.path.exists(fn):
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(fn + ext): fn = fn + ext; break
        else: err(f"Not found: {args.file}"); return
    dd = get_storage_path(folder)
    if dd is None: err(f"Invalid folder: {folder}"); return
    if not ensure_storage(): return
    dest = dd / os.path.basename(fn)
    if dest.exists():
        r = input(f"  {C.Y}'{dest.name}' exists in {dd.name}/{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    shutil.move(str(fn), str(dest)); ok(f"Commit: {os.path.basename(fn)} -> {dd}")


def cmd_rollback(args):
    fn = args.file; folder = args.folder
    sd = get_storage_path(folder)
    if sd is None: err(f"Invalid folder: {folder}"); return
    ensure_storage(); src = sd / fn
    if not src.exists():
        cs = [f for f in sd.iterdir() if f.is_file() and f.name.startswith(fn)]
        if len(cs) == 1: src = cs[0]
        elif len(cs) > 1: err("Ambiguous:"); [info(f"  {c.name}") for c in cs]; return
        else: err(f"Not found in {sd.name}/: {fn}"); return
    dest = Path.cwd() / src.name
    if dest.exists():
        r = input(f"  {C.Y}'{dest.name}' exists in CWD{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    shutil.move(str(src), str(dest)); ok(f"Rollback: {src.name} -> {os.getcwd()}")


def cmd_storage(args): list_storage()


def cmd_macros(args):
    ensure_storage()
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Macros: {STORAGE_MACROS} \u2550\u2550\u2550{C.RST}\n")
    macros = TasData.list_macros()
    if not macros:
        print(f"  {C.DIM}(no macros){C.RST}\n  {C.DIM}Create: cTas macro create NAME \"0:UP\" \"1:DOWN\"{C.RST}\n"); return
    nw = max(len(m[0]) for m in macros) + 2
    print(f"  {C.DIM}{'NAME':<{nw}} {'FRAMES':>8}  {'METHOD':<12} {'SIZE':>10}{C.RST}")
    print(f"  {C.DIM}{'\u2500'*nw} {'\u2500'*8}  {'\u2500'*12} {'\u2500'*10}{C.RST}")
    for name, path, meta in macros:
        sz = f"{meta['size']} B" if meta['size'] < 1024 else f"{meta['size']/1024:.1f} KB"
        print(f"  {C.G}{C.B}@{name:<{nw-1}}{C.RST} {C.W}{meta['frames']:>8}  {C.DIM}{meta['input']:<12} {sz:>10}{C.RST}")
    print(f"\n  {C.DIM}Total: {len(macros)} macro(s){C.RST}")
    print(f"  {C.DIM}Use: #import {macros[0][0]}.tas / 100:@{macros[0][0]}{C.RST}\n")


def cmd_macro_create(args):
    name = args.name
    if not name: err("Name required."); return
    if name.endswith('.tas'): name = name[:-4]
    ensure_storage(); dest = STORAGE_MACROS / f"{name}.tas"
    if dest.exists():
        r = input(f"  {C.Y}'{name}' exists{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    if args.frames:
        data = parse_inline_frames(args.frames); data.input_method = "macro"
        if not data.frames: err("No valid frames."); return
        with open(dest, 'w', encoding='utf-8') as f:
            data._write_header(f); f.write("#\n")
            for n in sorted(data.frames): f.write(f"{n}:{','.join(data.frames[n])}\n")
        ok(f"@{name} created: {dest}"); info(f"Frames: {len(data.frames)}")
    else: err("Provide frames or use: cTas macro record NAME")


def cmd_macro_record(args):
    name = args.name
    if not name: err("Name required."); return
    if name.endswith('.tas'): name = name[:-4]
    ensure_storage(); dest = STORAGE_MACROS / f"{name}.tas"
    if dest.exists():
        r = input(f"  {C.Y}'{name}' exists{C.RST}\n  Overwrite? [y/N]: ").strip().lower()
        if r != 'y': warn("Cancelled."); return
    data = TasData(); data.input_method = "macro"
    print(f"\n  {C.CY}{C.B}Recording macro @{name}{C.RST}\n")
    interactive_record(data)
    if data.frames:
        print()
        with open(dest, 'w', encoding='utf-8') as f:
            data._write_header(f); f.write("#\n")
            for n in sorted(data.frames): f.write(f"{n}:{','.join(data.frames[n])}\n")
        ok(f"@{name} created: {dest}"); info(f"Frames: {len(data.frames)}")
    else: warn("No frames recorded.")


def cmd_macro_delete(args):
    name = args.name
    if not name: err("Name required."); return
    if name.endswith('.tas'): name = name[:-4]
    ensure_storage(); t = STORAGE_MACROS / f"{name}.tas"
    if t.exists(): os.remove(t); ok(f"@{name} deleted: {t}")
    else: err(f"Not found: @{name}")


def cmd_macro_info(args):
    name = args.name
    if not name: err("Name required."); return
    if name.endswith('.tas'): name = name[:-4]
    ensure_storage(); t = STORAGE_MACROS / f"{name}.tas"
    if not t.exists():
        for d in [STORAGE_TAS, Path('.')]:
            c = d / f"{name}.tas"
            if c.exists(): t = c; break
        else: err(f"Not found: @{name}"); return
    data = TasData.load(str(t))
    if not data.frames: err(f"Empty: @{name}"); return
    sf = sorted(data.frames.keys()); mf = max(sf); fw = max(4, len(str(mf)))
    print(f"\n  {C.CY}{C.B}\u2550\u2550\u2550 Macro: @{name} \u2550\u2550\u2550{C.RST}")
    print(f"  {C.DIM}Method: {data.input_method} | Frames: {len(data.frames)} | Duration: {(mf-min(sf)+1)/60:.2f}s{C.RST}\n")
    dv = "\u2500" * (fw + 2); print(f"  {C.DIM}{dv}\u253c{'\u2500'*30}{C.RST}")
    for n in sf:
        fs2 = str(n).zfill(fw)
        print(f"  {C.W}{fs2}{C.RST} {C.DIM}\u2502{C.RST} {' '.join(color_button(b) for b in data.frames[n])}")
    print(f"  {C.DIM}{dv}\u253c{'\u2500'*30}{C.RST}")
    print(f"  {C.DIM}Use: #import {name}.tas / 100:@{name}{C.RST}\n")


def _dispatch_macro(args):
    a = args.macro_action.lower()
    if a in ('create','new','add'): cmd_macro_create(args)
    elif a in ('record','rec'): cmd_macro_record(args)
    elif a in ('delete','del','rm','remove'): cmd_macro_delete(args)
    elif a in ('info','show','view'): cmd_macro_info(args)
    elif a in ('list','ls'): cmd_macros(args)
    else: err(f"Unknown: {a}"); info("Use: create, record, delete, info, list")


# ════════════════════════════════════════════════════════════════
#  HELP SYSTEM
# ════════════════════════════════════════════════════════════════

HELP_TOPICS = {
"record": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas record \u2550\u2550\u2550{C.RST}\n  {C.W}Record frame-by-frame inputs.{C.RST}\n  {C.B}USAGE:{C.RST} cTas record [-d DEVICE] [options] [frames...]\n  {C.B}OPTIONS:{C.RST}\n    -d, --device    keyboard|xinput|sdl (default: keyboard)\n    -m, --mode      keyboard|controller|misto\n    -s, --save      executable|data\n    -o, --output    Filename\n  {C.B}EXAMPLES:{C.RST}\n    {C.G}cTas record -d keyboard{C.RST}   Interactive keyboard\n    {C.G}cTas record -d xinput{C.RST}     Xbox controller polling\n    {C.G}cTas record -d sdl{C.RST}        SDL/pygame controller""",
"edit": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas edit \u2550\u2550\u2550{C.RST}\n  {C.W}Edit existing .tas interactively.{C.RST}\n  {C.B}USAGE:{C.RST} cTas edit FILE [FROM] [TO]""",
"exec": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas exec \u2550\u2550\u2550{C.RST}\n  {C.W}Execute a .tas with countdown.{C.RST}\n  {C.B}USAGE:{C.RST} cTas exec FILE [TIMER] [MODE] [-d DEVICE] [--sync]\n  {C.B}DEVICES:{C.RST}\n    {C.G}keyboard{C.RST}   pynput + pyautogui (default)\n    {C.G}vgamepad{C.RST}   Virtual Xbox 360 controller\n    {C.G}vigem{C.RST}      Virtual DualShock 4 controller\n    {C.G}misto{C.RST}     keyboard + vgamepad mixed\n  {C.B}MODES:{C.RST}\n    {C.G}tap{C.RST}     Press and release each frame\n    {C.G}hold{C.RST}    Hold keys across frames\n  {C.B}OPTIONS:{C.RST}\n    --sync  Deterministic timing\n  {C.B}EXAMPLES:{C.RST}\n    {C.G}cTas exec output.tas 3 -d keyboard{C.RST}\n    {C.G}cTas exec output.tas 5 hold -d vgamepad{C.RST}\n    {C.G}cTas exec output.tas 3 -d misto --sync{C.RST}""",
"backends": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas backends \u2550\u2550\u2550{C.RST}\n  {C.W}List available input backends.{C.RST}\n\n  {C.B}BACKENDS:{C.RST}\n    keyboard    pynput + pyautogui     (record + execute)\n    xinput      Xbox via XInput        (record, Windows)\n    vgamepad    Virtual Xbox 360        (execute, vgamepad lib)\n    sdl         SDL2 / pygame          (record, cross-platform)\n    vigem       Virtual DualShock 4     (execute, vgamepad lib)\n    misto       keyboard + vgamepad    (execute, mixed)""",
"timeline": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas timeline \u2550\u2550\u2550{C.RST}\n  {C.W}Visual color-coded timeline.{C.RST}\n  {C.B}USAGE:{C.RST} cTas timeline FILE [--from N] [--to N] [-g] [-c]""",
"stats": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas stats \u2550\u2550\u2550{C.RST}\n  {C.W}Replay analytics and statistics.{C.RST}\n  {C.B}USAGE:{C.RST} cTas stats FILE [--heatmap]\n  Shows: Overview, Metrics, Button frequency, Hold duration, Combos, Heatmap, Mouse movement""",
"recmouse": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas recmouse \u2550\u2550\u2550{C.RST}\n  {C.W}Mouse position recorder.{C.RST}\n  Ctrl+Alt+C = capture | Esc = finish""",
"macros": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas macros \u2550\u2550\u2550{C.RST}\n  {C.W}List available macros.{C.RST}""",
"macro": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas macro \u2550\u2550\u2550{C.RST}\n  {C.W}Manage macros.{C.RST}\n  cTas macro create NAME [frames...]\n  cTas macro record NAME\n  cTas macro delete NAME\n  cTas macro info NAME""",
"delete": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas delete \u2550\u2550\u2550{C.RST}\n  {C.W}Delete files from CWD and storage.{C.RST}\n  cTas delete FILE [tas|all]""",
"convert": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas convert \u2550\u2550\u2550{C.RST}\n  {C.W}Convert .tas <-> .txt.{C.RST}""",
"push": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas push \u2550\u2550\u2550{C.RST}\n  {C.W}COPY CWD -> storage.{C.RST}\n  Folders: tas, exe, sh, macros""",
"pull": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas pull \u2550\u2550\u2550{C.RST}\n  {C.W}COPY storage -> CWD.{C.RST}""",
"commit": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas commit \u2550\u2550\u2550{C.RST}\n  {C.W}MOVE CWD -> storage.{C.RST}""",
"rollback": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas rollback \u2550\u2550\u2550{C.RST}\n  {C.W}MOVE storage -> CWD.{C.RST}""",
"storage": f"""{C.CY}{C.B}\n  \u2550\u2550\u2550 cTas storage \u2550\u2550\u2550{C.RST}\n  {C.W}Display storage contents.{C.RST}\n  Location: {STORAGE_ROOT}""",
}


def show_general_help():
    print(f"""{C.CY}{C.B}
   \u2554\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2557
   \u2551     cTas v{VERSION}                      \u2551
   \u2551     Multi-Device TAS CLI              \u2551
   \u255a\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u255d{C.RST}

  {C.W}Tool-Assisted Speedrun Input Recorder, Executor & Storage{C.RST}

  {C.B}COMMANDS:{C.RST}

    {C.G}record{C.RST}      Record inputs [-d keyboard|xinput|sdl]
    {C.G}edit{C.RST}        Edit existing .tas file
    {C.G}exec{C.RST}        Execute [-d keyboard|vgamepad|vigem|misto]
    {C.G}timeline{C.RST}    Visual timeline
    {C.G}stats{C.RST}       Replay analytics & statistics
    {C.G}backends{C.RST}    List available input backends
    {C.G}recmouse{C.RST}    Record mouse positions
    {C.G}delete{C.RST}      Delete files
    {C.G}convert{C.RST}     Convert .tas <-> .txt

    {C.G}macros{C.RST}      List macros
    {C.G}macro{C.RST}       Create / record / delete / info
    {C.G}push/pull{C.RST}   Copy between CWD and storage
    {C.G}commit/rollback{C.RST}  Move between CWD and storage
    {C.G}storage{C.RST}     Show storage contents

  {C.B}MULTI-DEVICE:{C.RST}

    {C.DIM}Record with any input device:{C.RST}
    {C.G}cTas record -d keyboard{C.RST}      Keyboard + mouse
    {C.G}cTas record -d xinput{C.RST}        Xbox controller (Win)
    {C.G}cTas record -d sdl{C.RST}           SDL/pygame controller

    {C.DIM}Execute on any output device:{C.RST}
    {C.G}cTas exec output.tas -d keyboard{C.RST}    Keyboard + mouse
    {C.G}cTas exec output.tas -d vgamepad{C.RST}    Virtual Xbox 360
    {C.G}cTas exec output.tas -d vigem{C.RST}       Virtual DS4
    {C.G}cTas exec output.tas -d misto{C.RST}       KB + gamepad

    {C.DIM}Controller button format in .tas:{C.RST}
    {C.W}0:A,B{C.RST}                        Face buttons
    {C.W}10:DPAD_DOWN,LB{C.RST}              DPad & bumpers
    {C.W}20:LT(0.8),RT(0.5){C.RST}          Triggers
    {C.W}30:LSTICK(0.5,0.0){C.RST}          Analog sticks

    {C.DIM}Help:{C.RST}
    {C.G}cTas help backends{C.RST}
    {C.G}cTas help exec{C.RST}
""")


def show_detailed_help(topic):
    topic = topic.lower().strip()
    if topic in HELP_TOPICS: print(HELP_TOPICS[topic])
    else: err(f"Unknown: {topic}"); info(f"Available: {', '.join(sorted(HELP_TOPICS.keys()))}")


# ════════════════════════════════════════════════════════════════
#  ARGPARSE
# ════════════════════════════════════════════════════════════════

def create_parser():
    parser = argparse.ArgumentParser(prog='cTas', add_help=False, description=f'cTas v{VERSION}')
    parser.add_argument('--version', action='version', version=f'cTas v{VERSION}')
    parser.add_argument('-h', '--help', nargs='?', const='__general__', default=None)
    sub = parser.add_subparsers(dest='command')

    rec = sub.add_parser('record', add_help=False)
    rec.add_argument('-m', '--mode', default='keyboard')
    rec.add_argument('-s', '--save', default='executable')
    rec.add_argument('-o', '--output', default=None)
    rec.add_argument('-d', '--device', default='keyboard')
    rec.add_argument('frames', nargs='*')
    rec.set_defaults(func=cmd_record)

    ed = sub.add_parser('edit', add_help=False)
    ed.add_argument('tas_file')
    ed.add_argument('from_frame', type=int, nargs='?', default=0)
    ed.add_argument('to_frame', type=int, nargs='?', default=None)
    ed.add_argument('-s', '--save', default='executable')
    ed.add_argument('-o', '--output', default=None)
    ed.set_defaults(func=cmd_edit)

    ex = sub.add_parser('exec', add_help=False)
    ex.add_argument('tas_file')
    ex.add_argument('timer', type=float, nargs='?', default=3.0)
    ex.add_argument('exec_mode', nargs='?', default='tap')
    ex.add_argument('-d', '--device', default='keyboard')
    ex.add_argument('--sync', action='store_true', default=False)
    ex.set_defaults(func=cmd_exec)

    tl = sub.add_parser('timeline', add_help=False)
    tl.add_argument('tas_file')
    tl.add_argument('--from', dest='tl_from', type=int, default=None)
    tl.add_argument('--to', dest='tl_to', type=int, default=None)
    tl.add_argument('-c', '--compact', action='store_true')
    tl.add_argument('-g', '--gaps', action='store_true')
    tl.set_defaults(func=cmd_timeline)

    st = sub.add_parser('stats', add_help=False)
    st.add_argument('tas_file')
    st.add_argument('--heatmap', '-hm', action='store_true', default=False)
    st.set_defaults(func=cmd_stats)

    be = sub.add_parser('backends', add_help=False)
    be.set_defaults(func=cmd_backends)

    rm = sub.add_parser('recmouse', add_help=False)
    rm.set_defaults(func=cmd_recmouse)

    dl = sub.add_parser('delete', add_help=False)
    dl.add_argument('tas_file'); dl.add_argument('delete_mode', nargs='?', default='tas')
    dl.set_defaults(func=cmd_delete)

    cv = sub.add_parser('convert', add_help=False)
    cv.add_argument('input'); cv.add_argument('output'); cv.add_argument('convert_mode', nargs='?', default='auto')
    cv.set_defaults(func=cmd_convert)

    for name, func in [('push', cmd_push), ('pull', cmd_pull), ('commit', cmd_commit), ('rollback', cmd_rollback)]:
        p = sub.add_parser(name, add_help=False); p.add_argument('file'); p.add_argument('folder'); p.set_defaults(func=func)

    sub.add_parser('storage', add_help=False).set_defaults(func=cmd_storage)
    sub.add_parser('macros', add_help=False).set_defaults(func=cmd_macros)

    mc = sub.add_parser('macro', add_help=False)
    mc.add_argument('macro_action'); mc.add_argument('name', nargs='?', default=None); mc.add_argument('frames', nargs='*')
    mc.set_defaults(func=lambda a: _dispatch_macro(a))

    hp = sub.add_parser('help', add_help=False)
    hp.add_argument('topic', nargs='?', default=None)
    hp.set_defaults(func=lambda a: show_detailed_help(a.topic) if a.topic else show_general_help())

    return parser


# ════════════════════════════════════════════════════════════════
#  MAIN
# ════════════════════════════════════════════════════════════════

def main():
    argv = sys.argv[1:]
    if '--version' in argv: sys.stdout.write(f'cTas v{VERSION}\n'); sys.stdout.flush(); return
    if '--help' in argv or '-h' in argv:
        flag = '--help' if '--help' in argv else '-h'; idx = argv.index(flag)
        if idx + 1 < len(argv) and argv[idx+1] in HELP_TOPICS: show_detailed_help(argv[idx+1]); return
        show_general_help(); return
    if argv and argv[0] == 'help':
        show_detailed_help(argv[1]) if len(argv) >= 2 else show_general_help(); return
    if not argv: show_general_help(); return
    try:
        parser = create_parser(); args = parser.parse_args(argv)
    except SystemExit: return
    except Exception as e: err(f"Parser error: {e}"); show_general_help(); return
    if hasattr(args, 'func'):
        try: args.func(args)
        except KeyboardInterrupt: print(f"\n  {C.DIM}Interrupted.{C.RST}")
        except Exception as e: err(str(e)); sys.exit(1)
    else: show_general_help()


if __name__ == '__main__':
    main()
