# Build an installer from a complete Nuitka candidate; do not compile Python again.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Candidate,
    [ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version = '1.0.0',
    [string]$CompilerPath = '',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$portableRoot = (Resolve-Path -LiteralPath (Join-Path $root 'dist\portable')).Path
$candidateItem = Get-Item -LiteralPath $Candidate -Force
if (-not $candidateItem.PSIsContainer -or $candidateItem.Parent.FullName -ne $portableRoot -or
    $candidateItem.Name -notmatch '^KanshanPet-\d{8}-\d{6}-\d{3}$') {
    throw 'Candidate must be a timestamped directory directly under dist/portable.'
}
$candidatePath = $candidateItem.FullName
$entries = @(Get-ChildItem -LiteralPath $candidatePath -Recurse -Force)
if (@($entries + $candidateItem | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -gt 0) {
    throw 'Candidate must not contain symbolic links or junctions.'
}
$forbidden = @($entries | Where-Object {
    $_.Name -match '^(server|kanshan_api|fastapi|uvicorn|\.secrets|\.env.*|zhihu-agent-secrets\.json|secrets\.example\.json)(\.|$)' -or
    $_.Name -match '^unins\d+\.' -or $_.Extension -in '.sqlite', '.sqlite3', '.db'
})
if ($forbidden.Count -gt 0) { throw 'Unexpected server, private data or installed files in candidate.' }

foreach ($relative in @('KanshanPet.exe', 'worker\KanshanOCR.exe', 'knowledge_service.json', 'THIRD_PARTY_NOTICES.md')) {
    $item = Get-Item -LiteralPath (Join-Path $candidatePath $relative)
    if ($item.PSIsContainer -or $item.Length -eq 0) { throw "Missing or empty candidate file: $relative" }
}
foreach ($relative in @('kanshan_pet\assets', 'licenses', 'PySide6', 'worker\rapidocr\models')) {
    if (-not (Test-Path -LiteralPath (Join-Path $candidatePath $relative) -PathType Container)) {
        throw "Missing candidate directory: $relative"
    }
}
$hashes = @{
    'PP-OCRv6_det_small.onnx' = '090F04ABCD9D9A7498BC4EBF677E4CB9BDCE1FE4197DDB7E529F1EF44E1FF94F'
    'ch_ppocr_mobile_v2.0_cls_mobile.onnx' = 'E47ACEDF663230F8863FF1AB0E64DD2D82B838FCEB5957146DAB185A89D6215C'
    'PP-OCRv6_rec_small.onnx' = '6F327246B50388F3C176AE304BD95767EA6DC0C9AE92153EF8CBE210B3C14884'
}
foreach ($name in $hashes.Keys) {
    $model = Join-Path $candidatePath "worker\rapidocr\models\$name"
    if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne $hashes[$name]) {
        throw "OCR model checksum mismatch: $name"
    }
}
$config = Get-Content -LiteralPath (Join-Path $candidatePath 'knowledge_service.json') -Raw | ConvertFrom-Json
if ($config -isnot [PSCustomObject] -or @($config.PSObject.Properties.Name | Where-Object { $_ -notin 'base_url','allow_insecure_http' }).Count -ne 0 -or
    $config.base_url -isnot [string] -or ($null -ne $config.allow_insecure_http -and $config.allow_insecure_http -isnot [bool])) {
    throw 'Service configuration must contain only the address and optional HTTP switch.'
}
$uri = $null
if (-not [Uri]::TryCreate($config.base_url, [UriKind]::Absolute, [ref]$uri) -or
    $uri.Scheme -notin 'http','https' -or -not $uri.Host -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or
    ($uri.Scheme -eq 'http' -and -not $uri.IsLoopback -and $config.allow_insecure_http -ne $true)) {
    throw 'Invalid or unapproved remote HTTP service address.'
}

$stamp = $candidateItem.Name.Substring('KanshanPet-'.Length)
foreach ($reportName in @('ocr-report.xml','client-report.xml')) {
    $reportPath = Join-Path $root "build\windows-$stamp\$reportName"
    [xml]$report = Get-Content -LiteralPath $reportPath -Raw
    $serverModules = @($report.SelectNodes('//module[@name]') | Where-Object { $_.name -match '^(server|fastapi|uvicorn|kanshan_api)(\.|$)' })
    if ($serverModules.Count -gt 0) { throw 'Server modules found in compilation report.' }
}

$files = @($entries | Where-Object { -not $_.PSIsContainer })
Write-Host ('Candidate OK: {0} files, {1:N1} MiB' -f $files.Count, (($files | Measure-Object -Property Length -Sum).Sum / 1MB))
if ($ValidateOnly) { return }

if (-not $CompilerPath) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { $CompilerPath = $command.Source }
    else {
        $locations = @(
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
            'D:\Inno Setup 6\ISCC.exe',
            'D:\Program Files\Inno Setup 6\ISCC.exe',
            'D:\Program Files (x86)\Inno Setup 6\ISCC.exe'
        )
        $CompilerPath = $locations | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    }
}
if (-not $CompilerPath -or -not (Test-Path -LiteralPath $CompilerPath -PathType Leaf)) {
    throw 'Inno Setup 6 compiler (ISCC.exe) not found. Install it or provide -CompilerPath.'
}
$compiler = (Resolve-Path -LiteralPath $CompilerPath).Path
$languageArgs = @()
if (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $compiler) 'Languages\ChineseSimplified.isl') -PathType Leaf) {
    $languageArgs += '/DChineseLanguage=1'
} else {
    Write-Warning 'Simplified Chinese messages are not installed; the setup wizard will use English.'
}
$output = Join-Path $root 'dist\installer'
$baseName = "KanshanPet-v$Version-Windows-x64-Setup"
$exe = Join-Path $output "$baseName.exe"
$sha = "$exe.sha256"
if ((Test-Path -LiteralPath $exe) -or (Test-Path -LiteralPath $sha)) {
    throw 'Installer output already exists; choose a new version or move the old output first.'
}
New-Item -ItemType Directory -Path $output -Force | Out-Null
& $compiler /Qp "/DCandidateDir=$candidatePath" "/DAppVersion=$Version" "/O$output" "/F$baseName" @languageArgs (Join-Path $PSScriptRoot 'KanshanPet.iss')
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $exe -PathType Leaf) -or (Get-Item -LiteralPath $exe).Length -eq 0) {
    throw 'Installer compilation did not produce a valid output.'
}
$digest = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
"$digest  $([IO.Path]::GetFileName($exe))" | Set-Content -LiteralPath $sha -Encoding ascii
Write-Host "Installer: $exe"
Write-Host "SHA256: $sha"
Write-Host 'Installer candidate built. Install, launch, upgrade and uninstall acceptance are still required.'
