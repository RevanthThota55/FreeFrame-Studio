# Optional FreeFrame visual search. Run after the main environment setup.
# Weights, package files and caches stay inside this workspace.
Push-Location -LiteralPath $PSScriptRoot
try {
$py=Join-Path $PWD 'envs\main\Scripts\python.exe'
if(!(Test-Path -LiteralPath $py)){throw 'Create the project Python environment first.'}
$ErrorActionPreference='Stop'
$rev='dedd1e35000301332db9d8d769b3c0f9d5af72ad'
$repo='onnx-community/siglip2-base-patch16-224-ONNX'
$base=Join-Path $PWD 'models\siglip2-224'
$data=Invoke-RestMethod -TimeoutSec 30 "https://huggingface.co/api/models/$repo/revision/$($rev)?blobs=true"
if($data.sha -ne $rev){throw 'Unknown revision'}
foreach($name in @('config.json','preprocessor_config.json','tokenizer_config.json','onnx/vision_model_int8.onnx','onnx/text_model_int8.onnx','tokenizer.json')){
$info=$data.siblings|Where-Object rfilename -eq $name
$target=Join-Path $base $name
$dir=Split-Path -Parent $target
if(!(Test-Path -LiteralPath $dir)){New-Item -Path $dir -ItemType Directory|Out-Null}
if(!(Test-Path -LiteralPath $target)){
  & curl.exe --silent --show-error --fail --location --proto '=https' --max-time 190 --retry 2 --output "$target.part" "https://huggingface.co/$repo/resolve/$rev/$($name)?download=true"
  if($LASTEXITCODE -ne 0 -or (Get-Item "$target.part").Length -ne $info.size){throw "Incomplete $name"}
  if($info.lfs.sha256 -and ((Get-FileHash "$target.part").Hash -ne $info.lfs.sha256)){throw "Check $name"}
  Rename-Item -LiteralPath "$target.part" -NewName (Split-Path $target -Leaf)
}
if((Get-Item $target).Length -ne $info.size -or ($info.lfs.sha256 -and ((Get-FileHash $target).Hash -ne $info.lfs.sha256))){throw "Model validation $name"}
"Verified $name"
}
$env:UV_CACHE_DIR=Join-Path $PWD 'models\uv-cache'
$tools=Join-Path $PWD 'models\scene-tools'
uv pip install --no-deps --only-binary :all: --python $py --target $tools 'scenedetect==0.7.4' 'platformdirs==4.16.0'
if($LASTEXITCODE){throw 'Unable to set up project scene detector'}
& $py -c "import sys;sys.path.insert(0,'models/scene-tools');import scenedetect,onnxruntime,tokenizers,cv2,PIL;print('Scene detection and semantic runtime loaded')"
if($LASTEXITCODE){throw 'Check the main Studio environment and optional model dependencies.'}
} finally {
    Pop-Location
}
