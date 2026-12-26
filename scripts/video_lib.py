"""Narrated video: speech, timing and encoding. Used by the video script; holds no text and no figures.

screenshot() the dashboard as a picture
speak()   one sound file per scene and voice, made on this computer by narrate.py (cached in data/interim/voice)
encode()  still pages + timeline + speech -> MP4 (1080 x 1350, 25 frames a second)
srt()     the same words as a subtitle file

KOKORO_HOME = folder that holds .venv (Python with kokoro-onnx) and model/ (kokoro-v1.0.onnx, voices-v1.0.bin).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
import wave

import imageio_ffmpeg
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
VOICE = ROOT / "data" / "interim" / "voice"
W, H, FPS, RATE = 1080, 1350, 25, 24000
SCENE, STEP = 0.5, 0.4                                   # length of a change of scene, and of a step within a scene, seconds
BAND, HEADING = 84, 250                                   # px from the top: end of the blue band, end of the heading
LEAD, TAIL = 0.45, 0.55                                   # silence before and after the words of a scene, seconds


def screenshot(page: pathlib.Path, browsers: list[str], size: tuple[int, int]) -> str:
    """The dashboard on its third date (autoplay has moved on twice after 4.5 s), as a data: address."""
    exe = next(b for b in browsers if pathlib.Path(b).exists())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        still, png = pathlib.Path(tmp) / "page.html", pathlib.Path(tmp) / "shot.png"
        still.write_text(page.read_text(encoding="utf-8").replace("</head>", "<style>.layer, .layer.on { transition: none !important; }</style></head>", 1), encoding="utf-8")
        as_root = ["--no-sandbox"] if getattr(os, "geteuid", lambda: 1)() == 0 else []
        subprocess.run([exe, *as_root, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1.6", f"--window-size={size[0]},{size[1]}",
                        "--virtual-time-budget=4500", f"--user-data-dir={tmp}/profile", f"--screenshot={png}", still.as_uri()], check=True, capture_output=True, timeout=120)
        return "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()


def speak(texts: list[str], voice: str, say: dict[str, str]) -> list[np.ndarray]:
    home = os.environ.get("KOKORO_HOME")
    VOICE.mkdir(parents=True, exist_ok=True)
    wavs = [VOICE / f"{voice}_{hashlib.sha256(json.dumps([t, say], sort_keys=True).encode()).hexdigest()[:16]}.wav" for t in texts]
    todo = [{"text": t, "voice": voice, "wav": str(w)} for t, w in zip(texts, wavs) if not w.exists()]
    if todo:
        if not home:
            raise SystemExit("Set KOKORO_HOME to the folder with the speech model (see README).")
        py = next(p for p in (pathlib.Path(home) / ".venv" / "Scripts" / "python.exe", pathlib.Path(home) / ".venv" / "bin" / "python") if p.exists())
        job = VOICE / f"job_{voice}.json"
        job.write_text(json.dumps({"model": str(pathlib.Path(home) / "model"), "say": say, "lines": todo}, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(py), "-B", str(ROOT / "scripts" / "narrate.py"), str(job)], check=True, env={**os.environ, "PYTHONUTF8": "1"})
    out = []
    for w in wavs:
        with wave.open(str(w)) as f:
            assert f.getframerate() == RATE
            out.append(np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768)
    return out


def scene_seconds(speech: list[np.ndarray], least: list[float]) -> list[float]:
    """Each scene lasts as long as its words need, rounded up to whole frames."""
    return [float(np.ceil(max(len(s) / RATE + LEAD + TAIL, b) * FPS) / FPS) for s, b in zip(speech, least)]


def encode(path: pathlib.Path, pages: list[np.ndarray], timeline: list[tuple[int, float, float]], speech: list[np.ndarray], seconds: list[float]) -> None:
    """timeline = (page, seconds shown, length of the change from the page before: 0, STEP or SCENE; it is part of the time shown).

    Two headings are never seen on top of each other: a change of scene goes through white, a step switches the heading at once."""
    track = np.zeros(round(sum(seconds) * RATE), np.float32)
    for i, s in enumerate(speech):
        a = round((sum(seconds[:i]) + LEAD) * RATE)
        track[a:a + len(s)] += s
    wav = VOICE / f"{path.stem}.wav"
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    enc = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-i", str(wav), "-map", "0:v", "-map", "1:a", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000",
                            "-ac", "2", "-c:a", "aac", "-b:a", "128k", "-map_metadata", "-1", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
    frames, last, due = 0, None, 0.0
    for page, shown, fade in timeline:
        due += shown
        count, steps = round(due * FPS) - frames, round(fade * FPS)
        still = pages[page].tobytes()
        for i in range(count):
            if last is not None and i < steps:
                a = (i + 1) / (steps + 1)
                now = pages[last] if a < 0.5 else pages[page]
                if fade == SCENE:
                    mix = 255 - (255 - now.astype(np.float32)) * abs(2 * a - 1)
                    mix[:BAND] = now[:BAND]
                else:
                    mix = pages[last] * (1 - a) + pages[page] * a
                    mix[BAND:HEADING] = now[BAND:HEADING]
                enc.stdin.write(mix.round().astype(np.uint8).tobytes())
            else:
                enc.stdin.write(still)
        frames, last = frames + count, page
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed")
    assert frames == round(sum(seconds) * FPS), f"{frames} frames for {sum(seconds):.2f} s"


def srt(path: pathlib.Path, texts: list[str], speech: list[np.ndarray], seconds: list[float]) -> None:
    """One cue per sentence; within a scene the time is shared out by the number of letters."""
    stamp = lambda t: f"{int(t // 3600):02}:{int(t // 60 % 60):02}:{int(t % 60):02},{int(round(t % 1 * 1000)) % 1000:03}"  # noqa: E731
    cues, start = [], 0.0
    for text, sound, sec in zip(texts, speech, seconds):
        parts, t = re.split(r"(?<=[.?!])\s+", text), start + LEAD
        for p in parts:
            d = len(sound) / RATE * len(p) / sum(map(len, parts))
            cues.append(f"{len(cues) + 1}\n{stamp(t)} --> {stamp(t + d)}\n{p}\n")
            t += d
        start += sec
    path.write_text("\n".join(cues), encoding="utf-8", newline="\n")
