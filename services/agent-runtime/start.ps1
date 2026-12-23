# Lance Agent Chairman. Le port et l'adresse viennent de .env (AGENT_PORT / AGENT_HOST),
# ou d'une variable d'environnement : $env:AGENT_PORT=9000; .\start.ps1
# ou d'un argument : .\start.ps1 -Port 9000
param([int]$Port = 0, [string]$HostAddress = "")
Set-Location $PSScriptRoot
$argsList = @("-m", "app")
if ($Port -gt 0) { $argsList += @("--port", "$Port") }
if ($HostAddress) { $argsList += @("--host", $HostAddress) }
& "$PSScriptRoot\.venv\Scripts\python.exe" @argsList
