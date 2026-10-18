"""Runs inside envs/indicf5. Telugu (and Hindi) voice cloning with AI4Bharat IndicF5 (MIT).

IndicF5 needs the reference clip AND its exact transcript (ref_text).
Input: JSON job {"ref": "...wav", "ref_text": "...", "items": [{"text", "lang", "out"}], "speed": 1.0}

The model is built directly with the bundled f5_tts library instead of AutoModel: transformers
4.5x constructs custom models on the "meta" device, which breaks IndicF5's own loader, and its
torch.compile wrappers are unreliable on Windows.
"""
import json
import os
import re
import sys

import numpy as np
import soundfile as sf
import torch
import torchaudio


def _sf_load(path, *args, **kwargs):
    """torchaudio 2.9+ needs torchcodec for load(); soundfile does the same job here."""
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sr


torchaudio.load = _sf_load

from f5_tts.infer.utils_infer import infer_process, load_model, load_vocoder, preprocess_ref_audio_text
from f5_tts.model import DiT
from huggingface_hub import snapshot_download
from safetensors.torch import load_file

REPO = "ai4bharat/IndicF5"


def sentences(text, max_chars=180):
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


def load_indicf5(device="cuda"):
    path = snapshot_download(REPO)
    vocoder = load_vocoder(vocoder_name="vocos", is_local=False, device=device)
    model = load_model(DiT, dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4),
                       mel_spec_type="vocos", vocab_file=os.path.join(path, "checkpoints", "vocab.txt"),
                       device=device)
    state = load_file(os.path.join(path, "model.safetensors"), device=device)
    for module, prefix in ((model, "ema_model._orig_mod."), (vocoder, "vocoder._orig_mod.")):
        sd = {k[len(prefix):]: v for k, v in state.items() if k.startswith(prefix)}
        missing, unexpected = module.load_state_dict(sd, strict=False)
        if len(missing) > 5:
            raise RuntimeError(f"IndicF5 weights did not match ({len(missing)} missing, e.g. {missing[:3]})")
    return model.eval(), vocoder.eval()


def main(job_path):
    job = json.load(open(job_path, encoding="utf-8"))
    model, vocoder = load_indicf5()
    ref_audio, ref_text = preprocess_ref_audio_text(job["ref"], job["ref_text"])
    for it in job["items"]:
        pieces = []
        for s in sentences(it["text"]):
            with torch.inference_mode():
                audio, sr, _ = infer_process(ref_audio, ref_text, s, model, vocoder, mel_spec_type="vocos",
                                             speed=job.get("speed", 1.0), device="cuda", show_info=lambda *a: None)
            pieces += [np.asarray(audio, dtype=np.float32), np.zeros(int(24000 * 0.18), dtype=np.float32)]
        sf.write(it["out"], np.concatenate(pieces), 24000)
        print("wrote", it["out"], flush=True)
    print("vram_gb", round(torch.cuda.max_memory_allocated() / 1e9, 2))


if __name__ == "__main__":
    main(sys.argv[1])
