# select: choose a bounded batch from matched metadata before opening message bodies.
#   select mail state\mail-matches.json             a source without scoped watches
#   select mail state\mail-matches.json <scope-id>  one scope of readiness refresh, from its own cutoff
# Each candidate has id (native ID, or stable versioned export path), when (timestamp),
# and optionally where (the exact path or native reference). This command writes nothing.
$source = "$($Arguments | Select-Object -First 1)"
$given = "$($Arguments | Select-Object -Skip 1 -First 1)"
if (-not $given) { Stop-Run 'select takes a source and a JSON file of matched metadata.' }
$path = if (Split-Path -IsAbsolute $given) { $given } else { Join-Path $Workspace $given }
if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { Stop-Run "The matched metadata file '$given' is not available." }
$scope = "$($Arguments | Select-Object -Skip 2 -First 1)"
if ($scope) { $batch = Select-ScopeBatch $source $scope (Read-JsonFile $path) }
else {
    $state = Get-SourceReadiness
    if (@($state.scopes.PSObject.Properties | Where-Object { $_.Value.active -and $_.Value.source -ceq $source }).Count) { Stop-Run 'This source has scoped watches; use select <source> <matches.json> <scope-id> from readiness refresh.' }
    $batch = Select-CollectionBatch $source (Read-JsonFile $path)
}
ConvertTo-Json -InputObject $batch -Depth 10
