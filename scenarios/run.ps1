# Runs the kit's scenarios. From a clone of the kit:
#
#   powershell -NoProfile -File scenarios\run.ps1 -Agent "<command>" [scenario ...] [-Keep]
#
# The scenario runner runs in Python, scenarios\run.py, which says what it does and what a scenario
# holds. This script starts it with the same arguments, through uv.
#
# The arguments go over whole, as JSON: on the command line of a program, Windows PowerShell 5.1
# would drop an empty one and the quotes inside one, and the agent's command holds quotes.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Agent,
    [switch]$Keep,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Scenarios
)

$ErrorActionPreference = 'Stop'
$env:PO_KIT_ARGS = ConvertTo-Json -Compress -InputObject @(@('-Agent', $Agent) + @(if ($Keep) { '-Keep' }) +
    @($Scenarios | Where-Object { $null -ne $_ }))
& uv.exe run --no-project --quiet python -B (Join-Path $PSScriptRoot 'run.py')
exit $LASTEXITCODE
