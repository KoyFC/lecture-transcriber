<#
Checks Lecture Transcriber on Windows (CPU) and writes everything to windows-check.log.

Run it from the root of the repository, in PowerShell, with uv and git installed:

    powershell -ExecutionPolicy Bypass -File tools\windows_check.ps1 -Seconds 90

The microphone test records for -Seconds (keep it at 120 or less) while something with speech
plays near the microphone. Pass -SoakAudio and -Silent to also start the long synthetic run,
which keeps going in the background (see tools/soak.py):

    ... -SoakAudio C:\soak\soak.wav -Silent "2440.1-2740.1,5517.9-5817.9,7663.1-8563.1"
#>
param(
    [int]$Seconds = 90,
    [string]$Model = "small",
    [string]$Language = "es",
    [string]$SoakAudio = "",
    [string]$Silent = "",
    [double]$SoakSpeed = 2
)

$ErrorActionPreference = "Continue"
$scriptStart = Get-Date
$log = Join-Path (Get-Location) "windows-check.log"
Start-Transcript -Path $log -Force | Out-Null

function Step($title) { Write-Host "`n=== $title ===" }
# Commands go through cmd so that their error output ends up in the log, and through
# python -m because Windows App Control blocks the unsigned launchers (pytest.exe and the like)
# that uv puts in .venv\Scripts.
function Run([string]$command) {
    cmd /c "$command 2>&1" | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED (exit code $LASTEXITCODE): $command" }
    return $LASTEXITCODE
}
function Core([string]$arguments) { return Run "uv run python -m lecture_transcriber_core.cli $arguments" }

Step "Machine"
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | Format-List
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | Format-List
git log --oneline -1 | Out-Host

Step "Windows security (Smart App Control: 0 off, 1 on, 2 evaluation)"
Get-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy -ErrorAction SilentlyContinue |
    Select-Object VerifiedAndReputablePolicyState | Format-List

Step "Install and tests"
Run "uv sync --locked" | Out-Null
Run "uv run python -m pytest -q --tb=short -rf" | Out-Null

Step "Engine and models (CPU)"
Core "engines install --variant cpu" | Out-Null
Core "models download $Model" | Out-Null
Core "models download silero-v5.1.2" | Out-Null

Step "Microphone test ($Seconds s)"
Write-Host "Recording now: play speech near the microphone."
$started = Get-Date
$recorded = Core "record --title WindowsCheck --model $Model --device cpu --language $Language --seconds $Seconds"
Write-Host ("Record plus final pass took {0:N0} s" -f ((Get-Date) - $started).TotalSeconds)
if ($recorded -eq 0) {
    $recordings = uv run python -c "from lecture_transcriber_core.paths import recordings_dir; print(recordings_dir())"
    $folder = Get-ChildItem $recordings | Sort-Object Name | Select-Object -Last 1
    Write-Host "Recording folder: $($folder.FullName)"
    Get-ChildItem $folder.FullName | Select-Object Name, Length | Format-Table
    Get-Content (Join-Path $folder.FullName "recording.json")
    Core "export $($folder.Name) --format txt" | Out-Null
}

if ($SoakAudio) {
    Step "Starting the synthetic long run in the background"
    $out = Join-Path (Get-Location) "soak-out"
    $soakArgs = @("run", "python", "tools/soak.py", $SoakAudio, "--out", $out, "--model", $Model,
        "--language", "en", "--device", "cpu", "--speed", $SoakSpeed,
        "--kill-engine-at", "30,75", "--hang-engine-at", "50")
    if ($Silent) { $soakArgs += @("--silent", $Silent) }
    Start-Process uv -ArgumentList $soakArgs -RedirectStandardOutput "soak.log" `
        -RedirectStandardError "soak-error.log" -WindowStyle Minimized
    Write-Host "Started. Results: soak.log and soak-out\memory.csv"
}

Step "Files blocked by Windows App Control during this run"
Get-WinEvent -LogName "Microsoft-Windows-CodeIntegrity/Operational" -MaxEvents 200 -ErrorAction SilentlyContinue |
    Where-Object { $_.Id -in 3033, 3034, 3077 -and $_.TimeCreated -gt $scriptStart } |
    ForEach-Object { "$($_.TimeCreated) [$($_.Id)] $($_.Message -replace '\s+', ' ')" } | Out-Host

Stop-Transcript | Out-Null
Write-Host "`nDone. Send windows-check.log (and soak.log when the long run ends)."
