# selectbatch: select all enumerated scopes in one invocation, with one cap per source.
# Writes no register, proposal, source cursor or message body.
$given = "$($Arguments | Select-Object -First 1)"
if (-not $given) { Stop-Run 'selectbatch requires a preparation-bound metadata manifest.' }
$path = if (Split-Path -IsAbsolute $given) { $given } else { Join-Path $Workspace $given }
$manifest = Read-JsonFile $path
$review = Read-JsonFile (Join-Path $Workspace 'state/daily-review.json')
if (-not $review -or $manifest.preparation_id -cne $review.id -or
    (Read-Timestamp $manifest.cutoff) -ne (Read-Timestamp $review.preparation_cutoff) -or
    (Read-Timestamp $Now) -ne (Read-Timestamp $manifest.cutoff)) {
    Stop-Run 'Use this review ID and its exact preparation cutoff with -Now.'
}
$seen = @{}
$inputs = @()
foreach ($batch in @($manifest.batches)) {
    if ($batch.source -cnotin @('mail', 'chat', 'tracker') -or -not $batch.scope -or $seen.ContainsKey($batch.scope)) {
        Stop-Run 'Provide each matched mail/chat/tracker scope exactly once.'
    }
    $seen[$batch.scope] = $true
    try { $scope = Get-ReadyScope $batch.source $batch.scope } catch { Stop-Run $_.Exception.Message }
    if (-not @($scope.subjects | Where-Object { $review.scope -ccontains $_ }).Count -or $batch.generation -cne $scope.generation) {
        Stop-Run 'This scope is outside the preparation or belongs to an obsolete generation.'
    }
    if ($batch.complete -isnot [bool] -or -not $batch.complete -or -not "$($batch.detail)".Trim()) {
        Stop-Run 'Enumeration must be complete with factual paging/version limits; retain incomplete reads as partial coverage.'
    }
    $metadataPath = if (Split-Path -IsAbsolute $batch.metadata) { $batch.metadata } else { Join-Path (Split-Path -Parent $path) $batch.metadata }
    $matches = Read-JsonFile $metadataPath
    $inputs += @{ batch = $batch; matches = $matches }
}
$originalCap = $Settings.per_source_cap
$cap = if ($originalCap -gt 0) { [int]$originalCap } else { 50 }
$totals = @{ mail = 0; chat = 0; tracker = 0 }
$results = @()
try {
    foreach ($item in $inputs) {
        $batch = $item.batch
        $remaining = $cap - $totals[$batch.source]
        if ($remaining -le 0) {
            $results += @{ source = $batch.source; scope = $batch.scope; status = 'deferred'; metadata = $batch.metadata; detail = 'Per-source cap exhausted; no receipt or cursor advance.' }
            continue
        }
        $Settings.per_source_cap = $remaining
        $selection = Select-ScopeBatch $batch.source $batch.scope $item.matches
        $totals[$batch.source] += @($selection.selected).Count
        $results += @{ source = $batch.source; scope = $batch.scope; status = $(if ($selection.scope_read.cap_reached) { 'partial' } else { 'selected' });
            selected = @($selection.selected); scope_read = $selection.scope_read; detail = $batch.detail }
    }
}
finally { $Settings.per_source_cap = $originalCap }
ConvertTo-Json -Depth 20 -InputObject @{ preparation_id = $review.id; cutoff = $manifest.cutoff;
    batches = $results; totals = $totals; per_source_cap = $cap; collection_settled = $false }
