"""
Case 08: Automated Demo Video Generator (with Motion Graphics, Burned-in SRT Captions, and Disclaimer).
Generates 08-workspace-auditor/case08_auto_demo.mp4 via PIL + NumPy + FFmpeg.
"""
import math
import subprocess
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
OUT_MP4 = BASE_DIR / "case08_auto_demo.mp4"
AUDIO_WAV = BASE_DIR / "demo_audio.wav"
SRT_PATH = BASE_DIR / "case08_auto_demo.srt"

W, H = 1280, 720
FPS = 30
DURATION = 16.0
TOTAL_FRAMES = int(FPS * DURATION)
FONT_BOLD = r"C:\Windows\Fonts\msjhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msjh.ttc"


def get_font(sz, bold=True):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, sz)
    except OSError:
        return ImageFont.load_default()


def make_srt():
    SRT_PATH.write_text(
        "1\n00:00:00,200 --> 00:00:05,200\n自動掃描 120+ 專案資料夾與多媒體檔案結構\n\n"
        "2\n00:00:05,400 --> 00:00:10,500\n自動比對各平台貼文，將真實 URL 回填至排程行事曆\n\n"
        "3\n00:00:10,700 --> 00:00:15,800\n自動合成示範影片、動態字幕與免責聲明\n",
        encoding="utf-8",
    )


def synth_audio(path: Path):
    sr = 44100
    n = int(DURATION * sr)
    sig = np.zeros(n, dtype=np.float32)
    notes = [329.63, 392.0, 440.0, 523.25]
    for k in range(16):
        i0 = int(k * 1.0 * sr)
        dur = min(int(0.45 * sr), n - i0)
        lt = np.linspace(0, dur / sr, dur, dtype=np.float32)
        env = np.exp(-lt * 6.0)
        sig[i0:i0 + dur] += np.sin(2 * math.pi * notes[k % len(notes)] * lt) * env * 0.14
    pcm = (np.clip(sig, -0.9, 0.9) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())


def render_frame(idx: int) -> Image.Image:
    t = idx / FPS
    img = Image.new("RGB", (W, H), (10, 15, 28))
    draw = ImageDraw.Draw(img)
    f_h = get_font(40, True)
    f_m = get_font(24, True)
    f_s = get_font(17, False)

    # Top progress bar
    draw.rectangle((0, 0, int(W * (t / DURATION)), 6), fill=(16, 185, 129))

    if t < 5.3:
        sub = "步驟 1：掃描 120 個專案資料夾，偵測缺 README / 暫存檔 / 命名異常"
        draw.text((80, 90), "WORKSPACE AUDITOR · 自動專案體檢", font=f_h, fill=(248, 250, 252))
        prog = min(1.0, t / 4.2)
        scanned = int(120 * prog)
        draw.rounded_rectangle((80, 190, 1200, 480), radius=16, fill=(15, 23, 42), outline=(56, 189, 248), width=3)
        draw.text((130, 250), f"已掃描資料夾：{scanned} / 120", font=f_m, fill=(125, 211, 252))
        draw.text((130, 310), f"多媒體檔案索引：{scanned * 5} 個 (PNG / WAV / MP4 / PY)", font=f_m, fill=(226, 232, 240))
        draw.rounded_rectangle((130, 380, 1140, 412), radius=10, fill=(30, 41, 59))
        if prog > 0.02:
            draw.rounded_rectangle((130, 380, 130 + int(1010 * prog), 412), radius=10, fill=(56, 189, 248))
    elif t < 10.6:
        sub = "步驟 2：比對社群平台貼文，將真實 URL 自動回填至內容行事曆"
        draw.text((80, 90), "CONTENT CALENDAR · 貼文連結回填", font=f_h, fill=(248, 250, 252))
        rows = [
            ("AG-01 九份空拍", "YouTube", "https://youtube.com/watch?v=demo_01"),
            ("AG-02 紙藝五季", "X", "https://x.com/demo/status/9000002"),
            ("AG-07 自架電子報", "LinkedIn", "https://linkedin.com/posts/demo_ag07"),
            ("AG-08 專案體檢", "YouTube", "https://youtube.com/watch?v=demo_08"),
        ]
        lt = t - 5.3
        for r_i, (name, plat, url) in enumerate(rows):
            y = 195 + r_i * 75
            filled = lt > r_i * 0.9 + 0.5
            draw.rounded_rectangle((80, y, 1200, y + 60), radius=10, fill=(15, 23, 42), outline=(16, 185, 129) if filled else (71, 85, 105), width=2)
            draw.text((110, y + 30), f"{name}  [{plat}]", font=f_m, fill=(241, 245, 249), anchor="lm")
            draw.text((1170, y + 30), url if filled else "比對中…", font=f_s, fill=(110, 231, 183) if filled else (148, 163, 184), anchor="rm")
    else:
        sub = "步驟 3：自動生成簡報動畫、燒錄雙語字幕並附上免責聲明"
        draw.text((80, 90), "AUTO DEMO GENERATOR · 產片完成", font=f_h, fill=(110, 231, 183))
        draw.rounded_rectangle((80, 200, 1200, 470), radius=16, fill=(15, 23, 42), outline=(16, 185, 129), width=3)
        draw.text((W // 2, 290), "120 個資料夾已審核 ・ 4 筆行事曆連結已回填", font=f_m, fill=(248, 250, 252), anchor="mm")
        draw.text((W // 2, 355), "Case 08 自動化工作流驗證通過", font=f_m, fill=(110, 231, 183), anchor="mm")

    # Burned-in caption pill + disclaimer bar
    draw.rounded_rectangle((140, 565, W - 140, 622), radius=14, fill=(2, 6, 23))
    draw.text((W // 2, 593), sub, font=f_m, fill=(254, 240, 138), anchor="mm")
    draw.text((W // 2, 675), "免責聲明：本示範影片由本地自動化腳本依模擬資料與實際工作區掃描結果自動產製，僅供流程展示用途。", font=f_s, fill=(148, 163, 184), anchor="mm")
    return img


def render_demo():
    make_srt()
    synth_audio(AUDIO_WAV)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(AUDIO_WAV),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    log_path = BASE_DIR / "ffmpeg_demo.log"
    with open(log_path, "w", encoding="utf-8") as logf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=logf)
        for i in range(TOTAL_FRAMES):
            proc.stdin.write(render_frame(i).tobytes())
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        err = log_path.read_text(encoding="utf-8", errors="replace")
        raise RuntimeError(f"FFmpeg Case 08 failed: {err}")
    log_path.unlink(missing_ok=True)
    print(f"Created {OUT_MP4}")


if __name__ == "__main__":
    render_demo()
