# The clock of the daily's helper (review.py): a moment, or now, in a Windows time zone, to the
# fraction of a second, with its offset.
#
#   powershell -NoProfile -File clock.ps1 -Zone "Tokyo Standard Time" [-At 2026-03-02T08:30:00+01:00]
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
param([string]$Zone, [string]$At)
$ErrorActionPreference = 'Stop'
$moment = if ($At) { [DateTimeOffset]::Parse($At) } else { [DateTimeOffset]::UtcNow }
$local = [TimeZoneInfo]::ConvertTime($moment, [TimeZoneInfo]::FindSystemTimeZoneById($Zone))
$local.ToString('yyyy-MM-ddTHH:mm:ss.FFFFFFFzzz', [Globalization.CultureInfo]::InvariantCulture)
