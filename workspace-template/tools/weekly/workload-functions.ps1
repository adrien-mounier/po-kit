# Exact functions extracted from the pinned morning; no writes.

function Get-Minutes([string]$Timestamp) {
    $moment = Read-Timestamp $Timestamp
    $moment.Hour * 60 + $moment.Minute
}

function Get-FreeTime($Meetings) {
    # The stretches of the PO's working hours that no meeting takes, each as its start and end in
    # minutes. A tentative meeting takes its time as an accepted one does.
    # ponytail: settings written before the working hours have none, and read as the template's.
    $hours = if ($Settings.working_hours) { $Settings.working_hours } else { @([pscustomobject]@{ from = '09:00'; to = '18:00' }) }
    $busy = @($Meetings | ForEach-Object { @{ start = Get-Minutes $_.start; end = Get-Minutes $_.end } } | Sort-Object { $_.start })
    foreach ($range in $hours) {
        $at, $until = foreach ($time in $range.from, $range.to) { [int]$time.Substring(0, 2) * 60 + [int]$time.Substring(3, 2) }
        foreach ($meeting in $busy) {
            if ($meeting.start -gt $at -and $at -lt $until) { @{ start = $at; end = [Math]::Min($meeting.start, $until) } }
            $at = [Math]::Max($at, $meeting.end)
        }
        if ($at -lt $until) { @{ start = $at; end = $until } }
    }
}

function Get-FreeDays([string]$Date) {
    # The free time of a day for work, in days of the PO's working hours: the working hours less
    # its accepted meetings and half its tentative ones, and none on a day of absence.
    if (@($calendar.absences | Where-Object { $_.date -eq $Date }).Count) { return 0.0 }
    $meetings = @(Get-DayMeetings $calendar $Date)
    $sum = { param($Stretches) [double](@($Stretches | ForEach-Object { $_.end - $_.start }) | Measure-Object -Sum).Sum }
    $all = & $sum @(Get-FreeTime $meetings)
    $accepted = & $sum @(Get-FreeTime @($meetings | Where-Object { $_.status -cne 'tentative' }))
    ($all + $accepted) / 2 / (& $sum @(Get-FreeTime @()))
}

function Get-UsableShare {
    # The share of free time really usable for tasks: 70% to start with, then learned once the PO's
    # own done tasks span ten working days of free time kept in state\free-time.json: the real
    # effort they took over the free time of the working days they spanned, from their start to
    # the day they were done. A task that spans a day whose free time was not kept is left out.
    $kept = @{}
    $path = Join-Path $Workspace 'state\free-time.json'
    if (Test-Path -LiteralPath $path) { foreach ($entry in (Read-JsonFile $path).PSObject.Properties) { $kept[$entry.Name] = [double]$entry.Value } }
    $spanned = @{}
    $real = 0.0
    foreach ($commitment in @(Get-RecordFiles | Where-Object { $_.type -eq 'commitment' } | ForEach-Object { Read-JsonFile $_.path } |
                Where-Object { $_.status -ceq 'done' -and (Test-IsPo $_.owner) -and $_.started_on -and $_.real_effort -gt 0 })) {
        $done = @($commitment.history | Where-Object { $_.field -eq 'status' -and $_.new -ceq 'done' } | ForEach-Object { $_.date }) | Select-Object -Last 1
        if (-not $done) { continue }
        # The working days from its start to the day it was done, both included.
        $before = Add-WorkingDays $commitment.started_on -1
        $span = @(for ($n = 1; ($at = Add-WorkingDays $before $n) -le $done; $n++) { $at })
        if (@($span | Where-Object { -not $kept.ContainsKey($_) }).Count) { continue }
        $real += $commitment.real_effort
        foreach ($date in $span) { $spanned[$date] = $true }
    }
    $free = [double](@($spanned.Keys | ForEach-Object { $kept[$_] }) | Measure-Object -Sum).Sum
    if ($spanned.Count -lt 10 -or $free -le 0) { return @{ share = 0.7; learned = $false } }
    @{ share = [Math]::Min([double]1, [Math]::Max([double]0.1, [Math]::Round($real / $free, 2, [MidpointRounding]::AwayFromZero))); learned = $true }
}

function Get-Plan($Tasks, [string[]]$Days, [hashtable]$Room) {
    # The work planned on each day and the work that does not fit, in days. Day after day, the
    # usable free time goes to the tasks begun, the earliest due first. What a task still needs
    # after its last day does not fit, on that day. A task is a commitment of the PO as the plan
    # sees it: its identifier, due date, effort, first and last day.
    $plan = @{ work = @{}; over = @{}; late = @() }
    $left = @{}
    foreach ($task in $Tasks) { $left[$task.id] = [double]$task.effort }
    foreach ($date in $Days) {
        $free = $Room[$date]
        $plan.work[$date] = 0.0
        $plan.over[$date] = 0.0
        foreach ($task in @($Tasks | Where-Object { $_.start -le $date -and $left[$_.id] -gt 0 } | Sort-Object { $_.due }, { $_.id })) {
            $done = [Math]::Min($free, $left[$task.id])
            $free -= $done
            $left[$task.id] -= $done
            $plan.work[$date] += $done
        }
        foreach ($task in @($Tasks | Where-Object { $_.last -eq $date -and $left[$_.id] -gt 1e-9 })) {
            $plan.over[$date] += $left[$task.id]
            $plan.late += @{ id = $task.id; day = $date }
            $left[$task.id] = 0
        }
    }
    $plan
}
