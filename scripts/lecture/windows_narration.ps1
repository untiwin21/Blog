param([switch]$Probe, [string]$Locale = "ko-KR", [string]$Source, [string]$Destination)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $chosen = $voice.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq $Locale } | Select-Object -First 1
    if (-not $chosen) { exit 1 }
    if ($Probe) { exit 0 }
    $voice.SelectVoice($chosen.VoiceInfo.Name)
    $voice.SetOutputToWaveFile($Destination)
    $voice.Speak([IO.File]::ReadAllText($Source, [Text.Encoding]::UTF8))
} finally {
    $voice.Dispose()
}
