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

$packageName = 'agent-skills'
$archiveName = "$packageName.7z"
$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("$packageName-transfer-" + [Guid]::NewGuid().ToString('N'))
$stageRoot = Join-Path $tempRoot $packageName
New-Item -ItemType Directory -Path $stageRoot -Force | Out-Null

try {
    foreach ($dir in @('extensions', 'plugins')) {
        $source = Join-Path $repoRoot $dir
        if (Test-Path $source) {
            $destination = Join-Path $stageRoot $dir
            New-Item -ItemType Directory -Path $destination -Force | Out-Null
            Get-ChildItem -LiteralPath $source -Force -Recurse |
                Where-Object {
                    $_.FullName -notmatch '(^|[\\/])node_modules([\\/]|$)' -and
                    $_.Extension -ne '.vsix'
                } |
                ForEach-Object {
                    $relativePath = $_.FullName.Substring($source.Length).TrimStart([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
                    $targetPath = Join-Path $destination $relativePath
                    if ($_.PSIsContainer) {
                        New-Item -ItemType Directory -Path $targetPath -Force | Out-Null
                    }
                    else {
                        $targetDirectory = Split-Path -Parent $targetPath
                        New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null
                        Copy-Item -LiteralPath $_.FullName -Destination $targetPath -Force
                    }
                }
        }
    }

    Get-ChildItem -Path $stageRoot -Directory -Filter '__pycache__' -Recurse -Force | Remove-Item -Recurse -Force
    Get-ChildItem -Path $stageRoot -File -Include '*.pyc', '*.pyo' -Recurse -Force | Remove-Item -Force
    Get-ChildItem -Path $stageRoot -Directory -Filter 'node_modules' -Recurse -Force | Remove-Item -Recurse -Force

    $archivePath = Join-Path $transferDir $archiveName
    if (Test-Path $archivePath) {
        Remove-Item -Path $archivePath -Force
    }

    Push-Location $tempRoot
    try {
        & $sevenZip a -t7z -mx=9 -m0=lzma2 -md=64m -mfb=273 -ms=on $archivePath $packageName | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "7z failed with exit code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }

    $transferTxt = Join-Path $transferDir 'transfer.txt'
    $sha256Txt = Join-Path $transferDir "$archiveName.sha256.txt"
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
