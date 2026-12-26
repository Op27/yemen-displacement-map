"""Speak the video narration with Kokoro, an open text-to-speech model that runs on this computer. Nothing is sent out.

Called by the video script, with the Python that has kokoro-onnx (see KOKORO_HOME in the README):
    <kokoro python> scripts/narrate.py <job.json>
job.json: {"model": folder with kokoro-v1.0.onnx and voices-v1.0.bin, "say": {"<word>": "<phonemes>"},
           "lines": [{"text": ..., "voice": "af_heart", "wav": <output file>}, ...]}
`say` corrects names that the pronunciation rules get wrong; a listed word that cannot be corrected stops the run.
"""
import json
import pathlib
import re
import sys
import wave

import numpy as np
from kokoro_onnx import Kokoro

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    job = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    model = pathlib.Path(job["model"])
    k = Kokoro(str(model / "kokoro-v1.0.onnx"), str(model / "voices-v1.0.bin"))
    plain = lambda s: re.sub("[ˈˌ]", "", s)  # noqa: E731
    for x in job["lines"]:
        ph = k.tokenizer.phonemize(x["text"], "en-us")
        for word, right in job.get("say", {}).items():
            if word in x["text"]:
                loose = "[ˈˌ]?".join(map(re.escape, plain(k.tokenizer.phonemize(word, "en-us"))))
                ph, hits = re.subn("[ˈˌ]?" + loose, right, ph)
                assert hits, f"cannot correct '{word}' in: {ph}"
        audio, rate = k.create(ph, voice=x["voice"], speed=1.0, lang="en-us", is_phonemes=True)
        with wave.open(x["wav"], "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes((np.clip(np.asarray(audio).reshape(-1), -1, 1) * 32767).astype("<i2").tobytes())
        print(f"{len(np.asarray(audio).reshape(-1)) / rate:5.2f} s  {x['voice']}  {x['text']}\n         {ph}")
