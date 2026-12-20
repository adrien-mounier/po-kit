# Occurrence evidence and subject scope are independent of invitation response and fulfilment.
function Test-MeetingOccurrence($Meeting, $Meetings = @($calendar.meetings)) {
    $start = Read-Timestamp $Meeting.start
    $end = Read-Timestamp $Meeting.end
    if (-not $start -or -not $end -or $end -le $start -or -not "$($Meeting.title)".Trim()) { return $false }
    $native = $Meeting.id -is [string] -and "$($Meeting.id)".Trim()
    $same = @($Meetings | Where-Object {
        (Read-Timestamp $_.start) -eq $start -and
            ($(if ($native) { $_.id -ceq $Meeting.id } else { $_.title -ceq $Meeting.title }))
    })
    if ($same.Count -ne 1 -or $same[0].title -cne $Meeting.title -or
        (Read-Timestamp $same[0].end) -ne (Read-Timestamp $Meeting.end)) { return $false }
    if ("$($same[0].id)".Trim() -and @($Meetings | Where-Object {
        $_.id -ceq $same[0].id -and (Read-Timestamp $_.start) -eq $start
    }).Count -ne 1) { return $false }
    $true
}

function Test-MeetingNoteMatch($Meeting, $Note, $Meetings = @($calendar.meetings)) {
    $start = Read-Timestamp $Meeting.start
    if (-not (Test-MeetingOccurrence $Meeting $Meetings) -or (Read-Timestamp $Note.start) -ne $start -or $Note.title -cne $Meeting.title) { return $false }
    $same = @($Meetings | Where-Object { (Read-Timestamp $_.start) -eq $start -and $_.title -ceq $Meeting.title })
    if (@($Note.PSObject.Properties.Name) -ccontains 'meeting_id') {
        return $Note.meeting_id -is [string] -and "$($Note.meeting_id)".Trim() -and
            $Note.meeting_id -ceq $Meeting.id -and @($same | Where-Object { $_.id -ceq $Note.meeting_id }).Count -eq 1
    }
    # Backwards-compatible start/title evidence is usable only for one calendar occurrence.
    $same.Count -eq 1
}

function Get-MeetingNote($Meeting, $Notes, $Meetings = @($calendar.meetings)) {
    $matching = @($Notes | Where-Object { Test-MeetingNoteMatch $Meeting $_ $Meetings })
    if ($matching.Count -eq 1) { $matching[0] }
}

function Test-MeetingNotes($Notes, $Meetings = @($calendar.meetings)) {
    foreach ($note in $Notes) {
        $explicit = @($note.PSObject.Properties.Name) -ccontains 'subject_ids'
        $start = Read-Timestamp $note.start
        if (-not $start -or -not "$($note.title)".Trim()) { 'Meeting evidence needs a valid start and title.'; continue }
        $native = @($note.PSObject.Properties.Name) -ccontains 'meeting_id'
        if ($native -and ($note.meeting_id -isnot [string] -or -not "$($note.meeting_id)".Trim())) { 'Meeting meeting_id must be a non-empty calendar identifier.' }
        $overlap = @($Notes | Where-Object {
            $otherNative = @($_.PSObject.Properties.Name) -ccontains 'meeting_id'
            (Read-Timestamp $_.start) -eq $start -and
                (($(if ($native -and $otherNative) { $_.meeting_id -ceq $note.meeting_id } else { $_.title -ceq $note.title })))
        })
        if ($overlap.Count -gt 1) {
            'Meeting evidence must have one note per exact occurrence; merge corrections before rendering.'
        }
        if (-not $native -and @($Meetings | Where-Object { (Read-Timestamp $_.start) -eq $start -and $_.title -ceq $note.title }).Count -gt 1) {
            'Meeting start/title is ambiguous; retain the calendar meeting_id before associating evidence.'
        }
        if ($native -and @($Meetings | Where-Object { (Read-Timestamp $_.start) -eq $start -and $_.id -ceq $note.meeting_id }).Count -gt 1) {
            'Meeting native identifier/start is ambiguous; reconcile the calendar occurrences before attaching evidence.'
        }
        if ($explicit) {
            if ($note.subject_ids -isnot [Array]) { 'Meeting subject_ids must be an array; [] explicitly means no subject.' }
            $ids = @($note.subject_ids)
            if (@($ids | Select-Object -Unique).Count -ne $ids.Count) { 'Meeting subject_ids must be distinct.' }
            foreach ($id in $ids) {
                $found = if ($id -is [string] -and $id.Trim()) { Find-Record $id }
                if (-not $found -or $found.type -cne 'subject' -or $found.record.status -ceq 'superseded') { "Meeting subject scope names an unusable subject: $id." }
            }
        }
        if ($null -ne $note.occurrence) {
            $value = $note.occurrence
            if ($value -isnot [Management.Automation.PSCustomObject] -or
                @($value.PSObject.Properties.Name | Where-Object { $_ -cnotin @('status', 'source', 'confirmed_at') }).Count -or
                $value.status -cnotin @('held', 'cancelled', 'not_attended', 'scheduled', 'unknown') -or
                $value.source -isnot [string] -or -not "$($value.source)".Trim()) {
                'Meeting occurrence needs status (held, cancelled, not_attended, scheduled or unknown), source and confirmed_at.'
            }
            $at = Read-Timestamp $value.confirmed_at
            if (-not $at -or $at -gt (Read-Timestamp $Now) -or
                ($value.status -cin @('held', 'not_attended') -and $start -gt $at)) {
                'Meeting evidence must have a valid confirmation time; future attendance is not established.'
            }
        }
    }
}

function Get-MeetingScope($Meeting, $Records, $Notes) {
    if (-not (Test-MeetingOccurrence $Meeting)) {
        return @{ subjects = @(); candidates = @(); basis = 'unconfirmed'; note = $null }
    }
    $note = Get-MeetingNote $Meeting $Notes
    $active = @($Records | Where-Object { $_.type -ceq 'subject' -and $_.status -ceq 'active' })
    if (@($note.PSObject.Properties.Name) -ccontains 'subject_ids') {
        return @{ subjects = @($active | Where-Object { @($note.subject_ids) -ccontains $_.id }); candidates = @(); basis = 'explicit'; note = $note }
    }
    if (Test-WeeklyMeeting $Meeting) {
        return @{ subjects = @($active | Where-Object { $_.horizon -cin @('now', 'next') }); candidates = @(); basis = 'weekly'; note = $note }
    }
    $holds = { param($Text, $Part) "$Part".Trim() -and [regex]::IsMatch("$Text", '(?<![\p{L}\p{N}])' + [regex]::Escape("$Part".Trim()) + '(?![\p{L}\p{N}])', 'IgnoreCase') }
    $candidates = @($active | Where-Object {
        $watch = $_.watch_list
        @($watch.keywords | Where-Object { & $holds $Meeting.title $_ }).Count -or
        @($watch.people | Where-Object { $person = $_; @($Meeting.attendees | Where-Object { & $holds $_ $person }).Count }).Count
    })
    # Discovery candidates do not import commitments or decisions without a confirmed scope.
    @{ subjects = @(); candidates = $candidates; basis = 'unconfirmed'; note = $note }
}

function Get-MeetingScopeHtml($Brief, [string]$Language) {
    if ($Brief.scope_basis -cne 'unconfirmed') { return }
    $label = if ($Language -ceq 'fr') { 'Association au sujet a confirmer' } else { 'Subject association unconfirmed' }
    $titles = @($Brief.candidate_subjects | ForEach-Object { $_.title }) -join ', '
    "<dt>$(Html $label)</dt><dd>$(Html $(if ($titles) { $titles } else { $label }))</dd>"
}
