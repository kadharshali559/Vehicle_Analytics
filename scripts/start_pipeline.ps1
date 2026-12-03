# Start Local Python Vision Pipeline (Windows/CPU fallback for DeepStream)
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    & ".\venv\Scripts\python.exe" backend\detect.py @args
} finally {
    Pop-Location
}
