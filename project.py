"""FL Project Launcher. Python 3.10+ with Tk. No third-party packages."""
from __future__ import annotations
import argparse
import codecs
import ctypes
import datetime as dt
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
from collections import Counter
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass

DEFAULT_ROOT = Path(r"C:\Production")
DEFAULT_PRODUCER = "demo"
HERE = Path(__file__).resolve().parent
MODES = {"solo": "Solo Beat", "lab": "Collab", "vox": "Vocals", "self": "Self Prod"}
ALIASES = {"flp":"solo", "collab":"lab", "vocals":"vox", "selfprod":"self"}
EXT = {".wav", ".mp3", ".aiff", ".aif", ".m4a", ".flac"}
TOKEN = "year-month-date"
ID = re.compile(r"[a-zA-Z0-9]{8}")
VERSION = re.compile(r"V(?:[0-9]+|X)", re.I)
KEY = r"(?P<note>[A-G])(?P<acc>[#b♯♭]?)\s*(?P<quality>major|minor|maj|min|m)(?:\s+(?P<cents>[+-]\d+(?:\.\d+)?c))?"
TEMPO = r"(?P<bpm>[0-9]+(?:\.[0-9]+)?)\s*BPM"
LEGACY_TEMPO = r"(?P<bpm>[0-9]+(?:\.[0-9]+)?)(?:\s*BPM)?"
WINDOWS_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", re.I)

class Cancelled(Exception):
    pass

def check_leaf(value):
    if (not value.strip() or value.endswith((" ", ".")) or
        re.search(r'[\x00-\x1f<>:"/\\|?*]', value) or WINDOWS_RESERVED.fullmatch(value)
        or len(value.encode("utf-16-le")) > 510):
        raise ValueError(f"Invalid or overly long Windows name: {value!r}")
    return value

def unique(names):
    seen = {}
    for name in names:
        name = " ".join(name.split())
        check_leaf(name)
        if "+" in name or re.search(r"(?i)(?:^|\s)(?:prod|vox)(?:\s|$)", name):
            raise ValueError(f"Ambiguous credit delimiter in {name!r}.")
        seen.setdefault(name.casefold(), name)
    return tuple(seen.values())

def credits(value, legacy=False):
    sep = r"\s+" if legacy and not re.search(r"[+,|]", value) else r"\s*[+,|]\s*"
    return unique(re.split(sep, value.strip()))

def same(a, b):
    return a.casefold() == b.casefold()

def date_value(day):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("Use YYYY-MM-DD for dates.")
    return dt.date.fromisoformat(day).isoformat()

@dataclass(frozen=True)
class Name:
    day: str
    ident: str
    version: str = ""
    music: str = ""
    vox: tuple = ()
    prods: tuple = ()
    selfprod: bool = False

    def render(self):
        if not self.ident or not (self.vox or self.prods):
            raise ValueError("Missing ID or credits.")
        if self.version and not VERSION.fullmatch(self.version):
            raise ValueError("Use a version like V2, VX or V25.")
        parts = [date_value(self.day), self.ident, self.version.upper(), self.music]
        if self.vox:
            parts.extend(("vox", " + ".join(self.vox)))
        if self.selfprod:
            if len(self.vox) != 1 or len(self.prods) != 1 or not same(self.vox[0], self.prods[0]):
                raise ValueError("Self prod needs one vocalist who is also the only producer.")
            parts.append("self prod")
        elif self.prods:
            parts.extend(("prod", " + ".join(self.prods)))
        return check_leaf(" ".join(filter(None, parts)))

def metadata(body, legacy, loop):
    # Some exports omit the cents suffix immediately after a key.
    body = re.sub(r"(?i)(\b[A-G][#b♯♭]?\s*(?:major|minor|maj|min|m)\s+[+-]\d{2,3}(?:\.\d+)?)(?=\s|$)",
                  r"\g<1>c", body)
    bpm = LEGACY_TEMPO if legacy else TEMPO
    # Producer exports commonly place a bare BPM immediately before the key.
    bare_bpm = r"(?P<bpm>[0-9]+(?:\.[0-9]+)?)(?:\s*BPM)?"
    patterns = [KEY + r"\s+" + bpm, bare_bpm + r"\s+" + KEY, KEY, TEMPO]
    fields = {}
    for pattern in patterns:
        m = re.fullmatch(r"(?:(?P<id>.+?)\s+)?" + pattern, body, re.I)
        if m:
            fields = m.groupdict("")
            body = fields["id"]
            break
    music = []
    if fields.get("note"):
        acc = {"♯":"#", "♭":"b", "B":"b"}.get(fields["acc"], fields["acc"])
        q = "Major" if fields["quality"].lower() in {"maj","major"} else "Minor"
        music += [fields["note"].upper() + acc, q, fields["cents"].lower()]
    if fields.get("bpm"):
        if not fields["bpm"].strip("0."):
            raise ValueError("BPM must be positive.")
        music += [fields["bpm"], "BPM"]
    if loop and not (fields.get("note") and fields.get("bpm")):
        raise ValueError("Loop needs a note, Major/Minor and BPM, e.g. E Major -50c 155 BPM.")
    version = ""
    m = re.fullmatch(r"(.+?)\s+(V(?:\d+|X))", body, re.I)
    if m:
        body, version = m[1], m[2].upper()
    if re.search(r"(?i)(?:^|\s)(?:\d+\s*BPM|[+-]\d+(?:\.\d+)?c?|(?:[1-9]|1[0-2])[ab])(?:\s|$)", body):
        raise ValueError(f"Unrecognized metadata near {body!r}. Use signed cents after the key.")
    if not body and not legacy:
        raise ValueError("Missing audio ID or title.")
    return body, version, " ".join(filter(None, music))

def parse_audio(stem, loop=False):
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s+(.+)", stem.strip())
    if m:
        day, body = date_value(m[1]), m[2]
    else:
        if re.match(r"\d{4}-\d", stem.strip()):
            raise ValueError("Use YYYY-MM-DD for dates.")
        day, body = dt.date.today().isoformat(), stem.strip()
    vocalists, selfprod, legacy = (), False, False
    if re.search(r"\s+vox\s+", body, re.I):
        body, suffix = re.split(r"\s+vox\s+", body, maxsplit=1, flags=re.I)
        if re.search(r"\s+self\s+prod$", suffix, re.I):
            vocalists = credits(re.sub(r"\s+self\s+prod$", "", suffix, flags=re.I))
            if len(vocalists) != 1:
                raise ValueError("Self prod must credit one artist.")
            prods, selfprod = vocalists, True
        else:
            v = re.split(r"\s+prod\s+", suffix, maxsplit=1, flags=re.I)
            if len(v) != 2:
                raise ValueError("Audio has no producer credit.")
            vocalists, prods = credits(v[0]), credits(v[1])
    elif re.search(r"\s+prod\s+", body, re.I):
        body, suffix = re.split(r"\s+prod\s+", body, maxsplit=1, flags=re.I)
        prods = credits(suffix)
    elif " - " in body:
        suffix, body = body.split(" - ", 1)
        prods, legacy = credits(suffix, legacy=True), True
    else:
        raise ValueError(f"Missing 'prod' credit in {stem!r}.")
    ident, version, music = metadata(body.strip(), legacy, loop)
    return Name(day, ident, version, music, vocalists, prods, selfprod)

def new_title(projects, bank):
    choices = {}
    for line in bank.read_text(encoding="utf-8-sig").splitlines():
        title = " ".join(line.split())
        if not title or title.startswith(("#", ";")):
            continue
        try:
            check_leaf(title)
            if (len(title) > 72 or re.search(r"(?i)(?:^| )(?:prod|vox|V\d+|VX|BPM)(?: |$)", title)
                    or re.match(r"^\d{4,} ", title)):
                continue
        except ValueError:
            continue
        choices.setdefault(title.casefold(), title)
    if not choices:
        raise ValueError(f"Add a valid title to {bank}, one per line. Example: Golden Hour")
    counts = Counter()
    for path in projects.iterdir():
        match = re.match(r"^\d{4}-\d\d-\d\d (.+?)(?: V(?:\d+|X))? (?:prod|vox) ", unnumbered(path.name), re.I)
        if match:
            counts[match[1].casefold()] += 1
    least = min(counts[key] for key in choices)
    return secrets.choice([title for key, title in choices.items() if counts[key] == least])


def next_version(projects, day, ident, incoming):
    def number(v):
        return int(v[1:]) if v and v[1:].isdigit() else 1
    n = max(1, number(incoming))
    pat = re.compile(rf"{day} (?:.+? - )?{re.escape(ident)}(?: (V\d+))?(?= (?:prod|vox) |$)", re.I)
    for folder in projects.iterdir():
        m = pat.match(unnumbered(folder.name))
        if m and folder.is_dir():
            n = max(n, number(m[1]))
    return f"V{n+1}"

def name_list(path):
    if not path.exists():
        return ()
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)) else "utf-8-sig"
    try:
        lines = data.decode(encoding).splitlines()
    except UnicodeDecodeError:
        lines = data.decode("cp1252").splitlines()
    return unique(x.strip() for x in lines if x.strip() and not x.strip().startswith(("#",";")))

def linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)

def directory(path):
    if not path.is_dir():
        raise ValueError(f"Folder missing: {path}")
    return path

def clipboard_paths():
    """Read Windows file drops or plain paths. Never clear or write the clipboard."""
    if os.name != "nt":
        return []
    from ctypes import c_void_p, c_uint, c_wchar_p
    import time
    user = ctypes.windll.user32
    get = user.GetClipboardData
    get.argtypes, get.restype = [c_uint], c_void_p
    for _ in range(10):
        if user.OpenClipboard(None):
            break
        time.sleep(.03)
    else:
        raise OSError("Clipboard is busy. Try again or disable clipboard imports in Settings.")
    try:
        if user.IsClipboardFormatAvailable(15):  # CF_HDROP
            handle = get(15)
            if not handle:
                raise OSError("Cannot read copied files. Copy the audio again.")
            query = ctypes.windll.shell32.DragQueryFileW
            query.argtypes = [c_void_p, c_uint, c_wchar_p, c_uint]
            count = query(handle, 0xffffffff, None, 0)
            if count > 100:
                raise ValueError("Copy just one audio file.")
            paths = []
            for i in range(count):
                buf = ctypes.create_unicode_buffer(query(handle, i, None, 0) + 1)
                query(handle, i, buf, len(buf))
                paths.append(buf.value)
            return paths
        if user.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
            kernel = ctypes.windll.kernel32
            kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = [c_void_p]
            kernel.GlobalLock.restype = c_void_p
            kernel.GlobalSize.argtypes = [c_void_p]
            kernel.GlobalSize.restype = ctypes.c_size_t
            handle = get(13)
            if not handle or kernel.GlobalSize(handle) > 131072:
                return []
            address = kernel.GlobalLock(handle)
            if address:
                try:
                    raw = ctypes.string_at(address, kernel.GlobalSize(handle))
                    return raw.decode("utf-16-le", errors="replace").split("\0", 1)[0].splitlines()
                finally:
                    kernel.GlobalUnlock(handle)
        return []
    finally:
        user.CloseClipboard()


def clipboard_audio():
    candidates = []
    for line in clipboard_paths():
        path = Path(line.strip().strip('"'))
        if path.is_absolute() and path.suffix.lower() in EXT:
            candidates.append(path)
    if len(candidates) > 1:
        raise ValueError("Copy only one audio file at a time.")
    if candidates and str(candidates[0]).startswith("\\\\"):
        raise ValueError("Copy the audio to a local folder first.")
    return candidates[0] if candidates else None


def intake(args, inbox):
    if args.skip_import:
        return None
    if not args.audio and (args.clipboard or getattr(args, "clipboard_first", False)):
        copied = clipboard_audio()
        if args.clipboard and not copied:
            raise ValueError("Copy one audio file in Explorer or copy its full path.")
        if copied and getattr(args, "confirm_clipboard", False) and not args.clipboard and args.gui and not args.dry_run:
            answer = ctypes.windll.user32.MessageBoxW(None,
                f"Copy this file into the project?\n\n{copied}\n\n"
                "Yes copies it and keeps the original.\nNo skips the clipboard and checks the intake folder.\n"
                "Cancel stops the launch.", "Clipboard audio", 0x40000 | 0x20 | 3)
            if answer not in (6, 7):
                raise Cancelled()
            if answer == 7:
                copied = None
        if copied:
            args.audio = copied
    if args.audio:
        source = Path(args.audio).absolute()
    else:
        if not inbox.exists():
            return None
        source = max((p for p in directory(inbox).iterdir() if p.is_file() and p.suffix.lower() in EXT),
                     key=lambda p: (p.stat().st_mtime_ns, p.name.casefold()), default=None)
    if source and (not source.is_file() or linked(source) or source.suffix.lower() not in EXT):
        raise ValueError(f"Expected a regular supported audio file: {source}")
    return source

def unnumbered(name):
    return re.sub(r"^(\d{4}-\d{2}-\d{2}) [0-9]{4,} ", r"\1 ", name)


def numbered_destination(projects, name, reserve=False, automatic=False):
    """Preview without writing. Serialize reservations across launcher processes."""
    config = projects.parent / "Config"
    counter = config / "ProjectCounter.txt"

    def next_number():
        try:
            value = counter.read_text(encoding="utf-8-sig").strip()
        except FileNotFoundError:
            legacy = config / "ProjectCounter.sqlite3"
            if not legacy.exists():
                return 1
            # Read v1.1.0 once on upgrade. Only the text file is updated.
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as db:
                row = db.execute("SELECT last FROM counter WHERE id=1").fetchone()
            if not row or not isinstance(row[0], int) or row[0] < 1:
                raise ValueError(f"Set {counter} to the last project number before continuing.")
            return row[0] + 1
        if not re.fullmatch(r"[0-9]+", value):
            raise ValueError(f"Enter the last project number in {counter}, e.g. 0000.")
        return int(value) + 1

    def destination(number):
        day, rest = name.split(" ", 1)
        leaf = f"{day} {number:04d} {rest}"
        check_leaf(leaf + ".flp")
        if not automatic and any(same(unnumbered(p.name), name) for p in projects.iterdir()):
            raise FileExistsError(f"Project already exists: {name}")
        return projects / leaf

    if not reserve:
        return destination(next_number())
    config.mkdir(exist_ok=True)
    # Lock a stable file because saving replaces the text file atomically.
    with (config / ".ProjectCounter.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        number = next_number()
        dest = destination(number)
        with tempfile.NamedTemporaryFile(dir=config, delete=False) as tmp:
            temp = Path(tmp.name)
            tmp.write(f"{number:04d}\n".encode("ascii"))
            tmp.flush()
            os.fsync(tmp.fileno())
        try:
            temp.replace(counter)
        finally:
            temp.unlink(missing_ok=True)
        return dest


@dataclass
class Plan:
    dest: Path
    template: Path
    source: Path | None
    relative: Path | None
    consume: bool
    automatic: bool = False

    @property
    def flp(self):
        return self.dest / (self.dest.name + ".flp")

    def summary(self):
        rows = [f"Template: {self.template}", f"FLP: {self.flp}"]
        if self.source:
            rows += [f"{'Move' if self.consume else 'Copy'}: {self.source}", f"To: {self.dest / self.relative}"]
        return "\n".join(rows)

def make_plan(args, pick):
    from dataclasses import replace
    root = args.root.expanduser().resolve()
    projects, templates = [directory(root / name) for name in ("Projects", "Templates")]
    config = root / "Config"
    mode = args.mode
    alias, = unique([args.producer])
    day = date_value(args.date or dt.date.today().isoformat())
    bank = getattr(args, "word_bank", HERE / "WordBank.txt")
    ident, ver = args.id, args.version.upper()
    if ident and not ID.fullmatch(ident):
        raise ValueError("Project ID must be 8 letters/digits.")
    people = unique(n for raw in args.artist for n in credits(raw))
    prods, vox, selfprod = (alias,), (), False
    source = relative = parsed = None
    template = templates / TOKEN
    if mode == "solo":
        if people or args.audio or args.clipboard:
            raise ValueError("Use Collab for extra producers or a loop.")
    else:
        is_lab = mode == "lab"
        source = intake(args, root / ("Loops" if is_lab else "Instrumentals"))
        if source:
            try:
                parsed = parse_audio(source.stem, loop=is_lab)
            except ValueError as exc:
                raise ValueError(f"{source.name}\n{exc}") from exc
            if not parsed.ident:
                ident = ident or new_title(projects, bank)
                parsed = replace(parsed, ident=ident)
            relative = Path("loops" if is_lab else "Instrumentals") / check_leaf(parsed.render()+source.suffix)
        if is_lab:
            template = templates / (TOKEN + "-lab")
            if parsed:
                prods = unique((alias, *parsed.prods, *people))
                if any(same(n, alias) for n in parsed.prods):
                    day = args.date or parsed.day
                    # Preserve continuity for versions of the producer's own work.
                    ident = ident or re.sub(r"^[0-9]{4,} ", "", parsed.ident)
                    ver = ver or next_version(projects, day, ident, parsed.version)
            else:
                if not people:
                    options = [n for n in name_list(config / "Collaborators.txt") if not same(n, alias)]
                    people = pick("Collaborators", options)
                prods = unique((alias, *people))
                if len(prods) < 2:
                    raise ValueError("Choose a collaborator or use Solo Beat.")
        else:
            if mode == "self":
                if people and (len(people)!=1 or not same(people[0], alias)):
                    raise ValueError("Use Vocals to record another artist.")
                vox = (alias,)
            else:
                vox = people or pick("Recording artists", unique((alias, *name_list(config / "RecordingClients.txt"))))
            if not vox:
                raise Cancelled()
            own_vocal = len(vox) == 1 and same(vox[0], alias)
            prods = parsed.prods if parsed else ((alias,) if mode == "self" else ())
            selfprod = own_vocal and len(prods) == 1 and same(prods[0], alias)
            if mode == "self" and not selfprod:
                raise ValueError("This beat credits another producer. Use Vocals or --skip-import.")
            dirs = {d.name.casefold():d for d in templates.iterdir() if d.is_dir()}
            template = next((dirs[n] for a in vox if (n := f"{TOKEN}-{a}".casefold()) in dirs),
                            templates / (TOKEN + "-rec"))
    automatic = not args.id and not (mode == "lab" and parsed and any(same(n, alias) for n in parsed.prods))
    name = Name(day, ident or new_title(projects, bank), ver, "", vox, prods, selfprod).render()
    dest = numbered_destination(projects, name, automatic=automatic)
    consume = bool(source and not args.audio and not args.keep_source)
    if consume and any(source.resolve().is_relative_to(x.resolve()) for x in (projects,templates)):
        consume = False
    choices = getattr(args, "templates", {})
    override = args.template or (choices.get("self") if selfprod else None) or choices.get(mode)
    if override:
        template = Path(override).expanduser().resolve()
        if template.is_file() and template.suffix.lower() == ".flp":
            return Plan(dest, template, source, relative, consume, automatic)
        if projects.resolve().is_relative_to(template):
            raise ValueError("Choose a dedicated template folder, not the projects library.")
    return Plan(dest, directory(template), source, relative, consume, automatic)

def layout(plan):
    """Build the whole copy map first, including renamed directories and nested FLPs."""
    tpl = plan.template
    if tpl.is_file():
        return [(tpl, Path(plan.flp.name))]
    pattern = re.compile(rf"{re.escape(tpl.name)}|{TOKEN}", re.I)
    def renamed(path):
        return Path(*(check_leaf(pattern.sub(lambda _:plan.dest.name, x)) for x in path.relative_to(tpl).parts))
    entries = []
    def visit(folder):
        for path in folder.iterdir():
            if linked(path):
                raise ValueError(f"Template contains a link or junction: {path}")
            entries.append((path, renamed(path)))
            if path.is_dir():
                visit(path)
    visit(tpl)
    flps = [(p,r) for p,r in entries if p.is_file() and p.suffix.lower()==".flp"]
    candidates = [(p,r) for p,r in flps if len(r.parts)==1] or flps
    exact = [(p,r) for p,r in candidates if same(r.stem,plan.dest.name)]
    if len(exact or candidates)!=1:
        raise ValueError(f"Cannot identify the main FLP in {tpl}. Name it {tpl.name}.flp.")
    main = (exact or candidates)[0][0]
    seen, mapped = {}, []
    for src, rel in entries:
        if src == main:
            rel = Path(plan.flp.name)
        key = str(rel).casefold()
        if key in seen:
            raise FileExistsError(f"Template names collide at {rel}")
        seen[key] = src
        mapped.append((src,rel))
    if plan.relative:
        parent = seen.get(str(plan.relative.parent).casefold())
        if str(plan.relative).casefold() in seen or (parent and not parent.is_dir()):
            raise FileExistsError(f"Audio would overwrite template data: {plan.relative}")
    return mapped

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.digest()

def fingerprint(path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns

def create(plan, dry=False):
    mapped = layout(plan)
    if dry:
        return plan.summary() + "\nPreview only. Nothing changed."
    reserved = numbered_destination(plan.dest.parent, unnumbered(plan.dest.name), reserve=True, automatic=plan.automatic)
    if reserved != plan.dest:
        plan.dest = reserved
        mapped = layout(plan)
    stage = Path(tempfile.mkdtemp(prefix=".fl-stage-", dir=plan.dest.parent))
    published = False
    try:
        for src, rel in mapped:
            target = stage / rel
            if src.is_dir():
                target.mkdir()
            else:
                shutil.copy2(src, target)
        if plan.source:
            signature = fingerprint(plan.source)
            target = stage / plan.relative
            target.parent.mkdir(exist_ok=True)
            with plan.source.open("rb") as inf, target.open("xb") as outf:
                shutil.copyfileobj(inf, outf, 1024*1024)
            copied = digest(target)
            if copied != digest(plan.source) or signature != fingerprint(plan.source):
                raise OSError(f"Audio changed during import: {plan.source}")
        if os.path.lexists(plan.dest):
            raise FileExistsError(str(plan.dest))
        # Windows rename fails if the destination appeared while staging.
        stage.rename(plan.dest)
        published = True
    finally:
        if not published:
            shutil.rmtree(stage)
    if plan.consume:
        try:
            if linked(plan.source) or signature != fingerprint(plan.source) or digest(plan.source)!=copied:
                raise OSError("Source changed after copying.")
            plan.source.unlink()
        except OSError as exc:
            return f"Project created at {plan.flp}\nCheck the intake file before the next launch: {exc}"
    return ""

def gui_select(title, choices, mode=False):
    import tkinter as tk
    from tkinter import ttk, messagebox
    win = tk.Tk()
    win.title("FL Project Launcher")
    win.configure(bg="#17181d")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    box = tk.Frame(win, bg="#17181d", padx=22, pady=20)
    box.pack(fill="both",expand=True)
    tk.Label(box, text=title,font=("Segoe UI",15,"bold"),bg="#17181d",fg="white").pack(anchor="w",pady=(0,14))
    result = []
    def complete(value):
        result.append(value)
        win.destroy()
    def button(label, command, color):
        tk.Button(box,text=label,command=command,bg=color,fg="#101218",font=("Segoe UI",11,"bold"),
                  padx=16,pady=9,bd=0,width=30,cursor="hand2",activebackground="white").pack(fill="x",pady=4)
    if mode:
        for (key,label), color in zip(MODES.items(),("#c8ec86","#a99cff","#8cdbed","#ffb585")):
            button(label,lambda k=key:complete(k),color)
    else:
        names = tk.Listbox(box,selectmode=tk.MULTIPLE,exportselection=False,height=10,
                           font=("Segoe UI",11),bg="#262832",fg="white",width=37,bd=0,
                           selectbackground="#c8ec86",selectforeground="#101218",activestyle="none")
        scroll = ttk.Scrollbar(box,command=names.yview)
        names.configure(yscrollcommand=scroll.set)
        for item in choices:
            names.insert(tk.END,item)
        if choices:
            names.pack(fill="x")
            if len(choices)>10:
                scroll.place(in_=names,relx=1,rely=0,anchor="ne",relheight=1)
        tk.Label(box,text="Add names separated by + or commas",bg="#17181d",fg="#cbccd3",
                 font=("Segoe UI",10)).pack(anchor="w",pady=(12,5))
        field = ttk.Entry(box,font=("Segoe UI",11))
        field.pack(fill="x",ipady=4,pady=(0,10))
        field.focus_set()
        def submit(event=None):
            try:
                typed = credits(field.get()) if field.get().strip() else ()
                value = unique([*(names.get(i) for i in names.curselection()), *typed])
                if not value:
                    raise ValueError("Select or type at least one name.")
            except ValueError as exc:
                messagebox.showerror(title,str(exc),parent=win)
                return
            complete(value)
        button("Create project",submit,"#c8ec86")
        win.bind("<Return>", submit)
    win.bind("<Escape>",lambda e: win.destroy())
    win.update_idletasks()
    win.geometry(f"+{max(0,(win.winfo_screenwidth()-win.winfo_width())//2)}+{max(0,(win.winfo_screenheight()-win.winfo_height())//2)}")
    win.mainloop()
    if not result:
        raise Cancelled()
    return result[0]

def notify(message, error=False):
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None,str(message),"FL Project Launcher",0x40000 | (16 if error else 64))
    else:
        print(message,file=sys.stderr if error else sys.stdout)

def console_select(label, options):
    print(label, " / ".join(options))
    value = input("Names separated by + or commas (blank to cancel): ").strip()
    if not value:
        raise Cancelled()
    return credits(value)

def windows_link(path, exe, args, work, label, icon):
    """Use the Windows Shell Link COM object, then reload and verify the saved target and arguments."""
    from ctypes import POINTER, byref, c_int, c_long, c_void_p, c_wchar_p, c_uint, WINFUNCTYPE
    def guid(value):
        return (ctypes.c_ubyte*16).from_buffer_copy(uuid.UUID(value).bytes_le)
    def call(obj, index, types=(), values=()):
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        result = WINFUNCTYPE(c_long, c_void_p, *types)(table[index])(obj, *values)
        if result < 0:
            raise OSError(f"Windows shortcut error 0x{result & 0xffffffff:08x}")
    ole = ctypes.OleDLL("ole32")
    ole.CoInitialize(None)
    try:
        for reading in (False,True):
            link, file = c_void_p(), c_void_p()
            try:
                ole.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1,
                                     guid("000214F9-0000-0000-C000-000000000046"),byref(link))
                call(link,0,(c_void_p,POINTER(c_void_p)),(guid("0000010b-0000-0000-C000-000000000046"),byref(file)))
                if not reading:
                    for index,value in [(20,str(exe)),(11,args),(9,str(work)),(7,label)]:
                        call(link,index,(c_wchar_p,),(value,))
                    if icon.is_file():
                        call(link,17,(c_wchar_p,c_int),(str(icon),0))
                    call(file,6,(c_wchar_p,c_int),(str(path),1))
                else:
                    call(file,5,(c_wchar_p,c_uint),(str(path),0))
                    buf = ctypes.create_unicode_buffer(32768)
                    call(link,3,(c_wchar_p,c_int,c_void_p,c_uint),(buf,len(buf),None,0))
                    if not os.path.samefile(buf.value,exe):
                        raise OSError("Shortcut target verification failed.")
                    call(link,10,(c_wchar_p,c_int),(buf,len(buf)))
                    if buf.value != args:
                        raise OSError("Shortcut arguments verification failed.")
            finally:
                for ptr in (file,link):
                    if ptr:
                        call(ptr,2)
    finally:
        ctypes.windll.ole32.CoUninitialize()

def shortcut_specs(base):
    for key, label in MODES.items():
        args = subprocess.list2cmdline([str(base/"project.py"),key,"--gui"])
        yield key, "FL - " + label, args

def install():
    if os.name != "nt":
        raise OSError("Install desktop shortcuts on Windows.")
    import tkinter
    tester = tkinter.Tk()
    tester.withdraw()
    tester.destroy()
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.is_file():
        raise OSError("Python's pythonw.exe is missing. Install standard Windows Python with Tcl/Tk.")
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,0x10,None,0,buf) != 0 or not buf.value:
        raise OSError("Windows could not locate the current user's Desktop.")
    desktop = directory(Path(buf.value))
    home = Path(os.environ["LOCALAPPDATA"]) / "FL Project Launcher"
    home.mkdir(parents=True,exist_ok=True)
    marker = home/"shortcuts.txt"
    owned = set(marker.read_text(encoding="utf-8").splitlines()) if marker.exists() else set()
    dests = []
    for key,label,args in shortcut_specs(home):
        path = desktop/(label+".lnk")
        if path.exists() and str(path) not in owned:
            raise FileExistsError(f"Move the existing shortcut first: {path}")
        dests.append((key,label,args,path))
    with tempfile.TemporaryDirectory(dir=home) as td:
        tmp = Path(td)
        for fname in ["project.py","WordBank.txt",*(f"{key}.ico" for key in MODES)]:
            if fname == "WordBank.txt" and (home/fname).exists():
                continue
            if (HERE/fname).is_file():
                shutil.copyfile(HERE/fname,tmp/fname)
                (tmp/fname).replace(home/fname)
        for key,label,args,path in dests:
            windows_link(tmp/path.name,exe,args,home,label,home/(key+".ico"))
        for _,_,_,path in dests:
            with tempfile.NamedTemporaryFile(dir=desktop,suffix=".lnk",delete=False) as f:
                replacefile = Path(f.name)
            try:
                shutil.copyfile(tmp/path.name,replacefile)
                replacefile.replace(path)
                owned.add(str(path))
                marker.write_text("\n".join(sorted(owned)),encoding="utf-8")
            finally:
                replacefile.unlink(missing_ok=True)
    print(f"Verified and installed four shortcuts on {desktop}\nLauncher files: {home}")

def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", nargs="?", type=str.lower, choices=[*MODES,*ALIASES,"install","test"])
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--producer", default=DEFAULT_PRODUCER)
    p.add_argument("--template", type=Path)
    p.add_argument("--artist","--artists", action="append",default=[], help="Repeat or separate names with + or commas.")
    p.add_argument("--id",default="")
    p.add_argument("--date",default="")
    p.add_argument("--version",default="")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--audio",type=Path)
    group.add_argument("--clipboard", action="store_true")
    group.add_argument("--skip-import",action="store_true")
    for opt in ("keep-source","dry-run","no-launch","console","gui"):
        p.add_argument("--"+opt,action="store_true")
    args = p.parse_args(argv)
    args.mode = ALIASES.get(args.mode,args.mode)
    return args

def open_flp(path):
    if os.name!="nt":
        raise OSError("Use --no-launch outside Windows.")
    os.startfile(str(path))

def run(args):
    if args.mode == "install":
        install()
        return 0
    if args.mode == "test":
        import unittest
        suite = unittest.defaultTestLoader.discover(str(HERE),pattern="test_project.py")
        if not suite.countTestCases():
            raise OSError("Use the test launcher in the extracted package.")
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if not args.mode:
        if args.console:
            args.mode = input("Solo / Lab / Vox / Self: ").strip().lower()
            if args.mode not in MODES:
                raise Cancelled()
        else:
            args.mode = gui_select("New FL Studio project",[],mode=True)
    plan = make_plan(args,console_select if args.console else gui_select)
    message = create(plan,args.dry_run)
    if message:
        if args.gui:
            notify(message,not args.dry_run)
        else:
            print(message)
    if not args.dry_run:
        if sys.stdout:
            print(plan.flp)
        if not args.no_launch:
            try:
                open_flp(plan.flp)
            except OSError as exc:
                raise OSError(f"Project saved successfully. Open this file manually:\n{plan.flp}\n\n{exc}") from exc
    return 0

def main(argv=None):
    args = arguments(argv)
    if sys.stderr is None:
        args.gui = True
    try:
        return run(args)
    except (Cancelled, KeyboardInterrupt, EOFError):
        return 0
    except Exception as exc:
        if args.gui or sys.stderr is None:
            notify(str(exc),True)
        else:
            print(f"FL Project Launcher: {exc}",file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
