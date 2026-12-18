Test 'morning message and collection times use the PO timezone across midnight' {
    $ws = New-TestWorkspaceWithSubject
    $settings = Read-Json (Join-Path $ws 'settings.json')
    $settings | Add-Member NoteProperty timezone 'SE Asia Standard Time' -Force
    Write-Json (Join-Path $ws 'settings.json') $settings
    $connections = Read-Json (Join-Path $ws 'connections.json')
    $connections.mail = @{ mode = 'folder'; folder = 'exports/mail' }
    Write-Json (Join-Path $ws 'connections.json') $connections
    Set-CollectProposal $ws '2026-03-09T23:50:00Z' 'notes', 'mail'
    Invoke-Register $ws apply -Today 2026-03-10 | Out-Null
    Write-Json (Join-Path $ws 'state/morning.json') @{
        meetings = @(); first = @(); progress = @{}
        messages = @(@{ source = 'mail'; from = 'the sponsor'; where = 'pilot'; sent = '2026-03-09T23:30:00Z'; text = 'Can you confirm the pilot?' })
    }
    $run = Invoke-Register $ws morning -Now '2026-03-10T09:00:00+07:00'
    Assert-Equal 0 $run.ExitCode "morning result: $($run.Output)"
    $page = [IO.File]::ReadAllText((Join-Path $ws 'views/morning.html'), $Utf8)
    Assert-Match $page '<b>06:30</b>' 'message on the PO current day'
    Assert-Match $page 'Last settled collection: 2026-03-10T06:50:00\+07:00; covered sources: Inbox notes, Mail\.' 'collection in PO time'
    Assert-True ($page -notmatch '<b>[^<]*23:30</b>') 'sender clock was displayed'
    $settings.timezone = 'Romance Standard Time'
    Write-Json (Join-Path $ws 'settings.json') $settings
    Set-CollectProposal $ws '2026-03-30T07:50:00Z' 'notes', 'mail'
    Invoke-Register $ws apply -Today 2026-03-30 | Out-Null
    Write-Json (Join-Path $ws 'state/morning.json') @{
        meetings = @(); first = @(); progress = @{}
        messages = @(@{ source = 'mail'; from = 'the sponsor'; where = 'pilot'; sent = '2026-03-30T07:30:00Z'; text = 'Can you confirm the pilot?' })
    }
    $run = Invoke-Register $ws morning -Now '2026-03-30T10:00:00+02:00'
    Assert-Equal 0 $run.ExitCode "Example region summer result: $($run.Output)"
    $page = [IO.File]::ReadAllText((Join-Path $ws 'views/morning.html'), $Utf8)
    Assert-Match $page '<b>09:30</b>' 'Example region daylight-saving message hour'
    Assert-Match $page 'Last settled collection: 2026-03-30T09:50:00\+02:00; covered sources: Inbox notes, Mail\.' 'Example region daylight-saving collection hour'
}

Test 'morning asks today about a subject without follow-up and requires PO agreement to defer' {
    $routine = [IO.File]::ReadAllText((Join-Path $KitRoot 'routines/morning/SKILL.md'))
    Assert-Match $routine 'Ask today about each active subject with nothing to follow' 'same-day subject attention rule'
    Assert-Match $routine 'Set a later date only after the PO agrees' 'human postponement authority'
}
