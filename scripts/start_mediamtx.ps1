# Start MediaMTX RTSP/HLS/WebRTC broker
$Root = Split-Path -Parent $PSScriptRoot
Push-Location "$Root\mediamtx"
try {
    & ".\mediamtx.exe" ".\mediamtx.yml"
} finally {
    Pop-Location
}
