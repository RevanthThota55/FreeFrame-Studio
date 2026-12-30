<#
  FreeFrame Studio - one-command setup (Windows 10/11 + NVIDIA RTX GPU).

    powershell -ExecutionPolicy Bypass -File setup.ps1

  Installs everything the dashboard and pipeline need, then downloads all models once.
  Safe to re-run: finished steps are skipped. Total download ~20-25 GB; plan for 30-60 min.

  Switches:
    -SkipVoice     skip the two voice-cloning environments (saves ~10 GB)
    -SkipMaps      skip map-animation geodata
    -SkipClaude    don't install Claude Code
#>
param([switch]$SkipVoice, [switch]$SkipMaps, [switch]$SkipClaude)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is 10x faster without the progress bar
$root = $PSScriptRoot
Set-Location $root
$env:UV_CACHE_DIR = "$root\models\uv-cache"
$env:HF_HOME = "$root\models\hf"
$env:PYTHONIOENCODING = "utf-8"
$cu = "https://download.pytorch.org/whl/cu128"
$py = "$root\envs\main\Scripts\python.exe"

function Step($n, $msg) { Write-Host "`n[$n] $msg" -ForegroundColor DarkYellow }
function Ok($msg) { Write-Host "    ok  $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "    !!  $msg" -ForegroundColor Yellow }
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function RefreshPath {
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") +
              ";$env:USERPROFILE\.local\bin"
}
function WingetInstall($id, $cmd) {
  if (Have $cmd) { Ok "$cmd found"; return }
  if (-not (Have winget)) { throw "winget is missing. Install 'App Installer' from the Microsoft Store, then re-run." }
  Write-Host "    installing $id ..."
  winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements | Out-Null
  RefreshPath
  if (-not (Have $cmd)) { throw "$id installed but '$cmd' is not on PATH yet. Open a new PowerShell window and re-run setup.ps1." }
  Ok "$cmd installed"
}
function Run { param([string]$exe) & $exe @args; if ($LASTEXITCODE -ne 0) { throw "failed: $exe $args" } }

Write-Host @"

  FreeFrame Studio setup
  offline AI video studio | English | Hindi | Telugu
"@ -ForegroundColor Cyan

# ---------------------------------------------------------------------------------------------
Step 1 "Checking the GPU"
if (Have nvidia-smi) {
  $gpu = (nvidia-smi --query-gpu=name,memory.total --format=csv,noheader) | Select-Object -First 1
  Ok $gpu
} else {
  Warn "No NVIDIA GPU/driver found. FreeFrame needs an NVIDIA RTX card (8 GB+ VRAM, 12 GB recommended) and a current driver."
}

# ---------------------------------------------------------------------------------------------
Step 2 "System tools (git, uv, ffmpeg, node)"
RefreshPath
WingetInstall "Git.Git" "git"
WingetInstall "astral-sh.uv" "uv"
WingetInstall "Gyan.FFmpeg" "ffmpeg"
WingetInstall "OpenJS.NodeJS.LTS" "node"
$conf = (ffmpeg -hide_banner -buildconf 2>&1) -join " "
if ($conf -notmatch "libass" -or $conf -notmatch "nvenc|ffnvcodec") {
  Warn "Your ffmpeg lacks NVENC or libass. Run: winget install Gyan.FFmpeg  (the 'full' build) and make sure it is first on PATH."
} else { Ok "ffmpeg has NVENC + libass" }

New-Item -ItemType Directory -Force envs, models, models\opencv, models\whisper, models\geo, input, output, work, voices, music, sfx, broll, brand, fonts | Out-Null

# ---------------------------------------------------------------------------------------------
Step 3 "Python engine (transcription, face tracking, rendering, dashboard server)"
if (-not (Test-Path $py)) { Run uv venv envs\main --python 3.11 }
Run uv pip install --python $py torch torchaudio --index-url $cu
Run uv pip install --python $py faster-whisper opencv-python numpy soundfile pillow pyyaml huggingface_hub transformers `
  onnxruntime "yt-dlp[default]" fastapi "uvicorn[standard]" python-multipart
Ok "envs\main ready"

if (-not $SkipVoice) {
  Step 4 "Voice cloning engines (Chatterbox for en/hi, IndicF5 for te)"
  "torch>=2.7`ntorchaudio>=2.7`nnumpy>=1.26" | Set-Content work\tts-overrides.txt
  if (-not (Test-Path envs\tts)) { Run uv venv envs\tts --python 3.11 }
  Run uv pip install --python envs\tts\Scripts\python.exe torch torchaudio --index-url $cu
  Run uv pip install --python envs\tts\Scripts\python.exe --override work\tts-overrides.txt --extra-index-url $cu `
    --index-strategy unsafe-best-match chatterbox-tts soundfile
  "torch>=2.7`ntorchaudio>=2.7" | Set-Content work\f5-overrides.txt
  if (-not (Test-Path envs\indicf5)) { Run uv venv envs\indicf5 --python 3.10 }
  Run uv pip install --python envs\indicf5\Scripts\python.exe torch torchaudio --index-url $cu
  Run uv pip install --python envs\indicf5\Scripts\python.exe --override work\f5-overrides.txt --extra-index-url $cu `
    --index-strategy unsafe-best-match "git+https://github.com/ai4bharat/IndicF5.git" soundfile "transformers>=4.45,<5" "datasets<4"
  Ok "envs\tts and envs\indicf5 ready"
} else { Step 4 "Voice cloning engines - skipped (-SkipVoice)" }

# ---------------------------------------------------------------------------------------------
Step 5 "Models (downloaded once, then everything runs offline)"
$yunet = "models\opencv\face_detection_yunet_2023mar.onnx"
if (-not (Test-Path $yunet)) {
  Invoke-WebRequest "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx" -OutFile $yunet
}
Ok "YuNet face detector"

Write-Host "    Whisper large-v3 (English/Hindi, ~3 GB) ..."
Run $py pipeline\fetch_models.py whisper
Ok "Whisper large-v3"
Write-Host "    Telugu Whisper (vasista22/whisper-telugu-large-v2 -> CTranslate2) ..."
Run $py pipeline\fetch_models.py telugu
Ok "Telugu Whisper"

if (-not $SkipVoice) {
  Write-Host "    Chatterbox Multilingual voice model ..."
  Run envs\tts\Scripts\python.exe pipeline\fetch_models.py chatterbox
  Ok "Chatterbox"
  $gated = & envs\indicf5\Scripts\python.exe pipeline\fetch_models.py indicf5
  if ($gated -match "ok") { Ok "IndicF5 (Telugu voice)" } else {
    Warn "IndicF5 (Telugu voice cloning) is a gated model. To enable it once:"
    Warn "  1) accept the terms at https://huggingface.co/ai4bharat/IndicF5  (free account)"
    Warn "  2) run: .\envs\indicf5\Scripts\hf.exe auth login   (paste a READ token), then re-run setup.ps1"
    Warn "Everything else works without it."
  }
}

# ---------------------------------------------------------------------------------------------
Step 6 "Fonts (Montserrat, Noto Sans Telugu/Devanagari, Instrument Serif)"
$noto = "https://github.com/notofonts/notofonts.github.io/raw/main/fonts"
$mont = "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf"
$fonts = [ordered]@{
  "Montserrat-Black.ttf" = "$mont/Montserrat-Black.ttf"; "Montserrat-ExtraBold.ttf" = "$mont/Montserrat-ExtraBold.ttf"
  "Montserrat-Bold.ttf" = "$mont/Montserrat-Bold.ttf"; "Montserrat-SemiBold.ttf" = "$mont/Montserrat-SemiBold.ttf"
  "NotoSansDevanagari-Black.ttf" = "$noto/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Black.ttf"
  "NotoSansDevanagari-Bold.ttf" = "$noto/NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Bold.ttf"
  "NotoSansTelugu-Black.ttf" = "$noto/NotoSansTelugu/hinted/ttf/NotoSansTelugu-Black.ttf"
  "NotoSansTelugu-Bold.ttf" = "$noto/NotoSansTelugu/hinted/ttf/NotoSansTelugu-Bold.ttf"
  "InstrumentSerif-Italic.ttf" = "https://github.com/google/fonts/raw/main/ofl/instrumentserif/InstrumentSerif-Italic.ttf"
}
foreach ($f in $fonts.Keys) { if (-not (Test-Path "fonts\$f")) { Invoke-WebRequest $fonts[$f] -OutFile "fonts\$f" } }
New-Item -ItemType Directory -Force motion\public\fonts | Out-Null
Copy-Item fonts\*.ttf motion\public\fonts\ -Force
Ok "9 fonts"

# ---------------------------------------------------------------------------------------------
Step 7 "Sound effects + map data"
if (-not (Test-Path sfx\whoosh.wav)) { Run $py pipeline\synth_music.py sfx --outdir sfx }
Ok "SFX (original, royalty-free)"
if (-not $SkipMaps) {
  try {
    $md = "https://raw.githubusercontent.com/udit-001/india-maps-data/main/geojson"
    if (-not (Test-Path models\geo\india.geojson)) { Invoke-WebRequest "$md/india.geojson" -OutFile models\geo\india.geojson }
    if (-not (Test-Path models\geo\telangana.geojson)) { Invoke-WebRequest "$md/states/telangana.geojson" -OutFile models\geo\telangana.geojson }
    if (-not (Test-Path models\geo\hyderabad_osm.json)) { Run $py pipeline\geo_fetch.py --name hyderabad --bbox 17.20 78.18 17.62 78.72 }
    if (-not (Test-Path motion\src\maps\geo.json)) { Run $py pipeline\geo_build.py motion\src\maps }
    Ok "India -> Telangana -> Hyderabad map data"
  } catch { Warn "Map data skipped ($($_.Exception.Message)). Re-run setup later; only the MapZoom example needs it." }
}

# ---------------------------------------------------------------------------------------------
Step 8 "Dashboard + motion graphics (Node packages)"
Push-Location studio\web; Run npm.cmd ci --no-audit --no-fund; Run npm.cmd run build; Pop-Location
Ok "FreeFrame Studio UI built"
Push-Location motion; Run npm.cmd ci --no-audit --no-fund; Pop-Location
Ok "Remotion (motion/)"

# ---------------------------------------------------------------------------------------------
Step 9 "Claude Code (your editor)"
RefreshPath
if (Have claude) { Ok "claude $(claude --version)" }
elseif ($SkipClaude) { Warn "skipped. Install later: irm https://claude.ai/install.ps1 | iex" }
else {
  Write-Host "    installing Claude Code (official installer) ..."
  Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
  RefreshPath
  if (Have claude) { Ok "claude installed" } else { Warn "Open a new terminal and run 'claude' to finish." }
}

# ---------------------------------------------------------------------------------------------
Step 10 "Self-check"
Run $py -c "import torch, faster_whisper, cv2, fastapi; assert torch.cuda.is_available(), 'CUDA not available to torch'; print('    ok  torch', torch.__version__, '| GPU:', torch.cuda.get_device_name(0))"

Write-Host @"

  All set.

  Start the dashboard:      .\vw.cmd studio          (opens http://127.0.0.1:7878)
  Sign Claude in (once):    claude                   (choose your Claude Pro/Max account or an API key)
  Edit with Claude here:    claude                   then: "Edit input\myclip.mp4 (Telugu) into a 30s reel"

  Tutorial: docs\TUTORIAL.md
"@ -ForegroundColor Cyan
