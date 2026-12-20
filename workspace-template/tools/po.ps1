# The launcher runs in Python, tools\po.py, which says what it does. This script starts it with the
# same arguments, for whoever starts the launcher here:
#
#   powershell -NoProfile -File <workspace>\tools\po.ps1 <command> [arguments] [-DeferMorning]
#
# The arguments go over whole, as JSON: on the command line of a program, Windows PowerShell 5.1
# would drop an empty one and the quotes inside one. The launcher ends with this script, so that
# killing it frees the operation lock.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
$ErrorActionPreference = 'Stop'
$env:PO_KIT_ARGS = ConvertTo-Json -InputObject @($args) -Compress
$env:PO_KIT_SHIM_PID = $PID
& uv.exe run --no-project --quiet python -B (Join-Path $PSScriptRoot 'po.py')
exit $LASTEXITCODE
