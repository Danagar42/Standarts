<#
.SYNOPSIS
    Деплой релізу StandardParts_SC на мережеву папку Y:\ без Python (чистий PowerShell 5.1+).

.EXAMPLE
    .\deploy.ps1
    .\deploy.ps1 -DryRun
    .\deploy.ps1 -Target "D:\Temp\TestRelease" -CreateTarget
#>

param(
    [string]$Target = "Y:\Exchange\Демиденко\База\Скрипти\Стандартні вироби",
    [switch]$DryRun,
    [switch]$CreateTarget
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

$RootFiles = @(
    "spaceclaim_standard_parts_generator.py",
    "build_data.py",
    "README.md",
    "CHANGELOG.md"
)

$ExtraFiles = @(
    @{ Src = "docs\StandardParts_SC_Presentation.html"; Dst = "StandardParts_SC_Presentation.html" }
)

$DirSpecs = @(
    @{ Dir = "sp_lib";        Exts = @(".py") },
    @{ Dir = "data_builders"; Exts = @(".py") },
    @{ Dir = "data";          Exts = @(".json", ".csv") },
    @{ Dir = "icon";          Exts = @(".png", ".ico", ".svg") }
)

function Get-PyVersionConst {
    param([string]$FilePath, [string]$VarName)
    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) {
        throw "Відсутній файл: $FilePath"
    }
    $content = [System.IO.File]::ReadAllText($FilePath, [System.Text.Encoding]::UTF8)
    $pattern = "(?m)^\s*" + [regex]::Escape($VarName) + "\s*=\s*u?[""']([^""']+)[""']"
    $m = [regex]::Match($content, $pattern)
    if (-not $m.Success) {
        throw "Не знайдено константу $VarName у $FilePath"
    }
    return $m.Groups[1].Value
}

function Test-FilesEqual {
    param([string]$PathA, [string]$PathB)
    if (-not ((Test-Path -LiteralPath $PathA -PathType Leaf) -and (Test-Path -LiteralPath $PathB -PathType Leaf))) {
        return $false
    }
    $fa = Get-Item -LiteralPath $PathA
    $fb = Get-Item -LiteralPath $PathB
    if ($fa.Length -ne $fb.Length) {
        return $false
    }
    $ba = [System.IO.File]::ReadAllBytes($PathA)
    $bb = [System.IO.File]::ReadAllBytes($PathB)
    for ($i = 0; $i -lt $ba.Length; $i++) {
        if ($ba[$i] -ne $bb[$i]) {
            return $false
        }
    }
    return $true
}

function Sync-SingleFile {
    param([string]$SrcFile, [string]$DstFile, [switch]$IsDryRun)
    if (-not (Test-Path -LiteralPath $SrcFile -PathType Leaf)) {
        throw "Відсутній файл релізу: $SrcFile"
    }
    if (Test-FilesEqual $SrcFile $DstFile) {
        return @{ Copied = 0; Unchanged = 1 }
    }
    if (-not $IsDryRun) {
        $dstParent = Split-Path -Parent $DstFile
        if ($dstParent -and -not (Test-Path -LiteralPath $dstParent -PathType Container)) {
            New-Item -ItemType Directory -Path $dstParent -Force | Out-Null
        }
        Copy-Item -LiteralPath $SrcFile -Destination $DstFile -Force
    }
    return @{ Copied = 1; Unchanged = 0 }
}

function Get-RelativePathCompat {
    param([string]$BaseDir, [string]$FullPath)
    $baseNorm = [System.IO.Path]::GetFullPath($BaseDir).TrimEnd('\', '/') + '\'
    $fullNorm = [System.IO.Path]::GetFullPath($FullPath)
    if ($fullNorm.StartsWith($baseNorm, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $fullNorm.Substring($baseNorm.Length)
    }
    return $fullNorm
}

function Sync-Tree {
    param([string]$SrcDir, [string]$DstDir, [string[]]$AllowedExts, [switch]$IsDryRun, [string[]]$DeferRootFiles = @())
    $stats = @{ Copied = 0; Unchanged = 0; Deleted = 0 }
    if (-not (Test-Path -LiteralPath $SrcDir -PathType Container)) {
        return $stats
    }

    $expected = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $deferSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($dfName in $DeferRootFiles) { [void]$deferSet.Add($dfName) }
    $deferredPairs = @()

    $srcFiles = Get-ChildItem -LiteralPath $SrcDir -Recurse -File | Where-Object {
        $rel = Get-RelativePathCompat $SrcDir $_.FullName
        $parts = $rel -split '[\\/]'
        $skip = $false
        for ($i = 0; $i -lt ($parts.Length - 1); $i++) {
            if ($parts[$i] -eq "__pycache__" -or $parts[$i].StartsWith(".")) {
                $skip = $true
                break
            }
        }
        (-not $skip) -and ($AllowedExts -contains $_.Extension.ToLowerInvariant())
    }

    foreach ($f in $srcFiles) {
        $rel = Get-RelativePathCompat $SrcDir $f.FullName
        [void]$expected.Add($rel)
        $dstFp = Join-Path $DstDir $rel
        if ($deferSet.Contains($rel)) {
            $deferredPairs += @{ Src = $f.FullName; Dst = $dstFp }
            continue
        }
        $res = Sync-SingleFile -SrcFile $f.FullName -DstFile $dstFp -IsDryRun:$IsDryRun
        $stats.Copied += $res.Copied
        $stats.Unchanged += $res.Unchanged
    }

    if (Test-Path -LiteralPath $DstDir -PathType Container) {
        $dstFiles = Get-ChildItem -LiteralPath $DstDir -Recurse -File | Where-Object {
            $rel = Get-RelativePathCompat $DstDir $_.FullName
            $parts = $rel -split '[\\/]'
            $skip = $false
            for ($i = 0; $i -lt ($parts.Length - 1); $i++) {
                if ($parts[$i] -eq "__pycache__" -or $parts[$i].StartsWith(".")) {
                    $skip = $true
                    break
                }
            }
            $nameLow = $_.Name.ToLowerInvariant()
            if ($nameLow -eq "thumbs.db" -or $nameLow -eq "desktop.ini") {
                $skip = $true
            }
            (-not $skip) -and ($AllowedExts -contains $_.Extension.ToLowerInvariant())
        }
        foreach ($df in $dstFiles) {
            $rel = Get-RelativePathCompat $DstDir $df.FullName
            if (-not $expected.Contains($rel)) {
                if (-not $IsDryRun) {
                    Remove-Item -LiteralPath $df.FullName -Force
                }
                $stats.Deleted += 1
            }
        }
    }

    foreach ($pair in $deferredPairs) {
        $res = Sync-SingleFile -SrcFile $pair.Src -DstFile $pair.Dst -IsDryRun:$IsDryRun
        $stats.Copied += $res.Copied
        $stats.Unchanged += $res.Unchanged
    }

    return $stats
}

try {
    $vLauncher = Get-PyVersionConst (Join-Path $RepoRoot "spaceclaim_standard_parts_generator.py") "LAUNCHER_VERSION"
    $vInit     = Get-PyVersionConst (Join-Path $RepoRoot "sp_lib\__init__.py") "__version__"
    $vCore     = Get-PyVersionConst (Join-Path $RepoRoot "sp_lib\core.py") "APP_VERSION"

    if (($vLauncher -ne $vInit) -or ($vLauncher -ne $vCore)) {
        throw "Невідповідність версій: launcher=$vLauncher, __init__=$vInit, core=$vCore"
    }
    Write-Host "[DEPLOY] Версія релізу: v$vLauncher"

    if (-not (Test-Path -LiteralPath $Target -PathType Container)) {
        if ($CreateTarget) {
            if (-not $DryRun) {
                New-Item -ItemType Directory -Path $Target -Force | Out-Null
            }
        } else {
            throw "Цільова папка недоступна: $Target (передайте -CreateTarget для створення)"
        }
    }

    $totals = @{ Copied = 0; Unchanged = 0; Deleted = 0 }
    $deferMap = @{
        "sp_lib" = @("__init__.py")
        "data"   = @("catalog.json")
    }

    foreach ($spec in $DirSpecs) {
        $srcSub = Join-Path $RepoRoot $spec.Dir
        if (-not (Test-Path -LiteralPath $srcSub -PathType Container)) {
            continue
        }
        $defer = if ($deferMap.ContainsKey($spec.Dir)) { $deferMap[$spec.Dir] } else { @() }
        $sub = Sync-Tree -SrcDir $srcSub -DstDir (Join-Path $Target $spec.Dir) -AllowedExts $spec.Exts -IsDryRun:$DryRun -DeferRootFiles $defer
        $totals.Copied += $sub.Copied
        $totals.Unchanged += $sub.Unchanged
        $totals.Deleted += $sub.Deleted
    }

    foreach ($item in $ExtraFiles) {
        $res = Sync-SingleFile -SrcFile (Join-Path $RepoRoot $item.Src) -DstFile (Join-Path $Target $item.Dst) -IsDryRun:$DryRun
        $totals.Copied += $res.Copied
        $totals.Unchanged += $res.Unchanged
    }

    foreach ($fname in $RootFiles) {
        $res = Sync-SingleFile -SrcFile (Join-Path $RepoRoot $fname) -DstFile (Join-Path $Target $fname) -IsDryRun:$DryRun
        $totals.Copied += $res.Copied
        $totals.Unchanged += $res.Unchanged
    }

    $modeLbl = if ($DryRun) { "DRY-RUN" } else { "DEPLOY" }
    Write-Host ("[{0}] v{1} -> {2} | скопійовано: {3}, без змін: {4}, видалено: {5}" -f `
        $modeLbl, $vLauncher, $Target, $totals.Copied, $totals.Unchanged, $totals.Deleted)
    exit 0
}
catch {
    Write-Error ("[ERROR] " + $_.Exception.Message)
    exit 1
}
