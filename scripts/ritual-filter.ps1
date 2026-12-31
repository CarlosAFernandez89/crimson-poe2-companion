# Turns on your item filter in the Ritual window of Path of Exile 2.
#
# It changes one setting in the game's own settings file, and nothing else:
#     apply_item_filter_to_ritual=true
#
# Run it by double-clicking ritual-filter.cmd, or from Crimson PoE2 Companion.

param(
    [string]$File = '',     # the settings file, if it isn't in the usual place
    [switch]$Accepted       # the warning was already shown and accepted
)

$ErrorActionPreference = 'Stop'

function Finish([int]$code, [string]$text) {
    Write-Output $text
    exit $code
}

if (-not $Accepted) {
    Write-Host ''
    Write-Host 'WARNING: this could break Grinding Gear Games'' rules' -ForegroundColor Yellow
    Write-Host ''
    Write-Host 'Their rules for tools forbid programs that interact with the game''s files, and say'
    Write-Host 'an account can be closed for it. They don''t say whether this settings file counts.'
    Write-Host 'This program would change that file for you. You can change it by hand instead.'
    Write-Host ''
    if ((Read-Host 'Type YES to accept the risk and go on') -ne 'YES') {
        Finish 6 'Nothing was changed.'
    }
}

try {
    if (-not $File) {
        $documents = [Environment]::GetFolderPath('MyDocuments')
        $File = Join-Path $documents 'My Games\Path of Exile 2\poe2_production_Config.ini'
    }
    if (-not (Test-Path -LiteralPath $File -PathType Leaf)) {
        Finish 3 "The game's settings file isn't there: $File"
    }
    if (Get-Process -Name 'PathOfExile*' -ErrorAction SilentlyContinue) {
        Finish 2 'Path of Exile is running. Close it first, because it can undo the change when it closes.'
    }

    # Read the exact bytes, so that everything else in the file stays the same.
    $bytes = [IO.File]::ReadAllBytes($File)
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) {
        $encoding = [Text.Encoding]::Unicode
    } else {
        $encoding = [Text.Encoding]::GetEncoding(28591)   # one character for each byte
    }
    $text = $encoding.GetString($bytes)

    $line = [regex]'(?im)^([ \t]*apply_item_filter_to_ritual[ \t]*=[ \t]*)([^\r\n]*?)([ \t]*)(?=\r|\n|\z)'
    $found = $line.Matches($text)
    if ($found.Count -eq 0) {
        Finish 4 'The setting isn''t in the file, so nothing was changed. Start the game once, close it, then try again.'
    }
    if (@($found | Where-Object { $_.Groups[2].Value -ne 'true' }).Count -eq 0) {
        Finish 1 'It''s already on. Nothing was changed.'
    }

    Copy-Item -LiteralPath $File -Destination "$File.crimson-backup" -Force
    [IO.File]::WriteAllBytes($File, $encoding.GetBytes($line.Replace($text, '${1}true${3}')))

    $check = $line.Matches($encoding.GetString([IO.File]::ReadAllBytes($File)))
    if (@($check | Where-Object { $_.Groups[2].Value -ne 'true' }).Count -ne 0) {
        Finish 5 'The change didn''t stay in the file. Try changing it by hand.'
    }
    Finish 0 'Done. Your item filter now works in the Ritual window. Start the game to see it.'
} catch {
    Finish 5 "It didn't work: $($_.Exception.Message)"
}
