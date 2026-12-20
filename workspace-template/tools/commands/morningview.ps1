# Explicit local view startup only; this runner serves generated views and save receipts.
$action = if ($Arguments.Count -eq 1) { "$($Arguments[0])" } else { 'status' }
if ($action -cnotin @('start', 'status', 'stop')) { Stop-Run 'Use morningview start, status or stop.' }
& uv.exe run --no-project python (Join-Path $Tools 'morning/runtime.py') --workspace $Workspace $action
if ($LASTEXITCODE -ne 0) { $script:ExitCode = $LASTEXITCODE }
