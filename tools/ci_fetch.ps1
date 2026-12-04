# Fetch GitHub's check-runs for one commit into the smallest dump this repository keeps.
#
# Why a script and not a paragraph: the reading `docs/ci-observed.json` is derived from
# this file, so the file has to be produced the same way every time. It is produced on
# the host that holds the token, because the cloud host does not have one, and then
# committed. The dump carries names, conclusions, statuses and job ids - no token and
# no times - so anyone can recompute the reading from it.
#
#   pwsh tools/ci_fetch.ps1 -Sha 4cc113a                    # token from $env:GH_TOKEN
#   pwsh tools/ci_fetch.ps1 -Sha 4cc113a -VaultScript <p>   # token from a vault helper
#
# The token is only ever held in memory here; it is never printed, echoed or written.

param(
    [Parameter(Mandatory = $true)][string]$Sha,
    [string]$Out = "",
    [string]$Repo = "zhaoxinghua09-cell/uibc-core",
    [string]$VaultScript = ""
)

$ErrorCopy = $ErrorActionPreference
$ErrorActionPreference = "Stop"

if ($VaultScript) {
    $t = (& $VaultScript -Account ($Repo.Split("/")[0])).Trim()
} else {
    $t = $env:GH_TOKEN
}
if (-not $t) { throw "no token: pass -VaultScript or set GH_TOKEN (never on the command line)" }

$h = @{ Authorization = "Bearer $t"; "User-Agent" = "uibc-agent" }
$all = @()
for ($p = 1; $p -le 3; $p++) {
    $r = Invoke-RestMethod -Uri ("https://api.github.com/repos/{0}/commits/{1}/check-runs?per_page=100&filter=all&page={2}" -f $Repo, $Sha, $p) -Headers $h
    $all += $r.check_runs
    if ($r.check_runs.Count -lt 100) { break }
}
$min = $all | ForEach-Object {
    [ordered]@{ name = $_.name; id = [string]$_.id; status = $_.status; conclusion = $_.conclusion; app = $_.app.slug }
}
$full = $all[0].head_sha
$doc = [ordered]@{
    sha      = $Sha
    full_sha = $full
    source   = "GET /repos/$Repo/commits/<sha>/check-runs?per_page=100&filter=all"
    count    = $min.Count
    check_runs = $min
}
$json = $doc | ConvertTo-Json -Depth 6
if (-not $Out) { $Out = "docs/ci-check-runs-$Sha.json" }
# LF, not CRLF: these bytes are hashed into the tree and compared across hosts.
$body = ($json -replace "`r`n", "`n")
if (-not $body.EndsWith("`n")) { $body = $body + "`n" }
[IO.File]::WriteAllText((Resolve-Path -LiteralPath (Split-Path -Parent $Out)).Path + "\" + (Split-Path -Leaf $Out),
    $body, (New-Object Text.UTF8Encoding($false)))
"fetched {0} runs for {1} into {2}" -f $min.Count, $full.Substring(0, 12), $Out
$ErrorActionPreference = $ErrorCopy
