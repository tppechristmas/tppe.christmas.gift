#!/usr/bin/env python3
"""DaVinci Resolve 自動化影像 QC — V1~V5-lite
用法: python3 qc.py input.mov [--out report_dir] [--ollama model] [--sample-fps 2]
逐幀串流分析(降採樣),不把整片載入記憶體。無 Reference Master,以 Shot 為單位。
"""
import argparse, base64, glob, html, json, os, shutil, subprocess, sys, time, urllib.request
from fractions import Fraction
from pathlib import Path
try:
    import numpy as np
except ImportError:
    print("缺 numpy，先跑這行裝好再重跑 QC：\n  pip3 install numpy", flush=True)
    sys.exit(2)

def find_tool(name):
    """不用靠 PATH：依序找環境變數、PATH、qc.py 同資料夾、
    pip static-ffmpeg 的位置(~/Library/Python/*/bin/static_*)、常見安裝路徑。
    Intel Mac 沒 Homebrew、新開終端機 PATH 掉了都能跑。"""
    env = os.environ.get("QC_" + name.upper())
    if env and Path(env).exists():
        return env
    found = shutil.which(name)
    if found:
        return found
    here = Path(__file__).resolve().parent
    candidates = [here / name, here / ("static_" + name)]
    candidates += [Path(x) for x in sorted(glob.glob(
        str(Path.home() / "Library" / "Python" / "*" / "bin" / ("static_" + name))), reverse=True)]
    candidates += [Path(x) for x in sorted(glob.glob(
        "/Library/Frameworks/Python.framework/Versions/*/bin/static_" + name), reverse=True)]
    candidates += [Path(d) / name for d in
                   ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")]
    for c in candidates:
        if c.exists() and os.access(c, os.X_OK):
            return str(c)
    return None

FFMPEG = find_tool("ffmpeg")
FFPROBE = find_tool("ffprobe")

def preflight():
    missing = [n for n, v in (("ffmpeg", FFMPEG), ("ffprobe", FFPROBE)) if not v]
    if missing:
        print("找不到 " + "、".join(missing) + "。不用裝 Homebrew，跑這行就好：\n"
              "  pip3 install static-ffmpeg\n"
              "裝完直接重跑 QC，不用 export PATH、不用做連結。", flush=True)
        sys.exit(2)

def probe(path):
    out = subprocess.check_output([FFPROBE,"-v","error","-show_format","-show_streams","-of","json",str(path)])
    return json.loads(out)

def tc(sec, fps):
    f = int(round(sec*fps)); s, fr = divmod(f, int(round(fps)) or 24)
    h, s = divmod(s, 3600); m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{fr:02d}"

def decode_check(path):
    p = subprocess.run([FFMPEG,"-v","error","-i",str(path),"-f","null","-"],
                       capture_output=True, text=True)
    return p.returncode, p.stderr.strip()[-2000:]

def block_metrics(fr, bs=16):
    """破圖/異常區塊指標(在降採樣影格上):
    flat_sat: 近乎純色又高飽和的區塊比例(綠/洋紅色塊、解碼錯誤常見)
    extreme : 單通道爆滿、另一通道近零的區塊比例
    blockiness: 16px 網格邊界的跳變 / 區塊內部跳變(>~2 表示邊界異常明顯)"""
    h, w = fr.shape[:2]
    hh, ww = h//bs*bs, w//bs*bs
    if hh == 0 or ww == 0:
        return dict(flat_sat=0.0, extreme=0.0, blockiness=1.0)
    crop = fr[:hh, :ww]
    blocks = crop.reshape(hh//bs, bs, ww//bs, bs, 3)
    bmean = blocks.mean(axis=(1, 3))                    # (by,bx,3)
    bstd = blocks.std(axis=(1, 3)).mean(axis=2)         # (by,bx)
    bsat = bmean.max(axis=2) - bmean.min(axis=2)
    flat_sat = float(((bstd < 3) & (bsat > 90)).mean())
    extreme = float(((bmean.max(axis=2) > 240) & (bmean.min(axis=2) < 20)).mean())
    gray = crop.mean(axis=2)
    dx = np.abs(np.diff(gray, axis=1)); dy = np.abs(np.diff(gray, axis=0))
    bx = dx[:, bs-1::bs]; by = dy[bs-1::bs, :]
    ix = np.delete(dx, np.arange(bs-1, ww-1, bs), axis=1)
    iy = np.delete(dy, np.arange(bs-1, hh-1, bs), axis=0)
    boundary = float(np.concatenate([bx.ravel(), by.ravel()]).mean())
    interior = float(np.concatenate([ix.ravel(), iy.ravel()]).mean())
    return dict(flat_sat=flat_sat, extreme=extreme,
                blockiness=boundary/(interior+1.0))


def analyze(path, sample_fps, w=320):
    """串流讀取降採樣影格,回傳每幀統計與事件。"""
    info = probe(path)
    vs = next(s for s in info["streams"] if s["codec_type"]=="video")
    fps = float(Fraction(vs.get("r_frame_rate","24/1"))) or 24.0
    h = max(2, int(w*vs["height"]/vs["width"])//2*2)
    cmd = [FFMPEG,"-v","error","-i",str(path),"-vf",f"fps={sample_fps},scale={w}:{h}",
           "-f","rawvideo","-pix_fmt","rgb24","-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    frame_bytes = w*h*3
    stats, prev, prev_gray = [], None, None
    idx = 0
    dur = float(info["format"].get("duration", 0) or 0)
    print(f"分析中：{Path(path).name}（{dur:.0f} 秒，取樣 {sample_fps:g} fps）…", flush=True)
    last_print = time.time()
    while True:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes: break
        fr = np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32)
        gray = fr.mean(axis=2)
        rgb = fr.reshape(-1,3).mean(axis=0)
        diff = float(np.abs(gray-prev_gray).mean()) if prev_gray is not None else 0.0
        stats.append(dict(t=idx/sample_fps, luma=float(gray.mean()),
                          rgb=[float(x) for x in rgb],
                          sat=float((fr.max(2)-fr.min(2)).mean()),
                          diff=diff,
                          black_ratio=float((gray<16).mean()),
                          illegal_ratio=float(((gray<16)|(gray>235)).mean()),
                          white_ratio=float((gray>245).mean()),
                          **block_metrics(fr)))
        prev_gray = gray; idx += 1
        if time.time() - last_print >= 10:
            last_print = time.time()
            pct = f"（約 {idx/sample_fps/dur:.0%}）" if dur else ""
            print(f"  已分析到 {idx/sample_fps:.0f} 秒{pct}，還在跑，沒卡住", flush=True)
    proc.wait()
    return info, fps, stats

def detect(stats, fps):
    events, shots = [], []
    if not stats: return events, shots
    # Shot 切分:相鄰幀差異突增
    cuts = [0] + [i for i in range(1,len(stats)) if stats[i]["diff"]>28] + [len(stats)]
    for a,b in zip(cuts, cuts[1:]):
        seg = stats[a:b]
        shots.append(dict(start=seg[0]["t"], end=seg[-1]["t"],
                          luma=float(np.mean([s["luma"] for s in seg])),
                          rgb=[float(np.mean([s["rgb"][c] for s in seg])) for c in range(3)]))
        if seg[-1]["t"]-seg[0]["t"]>=0.5 and float(np.mean([s["black_ratio"] for s in seg]))>0.98:
            events.append(("黑畫面段落",seg[0]["t"],"WARNING","整段接近全黑(刻意黑畫面請人工確認)"))
        # Shot 內異常(相對該 Shot 中位數,避免誤判刻意風格)
        med_luma = float(np.median([s["luma"] for s in seg]))
        med_rgb = np.median([s["rgb"] for s in seg], axis=0)
        med_flat = float(np.median([s.get("flat_sat",0) for s in seg]))
        med_block = float(np.median([s.get("blockiness",1) for s in seg]))
        for i,s in enumerate(seg):
            t = s["t"]
            if s["black_ratio"]>0.98 and med_luma>25:
                events.append(("黑幀",t,"FAIL",f"黑畫面比例 {s['black_ratio']:.0%}"))
            elif abs(s["luma"]-med_luma)>45 and len(seg)>4:
                events.append(("曝光突變",t,"WARNING",f"亮度 {s['luma']:.0f} vs Shot 中位數 {med_luma:.0f}"))
            if len(seg)>4 and np.max(np.abs(np.array(s["rgb"])-med_rgb))>38:
                events.append(("色彩突變/疑似色偏",t,"WARNING",f"RGB {[round(x) for x in s['rgb']]} vs Shot 中位數 {[round(x) for x in med_rgb]}"))
            if s.get("flat_sat",0)>0.10 and s["flat_sat"]>med_flat+0.08:
                events.append(("疑似破圖/異常色塊",t,
                               "FAIL" if (s["flat_sat"]>0.20 and s["flat_sat"]>med_flat+0.15) else "WARNING",
                               f"純色高飽和區塊佔 {s['flat_sat']:.0%}(Shot 中位數 {med_flat:.0%};刻意純色畫面請人工確認)"))
            elif s.get("blockiness",1)>2.2 and (s["blockiness"]>med_block*1.8 or s["blockiness"]>3.5):
                events.append(("疑似破圖/區塊邊界異常",t,"WARNING",
                               f"區塊邊界跳變比 {s['blockiness']:.1f}(Shot 中位數 {med_block:.1f};馬賽克/像素風格請人工確認)"))
            if i>0 and seg[i-1]["diff"]<0.15 and s["diff"]<0.15 and med_luma>20:
                pass  # 凍結在下方連續段處理
    # 凍結:連續 diff 極低 >=1.5 秒(取樣幀)
    run=0; reported=False
    for i,s in enumerate(stats):
        if i>0 and s["diff"]<0.12 and s["black_ratio"]<=0.98:
            run += 1
        else:
            run=0; reported=False
        if run>=3 and not reported:
            events.append(("疑似凍結",s["t"],"WARNING","連續影格幾乎無變化(定格/靜止鏡頭請人工確認)"))
            reported=True
    # 閃爍:亮度高頻交替
    for i in range(2,len(stats)):
        d1=stats[i-1]["luma"]-stats[i-2]["luma"]; d2=stats[i]["luma"]-stats[i-1]["luma"]
        if d1*d2<0 and abs(d1)>18 and abs(d2)>18 and stats[i]["diff"]<=28 and stats[i-1]["diff"]<=28:
            events.append(("疑似閃爍",stats[i]["t"],"WARNING",f"亮度跳動 {d1:+.0f}/{d2:+.0f}"))
    # 合併相鄰同類事件(2 秒內)
    events.sort(key=lambda e:e[1]); merged=[]
    for e in events:
        if merged and merged[-1][0]==e[0] and e[1]-merged[-1][1]<6: continue
        merged.append(e)
    # 同場景分群:平均 RGB/亮度接近的 Shot 歸同一群,供人工比對鏡頭一致性(不下判定)
    groups = []
    for sh in shots:
        for g in groups:
            c = g[0]
            if np.linalg.norm(np.array(sh["rgb"])-np.array(c["rgb"]))<28 and abs(sh["luma"]-c["luma"])<20:
                sh["scene"] = groups.index(g)+1; g.append(sh); break
        else:
            sh["scene"] = len(groups)+1; groups.append([sh])
    return merged, shots

def screenshot(path, t, out):
    subprocess.run([FFMPEG,"-v","error","-ss",str(t),"-i",str(path),"-frames:v","1",
                    "-vf","scale=480:-2","-y",str(out)], check=False)
    return out if Path(out).exists() else None

def ollama_check(model, img_path):
    """本機 Ollama 視覺模型標記可疑畫面(可選)。"""
    try:
        b64 = base64.b64encode(Path(img_path).read_bytes()).decode()
        body = json.dumps({"model":model,"stream":False,
            "prompt":"這是影片 QC 截圖。只回答:畫面是否有破圖、異常色偏、曝光問題或不自然異常?有就簡述,沒有就回「正常」。",
            "images":[b64]}).encode()
        req = urllib.request.Request("http://localhost:11434/api/generate", data=body,
                                     headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read()).get("response","").strip()
    except Exception as e:
        return f"(Ollama 未執行:{e})"

def loudness(path):
    """EBU R128 響度(ffmpeg ebur128):整合響度 LUFS、True Peak。"""
    try:
        p = subprocess.run([FFMPEG,"-i",str(path),"-af","ebur128=peak=true","-f","null","-"],
                           capture_output=True, text=True, timeout=3600)
        import re
        i = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
        pk = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", p.stderr)
        return (float(i[-1]) if i else None, float(pk[-1]) if pk else None)
    except Exception:
        return None, None

PROFILES = {
  "none": None,
  "broadcast": dict(name="電視台交付", lufs=(-24,-22), peak=-2.0, audio_sr=48000),
  "ott": dict(name="OTT 交付", lufs=(-27,-25), peak=-2.0, audio_sr=48000),
  "cinema": dict(name="影院母版", lufs=None, peak=-1.0, audio_sr=48000),
}

def run_one(a, inp, out):
    out = Path(out); (out/"shots").mkdir(parents=True, exist_ok=True)
    info, fps, stats = analyze(inp, a.sample_fps)
    vs = next(s for s in info["streams"] if s["codec_type"]=="video")
    aud = [s for s in info["streams"] if s["codec_type"]=="audio"]
    events, shots = detect(stats, fps)
    # 合法範圍:整支平均超界比例過高才報(避免高光誤判)
    ill = [x.get("illegal_ratio",0) for x in stats]
    if ill and sum(ill)/len(ill) > 0.05:
        events.append(("合法範圍超界", 0, "WARNING",
                       f"平均 {sum(ill)/len(ill):.0%} 像素超出 16-235(全範圍素材/刻意高光請人工確認)"))
    # 響度 + 交付 Profile
    prof = PROFILES.get(getattr(a, "profile", "none"))
    lufs = peak = None
    if aud:
        print("響度量測中（EBU R128）…", flush=True)
        lufs, peak = loudness(inp)
    if prof:
        if prof["lufs"] and lufs is not None and not (prof["lufs"][0] <= lufs <= prof["lufs"][1]):
            events.append((f"響度不符 {prof['name']}", 0, "WARNING",
                           f"整合響度 {lufs} LUFS,規格 {prof['lufs'][0]}~{prof['lufs'][1]} LUFS"))
        if peak is not None and peak > prof["peak"]:
            events.append((f"True Peak 超標 {prof['name']}", 0, "FAIL",
                           f"True Peak {peak} dBFS,上限 {prof['peak']} dBFS"))
        for s_ in aud:
            if int(s_.get("sample_rate",0)) != prof["audio_sr"]:
                events.append((f"音訊取樣率不符 {prof['name']}", 0, "WARNING",
                               f"{s_.get('sample_rate')}Hz,規格 {prof['audio_sr']}Hz"))
    if not a.skip_decode:
        print("完整解碼檢查中（檔案大會跑一陣子）…", flush=True)
    dec_rc, dec_err = (0,"") if a.skip_decode else decode_check(inp)
    rows=[]
    for i,(kind,t,level,desc) in enumerate(events):
        img = screenshot(inp, t, out/"shots"/f"event-{i:03d}.jpg")
        ai = ollama_check(a.ollama, img) if (a.ollama and img) else "—"
        img_html = f'<img src="shots/event-{i:03d}.jpg" width="320">' if img else ""
        rows.append(f"<tr><td>{level}</td><td>{kind}</td><td>{tc(t,fps)}<br>{t:.1f}s</td>"
                    f"<td>{html.escape(desc)}</td><td>{img_html}</td><td>{html.escape(ai)}</td></tr>")
    status = "FAIL" if (dec_rc!=0 or any(e[2]=="FAIL" for e in events)) else ("WARNING" if events else "PASS")
    meta = (f"Codec {vs.get('codec_name')} / {vs['width']}x{vs['height']} / {fps:.3f} fps / "
            f"長度 {float(info['format'].get('duration',0)):.1f}s / 音訊 "
            + (", ".join(f"{s.get('codec_name')} {s.get('channels')}ch {s.get('sample_rate')}Hz" for s in aud) or "無")
            + f" / 解碼檢查 {'OK' if dec_rc==0 else '錯誤: '+dec_err}"
            + (f" / 響度 {lufs} LUFS, True Peak {peak} dBFS" if lufs is not None else "")
            + f" / 色彩 {vs.get('color_space','?')}/{vs.get('color_transfer','?')}/{vs.get('color_primaries','?')} 範圍 {vs.get('color_range','?')}")
    shot_rows = "".join(f"<tr><td>{i+1}</td><td>{s.get('scene','-')}</td><td>{tc(s['start'],fps)}</td><td>{tc(s['end'],fps)}</td>"
                         f"<td>{s['luma']:.0f}</td><td>{[round(x) for x in s['rgb']]}</td></tr>"
                         for i,s in enumerate(shots))
    report = f"""<!doctype html><meta charset="utf-8"><title>QC Report</title>
<style>body{{font-family:sans-serif;background:#111;color:#eee;padding:24px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #444;padding:8px;vertical-align:top}}</style>
<h1>QC Report — {status}</h1><p>{html.escape(str(inp))}</p><p>{html.escape(meta)}</p>
<p>Shot 數:{len(shots)};異常事件:{len(events)}(以 Shot 為單位相對判斷,刻意風格請人工複查)</p>
<h2>異常事件</h2><table><tr><th>程度</th><th>類型</th><th>時間碼</th><th>說明</th><th>截圖</th><th>AI 判斷</th></tr>
{''.join(rows) or '<tr><td colspan=6>無異常</td></tr>'}</table>
<h2>Shot 清單(場景群=平均色彩接近,供比對同場景一致性)</h2><table><tr><th>#</th><th>場景群</th><th>開始</th><th>結束</th><th>平均亮度</th><th>平均 RGB</th></tr>{shot_rows}</table>"""
    (out/"report.html").write_text(report, encoding="utf-8")
    (out/"result.json").write_text(json.dumps(
        {"status":status,"meta":meta,"shots":shots,
         "events":[{"type":k,"time":t,"timecode":tc(t,fps),"level":l,"desc":d} for k,t,l,d in events]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{status}: {len(events)} events, {len(shots)} shots -> {out/'report.html'}", flush=True)
    return status

def watch(a):
    """V5-lite:監看 Resolve Deliver 輸出資料夾,檔案寫完(大小穩定)後自動跑 QC。"""
    folder = Path(a.input); seen = {}
    print(f"監看 {folder} …(Ctrl+C 停止;檔案大小穩定 {a.stable_seconds:.0f} 秒後自動 QC)", flush=True)
    while True:
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in (".mov",".mp4",".mxf",".mkv") or not f.is_file():
                continue
            size = f.stat().st_size
            prev = seen.get(f)
            if prev is None or prev[0] != size:
                seen[f] = (size, time.time(), prev[2] if prev else None)
            elif prev[2] != size and time.time()-prev[1] >= a.stable_seconds:
                print(f"偵測到新母版:{f.name}", flush=True)
                try:
                    run_one(a, str(f), Path(a.out)/f"{f.stem}-qc")
                except Exception as e:
                    print(f"QC 失敗 {f.name}: {e}", flush=True)
                seen[f] = (size, prev[1], size)
        time.sleep(a.watch_interval)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="影片檔;加 --watch 時為要監看的輸出資料夾")
    ap.add_argument("--out", default="qc-report")
    ap.add_argument("--sample-fps", type=float, default=2)
    ap.add_argument("--ollama", default=None, help="本機 Ollama 視覺模型名,如 llava")
    ap.add_argument("--skip-decode", action="store_true")
    ap.add_argument("--profile", choices=list(PROFILES), default="none",
                    help="交付規格檢查:broadcast 電視台 / ott / cinema 影院")
    ap.add_argument("--watch", action="store_true", help="監看資料夾,新母版寫完自動 QC(V5-lite)")
    ap.add_argument("--stable-seconds", type=float, default=10)
    ap.add_argument("--watch-interval", type=float, default=5)
    a = ap.parse_args()
    preflight()
    if not Path(a.input).exists():
        print(f"找不到檔案：{a.input}\n確認路徑和副檔名（.mov）有沒有打對。", flush=True)
        sys.exit(2)
    if a.watch:
        watch(a)
    else:
        run_one(a, a.input, a.out)

if __name__ == "__main__":
    main()
