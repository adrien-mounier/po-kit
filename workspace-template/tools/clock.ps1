# The clock of the daily's helper (review.py): a moment, or now, in a Windows time zone, to the
# fraction of a second, with its offset. An empty zone keeps the offset of the moment given, or of
# the machine's clock, as the register tool does with an empty timezone in the settings.
#
#   powershell -NoProfile -File clock.ps1 -Zone "Tokyo Standard Time" [-At 2026-03-02T08:30:00+01:00]
#
# Keep this file in plain ASCII: Windows PowerShell 5.1 misreads other characters in a script
# saved without a byte order mark.
param([string]$Zone, [string]$At)
$ErrorActionPreference = 'Stop'
$moment = if ($At) { [DateTimeOffset]::Parse($At) } else { [DateTimeOffset]::Now }
$local = if ($Zone.Trim()) { [TimeZoneInfo]::ConvertTime($moment, [TimeZoneInfo]::FindSystemTimeZoneById($Zone)) } else { $moment }
$local.ToString('yyyy-MM-ddTHH:mm:ss.FFFFFFFzzz', [Globalization.CultureInfo]::InvariantCulture)
