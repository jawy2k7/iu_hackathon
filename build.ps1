$ErrorActionPreference = "Stop"

# Nối MSYS2 UCRT64 vào CUỐI PATH để không ghi đè Python Windows
if (Test-Path "C:\msys64\ucrt64\bin") {
    $env:Path = ($env:Path -replace 'C:\\msys64\\ucrt64\\bin;?', '') + ';C:\msys64\ucrt64\bin'
}

New-Item -ItemType Directory -Force -Path "third_party" | Out-Null

$earcutPath = "third_party\earcut.hpp"
if (-not (Test-Path $earcutPath)) {
    Write-Host "Downloading mapbox/earcut.hpp (ISC License)..."
    Invoke-WebRequest -Uri "https://raw.githubusercontent.com/mapbox/earcut.hpp/master/include/mapbox/earcut.hpp" -OutFile $earcutPath
}

$jsonPath = "third_party\json.hpp"
if (-not (Test-Path $jsonPath)) {
    Write-Host "Downloading nlohmann/json.hpp (MIT License)..."
    Invoke-WebRequest -Uri "https://github.com/nlohmann/json/releases/latest/download/json.hpp" -OutFile $jsonPath
}

if (Test-Path "src\gate3_compactor.cpp") {
    Write-Host "Compiling gate3_compactor.exe..."
    g++ -std=c++20 -O3 -march=native -fopenmp -Wall -Wextra -I. -Ithird_party src\gate3_compactor.cpp -o gate3_compactor.exe
}

Write-Host "Build succeeded!"