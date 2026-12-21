#!/usr/bin/env python3
"""Resolve QC 圖形介面:選母版 -> 按開始 -> 開報告。啟動時自動檢查更新。"""
import json, os, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

HERE = Path(__file__).resolve().parent
VERSION = "4.1"
UPDATE_BASE = "https://raw.githubusercontent.com/tppechristmas/tppe.christmas.gift/main/qc/"

def self_update(log):
    try:
        with urllib.request.urlopen(UPDATE_BASE + "version.json", timeout=5) as r:
            info = json.loads(r.read())
        if info.get("version", "") <= VERSION:
            log(f"已是最新版 V{VERSION}")
            return
        for name in ("qc.py", "qc_gui.py"):
            with urllib.request.urlopen(UPDATE_BASE + name, timeout=15) as r:
                data = r.read()
            (HERE / name).write_bytes(data)
        log(f"已更新到 V{info['version']}，請關閉重開")
        messagebox.showinfo("QC 更新", f"已更新到 V{info['version']}，請關閉視窗後重新打開")
    except Exception as e:
        log(f"更新檢查略過（{e}）")

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Resolve QC V{VERSION}")
        self.geometry("720x520")
        self.input_path = tk.StringVar()
        self.ollama = tk.BooleanVar()
        tk.Label(self, text="母版檔案：").pack(anchor="w", padx=12, pady=(12, 2))
        row = tk.Frame(self); row.pack(fill="x", padx=12)
        tk.Entry(row, textvariable=self.input_path).pack(side="left", fill="x", expand=True)
        tk.Button(row, text="選擇檔案…", command=self.pick).pack(side="left", padx=6)
        tk.Checkbutton(self, text="Ollama AI 複查截圖（llava，需先安裝 Ollama）",
                       variable=self.ollama).pack(anchor="w", padx=12, pady=8)
        btns = tk.Frame(self); btns.pack(padx=12, anchor="w")
        self.run_btn = tk.Button(btns, text="開始 QC", command=self.run, width=14)
        self.run_btn.pack(side="left")
        tk.Button(btns, text="監看資料夾（Deliver 自動跑）", command=self.watch).pack(side="left", padx=8)
        self.log_box = scrolledtext.ScrolledText(self, height=18)
        self.log_box.pack(fill="both", expand=True, padx=12, pady=12)
        threading.Thread(target=lambda: self_update(self.log), daemon=True).start()

    def log(self, msg):
        self.after(0, lambda: (self.log_box.insert("end", str(msg) + "\n"),
                               self.log_box.see("end")))

    def pick(self):
        p = filedialog.askopenfilename(filetypes=[("影片", "*.mov *.mp4 *.mxf"), ("全部", "*.*")])
        if p: self.input_path.set(p)

    def _exec(self, args, out_dir):
        self.run_btn.config(state="disabled")
        def work():
            proc = subprocess.Popen([sys.executable, str(HERE / "qc.py")] + args,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                self.log(line.rstrip())
            proc.wait()
            report = Path(out_dir) / "report.html"
            if report.exists():
                self.log("完成，開啟報告")
                webbrowser.open(report.resolve().as_uri())
            self.after(0, lambda: self.run_btn.config(state="normal"))
        threading.Thread(target=work, daemon=True).start()

    def run(self):
        p = self.input_path.get().strip()
        if not p or not Path(p).exists():
            messagebox.showerror("QC", "先選母版檔案"); return
        out = HERE / ("qc-report-" + Path(p).stem[:40])
        args = [p, "--out", str(out)]
        if self.ollama.get(): args += ["--ollama", "llava"]
        self._exec(args, out)

    def watch(self):
        d = filedialog.askdirectory(title="選 Deliver 輸出資料夾")
        if not d: return
        self.log(f"監看中：{d}（Deliver 寫完自動跑，關視窗停止）")
        self._exec([d, "--watch"], HERE / "qc-report-watch")

if __name__ == "__main__":
    App().mainloop()
