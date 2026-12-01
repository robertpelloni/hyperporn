import subprocess
from pathlib import Path

SM = Path(r"C:\Users\hyper\Videos\SM_series")
OUT = SM / "framecheck" / "s3b"
OUT.mkdir(parents=True, exist_ok=True)

src = SM / "Music Video - EH_studio - SM_series Iii (1).mp4"
for t in [14, 16, 17, 18, 19, 20]:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(src),
         "-frames:v", "1", str(OUT / f"s3_t{t:03d}.png")],
        capture_output=True,
    )
print("s3 fine frames done")

# spot-check other sources at their current trim point (should be content, not title)
checks = {
    "Music Video - EH_studio - SM_series Ii (1).mp4": [0, 2, 4, 6],
    "EH_studio   SM_series 6 (1).mp4": [0, 8, 12, 15, 18],
    "IntenseObsessions - EH_studio SM_series 1- HD upscale and clean sound.mp4": [0, 2, 3, 5],
    "SM_series IV by EH_studio (1).mp4": [0, 2, 4, 6],
    "PMVArchive - SSMK5 - part I.mp4": [0, 1, 2, 4],
}
OUT2 = SM / "framecheck" / "spot"
OUT2.mkdir(parents=True, exist_ok=True)
for name, times in checks.items():
    src = SM / name
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)[:30]
    for t in times:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", str(src),
             "-frames:v", "1", str(OUT2 / f"{safe}_t{t:03d}.png")],
            capture_output=True,
        )
    print(f"spot {safe}")
print("ALL DONE")
