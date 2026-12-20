# readiness: the source set-up of the watch lists, kept by tools\source_readiness.py.
#   readiness refresh                    the plan: approved scopes, proofs to make, set-up questions
#   readiness capability <proof.json>    records the proof of one search of a connection
#   readiness suggest <suggestions.json> keeps what the evidence reveals, as questions for the PO
#   readiness reject <readiness_id>      a suggestion refused, never offered again
#   readiness defer <readiness_id>       a question nobody can answer yet, asked again in seven days
$action = if ($Arguments.Count) { $Arguments[0] } else { 'refresh' }
$extra = @($Arguments | Select-Object -Skip 1)
& uv run --no-project python (Join-Path $Tools 'source_readiness.py') --workspace $Workspace --now $Now $action @extra
if ($LASTEXITCODE -ne 0) { Stop-Run 'Source readiness failed. Correct the reported evidence or state before continuing.' }
