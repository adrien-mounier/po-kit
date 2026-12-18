# The header of the day page on review coverage and sources: what the last daily review prepared,
# how far each source was read, and the source set-up.
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script saved
# without a byte order mark. An accented letter is written as $([char]0xE9).
function Read-CurrentReview {
    $path = Join-Path $Workspace 'state/daily-review.json'
    if (-not (Test-Path -LiteralPath $path)) { return }
    try {
        $review = Read-JsonFile $path
        $cutoff = Read-Timestamp $review.preparation_cutoff
        if (-not $cutoff -or $cutoff -gt (Read-Timestamp $Now) -or
            (Convert-WorkspaceMoment $cutoff).ToString('yyyy-MM-dd') -cne $Today -or
            @('preparing', 'prepared', 'partial', 'complete') -cnotcontains $review.status) { return }
        $review
    } catch { return }
}

function Get-SourceName([string]$Source) {
    switch -CaseSensitive ($Source) {
        'mail' { 'Mail' }
        'chat' { 'Chat' }
        'tracker' { 'Tracker' }
        'notes' { if ($language -ceq 'fr') { 'Notes' } else { 'Inbox notes' } }
        'calendar' { if ($language -ceq 'fr') { 'Agenda' } else { 'Calendar' } }
        default { $Source }
    }
}

function Format-SourceStatus([string]$Source, [string]$Status) {
    $name = Get-SourceName $Source
    $fr = $language -ceq 'fr'
    $detail = switch -CaseSensitive ($Status) {
        'partial' { if ($fr) { "partiellement v$([char]0xE9)rifi$([char]0xE9) ; collecte inachev$([char]0xE9)e" } else { 'partially checked; collection unfinished' } }
        'covered' { if ($fr) { "v$([char]0xE9)rifi$([char]0xE9) dans le p$([char]0xE9)rim$([char]0xE8)tre indiqu$([char]0xE9)" } else { 'checked within the stated scope' } }
        'unmapped' { if ($fr) { "aucune source propre au projet configur$([char]0xE9)e" } else { 'no project-specific source configured' } }
        'unavailable' { if ($fr) { "v$([char]0xE9)rification indisponible ; couverture non confirm$([char]0xE9)e" } else { 'check unavailable; coverage unconfirmed' } }
        'off' { if ($fr) { "d$([char]0xE9)sactiv$([char]0xE9)" } else { 'off' } }
        default { if ($fr) { "v$([char]0xE9)rification en attente ; collecte inachev$([char]0xE9)e" } else { 'check pending; collection unfinished' } }
    }
    "${name}: $detail"
}

function Format-SourceLimits([string[]]$Sources) {
    $coverage = @(Get-Coverage)
    $parts = @(foreach ($source in $Sources) {
        if ($Connections.$source.mode -ceq 'off') { Format-SourceStatus $source 'off'; continue }
        $entry = @($currentReview.coverage | Where-Object { $_.source -ceq $source })
        if ($entry.Count -eq 1) {
            if ($entry[0].status -cne 'covered') { Format-SourceStatus $source $entry[0].status }
        }
        elseif (-not @($coverage | Where-Object { $_.source -ceq $source -and $_.covered }).Count) {
            $name = Get-SourceName $source
            if ($language -ceq 'fr') { "${name}: non couvert par la derni$([char]0xE8)re collecte valid$([char]0xE9)e ; v$([char]0xE9)rification actuelle non confirm$([char]0xE9)e" }
            else { "${name}: not covered by last settled collection; current check unconfirmed" }
        }
    })
    $parts -join '; '
}

function Format-LastCollect([string]$Timestamp, [string[]]$Sources) {
    $names = @($Sources | ForEach-Object { Get-SourceName $_ }) -join ', '
    if ($language -ceq 'fr') { "Derni$([char]0xE8)re collecte valid$([char]0xE9)e : $(Format-DisplayTimestamp $Timestamp) ; sources couvertes : $names." }
    else { "Last settled collection: $(Format-DisplayTimestamp $Timestamp); covered sources: $names." }
}

function Get-ReviewHeader {
    $path = Join-Path $Workspace 'state/daily-review.json'
    if (-not (Test-Path -LiteralPath $path)) { return '<p class="sources">Review preparation: not recorded. Collection metadata above describes the last settled collection.</p>' }
    try {
        $review = Read-JsonFile $path
        if (-not (Read-Timestamp $review.preparation_cutoff) -or @('preparing', 'prepared', 'partial', 'complete') -cnotcontains $review.status) { throw 'Invalid review state' }
        if (-not $currentReview) { return '<p class="sources warn">Earlier review preparation is not eligible for today; current source checks are unconfirmed.</p>' }
        $status = if ($review.status -ceq 'complete') { 'Complete review' } else { 'Partial review' }
        "<p class=`"sources`" data-review-status=`"$(Html $review.status)`">$(Html $status); prepared through $(Html (Format-DisplayTimestamp $review.preparation_cutoff)); nominal window from $(Html $(if ($review.previous_preparation_cutoff) { Format-DisplayTimestamp $review.previous_preparation_cutoff } else { 'first bounded preparation' })).</p>"
        "<p class=`"sources`">Dialogue $(Html $(if ($review.completed_at) { 'completed ' + (Format-DisplayTimestamp $review.completed_at) } else { 'not completed' })). Completion does not advance source cursors.</p>"
        $coverage = @(foreach ($entry in $review.coverage) {
            $interval = if ($entry.through) { " [$(Format-DisplayTimestamp $entry.from) through $(Format-DisplayTimestamp $entry.through)]" } else { '' }
            "$(Html (Format-SourceStatus $entry.source $entry.status))$([Net.WebUtility]::HtmlEncode($interval)) - $(Html $entry.detail)"
        })
        "<p class=`"sources`">Preparation coverage: $(if ($coverage) { $coverage -join '; ' } else { 'not recorded' })</p>"
        $proposalPath = Join-Path $Workspace 'state/proposal.json'
        if (Test-Path -LiteralPath $proposalPath) {
            $line = 0
            $pending = @(foreach ($operation in (Read-JsonFile $proposalPath).operations) {
                $line++
                $title = if ($operation.fields.title) { $operation.fields.title } else { $operation.id }
                "$line. $(Html $title)"
            })
            if ($pending) { "<p class=`"sources`">Pending proposal (proposed only): $($pending -join '; ')</p>" }
        }
    }
    catch { '<p class="sources fail">Review preparation unavailable or invalid; current source coverage is unconfirmed.</p>' }
}

function Get-SourceHeader {
    $state = Get-SourceReadiness
    if (-not $state) { return '<p class="sources">Source readiness: not prepared.</p>' }
    $questions = @((Read-OpenQuestions).questions | Where-Object { $_.readiness_id })
    "<p class=`"sources`">Source setup: $($questions.Count) question(s) waiting for the daily review conversation.</p>"
    foreach ($source in 'mail', 'tracker', 'chat') {
        $scopes = @($state.scopes.PSObject.Properties | Where-Object { $_.Value.active -and $_.Value.source -ceq $source })
        $proofs = $state.connections.$source.capabilities.PSObject.Properties
        $limited = @($proofs | Where-Object { $_.Value.status -cne 'supported' } | ForEach-Object { "$($_.Name): $($_.Value.status)" })
        $required = @($scopes | ForEach-Object { $_.Value.capability }) + @(if ($source -ceq 'tracker' -and $scopes.Count) { 'tracker_updates' })
        $untested = @($required | Select-Object -Unique | Where-Object { -not $state.connections.$source.capabilities.PSObject.Properties[$_] })
        $pending = @($scopes | Where-Object { -not $_.Value.complete })
        $detail = if ($Connections.$source.mode -ceq 'off') { 'off' } elseif (-not $scopes.Count) { 'no project-specific source configured' } else { "$($scopes.Count) watch entries; $($pending.Count) catch-up/continuation pending" }
        if ($limited) { $detail += '; searches skipped: ' + ($limited -join ', ') }
        if ($untested.Count) { $detail += '; untested searches: ' + ($untested -join ', ') }
        "<p class=`"sources`">Setup - $(Html (Get-SourceName $source)): $(Html $detail).</p>"
    }
}
