# Publish the existing verified morning computations through the agreed day layout.
function Publish-MorningBrief([string]$Page, [string[]]$Blocks, [string]$Language) {
    $meetings = @(if ($calendar) { Get-DayMeetings $calendar $Today })
    $records = @(Get-RecordFiles | ForEach-Object { Read-JsonFile $_.path })
    $briefs = @(foreach ($meeting in $meetings) {
        $brief = Get-MeetingBrief $meeting $records $notes.notes
        $identity = @{ start = $meeting.start; end = $meeting.end; title = $meeting.title }
        if ("$($meeting.id)".Trim()) { $identity.id = $meeting.id }
        @{
            meeting = $identity
            scope_basis = $brief.scope_basis
            subject_ids = @($brief.subjects | ForEach-Object { $_.id })
            note = $brief.note
            weekly_links = @(Get-WeeklyMeetingLinks $meeting $Language) -join "`n"
        }
    })
    $context = @{
        version = 2; date = $Today; now = $Now; language = $Language
        timezone = $Settings.timezone; legacy_page = $Page; blocks_html = $Blocks -join "`n"
        meetings = $meetings
        # Only a snapshot read today can say what changed since the day plan was agreed (#58).
        calendar_read = [bool]$calendar
        meeting_briefs = $briefs
        day_off = [bool]($calendar -and @($calendar.absences | Where-Object { $_.date -eq $Today }).Count)
    }
    $temporary = Join-Path ([IO.Path]::GetTempPath()) ('po-morning-' + [guid]::NewGuid().ToString('N') + '.json')
    try {
        Write-JsonFile $temporary $context
        $view = @(& uv.exe run --no-project python (Join-Path $Tools 'morning/render.py') --workspace $Workspace --context $temporary) -join "`n"
        if ($LASTEXITCODE -ne 0) { Stop-Run 'The morning layout could not be generated. The previous complete page is preserved; correct the reported cause and rerun morning.' }
        # What changed in the calendar since the day plan was agreed, for morning to print.
        @(($view | ConvertFrom-Json).changes)
    }
    finally { if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary } }
}
