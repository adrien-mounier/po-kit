# Source readiness, through the register tool: one scope per entry of a watch list, read seven days
# back when it is new and from its own cutoff after that; a proof for each search a connection makes;
# suggestions that wait for the PO; questions deferred a week; the batch selection of a review.

function Set-Connections([string]$Workspace, [hashtable]$Entries) {
    $connections = Read-Json (Join-Path $Workspace 'connections.json')
    foreach ($name in $Entries.Keys) { $connections.$name = $Entries[$name] }
    Write-Json (Join-Path $Workspace 'connections.json') $connections
}

function New-ReadinessWorkspace([hashtable]$Watch = @{ people = @('the tech lead') }, [string]$Horizon = 'now', [hashtable]$Connections = @{ mail = @{ mode = 'folder'; folder = 'exports/mail' } }) {
    # A workspace of Example Bank with these connections on, and one subject whose watch list is
    # $Watch, applied on 2026-03-10 at 09:00.
    $ws = New-TestWorkspace
    Set-Connections $ws $Connections
    Set-Proposal $ws @{ operations = @((New-SubjectOperation @{ horizon = $Horizon; watch_list = $Watch })) }
    $run = Invoke-Register $ws apply -Now '2026-03-10T09:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "seed, with output: $($run.Output)"
    $ws
}

function Get-Plan([string]$Workspace, [string]$Now) {
    $run = Invoke-Register $Workspace readiness refresh -Now $Now
    Assert-Equal 0 $run.ExitCode "readiness refresh, with output: $($run.Output)"
    $run.Output | ConvertFrom-Json
}

function Get-Scope($Plan, [string]$Value, [string]$Source = 'mail') {
    @($Plan.scopes | Where-Object { $_.value -ceq $Value -and $_.source -ceq $Source }) | Select-Object -First 1
}

function Select-Scope([string]$Workspace, $Scope, [object[]]$Found, [string]$Now) {
    # The batch select gives for these matches of one scope, as a routine runs it.
    Write-Json (Join-Path $Workspace 'state\mail-matches.json') @($Found | ForEach-Object { $_ + @{ scope = $Scope.id } })
    $run = Invoke-Register $Workspace select $Scope.source state\mail-matches.json $Scope.id -Now $Now
    Assert-Equal 0 $run.ExitCode "select, with output: $($run.Output)"
    $run.Output | ConvertFrom-Json
}

function Save-ScopeRead([string]$Workspace, $ScopeRead, [string]$Now) {
    # The collect that read the batch, applied.
    Set-Proposal $Workspace @{ operations = @(); collected_at = $Now; sources_read = @(@{ source = 'notes'; cutoff = $Now; items = 0 }); scope_reads = @($ScopeRead) }
    $run = Invoke-Register $Workspace apply -Now $Now
    Assert-Equal 0 $run.ExitCode "apply of the collect, with output: $($run.Output)"
}

Test 'an entry added to a watch list is read seven days back through its own scope, then from its own cutoff, and the cutoff of the source never moves back' {
    $ws = New-ReadinessWorkspace
    Write-Json (Join-Path $ws 'state\last-collect.json') @{ collected_at = '2026-03-11T18:00:00+01:00'; not_covered = @()
        sources = @{ mail = @{ cutoff = '2026-03-11T18:00:00+01:00'; items = 0; collected_at = '2026-03-11T18:00:00+01:00'; cap_reached = $false } } }
    & git -C $ws add -A state
    & git -C $ws commit -q -m 'Mail read globally'
    Set-Proposal $ws @{ operations = @((New-UpdateOperation 'mobile-onboarding' @{ watch_list = @{ people = @('the tech lead', 'the architect') } })) }
    $run = Invoke-Register $ws apply -Now '2026-03-12T09:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "apply of the addition, with output: $($run.Output)"

    $architect = Get-Scope (Get-Plan $ws '2026-03-12T10:00:00+01:00') 'the architect'
    Assert-Equal 'ready' $architect.status 'a folder of exports needs no proof'
    Assert-Equal '2026-03-05T09:00:00+01:00' $architect.query_from 'seven days before the entry was applied, although mail was read up to the 11th'
    $batch = Select-Scope $ws $architect @(
        @{ id = 'm-back'; when = '2026-03-06T11:00:00+01:00'; where = 'exports/mail/received/back.txt' },
        @{ id = 'm-too-old'; when = '2026-03-04T12:00:00+01:00'; where = 'exports/mail/received/too old.txt' }
    ) '2026-03-12T10:00:00+01:00'
    Assert-Equal 'm-back' "$($batch.selected.id)" 'the mail of the week before, and nothing older'
    Save-ScopeRead $ws $batch.scope_read '2026-03-12T10:00:00+01:00'

    $architect = Get-Scope (Get-Plan $ws '2026-03-13T09:00:00+01:00') 'the architect'
    Assert-Equal '2026-03-12T10:00:00+01:00' $architect.query_from 'the next read starts at the cutoff of the scope'
    Assert-Equal '2026-03-11T18:00:00+01:00' (Read-Json (Join-Path $ws 'state\last-collect.json')).sources.mail.cutoff 'the cutoff of the source, unmoved'
}

Test 'a scope stopped at the cap goes on from where it stopped at the next collect' {
    $ws = New-ReadinessWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.per_source_cap = 1
    Write-Json (Join-Path $ws 'settings.json') $settings
    & git -C $ws add -A settings.json
    & git -C $ws commit -q -m 'Cap of one'
    $found = @(
        @{ id = 'm-1'; when = '2026-03-04T10:00:00+01:00'; where = 'exports/mail/received/one.txt' },
        @{ id = 'm-2'; when = '2026-03-06T10:00:00+01:00'; where = 'exports/mail/received/two.txt' }
    )
    $tech = Get-Scope (Get-Plan $ws '2026-03-10T10:00:00+01:00') 'the tech lead'
    $batch = Select-Scope $ws $tech $found '2026-03-10T10:00:00+01:00'
    Assert-Equal 'm-1' "$($batch.selected.id)" 'the oldest, alone under the cap'
    Assert-Equal $true $batch.scope_read.cap_reached 'the cap'
    Assert-Equal '2026-03-04T10:00:00+01:00' $batch.scope_read.cutoff 'the scope stops at the last mail read'
    Save-ScopeRead $ws $batch.scope_read '2026-03-10T10:00:00+01:00'
    Assert-Match (Invoke-Register $ws export 2026-03-10 -Now '2026-03-10T10:05:00+01:00').Output '- mail \| mode: folder \| covered: no' 'a scope left at the cap leaves mail not covered'

    $tech = Get-Scope (Get-Plan $ws '2026-03-10T11:00:00+01:00') 'the tech lead'
    Assert-Equal '2026-03-04T10:00:00+01:00' $tech.query_from 'the next read starts where the scope stopped'
    $batch = Select-Scope $ws $tech $found '2026-03-10T11:00:00+01:00'
    Assert-Equal 'm-2' "$($batch.selected.id)" 'the mail left, and not the one read'
    Assert-Equal $false $batch.scope_read.cap_reached 'read whole now'
    Save-ScopeRead $ws $batch.scope_read '2026-03-10T11:00:00+01:00'
    Assert-Match (Invoke-Register $ws export 2026-03-10 -Now '2026-03-10T11:05:00+01:00').Output '- mail \| mode: folder \| covered: yes' 'every scope of mail read: mail is covered'
}

Test 'an apply that fails settles no scope, and leaves the collect pending' {
    $ws = New-ReadinessWorkspace
    $tech = Get-Scope (Get-Plan $ws '2026-03-10T10:00:00+01:00') 'the tech lead'
    $batch = Select-Scope $ws $tech @(@{ id = 'm-1'; when = '2026-03-06T10:00:00+01:00'; where = 'exports/mail/received/one.txt' }) '2026-03-10T10:00:00+01:00'
    $before = [IO.File]::ReadAllText((Join-Path $ws 'state\source-readiness.json'))
    # The open questions cannot be read, so the set-up refreshed at the end of apply fails.
    [IO.File]::WriteAllText((Join-Path $ws 'state\questions.json'), '{ not JSON', $Utf8)
    Set-Proposal $ws @{ operations = @(); collected_at = '2026-03-10T10:00:00+01:00'; sources_read = @(@{ source = 'notes'; cutoff = '2026-03-10T10:00:00+01:00'; items = 0 }); scope_reads = @($batch.scope_read) }
    $run = Invoke-Register $ws apply -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode "apply, with output: $($run.Output)"
    Assert-Match $run.Output 'Nothing was applied' 'the run is undone'
    Assert-Equal $before ([IO.File]::ReadAllText((Join-Path $ws 'state\source-readiness.json'))) 'the scope, as it was'
    Assert-True (Test-Path (Join-Path $ws 'state\proposal.json')) 'the collect still pending'
}

Test 'a receipt of another generation of the scope, or that moves its cutoff back, is refused' {
    $ws = New-ReadinessWorkspace
    $tech = Get-Scope (Get-Plan $ws '2026-03-10T10:00:00+01:00') 'the tech lead'
    $batch = Select-Scope $ws $tech @() '2026-03-10T10:00:00+01:00'
    $read = $batch.scope_read
    $read.generation = 'an-older-generation'
    $read.cutoff = '2026-03-01T10:00:00+01:00'
    Set-Proposal $ws @{ operations = @(); collected_at = '2026-03-10T10:00:00+01:00'; scope_reads = @($read) }
    $run = Invoke-Register $ws apply -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode "apply, with output: $($run.Output)"
    Assert-Match $run.Output 'obsolete watch-entry generation' 'the generation'
    Assert-Match $run.Output 'moves backwards' 'the cutoff'
}

Test 'a source with scoped watches is not read by a cutoff of its own: select without a scope and a global read are refused' {
    $ws = New-ReadinessWorkspace
    Write-Json (Join-Path $ws 'state\mail-matches.json') @()
    $run = Invoke-Register $ws select mail state\mail-matches.json -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode "select, with output: $($run.Output)"
    Assert-Match $run.Output 'This source has scoped watches' 'the reason'
    Set-CollectProposal $ws '2026-03-10T10:00:00+01:00' 'notes', 'mail'
    $run = Invoke-Register $ws apply -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode "apply, with output: $($run.Output)"
    Assert-Match $run.Output "Source 'mail' has scoped watches; settle scope_reads" 'the reason'
}

Test 'a search of a connection with no proof, or proven unsupported, is skipped and the source reported as not covered; a supported proof makes it ready' {
    $ws = New-ReadinessWorkspace -Connections @{ mail = @{ mode = 'connector'; connector = 'mailbox'; verified = @{ result = 'ok'; on = '2026-03-09' } } }
    $plan = Get-Plan $ws '2026-03-10T10:00:00+01:00'
    $tech = Get-Scope $plan 'the tech lead'
    Assert-Equal 'skipped' $tech.status 'a connection that answers is no proof of a search'
    Assert-Equal 'mail_person' "$(@($plan.probes_needed | Where-Object { $_.source -ceq 'mail' }).capability)" 'the proof to make'
    Write-Json (Join-Path $ws 'state\mail-matches.json') @(@{ id = 'm-1'; when = '2026-03-06T10:00:00+01:00'; where = 'mail: from the tech lead'; scope = $tech.id })
    $run = Invoke-Register $ws select mail state\mail-matches.json $tech.id -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode "select of a scope never proven, with output: $($run.Output)"
    Assert-Match $run.Output "Search 'mail_person' has no current supported capability proof" 'the reason'
    Assert-Match (Invoke-Register $ws export 2026-03-10 -Now '2026-03-10T10:05:00+01:00').Output '- mail \| mode: connector \| covered: no' 'mail not covered'

    $proof = Join-Path $ws 'state\proof.json'
    Write-Json $proof @{ source = 'mail'; capability = 'mail_person'; identity = $tech.identity; status = 'unsupported'; tested_at = '2026-03-10T10:00:00+01:00'; evidence = 'The mailbox lists folders but cannot search by sender.' }
    $run = Invoke-Register $ws readiness capability $proof -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "capability, with output: $($run.Output)"
    $plan = $run.Output | ConvertFrom-Json
    Assert-Equal 'skipped' (Get-Scope $plan 'the tech lead').status 'proven unsupported: skipped, never replaced by a wider read'
    Assert-Equal 0 @($plan.probes_needed | Where-Object { $_.source -ceq 'mail' }).Count 'not asked again'

    Write-Json $proof @{ source = 'mail'; capability = 'mail_person'; identity = $tech.identity; status = 'supported'; tested_at = '2026-03-10T10:00:00+01:00'; evidence = 'Searched the mail of the tech lead between two dates.' }
    $run = Invoke-Register $ws readiness capability $proof -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 1 $run.ExitCode 'a supported proof that does not say the search is bounded'
    Write-Json $proof @{ source = 'mail'; capability = 'mail_person'; identity = $tech.identity; status = 'supported'; bounded = $true; tested_at = '2026-03-10T10:00:00+01:00'; evidence = 'Searched the mail of the tech lead between two dates.' }
    $plan = (Invoke-Register $ws readiness capability $proof -Now '2026-03-10T10:00:00+01:00').Output | ConvertFrom-Json
    Assert-Equal 'ready' (Get-Scope $plan 'the tech lead').status 'proven: ready'
    $run = Invoke-Register $ws select mail state\mail-matches.json $tech.id -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "select of a proven scope, with output: $($run.Output)"
}

Test 'what the evidence reveals waits for the PO as a question; one refused is not offered again, one deferred comes back seven days later' {
    $ws = New-ReadinessWorkspace -Connections @{ mail = @{ mode = 'folder'; folder = 'exports/mail' }; tracker = @{ mode = 'folder'; folder = 'exports/tracker' } }
    $file = Join-Path $ws 'state\suggestions.json'
    Write-Json $file @(
        @{ about = 'mobile-onboarding'; field = 'people'; value = 'the architect'; reason = 'Owns the target journey in the note.'; source = @{ where = 'inbox/call.md'; read_on = '2026-03-10' } },
        @{ about = 'mobile-onboarding'; field = 'tracker_tickets'; value = 'ONB-177'; reason = 'The note names this ticket for the subject.'; source = @{ where = 'inbox/call.md'; read_on = '2026-03-10' } }
    )
    $run = Invoke-Register $ws readiness suggest $file -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "suggest, with output: $($run.Output)"
    Assert-Equal 'the tech lead' "$((Read-Json (Join-Path $ws 'register\subjects\mobile-onboarding.json')).watch_list.people)" 'the watch list, unchanged'
    $questions = @((Read-Json (Join-Path $ws 'state\questions.json')).questions)
    $person = @($questions | Where-Object { $_.question -match 'the architect' })[0]
    Assert-Match $person.question 'full one-to-one chat conversation' 'what following the person opens'
    $ticket = @($questions | Where-Object { $_.question -match 'ONB-177' })[0]
    Assert-Match $ticket.readiness_id '^source:' 'a question of the set-up'

    $run = Invoke-Register $ws readiness reject $ticket.readiness_id -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "reject, with output: $($run.Output)"
    Invoke-Register $ws readiness suggest $file -Now '2026-03-11T10:00:00+01:00' | Out-Null
    Assert-True (-not ([IO.File]::ReadAllText((Join-Path $ws 'state\questions.json')) -match 'ONB-177')) 'the refused ticket is not offered again'

    $gap = @((Read-Json (Join-Path $ws 'state\questions.json')).questions | Where-Object { $_.question -match 'ticket, queue or tracker project' })[0]
    Assert-True ($null -ne $gap) 'a subject under Now with nothing to follow in the tracker is a set-up question'
    $run = Invoke-Register $ws readiness defer $gap.readiness_id -Now '2026-03-11T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "defer, with output: $($run.Output)"
    $asked = { param($Now) ((Invoke-Register $ws readiness refresh -Now $Now).Output | ConvertFrom-Json).questions | Where-Object { $_.question -match 'ticket, queue or tracker project' } }
    Assert-Equal 0 @(& $asked '2026-03-17T10:00:00+01:00').Count 'not asked within the week'
    Assert-Equal 1 @(& $asked '2026-03-18T10:00:00+01:00').Count 'asked again seven days later'
}

Test 'check and morning print no watch gap; morning counts the set-up questions and leaves them to the review' {
    $ws = New-ReadinessWorkspace -Connections @{ mail = @{ mode = 'folder'; folder = 'exports/mail' }; tracker = @{ mode = 'folder'; folder = 'exports/tracker' } }
    $run = Invoke-Register $ws check -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "check, with output: $($run.Output)"
    Assert-True ([IO.File]::ReadAllText((Join-Path $ws 'views\check-report.md')) -notmatch 'nothing to follow|never tested|cannot search') 'no watch gap in the check report'
    $run = Invoke-Register $ws morning -Now '2026-03-10T10:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "morning, with output: $($run.Output)"
    Assert-True ($run.Output -notmatch 'Nothing to follow|Search limit') 'no watch gap printed'
    Assert-Match $run.Output 'Source set-up: 2 question\(s\) wait for the daily review\.' 'the count of the set-up questions'
    Assert-True ($run.Output -notmatch 'ticket, queue or tracker project') 'the question itself is the review''s'
    Assert-Match ([IO.File]::ReadAllText((Join-Path $ws 'views\morning.html'))) 'Source set-up: 2 question\(s\) wait for the daily review\.' 'the count on the page'
}

Test 'the scopes of a review are selected in one call, under one cap per source, and none is settled by it' {
    $ws = New-ReadinessWorkspace @{ people = @('the tech lead', 'the architect') }
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.per_source_cap = 2
    Write-Json (Join-Path $ws 'settings.json') $settings
    $cutoff = '2026-03-10T10:00:00+01:00'
    $plan = Get-Plan $ws $cutoff
    $tech, $architect = (Get-Scope $plan 'the tech lead'), (Get-Scope $plan 'the architect')
    Write-Json (Join-Path $ws 'state\daily-review.json') @{ id = 'review-1'; preparation_cutoff = $cutoff; scope = @('mobile-onboarding') }
    Write-Json (Join-Path $ws 'state\tech-matches.json') @(
        @{ id = 't-1'; when = '2026-03-05T10:00:00+01:00'; where = 'exports/mail/received/t1.txt'; scope = $tech.id },
        @{ id = 't-2'; when = '2026-03-06T10:00:00+01:00'; where = 'exports/mail/received/t2.txt'; scope = $tech.id })
    Write-Json (Join-Path $ws 'state\architect-matches.json') @(@{ id = 'a-1'; when = '2026-03-07T10:00:00+01:00'; where = 'exports/mail/received/a1.txt'; scope = $architect.id })
    $batch = { param($Scope, $File) @{ source = 'mail'; scope = $Scope.id; generation = $Scope.generation; complete = $true; detail = 'Every page of the folder search read.'; metadata = $File } }
    Write-Json (Join-Path $ws 'state\manifest.json') @{ preparation_id = 'review-1'; cutoff = $cutoff; batches = @((& $batch $tech 'tech-matches.json'), (& $batch $architect 'architect-matches.json')) }
    $before = [IO.File]::ReadAllText((Join-Path $ws 'state\source-readiness.json'))

    $run = Invoke-Register $ws selectbatch state\manifest.json -Now $cutoff
    Assert-Equal 0 $run.ExitCode "selectbatch, with output: $($run.Output)"
    $result = $run.Output | ConvertFrom-Json
    Assert-Equal 't-1 t-2' (@($result.batches[0].selected | ForEach-Object { $_.id }) -join ' ') 'the first scope, up to the cap of mail'
    Assert-Equal 'deferred' $result.batches[1].status 'the second scope waits: the cap of mail is spent'
    Assert-Equal $false $result.collection_settled 'nothing settled'
    Assert-Equal $before ([IO.File]::ReadAllText((Join-Path $ws 'state\source-readiness.json'))) 'the scopes, as they were'

    $run = Invoke-Register $ws selectbatch state\manifest.json -Now '2026-03-10T11:00:00+01:00'
    Assert-Equal 1 $run.ExitCode 'a selection at another time than the cutoff of the review'
    Assert-Match $run.Output 'exact preparation cutoff' 'the reason'
}

Test 'a watch list follows single tickets and queues of the tracker' {
    $ws = New-ReadinessWorkspace @{ people = @('the tech lead'); tracker_tickets = @('ONB-177'); tracker_queues = @('Onboarding support') } -Connections @{ tracker = @{ mode = 'folder'; folder = 'exports/tracker' } }
    $subject = Read-Json (Join-Path $ws 'register\subjects\mobile-onboarding.json')
    Assert-Equal 'ONB-177' "$($subject.watch_list.tracker_tickets)" 'the ticket followed'
    Assert-Equal 'Onboarding support' "$($subject.watch_list.tracker_queues)" 'the queue followed'
    $plan = Get-Plan $ws '2026-03-10T10:00:00+01:00'
    Assert-Equal 'ONB-177' "$((Get-Scope $plan 'ONB-177' 'tracker').value)" 'a scope of its own'
    Assert-Equal 'tracker_queues' "$((Get-Scope $plan 'Onboarding support' 'tracker').field)" 'a scope of its own'
    Assert-Equal 0 @($plan.questions | Where-Object { $_.question -match 'ticket, queue or tracker project' }).Count 'no set-up question on the tracker'
}

Test 'a line that adds to a watch list waits for the PO in apply plain, and preview says what following a person opens in chat' {
    $ws = New-ReadinessWorkspace
    Set-Connections $ws @{ chat = @{ mode = 'folder'; folder = 'exports/chat' } }
    & git -C $ws add -A connections.json
    & git -C $ws commit -q -m 'Chat on'
    $widen = New-UpdateOperation 'mobile-onboarding' @{ watch_list = @{ people = @('the tech lead', 'the architect'); tracker_queues = @('Onboarding support') } }
    $narrow = New-UpdateOperation 'mobile-onboarding' @{ next_step = 'Agree the pilot branches' }
    Set-Proposal $ws @{ operations = @((New-RecordOperation commitment), $widen) }
    $preview = Invoke-Register $ws preview
    Assert-Match $preview.Output 'adds to the watch list, which waits for the PO even in apply plain: people: the architect, tracker_queues: Onboarding support' 'what the line adds'
    Assert-Match $preview.Output 'reads in full the one-to-one chat of the PO with: the architect' 'what following the person opens'

    $run = Invoke-Register $ws apply plain -Now '2026-03-10T09:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "apply plain, with output: $($run.Output)"
    Assert-Equal 'the tech lead' "$((Read-Json (Join-Path $ws 'register\subjects\mobile-onboarding.json')).watch_list.people)" 'the watch list, not widened'
    $pending = Read-Json (Join-Path $ws 'state\proposal.json')
    Assert-Equal 1 @($pending.operations).Count 'the line left pending'
    Assert-Equal 'mobile-onboarding' $pending.operations[0].id 'the update that waits'

    Set-Proposal $ws @{ operations = @($narrow) }
    $run = Invoke-Register $ws apply plain -Now '2026-03-10T09:00:00+01:00'
    Assert-Equal 0 $run.ExitCode "apply plain of a line that adds nothing, with output: $($run.Output)"
    Assert-True (-not (Test-Path (Join-Path $ws 'state\proposal.json'))) 'nothing waits'
}
