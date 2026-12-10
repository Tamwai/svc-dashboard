# svc-dashboard credential injection.
# Credentials are injected only when present; a fresh install without
# Syncthing/VNT still starts the dashboard. Nothing is written to disk.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$confPath = Join-Path $env:LOCALAPPDATA 'Syncthing\config.xml'
if (Test-Path -LiteralPath $confPath) {
    $confRaw = Get-Content -LiteralPath $confPath -Raw -Encoding UTF8
    $apikey = [regex]::Match($confRaw, '<apikey>\s*([^<\s]+)\s*</apikey>').Groups[1].Value
    if ($apikey) {
        $env:SVC_SYNCTHING_APIKEY = $apikey
        Write-Host 'Syncthing credential injected.'
    } else {
        Write-Warning 'Syncthing config found but apikey not matched; skipped.'
    }
} else {
    Write-Warning 'Syncthing config not found; credential skipped.'
}

$vntPath = Join-Path $env:APPDATA 'com.vnt.desktop\web_access.toml'
if (Test-Path -LiteralPath $vntPath) {
    $vntRaw = Get-Content -LiteralPath $vntPath -Raw -Encoding UTF8
    $token = [regex]::Match($vntRaw, 'token\s*=\s*"([^"]+)"').Groups[1].Value
    if ($token) {
        $env:SVC_VNT_TOKEN = $token
        Write-Host 'VNT credential injected.'
    } else {
        Write-Warning 'VNT config found but token not matched; skipped.'
    }
} else {
    Write-Warning 'VNT config not found; credential skipped.'
}

# Resolve interpreter: explicit override -> PATH -> common install dirs.
$pyExe = $env:SVC_PYTHON_EXE
if (-not $pyExe -or -not (Test-Path -LiteralPath $pyExe)) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) { $pyExe = $cmd.Source }
}
if (-not $pyExe -or -not (Test-Path -LiteralPath $pyExe)) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $pyExe = $cmd.Source }
}
if (-not $pyExe -or -not (Test-Path -LiteralPath $pyExe)) {
    $pyRoot = Join-Path $env:LOCALAPPDATA 'Programs'
    $pyRoot = Join-Path $pyRoot 'Python'
    foreach ($ver in @('Python313', 'Python312', 'Python311', 'Python310')) {
        $cand = Join-Path (Join-Path $pyRoot $ver) 'python.exe'
        if (Test-Path -LiteralPath $cand) { $pyExe = $cand; break }
    }
}
if (-not $pyExe -or -not (Test-Path -LiteralPath $pyExe)) {
    throw 'Python not found. Install Python 3 or set SVC_PYTHON_EXE to python.exe.'
}
$env:SVC_PYTHON_EXE = $pyExe
& $pyExe svc_dashboard.py --no-browser
