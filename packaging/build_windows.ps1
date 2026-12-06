# Reproducible Windows x64 standalone candidate. Never stages server/ or user data.
[CmdletBinding()]
param(
    [string]$ModelSource = '',
    [ValidateSet('msvc', 'mingw64')][string]$Compiler = 'msvc',
    [switch]$DebugConsole
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ($env:OS -ne 'Windows_NT') { throw 'Build this Windows x64 distribution on Windows.' }
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$work = Join-Path $root "build\windows-$stamp"
$output = Join-Path $root "dist\portable\KanshanPet-$stamp"
$oldEnv = $env:UV_PROJECT_ENVIRONMENT
$oldPythonPath = $env:PYTHONPATH
$oldCache = $env:UV_CACHE_DIR
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
$oldNuitkaCache = $env:NUITKA_CACHE_DIR
$oldUpdateCheck = $env:NUITKA_UPDATE_CHECK

function Invoke-Uv {
    & uv @args
    if ($LASTEXITCODE -ne 0) { throw "uv command failed (exit $LASTEXITCODE)." }
}

function Find-Standalone([string]$Directory, [string]$Executable) {
    $matches = @(Get-ChildItem -LiteralPath $Directory -Directory -Filter '*.dist' |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName $Executable) -PathType Leaf })
    if ($matches.Count -ne 1) { throw "Expected exactly one standalone output for $Executable" }
    return $matches[0].FullName
}

Push-Location -LiteralPath $root
try {
    # Use a short workspace-local temporary path for the Windows compiler and uv.
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $root 'build\venv-nuitka'
    $env:TEMP = Join-Path $root 'build\temp'
    $env:TMP = $env:TEMP
    New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
    $env:NUITKA_CACHE_DIR = Join-Path $root 'build\nuitka-cache'
    $env:NUITKA_UPDATE_CHECK = 'never'
    $env:UV_CACHE_DIR = Join-Path $root '.uv-cache'
    $env:PYTHONPATH = $root
    if (-not (Select-String -LiteralPath 'pyproject.toml' -Pattern '"nuitka[<>=!~\[" ]' -Quiet)) {
        throw 'Nuitka is not locked as a dev dependency. Run uv add --dev nuitka, then retry.'
    }
    Invoke-Uv lock --check
    Invoke-Uv sync --locked --package kanshan-pet-client
    Invoke-Uv run --locked python -c "import importlib.util as u; assert all(u.find_spec(name) is None for name in ('fastapi','uvicorn','kanshan_api'))"
    Invoke-Uv run --locked python -m nuitka --version
    Invoke-Uv run --locked python -c "import struct,sys; assert sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8"

    # Model downloads are not recorded in uv.lock. Stage only these pinned known-good models.
    if (-not $ModelSource) { $ModelSource = Join-Path $root '.venv\Lib\site-packages\rapidocr\models' }
    $models = Join-Path $work 'models'
    New-Item -ItemType Directory -Path $models -Force | Out-Null
    $hashes = @{
        'PP-OCRv6_det_small.onnx' = '090F04ABCD9D9A7498BC4EBF677E4CB9BDCE1FE4197DDB7E529F1EF44E1FF94F'
        'ch_ppocr_mobile_v2.0_cls_mobile.onnx' = 'E47ACEDF663230F8863FF1AB0E64DD2D82B838FCEB5957146DAB185A89D6215C'
        'PP-OCRv6_rec_small.onnx' = '6F327246B50388F3C176AE304BD95767EA6DC0C9AE92153EF8CBE210B3C14884'
    }
    foreach ($name in $hashes.Keys) {
        $source = Join-Path $ModelSource $name
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Model missing: $name" }
        if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $hashes[$name]) {
            throw "Model checksum mismatch: $name"
        }
        Copy-Item -LiteralPath $source -Destination (Join-Path $models $name)
    }

    $compilerFlag = if ($Compiler -eq 'msvc') { '--msvc=latest' } else { '--mingw64' }
    $ocrBuild = Join-Path $work 'ocr'
    $desktopBuild = Join-Path $work 'client'
    $common = @('--mode=standalone', $compilerFlag, '--enable-plugin=pyside6', '--assume-yes-for-downloads')
    $ocrArgs = $common + @(
        '--windows-console-mode=force',
        '--include-module=rapidocr.main',
        '--include-module=rapidocr.inference_engine.onnxruntime.main',
        '--include-package-data=rapidocr:*.yaml',
        "--include-data-dir=$models=rapidocr/models",
        "--output-dir=$ocrBuild", '--output-filename=KanshanOCR.exe',
        "--report=$work\ocr-report.xml", 'packaging/ocr_entry.py'
    )
    Invoke-Uv run --locked python -m nuitka @ocrArgs
    $workerDist = Find-Standalone $ocrBuild 'KanshanOCR.exe'
    Invoke-Uv run --locked python packaging/smoke_worker.py (Join-Path $workerDist 'KanshanOCR.exe')

    $consoleMode = if ($DebugConsole) { 'attach' } else { 'disable' }
    $clientArgs = $common + @(
        "--windows-console-mode=$consoleMode", '--include-qt-plugins=platforms,imageformats',
        '--include-package-data=certifi',
        "--include-data-dir=$root\kanshan_pet\assets=kanshan_pet/assets",
        "--output-dir=$desktopBuild", '--output-filename=KanshanPet.exe',
        "--report=$work\client-report.xml", 'packaging/desktop_entry.py'
    )
    Invoke-Uv run --locked python -m nuitka @clientArgs
    $clientDist = Find-Standalone $desktopBuild 'KanshanPet.exe'

    # A fresh output per run means prior candidates/configuration are never overwritten.
    New-Item -ItemType Directory -Path $output -Force | Out-Null
    Get-ChildItem -LiteralPath $clientDist -Force | Copy-Item -Destination $output -Recurse
    $workerOutput = Join-Path $output 'worker'
    New-Item -ItemType Directory -Path $workerOutput | Out-Null
    Get-ChildItem -LiteralPath $workerDist -Force | Copy-Item -Destination $workerOutput -Recurse
    Copy-Item -LiteralPath 'packaging/knowledge_service.json' -Destination $output
    Copy-Item -LiteralPath 'THIRD_PARTY_NOTICES.md' -Destination $output
    Copy-Item -LiteralPath 'licenses' -Destination $output -Recurse

    $forbidden = @(Get-ChildItem -LiteralPath $output -Recurse -Force | Where-Object {
        $_.Name -match '^(server|kanshan_api|fastapi|uvicorn|\.secrets|\.env.*|zhihu-agent-secrets\.json|secrets\.example\.json)(\.|$)' -or
        $_.Extension -in '.sqlite', '.sqlite3', '.db'
    })
    if ($forbidden.Count -gt 0) { throw 'Unexpected server or private-data file in candidate.' }
    foreach ($report in @('ocr-report.xml', 'client-report.xml')) {
        [xml]$xml = Get-Content -LiteralPath (Join-Path $work $report) -Raw
        $serverModules = @($xml.SelectNodes('//module[@name]') | Where-Object {
            $_.name -match '^(fastapi|uvicorn|kanshan_api)(\.|$)'
        })
        if ($serverModules.Count -gt 0) { throw 'Unexpected server module in compilation report.' }
    }
    Invoke-Uv run --locked python packaging/smoke_worker.py (Join-Path $workerOutput 'KanshanOCR.exe')
    Write-Host "Candidate: $output"
    Write-Host "Launch: $(Join-Path $output 'KanshanPet.exe')"
    Write-Host 'Worker IPC smoke passed. Manual desktop and clean-machine acceptance remain required.'
} finally {
    Pop-Location
    $env:UV_PROJECT_ENVIRONMENT = $oldEnv
    $env:PYTHONPATH = $oldPythonPath
    $env:UV_CACHE_DIR = $oldCache
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
    $env:NUITKA_CACHE_DIR = $oldNuitkaCache
    $env:NUITKA_UPDATE_CHECK = $oldUpdateCheck
}
