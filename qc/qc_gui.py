#!/usr/bin/env python3
"""Resolve QC 圖形介面:選母版 -> 按開始 -> 開報告。啟動時自動檢查更新。"""
import json, re, ssl, subprocess, time, sys, threading, urllib.request, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

HERE = Path(__file__).resolve().parent
VERSION = "6.1"
UPDATE_BASE = "https://raw.githubusercontent.com/tppechristmas/tppe.christmas.gift/main/qc/"
BG, CARD, FG, MUTED, ACCENT = "#0e0f12", "#17191f", "#eceef2", "#8b919e", "#d9a441"
FONT = ("Helvetica Neue", 13)
LOGO_B64 = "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"

def _open(url, timeout):
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl._create_unverified_context()
    return urllib.request.urlopen(url, timeout=timeout, context=ctx)

def self_update(log):
    try:
        with _open(UPDATE_BASE + "version.json?t=" + str(int(time.time())), 5) as r:
            info = json.loads(r.read())
        if tuple(map(int, info.get("version","0").split("."))) <= tuple(map(int, VERSION.split("."))):
            log(f"已是最新版 V{VERSION}"); return
        for name in ("qc.py", "qc_gui.py"):
            with _open(UPDATE_BASE + name + "?t=" + str(int(time.time())), 15) as r:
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
        self.color = tk.StringVar(value='P3-D65')
        self.fps = tk.StringVar(value='24')

        header = tk.Frame(self, bg=BG); header.pack(fill="x", padx=24, pady=(22, 0))
        try:
            self.logo_img = tk.PhotoImage(data=LOGO_B64)
            tk.Label(header, image=self.logo_img, bg=BG).pack(side="left")
        except Exception:
            pass
        tk.Label(header, text="Resolve QC", font=("Helvetica Neue", 30, "bold"),
                 bg=BG, fg=FG).pack(side="left", padx=(16, 0))
        tk.Label(self, text=f"自動化影像檢查 · V{VERSION}", font=FONT,
                 bg=BG, fg=MUTED).pack(anchor="w", padx=24, pady=(2, 18))

        card = tk.Frame(self, bg=CARD, highlightthickness=1, highlightbackground="#262a33")
        card.pack(fill="x", padx=24)
        tk.Label(card, text="母 版 檔 案", font=("Helvetica Neue", 11, "bold"),
                 bg=CARD, fg=MUTED).pack(anchor="w", padx=16, pady=(14, 6))
        row = tk.Frame(card, bg=CARD); row.pack(fill="x", padx=16)
        self.entry = tk.Entry(row, textvariable=self.input_path, font=FONT, bg=BG, fg=FG,
                 insertbackground=FG, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.pick_btn = tk.Button(row, text="選擇…", command=self.pick, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0", activeforeground="#16181d", relief="flat", padx=14, pady=5)
        self.pick_btn.pack(side="left", padx=(8, 0))
        self.ollama_chk = tk.Checkbutton(card, text="Ollama AI 複查截圖（llava）", variable=self.ollama,
                       font=FONT, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG)
        self.ollama_chk.pack(anchor="w", padx=12, pady=(12, 0))
        self.fast_chk = tk.Checkbutton(card, text="快速模式（取樣 1 fps、跳過完整解碼，約快一倍）",
                       variable=self.fast, font=FONT, bg=CARD, fg=FG, selectcolor=BG,
                       activebackground=CARD, activeforeground=FG)
        self.fast_chk.pack(anchor="w", padx=12, pady=(4, 12))

        prof_row = tk.Frame(self, bg=BG); prof_row.pack(fill="x", padx=24, pady=(14, 0))
        tk.Label(prof_row, text="交付規格：", font=FONT, bg=BG, fg=MUTED).pack(side="left")
        self.profile_menu = tk.OptionMenu(prof_row, self.profile,
            "不檢查規格",
            "DCI 2K · 2048x1080 · P3 · 24fps", "DCI 4K · 4096x2160 · P3 · 24fps",
            "DCI Flat 2K · 1998x1080 · P3 · 24fps", "DCI Flat 4K · 3996x2160 · P3 · 24fps",
            "DCI Scope 2K · 2048x858 · P3 · 24fps", "DCI Scope 4K · 4096x1716 · P3 · 24fps",
            "3840x2160 · Rec709/P3-D65 · 24fps", "1920x1080 · Rec709 · 24fps")
        self.profile_menu.config(font=FONT, bg="#2e323c", fg=FG, relief="flat")
        self.profile_menu.pack(side="left")
        tk.Label(prof_row, text="Color Space：", font=FONT, bg=BG, fg=MUTED).pack(side="left", padx=(16, 0))
        self.color_menu = tk.OptionMenu(prof_row, self.color, "P3-D65", "Rec.709", "P3-DCI")
        self.color_menu.config(font=FONT, bg="#2e323c", fg=FG, relief="flat")
        self.color_menu.pack(side="left")
        tk.Label(prof_row, text="FPS：", font=FONT, bg=BG, fg=MUTED).pack(side="left", padx=(16, 0))
        self.fps_menu = tk.OptionMenu(prof_row, self.fps, "24", "23.976")
        self.fps_menu.config(font=FONT, bg="#2e323c", fg=FG, relief="flat")
        self.fps_menu.pack(side="left")
        btns = tk.Frame(self, bg=BG); btns.pack(fill="x", padx=24, pady=16)
        self.run_btn = tk.Button(btns, text="開始 QC", command=self.run,
                                 font=("Helvetica Neue", 15, "bold"), bg=ACCENT, fg="#14100a", activebackground="#c1913a", activeforeground="#14100a",
                                 relief="flat", padx=28, pady=9)
        self.run_btn.pack(side="left")
        self.watch_btn = tk.Button(btns, text="監看 Deliver 資料夾", command=self.watch, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
                  activeforeground="#16181d", relief="flat", padx=18, pady=9)
        self.watch_btn.pack(side="left", padx=10)

        self.watch_label = tk.Label(self, text="監看資料夾：未選擇", font=FONT, bg=BG, fg=MUTED)
        watch_row = tk.Frame(self, bg=BG); watch_row.pack(fill="x", padx=24, pady=(0, 8))
        self.watch_label.pack(in_=watch_row, side="left")
        self.clear_watch_btn = tk.Button(watch_row, text="清空監看", command=self.clear_watch,
            font=FONT, bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
            activeforeground="#16181d", relief="flat", padx=12, pady=3)
        self.clear_watch_btn.pack(side="left", padx=(12, 0))
        self.progress = ttk.Progressbar(self, maximum=100)
        self.progress.pack(fill="x", padx=24, pady=(0, 8))
        self.progress_label = tk.Label(self, text="", font=FONT, bg=BG, fg=MUTED)
        self.progress_label.pack(anchor="w", padx=24)
        self.log_box = scrolledtext.ScrolledText(
            self, height=12, font=("Menlo", 11), bg="#0a0b0e", fg="#b8bec9",
            insertbackground=FG, relief="flat", padx=10, pady=8,
            selectbackground="#d9a441", selectforeground="#14100a")
        self.log_box.pack(fill="x", padx=24, pady=(0, 8))
        self.log_box.config(height=6)
        tk.Label(self, text="QC 報告", font=("Helvetica Neue", 13, "bold"),
                 bg=BG, fg=FG).pack(anchor="w", padx=24, pady=(6, 4))
        self.report_label = tk.Label(self, text="尚未執行", font=FONT, bg=BG, fg=MUTED)
        self.report_label.pack(anchor="w", padx=24)
        cols = ("level", "type", "tc", "desc")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=8)
        for c, t, w in (("level","程度",70),("type","類型",170),("tc","時間碼",110),("desc","說明",420)):
            self.tree.heading(c, text=t); self.tree.column(c, width=w)
        self.tree.pack(fill="both", expand=True, padx=24, pady=(4, 8))
        bottom = tk.Frame(self, bg=BG); bottom.pack(fill="x", padx=24, pady=(0, 20))
        tk.Button(bottom, text="檢查更新", command=self.check_update, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
                  activeforeground="#16181d", relief="flat", padx=16, pady=6).pack(side="right", padx=(8, 0))
        tk.Button(bottom, text="複製 Log", command=self.copy_log, font=FONT,
                  bg="#f2f3f5", fg="#16181d", activebackground="#d8dbe0",
                  activeforeground="#16181d", relief="flat", padx=16, pady=6).pack(side="right")
        self.log_box.bind("<Command-c>", lambda e: self.copy_log())
        self.log_box.bind("<Command-a>", lambda e: (self.log_box.tag_add("sel", "1.0", "end"), "break")[1])
        threading.Thread(target=lambda: self_update(self.log), daemon=True).start()

    def check_update(self):
        self.log("檢查更新中…")
        threading.Thread(target=lambda: self_update(self.log), daemon=True).start()

    def show_report(self, result_path):
        try:
            d = json.loads(Path(result_path).read_text(encoding="utf-8"))
        except Exception as e:
            self.report_label.config(text=f"報告讀取失敗：{e}"); return
        self.report_label.config(
            text=f"{d.get('status','?')} · Shot {len(d.get('shots',[]))} · 異常 {len(d.get('events',[]))} · {d.get('meta','')}",
            fg=ACCENT if d.get("status") != "PASS" else "#7bc47f")
        for row in self.tree.get_children():
            self.tree.delete(row)
        for e in d.get("events", []):
            self.tree.insert("", "end", values=(e.get("level"), e.get("type"),
                                                e.get("timecode"), e.get("desc")))
        if not d.get("events"):
            self.tree.insert("", "end", values=("", "無異常", "", ""))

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
        for w in (self.entry, self.pick_btn, self.ollama_chk, self.fast_chk, self.profile_menu, self.color_menu, self.fps_menu, self.watch_btn):
            if w is not None:
                w.config(state=state)

    def _exec(self, args, out_dir):
        self.run_btn.config(state="disabled", text="QC 進行中…")
        self._set_controls("disabled")
        def work():
            proc = subprocess.Popen([sys.executable, str(HERE / "qc.py")] + args,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.proc = proc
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
            result = Path(out_dir) / "result.json"
            if result.exists():
                self.log("完成，報告已載入下方")
                self.after(0, lambda: self.show_report(result))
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
        prof_map = {"DCI 2K · 2048x1080 · P3 · 24fps":"dci2k", "DCI 4K · 4096x2160 · P3 · 24fps":"dci4k",
            "DCI Flat 2K · 1998x1080 · P3 · 24fps":"flat2k", "DCI Flat 4K · 3996x2160 · P3 · 24fps":"flat4k",
            "DCI Scope 2K · 2048x858 · P3 · 24fps":"scope2k", "DCI Scope 4K · 4096x1716 · P3 · 24fps":"scope4k",
            "3840x2160 · Rec709/P3-D65 · 24fps":"uhd", "1920x1080 · Rec709 · 24fps":"hd"}
        if self.profile.get() in prof_map:
            args += ["--profile", prof_map[self.profile.get()],
                     "--color", {"P3-D65":"p3d65","Rec.709":"rec709","P3-DCI":"p3dci"}[self.color.get()],
                     "--fps", self.fps.get()]
        self._exec(args, out)

    def clear_watch(self):
        proc = getattr(self, "proc", None)
        if proc and proc.poll() is None:
            proc.terminate()
            self.log("已停止監看")
        self.watch_label.config(text="監看資料夾：未選擇", fg=MUTED)
        self.run_btn.config(state="normal", text="開始 QC")
        self._set_controls("normal")

    def watch(self):
        d = filedialog.askdirectory(title="選 Deliver 輸出資料夾")
        if not d: return
        self.watch_label.config(text=f"監看資料夾：{d}", fg=ACCENT)
        self.log(f"監看中：{d}（Deliver 寫完自動跑，關視窗停止）")
        self._exec([d, "--watch"], HERE / "qc-report-watch")

if __name__ == "__main__":
    App().mainloop()
