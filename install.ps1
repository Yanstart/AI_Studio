# install.ps1 - branche le depot AI_Studio sur Claude Code (portee user) par liens symboliques.
# Prerequis : Windows en mode developpeur (liens symboliques sans admin), Python 3.12+, git,
#             Antigravity CLI (~/.gemini/bin/agy.exe) connecte, pip install google-genai keyring jsonschema
# Idempotent : relancable sans risque ; un dossier reel existant est sauvegarde avant d'etre remplace.
$ErrorActionPreference = 'Stop'
$Repo   = $PSScriptRoot
$Claude = Join-Path $HOME '.claude'
$Backup = Join-Path $Claude ("backups\ai_studio-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))

function Set-Link($Path, $Target) {
    $item = Get-Item $Path -ErrorAction SilentlyContinue
    if ($item -and $item.LinkType -eq 'SymbolicLink' -and $item.Target -eq $Target) { "ok      $Path"; return }
    if ($item) {
        New-Item -ItemType Directory -Force $Backup | Out-Null
        Move-Item $Path (Join-Path $Backup ($item.Name + '.bak'))
        "sauve   $Path -> $Backup"
    }
    New-Item -ItemType Directory -Force (Split-Path $Path) | Out-Null
    New-Item -ItemType SymbolicLink -Path $Path -Target $Target | Out-Null
    "lien    $Path -> $Target"
}

Set-Link (Join-Path $Claude 'gemini-orch')                    (Join-Path $Repo 'orchestrator')
Set-Link (Join-Path $Claude 'skills\gemini-executant')        (Join-Path $Repo 'skills\gemini-executant')
Set-Link (Join-Path $Claude 'agents\gemini-verificateur.md')  (Join-Path $Repo 'agents\gemini-verificateur.md')

# Hooks dans ~/.claude/settings.json (ajoutes seulement s'ils manquent)
$settingsPath = Join-Path $Claude 'settings.json'
$s = if (Test-Path $settingsPath) { Get-Content $settingsPath -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
$hooksDir = (Join-Path $Claude 'gemini-orch\hooks') -replace '\\', '/'
$guard = @{ type = 'command'; command = "python $hooksDir/guard.py"; timeout = 10 }
$stop  = @{ type = 'command'; command = "python $hooksDir/stop_gate.py"; timeout = 10 }
$json = $s | ConvertTo-Json -Depth 20
if ($json -notmatch 'guard\.py' -or $json -notmatch 'stop_gate\.py') {
    if (-not $s.PSObject.Properties['hooks']) { $s | Add-Member hooks ([pscustomobject]@{}) }
    if ($json -notmatch 'guard\.py') {
        $pre = @($s.hooks.PreToolUse) | Where-Object { $_ }
        $pre += [pscustomobject]@{ matcher = 'Bash|PowerShell|Edit|Write|NotebookEdit'; hooks = @($guard) }
        $s.hooks | Add-Member PreToolUse $pre -Force
    }
    if ($json -notmatch 'stop_gate\.py') {
        $st = @($s.hooks.Stop) | Where-Object { $_ }
        $st += [pscustomobject]@{ hooks = @($stop) }
        $s.hooks | Add-Member Stop $st -Force
    }
    Copy-Item $settingsPath "$settingsPath.bak" -ErrorAction SilentlyContinue
    $s | ConvertTo-Json -Depth 20 | Set-Content $settingsPath -Encoding utf8
    "hooks   ajoutes a $settingsPath (copie : settings.json.bak)"
} else { "ok      hooks deja presents" }

# Verifications
python (Join-Path $Repo 'tests\test_guard.py') | Select-Object -Last 1
if (-not (Test-Path (Join-Path $HOME '.gemini\bin\agy.exe'))) { "ATTENTION : Antigravity CLI absent (~/.gemini/bin/agy.exe)" }
python -c "import keyring,sys; sys.exit(0 if keyring.get_password('gemini-api','default') else 1)" 2>$null
if ($LASTEXITCODE -ne 0) { "INFO : pas de cle API dans le coffre (voie API indisponible, voie agy OK)" }
"Redemarrer Claude Code pour charger l'agent gemini-verificateur."
