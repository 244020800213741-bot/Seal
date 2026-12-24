"""Seal para PC: interfaz tkinter sobre yt-dlp (sin dependencias extra)."""
import json, os, re, shutil, subprocess, sys, threading
from pathlib import Path

HISTORY = Path.home() / ".seal_desktop_history.json"
AUDIO_FORMATS = ["mp3", "m4a", "opus", "flac", "wav"]
BROWSERS = ["ninguno", "firefox", "edge", "chrome", "brave", "opera"]
HEIGHTS = ["mejor", "2160", "1440", "1080", "720", "480", "360"]


def yt_dlp_cmd():
    exe = shutil.which("yt-dlp")
    return [exe] if exe else [sys.executable, "-m", "yt_dlp"]


def build_args(url, outdir, audio=False, audio_fmt="mp3", height="mejor",
               playlist=False, subs=False, thumb=False, extra="", cookies="ninguno"):
    a = ["--newline", "--progress-template", "download:%(progress._percent_str)s",
         "-o", os.path.join(outdir, "%(title).200B [%(id)s].%(ext)s"),
         "--yes-playlist" if playlist else "--no-playlist"]
    if audio:
        a += ["-x", "--audio-format", audio_fmt, "-f", "bestaudio/best"]
    elif height != "mejor":
        a += ["-f", f"bv*[height<={height}]+ba/b[height<={height}]"]
    if subs:
        a += ["--write-subs", "--embed-subs"]
    if thumb:
        a += ["--embed-thumbnail"]
    if cookies != "ninguno":
        a += ["--cookies-from-browser", cookies]
    a += extra.split()
    return a + [url]


FILE_RE = re.compile(r'(?:Destination: |Merging formats into ")(.+?)"?$')


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk(); root.title("Seal para PC"); root.geometry("640x560")
    url = tk.StringVar(); out = tk.StringVar(value=str(Path.home() / "Downloads"))
    mode = tk.StringVar(value="video"); height = tk.StringVar(value="mejor")
    afmt = tk.StringVar(value="mp3"); cookies = tk.StringVar(value="ninguno"); extra = tk.StringVar()
    flags = {k: tk.BooleanVar() for k in ("playlist", "subs", "thumb")}
    proc = {"p": None}

    f = ttk.Frame(root, padding=10); f.pack(fill="both", expand=True)
    ttk.Label(f, text="URL").grid(row=0, column=0, sticky="w")
    ttk.Entry(f, textvariable=url).grid(row=0, column=1, columnspan=3, sticky="ew")
    ttk.Label(f, text="Carpeta").grid(row=1, column=0, sticky="w")
    ttk.Entry(f, textvariable=out).grid(row=1, column=1, columnspan=2, sticky="ew")
    ttk.Button(f, text="…", width=3, command=lambda: out.set(
        filedialog.askdirectory(initialdir=out.get()) or out.get())).grid(row=1, column=3)
    ttk.Radiobutton(f, text="Video", variable=mode, value="video").grid(row=2, column=0)
    ttk.Radiobutton(f, text="Audio", variable=mode, value="audio").grid(row=2, column=1)
    ttk.Combobox(f, textvariable=height, values=HEIGHTS, width=8, state="readonly").grid(row=2, column=2)
    ttk.Combobox(f, textvariable=afmt, values=AUDIO_FORMATS, width=8, state="readonly").grid(row=2, column=3)
    for i, (k, t) in enumerate((("playlist", "Lista"), ("subs", "Subtítulos"), ("thumb", "Miniatura"))):
        ttk.Checkbutton(f, text=t, variable=flags[k]).grid(row=3, column=i)
    ttk.Label(f, text="Args extra").grid(row=4, column=0, sticky="w")
    ttk.Entry(f, textvariable=extra).grid(row=4, column=1, columnspan=2, sticky="ew")
    ttk.Combobox(f, textvariable=cookies, values=BROWSERS, width=8, state="readonly").grid(row=4, column=3)
    bar = ttk.Progressbar(f, maximum=100); bar.grid(row=6, column=0, columnspan=4, sticky="ew", pady=6)
    log = tk.Text(f, height=10, state="disabled"); log.grid(row=7, column=0, columnspan=4, sticky="nsew")
    ttk.Label(f, text="Historial (doble clic abre la carpeta)").grid(row=8, column=0, columnspan=4, sticky="w")
    hist = tk.Listbox(f, height=6); hist.grid(row=9, column=0, columnspan=4, sticky="nsew")
    f.columnconfigure(1, weight=1); f.rowconfigure(7, weight=1); f.rowconfigure(9, weight=1)

    items = json.loads(HISTORY.read_text("utf-8")) if HISTORY.exists() else []
    for p in items: hist.insert("end", p)
    hist.bind("<Double-1>", lambda e: hist.curselection() and os.startfile(
        os.path.dirname(hist.get(hist.curselection()[0]))))

    def say(s):
        log.config(state="normal"); log.insert("end", s + "\n"); log.see("end"); log.config(state="disabled")

    def worker(args):
        last = None
        flags_ = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        p = proc["p"] = subprocess.Popen(yt_dlp_cmd() + args, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=flags_)
        for line in p.stdout:
            line = line.rstrip()
            if line.startswith("download:"):
                try: root.after(0, bar.config, {"value": float(line[9:].strip().rstrip("%"))})
                except ValueError: pass
                continue
            m = FILE_RE.search(line)
            if m: last = m.group(1)
            root.after(0, say, line)
        ok = p.wait() == 0
        def done():
            nonlocal last
            go.config(state="normal")
            if ok and last:
                items.insert(0, last); hist.insert(0, last)
                HISTORY.write_text(json.dumps(items[:200]), "utf-8")
            say("Listo." if ok else f"Terminó con código {p.returncode}")
        root.after(0, done)

    def start():
        if not url.get().strip(): return messagebox.showwarning("Seal", "Pega una URL")
        os.makedirs(out.get(), exist_ok=True); bar.config(value=0); go.config(state="disabled")
        args = build_args(url.get().strip(), out.get(), mode.get() == "audio", afmt.get(),
                          height.get(), flags["playlist"].get(), flags["subs"].get(),
                          flags["thumb"].get(), extra.get(), cookies.get())
        threading.Thread(target=worker, args=(args,), daemon=True).start()

    def cancel():
        if proc["p"] and proc["p"].poll() is None: proc["p"].terminate()

    go = ttk.Button(f, text="Descargar", command=start); go.grid(row=5, column=0, columnspan=2)
    ttk.Button(f, text="Cancelar", command=cancel).grid(row=5, column=2, columnspan=2)
    root.mainloop()


def _selftest():
    a = build_args("U", "d", audio=True, audio_fmt="m4a")
    assert "-x" in a and a[a.index("--audio-format") + 1] == "m4a" and a[-1] == "U"
    v = build_args("U", "d", height="720", subs=True, extra="--limit-rate 1M")
    assert "bv*[height<=720]+ba/b[height<=720]" in v and "--embed-subs" in v and "1M" in v
    assert build_args("U", "d", cookies="firefox")[-3:-1] == ["--cookies-from-browser", "firefox"]
    assert "--no-playlist" in v and "--yes-playlist" in build_args("U", "d", playlist=True)
    assert FILE_RE.search('[Merger] Merging formats into "C:\\a b.mkv"').group(1) == "C:\\a b.mkv"
    print("ok")


if __name__ == "__main__":
    _selftest() if "--selftest" in sys.argv else run_gui()
