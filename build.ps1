# Configure (first run) and build on Windows with clang (GNU driver flags), CMake and Ninja.
# Extra arguments are passed to ninja. The disc image defaults to "SSX On Tour.iso" here.
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
$cc = (Get-Command clang).Source
$cxx = (Get-Command clang++).Source
$cmake = 'C:\Program Files\CMake\bin\cmake.exe'
if (-not (Test-Path build/build.ninja)) {
    & $cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo `
        "-DCMAKE_C_COMPILER=$cc" "-DCMAKE_CXX_COMPILER=$cxx" "-DGAME_ISO=$PSScriptRoot\SSX On Tour.iso"
    if ($LASTEXITCODE -ne 0) { throw "cmake configure failed" }
}
ninja -C build @args
if ($LASTEXITCODE -ne 0) { throw "build failed" }
# The riding controls and the Switch-style button prompts, beside the game (the runtime
# reads disc_files/ and textures/ from its working directory).
python tools/disc_files.py "$PSScriptRoot\SSX On Tour.iso" disc_files
python tools/button_icons.py textures
python tools/pad_pictures.py textures "$PSScriptRoot\SSX On Tour.iso"
if ($LASTEXITCODE -ne 0) { Write-Warning "no button prompts: pip install pillow" }
