# Start FastAPI backend server
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    & ".\venv\Scripts\uvicorn.exe" backend.main:app --host 0.0.0.0 --port 8000 --reload
} finally {
    Pop-Location
}
