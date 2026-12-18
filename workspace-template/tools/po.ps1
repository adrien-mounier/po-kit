# The launcher: every command of the kit starts here, by its full path, from any folder.
#
#   powershell -NoProfile -File <workspace>\tools\po.ps1 <command> [arguments] [-DeferMorning]
#
# It runs the register tool of the workspace it sits in, and gives back the tool's output and exit
# code. It holds the operation lock of the workspace, state\operation.lock, for the length of the
# operation, so that two sessions never write at once: an operation started while another runs is
# refused and does nothing. The lock is the handle Windows holds on that file, not the file: a
# crash releases it, and the file left behind blocks nothing. A command the running operation
# starts itself carries the operation's token, PO_KIT_LOCK_TOKEN, and is let through.
#
# A save (apply, dayplan agree, dayplan progress) gets a save receipt, state\morning-update.json:
# started before the register tool runs, then verified against what the register and the day plan
# now hold. Once verified, the day page is written again by morning. -DeferMorning, during a
# review, saves and verifies now and leaves the page to the next morning. A page that cannot be
# written leaves the save as it is: morning, run again, writes it, and nothing is applied twice.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$lockPath = Join-Path $workspace 'state\operation.lock'
$model = Join-Path $PSScriptRoot 'morning\model.py'
$deferMorning = $args -contains '-DeferMorning'
$forward = @($args | Where-Object { $_ -ne '-DeferMorning' })
# The command and its first argument, past the clock the register tool takes anywhere; the clock
# goes on to the morning that follows a save.
$clock = @()
$words = @()
for ($i = 0; $i -lt $forward.Count; $i++) {
    if ($forward[$i] -in '-Now', '-Today' -and $i + 1 -lt $forward.Count) { $clock += $forward[$i], $forward[$i + 1]; $i++ }
    else { $words += $forward[$i] }
}
$command = "$($words | Select-Object -First 1)"
$isSave = $command -ceq 'apply' -or ($command -ceq 'dayplan' -and "$($words | Select-Object -Skip 1 -First 1)" -cin 'agree', 'progress')
if ($deferMorning -and -not $isSave) {
    Write-Host '-DeferMorning goes with a save only: apply, dayplan agree or dayplan progress. Nothing was done. To write the day page, run morning.'
    exit 1
}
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
    $receipt = $null
    if ($isSave) {
        $started = & uv.exe run --no-project python $model --workspace $workspace begin-update --operation $command
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'The save receipt could not be started. Nothing was done.'
            exit 1
        }
        $receipt = ($started -join "`n") | ConvertFrom-Json
    }
    & powershell.exe -NoProfile -NonInteractive -File (Join-Path $PSScriptRoot 'register.ps1') @forward
    $exitCode = $LASTEXITCODE
    if ($receipt) {
        $finish = @('finish-update', '--id', $receipt.id, '--code', $exitCode) + @(if ($deferMorning) { '--defer-render' })
        $finished = & uv.exe run --no-project python $model --workspace $workspace @finish
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'The command ran, but what it saved could not be verified. Look at state/morning-update.json and the last commit of the register before running it again.'
        }
        else {
            $finished = ($finished -join "`n") | ConvertFrom-Json
            if ($finished.render_deferred) {
                Write-Host 'Saved and verified. The day page is not written again yet: run morning before showing it as current.'
            }
            if ($finished.should_render) {
                & powershell.exe -NoProfile -NonInteractive -File (Join-Path $PSScriptRoot 'register.ps1') morning @clock
                if ($LASTEXITCODE -ne 0) {
                    & uv.exe run --no-project python $model --workspace $workspace render-failed | Out-Null
                    Write-Host 'The save holds, but the day page could not be written. Correct the cause above and run morning again; do not run the save again.'
                }
            }
        }
    }
    elseif ($command -ceq 'morning' -and $exitCode -ne 0) {
        & uv.exe run --no-project python $model --workspace $workspace render-failed | Out-Null
    }
}
finally {
    $env:PO_KIT_LOCK_TOKEN = $previousToken
    if ($lock) { $lock.Dispose() }
}
exit $exitCode
