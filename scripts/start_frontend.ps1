# Start React Vite frontend dashboard
$Root = Split-Path -Parent $PSScriptRoot
Push-Location "$Root\frontend"
try {
    npm run dev
} finally {
    Pop-Location
}
