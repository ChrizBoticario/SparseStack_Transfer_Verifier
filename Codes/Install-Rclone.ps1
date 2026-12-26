$ErrorActionPreference = 'Stop'
$root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$tools = Join-Path $root '.tools'
$version = 'v1.76.1'
$name = "rclone-$version-windows-amd64"
$target = Join-Path $tools $name
$exe = Join-Path $target 'rclone.exe'
$zipDigest = 'DD427474E0CDB8BF1461C742340C893F153EC7BEDE92E5C1C80659248EC1DFA8'
$exeDigest = 'A85E45EA173C71FBA29698C784A2AF6173A3BAAFC522E67B409C3DE6C4AD80C7'

function Get-Sha256([string] $Path) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            [System.BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '')
        } finally {
            $stream.Dispose()
        }
    } finally {
        $algorithm.Dispose()
    }
}

if (-not [Environment]::Is64BitOperatingSystem -or
    [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString() -ne 'X64') {
    throw 'Install-Rclone.ps1 requires Windows x64.'
}

New-Item -ItemType Directory -Path $tools -Force | Out-Null
if (Test-Path -LiteralPath $target) {
    if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or
        (Get-Sha256 $exe) -ne $exeDigest) {
        throw "The existing rclone folder fails verification. Move it aside before retrying: $target"
    }
    & $exe version
    if ($LASTEXITCODE -ne 0) { throw 'rclone did not start.' }
    return
}

$stage = Join-Path $tools ("rclone-setup-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    $archive = Join-Path $stage "$name.zip"
    $url = "https://downloads.rclone.org/$version/$name.zip"
    Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing -TimeoutSec 120
    if ((Get-Sha256 $archive) -ne $zipDigest) {
        throw 'The rclone archive does not match the expected SHA-256 digest.'
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
    $stagedFolder = Join-Path $stage $name
    $stagedExe = Join-Path $stagedFolder 'rclone.exe'
    if ((Get-Sha256 $stagedExe) -ne $exeDigest) {
        throw 'The extracted rclone.exe does not match the expected SHA-256 digest.'
    }
    & $stagedExe version
    if ($LASTEXITCODE -ne 0) { throw 'rclone did not start.' }
    [System.IO.Directory]::Move($stagedFolder, $target)
} finally {
    $fullStage = [System.IO.Path]::GetFullPath($stage)
    if ((Split-Path -Parent $fullStage) -eq $tools -and
        (Split-Path -Leaf $fullStage) -match '^rclone-setup-[0-9a-f]{32}$' -and
        (Test-Path -LiteralPath $fullStage -PathType Container)) {
        Remove-Item -LiteralPath $fullStage -Recurse -Force
    }
}
