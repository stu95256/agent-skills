$ErrorActionPreference = 'Stop'

$transferDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent $transferDir)

$sevenZip = Get-Command 7z -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
if (-not $sevenZip -and (Test-Path 'C:\Program Files\7-Zip\7z.exe')) {
    $sevenZip = 'C:\Program Files\7-Zip\7z.exe'
}
if (-not $sevenZip) {
    throw '7z.exe not found. Install 7-Zip or add 7z to PATH.'
}

$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("frontend-skill-transfer-" + [Guid]::NewGuid().ToString('N'))
$stageRoot = Join-Path $tempRoot 'frontend-skill'
New-Item -ItemType Directory -Path $stageRoot -Force | Out-Null

try {
    foreach ($dir in @('.github', 'shared', 'domains', 'extensions', 'tools', 'scripts', 'tests', 'plugins')) {
        $source = Join-Path $repoRoot $dir
        if (Test-Path $source) {
            Copy-Item -Path $source -Destination (Join-Path $stageRoot $dir) -Recurse -Force
        }
    }

    # Never embed a previous transfer inside the next transfer.
    foreach ($artifact in @('frontend-skill.7z', 'transfer.txt', 'frontend-skill.7z.sha256.txt')) {
        $stagedArtifact = Join-Path $stageRoot (Join-Path 'tools\base64-transfer' $artifact)
        if (Test-Path -LiteralPath $stagedArtifact) { Remove-Item -LiteralPath $stagedArtifact -Force }
    }

    foreach ($rootFile in @('README.md', 'requirements-dev.txt', '.gitignore', '.gitattributes')) {
        Copy-Item -Path (Join-Path $repoRoot $rootFile) -Destination (Join-Path $stageRoot $rootFile) -Force
    }

    Get-ChildItem -Path $stageRoot -Directory -Filter '__pycache__' -Recurse -Force | Remove-Item -Recurse -Force
    Get-ChildItem -Path $stageRoot -File -Include '*.pyc', '*.pyo' -Recurse -Force | Remove-Item -Force
    Get-ChildItem -Path $stageRoot -Directory -Filter 'node_modules' -Recurse -Force | Remove-Item -Recurse -Force

    $archivePath = Join-Path $transferDir 'frontend-skill.7z'
    if (Test-Path $archivePath) {
        Remove-Item -Path $archivePath -Force
    }

    Push-Location $tempRoot
    try {
        & $sevenZip a -t7z $archivePath 'frontend-skill' | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "7z failed with exit code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }

    $transferTxt = Join-Path $transferDir 'transfer.txt'
    $sha256Txt = Join-Path $transferDir 'frontend-skill.7z.sha256.txt'
    [Convert]::ToBase64String([IO.File]::ReadAllBytes($archivePath), [Base64FormattingOptions]::InsertLineBreaks) | Set-Content -Encoding ascii $transferTxt
    (Get-FileHash $archivePath -Algorithm SHA256).Hash.ToLowerInvariant() | Set-Content -Encoding ascii $sha256Txt

    Write-Host "Built: $archivePath"
    Write-Host "Built: $transferTxt"
    Write-Host "Built: $sha256Txt"
}
finally {
    if (Test-Path $tempRoot) {
        Remove-Item -Path $tempRoot -Recurse -Force
    }
}
