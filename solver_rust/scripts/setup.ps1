# One-time setup for the nesting project (Windows PowerShell 5.1+ / PowerShell 7).
# Run from the project root:   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Safe to re-run: existing data is kept.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "== Project root: $Root" -ForegroundColor Cyan

# ---------- 1. Check tools ----------
function Test-Tool($name, $hint) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { Write-Host ("[ok]      {0,-8} {1}" -f $name, $cmd.Source) -ForegroundColor Green; return $true }
    Write-Host ("[MISSING] {0,-8} -> {1}" -f $name, $hint) -ForegroundColor Yellow; return $false
}
$hasGit    = Test-Tool "git"    "winget install Git.Git"
$hasNode   = Test-Tool "node"   "winget install OpenJS.NodeJS.LTS   (need >= 18)"
$hasPython = Test-Tool "python" "winget install Python.Python.3.12"
$hasCargo  = Test-Tool "cargo"  "winget install Rustlang.Rustup, then: rustup default stable"
$hasClaude = Test-Tool "claude" "npm install -g @anthropic-ai/claude-code"
if (-not $hasGit) { throw "git is required. Install it, open a NEW terminal, and re-run this script." }

# ---------- 2. Dataset (1000 train files) ----------
$train = Join-Path $Root "data\train"
$count = 0
if (Test-Path $train) { $count = (Get-ChildItem $train -Filter "set_*.json").Count }
if ($count -ge 1000) {
    Write-Host "[ok]      dataset already present ($count files)" -ForegroundColor Green
} else {
    Write-Host "== Downloading dataset from github.com/miqua2308/ITHackathon ..." -ForegroundColor Cyan
    $tmp = Join-Path $env:TEMP ("ith_" + [guid]::NewGuid().ToString("N"))
    git clone --depth 1 https://github.com/miqua2308/ITHackathon.git $tmp
    New-Item -ItemType Directory -Force -Path $train | Out-Null
    Copy-Item (Join-Path $tmp "train\*") $train -Force
    Copy-Item (Join-Path $tmp "README.md") (Join-Path $Root "docs\dataset_README.md") -Force
    Remove-Item $tmp -Recurse -Force
    $count = (Get-ChildItem $train -Filter "set_*.json").Count
    Write-Host "[ok]      dataset: $count files" -ForegroundColor Green
}

# ---------- 3. Web checker bundle (site/) ----------
$base = "https://it-hackathon-2026.vercel.app"
$site = Join-Path $Root "site"
New-Item -ItemType Directory -Force -Path (Join-Path $site "assets") | Out-Null
Write-Host "== Downloading web checker bundle from $base ..." -ForegroundColor Cyan
$html = (Invoke-WebRequest -UseBasicParsing "$base/").Content
Set-Content -Path (Join-Path $site "index.html") -Value $html -Encoding UTF8

# Follow asset references (index -> lazy chunks -> worker) a few levels deep.
$seen  = @{}
$queue = New-Object System.Collections.Queue
foreach ($m in [regex]::Matches($html, 'assets/[A-Za-z0-9_.\-]+\.(js|css)')) { $queue.Enqueue($m.Value) }
while ($queue.Count -gt 0) {
    $rel = $queue.Dequeue()
    if ($seen.ContainsKey($rel)) { continue }
    $seen[$rel] = $true
    $out = Join-Path $site ($rel -replace '/', '\')
    try {
        Invoke-WebRequest -UseBasicParsing "$base/$rel" -OutFile $out
        Write-Host "  + $rel"
        if ($rel.EndsWith(".js")) {
            $txt = Get-Content $out -Raw
            foreach ($m in [regex]::Matches($txt, '[A-Za-z0-9_\-]+(\.worker)?-[A-Za-z0-9_\-]{6,}\.js')) {
                $cand = "assets/" + $m.Value
                if (-not $seen.ContainsKey($cand)) { $queue.Enqueue($cand) }
            }
        }
    } catch { Write-Host "  - skip $rel ($($_.Exception.Message))" -ForegroundColor DarkGray }
}
$main = Get-ChildItem (Join-Path $site "assets") -Filter "index-*.js" | Select-Object -First 1
if ($main) { Write-Host "[ok]      checker bundle: site\assets\$($main.Name)" -ForegroundColor Green }
else { Write-Host "[WARN]    main bundle index-*.js not found; check the site manually" -ForegroundColor Yellow }

# ---------- 4. Git ----------
if (-not (Test-Path (Join-Path $Root ".git"))) {
    git init -b main | Out-Null
    git add -A
    git commit -m "init: docs, plan, dataset, web checker bundle" | Out-Null
    Write-Host "[ok]      git repo initialised with first commit" -ForegroundColor Green
} else {
    Write-Host "[ok]      git repo already exists (no commit made)" -ForegroundColor Green
}

Write-Host ""
Write-Host "== Done. Next:" -ForegroundColor Cyan
if (-not ($hasNode -and $hasCargo -and $hasPython -and $hasClaude)) {
    Write-Host "   * Install the MISSING tools above, then open a NEW terminal." -ForegroundColor Yellow
}
Write-Host "   * cd `"$Root`""
Write-Host "   * claude      (then press Shift+Tab for plan mode and paste the first prompt from README.md)"
