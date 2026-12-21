#!/usr/bin/env python3
"""Resolve QC 圖形介面:選母版 -> 按開始 -> 開報告。啟動時自動檢查更新。"""
import json, re, ssl, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

HERE = Path(__file__).resolve().parent
VERSION = "5.0"
UPDATE_BASE = "https://raw.githubusercontent.com/tppechristmas/tppe.christmas.gift/main/qc/"
BG, CARD, FG, MUTED, ACCENT = "#0e0f12", "#17191f", "#eceef2", "#8b919e", "#d9a441"
FONT = ("Helvetica Neue", 13)

def _open(url, timeout):
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl._create_unverified_context()
    return urllib.request.urlopen(url, timeout=timeout, context=ctx)

def self_update(log):
    try:
        with _open(UPDATE_BASE + "version.json", 5) as r:
            info = json.loads(r.read())
        if info.get("version", "") <= VERSION:
            log(f"已是最新版 V{VERSION}"); return
        for name in ("qc.py", "qc_gui.py"):
            with _open(UPDATE_BASE + name, 15) as r:
                (HERE / name).write_bytes(r.read())
        log(f"已更新到 V{info['version']}，請關閉重開")
        messagebox.showinfo("QC 更新", f"已更新到 V{info['version']}，請關閉視窗後重新打開")
    except Exception as e:
        log(f"更新檢查略過（{e}）")

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Resolve QC")
        self.geometry("820x640")
        self.minsize(720, 560)
        self.configure(bg=BG)
        self.input_path = tk.StringVar()
        self.ollama = tk.BooleanVar()
        self.fast = tk.BooleanVar(value=True)
        self.profile = tk.StringVar(value='不檢查規格')

        tk.Label(self, text="Resolve QC", font=("Helvetica Neue", 30, "bold"),
                 bg=BG, fg=FG).pack(anchor="w", padx=24, pady=(22, 0))
        tk.Label(self, text=f"自動化影像檢查 · V{VERSION}", font=FONT,
                 bg=BG, fg=MUTED).pack(anchor="w", padx=24, pady=(2, 18))

        card = tk.Frame(self, bg=CARD, highlightthickness=1, highlightbackground="#262a33")
        card.pack(fill="x", padx=24)
        tk.Label(card, text="母 版 檔 案", font=("Helvetica Neue", 11, "bold"),
                 bg=CARD, fg=MUTED).pack(anchor="w", padx=16, pady=(14, 6))
        row = tk.Frame(card, bg=CARD); row.pack(fill="x", padx=16)
        self.entry = tk.Entry(row, textvariable=self.input_path, font=FONT, bg=BG, fg=FG,
                 insertbackground=FG, relief="flat").pack(side="left", fill="x", expand=True, ipady=7)
        self.pick_btn = tk.Button(row, text="選擇…", command=self.pick, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0", activeforeground="#16181d", relief="flat", padx=14, pady=5).pack(side="left", padx=(8, 0))
        self.ollama_chk = tk.Checkbutton(card, text="Ollama AI 複查截圖（llava）", variable=self.ollama,
                       font=FONT, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG).pack(anchor="w", padx=12, pady=(12, 0))
        self.fast_chk = tk.Checkbutton(card, text="快速模式（取樣 1 fps、跳過完整解碼，約快一倍）",
                       variable=self.fast, font=FONT, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG)
        self.fast_chk.pack(anchor="w", padx=12, pady=(4, 12))

        prof_row = tk.Frame(self, bg=BG); prof_row.pack(fill="x", padx=24, pady=(14, 0))
        tk.Label(prof_row, text="交付規格：", font=FONT, bg=BG, fg=MUTED).pack(side="left")
        self.profile_menu = tk.OptionMenu(prof_row, self.profile,
            "不檢查規格", "電視台", "OTT", "影院母版")
        self.profile_menu.config(font=FONT, bg="#2e323c", fg=FG, relief="flat")
        self.profile_menu.pack(side="left")
        btns = tk.Frame(self, bg=BG); btns.pack(fill="x", padx=24, pady=16)
        self.run_btn = tk.Button(btns, text="開始 QC", command=self.run,
                                 font=("Helvetica Neue", 15, "bold"), bg=ACCENT, fg="#14100a", activebackground="#c1913a", activeforeground="#14100a",
                                 relief="flat", padx=28, pady=9)
        self.run_btn.pack(side="left")
        self.watch_btn = tk.Button(btns, text="監看 Deliver 資料夾", command=self.watch, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
                  activeforeground="#16181d", relief="flat", padx=18, pady=9).pack(side="left", padx=10)

        self.watch_label = tk.Label(self, text="監看資料夾：未選擇", font=FONT, bg=BG, fg=MUTED)
        self.watch_label.pack(anchor="w", padx=24, pady=(0, 8))
        self.progress = ttk.Progressbar(self, maximum=100)
        self.progress.pack(fill="x", padx=24, pady=(0, 8))
        self.progress_label = tk.Label(self, text="", font=FONT, bg=BG, fg=MUTED)
        self.progress_label.pack(anchor="w", padx=24)
        self.log_box = scrolledtext.ScrolledText(
            self, height=12, font=("Menlo", 11), bg="#0a0b0e", fg="#b8bec9",
            insertbackground=FG, relief="flat", padx=10, pady=8)
        self.log_box.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        tk.Button(self, text="複製 Log", command=self.copy_log, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
                  activeforeground="#16181d", relief="flat", padx=16, pady=6).pack(anchor="e", padx=24, pady=(0, 20))
        self.log_box.bind("<Command-c>", lambda e: self.copy_log())
        self.log_box.bind("<Command-a>", lambda e: (self.log_box.tag_add("sel", "1.0", "end"), "break")[1])
        threading.Thread(target=lambda: self_update(self.log), daemon=True).start()

    def copy_log(self):
        try:
            text = self.log_box.get("sel.first", "sel.last")
        except tk.TclError:
            text = self.log_box.get("1.0", "end").strip()
        self.clipboard_clear(); self.clipboard_append(text); self.update()

    def log(self, msg):
        self.after(0, lambda: (self.log_box.insert("end", str(msg) + "\n"),
                               self.log_box.see("end")))

    def pick(self):
        p = filedialog.askopenfilename(filetypes=[("影片", "*.mov *.mp4 *.mxf"), ("全部", "*.*")])
        if p: self.input_path.set(p)

    def _set_controls(self, state):
        for w in (self.entry, self.pick_btn, self.ollama_chk, self.fast_chk, self.profile_menu, self.watch_btn):
            w.config(state=state)

    def _exec(self, args, out_dir):
        self.run_btn.config(state="disabled", text="QC 進行中…")
        self._set_controls("disabled")
        def work():
            proc = subprocess.Popen([sys.executable, str(HERE / "qc.py")] + args,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                line = line.rstrip()
                self.log(line)
                m = re.search(r"約 (\d+)%", line)
                if m:
                    pct = int(m.group(1))
                    self.after(0, lambda p=pct: (self.progress.config(value=p),
                                                 self.progress_label.config(text=f"分析進度 {p}%")))
                if "完整解碼" in line:
                    self.after(0, lambda: self.progress_label.config(text="完整解碼檢查中…"))
            proc.wait()
            report = Path(out_dir) / "report.html"
            if report.exists():
                self.log("完成，開啟報告")
                webbrowser.open(report.resolve().as_uri())
            self.after(0, lambda: (self.run_btn.config(state="normal", text="開始 QC"),
                                   self._set_controls("normal")))
        threading.Thread(target=work, daemon=True).start()

    def run(self):
        p = self.input_path.get().strip()
        if not p or not Path(p).exists():
            messagebox.showerror("QC", "先選母版檔案"); return
        out = HERE / ("qc-report-" + Path(p).stem[:40])
        args = [p, "--out", str(out)]
        if self.ollama.get(): args += ["--ollama", "llava"]
        if self.fast.get(): args += ["--sample-fps", "1", "--skip-decode"]
        prof_map = {"電視台":"broadcast", "OTT":"ott", "影院母版":"cinema"}
        if self.profile.get() in prof_map: args += ["--profile", prof_map[self.profile.get()]]
        self._exec(args, out)

    def watch(self):
        d = filedialog.askdirectory(title="選 Deliver 輸出資料夾")
        if not d: return
        self.watch_label.config(text=f"監看資料夾：{d}", fg=ACCENT)
        self.log(f"監看中：{d}（Deliver 寫完自動跑，關視窗停止）")
        self._exec([d, "--watch"], HERE / "qc-report-watch")

if __name__ == "__main__":
    App().mainloop()
