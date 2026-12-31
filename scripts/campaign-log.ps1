# Copies the campaign lines from Path of Exile 2's own log, so the leveling guide
# can learn which steps the game writes down.
#
# It only reads the game's log. The copy goes to logs\campaign.txt in this folder
# and holds zone changes, level-ups, rewards, and what characters in the game say.
# Whispers, party, guild, trade and global chat are left out, and so are the notices
# about players who come and go. Something a player said near you could slip through.
#
# Run it by double-clicking campaign-log.cmd.

param(
    [string]$File = '',               # the game's log, if it isn't in the usual place
    [string]$Since = '2026/12/01'     # nothing older than this
)

$ErrorActionPreference = 'Stop'

function Find-Log {
    # A running game knows best where it lives.
    $folders = @(Get-Process -Name 'PathOfExile*' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path } | ForEach-Object { Split-Path $_.Path })
    $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if ($steam) {
        $libraries = @($steam)
        $list = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $list) {
            $libraries += [regex]::Matches([IO.File]::ReadAllText($list), '"path"\s+"([^"]+)"') |
                ForEach-Object { $_.Groups[1].Value.Replace('\\', '\') }
        }
        $folders += $libraries | ForEach-Object { "$_\steamapps\common\Path of Exile 2" }
    }
    $folders += "${env:ProgramFiles(x86)}\Grinding Gear Games\Path of Exile 2"
    $folders += "$env:ProgramFiles\Epic Games\PathOfExile2"
    $logs = $folders | ForEach-Object { "$_\logs\Client.txt"; "$_\logs\LatestClient.txt" } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
    $logs | Select-Object -First 1
}

try {
    if (-not $File) { $File = Find-Log }
    if (-not $File -or -not (Test-Path -LiteralPath $File -PathType Leaf)) {
        Write-Output "The game's log wasn't found. Start Path of Exile 2, then run this again."
        exit 3
    }

    $folder = Join-Path (Split-Path $PSScriptRoot) 'logs'
    $null = New-Item -ItemType Directory -Force $folder
    $copy = Join-Path $folder 'campaign.txt'

    $day = '^(\d{4}/\d\d/\d\d) \d\d:\d\d:\d\d \d+ [0-9a-f]+ \[(?:INFO|DEBUG) Client \d+\] '
    $line = [regex]($day + '(?:(Generating level \d+ area ".+|\[SCENE\] Set Source .+)|(: .+)|([^:#$&%@<\[\s][^:]{0,50}: .+))$')
    $players = [regex]'has (?:joined|left) the area\.|AFK mode|DND mode|^: @'

    # The game may be writing to the log, so open it without locking it.
    $stream = New-Object IO.FileStream($File, 'Open', 'Read', 'ReadWrite, Delete')
    $reader = New-Object IO.StreamReader($stream, [Text.Encoding]::UTF8)
    $writer = New-Object IO.StreamWriter($copy, $false, (New-Object Text.UTF8Encoding($false)))
    $kept = 0
    try {
        while ($null -ne ($text = $reader.ReadLine())) {
            $found = $line.Match($text)
            if (-not $found.Success -or [string]::CompareOrdinal($found.Groups[1].Value, $Since) -lt 0) { continue }
            if ($found.Groups[3].Success -and $players.IsMatch($found.Groups[3].Value)) { continue }
            $writer.WriteLine($text)
            $kept++
        }
    } finally {
        $writer.Dispose()
        $reader.Dispose()
    }
    Write-Output "Copied $kept lines from $File"
    Write-Output "to $copy"
    exit 0
} catch {
    Write-Output "That didn't work: $($_.Exception.Message)"
    exit 5
}
