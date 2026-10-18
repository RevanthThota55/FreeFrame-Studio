"""Pre-download models so every later run is fully offline. Called by setup.ps1 from each env.

  envs\\main\\Scripts\\python.exe     pipeline\\fetch_models.py whisper
  envs\\main\\Scripts\\python.exe     pipeline\\fetch_models.py telugu
  envs\\tts\\Scripts\\python.exe      pipeline\\fetch_models.py chatterbox
  envs\\indicf5\\Scripts\\python.exe  pipeline\\fetch_models.py indicf5     (prints ok / locked; never fails)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))


def whisper():
    from faster_whisper.utils import download_model
    download_model("large-v3", cache_dir=str(MODELS / "whisper"))


def telugu():
    out = MODELS / "whisper-telugu-ct2"
    if (out / "model.bin").exists():
        return
    conv = Path(sys.executable).with_name("ct2-transformers-converter.exe")
    subprocess.run([str(conv), "--model", "vasista22/whisper-telugu-large-v2", "--output_dir", str(out),
                    "--quantization", "float16", "--copy_files", "preprocessor_config.json", "--force"], check=True)
    from huggingface_hub import hf_hub_download
    shutil.copy(hf_hub_download("openai/whisper-large-v2", "tokenizer.json"), out / "tokenizer.json")


def chatterbox():
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    ChatterboxMultilingualTTS.from_pretrained(device="cpu")


def indicf5():
    from huggingface_hub import snapshot_download
    snapshot_download("charactr/vocos-mel-24khz")
    try:
        snapshot_download("ai4bharat/IndicF5")
        print("ok")
    except Exception:  # gated: user has not accepted terms / logged in yet
        print("locked")


if __name__ == "__main__":
    {"whisper": whisper, "telugu": telugu, "chatterbox": chatterbox, "indicf5": indicf5}[sys.argv[1]]()
