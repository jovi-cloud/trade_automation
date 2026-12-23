# M12.4-D: Controlled Live Reconnect Drill — Operator Runbook

**Status:** PLAN ONLY — **do not execute without explicit operator approval.**  
**Date:** 16 December 2026  
**Authority:** M12.4-C READY + this runbook.  
**Scope:** ONE short live NIFTY options market-data reconnect drill. No orders. No PAPER. No production DB.

Phases (keep distinct):

1. **Preflight verification** — prove scheduled-task cleanup can execute (no live smoke, no Kite WS block).
2. **Live reconnect drill** — 90s smoke + scoped `ws.kite.trade` interrupt.
3. **Post-drill cleanup and evidence scoring**.

If preflight is **NOT VERIFIED**, the live drill is **prohibited**.

---

## Exact live smoke command

From repo root, project venv (use only after preflight VERIFIED + explicit approval):

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 90
```

- Duration: **90s** (max allowed 120). Interrupt window **t≈25–35s**, primary block **10s**, then restore.
- Do **not** add `--continuous`, `--paper-journal`, or any order-related flags.

Evidence lands under: `.kite/options_smoke/run_*_options_smoke/smoke_report.json`

---

## Naming prefixes (do not mix)

| Prefix / name | Purpose |
|---------------|---------|
| `M124D-Preflight-TestRule*` | Harmless **test-only** firewall rules (preflight) |
| `M124D-Preflight-Unblock-Test` | **Test-only** scheduled task (preflight) |
| `M124D-KiteWS-Block*` | **Live drill only** outbound blocks for `ws.kite.trade` |
| `M124D-KiteWS-Unblock-Failsafe` | **Live drill only** failsafe task |

Preflight must **never** create, modify, or delete `M124D-KiteWS-Block*` rules or the live failsafe task name.

### Normal setup vs explicit emergency recovery

| Mode | When | Allowed actions |
|------|------|-----------------|
| **Normal setup** | Phase 0, Step A, Step B success path | Enumerate and **refuse** if unexpected live artifacts exist. Never silently remove/overwrite live rules or the live failsafe task. |
| **Explicit emergency recovery** | Preflight emergency cleanup (test only) or **Failsafe B** (live only) | Operator deliberately runs the named recovery block. Enumerate → remove **only** the exact intended prefix/name → re-enumerate → require zero remaining before `VERIFIED`. |

A previous failed drill or unresolved `M124D-KiteWS-Block*` must **not** be cleared as a side effect of Step A DNS prepare.

---

## Pre-resolved issues

### 1. Smoke-versus-feed reconnect attempt counters

| Counter | Source | Meaning |
|---------|--------|---------|
| `counters.reconnect_attempts` (smoke) | Max of SDK `attempt` / feed `reconnect_attempts` from lifecycle events | Drill primary “attempts observed” |
| `final_reliability.reconnect_attempts` (feed) | `OptionsLiveFeed._reconnect_attempts` | In-bound attempts accepted by feed budget (default max **5**) |

**Consistency rule for scoring**

- **Normal recovery (this drill target):** smoke and feed counts should match the highest successful `RECONNECTING` attempt (typically `1`). Treat as consistent if both `≥1` and equal in the event timeline.
- **Known divergence (exhaustion only):** if SDK reports attempt `N` where `N > max_reconnect_attempts`, smoke may record `N` while feed stays at the last in-bound value and sets `reconnect_exhausted=true`. That is **not** double-counting; document both values. This drill must **abort/fail** if exhaustion occurs before recovery — do not chase consistency via code mid-drill.

**Authoritative sequence for PASS:** `lifecycle_events` order  
`DATA_HEALTHY` → `DISCONNECTED` → `RECONNECTING` (attempt≥1) → `CONNECTED_SUBS_RESTORED` → post-reconnect CE/PE → `DATA_HEALTHY`.

---

## Phase 0 — Failsafe execution preflight (BEFORE any live smoke)

**Goal:** Prove that a Highest-privilege scheduled task can **actually execute** a firewall-rule cleanup action — not merely register as `Ready`.

**Constraints**

- Elevated PowerShell (“Run as administrator”).
- No live smoke / no Kite WebSocket interruption.
- No `M124D-KiteWS-Block*` rules.
- No trading credentials; no secrets in output.
- Harmless test rule only (loopback remote address; does not target `ws.kite.trade`).

### Preflight PowerShell (fresh execution + failure-safe cleanup)

```powershell
# === PHASE 0: SAFE FAILSAFE EXECUTION PREFLIGHT ===
# Elevated PowerShell only. Do NOT run during the 90s smoke session.
# Never creates, modifies, or deletes M124D-KiteWS-Block* rules or the live failsafe task.
$ErrorActionPreference = "Stop"

$testRulePrefix = "M124D-Preflight-TestRule"
$testTaskName   = "M124D-Preflight-Unblock-Test"
$testRuleName   = "$testRulePrefix-1"
$liveRulePrefix = "M124D-KiteWS-Block"
$preflightVerified = $false
$cleanupVerified = $false
$kiteCheckVerified = $false

# Fail-closed: ObjectNotFound => empty set; any other error => NOT VERIFIED (never treat as zero).
# Wildcard is prefix + '*' via concatenation (never a backslash-star; never bare '*').
function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — NOT VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — NOT VERIFIED (do not treat as zero rules). Restore connectivity and verify manually before any live drill."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — NOT VERIFIED"
  }
}

function Assert-PreflightArtifactsGone {
  param([string]$RulePrefix, [string]$TaskName)
  # Test prefixes ONLY — never query/remove live Kite rules here
  $rules = Get-FirewallRulesByPrefix -DisplayNamePrefix $RulePrefix
  $taskPresent = Test-ScheduledTaskPresent -TaskName $TaskName
  if ($rules.Count -gt 0 -or $taskPresent) {
    if ($rules.Count -gt 0) {
      $rules | Format-Table DisplayName, Enabled, Direction, Action
    }
    throw "PREFLIGHT CLEANUP NOT VERIFIED: test rule(s) and/or test task still present — manual recovery required before any live drill"
  }
}

function Invoke-PreflightArtifactCleanup {
  param([string]$RulePrefix, [string]$TaskName)
  # Test prefixes ONLY — never touch M124D-KiteWS-Block* or M124D-KiteWS-Unblock-Failsafe
  $rules = Get-FirewallRulesByPrefix -DisplayNamePrefix $RulePrefix
  if ($rules.Count -gt 0) {
    $rules | Remove-NetFirewallRule -ErrorAction Stop
  }
  # Explicit re-enumeration after removal (enumeration failure cannot become a false zero)
  $remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix $RulePrefix
  if ($remaining.Count -gt 0) {
    $remaining | Format-Table DisplayName, Enabled, Direction, Action
    throw "PREFLIGHT CLEANUP NOT VERIFIED: test firewall rule(s) remain after removal"
  }

  if (Test-ScheduledTaskPresent -TaskName $TaskName) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
  }
  Assert-PreflightArtifactsGone -RulePrefix $RulePrefix -TaskName $TaskName
}

try {
  # Explicit Windows identity (not $env:USERNAME alone)
  $currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
  "preflight_user=$currentUser"

  # Clean leftover preflight artifacts (test prefix ONLY) before starting
  Invoke-PreflightArtifactCleanup -RulePrefix $testRulePrefix -TaskName $testTaskName
  $cleanupVerified = $true

  # Guard: live Kite block rules must not exist / must not be touched here
  $kiteLeak = Get-FirewallRulesByPrefix -DisplayNamePrefix $liveRulePrefix
  if ($kiteLeak.Count -gt 0) {
    $kiteLeak | Format-Table DisplayName, Enabled, Direction, Action
    throw "Refuse preflight: unexpected M124D-KiteWS-Block* rules present. Clean those first with live Failsafe B — do not use preflight to remove them. Restore connectivity and verify zero live block rules before continuing."
  }

  # 1) Create a harmless temporary outbound test rule (NOT ws.kite.trade)
  New-NetFirewallRule -DisplayName $testRuleName -Direction Outbound -Action Block `
    -RemoteAddress 127.0.0.1 -Protocol TCP -Profile Any | Out-Null
  $created = Get-NetFirewallRule -DisplayName $testRuleName -ErrorAction Stop
  "preflight_test_rule_created=$($created.DisplayName)"
  $cleanupVerified = $false  # artifacts exist until finally cleans up

  # 2) Register a TEST-ONLY cleanup task that removes only the test prefix (fail-closed enum)
  $cleanupCmd = @"
`$ErrorActionPreference = 'Stop'
function Get-FirewallRulesByPrefix {
  param([string]`$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace(`$DisplayNamePrefix)) {
    throw 'FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — NOT VERIFIED'
  }
  `$displayNameWildcard = `$DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName `$displayNameWildcard -ErrorAction Stop)
  } catch {
    if (`$_.CategoryInfo.Category -eq 'ObjectNotFound') { return @() }
    throw ("FIREWALL ENUMERATION FAILED for '" + `$displayNameWildcard + "': " + `$_.Exception.Message + " — NOT VERIFIED (do not treat as zero rules)")
  }
}
`$rules = Get-FirewallRulesByPrefix -DisplayNamePrefix '$testRulePrefix'
if (`$rules.Count -gt 0) { `$rules | Remove-NetFirewallRule -ErrorAction Stop }
`$remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix '$testRulePrefix'
if (`$remaining.Count -gt 0) { throw 'PREFLIGHT CLEANUP NOT VERIFIED: test rules remain after scheduled cleanup' }
"@
  $encodedCleanup = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($cleanupCmd))
  $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument (
    "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $encodedCleanup"
  )
  # Immediate one-shot: run ~5s from now so we can observe a FRESH LastRunTime
  $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(5)
  $principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Highest
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

  $registeredAt = Get-Date
  "preflight_task_registered_at=$($registeredAt.ToString('o'))"

  Register-ScheduledTask -TaskName $testTaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null

  $task = Get-ScheduledTask -TaskName $testTaskName -ErrorAction Stop
  if ($task.State -notin @("Ready", "Running")) {
    throw "PREFLIGHT NOT VERIFIED: test task state=$($task.State) (registration-only is insufficient)"
  }

  # 3) Wait for the test task to fire, then prove THIS run executed (not a stale prior result)
  Start-Sleep -Seconds 12
  $info = Get-ScheduledTaskInfo -TaskName $testTaskName
  "preflight_last_task_result=$($info.LastTaskResult) last_run=$($info.LastRunTime)"

  if ($null -eq $info.LastRunTime) {
    throw "PREFLIGHT NOT VERIFIED: test task never ran (Ready is not execution proof)"
  }
  # Fresh-execution check: reject stale LastRunTime from a previous registration
  if ($info.LastRunTime -le $registeredAt) {
    throw "PREFLIGHT NOT VERIFIED: LastRunTime=$($info.LastRunTime.ToString('o')) is not after registration time $($registeredAt.ToString('o')) (stale result rejected)"
  }
  if ($info.LastTaskResult -ne 0) {
    throw "PREFLIGHT NOT VERIFIED: LastTaskResult=$($info.LastTaskResult) (expected 0)"
  }

  $stillThere = Get-FirewallRulesByPrefix -DisplayNamePrefix $testRulePrefix
  if ($stillThere.Count -gt 0) {
    $stillThere | Format-Table DisplayName, Enabled, Direction, Action
    throw "PREFLIGHT NOT VERIFIED: test firewall rule(s) still present after task run"
  }
  "preflight_test_rules_remaining=0"

  # Final guard before marking verified: still no live Kite block rules
  $kiteLeak2 = Get-FirewallRulesByPrefix -DisplayNamePrefix $liveRulePrefix
  if ($kiteLeak2.Count -gt 0) {
    $kiteLeak2 | Format-Table DisplayName, Enabled, Direction, Action
    throw "PREFLIGHT NOT VERIFIED: M124D-KiteWS-Block* appeared unexpectedly — use live Failsafe B; restore connectivity and verify zero live block rules before continuing"
  }

  $preflightVerified = $true
  "preflight_status=VERIFIED"
}
catch {
  "preflight_status=NOT_VERIFIED"
  "preflight_error=$($_.Exception.Message)"
  throw
}
finally {
  # Always attempt to remove test rule + test task, even on failure/abort
  try {
    Invoke-PreflightArtifactCleanup -RulePrefix $testRulePrefix -TaskName $testTaskName
    $cleanupVerified = $true
    "preflight_cleanup_status=VERIFIED"
  }
  catch {
    $cleanupVerified = $false
    "preflight_cleanup_status=NOT_VERIFIED"
    "preflight_cleanup_error=$($_.Exception.Message)"
    Write-Host "STOP: preflight cleanup could not be verified. Run emergency cleanup below and confirm zero test artifacts before any live drill."
  }

  # Never leave live Kite block rules to preflight — only report if present (fail-closed enum)
  try {
    $kiteFinal = Get-FirewallRulesByPrefix -DisplayNamePrefix $liveRulePrefix
    if ($kiteFinal.Count -gt 0) {
      $kiteCheckVerified = $false
      $preflightVerified = $false
      "preflight_kite_block_rules_unexpected=$($kiteFinal.Count)"
      $kiteFinal | Format-Table DisplayName, Enabled, Direction, Action
      Write-Host "STOP: M124D-KiteWS-Block* present — use live Failsafe B (not preflight). Restore connectivity and verify zero live block rules before any live drill."
    }
    else {
      $kiteCheckVerified = $true
      "preflight_kite_block_rules_unexpected=0"
    }
  }
  catch {
    $kiteCheckVerified = $false
    $preflightVerified = $false
    "preflight_kite_check_status=NOT_VERIFIED"
    "preflight_kite_check_error=$($_.Exception.Message)"
    Write-Host "STOP: could not verify absence of M124D-KiteWS-Block* (enumeration failed). Do not treat as zero rules. Restore connectivity and verify manually before any live drill."
  }
}

if (-not $cleanupVerified) {
  throw "PREFLIGHT CLEANUP NOT VERIFIED — live drill prohibited until manual recovery confirms zero test artifacts"
}
if (-not $kiteCheckVerified) {
  throw "PREFLIGHT NOT VERIFIED — live Kite block rule absence could not be confirmed; live drill prohibited"
}
if (-not $preflightVerified) {
  throw "PREFLIGHT NOT VERIFIED — live drill prohibited"
}
```

### Preflight outcomes

| Result | Meaning | Live drill |
|--------|---------|------------|
| `preflight_status=VERIFIED` and `preflight_cleanup_status=VERIFIED` | Fresh task run (`LastRunTime` after registration), `LastTaskResult=0`, test rule absent, artifacts cleaned | Allowed only with separate explicit operator approval |
| Any `PREFLIGHT NOT VERIFIED` / stale `LastRunTime` / non-zero result | Registration or `Ready` / stale success alone is insufficient | **Live drill prohibited** until resolved |
| `preflight_cleanup_status=NOT_VERIFIED` | Test rule/task may remain | **Stop**; run emergency cleanup; **no live drill** until cleanup verified |

### Preflight emergency cleanup (test artifacts only)

**Explicit emergency recovery** — run elevated only if Phase 0 `finally` reports cleanup NOT VERIFIED, or after a manual abort of preflight.  
This is **not** part of normal setup. It must **never** touch `M124D-KiteWS-Block*` or `M124D-KiteWS-Unblock-Failsafe`.

```powershell
# === PREFLIGHT EMERGENCY CLEANUP (test artifacts ONLY) ===
# Explicit operator recovery. Not normal Phase 0 / Step A / Step B setup.
# Exact prefixes only — never live Kite rules or the live failsafe task.
$ErrorActionPreference = "Stop"
$testRulePrefix = "M124D-Preflight-TestRule"
$testTaskName   = "M124D-Preflight-Unblock-Test"
$liveRulePrefix = "M124D-KiteWS-Block"
$liveTaskName   = "M124D-KiteWS-Unblock-Failsafe"
$cleanupVerified = $false

function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — NOT VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — NOT VERIFIED (do not treat as zero rules)."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — NOT VERIFIED"
  }
}

try {
  $rules = Get-FirewallRulesByPrefix -DisplayNamePrefix $testRulePrefix
  if ($rules.Count -gt 0) {
    $rules | Format-Table DisplayName, Enabled, Direction, Action
    $rules | Remove-NetFirewallRule -ErrorAction Stop
  }
  $remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix $testRulePrefix
  if ($remaining.Count -gt 0) {
    $remaining | Format-Table DisplayName, Enabled, Direction, Action
    throw "PREFLIGHT EMERGENCY CLEANUP NOT VERIFIED: test firewall rule(s) remain after removal"
  }

  if (Test-ScheduledTaskPresent -TaskName $testTaskName) {
    Unregister-ScheduledTask -TaskName $testTaskName -Confirm:$false -ErrorAction Stop
  }
  if (Test-ScheduledTaskPresent -TaskName $testTaskName) {
    throw "PREFLIGHT EMERGENCY CLEANUP NOT VERIFIED: test task still present after unregister"
  }

  # Scope guard: this block must not remove live artifacts; only report if live state is dirty
  $liveRules = Get-FirewallRulesByPrefix -DisplayNamePrefix $liveRulePrefix
  $liveTaskPresent = Test-ScheduledTaskPresent -TaskName $liveTaskName
  if ($liveRules.Count -gt 0 -or $liveTaskPresent) {
    if ($liveRules.Count -gt 0) {
      $liveRules | Format-Table DisplayName, Enabled, Direction, Action
    }
    Write-Host "NOTE: live Kite artifacts are still present. Preflight emergency cleanup does not remove them — run Failsafe B separately."
  }

  $cleanupVerified = $true
  "preflight_emergency_cleanup_status=VERIFIED"
  "preflight_emergency_test_rules_remaining=0"
  "preflight_emergency_test_task=absent"
}
catch {
  "preflight_emergency_cleanup_status=NOT_VERIFIED"
  "preflight_emergency_cleanup_error=$($_.Exception.Message)"
  Write-Host "STOP: preflight emergency cleanup NOT VERIFIED. Re-run this block elevated, or remove M124D-Preflight-TestRule* / M124D-Preflight-Unblock-Test manually, then re-enumerate until zero. Do not start the live drill."
  throw
}

if (-not $cleanupVerified) {
  throw "PREFLIGHT EMERGENCY CLEANUP NOT VERIFIED — live drill prohibited"
}
```

Require `preflight_emergency_cleanup_status=VERIFIED` (zero test rules, no test task) before any live drill. If verification fails → **stop**; do not start smoke or Step B.

**How this proves scheduled-task execution:** the test task uses the same principal pattern (`WindowsIdentity` + `RunLevel Highest`), records `$registeredAt` at registration, then must show `LastRunTime > $registeredAt` (rejects stale prior runs), `LastTaskResult -eq 0`, and absence of the test firewall rule. `try/finally` always attempts test-artifact cleanup and independently verifies zero remaining test rules/tasks; preflight never creates or modifies `M124D-KiteWS-Block*`. Phase 0 execution proof is **not** proof that a live `ws.kite.trade` failsafe has been demonstrated — that requires an approved live drill.

---

## Phase 1 — Live reconnect drill (only if preflight VERIFIED + approved)

Target host: **`ws.kite.trade`** (`KiteTicker.ROOT_URI = wss://ws.kite.trade`).

**Preferred method:** temporary Windows Firewall **outbound** block for resolved IPs of that host only, with:

1. Step A clean-slate check first (refuse unresolved live artifacts; no silent removal).
2. Live failsafe scheduled task registered **immediately before** any `M124D-KiteWS-Block*` rule (not during preflight; not minutes before smoke; no `-Force` overwrite).
3. Primary **10-second** automatic unblock in the same elevated script.
4. **Failsafe B** only as explicit emergency recovery if anything fails.
5. Explicit failsafe unregister + fail-closed zero-rule verification after success.

Run elevated PowerShell in a **second** terminal (not the smoke process).

### Step A — DNS prepare + clean-slate check (before/while smoke starts)

**Intended role (normal setup only):** resolve `ws.kite.trade` into `$ips` and **confirm** that no live drill artifacts remain from a prior attempt.  
**Not** emergency recovery: Step A must **never** remove or overwrite live rules or the live failsafe task. If anything live is present → `NOT VERIFIED` and stop; run **Failsafe B** explicitly, then re-run Step A.

```powershell
# --- STEP A: DNS PREPARE + CLEAN-SLATE CHECK (no removal / no overwrite) ---
# Normal setup only. Do NOT silently clear leftover live artifacts here —
# that would conceal a previous failed drill or unresolved firewall block.
# Emergency recovery for live artifacts is Failsafe B only.
$ErrorActionPreference = "Stop"
$hosts = @("ws.kite.trade")
$rulePrefix = "M124D-KiteWS-Block"
$taskName = "M124D-KiteWS-Unblock-Failsafe"

function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — step_a_status=NOT_VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — step_a_status=NOT_VERIFIED (do not treat as zero rules). Restore connectivity and run Failsafe B / manual verify before continuing."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — step_a_status=NOT_VERIFIED"
  }
}

# PowerShell 5.1: do not pipe a foreach *statement* (EmptyPipeElement). Resolve, then project/unique.
$resolvedAddresses = foreach ($hostName in $hosts) {
  [System.Net.Dns]::GetHostAddresses($hostName)
}
$ips = @($resolvedAddresses | ForEach-Object { $_.IPAddressToString } | Sort-Object -Unique)
if (-not $ips -or @($ips).Count -eq 0) {
  throw "DNS resolution failed for ws.kite.trade — step_a_status=NOT_VERIFIED"
}
$ips | ForEach-Object { "resolved_ip=$_" }

$existingLiveRules = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
$liveTaskPresent = Test-ScheduledTaskPresent -TaskName $taskName
if ($existingLiveRules.Count -gt 0 -or $liveTaskPresent) {
  if ($existingLiveRules.Count -gt 0) {
    $existingLiveRules | Format-Table DisplayName, Enabled, Direction, Action
  }
  "step_a_status=NOT_VERIFIED"
  "step_a_live_rules=$($existingLiveRules.Count) step_a_failsafe_task_present=$liveTaskPresent"
  throw "Refuse Step A: unresolved live drill artifacts present (M124D-KiteWS-Block* and/or M124D-KiteWS-Unblock-Failsafe). Do not auto-remove or overwrite here. Run Failsafe B (explicit emergency recovery), restore connectivity, verify zero live block rules and no live failsafe task, then re-run Step A."
}

"step_a_status=VERIFIED"
"step_a_live_rules=0"
"step_a_failsafe_task=absent"
"step_a_note=DNS prepared for Step B only; live failsafe not registered yet and not proven until an approved live drill."
```

### Step B — At interrupt time (t≈25–35s): register failsafe → verify registration → pre-block guard → block

**Order is mandatory.** Do not create any `M124D-KiteWS-Block*` rule until:

1. Live failsafe registration succeeds (no `-Force`),
2. B2 verifies Ready/Running + `NextRunTime` in the intended 60s ± tolerance window window,
3. **B2b pre-block timing guard** immediately before B3 re-queries the task and requires **≥30s** remaining until `NextRunTime` (covers the 10s interrupt plus recovery margin).

Refuse (do not overwrite) if the live failsafe task or any `M124D-KiteWS-Block*` rules already exist — recover via **Failsafe B**, then Step A, then retry Step B.  
**Note:** Registration/`Ready`/`NextRunTime` checks assume Phase 0 already proved this machine can **execute** Highest cleanup tasks; they do **not** themselves prove live failsafe execution.

```powershell
# --- B1. GUARD EXISTING LIVE STATE, THEN REGISTER FAILSAFE (elevated) ---
# Assumes Phase 0 already proved Highest cleanup tasks can EXECUTE.
# Registration + NextRunTime checks here do NOT prove execution.
$ErrorActionPreference = "Stop"
$rulePrefix = "M124D-KiteWS-Block"
$taskName = "M124D-KiteWS-Unblock-Failsafe"
$failsafeSeconds = 60
$scheduleToleranceSeconds = 15
$blockSeconds = 10
# Pre-block guard: failsafe must still be far enough in the future for interrupt + margin.
$minFailsafeRemainingSeconds = 30
# Hashtable state works under PS 5.1 interactive paste (avoid fragile $script: scope).
$stepState = @{ FailsafeRegisteredByThisStep = $false }

# Fail-closed: ObjectNotFound => empty set; any other error => abort (never treat as zero rules).
# Wildcard is prefix + '*' via concatenation (never a backslash-star; never bare '*').
function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — NOT VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — NOT VERIFIED (do not treat as zero rules). Abort — do not apply/assume block cleared. Restore connectivity and verify zero live block rules (Failsafe B) before continuing."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — abort before any firewall block. Restore connectivity and verify live failsafe state manually before continuing."
  }
}

$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
"live_failsafe_user=$currentUser"

if (-not $ips -or @($ips).Count -eq 0) {
  throw "Refuse: `$ips is empty — complete Step A DNS prepare first. Abort — do not apply firewall block."
}

# Refuse if live failsafe already exists (do NOT -Force overwrite / replace)
if (Test-ScheduledTaskPresent -TaskName $taskName) {
  throw "Refuse: live failsafe task '$taskName' already exists. Do not overwrite or replace it. Resolve manually (Failsafe B as appropriate), restore connectivity, and verify zero live block rules before continuing."
}

# Refuse if any live block rules already exist (do NOT auto-delete or stack another block)
$existingLiveRules = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
if ($existingLiveRules.Count -gt 0) {
  $existingLiveRules | Format-Table DisplayName, Enabled, Direction, Action
  throw "Refuse: existing M124D-KiteWS-Block* rules found. Do not apply another block or auto-delete them here. Run Failsafe B manually, restore connectivity, and verify zero live block rules before continuing."
}

$cleanupCmd = @"
`$ErrorActionPreference = 'Stop'
function Get-FirewallRulesByPrefix {
  param([string]`$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace(`$DisplayNamePrefix)) {
    throw 'FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — NOT VERIFIED'
  }
  `$displayNameWildcard = `$DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName `$displayNameWildcard -ErrorAction Stop)
  } catch {
    if (`$_.CategoryInfo.Category -eq 'ObjectNotFound') { return @() }
    throw ("FIREWALL ENUMERATION FAILED for '" + `$displayNameWildcard + "': " + `$_.Exception.Message + " — NOT VERIFIED (do not treat as zero rules)")
  }
}
`$rules = Get-FirewallRulesByPrefix -DisplayNamePrefix '$rulePrefix'
if (`$rules.Count -gt 0) { `$rules | Remove-NetFirewallRule -ErrorAction Stop }
`$remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix '$rulePrefix'
if (`$remaining.Count -gt 0) { throw 'LIVE FAILSAFE CLEANUP NOT VERIFIED: M124D-KiteWS-Block* rules remain after removal' }
"@

$encodedCleanup = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($cleanupCmd))
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument (
  "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $encodedCleanup"
)
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds($failsafeSeconds)

$principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

# Record registration timestamp immediately before Register-ScheduledTask (no -Force)
$registeredAt = Get-Date
"live_failsafe_registered_at=$($registeredAt.ToString('o')) expected_failsafe_seconds=$failsafeSeconds"

try {
  Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings | Out-Null
  $stepState.FailsafeRegisteredByThisStep = $true
}
catch {
  throw "LIVE FAILSAFE REGISTRATION FAILED: $($_.Exception.Message) — abort — do not apply firewall block. Restore connectivity and verify zero live block rules before continuing."
}

function Invoke-UnregisterFailsafeRegisteredByThisStep {
  param([string]$Reason)
  if (-not $stepState.FailsafeRegisteredByThisStep) {
    "failsafe_unregister_skipped=true reason=not_registered_by_this_step"
    return
  }
  try {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
    $stepState.FailsafeRegisteredByThisStep = $false
    "failsafe_unregistered=true task=$taskName reason=$Reason"
  }
  catch {
    "failsafe_unregister_FAILED=true task=$taskName reason=$Reason error=$($_.Exception.Message)"
    Write-Host "STOP: could not unregister live failsafe '$taskName' after $Reason. Resolve via Failsafe B if needed. Restore connectivity and verify zero live block rules before continuing."
  }
}

# --- B2. VERIFY TASK + FUTURE TRIGGER BEFORE ANY LIVE FIREWALL RULE ---
# (Registration/Ready/NextRunTime != execution proof; Phase 0 is the execution test.)
# If verification fails, unregister ONLY the task we just registered (no firewall rules exist yet).
try {
  $task = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
  if ($task.State -notin @("Ready", "Running")) {
    throw "Failsafe task not Ready/Running (state=$($task.State)); abort — do not apply firewall block."
  }
  $info = Get-ScheduledTaskInfo -TaskName $taskName -ErrorAction Stop
  "failsafe_registered=true task=$taskName state=$($task.State) next_run=$($info.NextRunTime)"

  if ($null -eq $info.NextRunTime) {
    throw "Failsafe NextRunTime is null; abort — do not apply firewall block."
  }
  $earliest = $registeredAt.AddSeconds($failsafeSeconds - $scheduleToleranceSeconds)
  $latest   = $registeredAt.AddSeconds($failsafeSeconds + $scheduleToleranceSeconds)
  if ($info.NextRunTime -le $registeredAt) {
    throw "Failsafe NextRunTime=$($info.NextRunTime.ToString('o')) is not later than registration $($registeredAt.ToString('o')); abort — do not apply firewall block."
  }
  if ($info.NextRunTime -lt $earliest -or $info.NextRunTime -gt $latest) {
    throw "Failsafe NextRunTime=$($info.NextRunTime.ToString('o')) outside ${failsafeSeconds}s window ±${scheduleToleranceSeconds}s (expected between $($earliest.ToString('o')) and $($latest.ToString('o'))); abort — do not apply firewall block."
  }
  "failsafe_trigger_verified=true next_run=$($info.NextRunTime.ToString('o'))"
}
catch {
  $verifyError = $_.Exception.Message
  Invoke-UnregisterFailsafeRegisteredByThisStep -Reason "b2_verify_failure"
  throw "$verifyError Restore connectivity and verify zero live block rules before continuing."
}

# --- B2b. FINAL PRE-BLOCK TIMING GUARD (immediately before B3; no artificial delay) ---
# Re-query task + NextRunTime. Require enough remaining time for 10s interrupt + recovery margin.
# If this fails: do NOT apply any firewall rule; unregister only the task this Step B registered.
try {
  $taskPreBlock = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
  if ($taskPreBlock.State -notin @("Ready", "Running")) {
    throw "Pre-block guard: failsafe task state=$($taskPreBlock.State) not Ready/Running; abort — do not apply firewall block."
  }
  $infoPreBlock = Get-ScheduledTaskInfo -TaskName $taskName -ErrorAction Stop
  if ($null -eq $infoPreBlock.NextRunTime) {
    throw "Pre-block guard: NextRunTime is null; abort — do not apply firewall block."
  }
  $nowPreBlock = Get-Date
  $remainingSeconds = ($infoPreBlock.NextRunTime - $nowPreBlock).TotalSeconds
  "pre_block_guard_now=$($nowPreBlock.ToString('o')) next_run=$($infoPreBlock.NextRunTime.ToString('o')) remaining_seconds=$([Math]::Round($remainingSeconds, 1)) min_required=$minFailsafeRemainingSeconds block_seconds=$blockSeconds"
  if ($remainingSeconds -lt [double]$minFailsafeRemainingSeconds) {
    throw "Pre-block guard FAILED: failsafe NextRunTime has only $([Math]::Round($remainingSeconds, 1))s remaining (need >= $minFailsafeRemainingSeconds s for ${blockSeconds}s interrupt + recovery margin). Abort — do not apply firewall block."
  }
  "pre_block_guard_status=VERIFIED"
}
catch {
  $guardError = $_.Exception.Message
  Invoke-UnregisterFailsafeRegisteredByThisStep -Reason "pre_block_guard_failure"
  throw "$guardError Restore connectivity and verify zero live block rules before continuing."
}

# --- B3. APPLY BLOCK (only after B2 + B2b; scoped to `$ips` TCP outbound) ---
# On partial create failure: remove only M124D-KiteWS-Block* (exact live prefix), re-enumerate, unregister this step's failsafe if rules cleared.
$expectedRuleCount = @($ips).Count
try {
  $i = 0
  foreach ($ip in $ips) {
    $i++
    New-NetFirewallRule -DisplayName "$rulePrefix-$i" -Direction Outbound -Action Block `
      -RemoteAddress $ip -Protocol TCP -Profile Any | Out-Null
  }
  $createdRules = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
  if ($createdRules.Count -ne $expectedRuleCount) {
    throw "Partial or unexpected block apply: expected $expectedRuleCount rule(s) for scoped ips, found $($createdRules.Count). Aborting with prefix-scoped cleanup."
  }
  "block_applied_at=$(Get-Date -Format o) ips=$($ips -join ',') rule_count=$($createdRules.Count)"
}
catch {
  $applyError = $_.Exception.Message
  "block_apply_status=FAILED error=$applyError"
  try {
    $partial = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
    if ($partial.Count -gt 0) {
      $partial | Format-Table DisplayName, Enabled, Direction, Action
      $partial | Remove-NetFirewallRule -ErrorAction Stop
    }
    $afterPartial = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
    if ($afterPartial.Count -gt 0) {
      $afterPartial | Format-Table DisplayName, Enabled, Direction, Action
      throw "Prefix-scoped cleanup after partial apply NOT VERIFIED: rules remain — run Failsafe B"
    }
    "block_partial_cleanup_status=VERIFIED"
    Invoke-UnregisterFailsafeRegisteredByThisStep -Reason "b3_partial_apply_cleanup"
  }
  catch {
    "block_partial_cleanup_status=NOT_VERIFIED error=$($_.Exception.Message)"
    Write-Host "STOP: B3 apply failed and prefix-scoped cleanup is NOT VERIFIED. Leave failsafe task in place if still registered; run Failsafe B. Restore connectivity and verify zero live block rules before continuing."
  }
  throw "B3 APPLY FAILED: $applyError — no drill continuation. Restore connectivity and verify zero live block rules before continuing."
}

# --- B4. PRIMARY AUTOMATIC UNBLOCK (10 seconds) ---
Start-Sleep -Seconds $blockSeconds
try {
  $toRemove = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
  if ($toRemove.Count -gt 0) {
    $toRemove | Remove-NetFirewallRule -ErrorAction Stop
  }
  "block_removed_at=$(Get-Date -Format o)"
}
catch {
  Write-Host "STOP: primary unblock failed — NOT VERIFIED. Do not assume connectivity restored. Run Failsafe B (exact live prefix/task only), restore connectivity, verify zero live block rules before continuing."
  throw "B4 PRIMARY UNBLOCK FAILED: $($_.Exception.Message)"
}

# --- B5. RE-ENUMERATE + VERIFY ZERO RULES, THEN UNREGISTER FAILSAFE ---
try {
  $remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
  if ($remaining.Count -gt 0) {
    $remaining | Format-Table DisplayName, Enabled, Direction, Action
    throw "Firewall block rules still present after primary unblock — NOT VERIFIED. Run Failsafe B, restore connectivity, and verify zero live block rules before continuing."
  }
  "firewall_rules_remaining=0"
}
catch {
  Write-Host "STOP: B5 verification failed. Run Failsafe B; do not unregister blindly if rules may remain — Failsafe B removes exact live prefix then the task."
  throw
}

Invoke-UnregisterFailsafeRegisteredByThisStep -Reason "b5_success"
if ($stepState.FailsafeRegisteredByThisStep) {
  throw "B5 NOT VERIFIED: failsafe task unregister failed after zero-rule verification. Resolve task '$taskName' via Failsafe B / manual unregister before continuing."
}
"step_b_status=VERIFIED"
```

### Failsafe B — explicit live emergency recovery

**Explicit emergency recovery only** — use when Step A/B refuse unresolved live artifacts, primary unblock fails, or an abort leaves live rules/task behind.  
Not part of normal Step A DNS prepare. Exact live prefix/name only — **never** touch `M124D-Preflight-TestRule*` or `M124D-Preflight-Unblock-Test`.

```powershell
# === FAILSAFE B: EXPLICIT LIVE EMERGENCY RECOVERY ===
# Operator-initiated. Enumerate → remove exact live prefix/name only → re-enumerate → verify zero.
# Never touches preflight test artifacts. Never broadens beyond M124D-KiteWS-Block*.
$ErrorActionPreference = "Stop"
$rulePrefix = "M124D-KiteWS-Block"
$taskName   = "M124D-KiteWS-Unblock-Failsafe"
$cleanupVerified = $false

function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — failsafe_b_status=NOT_VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — failsafe_b_status=NOT_VERIFIED (do not treat as zero rules). Restore connectivity and re-run Failsafe B / verify manually before continuing."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — failsafe_b_status=NOT_VERIFIED"
  }
}

try {
  $rules = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
  if ($rules.Count -gt 0) {
    $rules | Format-Table DisplayName, Enabled, Direction, Action
    $rules | Remove-NetFirewallRule -ErrorAction Stop
  }
  $remaining = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
  if ($remaining.Count -gt 0) {
    $remaining | Format-Table DisplayName, Enabled, Direction, Action
    throw "FAILSAFE B NOT VERIFIED: M124D-KiteWS-Block* rule(s) remain after removal"
  }
  "failsafe_b_firewall_rules_remaining=0"

  if (Test-ScheduledTaskPresent -TaskName $taskName) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
  }
  if (Test-ScheduledTaskPresent -TaskName $taskName) {
    throw "FAILSAFE B NOT VERIFIED: live failsafe task '$taskName' still present after unregister"
  }
  "failsafe_b_task=absent"

  $cleanupVerified = $true
  "failsafe_b_status=VERIFIED"
  Write-Host "Failsafe B VERIFIED: zero M124D-KiteWS-Block* rules; live failsafe task absent. Re-run Step A clean-slate check before any new interrupt."
}
catch {
  "failsafe_b_status=NOT_VERIFIED"
  "failsafe_b_error=$($_.Exception.Message)"
  Write-Host "STOP: Failsafe B NOT VERIFIED. Do not treat connectivity as restored. Re-run this block elevated, or remove M124D-KiteWS-Block* / M124D-KiteWS-Unblock-Failsafe manually, then re-enumerate until zero. Do not continue the live drill until failsafe_b_status=VERIFIED."
  throw
}

if (-not $cleanupVerified) {
  throw "FAILSAFE B NOT VERIFIED — do not continue live drill"
}
```

Require `failsafe_b_status=VERIFIED` before re-entering Step A or Step B. Enumeration/removal failure → **NOT VERIFIED** (never a false zero).

**Forbidden induction**

- `KiteTicker.close()` / `stop()` / `stop_retry()` mid-run.
- Whole-NIC / Wi‑Fi / VPN kill as primary method.
- Broad outbound blocks (`0.0.0.0/0`).
- Registering the live failsafe minutes before smoke start.
- Using preflight test prefixes against live Kite rules (or vice versa).

### Verify interruption affects only the Kite WebSocket

1. Resolved IPs are for `ws.kite.trade` only.
2. Live rules use those RemoteAddress values only, outbound TCP.
3. During the 10s block, confirm a non-Kite HTTPS site still loads; if general internet dies → unblock/abort.
4. Evidence must show `DISCONNECTED` then `RECONNECTING`.
5. Do not re-run auth tooling during the block window.

### Automatic restoration stack (live)

1. Primary 10s unblock in the interrupt script (fail-closed re-enumerate → zero rules).
2. Live failsafe ~60s after registration (Highest), only if primary never completes cleanup — scheduling verified at register time; **execution under live conditions unproven until approved drill**.
3. Manual **Failsafe B** (explicit emergency; require `failsafe_b_status=VERIFIED`).
4. After successful primary unblock: verify zero rules, then **explicitly unregister** the live failsafe task; post-check with live artifact verification.

### Confirm no live firewall rules remain

**Verification only** (no removal). Use after successful Step B, after Failsafe B, or during post-drill. Fail-closed: enumeration errors are `NOT VERIFIED`, not a false clean slate.

```powershell
# === LIVE ARTIFACT VERIFICATION (no removal) ===
$ErrorActionPreference = "Stop"
$rulePrefix = "M124D-KiteWS-Block"
$taskName   = "M124D-KiteWS-Unblock-Failsafe"

function Get-FirewallRulesByPrefix {
  param([Parameter(Mandatory = $true)][string]$DisplayNamePrefix)
  if ([string]::IsNullOrWhiteSpace($DisplayNamePrefix)) {
    throw "FIREWALL ENUMERATION REFUSED: empty DisplayNamePrefix would match all rules — live_verify_status=NOT_VERIFIED"
  }
  $displayNameWildcard = $DisplayNamePrefix + '*'
  try {
    return @(Get-NetFirewallRule -DisplayName $displayNameWildcard -ErrorAction Stop)
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return @()
    }
    throw "FIREWALL ENUMERATION FAILED for '$displayNameWildcard': $($_.Exception.Message) — live_verify_status=NOT_VERIFIED (do not treat as zero rules)."
  }
}

function Test-ScheduledTaskPresent {
  param([Parameter(Mandatory = $true)][string]$TaskName)
  try {
    $null = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    return $true
  }
  catch {
    if ($_.CategoryInfo.Category -eq "ObjectNotFound") {
      return $false
    }
    throw "SCHEDULED TASK ENUMERATION FAILED for '$TaskName': $($_.Exception.Message) — live_verify_status=NOT_VERIFIED"
  }
}

$rules = Get-FirewallRulesByPrefix -DisplayNamePrefix $rulePrefix
if ($rules.Count -gt 0) {
  $rules | Format-Table DisplayName, Enabled, Direction, Action, @{
    n = "Remote"
    e = { $_ | Get-NetFirewallAddressFilter | Select-Object -ExpandProperty RemoteAddress }
  }
  "live_verify_status=NOT_VERIFIED"
  throw "Live block rules still present — run Failsafe B, restore connectivity, re-verify until zero."
}
$taskPresent = Test-ScheduledTaskPresent -TaskName $taskName
if ($taskPresent) {
  "live_verify_status=NOT_VERIFIED"
  throw "Live failsafe task still present — unregister via Failsafe B / Step B success path, then re-verify."
}
"live_verify_status=VERIFIED"
"live_verify_firewall_rules_remaining=0"
"live_verify_failsafe_task=absent"
```

**Pass:** `live_verify_status=VERIFIED` only.

---

## Abort and recovery criteria

| Trigger | Action | Disposition |
|---------|--------|-------------|
| Preflight NOT VERIFIED | Do not start smoke / do not block Kite | Live drill **prohibited** |
| Step A finds existing live rules/task | **Do not** auto-clear; run Failsafe B → re-run Step A | Live interrupt **prohibited** until clean slate |
| Missing confirm / auth errors | Do not interrupt | Invalid / not run |
| Live failsafe already exists / rules already exist (Step B) | **Refuse**; Failsafe B if needed; do not `-Force` overwrite | Abort interrupt |
| Live failsafe registration fails / trigger not verified | **Do not apply** `M124D-KiteWS-Block*` | Abort interrupt |
| Block hits non-Kite connectivity | Primary unblock or Failsafe B; stop smoke if needed | **ABORT** |
| Cannot remove / verify firewall rules | Failsafe B until `failsafe_b_status=VERIFIED`; re-verify zero rules | **ABORT** |
| Failsafe B / emergency cleanup enumeration fails | Treat as **NOT VERIFIED** (not zero); manual recovery | **STOP** |
| Orders / PAPER temptation | Abort | Invalid |
| `reconnect_exhausted=true` before recovery | Do not widen block | **FAIL** (fail-closed) |
| No `DISCONNECTED` / `RECONNECTING` | Restore via primary/Failsafe B; do not widen scope | **FAIL** |
| Market silent CE/PE | Finish cleanly | **CONDITIONAL** |
| Ctrl+C without restore | Failsafe B first until VERIFIED | Incomplete |

---

## Full operator sequence

### A. Preflight (before live day window or same day before smoke)

1. Elevate PowerShell.
2. Run Phase 0 preflight script to completion.
3. Require `preflight_status=VERIFIED` **and** `preflight_cleanup_status=VERIFIED` (and kite absence confirmed).
4. Confirm fresh execution was proven (`LastRunTime` after registration; not a stale prior result).
5. Confirm no `M124D-Preflight-TestRule*` and no `M124D-Preflight-Unblock-Test`.
6. Confirm no `M124D-KiteWS-Block*` (Phase 0 reports only; does not remove live artifacts).
7. If preflight cleanup NOT VERIFIED → run **Preflight emergency cleanup** until VERIFIED.
8. If live Kite artifacts are present → run **Failsafe B** (not preflight emergency) until VERIFIED.
9. If NOT VERIFIED → **stop**; do not run live drill.

### B. Live drill (separate approval)

1. Auth done; market open; elevate second terminal.
2. **Step A** DNS prepare + clean-slate check → require `step_a_status=VERIFIED`. If unresolved live artifacts → **Failsafe B** (explicit) → re-run Step A. Do not skip.
3. **t=0:** start the exact 90s smoke command.
4. **t≈25–35s:** Step B — refuse if live artifacts exist → register live failsafe (no `-Force`) → verify Ready + `NextRunTime` window → block only `$ips` TCP outbound → 10s primary unblock → re-enumerate zero rules → unregister failsafe.
5. **t≈35–90s:** reconnect + fresh CE/PE; clean smoke shutdown.

### C. Post-drill

1. Run live artifact verification → require `live_verify_status=VERIFIED` (or Failsafe B then re-verify).
2. Collect `smoke_report.json`.
3. Score PASS checklist. Do **not** claim the live failsafe was proven until this approved drill’s evidence is scored.

## Operator timeline

| When | Phase | Action |
|------|-------|--------|
| Before smoke | Preflight | Phase 0 → `preflight_status=VERIFIED` + cleanup VERIFIED |
| −5 min | Prep (normal) | Auth; market; elevate; **Step A** DNS + clean-slate (`step_a_status=VERIFIED`). If artifacts → **Failsafe B** first (emergency), then Step A again |
| 0s | Live | Start 90s smoke command |
| 25–35s | Live interrupt | Step B: refuse dirty state → register failsafe → verify trigger → scoped block → 10s unblock → verify → unregister |
| 35–90s | Live | Recovery; clean shutdown |
| +1 min | Post | `live_verify_status=VERIFIED`; score evidence |

---

## Must demonstrate (PASS checklist)

Score from stdout + `smoke_report.json` only (no secrets):

1. Preflight was **VERIFIED** (fresh `LastRunTime` + result 0 + cleanup verified) before this smoke run  
2. Initial live CE and PE — `packets_ce_accepted>0`, `packets_pe_accepted>0`, `saw_data_healthy_before_disconnect=true`  
3. Actual disconnect — `DISCONNECTED` in `lifecycle_events`; `disconnect_events≥1`  
4. Health invalidation — `DATA_UNHEALTHY` after disconnect; no `DATA_HEALTHY` while reconnecting  
5. SDK reconnect — `RECONNECTING` attempt ≥1; `reconnect_attempts≥1`  
6. Subscription restoration — `subscriptions_restored_after_reconnect=true`  
7. Fresh post-reconnect CE and PE — both `post_reconnect_*_accepted>0`  
8. Recovery — `saw_data_healthy_after_reconnect=true`, `data_healthy_restored_at` set  
9. Clean shutdown — `clean_shutdown=true`, `orders_placed=0`, paper disabled  
10. Durable artifact — `evidence_path` under `.kite/options_smoke/`  
11. Cleanup — no `M124D-KiteWS-Block*`; live failsafe task unregistered  

**PASS** only if all hold and `reconnect_exhausted=false`.

---

## PowerShell host compatibility

- Operator scripts target **Windows PowerShell 5.1** (elevated).
- Do **not** pipe a `foreach` / `if` / `while` **statement** into another command (`} | ...`) — that yields `EmptyPipeElement` under 5.1. Use a statement assignment, then a separate pipeline (as in Step A DNS).
- `ForEach-Object` in a pipeline is fine; the prohibition is only for statement-level `foreach (...) { } | ...`.
- **Parse validation (16 Dec 2026):** all six runbook PowerShell fences plus both expanded embedded cleanup scripts were checked with Windows PowerShell **5.1.26100** `[Parser]::ParseInput` only (no Invoke / no firewall / no tasks / no DNS / no smoke). Result: **PARSE_OK**. The prior Step A `foreach { } | Select-Object` form reproduces `EmptyPipeElement`; the corrected two-statement DNS form parses cleanly. Runtime behaviour of cmdlets remains unproven until an approved operator run.
- **Step B B2b (16 Dec 2026):** final pre-block timing guard requires `NextRunTime` remaining ≥ **30s** immediately before B3 (covers 10s interrupt + margin). Isolated predicate tests: `tests/test_m124d_step_b_timing_guard.py`. Guard/scheduling checks are **not** live failsafe execution proof.

## Remaining safety limitations

- Preflight proves task execution on a **test** rule (127.0.0.1), not a live `ws.kite.trade` block. **Do not claim the live failsafe is proven** until an approved live drill demonstrates recovery under real conditions.
- Step B `NextRunTime` / Ready checks prove scheduling intent only; they are not a second execution proof (Phase 0 remains the execution test).
- DNS for `ws.kite.trade` may change between Step A and Step B; re-resolve in the same elevated session used for the block if unsure. Step B still requires a non-empty `$ips` from Step A.
- Interactive Highest scheduled tasks still depend on an elevated interactive logon context.
- Scoped IP blocks can still briefly affect other apps that happen to share those IPs (unlikely but possible).
- Failsafe B / emergency cleanup can remove only the named prefixes; they cannot diagnose unrelated OS firewall rules or non-`M124D-*` blocks.
- If firewall enumeration itself fails (permissions, BFE service, etc.), the runbook correctly stops at NOT VERIFIED — the operator must fix host state outside this document before continuing.
- Live SDK reconnect under real network conditions remains unproven until the approved drill runs.
- Firewall helper correctness (wildcard concatenation, ObjectNotFound vs other errors) is verified by **source inspection only** — not by executing Phase 0 or live firewall cmdlets in this audit.
- Step B has no `try/finally` around the applied block window; if the elevated session dies after rules are created but before primary unblock, recovery depends on the 60s scheduled failsafe or Failsafe B (by design).
- Preflight outcomes table emphasizes `preflight_status` / `preflight_cleanup_status`; the script also requires `kiteCheckVerified` (absence of live rules confirmed). Treat kite-check failure as live-drill prohibited.

---

## Safety constraints (binding)

- No broker orders; no PAPER; no production DB writes/migrations.
- No credentials/tokens in logs or chat.
- No `KiteTicker.close()` to induce interruption.
- No unrelated network disruption; live blocks scoped to `ws.kite.trade` only.
- Preflight must not touch `M124D-KiteWS-Block*`.
- **Do not execute the live drill until preflight is VERIFIED and the operator explicitly approves.**

---

## Approval gate

1. Complete Phase 0 → `preflight_status=VERIFIED`.  
2. Separate explicit approval to run the live reconnect drill.  
3. Until both exist: **STOP** — no live smoke, no `M124D-KiteWS-Block*` rules.
