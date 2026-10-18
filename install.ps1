<#
  FreeFrame Studio - one-line installer.

    irm https://raw.githubusercontent.com/RevanthThota55/FreeFrame-Studio/main/install.ps1 | iex

  Clones the repo to %USERPROFILE%\FreeFrame-Studio (or $env:FREEFRAME_DIR) and runs setup.ps1.
#>
$ErrorActionPreference = "Stop"
$dir = if ($env:FREEFRAME_DIR) { $env:FREEFRAME_DIR } else { Join-Path $env:USERPROFILE "FreeFrame-Studio" }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Host "Installing Git ..."
  winget install --id Git.Git -e --silent --accept-package-agreements --accept-source-agreements | Out-Null
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

if (Test-Path (Join-Path $dir ".git")) {
  Write-Host "Updating $dir ..."
  git -C $dir pull --ff-only
} else {
  git clone https://github.com/RevanthThota55/FreeFrame-Studio.git $dir
}

Set-Location $dir
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir "setup.ps1")
