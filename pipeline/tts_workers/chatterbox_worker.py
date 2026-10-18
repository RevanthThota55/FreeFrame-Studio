"""Runs inside envs/tts. English + Hindi voice cloning with Chatterbox Multilingual (MIT).

Input: a JSON job file {"ref": "...wav", "items": [{"text", "lang", "out"}], "exaggeration", "cfg_weight"}
"""
import json
import re
import sys

import numpy as np
import soundfile as sf
import torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS


def sentences(text, max_chars=220):
    parts = re.split(r"(?<=[.!?।])\s+", text.strip())
    out, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) > max_chars:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        out.append(cur)
    return out


def main(job_path):
    job = json.load(open(job_path, encoding="utf-8"))
    model = ChatterboxMultilingualTTS.from_pretrained(device="cuda")
    for it in job["items"]:
        pieces = []
        for s in sentences(it["text"]):
            wav = model.generate(s, language_id=it["lang"], audio_prompt_path=job.get("ref"),
                                 exaggeration=job.get("exaggeration", 0.5), cfg_weight=job.get("cfg_weight", 0.5),
                                 temperature=job.get("temperature", 0.8))
            pieces.append(wav.squeeze(0).cpu().numpy())
            pieces.append(np.zeros(int(model.sr * 0.18), dtype=np.float32))
        sf.write(it["out"], np.concatenate(pieces), model.sr)
        print("wrote", it["out"], flush=True)
    print("vram_gb", round(torch.cuda.max_memory_allocated() / 1e9, 2))


if __name__ == "__main__":
    main(sys.argv[1])
