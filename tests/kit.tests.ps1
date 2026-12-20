# What the kit ships: the empty workspace template and its defaults.

$Template = Join-Path $KitRoot 'workspace-template'

Test 'the workspace template has the full layout, and a new workspace starts empty' {
    $ws = New-TestWorkspace
    $folders = 'inbox\done', 'register\subjects', 'register\commitments', 'register\decisions', 'register\risks', 'register\benefits',
        'views\weekly', 'state', 'tools'
    $tracked = git -C $ws ls-files
    foreach ($folder in $folders) {
        Assert-True (Test-Path (Join-Path $Template $folder) -PathType Container) "the template lacks the folder $folder"
        # Version control keeps a folder only when it holds a file.
        $prefix = $folder.Replace('\', '/') + '/'
        Assert-True (@($tracked | Where-Object { $_.StartsWith($prefix) }).Count -gt 0) "version control would lose the folder $folder"
    }
    foreach ($file in 'settings.json', 'connections.json', 'tools\register.ps1') {
        Assert-True (Test-Path (Join-Path $Template $file) -PathType Leaf) "the template lacks the file $file"
    }
    Assert-Equal 0 @(Get-ChildItem (Join-Path $ws 'register') -Recurse -File -Filter *.json).Count 'records in a new workspace'
    Assert-True (-not (Test-Path (Join-Path $ws 'state\proposal.json'))) 'a new workspace has a pending proposal'
}

Test 'the default settings hold the delays, the validation mode, the languages, the cap, a short list of kinds of task, and empty gates, objectives, client banks and sponsor' {
    $settings = Read-Json (Join-Path $Template 'settings.json')

    Assert-Equal 1 $settings.format_version 'format version'
    Assert-Equal 7 $settings.delays_in_days.subject 'delay for subjects'
    Assert-Equal 2 $settings.delays_in_days.inbox_note 'delay for inbox notes'
    Assert-Equal 3 $settings.delays_in_days.source 'delay for sources'
    Assert-Equal 'interpreted' $settings.validation_mode 'validation mode'
    Assert-Equal 'en' $settings.languages.default 'default language'
    Assert-Equal 'en' $settings.languages.sponsor "sponsor's language"
    Assert-True ($settings.per_source_cap -is [int] -and $settings.per_source_cap -gt 0) 'the per-source cap is not a positive number'
    Assert-Equal 0 @($settings.gates).Count 'gates'
    Assert-Equal 0 @($settings.objectives).Count 'objectives'
    Assert-True ($null -ne $settings.PSObject.Properties['banks'] -and @($settings.banks).Count -eq 0) 'client banks'
    Assert-Equal 'steering pack, intake review, ticket refinement, client meeting preparation' (@($settings.task_kinds) -join ', ') 'kinds of task'
    Assert-Equal '' $settings.sponsor.name "sponsor's name"
    Assert-Equal '' $settings.sponsor.email "sponsor's address"
}

Test 'the default connections read notes from a folder, which is always the inbox, and set mail, tracker and chat to off' {
    $connections = Read-Json (Join-Path $Template 'connections.json')

    Assert-Equal 'folder' $connections.notes.mode 'notes mode'
    Assert-Equal 'off' $connections.mail.mode 'mail mode'
    Assert-Equal 'off' $connections.tracker.mode 'tracker mode'
    Assert-Equal 'off' $connections.chat.mode 'chat mode'
}

Test 'every routine is a folder that an agent loads as a skill: its SKILL.md opens with its name and a description' {
    $routines = @(Get-ChildItem (Join-Path $KitRoot 'routines') -Directory)
    Assert-True ($routines.Count -gt 0) 'the kit ships no routine'
    foreach ($routine in $routines) {
        $text = Get-Content -LiteralPath (Join-Path $routine.FullName 'SKILL.md') -Raw -Encoding UTF8
        Assert-True ($text -match '(?s)^---\r?\n(.+?)\r?\n---\r?\n') "the routine $($routine.Name) does not open with its name and description between two lines of three dashes"
        $opening = $Matches[1]
        Assert-Match $opening "(?m)^name: $([regex]::Escape($routine.Name))\s*$" "name of the routine $($routine.Name)"
        Assert-Match $opening '(?m)^description: \S' "description of the routine $($routine.Name)"
    }
}

Test 'every file beside the routines is a reference they share, named with the kit''s prefix: po-kit-<name>.md' {
    $references = @(Get-ChildItem (Join-Path $KitRoot 'routines') -File | ForEach-Object { $_.Name })
    Assert-True ($references -contains 'po-kit-workspace-resolution.md') "the workspace resolution is not beside the routines: $references"
    Assert-Equal '' "$($references -cnotmatch '^po-kit-[a-z0-9]+(-[a-z0-9]+)*\.md$')" 'files beside the routines without the prefix'
}

# Two checks over every file of the kit. The products are named by their role (the mail, the chat,
# the calendar, the tracker) everywhere; the agents are named nowhere a routine or a tool of the
# workspace can say it, since both run unchanged on every machine. The redaction of the work
# machine's export left its placeholders in angle brackets; none may remain.
# A name that is also a common word (an exchange, the outlook) is caught with its capital only.
$Products = '\b((?i:Gmail|Jira|Azure DevOps|Microsoft Teams|Mattermost|Webex|Google Chat|WhatsApp|Google Calendar|Microsoft Graph)|Outlook|Exchange|Slack|Teams|Graph)\b'
$Agents = '(?i)\b(Claude|Codex|Copilot|Gemini|MCP)\b'
# CSS writes a value of type URL as type(<url>): that one is no placeholder.
$Placeholders = '(?<!type\()<(HOME|KIT|WORKSPACE|account-id|host|internal-tool|mail-connector|port|tracker-connector|url)>'

function Find-Named([string]$Root, [string[]]$Files, [string]$Pattern) {
    # Each match of the pattern in the files under a root, as "file: match".
    foreach ($file in $Files) {
        foreach ($match in [regex]::Matches([IO.File]::ReadAllText((Join-Path $Root $file), $Utf8), $Pattern)) { "${file}: $($match.Value)" }
    }
}

function Get-KitFiles {
    # Every file of the kit, tracked or new, but this one, which holds the lists.
    @(git -C $KitRoot ls-files --cached --others --exclude-standard) -ne 'tests/kit.tests.ps1'
}

Test 'no file of the kit names a mail, chat, calendar or tracker product, and no routine and no tool of the workspace names an agent' {
    $files = Get-KitFiles
    Assert-True ($files -contains 'routines/collect/SKILL.md' -and $files -contains 'workspace-template/tools/register.ps1') 'the files of the kit were not found'
    Assert-Equal '' "$(Find-Named $KitRoot $files $Products)" 'products named'
    Assert-Equal '' "$(Find-Named $KitRoot @($files -match '^(routines|workspace-template/tools)/') $Agents)" 'agents named'
}

Test 'no file of the kit holds a placeholder the redaction of the work machine left' {
    Assert-Equal '' "$(Find-Named $KitRoot (Get-KitFiles) $Placeholders)" 'placeholders left'
}

Test 'the two checks catch every product, agent and placeholder of a fixture built to break them, and no ordinary word, tag or usage text' {
    $fixture = Join-Path $TestRoot ('names-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Path $fixture -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $fixture 'products.md'), (
            'Read the mail in Outlook, the tickets in jira and the chat in Teams, through the Microsoft Graph; a thread on Slack; an Exchange mailbox. Ask Claude or the MCP server.',
            'Not products: three teams, the outlook for March, an exchange with the sponsor, some slack in the plan, a graph of the week, po-teams-retrieval.md.') -join "`n", $Utf8)
    [IO.File]::WriteAllText((Join-Path $fixture 'placeholders.md'), (
            'Read <WORKSPACE>/projects/<subject>/documentation/<source>.md through the <tracker-connector> and the <mail-connector>, or <internal-tool>/Codex,',
            'at https://<host>:<port>/<url> with <account-id>, under <HOME> and <KIT>.',
            'Not placeholders: <workspace>/tools/register.ps1, install.ps1 -Workspace <folder>, <div class="day">, <a href="#">, <url-list>, <Host>, attr(data-u type(<url>)).') -join "`n", $Utf8)

    Assert-Equal 'products.md: Outlook | products.md: jira | products.md: Teams | products.md: Microsoft Graph | products.md: Slack | products.md: Exchange' ((Find-Named $fixture 'products.md', 'placeholders.md' $Products) -join ' | ') 'products found'
    Assert-Equal 'products.md: Claude | products.md: MCP | placeholders.md: Codex' ((Find-Named $fixture 'products.md', 'placeholders.md' $Agents) -join ' | ') 'agents found'
    $found = @(Find-Named $fixture 'products.md', 'placeholders.md' $Placeholders)
    Assert-Equal '' "$($found -notlike 'placeholders.md: *')" 'placeholders found in the file of products'
    Assert-Equal '<WORKSPACE> <tracker-connector> <mail-connector> <internal-tool> <host> <port> <url> <account-id> <HOME> <KIT>' (($found -replace '^placeholders\.md: ') -join ' ') 'placeholders found'
}

Test 'the default settings give the daily review a target length of 30 minutes, and the workspace rules say so' {
    Assert-Equal 30 (Read-Json (Join-Path $Template 'settings.json')).briefing_minutes 'length of the daily review'
    Assert-Match (Get-Content -LiteralPath (Join-Path $Template 'AGENTS.md') -Raw -Encoding UTF8) '`briefing_minutes`: as `30`, the length the daily review aims at' 'the setting in the workspace rules'
}

Test 'the workspace rules keep the open questions list in the state, as a fallback that every routine asks at the right moment, not a queue' {
    $rules = Get-Content -LiteralPath (Join-Path $Template 'AGENTS.md') -Raw -Encoding UTF8

    Assert-Match $rules 'state/questions\.json' 'where the list is'
    Assert-Match $rules '"questions": \[ \{ "about": "[^"]+", "question": "[^"]+", "recommended": "[^"]+", "added": "\d{4}-\d\d-\d\d" \}' 'what a question holds'
    Assert-Match $rules 'An answered question leaves the list' 'an answered question'
    Assert-Match $rules 'a fallback, not a queue' 'the list is a fallback'
    Assert-Match $rules 'two questions at most' 'a meeting that has ended'
}

Test 'the daily review holds the dialogue: one question at a time, the exact question that waits kept, the day plan as a table, the weekly prepared ahead, a close refused while a question waits; the morning offers it and asks nothing of its own' {
    $daily = Get-Content -LiteralPath (Join-Path $KitRoot 'routines\daily\SKILL.md') -Raw -Encoding UTF8
    $preparation = Get-Content -LiteralPath (Join-Path $KitRoot 'routines\po-kit-day-preparation.md') -Raw -Encoding UTF8
    $morning = Get-Content -LiteralPath (Join-Path $KitRoot 'routines\morning\SKILL.md') -Raw -Encoding UTF8

    Assert-Match $daily 'Run the maintained `prepare` command on invocation' 'the preparation'
    Assert-Match $daily 'Ask one material question at a time' 'one question at a time'
    Assert-Match $daily 'record it through `dialogue waiting`' 'the question that waits'
    Assert-Match $daily 'Silence, elapsed time or a partial page supplies no answer' 'silence is no answer'
    Assert-Match $daily 'Use \[capture\]\(\.\./capture/SKILL\.md\) as outcomes become established' 'capture as the review goes'
    Assert-Match $daily 'use `-DeferMorning` for register/day-plan saves' 'the page refreshed at a checkpoint'
    Assert-Match $daily 'Use two columns, \*\*Time\*\* and \*\*Activity\*\*' 'the day plan as a table'
    Assert-Match $daily 'Give lunch, breaks and buffers their own rows' 'lunch, breaks and margins as rows'
    Assert-Match $preparation 'propose a dedicated PO-and-agent block before the meeting, with a concrete date, start/end and purpose' 'the weekly ahead of time'
    Assert-Match $preparation 'Completion refuses a waiting checkpoint until its actual answer/deferral is recorded' 'no close while a question waits'
    Assert-Match $preparation 'Read the tracker as mail and chat are read' 'the tracker read as mail and chat'
    Assert-Match $morning 'offer the daily review' 'the morning offers the daily review'
    Assert-True ($morning -notmatch 'ok or next, more, skip, later, stop|## 6\. The briefing') 'the morning still holds a briefing of its own'
    Assert-True (($daily + $preparation) -notmatch '(?i)grill|tracker checks|booking helper') 'the daily refers to a skill of another machine or the work machine''s own helpers'
}

Test 'the workspace rules say how the settings list the gates, the objectives and the client banks' {
    $rules = Get-Content -LiteralPath (Join-Path $Template 'AGENTS.md') -Raw -Encoding UTF8

    Assert-Match $rules '`gates`: .*\["architecture review", "security review"\]' 'how gates are listed'
    Assert-Match $rules '`objectives`: .*\{ "number": 1, "title": "[^"]+" \}' 'how objectives are listed'
    Assert-Match $rules '`banks`: .*\["Harbour Bank", "North Bank"\]' 'how client banks are listed'
    Assert-Match $rules 'view bank Harbour Bank' 'how the portfolio view keeps to one client bank'
}

Test 'the workspace rules say how the connections declare a source: off, read from a folder, or read through a connector whose every search is proven' {
    $rules = Get-Content -LiteralPath (Join-Path $Template 'AGENTS.md') -Raw -Encoding UTF8

    Assert-Match $rules '\{ "mode": "off" \}' 'a source that is off'
    Assert-Match $rules '\{ "mode": "folder", "folder": "[^"]+" \}' 'a source read from a folder'
    Assert-Match $rules '\{ "mode": "connector", "connector": "[^"]+" \}' 'a source read through a connector'
    Assert-Match $rules 'A connector that answers proves no search: each search it makes for a watch list is proven once, with its date and evidence, through `readiness capability`' 'each search proven'
    Assert-Match $rules 'a search never proven, or proven unsupported, is not made, nor replaced by a wider read' 'a search the connector cannot make'
    Assert-Match $rules '"verified": \{ "result": "ok", "on": "\d{4}-\d\d-\d\d" \}' 'what a first read gave, and when'
    Assert-Match $rules '"result": "failed"' 'a verification that failed'
}

Test 'the workspace rules name the weekly synthesis as the one view the agent drafts, and say how the connections allow a mail draft and where the settings name the sponsor' {
    $rules = Get-Content -LiteralPath (Join-Path $Template 'AGENTS.md') -Raw -Encoding UTF8

    Assert-Match $rules 'weekly synthesis, `views/weekly/<date>\.md`, is the one view you draft' 'the view the agent drafts'
    Assert-Match $rules '`verify`' 'the command that makes the synthesis count'
    Assert-Match $rules '\{ "mode": "connector", "connector": "[^"]+", "drafts": true \}' 'a mail source that can create drafts'
    Assert-Match $rules '`sponsor`: .*\{ "name": "[^"]+", "email": "[^"]+" \}' 'how the settings name the sponsor'
    Assert-Match $rules '`languages`: .*\{ "default": "en", "sponsor": "fr" \}' 'how the settings give the languages'
}

Test 'the weekly routine ships a template of the seven blocks in every language of the kit, each opening with the title the portfolio view carries in that language, with "Value delivered" after "Progress and commitments"' {
    $languages = @(Get-ChildItem (Join-Path $Template 'tools\labels\*.json') | Sort-Object Name)
    Assert-Equal 'en fr' (@($languages | ForEach-Object { $_.BaseName }) -join ' ') 'languages of the kit'
    foreach ($language in $languages) {
        $path = Join-Path $KitRoot "routines\weekly\template-$($language.BaseName).md"
        Assert-True (Test-Path -LiteralPath $path) "the weekly routine has no template in '$($language.BaseName)'"
        Assert-True ([IO.File]::ReadAllBytes($path)[0] -ne 0xEF) "the template in '$($language.BaseName)' opens with a byte order mark"
        $blocks = @([IO.File]::ReadAllLines($path, $Utf8) | Where-Object { $_ -like '# *' })
        Assert-Equal 7 $blocks.Count "blocks of the template in '$($language.BaseName)': $($blocks -join ' | ')"
        Assert-Equal "# $((Read-Json $language.FullName).portfolio.title)" $blocks[0] "first block of the template in '$($language.BaseName)'"
        if ($language.BaseName -eq 'en') {
            Assert-Equal '# Portfolio view | # Progress and commitments | # Value delivered | # Proposed priorities | # Blockers and decisions expected from the sponsor | # Team capacity | # Not covered this week' ($blocks -join ' | ') 'the seven blocks, in order'
        }
        if ($language.BaseName -eq 'fr') {
            Assert-Equal ('# Avancement et engagements | # Valeur apport' + [char]0xE9 + 'e') ($blocks[1..2] -join ' | ') 'the block on value, after progress and commitments'
        }
    }
}

Test 'every script of the kit is plain ASCII, so Windows PowerShell 5.1 reads it right' {
    $scripts = @(git -C $KitRoot ls-files --cached --others --exclude-standard -- '*.ps1')
    Assert-True ($scripts.Count -gt 0) 'no script found'
    foreach ($script in $scripts) {
        $bytes = [IO.File]::ReadAllBytes((Join-Path $KitRoot $script))
        Assert-True (@($bytes | Where-Object { $_ -gt 127 }).Count -eq 0) "$script holds a character outside ASCII"
    }
}
