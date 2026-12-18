# Copies Alfred's Gamma HQ key (GAMMA_HQ_TOKEN from ~/.openjarvis/cloud-keys.env) to the
# clipboard and opens the Cloudflare dashboard, so it can be pasted as the Worker secret
# ALFRED_DESK_TOKEN. The key is never shown on screen.
$keys = Join-Path $env:USERPROFILE ".openjarvis\cloud-keys.env"
$line = Get-Content $keys | Where-Object { $_ -match '^GAMMA_HQ_TOKEN=' } | Select-Object -First 1
if (-not $line) { Write-Host "No Gamma HQ key found on this PC."; pause; exit 1 }
($line -replace '^GAMMA_HQ_TOKEN=', '').Trim() | Set-Clipboard
Start-Process "https://dash.cloudflare.com/?to=/:account/workers/services/view/gamma-hq/production/settings"
Write-Host "Alfred's key is copied. In Cloudflare: Variables and Secrets > Add > Type: Secret"
Write-Host "Name: ALFRED_DESK_TOKEN   Value: press Ctrl+V   then Deploy."
pause
