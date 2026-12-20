# The scenario runner: what it builds, what it checks and what it reports, proven without any
# agent. A script stands in for the agent: it starts no model, costs nothing and does as told.
# The scenarios themselves, which do start an agent, are run by scenarios\run.ps1.

$FakeAgent = "powershell -NoProfile -File `"$(Join-Path $Fixtures 'fake-agent.ps1')`""

function Invoke-Scenarios {
    # Runs the scenario runner once: Invoke-Scenarios -Agent $FakeAgent subject-create
    # Returns its output (standard output and errors together) and its exit code.
    $ErrorActionPreference = 'Continue'
    # Windows PowerShell 5.1 hands a quote inside an argument to a program only when it is escaped.
    $arguments = @($args | ForEach-Object { "$_".Replace('"', '\"') })
    # The runner works in the temporary folder of the machine: under the test root, for these tests.
    $temp = $env:TMP
    $env:TMP = $TestRoot
    try { $lines = & powershell.exe -NoProfile -File (Join-Path $KitRoot 'scenarios\run.ps1') @arguments 2>&1 | ForEach-Object { "$_" } }
    finally { $env:TMP = $temp }
    @{ Output = ($lines -join "`n"); ExitCode = $LASTEXITCODE }
}

Test 'the no-follow-up live scenario requires the question today and rejects unapproved pending postponement' {
    $question = 'What should we follow for Branch opening hours page?'
    $agent = "$FakeAgent -Stream -Questions `"$Fixtures\morning-no-follow-up.questions.json`" -Say `"$question`""
    $good = Invoke-Scenarios -Agent $agent morning-no-follow-up
    Assert-Equal 0 $good.ExitCode "question asked without postponement: $($good.Output)"
    $bad = Invoke-Scenarios -Agent "$agent -Proposal `"$Fixtures\morning-unapproved-postpone.proposal.json`" -Pending" morning-no-follow-up
    Assert-Equal 1 $bad.ExitCode 'unapproved pending postponement rejected'
    Assert-Match $bad.Output 'FAIL.*state/proposal.json is absent' 'pending date change is detected'
    $silent = Invoke-Scenarios -Agent "$FakeAgent -Stream -Questions `"$Fixtures\morning-no-follow-up.questions.json`"" morning-no-follow-up
    Assert-Equal 1 $silent.ExitCode 'question saved but never asked is rejected'
}

