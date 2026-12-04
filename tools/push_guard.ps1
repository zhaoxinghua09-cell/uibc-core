# Fetches, for one commit, the three GitHub records push_guard.py judges:
#   the pull request (mergeable / mergeable_state - only the single-PR endpoint
#   computes those; the list endpoint returns null, which cost a run to learn),
#   the workflow runs for that sha (event + status + conclusion),
#   the check-runs for that sha (what the checks said).
# Holds no judgement of its own: it writes a payload, and push_guard.py decides.
# Token comes from -VaultScript or GH_TOKEN, is used in memory, never printed and
# never written into the payload.
param(
    [string]$Repo = "zhaoxinghua09-cell/uibc-core",
    [Parameter(Mandatory = $true)][string]$Sha,
    [string]$PrNumber = "636",
    [string]$Branch = "fix/p0-02-index-digest-scope",
    [string]$Out = "docs/push-guard-payload.json",
    [string]$VaultScript = ""
)
$ErrorActionPreference = "Stop"
$t = $env:GH_TOKEN
if (-not $t -and $VaultScript) { $t = (& $VaultScript -Account "zhaoxinghua09-cell").Trim() }
if (-not $t) { throw "no token: pass -VaultScript or set GH_TOKEN" }
$h = @{ Authorization = "Bearer $t"; "User-Agent" = "uibc-agent"; Accept = "application/vnd.github+json" }

# The transport drops connections here often enough that one call is not evidence:
# four attempts with backoff, then fail loudly rather than silently.
function Get-Json([string]$uri) {
    for ($i = 0; $i -lt 4; $i++) {
        try { return Invoke-RestMethod -Uri $uri -Headers $h -TimeoutSec 60 }
        catch { Start-Sleep -Seconds (5 * ($i + 1)) }
    }
    throw "gave up on $uri"
}

$prOne = Get-Json "https://api.github.com/repos/$Repo/pulls/$PrNumber"
$runsRaw = Get-Json "https://api.github.com/repos/$Repo/actions/runs?head_sha=$Sha&per_page=100"
$checksRaw = Get-Json "https://api.github.com/repos/$Repo/commits/$Sha/check-runs?per_page=100&filter=all"

$runs = @()
foreach ($r in $runsRaw.workflow_runs) { $runs += [ordered]@{ name = $r.name; event = $r.event; status = $r.status; conclusion = $r.conclusion; id = $r.id } }
$checks = @()
foreach ($c in $checksRaw.check_runs) { $checks += [ordered]@{ name = $c.name; conclusion = $c.conclusion; status = $c.status; id = $c.id } }

$payload = [ordered]@{
    # The instant the bytes were taken. Two fetches of one commit are only the same
    # evidence if they say when they were taken; without this they look identical
    # while describing different seconds of a system that is still moving.
    fetched_at = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
    sha        = $Sha
    branch     = $Branch
    pr_number  = $prOne.number
    pr         = [ordered]@{ mergeable = $prOne.mergeable; mergeable_state = $prOne.mergeable_state; state = $prOne.state }
    runs       = $runs
    check_runs = [ordered]@{ total_count = $checksRaw.total_count; check_runs = $checks }
}

($payload | ConvertTo-Json -Depth 6) | Set-Content -Path $Out -Encoding utf8
"fetched $($runs.Count) runs and $($checks.Count) checks for $($Sha.Substring(0,7)); pr state $($prOne.mergeable_state)"
