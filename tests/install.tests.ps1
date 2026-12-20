# One command installs or updates the kit without touching data.
#
# Every test installs into temporary folders, given explicitly: the installer has no default
# location, so a test cannot reach the machine's real skills folder or a real workspace.

# The installer commits as whoever git knows on the machine. A test machine may know nobody.
$env:GIT_AUTHOR_NAME = $env:GIT_COMMITTER_NAME = 'PO Kit tests'
$env:GIT_AUTHOR_EMAIL = $env:GIT_COMMITTER_EMAIL = 'tests@example.com'

function New-InstallTarget {
    # Where a test installs: a workspace location and a skills folder, neither created yet.
    # The spaces are deliberate: the PO's own folders often hold one.
    $root = Join-Path $TestRoot ('install ' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    @{ Workspace = Join-Path $root 'Example Bank workspace'; Skills = Join-Path $root 'agent skills' }
}

function New-TestKit {
    # A clone of the kit as a machine holds it: what the installer needs, under version control.
    # A test changes it at will, and saves it as a version before installing from it.
    $kit = Join-Path $TestRoot ('kit-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $kit -Force | Out-Null
    foreach ($part in 'install.ps1', 'workspace-template', 'routines') { Copy-Item (Join-Path $KitRoot $part) $kit -Recurse }
    git -C $kit init -q
    git -C $kit config core.autocrlf false
    $kit
}

function Save-TestKit([string]$Kit, [string]$Version) {
    # Commits the kit as it stands and tags it with its version.
    git -C $Kit add -A
    git -C $Kit commit -q --allow-empty -m "Version $Version"
    git -C $Kit tag $Version
}

function Set-TestFile([string]$Path, [string]$Text) {
    # Writes a file as UTF-8 without a byte order mark, creating its folder.
    New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
    [IO.File]::WriteAllText($Path, $Text, $Utf8)
}

function Invoke-Install([string]$Kit) {
    # Runs the installer of a kit once: Invoke-Install $kit -Workspace $folder -SkillsFolder $folder
    # Returns its output (standard output and errors together) and its exit code.
    $ErrorActionPreference = 'Continue'
    $lines = & powershell.exe -NoProfile -File (Join-Path $Kit 'install.ps1') @args 2>&1 | ForEach-Object { "$_" }
    @{ Output = ($lines -join "`n"); ExitCode = $LASTEXITCODE }
}

function Get-ToolsSnapshot([string]$Folder) {
    # The register tool and the record definitions under a folder, without the recorded kit version.
    (@((Get-WorkspaceSnapshot $Folder) -split "`n") -notlike '\kit-version.txt *') -join "`n"
}

function Get-RoutineSnapshot([string]$Folder) {
    # The files of a routine under a folder, without the mark the installer leaves in what it installs.
    (@((Get-WorkspaceSnapshot $Folder) -split "`n") -notlike '\installed-by-po-kit.txt *') -join "`n"
}

function Get-DataSnapshot([string]$Workspace) {
    # Every file of the workspace that the kit does not own, with its content hash.
    (@((Get-WorkspaceSnapshot $Workspace) -split "`n") -notmatch '^\\(tools\\|AGENTS\.md |CLAUDE\.md |\.gitignore )') -join "`n"
}

function New-UpdatedWorkspace {
    # The story of an update: version 1 of the kit is installed, the workspace fills up over weeks
    # of use, the kit moves to version 2, and the installer is run again.
    $kit = New-TestKit
    Set-TestFile (Join-Path $kit 'workspace-template\tools\commands\retired.ps1') "# retired: a command that version 2 drops.`n"
    Set-TestFile (Join-Path $kit 'routines\collect\SKILL.md') "# Collect, version 1`n"
    Set-TestFile (Join-Path $kit 'routines\collect\reference\retired.md') "A reference that version 2 drops.`n"
    Set-TestFile (Join-Path $kit 'workspace-template\tools\weekly\retired.js') "// retired: a file of the weekly layer that version 2 drops.`n"
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget
    $ws = $to.Workspace
    $first = Invoke-Install $kit -Workspace $ws -SkillsFolder $to.Skills
    if ($first.ExitCode -ne 0) { throw "version 1 did not install: $($first.Output)" }

    # Saved in the history of the workspace, as the register tool saves what it writes.
    $steering = "Comit$([char]0xE9) de pilotage"
    Set-TestFile (Join-Path $ws 'register\subjects\mobile-onboarding.json') "{`r`n  `"id`": `"mobile-onboarding`",`r`n  `"title`": `"Mobile onboarding`"`r`n}`r`n"
    Set-TestFile (Join-Path $ws 'register\commitments\2026\2026-001.json') "{ `"id`": `"2026-001`", `"title`": `"Present the demo to the $steering`" }`n"
    Set-TestFile (Join-Path $ws 'inbox\done\2026-02\2026-02-27 tech lead.md') "The tech lead will present the demo.`n"
    Set-TestFile (Join-Path $ws 'views\portfolio.md') "# Portfolio view`r`n"
    Set-TestFile (Join-Path $ws 'views\check-report.md') "# Check report`n"
    Set-TestFile (Join-Path $ws 'views\weekly\2026-03-02.md') "# Weekly synthesis`n"
    Set-TestFile (Join-Path $ws 'state\last-collect.json') "{ `"notes`": `"2026-03-02T08:00:00+01:00`" }`n"
    Set-TestFile (Join-Path $ws 'state\unclassified.md') "- A mail about the opening hours of a branch.`n"
    Set-TestFile (Join-Path $ws 'templates\intake-en.md') "# Use case request {title} [{id}]`n"
    # What the layers of the work machine write: the day page, the day plan, the weekly
    # presentation, the daily review, capture and the source set-up. Some of it git ignores.
    foreach ($file in 'views\morning.html', 'views\weekly\2026-03-02\presentation.html', 'views\weekly\2026-03-02\notes.html',
        'views\weekly\2026-03-02\manifest.json', 'state\weekly-preparations\run-1.json', 'state\day-plan.json', 'state\day-progress.json',
        'state\morning-view.json', 'state\morning-update.json', 'state\daily-review.json', 'state\daily-review-history.jsonl',
        'state\daily-review\review-1\summary.json', 'state\capture-draft.json', 'state\chat-map.json', 'state\source-readiness.json',
        'state\operation.lock') {
        Set-TestFile (Join-Path $ws $file) "Written by the PO's use of $file.`n"
    }
    # A line the PO added to the workspace's .gitignore, and a file it keeps out of the history.
    [IO.File]::AppendAllText((Join-Path $ws '.gitignore'), "state/po-scratch/`n")
    Set-TestFile (Join-Path $ws 'state\po-scratch\draft.txt') "A draft the PO keeps out of the history.`n"
    git -C $ws add -A
    git -C $ws commit -q -m 'Apply proposal: 2 operation(s)'

    # Not saved yet: a note to collect, a pending proposal, and what the PO edited by hand.
    Set-TestFile (Join-Path $ws "inbox\2026-03-03 $steering.md") "The sponsor wants the demo moved to April.`r`n"
    Set-Proposal $ws @{ operations = @(New-SubjectOperation) }
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.gates = @('architecture review')
    $settings.sponsor.name = 'The sponsor'
    Write-Json (Join-Path $ws 'settings.json') $settings
    $connections = Read-Json (Join-Path $ws 'connections.json')
    $connections.mail = @{ mode = 'folder'; folder = 'mail-export' }
    Write-Json (Join-Path $ws 'connections.json') $connections

    # Version 2 of the kit changes the register tool, the rules, the routines and a default setting.
    $template = Join-Path $kit 'workspace-template'
    [IO.File]::AppendAllText((Join-Path $template 'tools\register.ps1'), "# Changed by version 2.`r`n")
    Set-TestFile (Join-Path $template 'tools\commands\added.ps1') "# added: a command that version 2 brings.`n"
    Remove-Item (Join-Path $template 'tools\commands\retired.ps1')
    [IO.File]::AppendAllText((Join-Path $template 'AGENTS.md'), "`nA rule added by version 2.`n")
    [IO.File]::AppendAllText((Join-Path $template '.gitignore'), "state/added-by-version-2.tmp`n")
    $defaults = Read-Json (Join-Path $template 'settings.json')
    $defaults.per_source_cap = 80
    Write-Json (Join-Path $template 'settings.json') $defaults
    Set-TestFile (Join-Path $kit 'routines\collect\SKILL.md') "# Collect, version 2`n"
    Remove-Item (Join-Path $kit 'routines\collect\reference') -Recurse
    Set-TestFile (Join-Path $kit 'routines\weekly-synthesis\SKILL.md') "# Weekly synthesis`n"
    # And the layers of the work machine: their tools, routines and references.
    foreach ($file in 'tools\po.ps1', 'tools\review.py', 'tools\morning\render.py', 'tools\weekly\model.py', 'tools\source_readiness.py') {
        [IO.File]::AppendAllText((Join-Path $template $file), "# Changed by version 2.`n")
    }
    Remove-Item (Join-Path $template 'tools\weekly\retired.js')
    foreach ($file in 'daily\SKILL.md', 'capture\SKILL.md', 'context\SKILL.md', 'po-kit-day-preparation.md') {
        [IO.File]::AppendAllText((Join-Path $kit "routines\$file"), "`nChanged by version 2.`n")
    }
    Save-TestKit $kit 'v2'

    $story = @{
        Kit = $kit; Workspace = $ws; Skills = $to.Skills
        DataBefore = Get-DataSnapshot $ws; StatusBefore = "$(git -C $ws status --porcelain)"
    }
    $story.Run = Invoke-Install $kit -Workspace $ws -SkillsFolder $to.Skills
    $story
}

Test 'one command creates a workspace with the full layout, under version control, with a first commit' {
    $to = New-InstallTarget

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    foreach ($folder in 'inbox\done', 'register\subjects', 'register\commitments', 'register\decisions', 'register\risks',
        'views\weekly', 'state', 'tools') {
        Assert-True (Test-Path (Join-Path $to.Workspace $folder) -PathType Container) "the workspace lacks the folder $folder"
    }
    foreach ($file in 'AGENTS.md', 'settings.json', 'connections.json', 'tools\register.ps1') {
        Assert-True (Test-Path (Join-Path $to.Workspace $file) -PathType Leaf) "the workspace lacks the file $file"
    }
    Assert-True (Test-Path (Join-Path $to.Workspace '.git')) 'the workspace is not under version control'
    Assert-Equal 1 @(git -C $to.Workspace log --format=%H).Count 'commits of a new workspace'
    Assert-Equal '' "$(git -C $to.Workspace status --porcelain)" 'files left out of the first commit'
    Assert-Match $run.Output 'The register tool runs on this machine' 'what the installer says of its last step'
    Assert-Match $run.Output 'The Python tools run on this machine' 'what the installer says of its last step'
}

Test 'the installation ends by running a Python tool of the kit once, and stops when it does not run' {
    $kit = New-TestKit
    Set-TestFile (Join-Path $kit 'workspace-template\tools\morning\model.py') "import sys`nsys.exit('The day plan cannot be read on purpose.')`n"
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'The Python tools of the kit do not run on this machine' 'reason given'
    Assert-Match $run.Output 'The day plan cannot be read on purpose' 'what the Python tool said'
    Assert-True ($run.Output -notmatch 'The Python tools run on this machine') 'the installer says the Python tools run'
}

Test 'the workspace rules come from the kit and state the five rules and how to call the register tool; the companion file imports them' {
    $to = New-InstallTarget

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    $installed = Join-Path $to.Workspace 'AGENTS.md'
    Assert-Equal (Get-FileHash (Join-Path $KitRoot 'workspace-template\AGENTS.md')).Hash (Get-FileHash $installed).Hash "the rules file against the kit's"
    $rules = Get-Content -LiteralPath $installed -Raw -Encoding UTF8
    Assert-Match $rules 'only writer of `register/` and `views/`' 'rule: the register tool alone writes the register and the views'
    Assert-Match $rules 'updated, superseded or closed, never deleted' 'rule: records are never deleted'
    Assert-Match $rules 'send nothing and modify nothing' 'rule: nothing is sent, no source is modified'
    Assert-Match $rules 'Outside this workspace you write only a mail draft and, in the tracker, a change the PO approved' 'rule: a mail draft and an approved change to the tracker are the only writes outside the workspace'
    Assert-Match $rules 'performance or career' "rule: no notes about people's performance or career"
    Assert-Match $rules '`reported`' 'rule: a stated position is reported'
    Assert-Match $rules '`hypothesis`' 'rule: a reading of motives is a hypothesis'
    # With a forward slash, the command runs the same in a Unix-style shell, which eats a backslash.
    Assert-Match $rules 'powershell -NoProfile -File <workspace>/tools/po\.ps1 <command>' 'how to call the register tool, through the launcher, in any shell'

    $companion = Get-Content -LiteralPath (Join-Path $to.Workspace 'CLAUDE.md') -Raw -Encoding UTF8
    Assert-Equal '@AGENTS.md' $companion.Trim() 'companion file'
}

Test 'the register tool and the record definitions are copied into the workspace, which records the kit version' {
    $kit = New-TestKit
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $tools = Join-Path $to.Workspace 'tools'
    Assert-Equal (Get-ToolsSnapshot (Join-Path $kit 'workspace-template\tools')) (Get-ToolsSnapshot $tools) 'files under tools'
    Assert-True (Test-Path (Join-Path $tools 'definitions\subject.json')) 'the record definition of a subject is missing'
    $version = [IO.File]::ReadAllBytes((Join-Path $tools 'kit-version.txt'))
    Assert-Equal 'v1' $Utf8.GetString($version).Trim() 'kit version recorded'
    Assert-True ($version[0] -ne 0xEF) 'the recorded version starts with a byte order mark'
    Assert-Match "$(git -C $to.Workspace log -1 --format=%s)" 'v1' 'first commit'

    Set-Proposal $to.Workspace @{ operations = @(New-SubjectOperation) }
    $preview = Invoke-Register $to.Workspace preview
    Assert-Equal 0 $preview.ExitCode "exit code of the installed register tool, with output: $($preview.Output)"
    Assert-Match $preview.Output 'Mobile onboarding' 'preview by the installed register tool'
}

Test 'every routine of the kit is copied into the skills folder given, beside the skills already there' {
    $kit = New-TestKit
    foreach ($routine in 'collect', 'weekly-synthesis') {
        Set-TestFile (Join-Path $kit "routines\$routine\SKILL.md") "# $routine`n"
        Set-TestFile (Join-Path $kit "routines\$routine\reference\blocks.md") "Reference of $routine.`n"
    }
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget
    $own = Join-Path $to.Skills 'a-skill-of-the-po'
    Set-TestFile (Join-Path $own 'SKILL.md') "# Mine`n"
    $before = Get-WorkspaceSnapshot $own

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    # The two routines of this test, and those the kit already ships.
    $routines = @(Get-ChildItem (Join-Path $kit 'routines') -Directory | ForEach-Object { $_.Name })
    Assert-True ($routines -contains 'collect' -and $routines -contains 'weekly-synthesis') "the kit of this test lacks its routines: $routines"
    foreach ($routine in $routines) {
        Assert-True (Test-Path (Join-Path $to.Skills $routine)) "the routine $routine was not copied"
        Assert-Equal (Get-WorkspaceSnapshot (Join-Path $kit "routines\$routine")) (Get-RoutineSnapshot (Join-Path $to.Skills $routine)) "files of the routine $routine"
        Assert-True (Test-Path (Join-Path $to.Skills "$routine\installed-by-po-kit.txt")) "the routine $routine does not carry the mark of the installer"
    }
    Assert-Equal $before (Get-WorkspaceSnapshot $own) "the PO's own skill"
    $references = @(Get-ChildItem (Join-Path $kit 'routines') -File | ForEach-Object { $_.Name })
    Assert-Equal ((@('a-skill-of-the-po') + $references + $routines | Sort-Object) -join ' ') ((Get-ChildItem $to.Skills -Force | Sort-Object Name | ForEach-Object { $_.Name }) -join ' ') 'content of the skills folder'
}

Test 'a reference file added beside the routines is installed in the skills folder, with no change to the installer' {
    $kit = New-TestKit
    Set-TestFile (Join-Path $kit 'routines\po-kit-day-plan.md') "# The day plan, shared by the routines`n"
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    foreach ($reference in 'po-kit-day-plan.md', 'po-kit-workspace-resolution.md') {
        $installed = Join-Path $to.Skills $reference
        Assert-True (Test-Path -LiteralPath $installed -PathType Leaf) "the reference $reference was not installed"
        Assert-Equal (Get-FileHash (Join-Path $kit "routines\$reference")).Hash (Get-FileHash $installed).Hash "the reference $reference against the kit's"
    }
}

Test 'a folder of the skills folder that carries the name of a routine and was not installed by the kit is left as it is: the installer names it and changes nothing' {
    $to = New-InstallTarget
    $own = Join-Path $to.Skills 'weekly'
    Set-TestFile (Join-Path $own 'SKILL.md') "# The weekly routine the PO wrote`n"
    Set-TestFile (Join-Path $own 'notes\my template.md') "Mine.`n"
    $before = Get-WorkspaceSnapshot $to.Skills

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output ([regex]::Escape($own)) 'the folder named'
    Assert-Match $run.Output 'Nothing was installed' 'what the PO is told'
    Assert-Equal $before (Get-WorkspaceSnapshot $to.Skills) 'files of the skills folder'
    Assert-True (-not (Test-Path $to.Workspace)) 'a workspace was created'

    # Once the PO has moved the folder away, the kit installs its routine, and replaces it at the next run.
    Rename-Item $own 'my-weekly'
    foreach ($time in 'first', 'second') {
        $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills
        Assert-Equal 0 $run.ExitCode "exit code of the $time run once the folder is moved away, with output: $($run.Output)"
    }
    Assert-Equal (Get-FileHash (Join-Path $KitRoot 'routines\weekly\SKILL.md')).Hash (Get-FileHash (Join-Path $to.Skills 'weekly\SKILL.md')).Hash "the routine installed against the kit's"
    Assert-True (Test-Path (Join-Path $to.Skills 'my-weekly\notes\my template.md')) "the PO's own folder was touched"
}

Test 'a clone of the workspace keeps every file as it was written, whatever the line-ending setting of the machine that clones it' {
    $to = New-InstallTarget
    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills
    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $ws = $to.Workspace
    Set-TestFile (Join-Path $ws 'inbox\done\2026-03\call with the sponsor.md') "The sponsor asks for a date.`nNo date is confirmed.`n"
    Set-TestFile (Join-Path $ws 'inbox\done\2026-03\call with the tech lead.md') "The tech lead confirms the release date.`r`nThe demo is on Friday.`r`n"
    git -C $ws add -A
    git -C $ws commit -q -m 'Two notes filed'

    $clone = Join-Path (Split-Path -Parent $ws) 'clone of the workspace'
    git clone -q -c core.autocrlf=true $ws $clone

    Assert-Equal (Get-WorkspaceSnapshot $ws) (Get-WorkspaceSnapshot $clone) 'files of the clone'
}

Test 'an update leaves records, inbox notes, views, state, settings, connections and the organisation''s templates byte-identical, and replaces the kit-owned files' {
    $story = New-UpdatedWorkspace

    Assert-Equal 0 $story.Run.ExitCode "exit code, with output: $($story.Run.Output)"
    foreach ($file in 'register\subjects\mobile-onboarding.json', 'register\commitments\2026\2026-001.json', 'inbox\2026-03-03',
        'inbox\done\2026-02\2026-02-27', 'views\portfolio.md', 'views\weekly\2026-03-02.md', 'state\proposal.json',
        'state\last-collect.json', 'settings.json', 'connections.json', 'templates\intake-en.md') {
        Assert-Match $story.DataBefore ([regex]::Escape("\$file")) 'files compared before and after the update'
    }
    Assert-Equal $story.DataBefore (Get-DataSnapshot $story.Workspace) 'files the kit does not own'

    $template = Join-Path $story.Kit 'workspace-template'
    Assert-Equal (Get-ToolsSnapshot (Join-Path $template 'tools')) (Get-ToolsSnapshot (Join-Path $story.Workspace 'tools')) 'files under tools'
    foreach ($file in 'AGENTS.md', 'CLAUDE.md') {
        Assert-Equal (Get-FileHash (Join-Path $template $file)).Hash (Get-FileHash (Join-Path $story.Workspace $file)).Hash "$file against the kit's"
    }
    Assert-Equal 'v2' (Get-Content -LiteralPath (Join-Path $story.Workspace 'tools\kit-version.txt') -Raw).Trim() 'kit version recorded'
    Assert-Equal (Get-WorkspaceSnapshot (Join-Path $story.Kit 'routines\collect')) (Get-RoutineSnapshot (Join-Path $story.Skills 'collect')) 'files of the routine collect'
    Assert-True (Test-Path (Join-Path $story.Skills 'weekly-synthesis\SKILL.md')) 'the routine that version 2 brings was not copied'
}

Test 'an update keeps every line the PO added to the workspace''s .gitignore and adds once each line of the kit''s it lacks; an update that brings nothing new changes nothing' {
    $story = New-UpdatedWorkspace
    $ws = $story.Workspace
    $ignore = Join-Path $ws '.gitignore'

    Assert-Equal 0 $story.Run.ExitCode "exit code, with output: $($story.Run.Output)"
    $lines = @([IO.File]::ReadAllLines($ignore))
    Assert-True ($lines -ccontains 'state/po-scratch/') "the PO's line is lost: $($lines -join ' | ')"
    & git -C $ws check-ignore -q 'state/po-scratch/draft.txt'
    Assert-Equal 0 $LASTEXITCODE 'git ignores what the PO kept out of the history'
    foreach ($line in [IO.File]::ReadAllLines((Join-Path $story.Kit 'workspace-template\.gitignore'))) {
        Assert-Equal 1 @($lines -ceq $line).Count "times the kit's line $line is in the workspace's .gitignore"
    }

    $hash, $head = (Get-FileHash $ignore).Hash, "$(git -C $ws rev-parse HEAD)"
    $again = Invoke-Install $story.Kit -Workspace $ws -SkillsFolder $story.Skills
    Assert-Equal 0 $again.ExitCode "exit code of the second update, with output: $($again.Output)"
    Assert-Equal $hash (Get-FileHash $ignore).Hash 'the .gitignore after an update that brings nothing new'
    Assert-Equal $head "$(git -C $ws rev-parse HEAD)" 'commits of an update that brings nothing new'
}

Test 'an update replaces the layers of the work machine as it replaces the others, their tools, routines and references, and leaves what they wrote as it was' {
    $story = New-UpdatedWorkspace

    Assert-Equal 0 $story.Run.ExitCode "exit code, with output: $($story.Run.Output)"
    foreach ($file in 'views\morning.html', 'views\weekly\2026-03-02\presentation.html', 'views\weekly\2026-03-02\notes.html',
        'state\day-plan.json', 'state\day-progress.json', 'state\morning-update.json', 'state\daily-review.json',
        'state\daily-review\review-1\summary.json', 'state\capture-draft.json', 'state\source-readiness.json', 'state\operation.lock') {
        Assert-Match $story.DataBefore ([regex]::Escape("\$file ")) 'files compared before and after the update'
    }
    Assert-Equal $story.DataBefore (Get-DataSnapshot $story.Workspace) 'files the kit does not own'

    $tools = Join-Path $story.Workspace 'tools'
    Assert-Equal (Get-ToolsSnapshot (Join-Path $story.Kit 'workspace-template\tools')) (Get-ToolsSnapshot $tools) 'files under tools'
    foreach ($file in 'po.ps1', 'review.py', 'morning\render.py', 'weekly\model.py', 'source_readiness.py') {
        Assert-Match ([IO.File]::ReadAllText((Join-Path $tools $file))) 'Changed by version 2' "tools\$file of version 2"
    }
    Assert-True (-not (Test-Path (Join-Path $tools 'weekly\retired.js'))) 'a file of the weekly layer that version 2 drops is still there'
    foreach ($routine in 'daily', 'capture', 'context') {
        Assert-Equal (Get-WorkspaceSnapshot (Join-Path $story.Kit "routines\$routine")) (Get-RoutineSnapshot (Join-Path $story.Skills $routine)) "files of the routine $routine"
    }
    Assert-Equal (Get-FileHash (Join-Path $story.Kit 'routines\po-kit-day-preparation.md')).Hash (Get-FileHash (Join-Path $story.Skills 'po-kit-day-preparation.md')).Hash 'the day preparation reference against the kit''s'
}

Test 'an update commits the kit-owned files it replaced, and nothing else' {
    $story = New-UpdatedWorkspace
    $ws = $story.Workspace

    Assert-Equal 'Install PO Kit v1 | Apply proposal: 2 operation(s) | Update PO Kit to v2' ((git -C $ws log --reverse --format=%s) -join ' | ') 'history of the workspace'
    $committed = @(git -C $ws show --name-only --format= HEAD | Where-Object { $_ })
    foreach ($file in 'AGENTS.md', '.gitignore', 'tools/register.ps1', 'tools/commands/added.ps1', 'tools/commands/retired.ps1', 'tools/kit-version.txt') {
        Assert-True ($committed -contains $file) "the commit of the update lacks $file; it holds: $($committed -join ', ')"
    }
    Assert-Equal '' "$($committed -notmatch '^(tools/|AGENTS\.md$|CLAUDE\.md$|\.gitignore$)')" 'files the kit does not own in the commit of the update'
    Assert-Equal $story.StatusBefore "$(git -C $ws status --porcelain)" 'changes the PO has not saved yet'
}

Test 'an update refuses a kit folder of the workspace that is a junction, and leaves the folder it points to as it was' {
    $kit = New-TestKit
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget
    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills
    Assert-Equal 0 $run.ExitCode "first installation, with output: $($run.Output)"
    $outside = Join-Path $TestRoot ([Guid]::NewGuid().ToString('N').Substring(0, 8) + '-outside')
    Move-Item (Join-Path $to.Workspace 'tools') $outside
    New-Item -ItemType Junction -Path (Join-Path $to.Workspace 'tools') -Target $outside | Out-Null
    $before = Get-WorkspaceSnapshot $outside
    Set-TestFile (Join-Path $kit 'workspace-template\tools\commands\added.ps1') "# Added`n"
    Save-TestKit $kit 'v2'

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode 'exit code of the update'
    Assert-Match $run.Output 'A kit replacement target is a link or junction' 'the reason'
    Assert-Equal $before (Get-WorkspaceSnapshot $outside) 'files of the folder the junction points to'
}

Test 'run twice in a row, the second run changes nothing' {
    $kit = New-TestKit
    Set-TestFile (Join-Path $kit 'routines\collect\SKILL.md') "# Collect`n"
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget
    $first = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills
    $workspace = Get-WorkspaceSnapshot $to.Workspace
    $skills = Get-WorkspaceSnapshot $to.Skills
    $commit = "$(git -C $to.Workspace rev-parse HEAD)"

    $second = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $second.ExitCode "exit code, with output: $($second.Output)"
    Assert-Equal $workspace (Get-WorkspaceSnapshot $to.Workspace) 'files of the workspace'
    Assert-Equal $skills (Get-WorkspaceSnapshot $to.Skills) 'files of the skills folder'
    Assert-Equal $commit "$(git -C $to.Workspace rev-parse HEAD)" 'last commit of the workspace'
    Assert-Equal '' "$(git -C $to.Workspace status --porcelain)" 'changes left unsaved in the workspace'
}

Test 'a folder that holds files and is not a workspace is refused and left as it was; an empty folder becomes a workspace' {
    $to = New-InstallTarget
    Set-TestFile (Join-Path $to.Workspace 'holiday plans.txt') "Not a workspace.`n"
    $before = Get-WorkspaceSnapshot $to.Workspace

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'is not a workspace' 'reason given'
    Assert-Equal $before (Get-WorkspaceSnapshot $to.Workspace) 'files of the folder'
    Assert-True (-not (Test-Path (Join-Path $to.Workspace '.git'))) 'the folder was put under version control'
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'

    Remove-Item (Join-Path $to.Workspace 'holiday plans.txt')

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal 1 @(git -C $to.Workspace log --format=%H).Count 'commits of the new workspace'
}

Test 'on a machine where git does not know who commits, the installer stops before it writes anything and says what to run' {
    $kit = New-TestKit
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget

    $run = Invoke-WithoutIdentity { Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills }

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'git does not know who commits' 'reason given'
    Assert-Match $run.Output '(?m)^  git config --global user\.name "Your Name"$' 'the command that gives the name'
    Assert-Match $run.Output '(?m)^  git config --global user\.email "you@example\.com"$' 'the command that gives the address'
    Assert-True ($run.Output -notmatch 'fatal|\*\*\*') "the output holds git's own error: $($run.Output)"
    Assert-True (-not (Test-Path $to.Workspace)) 'a workspace was created'
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'
}

Test 'on a machine without uv, the installer stops before it writes anything, says the kit needs it and installs nothing itself' {
    $kit = New-TestKit
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget
    New-Item -ItemType Directory -Path $to.Workspace -Force | Out-Null
    # The path of this machine, less every folder that holds uv.
    $path = $env:PATH
    $env:PATH = (@($path -split ';' | Where-Object { $_ -and -not (Test-Path -LiteralPath (Join-Path $_ 'uv.exe')) }) -join ';')
    try { $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills }
    finally { $env:PATH = $path }

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'needs uv' 'reason given'
    Assert-Match $run.Output 'Nothing was installed' 'what the PO is told'
    Assert-Equal 0 @(Get-ChildItem -LiteralPath $to.Workspace -Force).Count 'files in the empty folder given as the workspace'
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'
}

Test 'a name that only the clone of the kit holds does not pass for one the new workspace will have' {
    $kit = New-TestKit
    Save-TestKit $kit 'v1'
    git -C $kit config user.name 'The builder of the kit'
    git -C $kit config user.email 'builder@example.com'
    $to = New-InstallTarget

    $run = Invoke-WithoutIdentity { Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills }

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'git does not know who commits' 'reason given'
    Assert-True ($run.Output -notmatch 'fatal|\*\*\*') "the output holds git's own error: $($run.Output)"
    Assert-True (-not (Test-Path $to.Workspace)) 'a workspace was created'
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'
}

Test 'a first installation that could not commit is completed by running the installer again' {
    $to = New-InstallTarget
    # git refuses to commit with a date it cannot read.
    $env:GIT_AUTHOR_DATE = 'not a date'
    try { $failed = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills }
    finally { $env:GIT_AUTHOR_DATE = $null }
    Assert-Equal 1 $failed.ExitCode "exit code of the run that cannot commit, with output: $($failed.Output)"
    Assert-Match $failed.Output 'Run this installer again' 'what the PO is told'

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal 1 @(git -C $to.Workspace log --format=%H).Count 'commits of the workspace'
    Assert-Equal '' "$(git -C $to.Workspace status --porcelain)" 'files left out of the first commit'
}

Test 'when the execution policy refuses the register tool, the installation stops and tells the PO to ask their IT team' {
    # A machine that runs its own scripts and refuses downloaded ones refuses a register tool
    # marked as downloaded: the one refusal a test can stage without touching the policy.
    $policies = Get-ExecutionPolicy -List
    $own = "$(($policies | Where-Object { $_.Scope -ne 'Process' -and $_.ExecutionPolicy -ne 'Undefined' } | Select-Object -First 1).ExecutionPolicy)"
    if ($own -ne 'RemoteSigned') {
        Write-Host "        not checked: the policy of this machine is '$own', which does not single out downloaded scripts"
        return
    }
    $kit = New-TestKit
    Set-Content -LiteralPath (Join-Path $kit 'workspace-template\tools\register.ps1') -Stream Zone.Identifier -Value '[ZoneTransfer]', 'ZoneId=3'
    Save-TestKit $kit 'v1'
    $to = New-InstallTarget

    # Started under a bypass, the installer still answers for the policy of the machine.
    $override = $env:PSExecutionPolicyPreference
    $env:PSExecutionPolicyPreference = 'Bypass'
    try { $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills }
    finally { $env:PSExecutionPolicyPreference = $override }

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'execution policy' 'reason given'
    Assert-Match $run.Output 'IT team' 'whom the PO is told to ask'
    Assert-Equal ($policies | Out-String) (Get-ExecutionPolicy -List | Out-String) 'execution policy of the machine'
}

Test 'a kit that is not a clone has no version to record: the installer says so and installs nothing' {
    $kit = New-TestKit
    Remove-Item (Join-Path $kit '.git') -Recurse -Force
    $to = New-InstallTarget

    $run = Invoke-Install $kit -Workspace $to.Workspace -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'Install from a clone of the kit' 'reason given'
    Assert-True (-not (Test-Path $to.Workspace)) 'a workspace was created'
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'
}

Test 'without both locations the installer explains itself and installs nothing' {
    $to = New-InstallTarget

    $run = Invoke-Install $KitRoot -Workspace $to.Workspace

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'install\.ps1 -Workspace <folder> -SkillsFolder <folder>' 'how to call the installer'
    Assert-True (-not (Test-Path $to.Workspace)) 'a workspace was created'

    $run = Invoke-Install $KitRoot -SkillsFolder $to.Skills

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-True (-not (Test-Path $to.Skills)) 'a skills folder was created'
}
