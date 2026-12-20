# weekly prepare <since> | write | verify <date> [--historical]
# The existing export, synthesis templates and generic verify retain their behavior.
$action = "$($Arguments | Select-Object -First 1)"
$tool = Join-Path $Tools 'weekly\tool.py'
if ($action -ceq 'prepare') {
    Assert-RegisterCommitted
    $since = "$($Arguments | Select-Object -Skip 1 -First 1)"
    if (-not $since) { Stop-Run 'weekly prepare takes the start date supplied by the previous weekly or the PO.' }
    $context = Get-WeeklyContext $since
    $path = Join-Path $Workspace 'state\weekly-context.json'
    Write-JsonFile $path $context
    try { & uv.exe run --no-project python $tool --workspace $Workspace prepare --context $path --since $since; $result = $LASTEXITCODE }
    finally { if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path } }
    if ($result) { Stop-Run 'Weekly preparation failed. Correct the reported input and prepare again.' }
} elseif ($action -ceq 'write') {
    # On any refusal, remove a bundle labelled current; retain it only in the recovery archive.
    $path = Join-Path $Workspace "views\weekly\$Today.md"
    try {
        Assert-RegisterCommitted
        if (-not (Test-Path -LiteralPath $path)) { throw 'Write and verify the original synthesis first.' }
        $problems = @(Test-View ([IO.File]::ReadAllText($path)) -RequireCurrent)
        if ($problems) { throw ($problems -join ' ') }
    } catch {
        & uv.exe run --no-project python $tool --workspace $Workspace invalidate $Today 'Original synthesis or current register verification failed.'
        Stop-Run "Weekly not verified: $($_.Exception.Message)"
    }
    & uv.exe run --no-project python $tool --workspace $Workspace write --date $Today
    if ($LASTEXITCODE) { Stop-Run 'Weekly write refused. Fix the register or input, prepare again, and regenerate both pages.' }
} elseif ($action -ceq 'verify') {
    $date = "$($Arguments | Select-Object -Skip 1 -First 1)"
    if (-not $date) { Stop-Run 'weekly verify takes the date of a generated bundle.' }
    $flags = @($(if ($Arguments -ccontains '--historical') { '--historical' }))
    & uv.exe run --no-project python $tool --workspace $Workspace verify $date @flags
    if ($LASTEXITCODE) { Stop-Run 'Weekly bundle not verified.' }
} elseif ($action -ceq 'invalidate') {
    $date = "$($Arguments | Select-Object -Skip 1 -First 1)"
    if (-not $date) { $date = $Today }
    & uv.exe run --no-project python $tool --workspace $Workspace invalidate $date 'Weekly verification failed; recover only from the archive.'
    if ($LASTEXITCODE) { Stop-Run 'Weekly invalidation failed.' }
} else { Stop-Run 'weekly prepare <since> | weekly write | weekly verify <date> [--historical] | weekly invalidate [date]' }
