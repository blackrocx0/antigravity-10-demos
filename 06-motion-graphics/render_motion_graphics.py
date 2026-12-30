"""
Case 06: Programmatic Motion Graphics Explainer Video ("少一點字，多一點圖")
Renders a 24-second 1280x720 30fps MP4 with PIL + NumPy + FFmpeg + synthesized electronic groove.
"""
import math
import subprocess
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
OUT_MP4 = BASE_DIR / "motion_graphics_antigravity.mp4"
AUDIO_WAV = BASE_DIR / "mg_audio.wav"

W, H = 1280, 720
FPS = 30
DURATION = 24.0
TOTAL_FRAMES = int(FPS * DURATION)

FONT_BOLD = r"C:\Windows\Fonts\msjhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msjh.ttc"


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def get_font(size: int, bold: bool = True):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)
    except OSError:
        return ImageFont.load_default()


def draw_grid_bg(draw: ImageDraw.ImageDraw, t: float, accent=(56, 189, 248)):
    # Subtle kinetic dot grid
    step = 48
    offset = (t * 14) % step
    for x in range(0, W + step, step):
        for y in range(0, H + step, step):
            px = int(x - offset)
            py = int(y)
            draw.ellipse((px - 1, py - 1, px + 1, py + 1), fill=(30, 41, 59))
    # Soft top accent glow bar
    draw.rectangle((0, 0, W, 5), fill=accent)


def synthesize_audio(path: Path):
    sr = 44100
    n = int(DURATION * sr)
    t = np.linspace(0, DURATION, n, dtype=np.float32)
    sig = np.zeros(n, dtype=np.float32)

    # Clean pentatonic ambient pluck every 0.5s + scene transition swells at 4, 9, 15, 20s
    freqs = [261.63, 329.63, 392.00, 440.00, 523.25, 392.00, 329.63, 293.66]
    step_s = 0.5
    for idx in range(int(DURATION / step_s)):
        start_s = idx * step_s
        i0 = int(start_s * sr)
        dur = min(int(0.45 * sr), n - i0)
        if dur <= 0:
            continue
        lt = np.linspace(0, dur / sr, dur, dtype=np.float32)
        f = freqs[idx % len(freqs)]
        env = np.exp(-lt * 6.5) * (1.0 - np.exp(-lt * 120.0))
        tone = (np.sin(2 * math.pi * f * lt) + 0.35 * np.sin(2 * math.pi * f * 2 * lt)) * env * 0.16
        sig[i0:i0 + dur] += tone

    # Scene whooshes
    rng = np.random.default_rng(7)
    for mark in [4.0, 9.0, 15.0, 20.0]:
        i0 = int(max(0, mark - 0.25) * sr)
        dur = min(int(0.5 * sr), n - i0)
        lt = np.linspace(-1.0, 1.0, dur, dtype=np.float32)
        whoosh_env = np.exp(-(lt ** 2) * 5.0) * 0.12
        noise = np.convolve(rng.normal(0, 1, dur).astype(np.float32), np.ones(12, dtype=np.float32) / 12.0, mode="same")
        sig[i0:i0 + dur] += noise * whoosh_env

    sig = np.clip(sig, -0.9, 0.9)
    pcm = (sig * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_frame(frame_idx: int) -> Image.Image:
    t = frame_idx / FPS
    img = Image.new("RGB", (W, H), (8, 13, 25))
    draw = ImageDraw.Draw(img)

    f_title = get_font(54, bold=True)
    f_sub = get_font(26, bold=False)
    f_label = get_font(22, bold=True)
    f_small = get_font(18, bold=False)

    if t < 4.0:
        # Scene 1: Kinetic Hero — minimal text + orbital graphic
        draw_grid_bg(draw, t, (56, 189, 248))
        p = ease_out_cubic(t / 1.1)
        cx, cy = W // 2, H // 2 - 20
        for r_idx, rad in enumerate([160, 225, 290]):
            r_cur = int(rad * p)
            ang = t * (0.9 if r_idx % 2 == 0 else -0.6) + r_idx
            draw.ellipse((cx - r_cur, cy - r_cur, cx + r_cur, cy + r_cur), outline=(30 + r_idx * 15, 70 + r_idx * 25, 130), width=3)
            ox = cx + int(math.cos(ang) * r_cur)
            oy = cy + int(math.sin(ang) * r_cur)
            draw.ellipse((ox - 9, oy - 9, ox + 9, oy + 9), fill=(56, 189, 248))

        draw.text((cx, cy - 26), "ANTIGRAVITY", font=f_title, fill=(248, 250, 252), anchor="mm")
        p2 = ease_out_cubic((t - 0.5) / 0.9)
        if p2 > 0.05:
            draw.text((cx, cy + 38), "少寫字・多用圖看懂 AI 怎麼幹活", font=f_sub, fill=(125, 211, 252), anchor="mm")

    elif t < 9.0:
        # Scene 2: Swarm Parallel Graph (1 Prompt -> 4 Agents)
        draw_grid_bg(draw, t, (168, 85, 247))
        lt = t - 4.0
        draw.text((70, 56), "01 · SWARM 平行分工", font=f_label, fill=(216, 180, 254))
        draw.text((70, 92), "從「一個 AI 慢慢做」變成「一隊同時審」", font=f_sub, fill=(241, 245, 249))

        src = (240, 410)
        targets = [
            (720, 230, "3D 建模", (56, 189, 248)),
            (720, 350, "後端 API", (16, 185, 129)),
            (720, 470, "安全審查", (245, 158, 11)),
            (720, 590, "自動測試", (244, 114, 182)),
        ]
        line_p = ease_out_cubic(lt / 1.4)
        for idx, (tx, ty, name, col) in enumerate(targets):
            ex = int(src[0] + (tx - src[0]) * line_p)
            ey = int(src[1] + (ty - src[1]) * line_p)
            draw.line((src[0], src[1], ex, ey), fill=col, width=5)
            # Moving data pulse
            pulse = ((lt * 1.4 + idx * 0.22) % 1.0)
            px = int(src[0] + (tx - src[0]) * pulse)
            py = int(src[1] + (ty - src[1]) * pulse)
            draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(255, 255, 255))

            if line_p > 0.65:
                box_p = ease_out_cubic((lt - 0.9 - idx * 0.15) / 0.6)
                bw = int(260 * box_p)
                draw.rounded_rectangle((tx, ty - 34, tx + max(20, bw), ty + 34), radius=14, fill=(15, 23, 42), outline=col, width=3)
                if box_p > 0.7:
                    draw.text((tx + 24, ty), name, font=f_label, fill=(248, 250, 252), anchor="lm")
                    # Progress bar inside node
                    prog = min(1.0, max(0.0, (lt - 1.5 - idx * 0.2) / 2.2))
                    draw.rounded_rectangle((tx + 145, ty - 8, tx + 240, ty + 8), radius=6, fill=(30, 41, 59))
                    if prog > 0.05:
                        draw.rounded_rectangle((tx + 145, ty - 8, tx + 145 + int(95 * prog), ty + 8), radius=6, fill=col)

        # Central prompt node
        draw.ellipse((src[0] - 58, src[1] - 58, src[0] + 58, src[1] + 58), fill=(88, 28, 135), outline=(216, 180, 254), width=4)
        draw.text(src, "指令", font=f_label, fill=(255, 255, 255), anchor="mm")

    elif t < 15.0:
        # Scene 3: Visual Bar Chart — Self-Hosted Newsletter Cost ($0.43 vs $29)
        draw_grid_bg(draw, t, (16, 185, 129))
        lt = t - 9.0
        draw.text((70, 56), "02 · 實測數據圖表（少字多圖）", font=f_label, fill=(110, 231, 183))
        draw.text((70, 92), "100 位訂閱者每月花費對比", font=f_sub, fill=(241, 245, 249))

        p = ease_out_cubic(lt / 1.5)
        bars = [
            ("傳統電子報 SaaS", 29.0, 340, (239, 68, 68)),
            ("付費行銷平台", 15.0, 185, (245, 158, 11)),
            ("自架 + AWS SES", 0.43, 24, (16, 185, 129)),
        ]
        base_y = 605
        for idx, (label, cost, max_h, col) in enumerate(bars):
            x = 240 + idx * 320
            cur_h = int(max_h * p)
            draw.rounded_rectangle((x - 75, base_y - cur_h, x + 75, base_y), radius=12, fill=col)
            draw.text((x, base_y + 30), label, font=f_label, fill=(203, 213, 225), anchor="mm")
            val_shown = cost * p
            draw.text((x, base_y - cur_h - 32), f"${val_shown:.2f} / 月", font=f_label, fill=(248, 250, 252), anchor="mm")

        draw.line((110, base_y, 1170, base_y), fill=(71, 85, 105), width=3)

    elif t < 20.0:
        # Scene 4: 3-Tier Pyramid (Fun -> Deliverable -> Workhorse)
        draw_grid_bg(draw, t, (56, 189, 248))
        lt = t - 15.0
        draw.text((70, 56), "03 · 三層能力金字塔", font=f_label, fill=(125, 211, 252))
        tiers = [
            (220, 490, 520, "第一層・好玩的（3D 空拍 / 摺紙 / 機械錶 / 小學）", (56, 189, 248), 0.1),
            (320, 380, 400, "第二層・完整成品（在家 GTA / 動態圖形）", (168, 85, 247), 0.7),
            (420, 270, 300, "第三層・替你幹活（電子報 / 體檢 / 審查 / 測試）", (16, 185, 129), 1.3),
        ]
        for x_off, y_pos, half_w, txt, col, delay in tiers:
            p = ease_out_cubic((lt - delay) / 0.8)
            if p <= 0.02:
                continue
            cx = W // 2
            hw = int(half_w * p)
            draw.rounded_rectangle((cx - hw, y_pos, cx + hw, y_pos + 84), radius=16, fill=(15, 23, 42), outline=col, width=4)
            if p > 0.7:
                draw.text((cx, y_pos + 42), txt, font=f_label, fill=(248, 250, 252), anchor="mm")

    else:
        # Scene 5: 3 Golden Rules Icon Cards
        draw_grid_bg(draw, t, (245, 158, 11))
        lt = t - 20.0
        draw.text((W // 2, 96), "交活給 AI 前的三句話", font=f_title, fill=(248, 250, 252), anchor="mm")
        cards = [
            ("1. 先看報告", "不直接硬改", (56, 189, 248), 0.0),
            ("2. 好壞全報", "禁止只報喜", (245, 158, 11), 0.4),
            ("3. 先算額度", "估量再動工", (16, 185, 129), 0.8),
        ]
        for idx, (head, sub, col, delay) in enumerate(cards):
            p = ease_out_cubic((lt - delay) / 0.7)
            cx = 250 + idx * 390
            cy = 395 + int((1 - p) * 60)
            if p < 0.05:
                continue
            draw.rounded_rectangle((cx - 155, cy - 140, cx + 155, cy + 140), radius=22, fill=(15, 23, 42), outline=col, width=4)
            draw.ellipse((cx - 42, cy - 95, cx + 42, cy - 11), fill=col)
            draw.text((cx, cy - 53), str(idx + 1), font=f_title, fill=(8, 13, 25), anchor="mm")
            draw.text((cx, cy + 28), head, font=f_label, fill=(248, 250, 252), anchor="mm")
            draw.text((cx, cy + 72), sub, font=f_small, fill=(148, 163, 184), anchor="mm")

    return img


def render_video():
    synthesize_audio(AUDIO_WAV)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(AUDIO_WAV),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "160k",
        "-shortest",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    log_path = BASE_DIR / "ffmpeg_mg.log"
    with open(log_path, "w", encoding="utf-8") as logf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=logf)
        for idx in range(TOTAL_FRAMES):
            frame = render_frame(idx)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        err = log_path.read_text(encoding="utf-8", errors="replace")
        raise RuntimeError(f"FFmpeg MG failed ({rc}):\n{err}")
    log_path.unlink(missing_ok=True)
    print(f"Created {OUT_MP4} ({OUT_MP4.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    render_video()
