# Two protections around the register: it refuses outside edits, and it is pushed to the backup.

function New-WorkspaceWithSubject {
    # A workspace whose register holds one committed subject, and where a new proposal is pending.
    $ws = New-TestWorkspace
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }
    $applied = Invoke-Register $ws apply
    Set-Proposal $ws @{ operations = @(New-SubjectOperation @{ title = 'Branch appointment booking' }) }
    $ws
}

function Assert-RefusedForOutsideEdits([string]$Workspace, [string[]]$Files) {
    # preview and apply must both refuse to run: every file listed and no other, a failure exit
    # code, no file written and no commit made.
    $before = Get-WorkspaceSnapshot $Workspace
    $head = git -C $Workspace rev-parse HEAD
    foreach ($command in 'preview', 'apply') {
        $run = Invoke-Register $Workspace $command
        Assert-Equal 1 $run.ExitCode "exit code of $command, with output: $($run.Output)"
        foreach ($file in $Files) { Assert-Match $run.Output ('(?m)^- ' + [regex]::Escape($file) + '$') "file listed by $command" }
        Assert-Equal $Files.Count @($run.Output -split "`n" | Where-Object { $_ -like '- *' }).Count "number of files listed by $command, with output: $($run.Output)"
        Assert-Equal $before (Get-WorkspaceSnapshot $Workspace) "files of the workspace after $command"
        Assert-Equal $head (git -C $Workspace rev-parse HEAD) "last commit after $command"
    }
}

Test 'preview and apply refuse to run when a record was modified outside the register tool, and list it' {
    $ws = New-WorkspaceWithSubject
    $record = Join-Path $ws 'register\subjects\mobile-onboarding.json'
    [IO.File]::WriteAllText($record, [IO.File]::ReadAllText($record).Replace('"now"', '"later"'))

    Assert-RefusedForOutsideEdits $ws @('modified: register/subjects/mobile-onboarding.json')
}

Test 'a record added or deleted outside the register tool is refused the same way, each file named with what happened to it' {
    $ws = New-WorkspaceWithSubject
    Remove-Item (Join-Path $ws 'register\subjects\mobile-onboarding.json')
    New-Item -ItemType Directory -Path (Join-Path $ws 'register\commitments\2026') | Out-Null
    [IO.File]::WriteAllText((Join-Path $ws 'register\commitments\2026\2026-001.json'), '{}')
    [IO.File]::WriteAllText((Join-Path $ws 'register\commitments\2026\2026-002.json'), '{}')

    Assert-RefusedForOutsideEdits $ws @(
        'deleted: register/subjects/mobile-onboarding.json',
        'added: register/commitments/2026/2026-001.json',
        'added: register/commitments/2026/2026-002.json'
    )
}

Test 'differences outside the register, such as a new inbox note or a pending proposal, do not cause the refusal' {
    $ws = New-WorkspaceWithSubject
    [IO.File]::WriteAllText((Join-Path $ws 'inbox\call-with-the-tech-lead.md'), 'The tech lead confirms the release date on Friday.')
    [IO.File]::AppendAllText((Join-Path $ws 'settings.json'), "`n")
    Remove-Item (Join-Path $ws 'views\weekly\.gitkeep')

    foreach ($command in 'preview', 'apply') {
        $run = Invoke-Register $ws $command
        Assert-Equal 0 $run.ExitCode "exit code of $command, with output: $($run.Output)"
    }
    Assert-True (Test-Path (Join-Path $ws 'register\subjects\branch-appointment-booking.json')) 'the proposal was not applied'
}

Test 'after apply, the commit is pushed to the backup when the workspace has a remote' {
    $ws = New-TestWorkspace
    # The backup is a local folder: no network is needed.
    $backup = Join-Path $TestRoot ('backup-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    git init -q --bare $backup
    git -C $ws remote add backup $backup
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }

    $run = Invoke-Register $ws apply

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal (git -C $ws rev-parse HEAD) (git --git-dir $backup rev-parse refs/heads/main) 'last commit of the backup'
    $pushed = @(git --git-dir $backup show --name-only --format= refs/heads/main)
    Assert-True ($pushed -contains 'register/subjects/mobile-onboarding.json') "the last commit of the backup holds: $pushed"
    Assert-Match $run.Output "Pushed to 'backup'" 'output'
}

Test 'the push to the backup cannot wait for a password: git and its credential manager are told not to ask' {
    $ws = New-TestWorkspace
    $backup = Join-Path $TestRoot ('backup-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    git init -q --bare $backup
    git -C $ws remote add backup $backup
    # The hook that git runs before a push writes down what the push was told.
    [IO.File]::WriteAllText((Join-Path $ws '.git\hooks\pre-push'), "#!/bin/sh`necho `"`$GIT_TERMINAL_PROMPT `$GCM_INTERACTIVE`" > .git/told-to-the-push.txt`n")
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }

    # On a machine that lets them ask.
    $terminal, $manager = $env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE
    $env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE = '1', 'always'
    try { $run = Invoke-Register $ws apply } finally { $env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE = $terminal, $manager }

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output "Pushed to 'backup'" 'output'
    Assert-Equal '0 never' "$(Get-Content -LiteralPath (Join-Path $ws '.git\told-to-the-push.txt'))".Trim() 'whether git may ask in the terminal, and its credential manager in a window'
}

Test 'apply commits the settings and the connections with the rest, so that a change to them reaches the backup' {
    $ws = New-TestWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.sponsor.name = 'The sponsor'
    Write-Json (Join-Path $ws 'settings.json') $settings
    # A collect writes there what the verification of a connector gave.
    $connections = Read-Json (Join-Path $ws 'connections.json')
    $connections.tracker = @{ mode = 'connector'; connector = 'Example Bank tracker'; verified = @{ result = 'ok'; on = '2026-03-02' } }
    Write-Json (Join-Path $ws 'connections.json') $connections
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }

    $run = Invoke-Register $ws apply

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $committed = @(git -C $ws show --name-only --format= HEAD)
    foreach ($file in 'settings.json', 'connections.json') { Assert-True ($committed -contains $file) "the last commit lacks $file; it holds: $($committed -join ', ')" }
    Assert-Equal '' (@(git -C $ws status --porcelain) -join ' ') 'changes left out of the commit'
}

Test 'with no remote, apply does not try to push and says so without alarm' {
    $ws = New-TestWorkspace
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }

    $run = Invoke-Register $ws apply

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^Not pushed: the workspace has no remote\.$' 'output'
    # The summary of the check counts errors and warnings: it is not about the push.
    $said = @($run.Output -split "`n" | Where-Object { $_ -notlike 'Check: *' }) -join "`n"
    Assert-True ($said -notmatch '(?i)warning|fail|fatal|error') "the output is alarming: $said"
}

Test 'when the push fails, apply warns and still succeeds: the commit exists in the workspace' {
    $ws = New-TestWorkspace
    git -C $ws remote add backup (Join-Path $TestRoot 'backup-that-does-not-exist')
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }

    $run = Invoke-Register $ws apply

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output "(?m)^Warning: the push to 'backup' failed" 'output'
    $committed = @(git -C $ws show --name-only --format= HEAD)
    Assert-True ($committed -contains 'register/subjects/mobile-onboarding.json') "the last commit holds: $committed"
    Assert-True (-not (Test-Path (Join-Path $ws 'state\proposal.json'))) 'the proposal is still pending'
    Assert-Equal '' (@(git -C $ws status --porcelain) -join ' ') 'changes left out of the commit'
}
