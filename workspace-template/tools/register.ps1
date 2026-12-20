# The register tool runs in Python, tools\register.py, which says what it does. The lines after the
# parameters start it with the same arguments, for whoever starts the register tool here:
#
#   powershell -NoProfile -File tools\register.ps1 <command> [arguments] [-Today yyyy-mm-dd] [-Now timestamp]
#
# The arguments go over whole, as JSON: on the command line of a program, Windows PowerShell 5.1
# would drop an empty one and the quotes inside one.
#
# Below them is a small runner for a command file written in PowerShell, commands\<name>.ps1, which
# register.py starts for a command that has no Python file. Such a file runs with $Workspace, $Tools
# and its own arguments in $Arguments, and fails the run by setting $ExitCode. The runner stays until
# the switch to Python of the start (#59, phase 3).
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
param(
    [Parameter(Position = 0)][string]$Command,
    [string]$Today,
    [string]$Now,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
)

$ErrorActionPreference = 'Stop'
if (-not $env:PO_KIT_LEGACY_REGISTER) {
    $env:PO_KIT_ARGS = ConvertTo-Json -Compress -InputObject @(@($Command) +
        @(if ($PSBoundParameters.ContainsKey('Today')) { '-Today', $Today }) +
        @(if ($PSBoundParameters.ContainsKey('Now')) { '-Now', $Now }) + @($Arguments | Where-Object { $null -ne $_ }))
    & uv.exe run --no-project --quiet python -B (Join-Path $PSScriptRoot 'register.py')
    exit $LASTEXITCODE
}
# A command this run starts, as the launcher, goes through register.py again.
$env:PO_KIT_LEGACY_REGISTER = $null
# Agents read the output as UTF-8. A run without a console cannot set this, and does not need to.
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
$Tools = $PSScriptRoot
$Workspace = Split-Path -Parent $Tools
# An exit inside a command file only leaves that file, so the exit code is carried over here.
$ExitCode = 0
. (Join-Path $Tools "commands\$Command.ps1")
exit $ExitCode

# --- Kept for tests\test_meeting_isolation.py --------------------------------------------------
# Never run here: that test reads these three functions from this file, beside the meeting context,
# until phase 2 rewrites it to check the Python code instead (#76).

function Read-Timestamp([string]$Text) {
    # The moment a text states, or nothing when the text is not a timestamp. The offset is
    # written +01:00 or Z, and fractions of a second are accepted.
    $moment = [DateTimeOffset]::MinValue
    if ($Text -cmatch '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)$' -and
        [DateTimeOffset]::TryParse($Text, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$moment)) { $moment }
}

function Test-TitleWords([string]$Title, $Words, [string[]]$Default) {
    # Whether a meeting's title holds one of the words of a setting, whatever the case, or one of
    # the default words when the setting lists none.
    $listed = @($Words | Where-Object { "$_".Trim() })
    if (-not $listed) { $listed = $Default }
    @($listed | Where-Object { $Title.IndexOf("$_".Trim(), [StringComparison]::OrdinalIgnoreCase) -ge 0 }).Count -gt 0
}

function Get-MeetingBrief($Meeting, $Records, $Notes) {
    # The brief of a meeting, from the records of the register and the agent's notes:
    # - subjects: the active subjects whose watch list names a person among its attendees, or a
    #   keyword its title holds, as whole words, whatever the case of the letters: the keyword AI
    #   is not in "Daily";
    # - banks: the client banks of the settings that its title or an attendee names. A meeting with
    #   a client bank keeps the subjects that name that bank or none, as view bank does. A meeting
    #   that names none has the banks of its subjects;
    # - commitments and decisions: the open commitments and the pending decisions of its subjects;
    # - note: the agent's note on it.
    $holds = { param($Text, $Part) "$Part".Trim() -and [regex]::IsMatch("$Text", '(?<![\p{L}\p{N}])' + [regex]::Escape("$Part".Trim()) + '(?![\p{L}\p{N}])', 'IgnoreCase') }
    $attendees = @($Meeting.attendees | Where-Object { $_ })
    $named = @($Settings.banks | Where-Object { $bank = $_; (& $holds $Meeting.title $bank) -or @($attendees | Where-Object { & $holds $_ $bank }).Count })
    $scope = Get-MeetingScope $Meeting $Records $Notes
    $subjects = @($scope.subjects | Where-Object { $scope.basis -ceq 'explicit' -or -not $named -or -not $_.banks -or @($_.banks | Where-Object { $named -ccontains $_ }).Count })
    $ids = @($subjects | ForEach-Object { $_.id })
    $dated = { param($Date) if ($Date) { $Date } else { '9999-99-99' } }
    @{
        subjects    = $subjects
        banks       = $(if ($named) { $named } else { @($subjects | ForEach-Object { $_.banks } | Where-Object { $_ } | Select-Object -Unique) })
        commitments = @($Records | Where-Object { $_.type -ceq 'commitment' -and $_.status -ceq 'open' -and $ids -ccontains $_.subject } | Sort-Object { & $dated $_.due_date }, id)
        decisions   = @($Records | Where-Object { $_.type -ceq 'decision' -and $_.status -ceq 'pending' -and $ids -ccontains $_.subject } | Sort-Object { & $dated $_.needed_by }, id)
        note = $scope.note
        scope_basis = $scope.basis
        candidate_subjects = @($scope.candidates)
    }
}
