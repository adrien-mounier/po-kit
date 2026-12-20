# Installs the PO Kit on this machine, or updates it. One command, run from a clone of the kit:
#
#   powershell -NoProfile -File install.ps1 -Workspace <folder> -SkillsFolder <folder>
#
# The installer runs in Python, workspace-template\tools\install.py, which says what it does. This
# script starts it with the same arguments, through uv. The kit needs uv, which starts its Python
# tools: without it the installer stops here, before it writes anything, and it never installs uv
# itself.
#
# The arguments go over whole, as JSON: on the command line of a program, Windows PowerShell 5.1
# would drop an empty one and the quotes inside one.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
param([string]$Workspace, [string]$SkillsFolder)

$ErrorActionPreference = 'Stop'
# Without uv, the installer says here what it would say first: that both locations are needed, or
# that uv is.
if (-not (Get-Command uv -CommandType Application -ErrorAction SilentlyContinue)) {
    if (-not $Workspace -or -not $SkillsFolder) {
        'Give both locations:', '  powershell -NoProfile -File install.ps1 -Workspace <folder> -SkillsFolder <folder>' | ForEach-Object { Write-Host $_ }
    }
    else {
        Write-Host 'The kit needs uv, which starts its Python tools, and this machine has none on its path. Nothing was installed.'
        Write-Host 'Install uv, or ask your IT team to, then run this installer again: https://docs.astral.sh/uv/'
    }
    exit 1
}
$env:PO_KIT_ARGS = ConvertTo-Json -Compress -InputObject @('-Workspace', $Workspace, '-SkillsFolder', $SkillsFolder)
& uv.exe run --no-project --quiet python -B (Join-Path $PSScriptRoot 'workspace-template\tools\install.py')
exit $LASTEXITCODE
