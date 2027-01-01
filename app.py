"""Standalone Windows entry point. The source launcher remains usable separately."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
import project as p

LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home()))
HOME = LOCAL / "Programs" / "FL Project Launcher"
SETTINGS = HOME / "settings.json"
WORD_BANK = HOME / "WordBank.txt"
EXE = HOME / "FL-Project-Launcher.exe"
LINKS = {"": "FL Project Launcher", "solo": "Make a New FLP",
         "lab": "Make a Beat Collab FLP", "vox": "Make a Recording FLP"}
BG, PANEL, TEXT, MUTED, GREEN = "#15171d", "#252932", "#f4f5fa", "#bec4d2", "#c3ec89"


def prepare_home():
    HOME.mkdir(parents=True, exist_ok=True)
    previous = LOCAL / "FL Project Launcher" / "settings.json"
    for source, dest in [(previous, SETTINGS), (p.HERE / "WordBank.txt", WORD_BANK)]:
        if source.is_file() and not dest.exists():
            with dest.open("xb") as out:
                out.write(source.read_bytes())


def install_app():
    """Install only this user's copy. Never overwrite unrelated shortcuts."""
    source = Path(sys.executable)
    if source.resolve() != EXE.resolve():
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            staged = Path(tmp) / EXE.name
            shutil.copyfile(source, staged)
            staged.replace(EXE)
    import ctypes
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 2, None, 0, buf) != 0 or not buf.value:
        raise OSError("Cannot locate your Start Menu Programs folder.")
    programs = Path(buf.value)
    for mode, label in LINKS.items():
        link = programs / (label + ".lnk")
        if not link.exists():
            p.windows_link(link, EXE, mode, HOME, label, EXE)


def save_settings(alias, folder, keep, clipboard=True, templates=None, confirm=False):
    names = p.credits(alias)
    if len(names) != 1:
        raise ValueError("Enter one producer name.")
    root = Path(folder.strip()).expanduser()
    if not root.is_absolute():
        raise ValueError("Choose an absolute production folder.")
    for sub in ("Projects", "Config", "Templates"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-lab", "-rec"):
        (root / "Templates" / (p.TOKEN + suffix)).mkdir(exist_ok=True)
    for name in ("RecordingClients.txt", "Collaborators.txt"):
        path = root / "Config" / name
        if not path.exists():
            path.touch(exist_ok=True)
    data = dict(producer=names[0], root=str(root), keep_source=keep,
                clipboard=clipboard, templates=templates or {}, confirm_clipboard=confirm)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=SETTINGS.parent, delete=False) as out:
        json.dump(data, out, indent=2)
    Path(out.name).replace(SETTINGS)
    return data


def choose_templates(parent, choices):
    dialog = tk.Toplevel(parent, bg=BG, padx=18, pady=16)
    dialog.title("Project templates")
    dialog.transient(parent)
    dialog.resizable(False, False)
    dialog.grab_set()
    tk.Label(dialog, text="Choose an FLP alone or a dedicated folder with its assets.\nAutomatic keeps the default and artist-specific templates.",
             bg=BG, fg=TEXT, justify="left").pack(anchor="w")
    draft = dict(choices)
    def row(key, title):
        line = tk.Frame(dialog, bg=BG)
        line.pack(fill="x", pady=6)
        tk.Label(line, text=title, bg=BG, fg=GREEN).pack(anchor="w")
        name = tk.StringVar(value=draft.get(key, "Automatic"))
        def select(kind):
            if kind == "Auto":
                draft.pop(key, None)
                name.set("Automatic")
                return
            path = (filedialog.askopenfilename(parent=dialog, filetypes=[("FL Studio project","*.flp")])
                    if kind == "FLP" else filedialog.askdirectory(parent=dialog, mustexist=True))
            if path:
                draft[key] = path
                name.set(path)
        ttk.Entry(line, textvariable=name, state="readonly", width=35).pack(side="left", ipady=3)
        for kind in ("FLP", "Folder", "Auto"):
            ttk.Button(line, text=kind, width=7, command=lambda k=kind: select(k)).pack(side="left", padx=2)
    for key, title in p.MODES.items():
        row(key, title)
    def apply():
        choices.clear()
        choices.update(draft)
        dialog.destroy()
    ttk.Button(dialog, text="Apply to settings", command=apply).pack(pady=8)
    dialog.bind("<Escape>", lambda e: dialog.destroy())
    parent.wait_window(dialog)


def menu(data, settings=False):
    win = tk.Tk()
    win.title("FL Project Launcher")
    win.configure(bg=BG)
    win.resizable(False, False)
    win.option_add("*Font", "{Segoe UI} 10")
    box = tk.Frame(win, bg=BG, padx=26, pady=22)
    box.pack()
    result = []
    def done(value):
        result.append(value)
        win.destroy()
    def label(value, size=10, color=MUTED, bold=False):
        tk.Label(box, text=value, fg=color, bg=BG, anchor="w", justify="left",
                 wraplength=410, font=("Segoe UI", size, "bold" if bold else "normal")).pack(fill="x", pady=3)
    def button(text, action, color=PANEL):
        tk.Button(box, text=text, command=action, bg=color, fg=TEXT if color==PANEL else BG,
                  bd=0, padx=14, pady=9, cursor="hand2", anchor="w",
                  font=("Segoe UI", 11, "bold")).pack(fill="x", pady=4)
    label("FL PROJECT LAUNCHER     /     3.0", 9, GREEN, True)
    if settings or not data:
        label("Settings" if data else "Set up your studio", 19, TEXT, True)
        alias = tk.StringVar(value=data.get("producer", ""))
        folder = tk.StringVar(value=data.get("root", str(Path.home() / "Music" / "Production")))
        keep = tk.BooleanVar(value=data.get("keep_source", True))
        clipboard = tk.BooleanVar(value=data.get("clipboard", True))
        confirm = tk.BooleanVar(value=data.get("confirm_clipboard", False))
        templates = dict(data.get("templates", {}))
        label("Producer name")
        entry = ttk.Entry(box, textvariable=alias, width=48)
        entry.pack(fill="x", ipady=5)
        entry.focus_set()
        label("Production folder")
        ttk.Entry(box, textvariable=folder).pack(fill="x", ipady=5)
        def browse():
            path = filedialog.askdirectory(parent=win, title="Select production folder")
            if path:
                folder.set(path)
        button("Browse folders...", browse)
        button("Choose templates...", lambda: choose_templates(win, templates))
        button("Edit word bank in Notepad", lambda: subprocess.Popen(["notepad.exe", str(WORD_BANK)]))
        tk.Checkbutton(box, text="Check clipboard first (always copies audio)", variable=clipboard,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT).pack(anchor="w", pady=4)
        tk.Checkbutton(box, text="Ask before importing clipboard audio", variable=confirm,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT).pack(anchor="w", pady=4)
        tk.Checkbutton(box, text="Keep original audio from intake folders", variable=keep,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT).pack(anchor="w", pady=5)
        label("Uncheck the last box to move audio from Loops or Instrumentals. Clipboard imports always copy.")
        def save():
            try:
                saved = save_settings(alias.get(), folder.get(), keep.get(), clipboard.get(), templates, confirm.get())
            except Exception as exc:
                messagebox.showerror("Settings", str(exc), parent=win)
                return
            done(saved)
        button("Save settings", save, GREEN)
        if data:
            button("Cancel", lambda: done(data))
    else:
        root = Path(data["root"])
        label("New project", 19, TEXT, True)
        label(data["producer"] + "   /   " + ("Copy folder imports" if data["keep_source"] else "Move folder imports"))
        label(str(root))
        for (key, title), color in zip(p.MODES.items(), (GREEN, "#b7abff", "#94ddec", "#ffc190")):
            button(title, lambda k=key: done(k), color)
        label("Copy an audio file in Explorer before starting Collab or Vocals. Choose custom templates in Settings." if data.get("clipboard", True) else "Clipboard imports are off. Choose templates in Settings.")
        def open_dir(name):
            try:
                os.startfile(str(root / name))
            except OSError as exc:
                messagebox.showerror("Folder unavailable", str(exc), parent=win)
        button("Open templates", lambda: open_dir("Templates"))
        button("Open artist lists and counter", lambda: open_dir("Config"))
        button("Settings", lambda: done("settings"))
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    win.geometry(f"+{max(0,(win.winfo_screenwidth()-win.winfo_width())//2)}+{max(0,(win.winfo_screenheight()-win.winfo_height())//2)}")
    win.mainloop()
    return result[0] if result else None


def main(argv):
    prepare_home()
    if getattr(sys, "frozen", False) and "--root" not in argv:
        install_app()
        if argv == ["--install-only"]:
            return 0
    setting = argv == ["--settings"]
    if argv and not setting:
        args = p.arguments(argv)
        if args.mode not in p.MODES:
            raise ValueError("Choose solo, lab, vox or self.")
        if "--root" in argv and "--producer" in argv:
            args.gui = True
            return p.run(args)
    data = {}
    if SETTINGS.exists():
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict) or not all(k in data for k in ("root","producer","keep_source")):
                data = {}
        except ValueError:
            data = {}
    if not data or setting:
        data = menu(data, True)
        if not data:
            return 0
    if argv and not setting:
        mode = args.mode
    else:
        while True:
            mode = menu(data)
            if not mode:
                return 0
            if mode != "settings":
                break
            data = menu(data, True) or data
        args = p.arguments([mode])
    args.gui = True
    args.root = Path(data["root"])
    args.producer = data["producer"]
    args.keep_source = args.keep_source or data["keep_source"]
    args.clipboard_first = data.get("clipboard", True)
    args.confirm_clipboard = data.get("confirm_clipboard", False)
    args.word_bank = WORD_BANK
    args.templates = data.get("templates", {})
    return p.run(args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except p.Cancelled:
        sys.exit(0)
    except Exception as exc:
        p.notify(str(exc), True)
        sys.exit(1)
