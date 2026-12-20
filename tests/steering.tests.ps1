# The steering pack: a deck of six slides that the register tool writes for a steering committee,
# views\steering\<date>.html, from the register and the agent's commentary, and that the morning
# page offers five working days ahead.

# Monday 2 March 2026; the retail steering committee meets on Monday 9 March, five working days on.
$SteeringNow = '2026-03-02T07:12:00+01:00'
$Committee = '2026-03-09'

function New-SteeringWorkspace {
    # A workspace of Example Bank seen on Monday 2 March 2026:
    #   mobile-onboarding          value 4, feasibility 4, risk 2, work changes: yes
    #   credit-memo-drafting       Harbour Bank; value 5, feasibility 3; high-risk under the AI Act
    #   complaint-triage-assistant not scored
    #   B-2026-001  onboarding time: baseline 40, target 20 minutes, 31 measured on 27 February
    #   D-2026-001  taken on 20 February by the sponsor
    #   D-2026-002  pending, awaited from the retail steering committee by 9 March
    #   D-2026-003  pending, awaited from the architect
    #   D-2026-004  taken, then superseded by D-2026-005
    #   R-2026-001  urgent; R-2026-002 watch
    #   C-2026-001  the tech lead owes the test accounts, due 25 February: late
    #   C-2026-002  the PO owes the pilot report, due 20 March
    # The calendar snapshot, read today, holds the committee and a meeting of today.
    $workspace = New-TestWorkspace
    $settings = Read-Json (Join-Path $workspace 'settings.json')
    $settings.banks = @('Harbour Bank', 'North Bank')
    Write-Json (Join-Path $workspace 'settings.json') $settings
    $scored = { param($Title, $Value, $Feasibility, $More) New-SubjectOperation (@{ title = $Title; value_score = $Value; value_reason = 'It saves hours.'; feasibility_score = $Feasibility; feasibility_reason = 'The data is at hand.' } + $More) }
    Set-Proposal $workspace @{ operations = @(
            (& $scored 'Mobile onboarding' 4 4 @{ risk_score = 2; risk_reason = 'A person checks each file.'; work_changes = 'yes'; work_changes_reason = 'Branch staff stop keying forms.' }),
            (& $scored 'Credit memo drafting' 5 3 @{ banks = @('Harbour Bank'); ai_act_high_risk = $true; ai_act_reason = 'It feeds a credit decision.' }),
            (New-SubjectOperation @{ title = 'Complaint triage assistant'; horizon = 'later' }),
            @{ op = 'create'; type = 'benefit'; interpreted = $false; fields = @{ title = 'Halve the time to open an account'; subject = 'line 1'; metric = 'Time a customer takes to open an account'; unit = 'minutes'
                    baseline = 40; target = 20; current_value = 31; measured_on = '2026-02-27'; owner = 'the head of retail operations'; evidence_level = 'fact'; source = @{ where = 'inbox/pilot review.md'; read_on = '2026-03-02' } } },
            (New-RecordOperation decision @{ title = 'Open the pilot to two branches'; subject = 'line 1'; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-02-20' }),
            (New-RecordOperation decision @{ title = 'Fund the second wave'; subject = 'line 1'; needed_from = 'the retail steering committee'; needed_by = '2026-03-09' }),
            (New-RecordOperation decision @{ title = 'Choose the hosting'; subject = 'line 2'; needed_from = 'the architect' }),
            (New-RecordOperation decision @{ title = 'Keep the paper option'; subject = 'line 1'; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-02-24' }),
            (New-RecordOperation risk @{ title = 'The pilot branches are not staffed'; subject = 'line 1'; severity = 'urgent' }),
            (New-RecordOperation risk @{ title = 'The scanner supplier may withdraw'; subject = 'line 1' }),
            (New-RecordOperation commitment @{ title = 'Deliver the test accounts'; subject = 'line 1'; owner = 'the tech lead'; owed_to = 'the PO'; due_date = '2026-02-25' }),
            (New-RecordOperation commitment @{ title = 'Write the pilot report'; subject = 'line 1'; owner = 'the PO'; due_date = '2026-03-20' })
        )
    }
    $run = Invoke-Register $workspace apply -Today 2026-02-27
    Assert-Equal 0 $run.ExitCode "exit code when recording the portfolio, with output: $($run.Output)"
    Set-Proposal $workspace @{ operations = @(New-RecordOperation decision @{ title = 'Drop the paper option'; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-02-27'; supersedes = 'D-2026-004' }) }
    $run = Invoke-Register $workspace apply -Today 2026-03-02
    Assert-Equal 0 $run.ExitCode "exit code when superseding the decision, with output: $($run.Output)"
    Set-SteeringCalendar $workspace @(
        @{ start = "${Committee}T10:00:00+01:00"; end = "${Committee}T12:00:00+01:00"; title = 'Retail steering committee'; attendees = @('the sponsor'); status = 'accepted' },
        @{ start = '2026-03-02T14:00:00+01:00'; end = '2026-03-02T15:00:00+01:00'; title = 'Onboarding design session'; attendees = @('the tech lead'); status = 'accepted' }
    )
    $workspace
}

function Set-SteeringCalendar([string]$Workspace, [object[]]$Meetings) {
    # Declares the calendar as read from a folder, and leaves the snapshot the morning routine
    # wrote from it today.
    $connections = Read-Json (Join-Path $Workspace 'connections.json')
    $connections | Add-Member -NotePropertyName calendar -NotePropertyValue @{ mode = 'folder'; folder = 'exports\calendar' } -Force
    Write-Json (Join-Path $Workspace 'connections.json') $connections
    Write-Json (Join-Path $Workspace 'state\calendar.json') @{ read_at = '2026-03-02T07:05:00+01:00'; from = '2026-02-27'; to = '2026-03-16'; meetings = @($Meetings); absences = @() }
}

function Read-Deck([string]$Workspace, [string]$Date = $Committee) {
    [IO.File]::ReadAllText((Join-Path $Workspace "views\steering\$Date.html"), $Utf8)
}

function Get-Slide([string]$Deck, [string]$Id) {
    # The text of a slide, as a reader sees it.
    if ($Deck -match "(?s)<section class=`"slide[^`"]*`" id=`"slide-$Id`".*?</section>") { [Net.WebUtility]::HtmlDecode(($Matches[0] -replace '<[^>]+>', ' ' -replace '\s+', ' ' -replace ' ([.,;:])', '$1').Trim()) }
}

Test 'steering <date> writes the deck of that committee, views\steering\<date>.html: six slides in a fixed order, one per landscape page, readable with no script and no network' {
    $ws = New-SteeringWorkspace

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'views\\steering\\2026-03-09\.html' 'where the deck is'
    $deck = Read-Deck $ws
    Assert-Equal 'title portfolio value decisions risks next' (@([regex]::Matches($deck, '<section class="slide[^"]*" id="slide-([a-z]+)"') | ForEach-Object { $_.Groups[1].Value }) -join ' ') 'the slides, in order'
    Assert-Match $deck '@page\s*\{\s*size:\s*A4 landscape' 'a landscape page'
    Assert-Match $deck '\.slide\s*\{[^}]*break-after:\s*page' 'one slide per page'
    Assert-Match $deck '\.slide\s*\{[^}]*break-inside:\s*avoid' 'a slide never cut'
    Assert-True ($deck -notmatch '(?i)<script|<link|<img|https?:|@import|url\(') 'the deck needs a script or the network'
    Assert-Match (Get-Slide $deck 'title') 'Retail steering committee .*Monday 9 March 2026' 'the title slide names the meeting of the calendar and its date'
    Assert-Match (Get-Slide $deck 'title') 'Generated: 2026-03-02T07:12:00\+01:00\.' 'the title slide carries the stamp'
    Assert-Match (Get-Slide $deck 'next') '\b6 / 6\b' 'the slide number'
}

Test 'the portfolio slide ranks the scored subjects by value times feasibility with risk, the AI Act mark and whether the work changes beside the score, then names those not scored' {
    $ws = New-SteeringWorkspace

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $slide = Get-Slide (Read-Deck $ws) 'portfolio'
    Assert-Match $slide 'Rank Use case Value x feasibility Value Feasibility Risk AI Act Work changes 1 Mobile onboarding \[mobile-onboarding\] 16 4 4 2 - Yes 2 Credit memo drafting \[credit-memo-drafting\] Harbour Bank 15 5 3 - High-risk -' 'the ranked rows'
    Assert-Match $slide 'Not scored yet: Complaint triage assistant \[complaint-triage-assistant\]\.' 'the subjects not scored'
}

function Get-DeckText([string]$Deck) {
    # The text of the whole deck, as a reader sees it.
    [Net.WebUtility]::HtmlDecode(($Deck -replace '(?s)<head>.*?</head>', '' -replace '<[^>]+>', ' ' -replace '\s+', ' ').Trim())
}

function Assert-DeckWhole([string]$Workspace, [string]$Deck) {
    # Every slide numbered out of the slides built, the deck verified.
    $count = [regex]::Matches($Deck, '<section class="slide').Count
    $numbers = @([regex]::Matches($Deck, '<footer class="s-foot">.*?<span>(\d+) / (\d+)</span></footer>') | ForEach-Object { "$($_.Groups[1].Value)/$($_.Groups[2].Value)" })
    Assert-Equal ((1..$count | ForEach-Object { "$_/$count" }) -join ' ') ($numbers -join ' ') 'the slide numbers'
    Assert-True ($Deck -notmatch 'And \d+ more') 'a list of the deck is cut short'
    Assert-Equal 0 (Invoke-Register $Workspace verify "views\steering\$Committee.html").ExitCode 'verify on the deck'
}

foreach ($count in 9, 15) {
    Test "the portfolio slide hides no subject: with $count scored, the ranking goes on over slides of the same title marked as continued, and the high-risk one ranked last is there with its mark" {
        $ws = New-SteeringWorkspace
        $more = @(for ($i = 3; $i -lt $count; $i++) { New-SubjectOperation @{ title = "Use case $i for the branch advisers of Example Bank"; value_score = 4; value_reason = 'It saves hours.'; feasibility_score = 2; feasibility_reason = 'The data is scattered.' } })
        $more += New-SubjectOperation @{ title = 'Fraud alert explanation for branch advisers'; value_score = 1; value_reason = 'It helps a little.'; feasibility_score = 1; feasibility_reason = 'Nothing is ready.'; ai_act_high_risk = $true; ai_act_reason = 'It feeds a fraud decision.' }
        Set-Proposal $ws @{ operations = $more }
        Assert-Equal 0 (Invoke-Register $ws apply -Today 2026-03-02).ExitCode 'exit code when recording the subjects'

        $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

        Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
        $deck = Read-Deck $ws
        $text = Get-DeckText $deck
        foreach ($title in @(3..($count - 1) | ForEach-Object { "Use case $_ for the branch advisers of Example Bank" }) + 'Mobile onboarding', 'Credit memo drafting') { Assert-Match $text ([regex]::Escape($title)) "the subject $title" }
        Assert-Match $text "\b$count Fraud alert explanation for branch advisers \[fraud-alert-explanation-for-branch-advisers\] 1 1 1 - High-risk" 'the high-risk subject ranked last, with its mark'
        $slides = if ($deck -match '<h2 id="h-portfolio">The portfolio, ranked \(1/(\d)\)</h2>') { [int]$Matches[1] }
        Assert-True ($slides -gt 1) 'the first portfolio slide, marked as continued'
        Assert-Match $deck "<h2 id=`"h-portfolio-$slides`">The portfolio, ranked \($slides/$slides\)</h2>" 'the last portfolio slide'
        Assert-Equal "title $((1..$slides | ForEach-Object { 'portfolio' }) -join ' ') value decisions risks next" (@([regex]::Matches($deck, '<section class="slide[^"]*" id="slide-([a-z]+)') | ForEach-Object { $_.Groups[1].Value }) -join ' ') 'the slides, in order'
        Assert-DeckWhole $ws $deck
    }
}

Test 'every list slide hides nothing: benefits, decisions, risks and commitments late beyond what a slide holds go on over slides of the same title marked as continued, in French too' {
    $ws = New-SteeringWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.languages.sponsor = 'fr'
    Write-Json (Join-Path $ws 'settings.json') $settings
    $source = @{ where = 'inbox/pilot review.md'; read_on = '2026-03-02' }
    Set-Proposal $ws @{ operations = @(
            for ($i = 1; $i -le 12; $i++) {
                @{ op = 'create'; type = 'benefit'; interpreted = $false; fields = @{ title = "Gain $i of the onboarding pilot"; subject = 'mobile-onboarding'; metric = 'Minutes per file'; unit = 'minutes'; baseline = 40; target = 20; current_value = 31; measured_on = '2026-03-02'; owner = 'the head of retail operations'; evidence_level = 'fact'; source = $source } }
                New-RecordOperation decision @{ title = "Taken decision $i of the pilot"; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-03-02' }
                New-RecordOperation decision @{ title = "Committee decision $i of the pilot"; needed_from = 'the retail steering committee'; needed_by = '2026-03-20' }
                New-RecordOperation decision @{ title = "Other decision $i of the pilot"; needed_from = 'the architect' }
                New-RecordOperation risk @{ title = "Risk $i of the pilot" }
                New-RecordOperation commitment @{ title = "Late commitment $i of the pilot"; owner = 'the tech lead'; due_date = '2026-02-26' }
            })
    }
    Assert-Equal 0 (Invoke-Register $ws apply -Today 2026-03-02).ExitCode 'exit code when recording the records'

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    $text = Get-DeckText $deck
    foreach ($kind in 'Gain', 'Taken decision', 'Committee decision', 'Other decision', 'Risk', 'Late commitment') {
        foreach ($i in 1..12) { Assert-Match $text "\b$kind $i of (?:the|the onboarding) pilot\b" "$kind $i" }
    }
    $french = Read-Json (Join-Path $KitRoot 'workspace-template\tools\labels\fr.json')
    foreach ($id in 'value', 'decisions', 'risks') {
        $heading = [regex]::Escape($french.steering."$(if ($id -eq 'value') { 'value_heading' } else { "${id}_heading" })")
        Assert-Match ([Net.WebUtility]::HtmlDecode($deck)) "<h2 id=`"h-$id-2`">$heading \(2/\d\)</h2>" "the $id slide continued"
    }
    Assert-DeckWhole $ws $deck
}

function Get-SlideCount([string]$Deck, [string]$Id) {
    # How many slides a list slide takes: the first, then each continued one.
    [regex]::Matches($Deck, "<section class=`"slide[^`"]*`" id=`"slide-$Id(?:-\d+)?`"").Count
}

Test 'a list slide holds the rows their estimated height allows, not a fixed number: long titles carry the rows of each list slide over to continued slides, and every title is there' {
    $ws = New-SteeringWorkspace
    $long = ' for the branch advisers, the call centre and the private banking arm of Example Bank in every region'
    Set-Proposal $ws @{ operations = @(
            for ($i = 1; $i -le 4; $i++) {
                @{ op = 'create'; type = 'benefit'; interpreted = $false; fields = @{ title = "Gain $i of the pilot$long$long"; subject = 'mobile-onboarding'; metric = 'Minutes per file'; unit = 'minutes'; baseline = 40; target = 20; current_value = 31; measured_on = '2026-03-02'; owner = 'the head of retail operations'; evidence_level = 'fact'; source = @{ where = 'inbox/pilot review.md'; read_on = '2026-03-02' } } }
                New-RecordOperation decision @{ title = "Taken decision $i$long"; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-03-02' }
                New-RecordOperation risk @{ title = "Risk $i$long$long" }
                New-RecordOperation commitment @{ title = "Late commitment $i$long$long"; owner = 'the tech lead'; due_date = '2026-02-26' }
            }
            for ($i = 1; $i -le 3; $i++) {
                New-SubjectOperation @{ title = "Use case $i$long$long"; value_score = 3; value_reason = 'It saves hours.'; feasibility_score = 3; feasibility_reason = 'The data is at hand.' }
                New-RecordOperation decision @{ title = "Committee decision $i$long"; needed_from = 'the retail steering committee'; needed_by = '2026-03-20' }
            }
            New-RecordOperation decision @{ title = "Other decision 1$long"; needed_from = 'the architect' }
        )
    }
    Assert-Equal 0 (Invoke-Register $ws apply -Today 2026-03-02).ExitCode 'exit code when recording the records'

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    # Five subjects, five benefits, six decisions taken, four awaited from the committee and two
    # from others, six risks and five commitments late: what a slide of short titles holds. The
    # titles of a hundred characters fill two lines, those of two hundred four.
    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    foreach ($id in 'portfolio', 'value', 'decisions', 'risks') { Assert-True ((Get-SlideCount $deck $id) -gt 1) "the $id slide continued, with long titles" }
    $text = Get-DeckText $deck
    foreach ($title in @(1..4 | ForEach-Object { "Gain $_ of the pilot", "Taken decision $_", "Risk $_", "Late commitment $_" }) + @(1..3 | ForEach-Object { "Use case $_", "Committee decision $_" }) + 'Other decision 1') {
        Assert-Match $text ([regex]::Escape("$title$long")) "the title $title"
    }
    Assert-DeckWhole $ws $deck
}

Test 'a run of letters longer than a line counts as the lines it fills once wrapped: four risks each holding an identifier of 140 letters go on to a continued slide' {
    $ws = New-SteeringWorkspace
    $run = 'EXAMPLEBANK' * 13 -replace '^(.{140}).*', '$1'
    Set-Proposal $ws @{ operations = @(1..4 | ForEach-Object { New-RecordOperation risk @{ title = "Risk $_ $run" } }) }
    Assert-Equal 0 (Invoke-Register $ws apply -Today 2026-03-02).ExitCode 'exit code when recording the records'

    $result = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $result.ExitCode "exit code, with output: $($result.Output)"
    $deck = Read-Deck $ws
    Assert-True ((Get-SlideCount $deck 'risks') -gt 1) 'the risks slide continued'
    Assert-DeckWhole $ws $deck
}

Test 'the commentary of a slide counts in what it holds: eight risks share a slide with a sentence of commentary, and go on to a continued slide under a commentary of four lines' {
    $ws = New-SteeringWorkspace
    Set-Proposal $ws @{ operations = @(for ($i = 1; $i -le 6; $i++) { New-RecordOperation risk @{ title = "Risk $i of the pilot" } }) }
    Assert-Equal 0 (Invoke-Register $ws apply -Today 2026-03-02).ExitCode 'exit code when recording the risks'
    Write-Json (Join-Path $ws 'state\steering.json') @{ risks = 'The test accounts are late [C-2026-001].' }

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    Assert-Equal 1 (Get-SlideCount (Read-Deck $ws) 'risks') 'the risks slides, under one sentence'

    $sentence = ' The branches of the pilot wait on them, and the committee should know that the second wave depends on the same accounts.'
    Write-Json (Join-Path $ws 'state\steering.json') @{ risks = "The test accounts are late [C-2026-001].$sentence$sentence$sentence" }
    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $deck = Read-Deck $ws
    Assert-Equal 2 (Get-SlideCount $deck 'risks') 'the risks slides, under four lines'
    $text = Get-DeckText $deck
    foreach ($i in 1..6) { Assert-Match $text "\bRisk $i of the pilot \[R-" "risk $i" }
    Assert-DeckWhole $ws $deck
}

Test 'the value slide sets each benefit in play against its target: baseline, latest value with the day it was measured, target and who measures it' {
    $ws = New-SteeringWorkspace

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $slide = Get-Slide (Read-Deck $ws) 'value'
    Assert-Match $slide '^Value delivered Benefit Baseline Latest value Target Measured by Halve the time to open an account \[B-2026-001\] Mobile onboarding . Time a customer takes to open an account 40 minutes 31 minutes measured 27 Feb 2026 20 minutes the head of retail operations' 'the benefit against its target'
}

Test 'the decisions slide lists those taken since the last committee and those awaited, from the committee first; a superseded decision is never shown' {
    $ws = New-SteeringWorkspace

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $slide = Get-Slide (Read-Deck $ws) 'decisions'
    Assert-Match $slide 'Taken since 9 Feb 2026 Open the pilot to two branches \[D-2026-001\] the sponsor, 20 Feb 2026 Drop the paper option \[D-2026-005\] the sponsor, 27 Feb 2026 Awaited from the committee Fund the second wave \[D-2026-002\] from the retail steering committee, by 9 Mar 2026 Awaited from others Choose the hosting \[D-2026-003\] from the architect' 'the decisions'
    Assert-True ($slide -notmatch 'D-2026-004') "the superseded decision is shown: $slide"

    # With a deck of the last committee stored, the decisions are those taken since it met.
    Copy-Item (Join-Path $ws "views\steering\$Committee.html") (Join-Path $ws 'views\steering\2026-02-23.html')
    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $slide = Get-Slide (Read-Deck $ws) 'decisions'
    Assert-Match $slide 'Taken since 23 Feb 2026 Drop the paper option \[D-2026-005\]' 'the decisions since the last deck'
    Assert-True ($slide -notmatch 'D-2026-001') "a decision taken before the last committee is shown: $slide"
}

Test 'a decision is awaited from the committee when who it is needed from names the committee or a steering word, as a whole word, whatever the case' {
    $ws = New-SteeringWorkspace
    Set-Proposal $ws @{ operations = @(
            (New-RecordOperation decision @{ title = 'Approve the pilot budget'; needed_from = 'The Committee' }),
            (New-RecordOperation decision @{ title = 'Name the data owner'; needed_from = 'the subcommittee chair' })
        )
    }
    Invoke-Register $ws apply -Today 2026-03-02 | Out-Null

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $slide = Get-Slide (Read-Deck $ws) 'decisions'
    Assert-Match $slide 'Awaited from the committee Fund the second wave \[D-2026-002\] from the retail steering committee, by 9 Mar 2026 Approve the pilot budget \[D-2026-006\] from The Committee Awaited from others Choose the hosting \[D-2026-003\] from the architect Name the data owner \[D-2026-007\] from the subcommittee chair' 'the decisions awaited'
}

Test 'the risks slide lists the open risks, the urgent first, and the commitments late, in red with how late they are' {
    $ws = New-SteeringWorkspace

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $deck = Read-Deck $ws
    $slide = Get-Slide $deck 'risks'
    Assert-Match $slide 'Open risks Urgent The pilot branches are not staffed \[R-2026-001\] Mobile onboarding Watch The scanner supplier may withdraw \[R-2026-002\] Mobile onboarding Commitments late Deliver the test accounts \[C-2026-001\] the tech lead owes it, due 25 Feb 2026, 5 day\(s\) late' 'the risks and the commitment late'
    Assert-True ($slide -notmatch 'C-2026-002') "a commitment not late is shown: $slide"
    Assert-Match $deck '<span class="late">[^<]*<svg[^>]*>.*?</svg> due 25 Feb 2026' 'the commitment late is in red'
}

Test 'verify checks a deck as it checks the weekly synthesis: it passes on the deck written, and fails once a record it cites is superseded, or when its stamp is cut' {
    $ws = New-SteeringWorkspace
    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    $run = Invoke-Register $ws verify "views\steering\$Committee.html"

    Assert-Equal 0 $run.ExitCode "exit code on the deck written, with output: $($run.Output)"
    Assert-Match $run.Output '^Verified: views\\steering\\2026-03-09\.html carries its stamp, and the \d+ record\(s\)' 'output'

    $path = Join-Path $ws "views\steering\$Committee.html"
    $deck = [IO.File]::ReadAllText($path, $Utf8)
    [IO.File]::WriteAllText($path, [regex]::Replace($deck, '<p>Register state: [^<]*</p>', ''), $Utf8)
    $run = Invoke-Register $ws verify "views\steering\$Committee.html"
    Assert-Equal 1 $run.ExitCode "exit code with the stamp cut, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^- The stamp is absent' 'the stamp cut'

    [IO.File]::WriteAllText($path, $deck, $Utf8)
    Set-Proposal $ws @{ operations = @(New-RecordOperation decision @{ title = 'Fund the second wave from the Q3 budget'; status = 'taken'; decided_by = 'the sponsor'; date_of_fact = '2026-03-03'; supersedes = 'D-2026-002' }) }
    Invoke-Register $ws apply -Today 2026-03-03 | Out-Null
    $run = Invoke-Register $ws verify "views\steering\$Committee.html"
    Assert-Equal 1 $run.ExitCode "exit code once a record it cites is superseded, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^- D-2026-002 is superseded by D-2026-006\.$' 'the record superseded'
}

Test 'the agent''s commentary of state\steering.json goes on its slides, citing records as a view does, and the next steps on the last slide; a commentary citing a superseded record is refused and nothing is written' {
    $ws = New-SteeringWorkspace
    Write-Json (Join-Path $ws 'state\steering.json') @{
        headline   = 'Onboarding is on track; the committee is asked to fund the second wave [D-2026-002].'
        portfolio  = 'Mobile onboarding leads the portfolio [mobile-onboarding].'
        value      = 'Onboarding time is down from 40 to 31 minutes [B-2026-001].'
        decisions  = 'One decision is asked of the committee today [D-2026-002].'
        risks      = 'The test accounts are late [C-2026-001].'
        next_steps = @('The PO writes the pilot report by 20 March [C-2026-002].', 'The tech lead delivers the test accounts [C-2026-001].')
    }

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    Assert-Match (Get-Slide $deck 'title') 'Onboarding is on track; the committee is asked to fund the second wave \[D-2026-002\]\.' 'the headline'
    Assert-Match (Get-Slide $deck 'portfolio') '^The portfolio, ranked Mobile onboarding leads the portfolio \[mobile-onboarding\]\. Rank' 'the sentence of the portfolio slide'
    Assert-Match (Get-Slide $deck 'value') 'Onboarding time is down from 40 to 31 minutes \[B-2026-001\]\.' 'the sentence of the value slide'
    Assert-Match (Get-Slide $deck 'decisions') 'One decision is asked of the committee today \[D-2026-002\]\.' 'the sentence of the decisions slide'
    Assert-Match (Get-Slide $deck 'risks') 'The test accounts are late \[C-2026-001\]\.' 'the sentence of the risks slide'
    Assert-Match (Get-Slide $deck 'next') '^Next steps 1 The PO writes the pilot report by 20 March \[C-2026-002\]\. 2 The tech lead delivers the test accounts \[C-2026-001\]\.' 'the next steps'
    Assert-Equal 0 (Invoke-Register $ws verify "views\steering\$Committee.html").ExitCode 'verify on the deck with its commentary'

    Remove-Item (Join-Path $ws "views\steering\$Committee.html")
    Write-Json (Join-Path $ws 'state\steering.json') @{ headline = 'The paper option is kept [D-2026-004].'; next_steps = @('Ask the architect [D-2026-099].') }
    $before = Get-WorkspaceSnapshot $ws

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 1 $run.ExitCode "exit code with a superseded record cited, with output: $($run.Output)"
    Assert-Match $run.Output 'Not verified: state\\steering\.json' 'output'
    Assert-Match $run.Output '(?m)^- D-2026-004 is superseded by D-2026-005\.$' 'the superseded record'
    Assert-Match $run.Output '(?m)^- D-2026-099 is not in the register\.$' 'the missing record'
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'
}

Test 'steering writes no deck that verify would fail, as one whose record text cites a superseded record, and says why; the morning page then still offers the pack' {
    $ws = New-SteeringWorkspace
    Set-Proposal $ws @{ operations = @(New-RecordOperation risk @{ title = 'The branches may reopen the paper option [D-2026-004]'; subject = 'mobile-onboarding' }) }
    $run = Invoke-Register $ws apply -Today 2026-03-02
    Assert-Equal 0 $run.ExitCode "exit code when recording the risk, with output: $($run.Output)"
    $before = Get-WorkspaceSnapshot $ws

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output 'Not verified: views\\steering\\2026-03-09\.html' 'output'
    Assert-Match $run.Output '(?m)^- D-2026-004 is superseded by D-2026-005\.$' 'the superseded record'
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'
    $run = Invoke-Register $ws morning -Now $SteeringNow
    Assert-Match $run.Output '(?m)^Steering pack to offer: Retail steering committee on 2026-03-09\.$' 'the pack still offered'
}

Test 'the deck takes the sponsor''s language, as the weekly synthesis does: its labels, its dates and its stamp, and verify recognises it' {
    $ws = New-SteeringWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.languages.sponsor = 'fr'
    Write-Json (Join-Path $ws 'settings.json') $settings

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    Assert-Match $deck '<html lang="fr">' 'the language of the deck'
    $french = Read-Json (Join-Path $KitRoot 'workspace-template\tools\labels\fr.json')
    Assert-Match (Get-Slide $deck 'title') ([regex]::Escape($french.steering.kicker) + ' Retail steering committee lundi 9 mars 2026') 'the title slide in French'
    Assert-Match (Get-Slide $deck 'title') ([regex]::Escape((($french.stamp.generated -f '2026-03-02T07:12:00+01:00') -replace ' ([.,;:])', '$1'))) 'the stamp in French'
    Assert-Match (Get-Slide $deck 'value') ('^' + [regex]::Escape($french.steering.value_heading)) 'a heading in French'
    Assert-Equal 0 (Invoke-Register $ws verify "views\steering\$Committee.html").ExitCode 'verify on the deck in French'
}

Test 'a decimal value of a benefit is written as the sponsor''s language writes numbers' {
    $ws = New-SteeringWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.languages.sponsor = 'fr'
    Write-Json (Join-Path $ws 'settings.json') $settings
    Set-Proposal $ws @{ operations = @(@{ op = 'update'; id = 'B-2026-001'; interpreted = $false; fields = @{ current_value = 27.5; measured_on = '2026-03-02' }; source = @{ where = 'inbox/pilot figures.md'; read_on = '2026-03-02' } }) }
    Invoke-Register $ws apply -Today 2026-03-02 | Out-Null

    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null

    Assert-Match (Get-Slide (Read-Deck $ws) 'value') '\b27,5 minutes\b' 'the value in French'
}

Test 'a deck template of the organisation in the workspace replaces the kit''s for that workspace; one that leaves out a place to fill is refused and writes nothing' {
    $ws = New-SteeringWorkspace
    $kitTemplate = Join-Path $ws 'tools\templates\steering.html'
    $kitBefore = (Get-FileHash $kitTemplate).Hash
    New-Item -ItemType Directory -Path (Join-Path $ws 'templates') | Out-Null
    [IO.File]::WriteAllText((Join-Path $ws 'templates\steering.html'), "<!doctype html><html lang=`"{{language}}`"><head><title>Harbour Group | {{title}}</title><style>.slide { break-after: page; }</style></head><body class=`"group-brand`">`n{{slides}}`n<p class=`"conf one`" data-note=`"on paper only`">Printed // Harbour Group, confidential</p></body></html>", $Utf8)

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    Assert-Match $deck '<title>Harbour Group \| Steering pack, Retail steering committee, Monday 9 March 2026</title>' 'the title of the organisation'
    Assert-Match $deck '<body class="group-brand">\s*<section class="slide cover" id="slide-title"' 'the slides in the organisation''s page'
    Assert-Equal $kitBefore (Get-FileHash $kitTemplate).Hash "the kit's template"

    [IO.File]::WriteAllText((Join-Path $ws 'templates\steering.html'), '<html><body>{{slides}}</body></html>', $Utf8)
    $before = Get-WorkspaceSnapshot $ws
    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow
    Assert-Equal 1 $run.ExitCode "exit code with a template that lacks places, with output: $($run.Output)"
    Assert-Match $run.Output 'templates\\steering\.html lacks \{\{language\}\}, \{\{title\}\}' 'the places it lacks'
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'
}

Test 'a meeting title holding a place to fill is written as it is, never filled' {
    $ws = New-SteeringWorkspace
    Set-SteeringCalendar $ws @(@{ start = "${Committee}T10:00:00+01:00"; end = "${Committee}T12:00:00+01:00"; title = 'Retail steering committee {{slides}} {{language}}'; attendees = @('the sponsor'); status = 'accepted' })

    $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    $deck = Read-Deck $ws
    Assert-Match $deck '<title>Steering pack, Retail steering committee \{\{slides\}\} \{\{language\}\}, Monday 9 March 2026</title>' 'the title as the calendar gives it'
    Assert-Equal 6 ([regex]::Matches($deck, '<section class="slide').Count) 'the slides, written once'
}

$script:GuardWorkspace = $null
foreach ($added in '<script>alert(1)</script>', '<SCRIPT src="brand.js"></SCRIPT>', '<iframe src="brand.html"></iframe>', '<object data="brand.svg"></object>', '<embed src="brand.svg">',
        '<meta http-equiv="refresh" content="0; url=brand.html">', '<div onclick="go()">Harbour Group</div>', '<body onload = "go()">',
        '<style>@import "brand.css";</style>', '<style>@import url(https://fonts.example.com/brand.css);</style>',
        '<link rel="stylesheet" href="https://fonts.example.com/brand.css">', '<style>body { background: url(http://cdn.example.com/logo.png); }</style>', '<style>body { background: url( "//cdn.example.com/logo.png"); }</style>',
        '<img src="https://cdn.example.com/logo.png">', '<img src="//cdn.example.com/logo.png">', "<img src='//cdn.example.com/logo.png'>", '<img srcset="logo.png 1x, https://cdn.example.com/logo2.png 2x">', '<img srcset="logo.png 1x, //cdn.example.com/logo2.png 2x">',
        '<a href="http://intranet.example.com/">Harbour Group</a>',
        # An address hidden behind a character reference or a CSS escape, a file share, a script
        # address, and any address that is not an embedded image or a place in the page.
        '<img src="&#104;ttps://cdn.example.com/a.png">', '<img src="&#47;&#47;cdn.example.com/b.png">', '<img src="&colon;//cdn.example.com/b.png">',
        '<style>body { background: url(\68ttps://cdn.example.com/c.png); }</style>', '<style>body { background: image-set("\68ttps://cdn.example.com/h.png" 1x); }</style>',
        '<style>body { background: image-set("data:image/png;base64,iVBORw0KGgo=" 1x, "https://cdn.example.com/h2.png" 2x); }</style>', '<style>body { background: url(brand/logo.png); }</style>',
        '<style>@import url(data:text/css;base64,QGltcG9ydCB1cmwoaHR0cHM6Ly9jZG4uZXhhbXBsZS5jb20veC5jc3MpOw==);</style>',
        '<img src="\\files.example.com\share\d.png">', '<link rel="stylesheet" href="\\files.example.com\f.css">', '<base href="\\files.example.com\"><link rel="icon" href="g.ico">',
        '<a href="javascript:alert(1)">Harbour Group</a>', '<img src="logo.png">', '<img srcset="data:image/png;base64,iVBORw0KGgo= 1x, //cdn.example.com/x.png 2x">',
        '<svg><use href="//cdn.example.com/e.svg#i"/></svg>', '<svg><image xlink:href="brand.svg"/></svg>', '<form action="//forms.example.com/"></form>', '<video poster="cover.png"></video>',
        '<table background="paper.png"></table>', '<a href="#x" ping="https://track.example.com/">Harbour Group</a>', '<link rel="preload" as="image" imagesrcset="//cdn.example.com/x.png 1x">',
        '<img alt=">" onerror="go()" src="data:image/png;base64,iVBORw0KGgo=">', '<img/onerror="go()" src="data:image/png;base64,iVBORw0KGgo=">', '<meta name=">" http-equiv="refresh" content="0; url=brand.html">',
        '<link rel="stylesheet" href="data:text/css;base64,Ym9keXtiYWNrZ3JvdW5kOnVybChodHRwczovL2Nkbi5leGFtcGxlLmNvbS94LnBuZyl9">',
        # image-set() takes an address from a variable or behind a comment: it is refused whole.
        '<style>body { --u: "https://cdn.example.com/v.png"; background-image: image-set(var(--u)); }</style>', '<style>body { background-image: -webkit-image-set(var(--u) 1x); }</style>',
        '<style>body { background-image: image-set(/*"data:image/x*/''https://cdn.example.com/k.png''); }</style><!-- " ) -->', '<style>body { background: IMAGE-SET("data:image/png;base64,iVBORw0KGgo=" 1x); }</style>',
        # A frame runs an embedded image as a page; a link reads an embedded image as a style sheet.
        '</head><frameset rows="*"><frame src="data:image/svg+xml;base64,PHN2Zy8+"></frameset><head>', '<link rel="stylesheet" href="data:image/png;base64,Ym9keXt9">',
        '<LINK rel="icon" href="data:image/png;base64,iVBORw0KGgo=">', '<style>div { background-image: attr(data-u type(<url>)); }</style>') {
    Test "a deck template of the organisation that could run a script or call the network is refused and writes nothing: $added" {
        # One workspace for every template of this table: each leaves it as it found it.
        if (-not $script:GuardWorkspace) { $script:GuardWorkspace = New-SteeringWorkspace; New-Item -ItemType Directory -Path (Join-Path $script:GuardWorkspace 'templates') | Out-Null }
        $ws = $script:GuardWorkspace
        $before = Get-WorkspaceSnapshot $ws
        [IO.File]::WriteAllText((Join-Path $ws 'templates\steering.html'), "<!doctype html><html lang=`"{{language}}`"><head><title>{{title}}</title>$added</head><body>{{slides}}</body></html>", $Utf8)

        $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

        Remove-Item (Join-Path $ws 'templates\steering.html')
        Assert-Equal 1 $run.ExitCode "exit code, with output: $($run.Output)"
        Assert-Match $run.Output 'The template templates\\steering\.html holds a script or calls the network\. Nothing was written\.' 'the reason'
        Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'
    }
}

Test 'a deck template of the organisation is accepted when it reaches nothing outside the page: the kit''s own, and a rebranded copy whose logo is embedded as data' {
    $ws = $script:GuardWorkspace
    $kit = [IO.File]::ReadAllText((Join-Path $ws 'tools\templates\steering.html'), $Utf8)
    $logo = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    $rebranded = $kit.Replace('--brand: #0f5661;', '--brand: #aa0000;').Replace('</style>', ".deck { background-image: url(`"$logo`"); } .mark-x { background: url($logo); }</style>").Replace('<main class="deck">', "<main class=`"deck`" data-org=`"example-bank`"><img class=`"logo`" src=`"$logo`" alt=`"Example Bank &amp; partners`"><a href=`"#slide-title`">Top</a>")
    foreach ($template in $kit, $rebranded) {
        [IO.File]::WriteAllText((Join-Path $ws 'templates\steering.html'), $template, $Utf8)

        $run = Invoke-Register $ws steering $Committee -Now $SteeringNow

        Remove-Item (Join-Path $ws 'templates\steering.html')
        Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    }
    Assert-Match (Read-Deck $ws) ([regex]::Escape("<img class=`"logo`" src=`"$logo`"")) 'the logo of the organisation'
}

Test 'steering alone names the committee whose pack to offer and the day its decisions are taken since, and writes nothing; a date that is not one is refused' {
    $ws = New-SteeringWorkspace
    $before = Get-WorkspaceSnapshot $ws

    $run = Invoke-Register $ws steering -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal 'Steering committee to prepare: Retail steering committee on 2026-03-09, decisions taken since 2026-02-09. Write its deck with: steering 2026-03-09' $run.Output 'output'
    Assert-Equal $before (Get-WorkspaceSnapshot $ws) 'files of the workspace'

    $run = Invoke-Register $ws steering 'next monday' -Now $SteeringNow
    Assert-Equal 1 $run.ExitCode "exit code with no date, with output: $($run.Output)"
    Assert-Match $run.Output 'steering takes the date of the committee' 'output'
}

function Get-FirstBlockOf([string]$Workspace) {
    $page = [IO.File]::ReadAllText((Join-Path $Workspace 'views\morning.html'), $Utf8)
    if ($page -match '(?s)<section class="block pg" id="first".*?</section>') { $Matches[0] }
}

Test 'the morning page offers the steering pack in Do first, with a button that asks the agent to draft it, from five working days before a committee of the calendar until its deck exists; morning prints it to offer' {
    $ws = New-SteeringWorkspace

    $run = Invoke-Register $ws morning -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Match $run.Output '(?m)^Steering pack to offer: Retail steering committee on 2026-03-09\.$' 'what morning prints'
    $block = Get-FirstBlockOf $ws
    Assert-Match $block '<div class="suggest">\s*<p><b>Steering pack:</b> Retail steering committee, Mon 9\. Its pack is not drafted yet\.</p>\s*<span class="btns"><button class="ask btn" type="button" data-ask="Draft the steering pack for Retail steering committee of 2026-03-09">(?:(?!</button>).)*<span class="lbl">Draft the pack</span></button></span>\s*</div>' 'the offer in Do first'

    # Six working days ahead, the committee is not offered yet.
    Set-SteeringCalendar $ws @(@{ start = '2026-03-10T10:00:00+01:00'; end = '2026-03-10T12:00:00+01:00'; title = 'Retail steering committee'; attendees = @('the sponsor'); status = 'accepted' })
    $run = Invoke-Register $ws morning -Now $SteeringNow
    Assert-True ($run.Output -notmatch 'Steering pack to offer') "a committee six working days ahead is offered: $($run.Output)"
    Assert-True ((Get-FirstBlockOf $ws) -notmatch 'Steering pack') 'a committee six working days ahead is on the page'

    # Once its deck exists, it is no longer offered.
    Set-SteeringCalendar $ws @(@{ start = "${Committee}T10:00:00+01:00"; end = "${Committee}T12:00:00+01:00"; title = 'Retail steering committee'; attendees = @('the sponsor'); status = 'accepted' })
    Invoke-Register $ws steering $Committee -Now $SteeringNow | Out-Null
    $run = Invoke-Register $ws morning -Now $SteeringNow
    Assert-True ($run.Output -notmatch 'Steering pack to offer') "a committee whose deck exists is offered: $($run.Output)"
}

Test 'the words that show a steering committee in a meeting title are a setting, steering_words, "steering committee" by default, whatever the case' {
    $template = Read-Json (Join-Path $KitRoot 'workspace-template\settings.json')
    Assert-Equal 'steering committee' (@($template.steering_words) -join ', ') 'the default words'

    $ws = New-SteeringWorkspace
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings.steering_words = @('Portfolio Board')
    Write-Json (Join-Path $ws 'settings.json') $settings
    Set-SteeringCalendar $ws @(
        @{ start = '2026-03-04T10:00:00+01:00'; end = '2026-03-04T12:00:00+01:00'; title = 'Retail steering committee'; attendees = @('the sponsor'); status = 'accepted' },
        @{ start = '2026-03-06T10:00:00+01:00'; end = '2026-03-06T12:00:00+01:00'; title = 'Q1 portfolio board'; attendees = @('the sponsor'); status = 'accepted' }
    )

    $run = Invoke-Register $ws morning -Now $SteeringNow

    Assert-Equal 0 $run.ExitCode "exit code, with output: $($run.Output)"
    Assert-Equal 'Steering pack to offer: Q1 portfolio board on 2026-03-06.' (@($run.Output -split "`n" | Where-Object { $_ -like 'Steering pack to offer*' }) -join ' | ') 'the committee offered'
}

Test 'the kit ships the steering routine and the deck template, and the workspace rules say where a deck template of the organisation goes and how the commentary is written' {
    $rules = Get-Content -LiteralPath (Join-Path $KitRoot 'workspace-template\AGENTS.md') -Raw -Encoding UTF8
    Assert-Match $rules 'A template of the organisation goes in `templates/steering\.html` in this workspace' 'where the deck template of the organisation goes'
    Assert-Match $rules '`steering_words`: as `\["steering committee"\]`' 'the setting'
    Assert-Match $rules 'A decision the steering committee is to take is recorded with `needed_from` `the steering committee`' 'how a decision of the committee is recorded'
    Assert-Match (Get-Content -LiteralPath (Join-Path $KitRoot 'routines\collect\SKILL.md') -Raw -Encoding UTF8) '`needed_from` who must make it \(`the steering committee` when it is the committee''s to take\)' 'the collect records it so'
    Assert-Match $rules '\{ "headline": "\.\.\.", "portfolio": "\.\.\.", "value": "\.\.\.", "decisions": "\.\.\.", "risks": "\.\.\.", "next_steps": \[' 'the commentary'
    $routine = Get-Content -LiteralPath (Join-Path $KitRoot 'routines\steering\SKILL.md') -Raw -Encoding UTF8
    Assert-Match $routine '`verify views/steering/2026-03-09\.html`' 'the routine verifies the deck'
    Assert-Match $routine 'a deck that fails is never offered' 'a deck that fails'
    Assert-True ($routine -notmatch '(?i)delete the deck') 'the routine has the agent delete a deck, a view only the register tool writes'
    Assert-Match $routine 'You send nothing' 'the routine sends nothing'
    $template = Join-Path $KitRoot 'workspace-template\tools\templates\steering.html'
    Assert-True ([IO.File]::ReadAllBytes($template)[0] -ne 0xEF) 'the deck template opens with a byte order mark'
    # A run of letters with no break, as an identifier or a long link, wraps inside its column
    # rather than widening it past the slide.
    $page = [IO.File]::ReadAllText($template)
    Assert-Match $page '\.slide \{[^}]*overflow-wrap: anywhere' 'a long run of letters wraps'
    Assert-Match $page '\.cols \{[^}]*grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\)' 'the columns keep their width'
}
