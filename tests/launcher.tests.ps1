# The launcher and the one workspace: how a session opened in any folder finds the workspace and
# starts its commands, and the project folders a subject may be tied to. The launcher's own
# behaviour and its lock are tested in Python, in tests\test_launcher.py.

Test 'a workspace with no project folder listed runs as before: the setting is there, empty' {
    $ws = New-TestWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')

    Assert-Equal 0 @($settings.project_folders).Count 'project folders listed by default'
    Assert-True ($settings.PSObject.Properties.Name -contains 'project_folders') 'the setting is in the default settings'
    $run = Invoke-Register $ws check
    Assert-Equal 0 $run.ExitCode "exit code of check, with output: $($run.Output)"
}

Test 'a project folder listed is tied to exactly one subject; one tied to two, or listed without its one subject, is refused and nothing is done' {
    $ws = New-TestWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')

    $settings.project_folders = @(
        @{ folder = 'C:/projects/mobile-onboarding'; subject = 'mobile-onboarding' },
        @{ folder = 'C:/projects/credit-memo'; subject = 'credit-memo' },
        @{ folder = 'C:/projects/credit-memo/annex'; subject = 'credit-memo' })
    Write-Json (Join-Path $ws 'settings.json') $settings
    $run = Invoke-Register $ws check
    Assert-Equal 0 $run.ExitCode "exit code of check with one subject per folder, with output: $($run.Output)"

    $cases = @(
        @{ Why = 'the same folder, two subjects'; Says = "The project folder 'C:/projects/credit-memo' is tied to two subjects, branch-finder and credit-memo\."
           Folders = @(@{ folder = 'C:/projects/credit-memo'; subject = 'credit-memo' }, @{ folder = 'C:\projects\Credit-Memo\'; subject = 'branch-finder' }) },
        @{ Why = 'a folder under the folder of another subject'; Says = "The project folder 'C:/projects/credit-memo/branch' is tied to two subjects, credit-memo and branch-finder\."
           Folders = @(@{ folder = 'C:/projects/credit-memo'; subject = 'credit-memo' }, @{ folder = 'C:/projects/credit-memo/branch'; subject = 'branch-finder' }) },
        @{ Why = 'two subjects in one entry'; Says = 'Each project folder gives its folder and the one subject it is tied to'
           Folders = @(@{ folder = 'C:/projects/credit-memo'; subject = @('credit-memo', 'branch-finder') }) },
        @{ Why = 'no subject'; Says = 'Each project folder gives its folder and the one subject it is tied to'
           Folders = @(@{ folder = 'C:/projects/credit-memo' }) })
    foreach ($case in $cases) {
        $settings.project_folders = $case.Folders
        Write-Json (Join-Path $ws 'settings.json') $settings
        $before = Get-WorkspaceSnapshot $ws
        foreach ($command in 'check', 'preview', 'morning') {
            $run = Invoke-Register $ws $command
            Assert-Equal 1 $run.ExitCode "exit code of $command with $($case.Why), with output: $($run.Output)"
            Assert-Match $run.Output "$($case.Says).* Nothing was done\. It is project_folders in settings\.json\." "output of $command with $($case.Why)"
            Assert-Equal $before (Get-WorkspaceSnapshot $ws) "files of the workspace after $command with $($case.Why)"
        }
    }
}

Test 'the workspace rules tell the agent to start every command through the launcher, by its full path, from any folder' {
    $rules = Get-Content -LiteralPath (Join-Path $KitRoot 'workspace-template\AGENTS.md') -Raw -Encoding UTF8

    # With a forward slash, the command runs the same in a Unix-style shell, which eats a backslash.
    Assert-Match $rules 'Start every command through the launcher' 'the rule'
    Assert-Match $rules 'powershell -NoProfile -File <workspace>/tools/po\.ps1 <command>' 'how to call the launcher, in any shell'
    Assert-Match $rules 'when it says an operation is running, nothing was done' 'an operation refused'
    Assert-Match $rules 'During a daily review, `-DeferMorning` at the end of a save saves and verifies now and leaves the page to the next `morning`' 'a save whose page waits'
    Assert-Match $rules 'the save holds but the day page could not be written, correct the cause it gives and run `morning` again; never run the save again' 'a page that could not be written'
    Assert-Match $rules '`morningview start` shows the day page through a small server on this machine' 'the local view'
    Assert-Match $rules '`project_folders`: .*\[\{ "folder": "[^"]+", "subject": "[^"]+" \}\]`, empty by default' 'how the settings list the project folders'
}

Test 'the workspace resolution says how a session opened in any folder finds the workspace, starts its commands and keeps to the subject of a project folder' {
    $resolution = Get-Content -LiteralPath (Join-Path $KitRoot 'routines\po-kit-workspace-resolution.md') -Raw -Encoding UTF8

    Assert-Match $resolution 'whatever folder the session was opened in' 'any folder'
    Assert-Match $resolution 'the path the PO gave you' 'a path the PO gives'
    Assert-Match $resolution 'the agent instructions a project folder keeps' 'a path a project folder gives'
    Assert-Match $resolution 'then each folder above it' 'the folders above'
    Assert-Match $resolution 'powershell -NoProfile -File <workspace>/tools/po\.ps1 <command>' 'the launcher'
    Assert-Match $resolution '`project_folders`.*you write to the register about that subject only' 'a project session keeps to its subject'
    Assert-True ($resolution -notmatch '(?i)parent folder|configuration of a parent') 'the resolution still relies on a parent folder'
}
