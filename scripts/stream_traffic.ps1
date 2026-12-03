# Loop local traffic video into MediaMTX RTSP endpoint (rtsp://127.0.0.1:8554/traffic)
param(
    [string]$VideoPath = "",
    [string]$RtspUrl = "rtsp://127.0.0.1:8554/traffic"
)

$Root = Split-Path -Parent $PSScriptRoot
$Ffmpeg = Join-Path $Root "ffmpeg\bin\ffmpeg.exe"
if (-not $VideoPath) {
    $VideoPath = Join-Path $Root "videos\traffic_fixed.mp4"
}

& $Ffmpeg -re -stream_loop -1 -i $VideoPath -c:v copy -an -f rtsp -rtsp_transport tcp $RtspUrl
