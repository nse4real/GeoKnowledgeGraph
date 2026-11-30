# Compatible with Windows PowerShell 5.1 and PowerShell 7 on Linux/macOS.
[CmdletBinding()]
param([switch]$Down)

$ErrorActionPreference = "Stop"

function Invoke-Checked {
    param([string]$Command, [string[]]$Arguments, [string]$FailureMessage)
    # Native stderr is not a terminating PowerShell error on Windows PS 5.1.
    # Inspect the native exit code and redact the password before showing output.
    $ErrorActionPreference = "Continue"
    & $Command @Arguments 2>&1 | ForEach-Object {
        $line = if ($_ -is [System.Management.Automation.ErrorRecord]) {
            $_.Exception.Message
        }
        else {
            $_.ToString()
        }
        if ($env:NEO4J_PASSWORD) {
            $line = $line.Replace($env:NEO4J_PASSWORD, "[REDACTED]")
        }
        Write-Host $line
    }
    if ($LASTEXITCODE -ne 0) {
        throw $FailureMessage
    }
}

function Assert-FreePort {
    param([int]$Port)
    $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Any, $Port)
    try {
        $listener.Server.ExclusiveAddressUse = $true
        $listener.Start()
    }
    catch {
        throw "Port $Port is already in use or unavailable. Stop the service using it (possibly another Neo4j Compose project), then rerun Quickstart."
    }
    finally {
        $listener.Stop()
    }
}

Push-Location $PSScriptRoot
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker is required. Install/start Docker Desktop or Docker Engine with Compose."
    }
    if (-not $Down -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Python 3.12 is required and must be available as python on PATH."
    }
    if (-not $env:NEO4J_PASSWORD) {
        $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            $bytes = New-Object byte[] 32
            $random.GetBytes($bytes)
            $env:NEO4J_PASSWORD = [System.BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
        }
        finally {
            $random.Dispose()
        }
    }
    $compose = @("compose", "-p", "geokg-quickstart")
    Invoke-Checked -Command docker -Arguments @("info", "--format", "{{.ServerVersion}}") -FailureMessage "Cannot reach Docker. Start Docker and check access to its daemon."
    Write-Host "Resetting the geokg-quickstart project's own containers and data volume (down -v)."
    Invoke-Checked -Command docker -Arguments ($compose + @("down", "-v", "--remove-orphans")) -FailureMessage "Could not tear down the geokg-quickstart project."
    if ($Down) {
        Write-Host "Stopped geokg-quickstart and removed its data volume."
        return
    }

    Assert-FreePort 7474
    Assert-FreePort 7687
    $env:NEO4J_URI = "bolt://localhost:7687"
    $env:NEO4J_USER = "neo4j"
    $env:NEO4J_DATABASE = "neo4j"
    Invoke-Checked -Command docker -Arguments ($compose + @("up", "-d", "--wait")) -FailureMessage "Neo4j failed to start. Check Docker and whether ports 7474/7687 are occupied."

    if (-not (Test-Path -LiteralPath ".venv")) {
        Invoke-Checked -Command python -Arguments @("-m", "venv", ".venv") -FailureMessage "Could not create .venv. Check your Python installation."
    }
    if ([System.IO.Path]::DirectorySeparatorChar -eq '\') {
        $venvPython = Join-Path $PSScriptRoot ".venv/Scripts/python.exe"
    }
    else {
        $venvPython = Join-Path $PSScriptRoot ".venv/bin/python"
    }
    if (-not (Test-Path -LiteralPath $venvPython)) {
        throw "The existing .venv has no Python for this platform. Move it aside and rerun Quickstart."
    }
    Invoke-Checked -Command $venvPython -Arguments @("-m", "pip", "install", "-r", "pipeline/requirements.txt") -FailureMessage "Installing pipeline requirements failed."
    Invoke-Checked -Command $venvPython -Arguments @("-m", "unittest", "discover", "-s", "pipeline") -FailureMessage "Unit tests failed."
    Invoke-Checked -Command $venvPython -Arguments @("pipeline/neo4j_loader.py") -FailureMessage "Loading the real NCS data failed."
    Invoke-Checked -Command $venvPython -Arguments @("pipeline/verify_queries.py") -FailureMessage "Analytical query verification failed."
    Invoke-Checked -Command $venvPython -Arguments @("pipeline/verify_qa.py") -FailureMessage "Q&A evaluation verification failed."

    Write-Host "Neo4j Browser: http://localhost:7474 (user: neo4j)."
    Write-Host 'The password lives only in this shell session as $env:NEO4J_PASSWORD. Preset that variable before running to choose your own.'
    Write-Host 'Stop and remove Quickstart data: .\quickstart.ps1 -Down (Windows) or pwsh ./quickstart.ps1 -Down (Linux/macOS).'
}
finally {
    Pop-Location
}
