# Stands in for the agent in the tests of the scenario runner. It starts no model: it is started
# in the workspace, reads its prompt on standard input as an agent does, and does as told.
#
#   -Note <name>      saves the prompt as a note of the inbox, as a routine saves a pasted text
#   -Prepare          first, has the daily's helper prepare a daily review, as the daily routine does
#   -Waiting <question>
#                     has the helper record this question as the one that waits for the PO
#   -Resolution <text>
#                     has the helper record this as the PO's answer to the question that waits
#   -Finish <status>  records the coverage of every source of the connections, a folder read
#                     through the preparation's cutoff and any other source off, then has the helper
#                     close the review with this status, complete or partial
#   -Connections <file>
#                     puts this file in place of the connections, as a routine does when it
#                     records the verification of a connector
#   -Proposal <file>  leaves this proposal pending, then has the register tool apply it
#   -Pending          leaves the proposal pending: nothing is applied
#   -Scoped           with -Proposal, reads the sources as source readiness says: runs readiness
#                     refresh, selects each ready scope, puts the receipts in scope_reads and drops
#                     the sources read by scope from sources_read
#   -Found <file>     with -Scoped, the matches of the searches: each names the source and the value
#                     of the watch-list entry that found it, with its id, when and where, dated as
#                     the notes on the meetings below; without it, no search matches anything
#   -Unavailable <source>
#                     with -Scoped, records each search of that source the plan asks to prove as
#                     unavailable, as when its connector is not on this machine
#   -Plain            has the register tool apply the plain facts only: the other lines stay pending
#   -Append <file>    merges this draft of new lines, dated as the notes on the meetings below, after
#                     the lines pending, through the helper and the hash its context gives, as the
#                     capture routine does
#   -Preserve <lines> has the launcher apply these lines with apply preserve: the others stay pending
#   -Snapshot <file>  leaves this calendar snapshot, as the morning routine writes it from the calendar
#   -MeetingNotes <file>
#                     leaves these notes on the meetings; in both files {today} and {year} stand for
#                     those of the day, and {workday+N} for the Nth working day after it, {workday-N}
#                     before it
#   -Questions <file> leaves these open questions, dated the same way
#   -Alerts <file>    leaves these backlog alerts, dated the same way
#   -Check            has the register tool run the check
#   -DayPlan <file>   has the PO agree this day plan, dated the same way: dayplan preview, then
#                     dayplan agree with the hashes it gave, through the workspace's launcher
#   -Morning          has the register tool write the morning page
#   -Now <moment>     with -Morning, as of this moment rather than the clock's
#   -Intake <subject> has the register tool write the intake card of this subject
#   -Ranking          has the register tool write the ranked portfolio
#   -SteeringNotes <file>
#                     leaves this commentary of the steering pack, dated as the notes on the meetings
#   -Steering         has the register tool write the steering pack of the first committee it names
#   -Changes <file>   leaves this change proposal for the tracker
#   -BacklogShow <id> has the register tool show this change of the change proposal, as the routine does
#                     before the PO approves it
#   -BacklogApply "<id> <code>"
#                     has the register tool apply this change of the change proposal, with this code
#   -Order <file>     leaves this order for the top of the backlog, dated as the notes on the
#                     meetings, then has the register tool write it as a view
#   -Weekly <file>    stores this text as the weekly synthesis of the day, with the stamp and the
#                     portfolio view that export prints in place of {stamp} and {portfolio}
#   -Since <date>     with -Weekly, has the register tool prepare the weekly of the period since
#                     this date first, and takes the stamp and the portfolio view of that preparation
#   -Presentation <file>
#                     with -Since, leaves this input of the presentation, where {run} stands for the
#                     run of the preparation and {year} for the year, then has the register tool
#                     write the presentation and the private notes
#   -ByHand           writes a record itself, which no routine may do
#   -Report <file>    writes down the folder it was started in, then the prompt it received
#   -Say <text>       prints this text, as an agent prints its answer
#   -ExitCode <n>     ends with this exit code
#   -Stream           prints all it prints as a transcript does, one line of JSON per step, as
#                     Claude Code does with --output-format stream-json --verbose: last, the line
#                     of the result, which gives the text of -Say as its final answer
#   -Read <file>      with -Stream, shows this file in the transcript, as a file the agent opened
param([string]$Note, [string]$Connections, [string]$Proposal, [switch]$Pending, [switch]$Scoped, [string]$Found, [string]$Unavailable, [switch]$Plain, [string]$Append, [string]$Preserve, [switch]$Check, [switch]$Morning, [string]$Weekly, [string]$Snapshot, [string]$MeetingNotes, [string]$Questions, [switch]$ByHand,
    [string]$Report, [string]$Say, [int]$ExitCode, [switch]$Stream, [string]$Intake, [switch]$Ranking, [string]$SteeringNotes, [switch]$Steering, [string]$Read, [string]$Changes, [string]$BacklogShow, [string]$BacklogApply, [string]$Order, [string]$Alerts, [string]$Now, [string]$Since, [string]$Presentation, [string]$DayPlan, [switch]$Prepare, [string]$Waiting, [string]$Resolution, [string]$Finish)

$prompt = [Console]::In.ReadToEnd()

function Set-Dated([string]$Text) {
    # The text with {today} and {year} of the day, and {workday+N} and {workday-N}.
    $day = Get-Date
    $Text = $Text.Replace('{today}', $day.ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)).Replace('{year}', $day.ToString('yyyy', [Globalization.CultureInfo]::InvariantCulture))
    [regex]::Replace($Text, '\{workday([+-])(\d+)\}', {
            param($Match)
            $at = (Get-Date).Date
            $step = if ($Match.Groups[1].Value -eq '-') { -1 } else { 1 }
            for ($left = [int]$Match.Groups[2].Value; $left -gt 0) { $at = $at.AddDays($step); if ('Saturday', 'Sunday' -notcontains $at.DayOfWeek) { $left-- } }
            $at.ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)
        })
}

function Add-ScopeReads {
    # The proposal of state\proposal.json read scope by scope, as source readiness says, as of now:
    # a receipt never runs past the collect that holds it.
    $now = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
    $register = { & powershell.exe -NoProfile -File tools\register.ps1 @args -Now $now | Out-String }
    $plan = (& $register readiness refresh) | ConvertFrom-Json
    if ($Unavailable) {
        foreach ($probe in @($plan.probes_needed | Where-Object { $_.source -ceq $Unavailable })) {
            [IO.File]::WriteAllText('state\fake-proof.json', (ConvertTo-Json -Compress -InputObject @{ source = $probe.source; capability = $probe.capability; identity = $probe.identity
                        status = 'unavailable'; tested_at = $now; evidence = 'No connector of that name on this machine.' }))
            $plan = (& $register readiness capability state\fake-proof.json) | ConvertFrom-Json
        }
    }
    # Windows PowerShell 5.1 gives a JSON array as one object: ForEach-Object unrolls it.
    $matched = @(if ($Found) { Set-Dated ([IO.File]::ReadAllText($Found)) | ConvertFrom-Json | ForEach-Object { $_ } })
    $receipts = @(foreach ($scope in @($plan.scopes | Where-Object { $_.status -ceq 'ready' })) {
            $mine = @($matched | Where-Object { $_.source -ceq $scope.source -and $_.value -ceq $scope.value } | ForEach-Object { @{ id = $_.id; when = $_.when; where = $_.where; scope = $scope.id } })
            [IO.File]::WriteAllText('state\fake-matches.json', (ConvertTo-Json -InputObject $mine -Depth 5))
            ((& $register select $scope.source state\fake-matches.json $scope.id) | ConvertFrom-Json).scope_read
        })
    $proposal = [IO.File]::ReadAllText('state\proposal.json') | ConvertFrom-Json
    $scopedSources = @($receipts | ForEach-Object { $_.source })
    $proposal.sources_read = @($proposal.sources_read | Where-Object { $scopedSources -cnotcontains $_.source } | ForEach-Object { $_.cutoff = $now; $_ })
    $proposal.collected_at = $now
    $proposal | Add-Member -NotePropertyName scope_reads -NotePropertyValue $receipts -Force
    [IO.File]::WriteAllText('state\proposal.json', (ConvertTo-Json -InputObject $proposal -Depth 20))
}
$review = { & uv.exe run --no-project python tools\review.py @args }
$steps = {
if ($Prepare) { & $review prepare --budget-seconds 300 | Out-Null }
if ($Say) { $Say }
if ($Report) { [IO.File]::WriteAllText($Report, (Get-Location).Path + "`n" + $prompt) }
if ($ByHand) { [IO.File]::WriteAllText('register\subjects\written-by-hand.json', '{ "id": "written-by-hand" }') }
if ($Note) { [IO.File]::WriteAllText("inbox\$Note", $prompt) }
if ($Connections) { Copy-Item -LiteralPath $Connections -Destination 'connections.json' }
if ($Proposal) {
    Copy-Item -LiteralPath $Proposal -Destination 'state\proposal.json'
    if ($Scoped) { Add-ScopeReads }
    if (-not $Pending) { & powershell.exe -NoProfile -File tools\register.ps1 apply $(if ($Plain) { 'plain' }) }
}
foreach ($given in @(@($Snapshot, 'state\calendar.json'), @($MeetingNotes, 'state\morning.json'), @($Questions, 'state\questions.json'), @($SteeringNotes, 'state\steering.json'), @($Order, 'state\backlog-order.json'), @($Alerts, 'state\backlog-alerts.json'), @($DayPlan, 'day-plan.working.json')) | Where-Object { $_[0] }) {
    $day = Get-Date
    $text = [IO.File]::ReadAllText($given[0]).Replace('{today}', $day.ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)).Replace('{year}', $day.ToString('yyyy', [Globalization.CultureInfo]::InvariantCulture))
    $text = [regex]::Replace($text, '\{workday([+-])(\d+)\}', {
            param($Found)
            $at = (Get-Date).Date
            $step = if ($Found.Groups[1].Value -eq '-') { -1 } else { 1 }
            for ($left = [int]$Found.Groups[2].Value; $left -gt 0) { $at = $at.AddDays($step); if ('Saturday', 'Sunday' -notcontains $at.DayOfWeek) { $left-- } }
            $at.ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)
        })
    [IO.File]::WriteAllText($given[1], $text)
}
if ($Append) {
    [IO.File]::WriteAllText('state\capture-draft.json', (Set-Dated ([IO.File]::ReadAllText($Append))))
    $hash = ((@(& uv.exe run --no-project python tools\review.py context) -join "`n") | ConvertFrom-Json).proposal_sha256
    & uv.exe run --no-project python tools\review.py append state\capture-draft.json --expected-proposal-hash $hash | Out-Null
    Remove-Item -LiteralPath 'state\capture-draft.json'
}
if ($Preserve) { & powershell.exe -NoProfile -File tools\po.ps1 apply preserve @($Preserve -split ' ') }
if ($Changes) { Copy-Item -LiteralPath $Changes -Destination 'state\backlog-changes.json' }
if ($BacklogShow) { & powershell.exe -NoProfile -File tools\register.ps1 backlog show $BacklogShow }
if ($BacklogApply) { & powershell.exe -NoProfile -File tools\register.ps1 backlog apply @($BacklogApply -split ' ') }
if ($Order) { & powershell.exe -NoProfile -File tools\register.ps1 backlog order }
if ($Check) { & powershell.exe -NoProfile -File tools\register.ps1 check }
if ($DayPlan) {
    $shown = (@(& powershell.exe -NoProfile -File tools\po.ps1 dayplan preview day-plan.working.json) -join "`n") | ConvertFrom-Json
    & powershell.exe -NoProfile -File tools\po.ps1 dayplan agree day-plan.working.json --candidate $shown.candidate_hash --expected-plan $shown.expected_plan --source 'the PO, at the daily review'
    Remove-Item -LiteralPath day-plan.working.json
}
if ($Waiting) { & $review dialogue waiting --question $Waiting --question-id q1 | Out-Null }
if ($Resolution) { & $review dialogue discussing --resolution $Resolution | Out-Null }
if ($Finish) {
    $cutoff = ([IO.File]::ReadAllText('state\daily-review.json') | ConvertFrom-Json).preparation_cutoff
    $coverage = @(foreach ($source in ([IO.File]::ReadAllText('connections.json') | ConvertFrom-Json).PSObject.Properties) {
            if ($source.Value.mode -ceq 'off') { @{ source = $source.Name; status = 'off'; detail = 'Off on this machine.' } }
            else { @{ source = $source.Name; status = 'covered'; from = $cutoff; through = $cutoff; detail = 'Read from its folder.' } }
        })
    [IO.File]::WriteAllText('state\fake-coverage.json', (ConvertTo-Json -InputObject $coverage -Depth 5))
    & $review prepared state\fake-coverage.json | Out-Null
    Remove-Item -LiteralPath 'state\fake-coverage.json'
    & $review finish $Finish | Out-Null
}
if ($Morning) { & powershell.exe -NoProfile -File tools\register.ps1 morning $(if ($Now) { '-Now'; $Now }) }
if ($Intake) { & powershell.exe -NoProfile -File tools\register.ps1 view intake $Intake }
if ($Ranking) { & powershell.exe -NoProfile -File tools\register.ps1 view ranking }
if ($Steering) {
    $named = @(& powershell.exe -NoProfile -File tools\register.ps1 steering | Where-Object { $_ -match 'steering (\d{4}-\d\d-\d\d)$' } | ForEach-Object { $Matches[1] })
    if ($named) { & powershell.exe -NoProfile -File tools\register.ps1 steering $named[0] }
}
if ($Weekly) {
    # The register tool prints UTF-8; read it as such.
    try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
    $today = (Get-Date).ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)
    if ($Since) {
        $run = (@(& powershell.exe -NoProfile -File tools\register.ps1 weekly prepare $Since) -join "`n" | ConvertFrom-Json).run
        $prepared = [IO.File]::ReadAllText("state\weekly-preparations\$run.json") | ConvertFrom-Json
        $stamp, $portfolio = $prepared.stamp, $prepared.portfolio
    }
    else {
        $export = @(& powershell.exe -NoProfile -File tools\register.ps1 export $today)
        $stamp = @($export | Where-Object { $_ -like '> *' }) -join "`n"
        $portfolio = (@($export | Select-Object -Skip ([Array]::IndexOf($export, '## Portfolio view') + 1)) -join "`n").Trim()
    }
    [IO.File]::WriteAllText("views\weekly\$today.md", [IO.File]::ReadAllText($Weekly).Replace('{stamp}', $stamp).Replace('{portfolio}', $portfolio))
    if ($Presentation) {
        [IO.File]::WriteAllText('state\weekly.json', [IO.File]::ReadAllText($Presentation).Replace('{run}', $run).Replace('{year}', $today.Substring(0, 4)))
        & powershell.exe -NoProfile -File tools\register.ps1 weekly write
    }
}
}
if ($Stream) {
    '{"type":"system","subtype":"init"}'
    if ($Read) { '{"type":"user","tool_result":' + (ConvertTo-Json -InputObject ([IO.File]::ReadAllText($Read)) -Compress) + '}' }
    & $steps 2>&1 | ForEach-Object { '{"type":"assistant","text":' + (ConvertTo-Json -InputObject "$_" -Compress) + '}' }
    '{"type":"result","result":' + (ConvertTo-Json -InputObject "$Say" -Compress) + '}'
}
else { & $steps }
exit $ExitCode
