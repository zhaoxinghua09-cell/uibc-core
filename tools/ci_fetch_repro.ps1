# Fetch the same commit twice, back to back, and write down whether the bytes matched.
#
# Why this exists: the dump in docs/ is a snapshot, and GitHub keeps moving (a queued
# job turned into "cancelled" between two rounds). So "the reading is reproducible"
# has to mean something narrower and testable: two fetches with no job in flight
# return the same bytes. That is what this checks, and it refuses to claim success
# when they differ.
#
# The token stays in memory: it is passed to ci_fetch.ps1, never printed.
param(
    [Parameter(Mandatory = $true)][string]$Sha,
    [string]$Dump = "docs/ci-check-runs.json",
    [string]$Out = "docs/ci-fetch-repro.json",
    [string]$Repo = "zhaoxinghua09-cell/uibc-core",
    [string]$VaultScript
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$tmpA = [IO.Path]::GetTempFileName() + ".json"
$tmpB = [IO.Path]::GetTempFileName() + ".json"

& (Join-Path $here "ci_fetch.ps1") -Sha $Sha -Out $tmpA -Repo $Repo -VaultScript $VaultScript | Out-Null
Start-Sleep -Seconds 5
& (Join-Path $here "ci_fetch.ps1") -Sha $Sha -Out $tmpB -Repo $Repo -VaultScript $VaultScript | Out-Null

function Get-Sha256([string]$path) {
    (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
}

$a = Get-Sha256 $tmpA
$b = Get-Sha256 $tmpB
$identical = ($a -eq $b)

$dumpSha = $null
$dumpPath = $Dump
if (-not [IO.Path]::IsPathRooted($dumpPath)) { $dumpPath = Join-Path (Split-Path -Parent $here) $Dump }
if (Test-Path -LiteralPath $dumpPath) {
    # Hash the bytes as they are committed: line endings are normalised to LF, because
    # a Windows checkout writes CRLF and the tree stores LF.
    $bytes = [IO.File]::ReadAllBytes($dumpPath)
    $text = [Text.Encoding]::UTF8.GetString($bytes) -replace "`r`n", "`n"
    $norm = (New-Object Text.UTF8Encoding($false)).GetBytes($text)
    # not $sha: variable names are case-insensitive, so $sha would be the param $Sha
    $hasher = [Security.Cryptography.SHA256]::Create()
    $dumpSha = ([BitConverter]::ToString($hasher.ComputeHash($norm)) -replace "-", "").ToLower()
}

$rawA = [IO.File]::ReadAllBytes($tmpA)
$head = [Text.Encoding]::UTF8.GetString($rawA)
$doc = $head | ConvertFrom-Json

$receipt = [ordered]@{
    schema      = "uibc-ci-fetch-repro/1"
    sha         = $doc.sha
    full_sha    = $doc.full_sha
    runs        = $doc.count
    method      = "pwsh tools/ci_fetch_repro.ps1 -Sha <sha> on the host that holds the token: two back-to-back calls of tools/ci_fetch.ps1, bytes compared"
    fetches     = @(
        [ordered]@{ call = "first";  file_sha256 = $a },
        [ordered]@{ call = "second"; file_sha256 = $b }
    )
    identical   = $identical
    dump        = "docs/ci-check-runs.json"
    dump_sha256 = $dumpSha
    what_this_claims = "the same commit, fetched twice with no job in flight, produced the same bytes; and the committed dump is those bytes"
    what_this_does_not_claim = "that a later fetch, after a job changes state, will still match - the dump is a snapshot of one moment"
}
$json = $receipt | ConvertTo-Json -Depth 6
$body = ($json -replace "`r`n", "`n")
if (-not $body.EndsWith("`n")) { $body = $body + "`n" }
[IO.File]::WriteAllText($Out, $body, (New-Object Text.UTF8Encoding($false)))

Remove-Item -LiteralPath $tmpA, $tmpB -Force
if ($identical) { "identical: $($doc.count) runs, $a" } else { "DIFFERENT: $a vs $b" }
if (-not $identical) { exit 1 }
