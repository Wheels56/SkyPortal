# Rebuilds the bridge firmware (release\skyportal_bridge_pico.uf2 / _pico2.uf2).
# Uses the toolchain in ..\tools (Arm GCC 13.3, pico-sdk 2.1.1, picotool) and
# cmake/ninja from pip (python -m pip install cmake ninja).
$ErrorActionPreference = "Stop"
$root  = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $root "tools"
$env:PATH = (Join-Path $tools "arm-gnu-toolchain-13.3.rel1-mingw-w64-i686-arm-none-eabi\bin") + ";" + $env:PATH
$picotool = (Join-Path $tools "picotool\picotool") -replace '\\', '/'
New-Item -ItemType Directory -Force (Join-Path $root "release") | Out-Null

foreach ($board in @("pico", "pico2")) {
    $build = Join-Path $PSScriptRoot "build-$board"
    cmake -G Ninja -S $PSScriptRoot -B $build "-DPICO_BOARD=$board" -DCMAKE_BUILD_TYPE=Release "-Dpicotool_DIR=$picotool"
    if ($LASTEXITCODE -ne 0) { throw "cmake configure failed for $board" }
    cmake --build $build
    if ($LASTEXITCODE -ne 0) { throw "build failed for $board" }
    Copy-Item (Join-Path $build "skyportal_bridge.uf2") (Join-Path $root "release\skyportal_bridge_$board.uf2") -Force
}
Write-Host "Firmware written to $root\release"
