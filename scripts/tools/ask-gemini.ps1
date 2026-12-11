param(
    [Parameter(Position = 0)]
    [string]$Prompt,

    # Text files appended to the prompt in order (UTF-8); their content never has to pass through Claude.
    [string[]]$PromptFile = @(),

    # Optional: write the answer here (UTF-8) instead of only printing it.
    [string]$OutFile,

    [switch]$NoShared,

    # Enable Google Search grounding (web research); sources are appended to the answer.
    [switch]$Search,

    [string]$Model = "gemini-4-hydrogen"   # highest model that answers on this key (2026-12-11)
)

$ApiKey = $env:GEMINI_API_KEY
if (-not $ApiKey) { $ApiKey = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User') }
if (-not $ApiKey) {
    Write-Error "Chybi promenna prostredi GEMINI_API_KEY. Nastav ji pres: setx GEMINI_API_KEY `"TVUJ_KLIC`""
    exit 1
}

# Shared memory for Claude/Codex/Gemini is always sent first (prevents divergent context).
$Shared = Join-Path $PSScriptRoot "..\..\docs\agents\SHARED_STATE.md"
$Text = ""
if (-not $NoShared -and (Test-Path $Shared)) {
    $Text = "===== SDÍLENÁ PAMĚŤ (docs/agents/SHARED_STATE.md) – respektuj role, hranice a deník rozhodnutí; na konci odpovědi přidej sekci ZÁPIS_DO_SDÍLENÉ_PAMĚTI (max 3 řádky) =====`n" + [IO.File]::ReadAllText((Resolve-Path $Shared), [Text.Encoding]::UTF8) + "`n`n===== ZADÁNÍ =====`n"
}
if ($Prompt) { $Text += $Prompt }
foreach ($f in $PromptFile) {
    $name = Split-Path $f -Leaf
    if ($name -match '^\.env' -or $name -match 'settings\.local\.json$' -or $name -match '\.(sqlite|db|pem|key)$') {
        Write-Error "Odmitnuto (mozne tajemstvi / binarka): $f"
        exit 1
    }
    $Text += "`n`n===== FILE: $f =====`n" + [IO.File]::ReadAllText((Resolve-Path $f), [Text.Encoding]::UTF8)
}
if (-not $Text.Trim()) { Write-Error "Prazdny prompt"; exit 1 }

$Uri = "https://generativelanguage.googleapis.com/v1beta/models/${Model}:generateContent"
$Req = @{ contents = @(@{ parts = @(@{ text = $Text }) }) }
if ($Search) { $Req.tools = @(@{ google_search = @{} }) }
$Body = $Req | ConvertTo-Json -Depth 10
$Bytes = [Text.Encoding]::UTF8.GetBytes($Body)

try {
    # Key in a header, not the URL, so it never lands in proxy/URL logs. Retry overload (503) / rate (429).
    $Response = $null
    foreach ($wait in 0, 20, 60, 120) {
        if ($wait) { Start-Sleep -Seconds $wait }
        try {
            $Response = Invoke-RestMethod -Uri $Uri -Method Post -ContentType "application/json; charset=utf-8" `
                -Headers @{ "x-goog-api-key" = $ApiKey } -Body $Bytes -TimeoutSec 900
            break
        } catch {
            $code = $_.Exception.Response.StatusCode.value__
            if ($code -ne 503 -and $code -ne 429) { throw }
            if ($wait -eq 120) { throw }
        }
    }
    $Answer = ($Response.candidates[0].content.parts | ForEach-Object { $_.text }) -join ""
    $gm = $Response.candidates[0].groundingMetadata
    if ($gm -and $gm.groundingChunks) {
        $Answer += "`n`n## Zdroje (Google Search grounding)`n"
        $i = 0
        foreach ($c in $gm.groundingChunks) { $i++; if ($c.web) { $Answer += "$i. $($c.web.title) - $($c.web.uri)`n" } }
        if ($gm.webSearchQueries) { $Answer += "`nDotazy: " + ($gm.webSearchQueries -join " | ") + "`n" }
    }
    if ($OutFile) { [IO.File]::WriteAllText($OutFile, $Answer, (New-Object Text.UTF8Encoding $false)) }
    Write-Output $Answer
    exit 0
}
catch {
    Write-Error "Volani Gemini API selhalo: $($_.Exception.Message)"
    if ($_.ErrorDetails.Message) { Write-Output $_.ErrorDetails.Message }
    exit 1
}
