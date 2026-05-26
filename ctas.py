#!/usr/bin/env python3
"""
cTas - clienter-tas CLI v4.0
Tool-Assisted Speedrun Input Recorder, Executor & Storage
"""

import argparse, sys, os, stat, time, datetime, subprocess, shutil
from pathlib import Path

VERSION = "4.0"

if os.name == 'nt':
    os.system('')

# ════════════════════════════════════════════════════════════════
#  CORES
# ════════════════════════════════════════════════════════════════

class C:
    RST = "\033[0m";  B   = "\033[1m";  DIM = "\033[2m"
    G   = "\033[32m"; CY  = "\033[36m"; Y   = "\033[33m"
    RD  = "\033[31m"; M   = "\033[35m"; W   = "\033[97m"

def ok(msg):   print(f"  {C.G}✓ {msg}{C.RST}")
def err(msg):  print(f"  {C.RD}✗ {msg}{C.RST}")
def info(msg): print(f"  {C.CY}{msg}{C.RST}")
def warn(msg): print(f"  {C.Y}⚠ {msg}{C.RST}")

# ════════════════════════════════════════════════════════════════
#  HOME E STORAGE
# ════════════════════════════════════════════════════════════════

def get_home():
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
        path  = os.environ.get('HOMEPATH', '\\Users\\Default')
        return Path(drive + path)
    return Path(os.path.expanduser('~'))

HOME         = get_home()
STORAGE_ROOT = HOME / ".clienter-tas"
STORAGE_TAS  = STORAGE_ROOT / "tas"
STORAGE_EXE  = STORAGE_ROOT / "exe"
STORAGE_SH   = STORAGE_ROOT / "sh"

def ensure_storage():
    for folder in (STORAGE_TAS, STORAGE_EXE, STORAGE_SH):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
    if not STORAGE_ROOT.exists():
        err(f"Nao foi possivel criar: {STORAGE_ROOT}")
        return False
    return True

def get_storage_path(name):
    name = name.lower().strip().lstrip('.')
    if name in ("tas",):
        return STORAGE_TAS
    if name in ("exe", "executavel", "executable", "exec", "windows", "bat"):
        return STORAGE_EXE
    if name in ("sh", "shell", "linux", "mac", "bash"):
        return STORAGE_SH
    return None

def list_storage():
    ensure_storage()
    print(f"\n  {C.CY}{C.B}═══ Storage: {STORAGE_ROOT} ═══{C.RST}\n")
    for label, path in [("tas", STORAGE_TAS), ("exe", STORAGE_EXE), ("sh", STORAGE_SH)]:
        if not path.exists():
            print(f"  {C.RD}{label}/{C.RST}  {C.DIM}(nao existe){C.RST}\n")
            continue
        files = sorted(f for f in path.iterdir() if f.is_file())
        print(f"  {C.G}{C.B}{label}/{C.RST}  {C.DIM}({len(files)} arquivo{'s' if len(files) != 1 else ''}){C.RST}")
        for f in files:
            size = f.stat().st_size
            if size < 1024:      sz = f"{size} B"
            elif size < 1024**2: sz = f"{size/1024:.1f} KB"
            else:                sz = f"{size/1024**2:.1f} MB"
            print(f"    {C.W}{f.name:<35} {C.DIM}{sz}{C.RST}")
        if not files:
            print(f"    {C.DIM}(vazio){C.RST}")
        print()

# ════════════════════════════════════════════════════════════════
#  DETECTAR PYTHON
# ════════════════════════════════════════════════════════════════

def find_python():
    for cmd in ("python3", "python", "py"):
        try:
            fl = 0x08000000 if os.name == 'nt' else 0
            r = subprocess.run(
                [cmd, "-c", "import sys; print(sys.executable)"],
                capture_output=True, text=True, timeout=5, creationflags=fl
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    return sys.executable

PYTHON = find_python()

# ════════════════════════════════════════════════════════════════
#  TAS DATA
# ════════════════════════════════════════════════════════════════

class TasData:
    def __init__(self):
        self.input_method = "keyboard"
        self.created = datetime.datetime.now().isoformat(timespec='seconds')
        self.total_frames = 0
        self.rerecords = 0
        self.frames = {}

    def set_frame(self, n, btns):
        if btns:
            self.frames[n] = list(btns)
        elif n in self.frames:
            del self.frames[n]

    def get_frame(self, n):
        return self.frames.get(n, [])

    def save_simple(self, path, to_storage=True):
        if to_storage:
            ensure_storage()
            dest = STORAGE_TAS / os.path.basename(path)
        else:
            dest = Path(path)

        with open(dest, 'w', encoding='utf-8') as f:
            self._hdr(f)
            for n in sorted(self.frames):
                f.write(f"{n}:{','.join(self.frames[n])}\n")
        ok(str(dest))

    def save_executable(self, path, to_storage=True):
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

        fd = '\n'.join(
            f"{n}:{','.join(self.frames[n])}"
            for n in sorted(self.frames)
        )
        script = EXEC_HEADER + f'_FD = """\\\n{fd}\n"""\n' + EXEC_FOOTER

        with open(tas_dest, 'w', encoding='utf-8', newline='\n') as f:
            f.write(script)
        if os.name != 'nt':
            s = os.stat(tas_dest)
            os.chmod(tas_dest, s.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        python_exe = PYTHON.replace("/", "\\")
        tas_win    = str(tas_abs).replace("/", "\\")
        with open(bat_dest, 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(f'@echo off\n')
            f.write(f'"{python_exe}" "{tas_win}" %*\n')

        tas_unix    = str(tas_abs)
        python_unix = PYTHON
        with open(sh_dest, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'#!/bin/bash\n')
            f.write(f'"{python_unix}" "{tas_unix}" "$@"\n')
        if os.name != 'nt':
            s = os.stat(sh_dest)
            os.chmod(sh_dest, s.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        bn = os.path.basename(path)
        if to_storage:
            ok(f"{bn}      → {STORAGE_TAS}")
            ok(f"{bn}.bat  → {STORAGE_EXE}")
            ok(f"{bn}.sh   → {STORAGE_SH}")
            print()
            if os.name == 'nt':
                info(f"Execute: python {STORAGE_TAS / bn} 3")
            else:
                info(f"Execute: {STORAGE_TAS / bn} 3")
        else:
            ok(f"{bn} + {bn}.bat + {bn}.sh")

    def _hdr(self, f):
        f.write(f"#clienter-tas v{VERSION}\n")
        f.write(f"#input:{self.input_method}\n")
        f.write(f"#created:{self.created}\n")
        f.write(f"#total_frames:{self.total_frames}\n")
        f.write(f"#rerecords:{self.rerecords}\n")
        f.write("#\n")

    @classmethod
    def load(cls, path):
        d = cls()
        with open(path, 'r', encoding='utf-8') as f:
            doc = False
            for line in f:
                s = line.strip()
                if s.startswith('"""') or s.startswith("'''"):
                    if doc:
                        doc = False; continue
                    doc = True
                    if s.count('"""') >= 2 or s.count("'''") >= 2:
                        doc = False
                    continue
                if doc:
                    if s.startswith('#') or (':' in s and s[:1].isdigit()):
                        d._p(s)
                    continue
                if s.startswith('#') or (':' in s and s[:1].isdigit()):
                    d._p(s)
        return d

    def _p(self, line):
        line = line.strip()
        if not line:
            return
        if line.startswith('#'):
            c = line[1:]
            if ':' in c:
                k, v = c.split(':', 1)
                k, v = k.strip(), v.strip()
                if k == 'input':
                    self.input_method = v
                elif k == 'created':
                    self.created = v
                elif k == 'total_frames':
                    try: self.total_frames = int(v)
                    except: pass
                elif k == 'rerecords':
                    try: self.rerecords = int(v)
                    except: pass
        elif ':' in line:
            p = line.split(':', 1)
            try:
                n = int(p[0])
                b = p[1].strip()
                if b:
                    self.frames[n] = [x.strip() for x in b.split(',') if x.strip()]
                self.total_frames = max(self.total_frames, n + 1)
            except:
                pass

# ════════════════════════════════════════════════════════════════
#  EXECUTOR TEMPLATE
# ════════════════════════════════════════════════════════════════

EXEC_HEADER = r'''#!/usr/bin/env python3
import sys, time, subprocess
try:
    from pynput.keyboard import Controller as _KB, Key
    from pynput.mouse import Controller as _MB, Button
except ImportError:
    print("\n  Instalando pynput...")
    try:
        subprocess.check_call([sys.executable,"-m","pip","install","pynput","-q"])
        from pynput.keyboard import Controller as _KB, Key
        from pynput.mouse import Controller as _MB, Button
    except Exception as e:
        print(f"\n  ERRO: {e}"); print("  pip install pynput"); sys.exit(1)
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
    if not frames:print('  Nenhum frame.');return
    mf=max(frames.keys())
    print(f'\n  cTas executor v4.0')
    print(f'  Frames:{len(frames)} | Duracao:{mf/60:.2f}s | Modo:{mode}')
    if timer>0:
        print(f'\n  Troque para a janela do jogo!\n')
        t0=time.time()
        while True:
            rem=max(0,timer-(time.time()-t0));pct=1-(rem/timer) if timer>0 else 1
            fl=int(30*pct);bar=chr(9608)*fl+chr(9617)*(30-fl)
            print(f'\r  {bar} {rem:5.1f}s',end='',flush=True)
            if rem<=0:break
            time.sleep(0.05)
        print(f'\n\n  Executando ({mode})...\n')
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
    print(f'\n  Concluido! {total} inputs em {tt:.2f}s')
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('\n  Interrompido.')
'''

# ════════════════════════════════════════════════════════════════
#  UTILITÁRIOS
# ════════════════════════════════════════════════════════════════

def validate(raw):
    raw = raw.strip()
    if not raw:
        return []
    for s in [',', '+']:
        raw = raw.replace(s, ' ')
    r, seen = [], []
    for t in raw.split():
        t = t.strip()
        if not t:
            continue
        if t.startswith('\\'):
            t = t[1:]
        if not t:
            continue
        tu = t.upper()
        if tu in seen:
            continue
        seen.append(tu)
        r.append(t)
    return r

def parse_inline_frames(strings):
    data = TasData()
    for s in strings:
        if ':' not in s:
            continue
        p = s.split(':', 1)
        try:
            n = int(p[0])
            btns = [b.strip() for b in p[1].split(',') if b.strip()]
            if btns:
                data.frames[n] = btns
            data.total_frames = max(data.total_frames, n + 1)
        except ValueError:
            warn(f"Ignorado: {s}")
    return data

def clear():
    os.system('cls' if os.name == 'nt' else 'clear')

def banner():
    print(f"""{C.CY}{C.B}
   ╔═══════════════════════════════════════╗
   ║     cTas v{VERSION}                      ║
   ║     clienter-tas CLI                  ║
   ╚═══════════════════════════════════════╝{C.RST}
""")

def show_list(data, cur=None, ctx=10):
    if not data.frames:
        print(f"  {C.DIM}(nenhum frame){C.RST}")
        return
    sf = sorted(data.frames)
    if cur is not None:
        vis = [n for n in sf if abs(n - cur) <= ctx]
        if not vis:
            vis = sf[-ctx:]
    else:
        vis = sf[-30:]
    if vis and vis[0] > sf[0]:
        print(f"  {C.DIM}  ... ({len([n for n in sf if n < vis[0]])} anteriores){C.RST}")
    for n in vis:
        bs = f"{C.G}{C.B}[{','.join(data.frames[n])}]{C.RST}"
        mk = f"{C.Y} ▶{C.RST}" if n == cur else "  "
        print(f"  {mk}{C.CY}Frame[{C.B}{n}{C.RST}{C.CY}]{C.RST} = {bs}")
    if vis and vis[-1] < sf[-1]:
        print(f"  {C.DIM}  ... ({len([n for n in sf if n > vis[-1]])} seguintes){C.RST}")
    print(f"\n  {C.DIM}Total: {len(data.frames)} | Ultimo: Frame[{sf[-1]}]{C.RST}")

def show_interactive_help():
    print(f"\n  {C.Y}{C.B}COMANDOS DO MODO INTERATIVO{C.RST}")
    for c, d in [
        ("undo/u    ", "Desfazer"),    ("goto N    ", "Ir p/ frame"),
        ("del [N]   ", "Deletar"),     ("copy/paste", "Copiar/colar"),
        ("skip [N]  ", "Pular N"),     ("list/ls   ", "Ver frames"),
        ("save      ", "Salvar"),      ("info      ", "Stats"),
        ("help/?    ", "Ajuda"),       ("quit/q    ", "Sair"),
    ]:
        print(f"    {C.Y}{c:<11}{C.W}{d}{C.RST}")
    print()

# ════════════════════════════════════════════════════════════════
#  MODO INTERATIVO
# ════════════════════════════════════════════════════════════════

def interactive_record(data, start=0, end=None):
    fr = start
    clip = []
    hist = []
    print(f"  {C.G}{C.B}Modo interativo{C.RST}")
    print(f"  {C.DIM}help/? = ajuda | quit/q = sair{C.RST}\n")

    while True:
        if end is not None and fr > end:
            warn(f"Frame {end} atingido.")
            break
        cur = data.get_frame(fr)
        cur_str = f" {C.DIM}[{','.join(cur)}]{C.RST}" if cur else ""
        try:
            raw = input(
                f"  {C.CY}Frame[{C.B}{fr}{C.RST}{C.CY}]{C.RST}{cur_str} = "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        tk  = raw.split()[0].lower() if raw else ""
        esc = raw.startswith('\\')

        # ── comandos ────────────────────────────────────────────
        if not esc and tk in ("q", "quit", "sair"):
            break

        if not esc and tk in ("help", "ajuda", "h", "?"):
            show_interactive_help(); continue

        if not esc and tk in ("undo", "voltar", "u"):
            if hist:
                of, ob = hist.pop()
                if ob:
                    data.frames[of] = ob
                elif of in data.frames:
                    del data.frames[of]
                fr = of
                print(f"  {C.Y}↩ Frame[{of}]{C.RST}")
            else:
                err("Nada.")
            continue

        if not esc and tk in ("list", "lista", "ls"):
            show_list(data, fr); continue

        if not esc and tk == "info":
            print(f"  {C.CY}Frames: {len(data.frames)} | "
                  f"Rerecords: {data.rerecords}{C.RST}")
            continue

        if not esc and tk == "save":
            n = input(f"  {C.CY}Nome [output.tas]: {C.RST}").strip()
            if not n:
                n = "output.tas"
            if not n.endswith('.tas'):
                n += '.tas'
            data.save_executable(n, to_storage=True)
            continue

        if not esc and tk == "goto":
            p = raw.split()
            if len(p) >= 2 and p[1].isdigit():
                fr = int(p[1])
                print(f"  {C.Y}→ Frame[{fr}]{C.RST}")
            else:
                err("Uso: goto N")
            continue

        if not esc and tk in ("del", "delete", "deletar"):
            p = raw.split()
            tg = int(p[1]) if len(p) >= 2 and p[1].isdigit() else fr
            if tg in data.frames:
                hist.append((tg, data.frames[tg][:]))
                del data.frames[tg]
                print(f"  {C.RD}✕ Frame[{tg}]{C.RST}")
            else:
                print(f"  {C.DIM}Vazio{C.RST}")
            continue

        if not esc and tk in ("copy", "copiar"):
            p = raw.split()
            tg = int(p[1]) if len(p) >= 2 and p[1].isdigit() else fr
            if tg in data.frames:
                clip = data.frames[tg][:]
                print(f"  {C.Y}📋 {','.join(clip)}{C.RST}")
            else:
                clip = []
                print(f"  {C.Y}📋 Vazio{C.RST}")
            continue

        if not esc and tk in ("paste", "colar"):
            if clip:
                hist.append((fr, data.get_frame(fr)[:]))
                data.set_frame(fr, clip[:])
                print(f"  {C.G}📋 Colado{C.RST}")
            else:
                err("Vazio")
            continue

        if not esc and tk in ("skip", "pular"):
            p = raw.split()
            a = int(p[1]) if len(p) >= 2 and p[1].isdigit() else 1
            fr += a
            data.total_frames = max(data.total_frames, fr + 1)
            print(f"  {C.Y}→ +{a} → Frame[{fr}]{C.RST}")
            continue

        if not esc and tk in ("rename", "renomear"):
            p = raw.split(None, 2)
            if len(p) >= 3 and p[1].isdigit():
                tg = int(p[1])
                if tg in data.frames:
                    nb = [b.strip() for b in p[2].replace(',', ' ').split() if b.strip()]
                    data.frames[tg] = nb
                    print(f"  {C.Y}✏ {','.join(nb)}{C.RST}")
                else:
                    err("Nao existe")
            else:
                err("Uso: rename N BOTOES")
            continue

        # ── número puro → pular ─────────────────────────────────
        if raw.lstrip('-').isdigit():
            fr = max(0, int(raw))
            data.total_frames = max(data.total_frames, fr + 1)
            print(f"  {C.Y}→ Frame[{fr}]{C.RST}")
            continue

        # ── enter vazio → lag frame ─────────────────────────────
        if not raw:
            hist.append((fr, data.get_frame(fr)[:]))
            if fr in data.frames:
                del data.frames[fr]
            fr += 1
            data.total_frames = max(data.total_frames, fr + 1)
            continue

        # ── botões ──────────────────────────────────────────────
        buttons = validate(raw)
        if not buttons:
            print(f"  {C.DIM}(vazio){C.RST}")
            continue
        hist.append((fr, data.get_frame(fr)[:]))
        data.set_frame(fr, buttons)
        print(f"  {C.DIM}  └─ {C.G}{C.B}{','.join(buttons)}{C.RST}")
        fr += 1
        data.total_frames = max(data.total_frames, fr + 1)

    data.total_frames = max(data.total_frames, fr + 1)

# ════════════════════════════════════════════════════════════════
#  EXECUTOR INLINE
# ════════════════════════════════════════════════════════════════

def run_executor(data, timer=3.0, mode="tap"):
    if not data.frames:
        err("Nenhum frame."); return
    mf = max(data.frames)
    print(f"\n  {C.CY}{C.B}cTas executor{C.RST}")
    print(f"  Frames: {len(data.frames)} | Duracao: {mf/60:.2f}s | Modo: {mode}")

    try:
        from pynput.keyboard import Controller as _KB, Key
        from pynput.mouse import Controller as _MB, Button
        hp = True
        print(f"  Motor: {C.G}pynput{C.RST}")
    except ImportError:
        warn("Instalando pynput...")
        try:
            fl = 0x08000000 if os.name == 'nt' else 0
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "pynput", "-q"],
                creationflags=fl
            )
            from pynput.keyboard import Controller as _KB, Key
            from pynput.mouse import Controller as _MB, Button
            hp = True
            ok("pynput instalado")
        except Exception as e:
            err(f"{e}")
            err("pip install pynput")
            return

    KM = {
        'UP': Key.up, 'DOWN': Key.down, 'LEFT': Key.left, 'RIGHT': Key.right,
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
        KM[f'F{i}'] = getattr(Key, f'f{i}')
    MM = {'MOUSE1': Button.left, 'MOUSE2': Button.right, 'MOUSE3': Button.middle}

    def res(btn):
        u = btn.upper()
        if u == 'MWHEELUP':   return ('scroll', 1)
        if u == 'MWHEELDOWN': return ('scroll', -1)
        if u in MM:           return ('m', MM[u])
        if u in KM:           return ('k', KM[u])
        return ('k', btn)

    if timer > 0:
        print(f"\n  {C.Y}Troque para a janela do jogo!{C.RST}\n")
        t0 = time.time()
        while True:
            rem = max(0, timer - (time.time() - t0))
            pct = 1 - (rem / timer) if timer > 0 else 1
            fl  = int(30 * pct)
            bar = '█' * fl + '░' * (30 - fl)
            print(f'\r  {C.Y}{bar} {rem:5.1f}s{C.RST}', end='', flush=True)
            if rem <= 0:
                break
            time.sleep(0.05)
        print(f'\n\n  {C.G}{C.B}▶ Executando ({mode})...{C.RST}\n')

    kb = _KB(); ms = _MB()
    total = 0; t0 = time.time()

    def dp(k):
        try:
            if k[0] == 'k': kb.press(k[1])
            else:            ms.press(k[1])
        except: pass

    def dr(k):
        try:
            if k[0] == 'k': kb.release(k[1])
            else:            ms.release(k[1])
        except: pass

    if mode == "hold":
        pressed = set()
        for fr in range(mf + 1):
            fs = time.time()
            cur = data.frames.get(fr, [])
            need = set(); scrolls = []
            for btn in cur:
                r = res(btn)
                if r[0] == 'scroll': scrolls.append(r[1])
                else:                need.add(r)
            for k in (pressed - need): dr(k)
            for k in (need - pressed): dp(k)
            for s in scrolls:
                try: ms.scroll(0, s)
                except: pass
            pressed = need
            if cur:
                el = time.time() - t0; total += len(cur)
                print(f'  {C.DIM}[{el:7.3f}s]{C.RST} Frame {fr:6d}  '
                      f'{C.G}[{",".join(sorted(cur))}]{C.RST}')
            dt = 1.0 / 60.0 - (time.time() - fs)
            if dt > 0: time.sleep(dt)
        for k in pressed: dr(k)
    else:
        for fr in range(mf + 1):
            fs = time.time()
            cur = data.frames.get(fr, [])
            keys = []; scrolls = []
            for btn in cur:
                r = res(btn)
                if r[0] == 'scroll': scrolls.append(r[1])
                else:                keys.append(r)
            for k in keys: dp(k)
            for s in scrolls:
                try: ms.scroll(0, s)
                except: pass
            if cur:
                el = time.time() - t0; total += len(cur)
                print(f'  {C.DIM}[{el:7.3f}s]{C.RST} Frame {fr:6d}  '
                      f'{C.G}[{",".join(sorted(cur))}]{C.RST}')
            dt = 1.0 / 60.0 - (time.time() - fs)
            if dt > 0: time.sleep(dt)
            for k in keys: dr(k)

    tt = time.time() - t0
    print(f'\n  {C.G}{C.B}✓ Concluido!{C.RST} {total} inputs em {tt:.2f}s')

# ════════════════════════════════════════════════════════════════
#  COMANDOS PRINCIPAIS
# ════════════════════════════════════════════════════════════════

def cmd_record(args):
    mode   = args.mode
    save   = args.save
    output = args.output or "output.tas"
    if not output.endswith('.tas'):
        output += '.tas'

    if args.frames:
        data = parse_inline_frames(args.frames)
        data.input_method = mode
        if not data.frames:
            err("Nenhum frame valido."); return
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (inline)")
        info(f"Modo: {mode} | Frames: {len(data.frames)}\n")
        if save in ('executable', 'exec', 'e'):
            data.save_executable(output, to_storage=True)
        else:
            data.save_simple(output, to_storage=True)
    else:
        data = TasData()
        data.input_method = mode
        print(f"\n  {C.CY}{C.B}cTas record{C.RST} (interativo)")
        info(f"Modo: {mode} | Saida: {output}\n")
        interactive_record(data)
        if data.frames:
            print()
            if save in ('executable', 'exec', 'e'):
                data.save_executable(output, to_storage=True)
            else:
                data.save_simple(output, to_storage=True)
        else:
            warn("Nenhum frame gravado.")

def cmd_edit(args):
    path = args.tas_file
    if not os.path.exists(path):
        alt = STORAGE_TAS / path
        if alt.exists():
            path = str(alt)
        else:
            if not path.endswith('.tas'):
                path += '.tas'
            alt = STORAGE_TAS / path
            if alt.exists():
                path = str(alt)
            else:
                err(f"Nao encontrado: {args.tas_file}")
                info(f"Procurado no cwd e em {STORAGE_TAS}")
                return

    data = TasData.load(path)
    frm    = args.from_frame or 0
    to     = args.to_frame
    save   = args.save
    output = args.output or os.path.basename(path)

    print(f"\n  {C.CY}{C.B}cTas edit{C.RST}")
    info(f"Arquivo: {path}")
    info(f"Frames: {len(data.frames)} | Editando: {frm}"
         f"{'-' + str(to) if to else '+'}\n")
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
        warn("Nenhum frame.")

def cmd_exec(args):
    path = args.tas_file
    if not os.path.exists(path):
        alt = STORAGE_TAS / path
        if alt.exists():
            path = str(alt)
        else:
            if not path.endswith('.tas'):
                path += '.tas'
            alt = STORAGE_TAS / path
            if alt.exists():
                path = str(alt)
            else:
                err(f"Nao encontrado: {args.tas_file}")
                info(f"Procurado no cwd e em {STORAGE_TAS}")
                if STORAGE_TAS.exists():
                    files = sorted(f.name for f in STORAGE_TAS.iterdir() if f.is_file())
                    if files:
                        info("Disponiveis no storage:")
                        for f in files:
                            print(f"    {C.W}{f}{C.RST}")
                return

    data  = TasData.load(path)
    timer = args.timer if args.timer is not None else 3.0
    mode  = args.exec_mode or "tap"
    run_executor(data, timer, mode)

def cmd_delete(args):
    path = args.tas_file
    mode = args.delete_mode or "tas"
    deleted = []

    # cwd
    if os.path.exists(path):
        os.remove(path); deleted.append(path)
    if not path.endswith('.tas'):
        p = path + '.tas'
        if os.path.exists(p):
            os.remove(p); deleted.append(p)

    # storage
    for label, storage_dir in [("tas", STORAGE_TAS),
                                ("exe", STORAGE_EXE),
                                ("sh",  STORAGE_SH)]:
        if mode == "tas" and label != "tas":
            continue
        target = storage_dir / os.path.basename(path)
        if target.exists():
            os.remove(target); deleted.append(str(target))
        for ext in ('.bat', '.sh'):
            t2 = storage_dir / (os.path.basename(path) + ext)
            if t2.exists():
                os.remove(t2); deleted.append(str(t2))

    for d in deleted:
        ok(f"Deletado: {d}")
    if not deleted:
        warn("Nenhum arquivo encontrado.")

def cmd_convert(args):
    inp  = args.input
    out  = args.output
    mode = args.convert_mode or "auto"

    if not os.path.exists(inp):
        err(f"Nao encontrado: {inp}"); return

    if mode == "auto":
        if inp.endswith('.tas') and (out.endswith('.txt') or out.endswith('.log')):
            mode = "tas2txt"
        elif (inp.endswith('.txt') or inp.endswith('.log')) and out.endswith('.tas'):
            mode = "txt2tas"
        else:
            err("Nao detectou direcao. Use --mode tas2txt ou txt2tas"); return

    if mode == "tas2txt":
        data = TasData.load(inp)
        with open(out, 'w', encoding='utf-8') as f:
            f.write(f"# cTas export v{VERSION}\n")
            f.write(f"# input: {data.input_method}\n")
            f.write(f"# frames: {len(data.frames)}\n#\n")
            for n in sorted(data.frames):
                f.write(f"Frame {n:6d}: {', '.join(data.frames[n])}\n")
        ok(f"{inp} → {out} ({len(data.frames)} frames)")

    elif mode == "txt2tas":
        data  = TasData()
        data.input_method = "converted"
        count = 0
        with open(inp, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if ':' not in line:
                    continue
                if line.lower().startswith('frame'):
                    try:
                        rest = line.split(':', 1)
                        n    = int(rest[0].split()[-1])
                        btns = validate(rest[1])
                    except:
                        continue
                else:
                    parts = line.split(':', 1)
                    try:
                        n    = int(parts[0].strip())
                        btns = validate(parts[1])
                    except:
                        continue
                if btns:
                    data.frames[n] = btns
                    count += 1
                data.total_frames = max(data.total_frames, n + 1)
        if count == 0:
            warn("Nenhum frame no .txt"); return
        data.save_executable(out, to_storage=True)
        ok(f"{inp} → {out} ({count} frames)")

# ════════════════════════════════════════════════════════════════
#  STORAGE: PUSH / PULL / COMMIT / ROLLBACK
# ════════════════════════════════════════════════════════════════

def cmd_push(args):
    filename = args.file
    folder   = args.folder

    if not os.path.exists(filename):
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(filename + ext):
                filename = filename + ext; break
        else:
            err(f"Nao encontrado no cwd: {args.file}"); return

    dest_dir = get_storage_path(folder)
    if dest_dir is None:
        err(f"Pasta invalida: {folder}")
        info("Use: tas, exe ou sh"); return

    if not ensure_storage(): return
    dest = dest_dir / os.path.basename(filename)

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' ja existe em {dest_dir.name}/{C.RST}")
        r = input("  Sobrescrever? [s/N]: ").strip().lower()
        if r != 's': warn("Cancelado."); return

    shutil.copy2(str(filename), str(dest))
    ok(f"Push: {os.path.basename(filename)} → {dest_dir}")

def cmd_pull(args):
    filename = args.file
    folder   = args.folder

    src_dir = get_storage_path(folder)
    if src_dir is None:
        err(f"Pasta invalida: {folder}")
        info("Use: tas, exe ou sh"); return

    ensure_storage()
    src = src_dir / filename

    if not src.exists():
        candidates = [f for f in src_dir.iterdir()
                      if f.is_file() and f.name.startswith(filename)]
        if len(candidates) == 1:
            src = candidates[0]
        elif len(candidates) > 1:
            err("Ambiguo:")
            for c in candidates: info(f"  {c.name}")
            return
        else:
            err(f"Nao encontrado em {src_dir.name}/: {filename}")
            files = sorted(f.name for f in src_dir.iterdir() if f.is_file())
            if files:
                info("Disponiveis:")
                for f in files: print(f"    {C.W}{f}{C.RST}")
            return

    dest = Path.cwd() / src.name

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' ja existe no cwd{C.RST}")
        r = input("  Sobrescrever? [s/N]: ").strip().lower()
        if r != 's': warn("Cancelado."); return

    shutil.copy2(str(src), str(dest))
    ok(f"Pull: {src.name} → {os.getcwd()}")

def cmd_commit(args):
    filename = args.file
    folder   = args.folder

    if not os.path.exists(filename):
        for ext in ('', '.tas', '.bat', '.sh'):
            if os.path.exists(filename + ext):
                filename = filename + ext; break
        else:
            err(f"Nao encontrado no cwd: {args.file}"); return

    dest_dir = get_storage_path(folder)
    if dest_dir is None:
        err(f"Pasta invalida: {folder}")
        info("Use: tas, exe ou sh"); return

    if not ensure_storage(): return
    dest = dest_dir / os.path.basename(filename)

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' ja existe em {dest_dir.name}/{C.RST}")
        r = input("  Sobrescrever? [s/N]: ").strip().lower()
        if r != 's': warn("Cancelado."); return

    shutil.move(str(filename), str(dest))
    ok(f"Commit: {os.path.basename(filename)} → {dest_dir}")

def cmd_rollback(args):
    filename = args.file
    folder   = args.folder

    src_dir = get_storage_path(folder)
    if src_dir is None:
        err(f"Pasta invalida: {folder}")
        info("Use: tas, exe ou sh"); return

    ensure_storage()
    src = src_dir / filename

    if not src.exists():
        candidates = [f for f in src_dir.iterdir()
                      if f.is_file() and f.name.startswith(filename)]
        if len(candidates) == 1:
            src = candidates[0]
        elif len(candidates) > 1:
            err("Ambiguo:")
            for c in candidates: info(f"  {c.name}")
            return
        else:
            err(f"Nao encontrado em {src_dir.name}/: {filename}")
            files = sorted(f.name for f in src_dir.iterdir() if f.is_file())
            if files:
                info("Disponiveis:")
                for f in files: print(f"    {C.W}{f}{C.RST}")
            return

    dest = Path.cwd() / src.name

    if dest.exists():
        print(f"  {C.Y}'{dest.name}' ja existe no cwd{C.RST}")
        r = input("  Sobrescrever? [s/N]: ").strip().lower()
        if r != 's': warn("Cancelado."); return

    shutil.move(str(src), str(dest))
    ok(f"Rollback: {src.name} → {os.getcwd()}")

def cmd_storage(args):
    list_storage()

# ════════════════════════════════════════════════════════════════
#  AJUDA DETALHADA POR COMANDO
# ════════════════════════════════════════════════════════════════

HELP_TOPICS = {
"record": f"""{C.CY}{C.B}
  ═══ cTas record ═══════════════════════════════════════════{C.RST}

  {C.W}Grava inputs frame-a-frame e salva como .tas no storage.{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas record [opções] [frames...]

  {C.B}OPÇÕES:{C.RST}
    -m, --mode      keyboard | controller | misto (padrão: keyboard)
    -s, --save      executable | data (padrão: executable)
    -o, --output    Nome do arquivo (padrão: output.tas)

  {C.B}FRAMES INLINE:{C.RST}
    Formato: "N:BOTAO1,BOTAO2,..."
    Se omitido, entra no modo interativo.

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas record{C.RST}
      Modo interativo

    {C.G}cTas record "0:ENTER" "10:DOWN,ENTER" "30:RIGHT,A"{C.RST}
      Frames inline

    {C.G}cTas record -o jogo.tas -s data "0:SPACE" "1:SPACE"{C.RST}
      Inline + nome customizado""",

"edit": f"""{C.CY}{C.B}
  ═══ cTas edit ═════════════════════════════════════════════{C.RST}

  {C.W}Abre .tas para edição interativa.
  Procura no cwd e no storage automaticamente.{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas edit ARQUIVO [FROM] [TO] [opções]

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas edit output.tas{C.RST}
    {C.G}cTas edit output.tas 10 50 -o novo.tas{C.RST}""",

"exec": f"""{C.CY}{C.B}
  ═══ cTas exec ═════════════════════════════════════════════{C.RST}

  {C.W}Executa .tas com timer.
  Procura no cwd e no storage automaticamente.{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas exec ARQUIVO [TIMER] [MODO]

  {C.B}MODOS:{C.RST}
    {C.G}tap{C.W}   Pressiona e solta cada frame{C.RST}
    {C.G}hold{C.W}  Mantém pressionado entre frames{C.RST}

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas exec output.tas{C.RST}          3s, tap
    {C.G}cTas exec output.tas 5 hold{C.RST}   5s, hold""",

"delete": f"""{C.CY}{C.B}
  ═══ cTas delete ═══════════════════════════════════════════{C.RST}

  {C.W}Deleta do cwd E do storage.{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas delete ARQUIVO [MODO]

  {C.B}MODOS:{C.RST}
    {C.G}tas{C.W}   Apenas .tas{C.RST}
    {C.G}all{C.RST}   .tas + .bat + .sh

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas delete output.tas{C.RST}
    {C.G}cTas delete output.tas all{C.RST}""",

"convert": f"""{C.CY}{C.B}
  ═══ cTas convert ══════════════════════════════════════════{C.RST}

  {C.W}Converte entre .tas e .txt.{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas convert ENTRADA SAIDA [MODO]

  {C.B}MODOS:{C.RST}
    {C.G}auto{C.W}     Detecta pelas extensões{C.RST}
    {C.G}tas2txt{C.W}  .tas → .txt{C.RST}
    {C.G}txt2tas{C.W}  .txt → .tas executável{C.RST}

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas convert output.tas output.txt{C.RST}
    {C.G}cTas convert output.txt output.tas{C.RST}""",

"push": f"""{C.CY}{C.B}
  ═══ cTas push ═════════════════════════════════════════════{C.RST}

  {C.W}COPIA arquivo do cwd para o storage (mantém no cwd).{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas push ARQUIVO PASTA

  {C.B}PASTAS:{C.RST}
    tas     → {STORAGE_TAS}
    exe     → {STORAGE_EXE}
    sh      → {STORAGE_SH}

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas push output.tas tas{C.RST}
    {C.G}cTas push output.tas.bat exe{C.RST}""",

"pull": f"""{C.CY}{C.B}
  ═══ cTas pull ═════════════════════════════════════════════{C.RST}

  {C.W}COPIA arquivo do storage para o cwd (mantém no storage).{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas pull ARQUIVO PASTA

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas pull output.tas tas{C.RST}
    {C.G}cTas pull output.tas.bat exe{C.RST}""",

"commit": f"""{C.CY}{C.B}
  ═══ cTas commit ═══════════════════════════════════════════{C.RST}

  {C.W}MOVE arquivo do cwd para o storage (REMOVE do cwd).{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas commit ARQUIVO PASTA

  {C.B}DIFERENÇA:{C.RST}
    push   = copia (mantém no cwd)
    commit = move  (remove do cwd)

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas commit output.tas tas{C.RST}
    {C.G}cTas commit output.tas.bat exe{C.RST}""",

"rollback": f"""{C.CY}{C.B}
  ═══ cTas rollback ═════════════════════════════════════════{C.RST}

  {C.W}MOVE arquivo do storage para o cwd (REMOVE do storage).{C.RST}

  {C.B}SINTAXE:{C.RST}
    cTas rollback ARQUIVO PASTA

  {C.B}DIFERENÇA:{C.RST}
    pull     = copia (mantém no storage)
    rollback = move  (remove do storage)

  {C.B}EXEMPLOS:{C.RST}
    {C.G}cTas rollback output.tas tas{C.RST}
    {C.G}cTas rollback output.tas.bat exe{C.RST}""",

"storage": f"""{C.CY}{C.B}
  ═══ cTas storage ══════════════════════════════════════════{C.RST}

  {C.W}Mostra o conteúdo do storage.{C.RST}

  {C.B}LOCALIZAÇÃO:{C.RST}
    {STORAGE_ROOT}

  {C.B}ESTRUTURA:{C.RST}
    {STORAGE_ROOT}/
    ├── tas/        Arquivos .tas
    ├── exe/        Executáveis (.bat, .exe)
    └── sh/         Scripts (.sh)

  {C.B}FLUXO:{C.RST}
    cwd ──push(copia)──→ storage
    cwd ←──pull(copia)── storage
    cwd ──commit(move)─→ storage
    cwd ←─rollback(move)─ storage

  {C.B}SINTAXE:{C.RST}
    cTas storage""",
}

# ════════════════════════════════════════════════════════════════
#  HELP SYSTEM
# ════════════════════════════════════════════════════════════════

def show_general_help():
    print(f"""{C.CY}{C.B}
   ╔═══════════════════════════════════════╗
   ║     cTas v{VERSION}                      ║
   ║     clienter-tas CLI                  ║
   ╚═══════════════════════════════════════╝{C.RST}

  {C.W}Tool-Assisted Speedrun Input Recorder, Executor & Storage{C.RST}

  {C.B}COMANDOS:{C.RST}

    {C.G}record{C.RST}      Gravar inputs frame-a-frame
    {C.G}edit{C.RST}        Editar .tas existente
    {C.G}exec{C.RST}        Executar .tas com timer
    {C.G}delete{C.RST}      Deletar arquivos
    {C.G}convert{C.RST}     Converter .tas ↔ .txt

    {C.G}push{C.RST}        Copiar cwd → storage (mantém cwd)
    {C.G}pull{C.RST}        Copiar storage → cwd (mantém storage)
    {C.G}commit{C.RST}      Mover cwd → storage (remove cwd)
    {C.G}rollback{C.RST}    Mover storage → cwd (remove storage)
    {C.G}storage{C.RST}     Ver conteúdo do storage

  {C.B}STORAGE:{C.RST}

    {C.DIM}{STORAGE_ROOT}/{C.RST}
    {C.DIM}├── tas/       Arquivos .tas{C.RST}
    {C.DIM}├── exe/       Executáveis (.bat, .exe){C.RST}
    {C.DIM}└── sh/        Scripts (.sh){C.RST}

  {C.B}EXEMPLOS:{C.RST}

    {C.DIM}# Gravar{C.RST}
    {C.G}cTas record "0:ENTER" "10:DOWN,ENTER" "30:A,RIGHT"{C.RST}

    {C.DIM}# Editar{C.RST}
    {C.G}cTas edit output.tas 10{C.RST}

    {C.DIM}# Executar{C.RST}
    {C.G}cTas exec output.tas 5 hold{C.RST}

    {C.DIM}# Storage{C.RST}
    {C.G}cTas push output.tas tas{C.RST}        ← copiar p/ storage
    {C.G}cTas pull output.tas tas{C.RST}        ← copiar do storage
    {C.G}cTas commit output.tas tas{C.RST}      ← mover p/ storage
    {C.G}cTas rollback output.tas tas{C.RST}    ← mover do storage
    {C.G}cTas storage{C.RST}                    ← ver storage

    {C.DIM}# Ajuda{C.RST}
    {C.G}cTas help{C.RST}
    {C.G}cTas help record{C.RST}
    {C.G}cTas --help push{C.RST}
""")

def show_detailed_help(cmd):
    cmd = cmd.lower().strip()
    if cmd in HELP_TOPICS:
        print(HELP_TOPICS[cmd])
    else:
        err(f"Comando desconhecido: {cmd}")
        info(f"Disponiveis: {', '.join(sorted(HELP_TOPICS.keys()))}")

# ════════════════════════════════════════════════════════════════
#  CLI PARSER
# ════════════════════════════════════════════════════════════════

def create_parser():
    parser = argparse.ArgumentParser(
        prog='cTas', add_help=False,
        description=f'cTas v{VERSION} - Tool-Assisted Speedrun CLI'
    )
    parser.add_argument('--version', action='version', version=f'cTas v{VERSION}')
    parser.add_argument('-h', '--help', nargs='?', const='__general__', default=None)

    sub = parser.add_subparsers(dest='command')

    # record
    r = sub.add_parser('record', add_help=False)
    r.add_argument('-m', '--mode',  default='keyboard')
    r.add_argument('-s', '--save',  default='executable')
    r.add_argument('-o', '--output', default=None)
    r.add_argument('frames', nargs='*')
    r.set_defaults(func=cmd_record)

    # edit
    e = sub.add_parser('edit', add_help=False)
    e.add_argument('tas_file')
    e.add_argument('from_frame', type=int, nargs='?', default=0)
    e.add_argument('to_frame',   type=int, nargs='?', default=None)
    e.add_argument('-s', '--save',   default='executable')
    e.add_argument('-o', '--output', default=None)
    e.set_defaults(func=cmd_edit)

    # exec
    x = sub.add_parser('exec', add_help=False)
    x.add_argument('tas_file')
    x.add_argument('timer',     type=float, nargs='?', default=3.0)
    x.add_argument('exec_mode', nargs='?', default='tap')
    x.set_defaults(func=cmd_exec)

    # delete
    d = sub.add_parser('delete', add_help=False)
    d.add_argument('tas_file')
    d.add_argument('delete_mode', nargs='?', default='tas')
    d.set_defaults(func=cmd_delete)

    # convert
    cv = sub.add_parser('convert', add_help=False)
    cv.add_argument('input')
    cv.add_argument('output')
    cv.add_argument('convert_mode', nargs='?', default='auto')
    cv.set_defaults(func=cmd_convert)

    # push
    p = sub.add_parser('push', add_help=False)
    p.add_argument('file')
    p.add_argument('folder')
    p.set_defaults(func=cmd_push)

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

    # help
    h = sub.add_parser('help', add_help=False)
    h.add_argument('topic', nargs='?', default=None)
    h.set_defaults(func=lambda a: show_detailed_help(a.topic)
                    if a.topic else show_general_help())

    return parser

# ════════════════════════════════════════════════════════════════
#  MAIN
# ════════════════════════════════════════════════════════════════

def main():
    argv = sys.argv[1:]

    # --help [command]
    if '--help' in argv or '-h' in argv:
        flag = '--help' if '--help' in argv else '-h'
        idx  = argv.index(flag)
        if idx + 1 < len(argv) and argv[idx + 1] in HELP_TOPICS:
            show_detailed_help(argv[idx + 1])
            return

    # help [command]
    if argv and argv[0] == 'help':
        if len(argv) >= 2:
            show_detailed_help(argv[1])
        else:
            show_general_help()
        return

    # Sem argumentos
    if not argv:
        show_general_help()
        return

    parser = create_parser()
    args   = parser.parse_args(argv)

    if hasattr(args, 'help') and args.help == '__general__':
        show_general_help()
        return

    if hasattr(args, 'func'):
        args.func(args)
    else:
        show_general_help()

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n  {C.DIM}Interrompido.{C.RST}")
    except Exception as e:
        err(str(e))
        sys.exit(1)
