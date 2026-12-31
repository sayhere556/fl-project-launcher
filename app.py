"""Standalone Windows entry point. The source launcher remains usable separately."""
import json
import os
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
import project as p

SETTINGS = Path(os.environ["LOCALAPPDATA"]) / "FL Project Launcher" / "settings.json"
BG, PANEL, TEXT, MUTED, GREEN = "#15171d", "#252932", "#f4f5fa", "#bec4d2", "#c3ec89"


def save_settings(alias, folder, keep):
    names = p.credits(alias)
    if len(names) != 1:
        raise ValueError("Enter one producer name.")
    root = Path(folder.strip()).expanduser()
    if not root.is_absolute():
        raise ValueError("Choose an absolute production folder.")
    for sub in ("Projects", "Loops", "Instrumentals", "Config", "Templates"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-lab", "-rec"):
        (root / "Templates" / (p.TOKEN + suffix)).mkdir(exist_ok=True)
    for name in ("RecordingClients.txt", "Collaborators.txt"):
        path = root / "Config" / name
        if not path.exists():
            path.touch(exist_ok=True)
    data = dict(producer=names[0], root=str(root), keep_source=keep)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=SETTINGS.parent, delete=False) as out:
        json.dump(data, out, indent=2)
    Path(out.name).replace(SETTINGS)
    return data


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
    label("FL PROJECT LAUNCHER     /     2.0", 9, GREEN, True)
    if settings or not data:
        label("Settings" if data else "Set up your studio", 19, TEXT, True)
        alias = tk.StringVar(value=data.get("producer", ""))
        folder = tk.StringVar(value=data.get("root", str(Path.home() / "Music" / "Production")))
        keep = tk.BooleanVar(value=data.get("keep_source", True))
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
        tk.Checkbutton(box, text="Keep original audio after import", variable=keep,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT).pack(anchor="w", pady=5)
        label("When unchecked, automatic imports move the newest file from Loops or Instrumentals after verifying the copy.")
        label("Save creates missing folders. Existing templates and artist lists are preserved.")
        def save():
            try:
                saved = save_settings(alias.get(), folder.get(), keep.get())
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
        label(data["producer"] + "   /   " + ("Copy imports" if data["keep_source"] else "Move imports"))
        label(str(root))
        for (key, title), color in zip(p.MODES.items(), (GREEN, "#b7abff", "#94ddec", "#ffc190")):
            button(title, lambda k=key: done(k), color)
        label("Place one main FLP in each template folder. Use -lab for Collab and -rec for vocals. Add artist names in Config, one per line.")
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
    return p.run(args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except p.Cancelled:
        sys.exit(0)
    except Exception as exc:
        p.notify(str(exc), True)
        sys.exit(1)
