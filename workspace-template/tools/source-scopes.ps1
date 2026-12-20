# Scoped catch-up uses native DateTimeOffset precision, not a global cursor reset.
function Get-SourceReadiness {
    $path = Join-Path $Workspace 'state/source-readiness.json'
    if (Test-Path -LiteralPath $path) { Read-JsonFile $path }
}

function Get-ReadyScope([string]$Source, [string]$Id) {
    $state = Get-SourceReadiness
    $scope = $state.scopes.$Id
    if (-not $scope -or -not $scope.active -or $scope.source -cne $Source) { throw 'This source scope is absent or no longer active; run readiness refresh.' }
    $connection = $state.connections.$Source
    $current = [ordered]@{}
    foreach ($property in $Connections.$Source.PSObject.Properties) { if ($property.Name -cne 'verified') { $current[$property.Name] = $property.Value } }
    if ((ConvertTo-Json -InputObject $current -Depth 20 -Compress) -cne (ConvertTo-Json -InputObject $connection.configuration -Depth 20 -Compress)) { throw 'Connection configuration changed; run readiness refresh and retest the required searches.' }
    # A folder of exported files is searched by the kit itself, matched files only: nothing to prove.
    $needs = if ($Connections.$Source.mode -ceq 'folder') { @() } else { @($scope.capability) + @(if ($Source -ceq 'tracker') { 'tracker_updates' }) }
    foreach ($capability in $needs) {
        $proof = $connection.capabilities.$capability
        if ($proof.status -cne 'supported' -or $proof.identity -cne $scope.identity) { throw "Search '$capability' has no current supported capability proof; keep this scope skipped." }
    }
    $scope
}

function Select-ScopeBatch([string]$Source, [string]$Id, $Candidates) {
    try { $scope = Get-ReadyScope $Source $Id } catch { Stop-Run $_.Exception.Message }
    $state = Get-SourceReadiness
    $cutoff = if ($scope.cutoff) { Read-Timestamp $scope.cutoff } else { Read-Timestamp $scope.from }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $sourceKey = $Source + '@' + $scope.identity
    foreach ($seenId in @($state.processed_ids.$sourceKey)) { if ($seenId) { [void]$seen.Add($seenId) } }
    $boundaryIds = @($scope.cursor_ids)
    $ids = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $valid = @(foreach ($item in @($Candidates)) {
        $when = Read-Timestamp $item.when
        if (-not "$($item.id)".Trim() -or -not $when -or -not $ids.Add("$($item.id)")) { Stop-Run 'Scoped selection needs distinct native version IDs and timestamps with offset.' }
        if ($item.scope -cne $Id) { Stop-Run 'Every matched metadata item must name this exact scope; search only its watch entry.' }
        if ($when -ge $cutoff -and $when -le (Read-Timestamp $Now) -and -not $seen.Contains("$($item.id)") -and -not ($when -eq $cutoff -and $boundaryIds -ccontains "$($item.id)")) { $item }
    })
    $cap = if ($Settings.per_source_cap -gt 0) { [int]$Settings.per_source_cap } else { 50 }
    $selected = @($valid | Sort-Object @{ Expression = { (Read-Timestamp $_.when).UtcDateTime.Ticks } }, id | Select-Object -First $cap)
    $capped = $valid.Count -gt $cap
    $next = if ($capped) { "$($selected[-1].when)" } else { $Now }
    $cursor = @($selected | Where-Object { (Read-Timestamp $_.when) -eq (Read-Timestamp $next) } | ForEach-Object { "$($_.id)" })
    if ($cutoff -eq (Read-Timestamp $next)) { $cursor = @($scope.cursor_ids) + $cursor }
    [ordered]@{
        selected = $selected
        scope_read = [ordered]@{ source = $Source; scope = $Id; generation = $scope.generation; cutoff = $next;
            items = $selected.Count; cap_reached = $capped; cursor_ids = @($cursor | Where-Object { $_ } | Select-Object -Unique);
            processed_ids = @($selected | ForEach-Object { "$($_.id)" }) }
    }
}

function Test-ScopeCollect($Collect) {
    foreach ($read in $Collect.scope_reads) {
        try { $scope = Get-ReadyScope $read.source $read.scope } catch { $_.Exception.Message; continue }
        $minimum = if ($scope.cutoff) { Read-Timestamp $scope.cutoff } else { Read-Timestamp $scope.from }
        $cutoff = Read-Timestamp $read.cutoff
        if (-not $cutoff -or $cutoff -lt $minimum -or $cutoff -gt (Read-Timestamp $Collect.collected_at)) { 'A scope receipt moves backwards or beyond its collection cutoff.' }
        if ($scope.generation -cne $read.generation) { 'The receipt belongs to an obsolete watch-entry generation.' }
        if (@($read.processed_ids).Count -ne $read.items -or @($read.processed_ids | Select-Object -Unique).Count -ne $read.items) { 'Scope items must equal distinct processed native version IDs.' }
    }
    foreach ($group in @($Collect.scope_reads | Group-Object scope | Where-Object Count -gt 1)) { "scope '$($group.Name)' has duplicate collection receipts" }
    $cap = if ($Settings.per_source_cap -gt 0) { [int]$Settings.per_source_cap } else { 50 }
    foreach ($group in @($Collect.scope_reads | Group-Object source)) {
        if (($group.Group | Measure-Object -Property items -Sum).Sum -gt $cap) { "Source '$($group.Name)' exceeds its per-source body cap across watch scopes." }
    }
    $state = Get-SourceReadiness
    foreach ($read in $Collect.sources_read) {
        if (@($state.scopes.PSObject.Properties | Where-Object { $_.Value.active -and $_.Value.source -ceq $read.source }).Count) {
            "Source '$($read.source)' has scoped watches; settle scope_reads instead of advancing a global cursor."
        }
    }
}

function Save-ScopeCollect($Collect) {
    if (-not $Collect.scope_reads) { return }
    $state = Get-SourceReadiness
    if (-not $state.processed_ids) { $state | Add-Member -NotePropertyName processed_ids -NotePropertyValue ([pscustomobject]@{}) }
    foreach ($read in $Collect.scope_reads) {
        $scope = $state.scopes.($read.scope)
        $scope.cutoff = $read.cutoff
        $scope.cursor_ids = @($read.cursor_ids)
        $scope.complete = -not $read.cap_reached
        $scope | Add-Member -NotePropertyName items -NotePropertyValue $read.items -Force
        $scope | Add-Member -NotePropertyName collected_at -NotePropertyValue $Collect.collected_at -Force
        $sourceKey = $read.source + '@' + $scope.identity
        $ids = @($state.processed_ids.$sourceKey) + @($read.processed_ids)
        $state.processed_ids | Add-Member -NotePropertyName $sourceKey -NotePropertyValue @($ids | Where-Object { $_ } | Select-Object -Unique) -Force
        "read $($read.source) scope $($read.scope) up to $($read.cutoff): $($read.items) item(s)$(Format-CapReached $read)"
    }
    Write-JsonFile (Join-Path $Workspace 'state/source-readiness.json') $state
}

function Get-ScopedCoverage([string]$Source, $Collect) {
    $state = Get-SourceReadiness
    $scopes = @($state.scopes.PSObject.Properties | Where-Object { $_.Value.active -and $_.Value.source -ceq $Source } | ForEach-Object { $_.Value })
    if (-not $scopes.Count) { return }
    $read = @($scopes | Where-Object { $_.cutoff } | Sort-Object { (Read-Timestamp $_.cutoff).UtcDateTime.Ticks })
    $missing = @($scopes | Where-Object { -not $_.complete -or $_.collected_at -cne $Collect.collected_at })
    @{ source = $Source; mode = $Connections.$Source.mode; scoped = $true; covered = -not $missing.Count -and $Collect.not_covered -cnotcontains $Source;
       read = $(if ($read.Count) { @{ cutoff = $read[0].cutoff; collected_at = $read[0].collected_at; items = ($scopes | Measure-Object -Property items -Sum).Sum; cap_reached = $missing.Count -gt 0 } }) }
}

function Set-ArchivedSuggestionPaths {
    $state = Get-SourceReadiness
    if (-not $state) { return }
    foreach ($item in $state.suggestions.PSObject.Properties) {
        $source = $item.Value.source
        if ($source.where) { $source.where = Resolve-ArchivedSourcePath "$($source.where)" }
    }
    Write-JsonFile (Join-Path $Workspace 'state/source-readiness.json') $state
}
