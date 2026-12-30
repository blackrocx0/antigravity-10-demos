"""
Case 08: Generate a realistic 120-project multimodal archive benchmark
so the user can audit both their real workspace AND a 120-folder archive.
"""
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "sample_archive"


def generate_sample_120():
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2026)

    for i in range(1, 121):
        messy_type = i % 9
        if messy_type == 0:
            folder_name = f"proj_{i:03d} 未命名 副本"
        elif messy_type == 5:
            folder_name = f"proj_{i:03d} final copy"
        else:
            folder_name = f"proj_{i:03d}_video_campaign"

        pdir = SAMPLE_DIR / folder_name
        pdir.mkdir(exist_ok=True)
        (pdir / "assets").mkdir(exist_ok=True)
        (pdir / "renders").mkdir(exist_ok=True)

        # README presence (~72% clean, ~28% missing)
        if i % 4 != 0:
            (pdir / "README.md").write_text(f"# Project {i:03d}\nCampaign deliverable summary.\n", encoding="utf-8")

        # Multimodal files
        (pdir / "assets" / f"hero_{i:03d}.png").write_bytes(b"PNG_STUB_" + bytes(rng.randint(40, 200)))
        (pdir / "assets" / f"narration_{i:03d}.wav").write_bytes(b"WAV_STUB_" + bytes(rng.randint(40, 200)))
        (pdir / "renders" / f"cut_{i:03d}.mp4").write_bytes(b"MP4_STUB_" + bytes(rng.randint(40, 200)))
        (pdir / "script.py").write_text(f"print('render {i:03d}')\n", encoding="utf-8")

        if i % 7 == 0:
            (pdir / "draft_final_v2_final.tmp").write_text("temp", encoding="utf-8")
        if i % 11 == 0:
            (pdir / "empty_exports").mkdir(exist_ok=True)
        if i % 13 == 0:
            # duplicate filename in two subfolders
            (pdir / "renders" / f"hero_{i:03d}.png").write_bytes(b"DUP")

    print(f"Generated 120 sample multimodal project folders under {SAMPLE_DIR}")


if __name__ == "__main__":
    generate_sample_120()
