# Today's meetings on the day page, and the brief of a meeting: read from the calendar snapshot,
# state\calendar.json, that the morning routine writes. A meeting is tied to its exact occurrence;
# a watch list only suggests its subjects, and the agent's note names those the PO confirmed.

# Monday 2 March 2026.
$Morning = '2026-03-02T07:12:00+01:00'

function Read-MorningPage([string]$Workspace) {
    [IO.File]::ReadAllText((Join-Path $Workspace 'views\morning.html'), $Utf8)
}

function Get-Stop([string]$Page, [string]$Start) {
    # The block of the day of the meeting that starts at a time.
    if ($Page -match "(?s)<li class=`"stop k-meeting[^`"]*`" data-block=`"[^`"]+`" data-start=`"$Start`".*?</li>") { $Matches[0] }
}

function Get-Panel([string]$Page, [string]$Start) {
    # The details of the meeting that starts at a time, beside the day.
    if ($Page -match "<li class=`"stop k-meeting[^`"]*`" data-block=`"([^`"]+)`" data-start=`"$Start`"") {
        $id = [regex]::Escape($Matches[1])
        if ($Page -match "(?s)<article class=`"detail`" id=`"detail-$id`".*?</article>") { $Matches[0] }
    }
}

function Set-Calendar([string]$Workspace, [object[]]$Meetings, [object[]]$Absences = @(), [string]$ReadAt = '2026-03-02T07:05:00+01:00') {
    # Declares the calendar as read from a folder, and leaves the snapshot the morning routine
    # writes from it.
    $connections = Read-Json (Join-Path $Workspace 'connections.json')
    $connections | Add-Member -NotePropertyName calendar -NotePropertyValue @{ mode = 'folder'; folder = 'exports\calendar' } -Force
    Write-Json (Join-Path $Workspace 'connections.json') $connections
    Write-Json (Join-Path $Workspace 'state\calendar.json') @{ read_at = $ReadAt; from = '2026-03-02'; to = '2026-03-13'; meetings = @($Meetings); absences = @($Absences) }
}

function New-Meeting([string]$Start, [string]$End, [string]$Title, [string[]]$Attendees, [string]$Status = 'accepted') {
    @{ start = "${Start}:00+01:00"; end = "${End}:00+01:00"; title = $Title; attendees = @($Attendees); status = $Status }
}

$TodaysMeetings = @(
    (New-Meeting '2026-03-02T14:00' '2026-03-02T14:45' 'Credit memo pilot check-in' 'the credit risk lead of Harbour Bank', 'the data lead'),
    (New-Meeting '2026-03-02T09:30' '2026-03-02T09:45' 'Stand-up: onboarding' 'the tech lead'),
    (New-Meeting '2026-03-02T11:00' '2026-03-02T12:00' 'Vendor demo' 'the vendor' 'tentative'),
    (New-Meeting '2026-03-03T10:00' '2026-03-03T11:00' 'KYC review' 'the data lead')
)

function New-TestWorkspaceWithMeetings {
    # A workspace of Example Bank seen on Monday 2 March 2026:
    #   mobile-onboarding      every bank; watches the tech lead and "onboarding"
    #   credit-memo-drafting   Harbour Bank; watches the credit risk lead and "credit memo"
    #   kyc-document-reader    North Bank; watches the data lead and "KYC"
    #   C-2026-001  credit memo: the PO owes the credit risk lead the pilot timeline, due Wed 4 Mar
    #   C-2026-002  KYC: the data lead owes the PO the test dataset, due Fri 27 Feb
    #   C-2026-003  credit memo: done
    #   C-2026-004  onboarding: the PO owes the tech lead the test scope, due today
    #   D-2026-001  credit memo: pending, awaited from the sponsor by Fri 6 Mar
    #   D-2026-002  KYC: pending
    # The calendar holds three meetings today, out of order, and one tomorrow.
    $workspace = New-TestWorkspace
    $settings = Read-Json (Join-Path $workspace 'settings.json')
    $settings.banks = @('Harbour Bank', 'North Bank')
    Write-Json (Join-Path $workspace 'settings.json') $settings
    $c = { param($Fields) New-RecordOperation commitment $Fields }
    Set-Proposal $workspace @{ operations = @(
            (New-SubjectOperation @{ watch_list = @{ people = @('the tech lead'); keywords = @('onboarding') } }),
            (New-SubjectOperation @{ title = 'Credit memo drafting'; banks = @('Harbour Bank'); watch_list = @{ people = @('the credit risk lead'); keywords = @('credit memo') } }),
            (New-SubjectOperation @{ title = 'KYC document reader'; banks = @('North Bank'); watch_list = @{ people = @('the data lead'); keywords = @('KYC') } }),
            (& $c @{ title = 'Send the pilot timeline'; subject = 'line 2'; owner = 'the PO'; owed_to = 'the credit risk lead'; due_date = '2026-03-04' }),
            (& $c @{ title = 'Share the test dataset'; subject = 'line 3'; owner = 'the data lead'; owed_to = 'the PO'; due_date = '2026-02-27' }),
            (& $c @{ title = 'Book the pilot room'; subject = 'line 2'; owner = 'the PO'; status = 'done' }),
            (& $c @{ title = 'Confirm the test scope'; subject = 'line 1'; owner = 'the PO'; owed_to = 'the tech lead'; due_date = '2026-03-02' }),
            (New-RecordOperation decision @{ title = 'Choose the pilot scope'; subject = 'line 2'; needed_from = 'the sponsor'; needed_by = '2026-03-06' }),
            (New-RecordOperation decision @{ title = 'Choose the hosting'; subject = 'line 3'; needed_from = 'the architect' })
        )
    }
    $run = Invoke-Register $workspace apply -Today 2026-03-02
    Assert-Equal 0 $run.ExitCode "exit code when recording the day, with output: $($run.Output)"
    Set-Calendar $workspace $TodaysMeetings
    $workspace
}

Test 'the template declares the calendar off, and the settings hold the working hours of the PO, 09:00 to 18:00' {
    $template = Join-Path $KitRoot 'workspace-template'

    Assert-Equal 'off' (Read-Json (Join-Path $template 'connections.json')).calendar.mode 'calendar mode'
    Assert-Equal '[{"from":"09:00","to":"18:00"}]' (ConvertTo-Json -InputObject @((Read-Json (Join-Path $template 'settings.json')).working_hours) -Compress) 'working hours'
}

Test 'with the calendar off, the day holds no meeting and its sources say the calendar was not read, and the bar says it is off' {
    $ws = New-TestWorkspaceWithSubject

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $page = Read-MorningPage $ws
    $order = @([regex]::Matches($page, '<section class="block pg" id="([a-z]+)"') | ForEach-Object { $_.Groups[1].Value }) -join ' '
    Assert-Equal 'first owe owed decisions messages backlog start sort' $order 'blocks of the page, in order'
    Assert-True ($page -notmatch 'class="stop k-meeting') 'a meeting on the day'
    Assert-Match $page '(?s)<section class="queue-limits" id="source-limits-meetings"><h3>Today&#x27;s meetings</h3><p><span class="warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> not read: calendar</span></p></section>' 'the meetings not read'
    Assert-Match $page '<span class="src">Off: mail, tracker, chat, calendar</span>' 'the bar'
    Assert-Match $run.Output "(?m)^Today's meetings not read: calendar$" 'what morning prints'
}

Test 'the meetings of today are blocks of the day by start time, each with its duration, and morning counts them with the time they take' {
    $ws = New-TestWorkspaceWithMeetings

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $page = Read-MorningPage $ws
    Assert-Equal '09:30 11:00 14:00' (@([regex]::Matches($page, '<li class="stop k-meeting[^"]*" data-block="[^"]+" data-start="([0-9:]+)"') | ForEach-Object { $_.Groups[1].Value }) -join ' ') 'meetings of today, in order'
    Assert-Match (Get-Stop $page '09:30') 'Stand-up: onboarding</span><span class="b-meta">.*<span class="b-dur">15 min</span>' 'a meeting of a quarter of an hour'
    Assert-True ($page -notmatch 'KYC review') "a meeting of another day is listed"
    Assert-Match (Get-Panel $page '14:00') 'data-ask="Brief me for the 14:00 Credit memo pilot check-in[^"]*"><svg class="i" aria-hidden="true" viewBox="0 0 24 24">[^\n]*?</svg><span class="lbl">Brief me</span></button>' 'the button of a meeting'
    Assert-Match $run.Output "(?m)^Today's meetings 3 meeting\(s\), 2 h booked\. Open a line for its brief\.$" 'what morning prints'
    Assert-Match $page '<span class="src"><svg class="i" aria-hidden="true"><use href="#i-check"/></svg>Calendar read at 07:05</span>' 'the bar'
}

Test 'the units of the time booked are words of the labels, as every other word the register tool prints' {
    $ws = New-TestWorkspaceWithMeetings
    $path = Join-Path $ws 'tools\labels\en.json'
    $labels = [IO.File]::ReadAllText($path, $Utf8) | ConvertFrom-Json
    $labels.morning.meetings.minutes = '{0} minutes'
    $labels.morning.meetings.hours = '{0} hours'
    $labels.morning.meetings.hours_minutes = '{0} hours {1}'
    Write-Json $path $labels
    git -C $ws commit -q -am 'Labels with long units'

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output "(?m)^Today's meetings 3 meeting\(s\), 2 hours booked\. Open a line for its brief\.$" 'the time booked'
}

Test 'the free time of the day is the time no meeting takes, tentative ones included, and the gap between two working windows is lunch' {
    $ws = New-TestWorkspaceWithMeetings

    Invoke-Register $ws morning -Now $Morning | Out-Null

    $gaps = { param($Page) @([regex]::Matches($Page, '<li class="stop k-(gap|break)[^"]*" data-block="[^"]+" data-start="([0-9:]+)" data-end="([0-9:]+)"') | ForEach-Object { "$($_.Groups[1].Value) $($_.Groups[2].Value)-$($_.Groups[3].Value)" }) -join ', ' }
    Assert-Equal 'gap 09:00-09:30, gap 09:45-11:00, gap 12:00-14:00, gap 14:45-18:00' (& $gaps (Read-MorningPage $ws)) 'free time within 09:00 to 18:00'

    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.working_hours = @(@{ from = '10:00'; to = '12:00' }, @{ from = '14:00'; to = '18:00' })
    Write-Json (Join-Path $ws 'settings.json') $settings
    Invoke-Register $ws morning -Now $Morning | Out-Null

    Assert-Equal 'gap 09:00-09:30, gap 09:45-11:00, break 12:00-14:00, gap 14:45-18:00' (& $gaps (Read-MorningPage $ws)) 'free time within 10:00 to 12:00 and 14:00 to 18:00, lunch between them'
}

Test 'a day without meetings is a day without a meeting block, and morning prints none' {
    $ws = New-TestWorkspaceWithMeetings
    Set-Calendar $ws @($TodaysMeetings[3])

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-True ((Read-MorningPage $ws) -notmatch 'class="stop k-meeting') 'a meeting on the day'
    Assert-Match $run.Output "(?m)^Today's meetings none$" 'what morning prints'
}

Test 'on a day of absence the page says so in one sentence in place of the day, in the PO''s language' {
    $ws = New-TestWorkspaceWithMeetings
    Set-Calendar $ws $TodaysMeetings @(@{ date = '2026-03-02'; title = 'Leave' })
    $q = [char]0x2019

    foreach ($case in @(
            @{ Language = 'en'; Says = '<li class="nottoday"><h2>Day off</h2><p>Your calendar says you are away today. What is pending is in the second view.</p></li>' },
            @{ Language = 'fr'; Says = "<li class=`"nottoday`"><h2>Jour d${q}absence</h2><p>Votre calendrier indique une absence aujourd${q}hui. Ce qui est en attente est dans la seconde vue.</p></li>" })) {
        Invoke-Register $ws morning $case.Language -Now $Morning | Out-Null

        $day = if ((Read-MorningPage $ws) -match '(?s)<ol class="thread[^>]*id="day-thread".*?</ol>') { $Matches[0] }
        Assert-True $day.Contains($case.Says) "the sentence in $($case.Language), in: $day"
        Assert-True ($day -notmatch 'class="stop') "a block on the day in $($case.Language)"
    }
}

Test 'a calendar snapshot read on an earlier day is not read today, for the day and for the bar' {
    $ws = New-TestWorkspaceWithMeetings
    Set-Calendar $ws $TodaysMeetings -ReadAt '2026-02-27T07:05:00+01:00'

    $run = Invoke-Register $ws morning -Now $Morning

    $page = Read-MorningPage $ws
    Assert-True ($page -notmatch 'class="stop k-meeting') 'a meeting of the old snapshot on the day'
    Assert-Match $run.Output "(?m)^Today's meetings not read: calendar$" 'what morning prints'
    Assert-Match $page '<span class="src fail"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg>Not read: calendar</span>' 'the bar'
}

Test 'a watch list only suggests the subjects of a meeting: its brief imports their work once the agent''s note names them, as the PO confirmed' {
    $ws = New-TestWorkspaceWithMeetings

    Invoke-Register $ws morning -Now $Morning | Out-Null

    $standUp = Get-Panel (Read-MorningPage $ws) '09:30'
    Assert-Match $standUp '<dt>With</dt><dd>the tech lead</dd>' 'who attends'
    Assert-Match $standUp '<dt>Subjects</dt><dd>Subject association unconfirmed</dd>' 'a subject the watch list only suggests'
    Assert-True ($standUp -notmatch 'C-2026-004') 'the work of a subject not confirmed'
    $run = Invoke-Register $ws brief 09:30 -Now $Morning
    Assert-Match $run.Output '(?m)^Subject association unconfirmed\. Discovery candidates: Mobile onboarding$' 'what brief says of it'

    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{ start = '2026-03-02T09:30:00+01:00'; title = 'Stand-up: onboarding'; subject_ids = @('mobile-onboarding'); key = 'The test scope is due today.' }) }
    Invoke-Register $ws morning -Now $Morning | Out-Null

    $standUp = Get-Panel (Read-MorningPage $ws) '09:30'
    Assert-Match $standUp '<dt>Subjects</dt><dd>Mobile onboarding <span class="id">mobile-onboarding</span></dd>' 'the subject the note confirms'
    Assert-Match $standUp '<li>Confirm the test scope <span class="who">the PO owes the tech lead, <span class="late">due 2026-03-02</span></span> <span class="id">C-2026-004</span></li>|<li>Confirm the test scope <span class="who">the PO owes the tech lead, due 2026-03-02</span> <span class="id">C-2026-004</span></li>' 'its open commitment'
    Assert-True ($standUp -notmatch 'Decisions') 'a brief without decisions lists them'
    Assert-Match (Get-Panel (Read-MorningPage $ws) '11:00') '<dt>Subjects</dt><dd>Subject association unconfirmed</dd>' 'a meeting no note names'
}

Test 'a watch list suggests a meeting''s subject by whole words only, whatever the case: the keyword AI names no daily, the tech lead no tech leader' {
    $ws = New-TestWorkspaceWithSubject
    Set-Proposal $ws @{ operations = @(New-SubjectOperation @{ title = 'AI assistant'; watch_list = @{ people = @('the tech lead'); keywords = @('AI') } }) }
    $run = Invoke-Register $ws apply -Today 2026-03-02
    Assert-Equal 0 $run.ExitCode "exit code when recording the subject, with output: $($run.Output)"
    Set-Calendar $ws @(
        (New-Meeting '2026-03-02T09:30' '2026-03-02T09:45' 'Daily of the branch staff' 'the tech leader'),
        (New-Meeting '2026-03-02T11:00' '2026-03-02T12:00' 'ai pilot review' 'the sponsor'),
        (New-Meeting '2026-03-02T14:00' '2026-03-02T14:30' 'Sync with the tech lead' 'The Tech Lead, Example Bank')
    )

    $candidates = { param($Time) if ((Invoke-Register $ws brief $Time -Now $Morning).Output -match '(?m)^Subject association unconfirmed\. Discovery candidates: (.*)$') { $Matches[1].Trim() } }
    Assert-Equal '' (& $candidates '09:30') 'a meeting that holds the keyword and the person only inside other words'
    Assert-Equal 'AI assistant' (& $candidates '11:00') 'the keyword as a word, in other letters'
    Assert-Equal 'AI assistant' (& $candidates '14:00') 'the person among the attendees'
}

Test 'a meeting with a client bank shows the bank; its brief holds the work of the subjects the note names, late work in red' {
    $ws = New-TestWorkspaceWithMeetings
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{ start = '2026-03-02T14:00:00+01:00'; title = 'Credit memo pilot check-in'; subject_ids = @('credit-memo-drafting') }) }

    $run = Invoke-Register $ws brief 14:00 -Now $Morning
    Assert-Match $run.Output '(?m)^2026-03-02 14:00-14:45 Credit memo pilot check-in, accepted\. Client banks: Harbour Bank\.$' 'the bank of the meeting'
    Invoke-Register $ws morning -Now $Morning | Out-Null

    $harbour = Get-Panel (Read-MorningPage $ws) '14:00'
    Assert-Match $harbour '<dt>Subjects</dt><dd>Credit memo drafting <span class="id">credit-memo-drafting</span></dd>' 'the subject the note names'
    Assert-Equal 'C-2026-001 D-2026-001' (@([regex]::Matches($harbour, '<span class="id">([CD]-[0-9-]+)</span>') | ForEach-Object { $_.Groups[1].Value }) -join ' ') 'records of the brief'
    Assert-Match $harbour '<li>Choose the pilot scope <span class="who">from the sponsor, by 2026-03-06</span> <span class="id">D-2026-001</span>' 'the decision awaited'

    # The note names both subjects: the late commitment of North Bank's subject comes with it.
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{ start = '2026-03-02T14:00:00+01:00'; title = 'Credit memo pilot check-in'; subject_ids = @('credit-memo-drafting', 'kyc-document-reader') }) }
    Invoke-Register $ws morning -Now $Morning | Out-Null

    $both = Get-Panel (Read-MorningPage $ws) '14:00'
    Assert-Match $both '<li>Share the test dataset <span class="who">the data lead owes the PO, <span class="late">due 2026-02-27</span></span> <span class="id">C-2026-002</span></li>' 'a late commitment of the brief'
}

Test 'the agent''s notes give a meeting its sentence on what matters and each decision what it still lacks' {
    $ws = New-TestWorkspaceWithMeetings
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{
                start = '2026-03-02T14:00:00+01:00'; title = 'Credit memo pilot check-in'; subject_ids = @('credit-memo-drafting')
                key   = 'They will ask for the pilot scope [D-2026-001], still undecided.'
                lacks = @{ 'D-2026-001' = "The sponsor's position" }
            }, @{ start = '2026-03-02T09:30:00+01:00'; title = 'Another meeting'; key = 'Not this one.' })
    }

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $page = Read-MorningPage $ws
    Assert-Match (Get-Panel $page '14:00') '<p class="d-key">They will ask for the pilot scope \[D-2026-001\], still undecided\.</p>' 'the sentence on what matters'
    Assert-Match (Get-Panel $page '14:00') '<span class="id">D-2026-001</span> <span class="missing">Still lacks: The sponsor&#x27;s position</span></li>' 'what the decision lacks'
    Assert-True ((Get-Panel $page '09:30') -notmatch 'd-key') 'a note goes to the meeting of another title'
}

Test 'notes that cite a record missing or superseded are left off the page, which says why, and morning prints it' {
    $ws = New-TestWorkspaceWithMeetings
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{
                start = '2026-03-02T14:00:00+01:00'; title = 'Credit memo pilot check-in'
                key   = 'Ask for the memos [C-2026-099].'; lacks = @{ 'D-2026-007' = 'Everything' }
            })
    }

    $run = Invoke-Register $ws morning -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $page = Read-MorningPage $ws
    Assert-True ((Get-Panel $page '14:00') -notmatch 'd-key|Still lacks') 'a note of the refused notes is shown'
    Assert-Match $page '<p class="refused warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> The agent&#39;s notes are not shown: C-2026-099 is not in the register\. D-2026-007 is not in the register\.</p>' 'what the page says'
    Assert-Match $run.Output '(?m)^Not verified: state\\morning\.json\..*\n- C-2026-099 is not in the register\.\n- D-2026-007 is not in the register\.$' 'what morning prints'
}

Test 'brief prints the brief of a meeting of the snapshot for the chat: of today by its time, of another day by its date and time, and every meeting of a day by its date' {
    $ws = New-TestWorkspaceWithMeetings
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{
                start = '2026-03-02T14:00:00+01:00'; title = 'Credit memo pilot check-in'; subject_ids = @('credit-memo-drafting')
                key   = 'They will ask for the pilot scope.'; lacks = @{ 'D-2026-001' = "The sponsor's position" }
            })
    }

    $run = Invoke-Register $ws brief 14:00 -Now $Morning

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal (@(
            'Calendar read at 2026-03-02T07:05:00+01:00.'
            'Calendar occurrence: 2026-03-02T14:00:00+01:00; native ID: unavailable; exact start/title only.'
            ''
            '2026-03-02 14:00-14:45 Credit memo pilot check-in, accepted. Client banks: Harbour Bank.'
            'With: the credit risk lead of Harbour Bank, the data lead'
            'What matters: They will ask for the pilot scope.'
            'Subjects: Credit memo drafting [credit-memo-drafting]'
            'Open commitments:'
            '- Send the pilot timeline [C-2026-001]: the PO owes the credit risk lead, due 2026-03-04'
            'Decisions awaited:'
            "- Choose the pilot scope [D-2026-001]: from the sponsor, by 2026-03-06. Still lacks: The sponsor's position"
        ) -join "`n") $run.Output 'the brief of the 14:00'

    $run = Invoke-Register $ws brief 2026-03-03 10:00 -Now $Morning
    Assert-Equal 0 $run.ExitCode "exit code for another day, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^2026-03-03 10:00-11:00 KYC review, accepted\.$' 'the meeting of another day, its subject not confirmed so its bank unknown'
    Assert-Match $run.Output '(?m)^Subject association unconfirmed\. Discovery candidates: KYC document reader$' 'its subject only suggested'

    $run = Invoke-Register $ws brief 2026-03-03 -Now $Morning
    Assert-Equal 0 $run.ExitCode "exit code for another day without a time, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^2026-03-03 10:00-11:00 KYC review, accepted\.' 'with a date and no time, every meeting of that day'

    $run = Invoke-Register $ws brief -Now $Morning
    Assert-Equal '09:30 11:00 14:00' (@([regex]::Matches($run.Output, '(?m)^2026-03-02 ([0-9:]+)-') | ForEach-Object { $_.Groups[1].Value }) -join ' ') 'without a time, every meeting of today'
    Assert-Match $run.Output '(?m)^Subjects: none of your subjects$' 'a meeting no note names'
}

Test 'brief for a start and an identifier prepares the brief of that one occurrence, and refuses one that is missing or that two meetings match' {
    $ws = New-TestWorkspaceWithMeetings
    $twin = { param($Id) $meeting = New-Meeting '2026-03-02T16:00' '2026-03-02T16:30' 'Pilot sync' 'the tech lead'; $meeting.id = $Id; $meeting }
    Set-Calendar $ws (@($TodaysMeetings) + @((& $twin 'sync-a'), (& $twin 'sync-b')))
    Write-Json (Join-Path $ws 'state\morning.json') @{ meetings = @(@{
                start = '2026-03-02T16:00:00+01:00'; title = 'Pilot sync'; meeting_id = 'sync-b'; subject_ids = @('mobile-onboarding'); key = 'Only the second sync.' })
    }
    $before = Get-WorkspaceSnapshot $ws

    $run = Invoke-Register $ws brief --start 2026-03-02T16:00:00+01:00 --meeting-id sync-b -Now $Morning
    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^Calendar occurrence: 2026-03-02T16:00:00\+01:00; native ID: sync-b\.$' 'the occurrence asked'
    Assert-Match $run.Output '(?m)^What matters: Only the second sync\.$' 'its note'
    Assert-Match $run.Output '(?m)^- Confirm the test scope \[C-2026-004\]' 'the work of its subject'
    Assert-True ($run.Output -notmatch 'sync-a') 'the other occurrence of the same start and title'

    $run = Invoke-Register $ws brief --start 2026-03-02T16:00:00+01:00 --meeting-id sync-a -Now $Morning
    Assert-Equal 0 $run.ExitCode "exit code for the other one, with output: $($run.Output)"
    Assert-True ($run.Output -notmatch 'Only the second sync|C-2026-004') 'the note of the other occurrence borrowed'

    foreach ($case in @(
            @('--start', '2026-03-02T16:00:00+01:00', '--title', 'Pilot sync'),
            @('--start', '2026-03-02T16:00:00+01:00', '--meeting-id', 'sync-c'),
            @('--start', '2026-03-02T17:00:00+01:00', '--title', 'Pilot sync'))) {
        $run = Invoke-Register $ws brief @case -Now $Morning
        Assert-Equal 1 $run.ExitCode "exit code for $($case -join ' '), with output: $($run.Output)"
        Assert-Match $run.Output 'The exact calendar occurrence is missing or ambiguous' "what brief says for $($case -join ' ')"
    }
    $run = Invoke-Register $ws brief --start 2026-03-02T14:00:00+01:00 --title 'Credit memo pilot check-in' -Now $Morning
    Assert-Equal 0 $run.ExitCode "exit code for a unique occurrence without an identifier, with output: $($run.Output)"
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'
}

Test 'brief says when no meeting starts at the time asked, or when the calendar is not read, and writes nothing' {
    $ws = New-TestWorkspaceWithMeetings
    $before = Get-WorkspaceSnapshot $ws

    $run = Invoke-Register $ws brief 15:00 -Now $Morning

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'No meeting of 2026-03-02 starts at 15:00 in the calendar snapshot\. Its meetings start at 09:30, 11:00, 14:00\.' 'what brief says'
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'

    $fresh = New-TestWorkspaceWithSubject
    $run = Invoke-Register $fresh brief 14:00 -Now $Morning
    Assert-Equal 1 $run.ExitCode "exit code without a calendar, with output: $($run.Output)"
    Assert-Match $run.Output 'The calendar is off or was never read' 'what brief says without a calendar'
}
