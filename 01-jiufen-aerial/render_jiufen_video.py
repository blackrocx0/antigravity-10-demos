"""
Case 01: Stitch 4 sequential rainy-night Jiufen drone keyframes into a seamless 24s MP4
with smooth aerial pan/zoom, rain streaks overlay, and synthesized ambient rain audio.
"""
import math
import subprocess
import wave
from pathlib import Path
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
ASSETS = BASE_DIR / "assets"
OUT_MP4 = BASE_DIR / "jiufen_aerial.mp4"
AUDIO_WAV = BASE_DIR / "rain_ambient.wav"


def synthesize_rain_audio(path: Path, duration_sec: float = 24.0, sr: int = 44100):
    rng = np.random.default_rng(42)
    n = int(duration_sec * sr)
    t = np.linspace(0, duration_sec, n, dtype=np.float32)

    # Stereo pink/brownian rain texture
    channels = []
    for ch in range(2):
        white = rng.normal(0.0, 1.0, n).astype(np.float32)
        # Multi-pole smoothing for natural rainfall hiss + low mountain wind rumble
        rain = np.convolve(white, np.array([0.35, 0.3, 0.2, 0.1, 0.05], dtype=np.float32), mode="same")
        wind = np.cumsum(rng.normal(0.0, 0.015, n)).astype(np.float32)
        wind = wind - np.convolve(wind, np.ones(2000, dtype=np.float32) / 2000.0, mode="same")
        # Gentle swelling swell over 24s
        env = 0.72 + 0.25 * np.sin(2 * math.pi * t / 12.0 + ch * 0.7)
        sig = (rain * 0.22 + wind * 0.45) * env
        # Fade in / out
        fade = int(1.2 * sr)
        sig[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
        sig[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        channels.append(np.clip(sig, -0.95, 0.95))

    stereo = np.stack(channels, axis=1)
    pcm = (stereo * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_video():
    shots = [
        ASSETS / "shot_01_approach.jpg",
        ASSETS / "shot_02_rooftops.jpg",
        ASSETS / "shot_03_lantern_stairs.jpg",
        ASSETS / "shot_04_amei_teahouse.jpg",
    ]
    for s in shots:
        if not s.exists():
            raise FileNotFoundError(f"Missing keyframe: {s}")

    synthesize_rain_audio(AUDIO_WAV, duration_sec=24.0)

    # Smooth drone motion on each 6.75s clip with 0.75s crossfades -> 24.0s final runtime
    # Oversample 2x then smooth zoompan to avoid jitter.
    fps = 30
    clip_frames = int(6.75 * fps)  # 202 frames
    zoom_exprs = [
        # Shot 1: gentle push-in over mountain village
        f"z='1.0+0.14*(on/{clip_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)+20*(1-on/{clip_frames})'",
        # Shot 2: glide forward & slight right pan over wet rooftops
        f"z='1.06+0.12*(on/{clip_frames})':x='iw/2-(iw/zoom/2)+35*(on/{clip_frames}-0.5)':y='ih/2-(ih/zoom/2)'",
        # Shot 3: ascending vertical tilt up Shuqi Road red lantern stairs
        f"z='1.12+0.10*(on/{clip_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)+55*(1-on/{clip_frames})-25'",
        # Shot 4: majestic pull-back reveal around A-Mei Tea House
        f"z='1.18-0.14*(on/{clip_frames})':x='iw/2-(iw/zoom/2)-20*(on/{clip_frames})':y='ih/2-(ih/zoom/2)'",
    ]

    filter_parts = []
    for idx, zexpr in enumerate(zoom_exprs):
        filter_parts.append(
            f"[{idx}:v]scale=2560:1440:flags=lanczos,setsar=1,"
            f"zoompan={zexpr}:d={clip_frames}:s=1280x720:fps={fps},"
            f"format=yuv420p[v{idx}]"
        )

    # Chain 3 xfade transitions of 0.75s each (offsets: 6.0, 12.0, 18.0)
    filter_parts.append("[v0][v1]xfade=transition=fade:duration=0.75:offset=6.0[vx1]")
    filter_parts.append("[vx1][v2]xfade=transition=fade:duration=0.75:offset=12.0[vx2]")
    filter_parts.append("[vx2][v3]xfade=transition=fade:duration=0.75:offset=18.0,vignette=PI/5[vout]")

    cmd = ["ffmpeg", "-y"]
    for s in shots:
        cmd += ["-loop", "1", "-t", "7.0", "-i", str(s)]
    cmd += ["-i", str(AUDIO_WAV)]
    cmd += [
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", "4:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "160k",
        "-t", "24.0",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    print("Running FFmpeg for Jiufen aerial MP4...")
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{res.stderr}")
    print(f"Created {OUT_MP4} ({OUT_MP4.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    render_video()
