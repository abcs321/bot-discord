import time, subprocess, yt_dlp
from music import YDL_OPTIONS, _pick_stream, FFMPEG_EXE

opts = {**YDL_OPTIONS, "quiet": False, "no_warnings": False, "verbose": False}
url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

t = time.time()
with yt_dlp.YoutubeDL(opts) as y:
    info = y.extract_info(url, download=False)
print(f"\n== yt-dlp xong sau {time.time()-t:.1f}s ==")

u, h = _pick_stream(info)
print("format:", info.get("format_id"), info.get("acodec"), info.get("protocol"))

hdr = "".join(f"{k}: {v}\r\n" for k, v in h.items() if k.lower() != "host")
r = subprocess.run(
    [FFMPEG_EXE, "-headers", hdr, "-i", u, "-t", "5", "-vn", "-f", "null", "-"],
    capture_output=True, text=True, timeout=60,
)
print("ffmpeg returncode:", r.returncode)
print(r.stderr[-1500:])