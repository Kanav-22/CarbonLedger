# Carbon Ledger — one-command local launcher (Windows PowerShell).
# Starts the ML service, the blockchain, deploys+wires everything, then the relayer and the dApp.
#
#   powershell -ExecutionPolicy Bypass -File .\start.ps1
#
# Prereqs (one-time): npm install (root), pip install fastapi uvicorn, ollama pull qwen2.5:3b,
#   earthengine authenticate + set_project, and a trained ViT (npm run ml:train or it falls back).

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$eeProject = $env:EE_PROJECT
if (-not $eeProject) { $eeProject = "carbonledger-500808" }

Write-Host "Carbon Ledger launcher" -ForegroundColor Green

# Install deps if missing
if (-not (Test-Path "$root\node_modules")) { Write-Host "Installing root deps..."; npm install | Out-Null }
if (-not (Test-Path "$root\relayer\node_modules")) { Write-Host "Installing relayer deps..."; Push-Location "$root\relayer"; npm install | Out-Null; Pop-Location }
if (-not (Test-Path "$root\frontend\node_modules")) { Write-Host "Installing frontend deps..."; Push-Location "$root\frontend"; npm install | Out-Null; Pop-Location }

# 1) ML service (FastAPI) — needs EE_PROJECT for the satellite provider
Write-Host "Starting ML service on :8000 ..."
Start-Process powershell -ArgumentList "-NoExit","-Command","`$env:EE_PROJECT='$eeProject'; cd '$root'; uvicorn ml.service.api:app --port 8000"

# 2) Blockchain
Write-Host "Starting Hardhat node on :8545 ..."
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; npx hardhat node"

# Wait for both to be up
Write-Host "Waiting for chain + service ..."
foreach ($i in 1..60) {
  $chain = Test-NetConnection -ComputerName 127.0.0.1 -Port 8545 -WarningAction SilentlyContinue
  $svc = $false
  try { $svc = (Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch {}
  if ($chain.TcpTestSucceeded -and $svc) { break }
  Start-Sleep -Seconds 2
}

# 3) Deploy + wire roles + allow-list live model + write configs
Write-Host "Deploying + wiring (setup:live) ..."
Push-Location $root
npx hardhat run scripts/deploy/setupLive.ts --network localhost
Pop-Location

# 4) Relayer
Write-Host "Starting relayer ..."
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\relayer'; npm start"

# 5) dApp
Write-Host "Starting dApp on :5173 ..."
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\frontend'; npm run dev"

Write-Host ""
Write-Host "All started. Open http://localhost:5173" -ForegroundColor Green
Write-Host "MetaMask: add network RPC http://127.0.0.1:8545 (chainId 31337), import Hardhat account #0." -ForegroundColor Yellow
