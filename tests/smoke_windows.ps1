# Skúška zostaveného ZIPu na Windowse tak, ako ho dostane používateľ:
# ZIP so značkou "stiahnuté z internetu" (Zone.Identifier) -> rozbalenie (Prieskumník značku dedí na
# všetky súbory) -> spustenie .exe -> okno musí naozaj naštartovať a rozhranie načítať dáta z Pythonu.
# Druhý beh overí záložný režim v prehliadači (--browser). Pri chybe skript skončí s kódom 1.
# Použitie (PowerShell 7): pwsh -File tests/smoke_windows.ps1 dist\SubtitleTranscriber-windows.zip
param([Parameter(Mandatory = $true)][string]$Zip)
$ErrorActionPreference = "Stop"

$work = Join-Path $env:RUNNER_TEMP "smoke"
if (-not $env:RUNNER_TEMP) { $work = Join-Path $env:TEMP "subtitler-smoke" }
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $work | Out-Null
$zone = "[ZoneTransfer]`r`nZoneId=3`r`nHostUrl=https://github.com/`r`n"

$zipCopy = Join-Path $work "SubtitleTranscriber-windows.zip"
Copy-Item $Zip $zipCopy
Set-Content -LiteralPath $zipCopy -Stream Zone.Identifier -Value $zone
Expand-Archive $zipCopy -DestinationPath (Join-Path $work "app")
# Expand-Archive značku nededí, Prieskumník áno: doplníme ju na každý rozbalený súbor
$files = Get-ChildItem (Join-Path $work "app") -Recurse -File
foreach ($f in $files) { Set-Content -LiteralPath $f.FullName -Stream Zone.Identifier -Value $zone }
Write-Host "Rozbalené $($files.Count) súborov, všetky označené ako stiahnuté z internetu."

$exe = Join-Path $work "app\SubtitleTranscriber\SubtitleTranscriber.exe"
$env:SUBTITLER_HOME = Join-Path $work "home"   # nastavenia mimo profilu runnera

function Invoke-Smoke([string]$name, [string[]]$extra) {
    $out = Join-Path $work "$name.json"
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = (@("--smoketest", "`"$out`"") + $extra) -join " "
    $psi.UseShellExecute = $false   # priamo, bez dialógu Prieskumníka "Otvoriť súbor – upozornenie"
    $p = [System.Diagnostics.Process]::Start($psi)
    if (-not $p.WaitForExit(240000)) {
        $p.Kill()
        Write-Host "::error::Skúška '$name': aplikácia neskončila do 4 minút (zamrznutá?)"
        return $false
    }
    if (-not (Test-Path $out)) {
        Write-Host "::error::Skúška '$name': aplikácia spadla bez výsledku (kód $($p.ExitCode))"
        return $false
    }
    $r = Get-Content $out -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host "--- $name (kód $($p.ExitCode)) ---"
    Get-Content $out -Raw -Encoding UTF8 | Write-Host
    if ($p.ExitCode -ne 0 -or -not $r.ok) {
        Write-Host "::error::Skúška '$name' zlyhala: $($r.error)"
        return $false
    }
    return $true
}

$okWindow = Invoke-Smoke "okno" @()
# Ako v C:\Program Files bez práv správcu: značky sa nedajú odstrániť, okno musí naštartovať aj tak (exe.config)
# prvý beh značky odstránil -> znova ich nastaviť, aby skúška naozaj bežala so zablokovanými DLL
foreach ($f in $files) { Set-Content -LiteralPath $f.FullName -Stream Zone.Identifier -Value $zone }
$env:SUBTITLER_NO_UNBLOCK = "1"
$okLocked = Invoke-Smoke "okno-bez-odblokovania" @()
# Kontrola príčiny (len do logu): bez exe.config by malo okno v tomto stave zlyhať
$cfg = "$exe.config"
Move-Item $cfg "$cfg.bak"
$withoutCfg = Invoke-Smoke "okno-bez-odblokovania-bez-configu" @()
Move-Item "$cfg.bak" $cfg
Write-Host "Bez exe.config okno naštartovalo: $withoutCfg (očakávané False)"
Remove-Item Env:SUBTITLER_NO_UNBLOCK
$okBrowser = Invoke-Smoke "prehliadac" @("--browser")
if (-not ($okWindow -and $okLocked -and $okBrowser)) { exit 1 }
Write-Host "Skúška prešla: okno aj záložný režim v prehliadači naštartovali."
