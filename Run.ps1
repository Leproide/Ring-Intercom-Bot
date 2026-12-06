$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe ring_bot.py run
exit $LASTEXITCODE
