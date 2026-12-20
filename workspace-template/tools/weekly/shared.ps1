# Local weekly helpers. ASCII source for Windows PowerShell 5.1; labels carry UTF-8 text.
. (Join-Path $Tools 'weekly\workload-functions.ps1')

function Get-WeeklyStageError {
    if ($null -ne $Settings.stages -and $Settings.stages -isnot [Array]) { return 'Stages must be an ordered array of name and optional weight objects.' }
    $configured = @($Settings.stages | Where-Object { $null -ne $_ })
    if (-not $configured.Count) { return }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    foreach ($stage in $configured) {
        if (@($stage.PSObject.Properties.Name | Where-Object { $_ -cnotin @('name', 'weight') }).Count) { return 'Each stage has only a name and an optional weight.' }
        if (-not "$($stage.name)".Trim() -or -not $seen.Add([string]$stage.name)) { return 'Stage names must be distinct, non-empty names.' }
        if ($null -ne $stage.weight) {
            if ($stage.weight -is [string]) { return 'Stage weights must be numbers, not strings.' }
            try { $weight = [double]$stage.weight } catch { return 'Stage weights must be positive finite numbers.' }
            if ($weight -le 0 -or [double]::IsNaN($weight) -or [double]::IsInfinity($weight) -or $stage.weight -is [bool]) { return 'Stage weights must be positive finite numbers.' }
        }
    }
}

function Test-WeeklyStageRecord($Record) {
    # With no configured stages, keep latent facts but render no progress anywhere.
    if (-not @($Settings.stages | Where-Object { $null -ne $_ }).Count) { return }
    $error = Get-WeeklyStageError
    $names = @($Settings.stages | ForEach-Object { $_.name })
    $passed = @($Record.passed_stages | Where-Object { $null -ne $_ })
    if (-not $error -and @($passed | Where-Object { $names -cnotcontains $_ }).Count) { $error = 'Passed stages must name configured stages.' }
    if (-not $error -and @($passed | Select-Object -Unique).Count -ne $passed.Count) { $error = 'A passed stage may be recorded once.' }
    if (-not $error -and $Record.current_stage -and ($names -cnotcontains $Record.current_stage -or $passed -ccontains $Record.current_stage)) { $error = 'The current stage must be configured and not already passed.' }
    if ($error) { @{ rule = 'invalid_stage_progress'; reason = $error; detail = $error } }
}

function Test-WeeklyMeeting($Meeting) {
    # This identifies the PO portfolio weekly, not every team's recurring meeting.
    # Titles and weekly_words are discovery hints, never authority to aggregate the portfolio.
    if (-not (Test-MeetingOccurrence $Meeting)) { return $false }
    $Meeting.kind -ceq 'weekly' -or
        ($Meeting.id -is [string] -and "$($Meeting.id)".Trim() -and @($Settings.weekly_meeting_ids) -ccontains $Meeting.id)
}

function Get-WeeklyWorkload($Records, $Snapshot) {
    # Reuse the exact morning functions, with its ten-day plan and no Save-FreeTime call.
    if (-not $Snapshot -or -not "$($Snapshot.read_at)".StartsWith($Today)) { return @{ available = $false } }
    $calendar = $Snapshot
    $commitments = @($Records | Where-Object { $_.type -ceq 'commitment' -and $_.status -ceq 'open' })
    $before = Add-WorkingDays $Today -1
    $days = @(1..10 | ForEach-Object { Add-WorkingDays $before $_ })
    $share = Get-UsableShare
    $room = @{}
    foreach ($date in $days) { $room[$date] = (Get-FreeDays $date) * $share.share }
    $tasks = @(foreach ($commitment in $commitments | Where-Object { Test-IsPo $_.owner }) {
        $start = Get-LatestStart $commitment
        if (-not $start) { continue }
        @{
            id = $commitment.id; due = $commitment.due_date; effort = (Get-AdjustedEffort $commitment).adjusted; record = $commitment
            start = $(if ("$($commitment.started_on)".Trim() -or $start -lt $days[0]) { $days[0] } else { $start })
            last = $(@($days[0], (Add-WorkingDays $commitment.due_date -1)) | Sort-Object | Select-Object -Last 1)
        }
    })
    $plan = Get-Plan $tasks $days $room
    $mine = @($commitments | Where-Object { Test-IsPo $_.owner })
    @{
        available = $true; excess = [double](($plan.over.Values | Measure-Object -Sum).Sum)
        missing_estimate = @($mine | Where-Object { $null -eq $_.estimated_effort }).Count
        missing_due = @($mine | Where-Object { $null -ne $_.estimated_effort -and -not $_.due_date }).Count
        from = $days[0]; until = $days[-1]; usable_share = $share.share; learned = $share.learned
    }
}

function Get-WeeklyContext([string]$Since) {
    $labels = Get-Labels $Settings.languages.sponsor
    $records = @(Get-RecordFiles | ForEach-Object { Read-JsonFile $_.path })
    $exportArguments = $Arguments
    $Arguments = @($Since)
    $export = @(& (Join-Path $Tools 'commands\export.ps1')) -join "`n"
    $Arguments = $exportArguments
    $calendar = Read-CalendarSnapshot
    if ($calendar -and -not "$($calendar.read_at)".StartsWith($Today)) { $calendar = $null }
    $milestones = @(foreach ($meeting in $calendar.meetings) {
        if (-not (Read-Timestamp $meeting.start)) { continue }
        if (Test-WeeklyMeeting $meeting) { continue }
        $brief = Get-MeetingBrief $meeting $records @()
        if (-not $brief.subjects -and -not (Test-SteeringTitle "$($meeting.title)")) { continue }
        @{ date = $meeting.start.Substring(0, 10); title = $meeting.title; calendar = $true; record = $null; subject = $null }
    })
    $collect = Join-Path $Workspace 'state\last-collect.json'
    @{
        date = $Today; now = $Now; export = $export; stamp = (@(Get-Stamp $labels) -join "`n")
        register_revision = "$(Invoke-Git write-tree --prefix=register/)".Substring(0, 12)
        portfolio = (@(Get-PortfolioHorizons $labels) -join "`n")
        portfolio_order = @(foreach ($horizon in 'now', 'next', 'later') { $records | Where-Object { $_.type -ceq 'subject' -and $_.status -ceq 'active' -and $_.horizon -ceq $horizon } | Sort-Object id | ForEach-Object { $_.id } })
        coverage = @(Get-Coverage); last_collect = $(if (Test-Path -LiteralPath $collect) { (Read-JsonFile $collect).collected_at })
        calendar_milestones = $milestones; workload = Get-WeeklyWorkload $records $calendar
    }
}

function Get-WeeklyMeetingLinks($Meeting, [string]$Language) {
    if (-not (Test-WeeklyMeeting $Meeting)) { return }
    if (-not $Language) { $Language = $Settings.languages.default }
    $said = Read-JsonFile (Join-Path $Tools "weekly\labels\$Language.json")
    if ($script:WeeklyLinkDate -cne $Today) {
        $script:WeeklyLinkDate = $Today
        $script:WeeklyLinksValid = $false
        if (Test-Path -LiteralPath (Join-Path $Workspace "views\weekly\$Today\manifest.json")) {
            $result = & uv.exe run --no-project python (Join-Path $Tools 'weekly\tool.py') --workspace $Workspace verify $Today 2>$null
            $script:WeeklyLinksValid = $LASTEXITCODE -eq 0
        }
    }
    if ($script:WeeklyLinksValid) {
        "<p class=`"weekly-links`"><a href=`"weekly/$Today/presentation.html`" target=`"_blank`" rel=`"noopener`">$([Net.WebUtility]::HtmlEncode($said.open_presentation))</a> &middot; <a href=`"weekly/$Today/notes.html`" target=`"_blank`" rel=`"noopener`">$([Net.WebUtility]::HtmlEncode($said.open_notes))</a></p>"
    } else {
        "<p class=`"weekly-links`">$([Net.WebUtility]::HtmlEncode($said.weekly_missing)) <button class=`"ask`" type=`"button`" data-ask=`"$([Net.WebUtility]::HtmlEncode($said.weekly_request))`">$([Net.WebUtility]::HtmlEncode($said.prepare_weekly))</button></p>"
    }
}
