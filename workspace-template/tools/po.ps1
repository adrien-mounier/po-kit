# The launcher: every command of the kit starts here, by its full path, from any folder.
#
#   powershell -NoProfile -File <workspace>\tools\po.ps1 <command> [arguments]
#
# It runs the register tool of the workspace it sits in, and gives back the tool's output and exit
# code. It holds the operation lock of the workspace, state\operation.lock, for the length of the
# operation, so that two sessions never write at once: an operation started while another runs is
# refused and does nothing. The lock is the handle Windows holds on that file, not the file: a
# crash releases it, and the file left behind blocks nothing. A command the running operation
# starts itself carries the operation's token, PO_KIT_LOCK_TOKEN, and is let through.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$lockPath = Join-Path $workspace 'state\operation.lock'
$lock = $null
$previousToken = $env:PO_KIT_LOCK_TOKEN
$exitCode = 1
try {
    try {
        # ponytail: a Windows file share lock. A lock other systems release on a crash too
        # replaces it when the kit leaves Windows PowerShell.
        $lock = [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::Read)
    }
    catch [IO.IOException] {
        # 32 and 33: the file is held by another operation. Any other failure is not a lock held.
        if (($_.Exception.HResult -band 0xFFFF) -notin 32, 33) { throw }
        # Read sharing the writing the holder does, or the holder's handle refuses the read.
        $holder = try {
            $reader = New-Object IO.StreamReader ([IO.File]::Open($lockPath, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite))
            try { $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
        } catch { $null }
        if (-not $env:PO_KIT_LOCK_TOKEN -or $holder.token -cne $env:PO_KIT_LOCK_TOKEN) {
            Write-Host 'A PO Kit operation is running on this workspace. Nothing was done. Run the command again once it has ended.'
            exit 1
        }
    }
    if ($lock) {
        $token = [Guid]::NewGuid().ToString('N')
        $bytes = [Text.Encoding]::ASCII.GetBytes((@{ token = $token; pid = $PID } | ConvertTo-Json -Compress))
        $lock.SetLength(0)
        $lock.Write($bytes, 0, $bytes.Length)
        $lock.Flush()
        $env:PO_KIT_LOCK_TOKEN = $token
    }
    # The register tool runs inside the operation: what must happen in the same operation, before
    # or after it, goes around this call.
    & powershell.exe -NoProfile -NonInteractive -File (Join-Path $PSScriptRoot 'register.ps1') @args
    $exitCode = $LASTEXITCODE
}
finally {
    $env:PO_KIT_LOCK_TOKEN = $previousToken
    if ($lock) { $lock.Dispose() }
}
exit $exitCode
