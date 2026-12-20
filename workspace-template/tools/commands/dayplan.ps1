# Preview/agreement and activity capture are separate from operational register records.
# The workspace's launcher, tools/po.ps1, owns the operation lock.
Assert-RegisterCommitted
& uv.exe run --no-project python (Join-Path $Tools 'morning/model.py') --workspace $Workspace --at $Now @Arguments
if ($LASTEXITCODE -ne 0) { $script:ExitCode = $LASTEXITCODE }
