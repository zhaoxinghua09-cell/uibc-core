# Fetches one release's asset list so release_assets.py can judge it.
# Names and sizes only: whether a file installs is decided by what it is called
# and by running it, not by how big it is. The token stays in memory.
param(
    [string]$Repo = "zhaoxinghua09-cell/uibc-core",
    [Parameter(Mandatory = $true)][string]$Tag,
    [string]$Out = "docs/release-assets-payload.json",
    [string]$VaultScript = ""
)
$ErrorActionPreference = "Stop"
$t = $env:GH_TOKEN
if (-not $t -and $VaultScript) { $t = (& $VaultScript -Account "zhaoxinghua09-cell").Trim() }
if (-not $t) { throw "no token: pass -VaultScript or set GH_TOKEN" }
$h = @{ Authorization = "Bearer $t"; "User-Agent" = "uibc-agent"; Accept = "application/vnd.github+json" }

for ($i = 0; $i -lt 4; $i++) {
    try { $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/tags/$Tag" -Headers $h -TimeoutSec 60; break }
    catch { if ($i -eq 3) { throw }; Start-Sleep -Seconds (4 * ($i + 1)) }
}

$assets = @()
foreach ($a in $rel.assets) {
    $assets += [ordered]@{ name = $a.name; size = $a.size; digest = $a.digest }
}
$payload = [ordered]@{
    fetched_at = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")
    repo       = $Repo
    tag        = $rel.tag_name
    draft      = $rel.draft
    published  = $rel.published_at
    assets     = $assets
}
($payload | ConvertTo-Json -Depth 5) | Set-Content -Path $Out -Encoding utf8
"fetched $($assets.Count) assets for $($rel.tag_name); draft=$($rel.draft)"
