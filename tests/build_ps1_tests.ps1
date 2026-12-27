# Host unit tests for build.ps1 (Windows PowerShell 5.1, PowerShell 7 on
# Windows, and PowerShell 7 on Linux).
#
# Run from the repository root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\build_ps1_tests.ps1
#   pwsh -NoProfile -File tests/build_ps1_tests.ps1
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'

$kit = Split-Path -Parent $PSScriptRoot
$buildScript = Join-Path $kit 'build.ps1'
# The Hull wrappers that the registration hint names, as in build.sh and README.md.
$expectedWrappers = 'hull-core, hull-amber, hull-cobalt, hull-jade, hull-opal, hull-quartz or hull-slate'
$nodeX64Recipe = Join-Path (Join-Path $kit 'recipes') 'node24.x86_64.json'
$nodeArm64Recipe = Join-Path (Join-Path $kit 'recipes') 'node24.aarch64.json'
$mirrorFile = Join-Path (Join-Path $kit 'mirrors') 'npm.json'
$onWindows = ([IO.Path]::DirectorySeparatorChar -eq '\')
$tempRoot = if ($env:NODE_TOOLCHAIN_TEST_TMPDIR) {
    $env:NODE_TOOLCHAIN_TEST_TMPDIR
} elseif ($env:HULL_TEST_TMPDIR) {
    $env:HULL_TEST_TMPDIR
} else {
    [IO.Path]::GetTempPath()
}

if ($PSVersionTable.PSEdition -eq 'Desktop') {
    $psExe = Join-Path $PSHOME 'powershell.exe'
} else {
    $psExe = (Get-Process -Id $PID).Path
}

$script:Passed = 0
$script:Failed = 0

function ConvertTo-PsLiteral([string]$Value) {
    return "'" + $Value.Replace("'", "''") + "'"
}

function Invoke-BuildScript([string]$ScriptPath, [string]$ArgExpr, [hashtable]$EnvOverrides = @{}) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $psExe
    $psi.WorkingDirectory = Split-Path -Parent $ScriptPath
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true

    $cmd = '& ' + (ConvertTo-PsLiteral $ScriptPath) + ' ' + $ArgExpr + '; exit $LASTEXITCODE'
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
    if ($onWindows) {
        $psi.Arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ' + $encoded
    } else {
        $psi.Arguments = '-NoProfile -NonInteractive -EncodedCommand ' + $encoded
    }

    foreach ($key in $EnvOverrides.Keys) {
        if ($null -eq $EnvOverrides[$key]) {
            if ($psi.EnvironmentVariables.ContainsKey($key)) {
                $psi.EnvironmentVariables.Remove($key)
            }
        } else {
            $psi.EnvironmentVariables[$key] = [string]$EnvOverrides[$key]
        }
    }

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    $stdout = $proc.StandardOutput.ReadToEnd()
    $stderr = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    return [pscustomobject]@{
        Code = $proc.ExitCode
        Stdout = $stdout
        Stderr = $stderr
    }
}

function Confirm-Condition([bool]$Condition, [string]$Message) {
    if (-not $Condition) {
        throw ('Assertion failed: ' + $Message)
    }
}

function Confirm-ByteEqual([byte[]]$Left, [byte[]]$Right, [string]$Message) {
    Confirm-Condition ($Left.Length -eq $Right.Length) ($Message + ' (length mismatch)')
    for ($i = 0; $i -lt $Left.Length; $i++) {
        if ($Left[$i] -ne $Right[$i]) {
            throw ('Assertion failed: ' + $Message + ' (first diff at byte ' + $i + ')')
        }
    }
}

function Invoke-TestCase([string]$Title, [scriptblock]$Body) {
    $work = Join-Path $tempRoot ('node-tc-ps1-' + [Guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($work)
    try {
        & $Body $work
        $script:Passed++
        Write-Output ('PASS: ' + $Title)
    } catch {
        $script:Failed++
        [Console]::Error.WriteLine('FAIL: ' + $Title + ' -- ' + $_.Exception.Message)
    } finally {
        Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
    }
}

$expectedX64 = [IO.File]::ReadAllBytes($nodeX64Recipe)
$expectedArm64 = [IO.File]::ReadAllBytes($nodeArm64Recipe)
$expectedMirror = [IO.File]::ReadAllBytes($mirrorFile)

Invoke-TestCase 'Default x86_64 install writes exact recipe and mirror files and separate commands' {
    param($work)
    $localAppData = Join-Path $work 'LocalAppData'
    $r = Invoke-BuildScript $buildScript '-Arch x86_64' @{ LOCALAPPDATA = $localAppData }
    Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
    Confirm-Condition ($r.Stdout.Contains('any sandbox wrapper (' + $expectedWrappers + ')')) 'registration hint does not name all seven Hull wrappers'
    $outDir = Join-Path $localAppData 'node-toolchain'
    $nodeOut = Join-Path $outDir 'node24-24.24.0.json'
    $mirrorOut = Join-Path $outDir 'npm-mirror-1.json'
    Confirm-ByteEqual ([IO.File]::ReadAllBytes($nodeOut)) $expectedX64 'node24 x86_64 bytes differ'
    Confirm-ByteEqual ([IO.File]::ReadAllBytes($mirrorOut)) $expectedMirror 'mirror bytes differ'
    $files = @(Get-ChildItem -LiteralPath $outDir -Force | ForEach-Object { $_.Name } | Sort-Object)
    Confirm-Condition ($files.Count -eq 2) ('unexpected file count: ' + ($files -join ', '))
    $tcAddIdx = $r.Stdout.IndexOf("--hull-toolchain add '" + $nodeOut.Replace("'", "''") + "'")
    $mirrorAddIdx = $r.Stdout.IndexOf("--hull-mirror add '" + $mirrorOut.Replace("'", "''") + "'")
    Confirm-Condition ($tcAddIdx -ge 0) 'missing toolchain add hint'
    Confirm-Condition ($mirrorAddIdx -gt $tcAddIdx) 'mirror add must follow toolchain add'
    Confirm-Condition ($r.Stdout.Contains("hull-core --hull-mirror verify 'npm'")) 'missing mirror verify'
    Confirm-Condition ($r.Stdout.Contains('.hull-mirrors.json')) 'missing non-default mirror selection note'
}

Invoke-TestCase 'ARM64 and aarch64 install exact reviewed aarch64 recipe' {
    param($work)
    foreach ($archFlag in @('arm64', 'aarch64')) {
        $outDir = Join-Path $work ('out-' + $archFlag)
        $r = Invoke-BuildScript $buildScript ('-Arch ' + $archFlag + ' -RecipeDir ' + (ConvertTo-PsLiteral $outDir))
        Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
        Confirm-ByteEqual ([IO.File]::ReadAllBytes((Join-Path $outDir 'node24-24.24.0.json'))) $expectedArm64 ('arm64 bytes differ for ' + $archFlag)
        Confirm-ByteEqual ([IO.File]::ReadAllBytes((Join-Path $outDir 'npm-mirror-1.json'))) $expectedMirror 'mirror bytes differ'
    }
}

Invoke-TestCase 'Custom -RecipeDir with spaces and apostrophe quotes properly' {
    param($work)
    $outDir = Join-Path $work "operator's node dir"
    $r = Invoke-BuildScript $buildScript ('-Arch amd64 -RecipeDir ' + (ConvertTo-PsLiteral $outDir))
    Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
    Confirm-Condition (Test-Path -LiteralPath (Join-Path $outDir 'node24-24.24.0.json') -PathType Leaf) 'node24 missing'
    Confirm-Condition (Test-Path -LiteralPath (Join-Path $outDir 'npm-mirror-1.json') -PathType Leaf) 'mirror missing'
    Confirm-Condition ($r.Stdout.Contains("operator''s node dir")) ('apostrophe not doubled: ' + $r.Stdout)
}

Invoke-TestCase 'Atomic reinstall replaces both stale files cleanly' {
    param($work)
    $outDir = Join-Path $work 'out'
    [void][IO.Directory]::CreateDirectory($outDir)
    foreach ($name in @('node24-24.24.0.json', 'npm-mirror-1.json')) {
        [IO.File]::WriteAllText((Join-Path $outDir $name), '{"stale": true}')
    }
    $r = Invoke-BuildScript $buildScript ('-Arch x64 -RecipeDir ' + (ConvertTo-PsLiteral $outDir))
    Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
    Confirm-ByteEqual ([IO.File]::ReadAllBytes((Join-Path $outDir 'node24-24.24.0.json'))) $expectedX64 'node24 stale'
    Confirm-ByteEqual ([IO.File]::ReadAllBytes((Join-Path $outDir 'npm-mirror-1.json'))) $expectedMirror 'mirror stale'
    $files = @(Get-ChildItem -LiteralPath $outDir -Force | ForEach-Object { $_.Name })
    Confirm-Condition ($files.Count -eq 2) ('leftover files: ' + ($files -join ', '))
}

Invoke-TestCase 'Windows recipes are published read-only, also over a read-only recipe' {
    param($work)
    $outDir = Join-Path $work 'out'
    [void][IO.Directory]::CreateDirectory($outDir)
    $recipes = @('node24-24.24.0.json')
    foreach ($name in $recipes) {
        $path = Join-Path $outDir $name
        [IO.File]::WriteAllText($path, '{"stale": true}')
        if ($onWindows) { (Get-Item -LiteralPath $path -Force).IsReadOnly = $true }
    }
    foreach ($pass in 1..2) {
        $r = Invoke-BuildScript $buildScript ('-Arch x64 -RecipeDir ' + (ConvertTo-PsLiteral $outDir))
        Confirm-Condition ($r.Code -eq 0) ('build ' + $pass + ': exit ' + $r.Code + ': ' + $r.Stderr)
        foreach ($name in $recipes) {
            $path = Join-Path $outDir $name
            Confirm-Condition (-not ([IO.File]::ReadAllText($path)).Contains('stale')) ('stale recipe kept: ' + $name)
            if ($onWindows) {
                Confirm-Condition ((Get-Item -LiteralPath $path -Force).IsReadOnly) ('recipe is not read-only: ' + $name)
            }
        }
    }
    $leftovers = @(Get-ChildItem -LiteralPath $outDir -Force | Where-Object { $_.Name.EndsWith('.tmp') })
    Confirm-Condition ($leftovers.Count -eq 0) 'a staged file was left behind'
}

Invoke-TestCase 'Unsupported architectures fail before writing' {
    param($work)
    foreach ($badArch in @('riscv64', 's390x')) {
        $outDir = Join-Path $work ('arch-' + $badArch)
        $r = Invoke-BuildScript $buildScript ('-Arch ' + $badArch + ' -RecipeDir ' + (ConvertTo-PsLiteral $outDir))
        Confirm-Condition ($r.Code -ne 0) ('expected failure for ' + $badArch)
        Confirm-Condition ($r.Stderr.Contains('aarch64') -and $r.Stderr.Contains('x86_64')) ('available arches not listed: ' + $r.Stderr)
        Confirm-Condition (-not (Test-Path -LiteralPath $outDir)) ('created directory on failure for ' + $badArch)
    }
}

Invoke-TestCase 'Inside-kit -RecipeDir is refused before writing' {
    foreach ($bad in @($kit, (Join-Path $kit 'nested-out'))) {
        $r = Invoke-BuildScript $buildScript ('-Arch x86_64 -RecipeDir ' + (ConvertTo-PsLiteral $bad))
        Confirm-Condition ($r.Code -ne 0) ('expected refusal for ' + $bad)
        Confirm-Condition ($r.Stderr.Contains('inside the kit')) ('missing reason: ' + $r.Stderr)
    }
}

if ($onWindows) {
    Invoke-TestCase 'UNC -RecipeDir is refused on Windows' {
        $r = Invoke-BuildScript $buildScript "-Arch x86_64 -RecipeDir '\\server\share\node-recipes'"
        Confirm-Condition ($r.Code -ne 0) 'expected refusal for UNC path'
        Confirm-Condition ($r.Stderr.Contains('drive letter')) ('missing drive-letter diagnostic: ' + $r.Stderr)
    }
}

Invoke-TestCase 'Kit cloned directly under home parent uses tests directory for registration' {
    param($work)
    $fakeHome = Join-Path $work 'home'
    $kitCopy = Join-Path $fakeHome 'node-toolchain'
    $recipesCopy = Join-Path $kitCopy 'recipes'
    $mirrorsCopy = Join-Path $kitCopy 'mirrors'
    $testsCopy = Join-Path $kitCopy 'tests'
    [void][IO.Directory]::CreateDirectory($recipesCopy)
    [void][IO.Directory]::CreateDirectory($mirrorsCopy)
    [void][IO.Directory]::CreateDirectory($testsCopy)
    Copy-Item -LiteralPath $buildScript -Destination (Join-Path $kitCopy 'build.ps1')
    Copy-Item -LiteralPath $nodeX64Recipe -Destination (Join-Path $recipesCopy 'node24.x86_64.json')
    Copy-Item -LiteralPath $nodeArm64Recipe -Destination (Join-Path $recipesCopy 'node24.aarch64.json')
    Copy-Item -LiteralPath $mirrorFile -Destination (Join-Path $mirrorsCopy 'npm.json')
    $localAppData = Join-Path (Join-Path $fakeHome 'AppData') 'Local'
    $r = Invoke-BuildScript (Join-Path $kitCopy 'build.ps1') '-Arch x86_64' @{ LOCALAPPDATA = $localAppData }
    Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
    $expectedLoc = "Set-Location -LiteralPath '" + $testsCopy.Replace("'", "''") + "'"
    Confirm-Condition ($r.Stdout.Contains($expectedLoc)) ('expected tests register dir: ' + $r.Stdout)
}

Invoke-TestCase 'Kit placed directly under home without tests directory is refused before writing' {
    param($work)
    $fakeHome = Join-Path $work 'home'
    $kitCopy = Join-Path $fakeHome 'node-toolchain-v1.1.0'
    $recipesCopy = Join-Path $kitCopy 'recipes'
    $mirrorsCopy = Join-Path $kitCopy 'mirrors'
    [void][IO.Directory]::CreateDirectory($recipesCopy)
    [void][IO.Directory]::CreateDirectory($mirrorsCopy)
    Copy-Item -LiteralPath $buildScript -Destination (Join-Path $kitCopy 'build.ps1')
    Copy-Item -LiteralPath $nodeX64Recipe -Destination (Join-Path $recipesCopy 'node24.x86_64.json')
    Copy-Item -LiteralPath $nodeArm64Recipe -Destination (Join-Path $recipesCopy 'node24.aarch64.json')
    Copy-Item -LiteralPath $mirrorFile -Destination (Join-Path $mirrorsCopy 'npm.json')
    $localAppData = Join-Path (Join-Path $fakeHome 'AppData') 'Local'
    $r = Invoke-BuildScript (Join-Path $kitCopy 'build.ps1') '-Arch x86_64' @{ LOCALAPPDATA = $localAppData }
    Confirm-Condition ($r.Code -ne 0) 'expected refusal without a tests directory'
    $expected = 'the kit has no tests directory (' + (Join-Path $kitCopy 'tests') + '); move the kit into a subdirectory such as C:\Kits\ and run the build again'
    Confirm-Condition ($r.Stderr.Contains($expected)) ('missing relocation guidance: ' + $r.Stderr)
    Confirm-Condition (-not (Test-Path -LiteralPath (Join-Path $localAppData 'node-toolchain'))) 'recipe directory written'
}

Invoke-TestCase 'Custom -MirrorName, -MirrorDefault, and -NoRegisterHint preserve probe_path with LF UTF-8 no BOM' {
    param($work)
    $outDir = Join-Path $work 'custom-mirror'
    $argsExpr = '-Arch x86_64 -RecipeDir ' + (ConvertTo-PsLiteral $outDir) +
        " -MirrorName 'corporate-npm' -MirrorDefault -NoRegisterHint"
    $r = Invoke-BuildScript $buildScript $argsExpr
    Confirm-Condition ($r.Code -eq 0) ('exit ' + $r.Code + ': ' + $r.Stderr)
    $mirrorOut = Join-Path $outDir 'corporate-npm-mirror-1.json'
    Confirm-Condition (Test-Path -LiteralPath $mirrorOut -PathType Leaf) 'custom mirror file missing'
    $raw = [IO.File]::ReadAllBytes($mirrorOut)
    Confirm-Condition (-not ($raw.Length -ge 3 -and $raw[0] -eq 0xEF -and $raw[1] -eq 0xBB -and $raw[2] -eq 0xBF)) 'UTF-8 BOM present'
    Confirm-Condition (-not ($raw -contains 13)) 'CRLF found in mirror JSON'
    $parsed = [Text.Encoding]::UTF8.GetString($raw) | ConvertFrom-Json
    Confirm-Condition (($parsed.name -eq 'corporate-npm') -and ($parsed.default -eq $true)) 'custom fields mismatch'
    $upstreams = @($parsed.upstreams)
    Confirm-Condition ($upstreams.Count -eq 1 -and $upstreams[0].base_url -eq 'https://registry.npmjs.org/') 'base_url mismatch'
    Confirm-Condition ($upstreams[0].probe_path -eq 'ms') 'probe_path mismatch'
    Confirm-Condition (-not $r.Stdout.Contains('--hull-toolchain add')) 'toolchain hint not suppressed'
    Confirm-Condition (-not $r.Stdout.Contains('--hull-mirror add')) 'mirror hint not suppressed'
}

Invoke-TestCase 'Invalid -MirrorName is rejected before writing' {
    param($work)
    foreach ($bad in @('BadName', '', '../escape', 'my npm')) {
        $outDir = Join-Path $work ('bad-' + [Guid]::NewGuid().ToString('N'))
        $r = Invoke-BuildScript $buildScript ('-Arch x86_64 -RecipeDir ' + (ConvertTo-PsLiteral $outDir) +
            ' -MirrorName ' + (ConvertTo-PsLiteral $bad))
        Confirm-Condition ($r.Code -ne 0) ('expected rejection for ' + $bad)
        Confirm-Condition (-not (Test-Path -LiteralPath $outDir)) ('wrote dir on failure for ' + $bad)
    }
}

Write-Output ('Summary: ' + $script:Passed + ' passed, ' + $script:Failed + ' failed')
if ($script:Failed -gt 0) { exit 1 }
