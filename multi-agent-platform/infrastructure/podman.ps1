<#
.SYNOPSIS
  Helper for the Multi-Agent Orchestration Platform Podman stack.

.EXAMPLE
  .\infrastructure\podman.ps1 up          # build images and (re)create all 8 containers
  .\infrastructure\podman.ps1 rebuild backend   # rebuild one service's image and recreate only that container
  .\infrastructure\podman.ps1 status      # containers + health
  .\infrastructure\podman.ps1 logs orchestrator
  .\infrastructure\podman.ps1 smoke       # end-to-end test through the frontend (nginx -> backend -> orchestrator -> agents)
  .\infrastructure\podman.ps1 fail security-agent   # failure demo: stop one agent, run an analysis, restart it
  .\infrastructure\podman.ps1 cards       # print every agent's A2A Agent Card (fetched inside the network)
  .\infrastructure\podman.ps1 down        # stop and remove containers (data volume kept)
  .\infrastructure\podman.ps1 reset       # down + delete the PostgreSQL volume (asks first)
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "build", "rebuild", "down", "restart", "status", "logs", "smoke", "fail", "cards", "reset")]
    [string]$Command = "status",
    [Parameter(Position = 1)]
    [string]$Service = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Infra = Join-Path $Root "infrastructure"
$EnvFile = Join-Path $Root ".env"
$ComposeFile = Join-Path $Infra "podman-compose.yml"

# Prefer podman-compose from the project venv, then from PATH.
$VenvCompose = Join-Path $Root ".venv\Scripts\podman-compose.exe"
$Compose = if (Test-Path $VenvCompose) { $VenvCompose } else { "podman-compose" }

if (-not (Test-Path $EnvFile)) {
    Write-Host "No .env found - copy .env.example to .env and set POSTGRES_PASSWORD first." -ForegroundColor Red
    exit 1
}

function Invoke-Compose([string[]]$ComposeArgs) {
    # podman-compose writes progress and benign notices (e.g. "no container ... found" on a first
    # --force-recreate) to stderr; Windows PowerShell would turn those into terminating errors, so
    # judge success by the exit code instead.
    Push-Location $Infra
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Compose --env-file $EnvFile -f $ComposeFile @ComposeArgs 2>&1 | ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) { throw "podman-compose $($ComposeArgs -join ' ') failed (exit code $LASTEXITCODE)" }
    } finally { $ErrorActionPreference = $previous; Pop-Location }
}

# Read the published ports from .env (defaults match podman-compose.yml).
$Ports = @{ FRONTEND_HOST_PORT = "8080"; BACKEND_HOST_PORT = "8000" }
foreach ($line in Get-Content $EnvFile) {
    if ($line -match '^\s*(FRONTEND_HOST_PORT|BACKEND_HOST_PORT)\s*=\s*(\d+)') { $Ports[$Matches[1]] = $Matches[2] }
}
$Frontend = "http://localhost:$($Ports.FRONTEND_HOST_PORT)"
$Backend = "http://localhost:$($Ports.BACKEND_HOST_PORT)"
# The smoke/fail tests go through the UI's nginx proxy, exactly like the browser does.
$Api = "$Frontend/api"

function Invoke-Analysis([string]$Requirement) {
    $body = @{ requirement = $Requirement } | ConvertTo-Json
    $exec = Invoke-RestMethod -Method Post "$Api/analyze" -ContentType "application/json" -Body $body
    Write-Host "Submit : execution $($exec.execution_id)"
    $last = ""
    for ($i = 0; $i -lt 1200; $i++) {
        $d = Invoke-RestMethod "$Api/executions/$($exec.execution_id)"
        $line = "$($d.execution_status) | " + (($d.agent_executions | ForEach-Object { "$($_.agent_name)=$($_.agent_status)" }) -join "  ")
        if ($line -ne $last) { Write-Host ("{0,6:N1}s {1}" -f ($i * 0.5), $line); $last = $line }
        if ($d.execution_status -in @("COMPLETED", "PARTIAL", "FAILED")) { break }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "Result : $($d.execution_status) in $($d.duration_seconds)s, $($d.final_response.sections.Count) report sections, $($d.logs.Count) log entries"
    Write-Host "UI     : $Frontend/executions/$($exec.execution_id)   report: $Frontend/executions/$($exec.execution_id)/report"
    return $d
}

switch ($Command) {
    "build"   { Invoke-Compose @("build") }
    # --force-recreate: podman-compose does not replace a running container when only its image changed.
    "up"      { Invoke-Compose @("build"); Invoke-Compose @("up", "-d", "--force-recreate"); Write-Host "`nStarted. UI: $Frontend   API docs: $Backend/docs  (run '.\infrastructure\podman.ps1 status' to watch health)" -ForegroundColor Green }
    "rebuild" {
        if (-not $Service) { Write-Host "Usage: podman.ps1 rebuild <service>   e.g. backend, frontend, orchestrator, security-agent" -ForegroundColor Red; exit 1 }
        Invoke-Compose @("build", $Service); Invoke-Compose @("up", "-d", "--force-recreate", "--no-deps", $Service)
    }
    "down"    { Invoke-Compose @("down") }
    "restart" { if ($Service) { podman restart "map-$Service" } else { Invoke-Compose @("restart") } }
    "logs"    { if ($Service) { podman logs --tail 100 "map-$Service" } else { Invoke-Compose @("logs", "--tail", "50") } }
    "status"  {
        podman ps -a --filter "label=io.podman.compose.project=multi-agent-platform" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
        try { Write-Host "`nBackend health (via UI proxy): $((Invoke-RestMethod "$Api/health" -TimeoutSec 5) | ConvertTo-Json -Compress)" } catch { Write-Host "`nUI/backend not reachable yet" -ForegroundColor Yellow }
        Write-Host "UI: $Frontend   API docs: $Backend/docs"
    }
    "cards"   {
        foreach ($a in @("requirement-agent:9001", "architecture-agent:9002", "security-agent:9003", "planning-agent:9004")) {
            Write-Host "`n=== $a" -ForegroundColor Cyan
            podman exec map-orchestrator python -c "import httpx,json; print(json.dumps(httpx.get('http://$a/.well-known/agent-card.json').json(), indent=2))"
        }
    }
    "smoke"   {
        $null = Invoke-WebRequest "$Frontend/" -UseBasicParsing   # UI is served
        $health = Invoke-RestMethod "$Api/health"
        Write-Host "Health : $($health | ConvertTo-Json -Compress)"
        $agents = Invoke-RestMethod "$Api/agents"
        $agents.agents | ForEach-Object { Write-Host ("Agent  : {0,-22} {1,-9} {2}" -f $_.agent_name, $_.agent_status, $_.protocol) }
        $samples = Invoke-RestMethod "$Api/samples"
        $d = Invoke-Analysis $samples[0].requirement
        if ($d.execution_status -ne "COMPLETED") { exit 1 }
    }
    "fail"    {
        # Failure demo: one specialist agent goes down; the orchestrator retries, marks it FAILED,
        # continues with partial context and the execution ends PARTIAL. The agent is restarted afterwards.
        $svc = if ($Service) { $Service } else { "security-agent" }
        Write-Host "Stopping map-$svc ..." -ForegroundColor Yellow
        podman stop -t 2 "map-$svc" | Out-Null
        try {
            $samples = Invoke-RestMethod "$Api/samples"
            $d = Invoke-Analysis $samples[2].requirement
            $d.agent_executions | Where-Object { $_.agent_status -ne "COMPLETED" } |
                ForEach-Object { Write-Host ("Failed : {0} after {1} attempt(s): {2}" -f $_.agent_name, $_.attempts, $_.error_message) -ForegroundColor Yellow }
        } finally {
            Write-Host "Restarting map-$svc ..." -ForegroundColor Green
            podman start "map-$svc" | Out-Null
        }
    }
    "reset"   {
        $answer = Read-Host "This deletes all containers AND the PostgreSQL data volume. Type 'yes' to continue"
        if ($answer -eq "yes") { Invoke-Compose @("down", "-v") } else { Write-Host "Cancelled." }
    }
}
