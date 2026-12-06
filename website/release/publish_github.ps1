# Explicit, retryable publication from an ordinary PowerShell, not the restricted editor shell.
[CmdletBinding()]
param([switch]$Publish, [string]$ArtifactsRoot)

$ErrorActionPreference = 'Stop'
# GitHub CLI emits UTF-8 JSON. Windows PowerShell 5.1 may otherwise decode it
# with the ANSI/OEM code page, swallowing JSON quotes next to Chinese text.
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Text.UTF8Encoding]::new($false)
$repo = 'killerfirst/zhizhu_kanshan_pet'
$repoUrl = "https://github.com/$repo"
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $root
$artifactBase = if ($ArtifactsRoot) { (Resolve-Path -LiteralPath $ArtifactsRoot).Path } else { $root }

function Invoke-Checked([string]$command, [string[]]$arguments) {
    & $command @arguments
    if ($LASTEXITCODE -ne 0) { throw "$command failed (exit $LASTEXITCODE). Check the preceding output." }
}
function Read-GhJson([string]$endpoint) {
    $json = Invoke-Checked gh @('api', $endpoint)
    return ($json -join "`n" | ConvertFrom-Json)
}

$configPath = Join-Path $root 'website/site-config.js'
# Windows PowerShell 5.1 strips embedded double quotes from native argv.
# Supply JavaScript over stdin instead of node -e; the config path is argv[2].
$reader = 'const fs=require("node:fs"),vm=require("node:vm");const c={window:{}};vm.runInNewContext(fs.readFileSync(process.argv[2],"utf8"),c);console.log(JSON.stringify(c.window.KANSHAN_SITE_CONFIG));'
$configJson = $reader | & node '-' $configPath
if ($LASTEXITCODE -ne 0) { throw "Unable to read site-config.js (node exit $LASTEXITCODE)." }
$config = ($configJson -join "`n") | ConvertFrom-Json
$tag = $config.release.versions[0].version
if ($config.repositoryUrl -ne $repoUrl -or $tag -notmatch '^v\d+\.\d+\.\d+$') { throw 'Unexpected repository or version in site-config.js.' }
$assets = @()
foreach ($kind in @('portable', 'installer')) {
    $meta = $config.release.versions[0].artifacts.$kind
    $file = Get-Item -LiteralPath (Join-Path $artifactBase "dist/$kind/$($meta.fileName)")
    $checksum = Get-Item -LiteralPath "$($file.FullName).sha256"
    $sha = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($file.Length -ne $meta.sizeBytes -or $sha -ne $meta.sha256) { throw "Release metadata mismatch: $($file.Name)" }
    if ((Get-Content -Raw -LiteralPath $checksum.FullName).Trim() -ne "$sha  $($file.Name)") { throw "Checksum file mismatch: $($file.Name)" }
    $assets += [pscustomobject]@{ Kind=$kind; File=$file; Sha=$sha }
    $assets += [pscustomobject]@{ Kind='checksum'; File=$checksum; Sha=(Get-FileHash -LiteralPath $checksum.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
}

# Recheck candidate paths before staging anything. The binaries stay ignored.
$historicArchive = @(Invoke-Checked git @('rev-list','--objects','--all') | Where-Object { $_ -match '(?:^|[ /])zhihu_kanshan_pet_project\.zip$|^b5f82d77f71c67181a110dc15ccc02a9b931ae3d(?: |$)' })
if ($historicArchive.Count) { throw 'PUBLICATION BLOCKED: a historical project ZIP contains a sensitive provider configuration. Publish only from a verified clean history, not this repository history.' }
$forbidden = '(?i)(^|/)(\.secrets|\.env(?:\.|$)|zhihu-agent-secrets\.json|dist|build|\.venv|\.scratch|\.references)(/|$)|\.(sqlite3?|db|key|p12|pfx)$'
$paths = @(Invoke-Checked git @('-c','core.quotepath=false','ls-files','-co','--exclude-standard') | Sort-Object -Unique)
foreach ($relative in $paths) {
    if ($relative -match $forbidden -and $relative -notmatch '(^|/)\.env\.example$') { throw "Sensitive or excluded path in candidate: $relative" }
    $file = Get-Item -LiteralPath (Join-Path $root $relative) -ErrorAction SilentlyContinue
    if ($null -ne $file -and $file.Length -ge 100MB) { throw "Oversized Git file: $relative" }
}
Invoke-Checked node @('website/tests/check_app.cjs')
Invoke-Checked python @('-m','unittest','discover','-s','website/tests','-p','test_static.py','-q')
Write-Host "Validated $($assets.Count) release assets; source candidate contains $($paths.Count) paths."
if (-not $Publish) { Write-Host 'Validation only. Use -Publish to explicitly perform remote writes.'; return }

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Install GitHub CLI and reopen PowerShell before using -Publish.' }
Invoke-Checked gh @('auth','status','--hostname','github.com')
$remoteRepo = Read-GhJson "repos/$repo"
if ($remoteRepo.full_name -ne $repo -or -not $remoteRepo.permissions.push -or -not $remoteRepo.permissions.admin -or $remoteRepo.private) { throw 'Expected public repository and push/admin permission.' }
$branch = (Invoke-Checked git @('branch','--show-current') | Select-Object -First 1).Trim()
if (-not $branch) { throw 'Detached HEAD; select the intended branch before publishing.' }
$branches = @(Read-GhJson "repos/$repo/branches?per_page=100")
if ($branches.Count -gt 0 -and $remoteRepo.default_branch -ne $branch) { throw 'Remote has a different default branch; reconcile locally without force-pushing.' }
$origin = & git remote get-url origin 2>$null
if ($LASTEXITCODE -ne 0) { Invoke-Checked git @('remote','add','origin',"$repoUrl.git") }
elseif ($origin -notin @($repoUrl,"$repoUrl.git")) { throw 'origin points elsewhere; aborting.' }
Invoke-Checked gh @('auth','setup-git')

Write-Host 'Staging reviewed project files (ignored build output and secrets are excluded).'
Invoke-Checked git @('add','-A')
Invoke-Checked git @('diff','--cached','--stat')
& git diff --cached --quiet
if ($LASTEXITCODE -eq 1) { Invoke-Checked git @('commit','-m',"release: prepare Zhiya $tag") }
elseif ($LASTEXITCODE -ne 0) { throw 'Unable to inspect staged changes.' }
Invoke-Checked git @('push','-u','origin',$branch)
$remoteRepo = Read-GhJson "repos/$repo"
if ($remoteRepo.default_branch -ne $branch) { Invoke-Checked gh @('repo','edit',$repo,'--default-branch',$branch) }

# The package is a competition candidate, not an unverified claim of stable release.
$release = @(Read-GhJson "repos/$repo/releases?per_page=100" | Where-Object tag_name -eq $tag) | Select-Object -First 1
if ($null -eq $release) {
    $commit = (Invoke-Checked git @('rev-parse','HEAD') | Select-Object -First 1).Trim()
    $notes = Join-Path $PSScriptRoot "RELEASE_NOTES_$tag.md"
    $args = @('release','create',$tag,'--repo',$repo,'--target',$commit,'--title',"看山桌宠 · 知芽 $tag",'--notes-file',$notes,'--draft','--prerelease')
    Write-Host 'Creating the draft and uploading four release files (this may take several minutes)...'
    Invoke-Checked gh ($args + @($assets | ForEach-Object { $_.File.FullName }))
    $release = @(Read-GhJson "repos/$repo/releases?per_page=100" | Where-Object tag_name -eq $tag) | Select-Object -First 1
}
if ($null -eq $release) { throw 'Release creation was not confirmed.' }
foreach ($entry in $assets) {
    $matches = @($release.assets | Where-Object name -ceq $entry.File.Name)
    if ($matches.Count -eq 0) { Invoke-Checked gh @('release','upload',$tag,$entry.File.FullName,'--repo',$repo) }
}
# Release drafts may have temporary download URLs. Validate all four assets
# before publishing, then fetch the public release and validate the final URLs.
function Assert-ReleaseAssets($releaseData, [switch]$RequirePublishedUrl) {
    if ($null -eq $releaseData -or $releaseData.tag_name -cne $tag) { throw 'Unexpected release tag.' }
    if ($RequirePublishedUrl -and $releaseData.draft) { throw 'Release is still a draft.' }
    foreach ($entry in $assets) {
        $matches = @($releaseData.assets | Where-Object name -ceq $entry.File.Name)
        if ($matches.Count -ne 1) { throw "Missing/duplicate release attachment: $($entry.File.Name)" }
        $asset = $matches[0]
        if ($asset.state -ne 'uploaded' -or $asset.size -ne $entry.File.Length) { throw "Remote attachment mismatch: $($entry.File.Name). No overwrite attempted." }
        if ($asset.digest -and $asset.digest.ToLowerInvariant() -ne "sha256:$($entry.Sha)") { throw "Remote digest mismatch: $($entry.File.Name)" }
        if ($RequirePublishedUrl) {
            $expected = "$repoUrl/releases/download/$tag/$($entry.File.Name)"
            if ($asset.browser_download_url -cne $expected) { throw "Unexpected published download URL for $($entry.File.Name): $($asset.browser_download_url); expected $expected" }
        }
    }
}
$release = @(Read-GhJson "repos/$repo/releases?per_page=100" | Where-Object tag_name -eq $tag) | Select-Object -First 1
Assert-ReleaseAssets $release
Write-Host 'All four remote release assets verified.'
if ($release.draft) {
    Write-Host 'Publishing the verified draft release...'
    Invoke-Checked gh @('release','edit',$tag,'--repo',$repo,'--draft=false','--prerelease')
}
$live = Read-GhJson "repos/$repo/releases/tags/$tag"
Assert-ReleaseAssets $live -RequirePublishedUrl
foreach ($entry in $assets) {
    if ($entry.Kind -ne 'checksum') {
        $asset = $live.assets | Where-Object name -ceq $entry.File.Name
        $config.release.versions[0].artifacts.($entry.Kind).downloadUrl = $asset.browser_download_url
        $config.release.versions[0].artifacts.($entry.Kind).status = 'published'
    }
}
Write-Host 'Public release and final download URLs verified.'

# Persist only confirmed browser_download_url values, then publish the site.
$js = "window.KANSHAN_SITE_CONFIG = $($config | ConvertTo-Json -Depth 10);`n"
[IO.File]::WriteAllText($configPath,$js,[Text.UTF8Encoding]::new($false))
Invoke-Checked node @('website/tests/check_app.cjs')
Invoke-Checked git @('add','--','website/site-config.js')
& git diff --cached --quiet
if ($LASTEXITCODE -eq 1) { Invoke-Checked git @('commit','-m',"release: enable verified $tag downloads") }
elseif ($LASTEXITCODE -ne 0) { throw 'Unable to inspect website config changes.' }
Invoke-Checked git @('push','origin',$branch)

$savedErrorPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    $pagesResult = & gh api "repos/$repo/pages" 2>&1
    $pagesExitCode = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $savedErrorPreference
}
if ($pagesExitCode -ne 0) {
    if (($pagesResult -join "`n") -notmatch '404') { throw 'Pages API read failed; check GitHub permissions.' }
    Invoke-Checked gh @('api','--method','POST',"repos/$repo/pages",'-f','build_type=workflow')
} else {
    $pages = ($pagesResult -join "`n") | ConvertFrom-Json
    if ($pages.build_type -ne 'workflow') { Invoke-Checked gh @('api','--method','PUT',"repos/$repo/pages",'-f','build_type=workflow') }
}
Invoke-Checked gh @('workflow','run','pages.yml','--repo',$repo,'--ref',$branch)
Write-Host "Release published: $repoUrl/releases/tag/$tag"
Write-Host 'GitHub Pages workflow dispatched; waiting for the current commit deployment.'
$siteCommit = (Invoke-Checked git @('rev-parse','HEAD') | Select-Object -First 1).Trim()
$run = $null
for ($attempt=0; $attempt -lt 20 -and $null -eq $run; $attempt++) {
    $runsJson = Invoke-Checked gh @('run','list','--repo',$repo,'--workflow','pages.yml','--branch',$branch,'--event','workflow_dispatch','--limit','10','--json','databaseId,headSha,status,conclusion,url')
    $run = @(($runsJson -join "`n" | ConvertFrom-Json) | Where-Object headSha -eq $siteCommit) | Select-Object -First 1
    if ($null -eq $run) { Start-Sleep -Seconds 3 }
}
if ($null -eq $run) { throw 'Workflow was dispatched but the run is not yet visible. Inspect Actions before retrying.' }
Invoke-Checked gh @('run','watch',"$($run.databaseId)",'--repo',$repo,'--exit-status')
$pages = Read-GhJson "repos/$repo/pages"
if (-not $pages.html_url) { throw 'Pages URL has not been confirmed.' }
Write-Host "GitHub Pages deployed: $($pages.html_url)"
