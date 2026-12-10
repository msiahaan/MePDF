# Build MePDF Windows Portable ZIP, Inno Setup Installer (.exe), and Microsoft Store MSIX (.msix)
param(
    [string]$MsixIdentityName = "msiahaan.MePDF",
    [string]$MsixPublisher = "CN=msiahaan",
    [string]$MsixPublisherDisplayName = "msiahaan",
    [switch]$SignMsix,
    [switch]$SkipMsix
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$Version = "1.0.2"
$MsixVersion = "$Version.0"
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
} else {
    $PythonExe = "python"
}

Write-Host "==> Using Python: $PythonExe" -ForegroundColor Cyan

# Ensure PyInstaller is installed
$ErrorActionPreference = "Continue"
& $PythonExe -m pip show pyinstaller >$null 2>&1
$HasPyInstaller = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

if (-not $HasPyInstaller) {
    Write-Host "==> Installing PyInstaller..." -ForegroundColor Yellow
    & $PythonExe -m pip install pyinstaller
}

Write-Host "==> Step 1/5: Generating application & MSIX icons..." -ForegroundColor Cyan
& $PythonExe packaging\generate_icons.py
if ($LASTEXITCODE -ne 0) { throw "generate_icons.py failed with exit code $LASTEXITCODE" }

Write-Host "==> Step 2/5: Building standalone Windows bundle via PyInstaller..." -ForegroundColor Cyan
$WorkPath = Join-Path ([System.IO.Path]::GetTempPath()) "mepdf_pyinstaller_build"
if (Test-Path $WorkPath) {
    Remove-Item $WorkPath -Recurse -Force -ErrorAction SilentlyContinue
}
$OldDistApp = Join-Path $RootDir "dist\MePDF"
if (Test-Path $OldDistApp) {
    Get-ChildItem -Path $OldDistApp -Recurse -Force -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.Attributes -band [System.IO.FileAttributes]::ReadOnly) {
            $_.Attributes = $_.Attributes -bxor [System.IO.FileAttributes]::ReadOnly
        }
    }
    Remove-Item $OldDistApp -Recurse -Force -ErrorAction SilentlyContinue
}
& $PythonExe -m PyInstaller --noconfirm --clean --workpath $WorkPath MePDF.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$InstallersDir = Join-Path $RootDir "dist\installers"
New-Item -ItemType Directory -Force -Path $InstallersDir | Out-Null

$PortableZip = Join-Path $InstallersDir "MePDF-Portable-$Version-win64.zip"
if (Test-Path $PortableZip) {
    Remove-Item $PortableZip -Force
}

Write-Host "==> Step 3/5: Creating Portable ZIP ($PortableZip)..." -ForegroundColor Cyan
Compress-Archive -Path (Join-Path $RootDir "dist\MePDF\*") -DestinationPath $PortableZip -Force

# Locate Inno Setup Compiler (ISCC.exe)
$IsccCandidates = @(
    "iscc",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)

$IsccExe = $null
foreach ($candidate in $IsccCandidates) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) {
        $IsccExe = $cmd.Source
        break
    }
    if (Test-Path $candidate) {
        $IsccExe = $candidate
        break
    }
}

if ($IsccExe) {
    Write-Host "==> Step 4/5: Compiling Windows Setup Wizard via Inno Setup ($IsccExe)..." -ForegroundColor Cyan
    & $IsccExe (Join-Path $RootDir "packaging\windows\mepdf_setup.iss")
    if ($LASTEXITCODE -ne 0) { throw "ISCC.exe failed with exit code $LASTEXITCODE" }
} else {
    Write-Warning "Inno Setup 6 (ISCC.exe) was not found locally. Skipping MePDF-Setup-$Version-win64.exe."
    Write-Warning "Install Inno Setup 6 (https://jrsoftware.org/isdl.php) or use the GitHub Actions workflow."
}

# Step 5/5: Build MSIX package for Microsoft Store submission
if (-not $SkipMsix) {
    $MakeAppxExe = $null
    $MakeAppxCmd = Get-Command "makeappx.exe" -ErrorAction SilentlyContinue
    if ($MakeAppxCmd) {
        $MakeAppxExe = $MakeAppxCmd.Source
    } else {
        $KitBinRoot = "C:\Program Files (x86)\Windows Kits\10\bin"
        if (Test-Path $KitBinRoot) {
            $FoundMakeAppx = Get-ChildItem -Path $KitBinRoot -Recurse -Filter "makeappx.exe" -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -match "\\x64\\makeappx\.exe$" } |
                Sort-Object FullName -Descending |
                Select-Object -First 1
            if ($FoundMakeAppx) {
                $MakeAppxExe = $FoundMakeAppx.FullName
            }
        }
    }

    if ($MakeAppxExe) {
        $MsixOut = Join-Path $InstallersDir "MePDF-$Version-win64.msix"
        if (Test-Path $MsixOut) {
            Remove-Item $MsixOut -Force
        }

        $MsixStage = Join-Path $RootDir "dist\msix_stage"
        if (Test-Path $MsixStage) {
            Remove-Item $MsixStage -Recurse -Force
        }
        $MsixAppDir = Join-Path $MsixStage "MePDF"
        $MsixAssetsDir = Join-Path $MsixStage "Assets"
        New-Item -ItemType Directory -Force -Path $MsixAppDir | Out-Null
        New-Item -ItemType Directory -Force -Path $MsixAssetsDir | Out-Null

        Copy-Item -Path (Join-Path $RootDir "assets\msix\*") -Destination $MsixAssetsDir -Force

        $ManifestTemplate = Join-Path $RootDir "packaging\windows\AppxManifest.xml"
        $ManifestContent = [System.IO.File]::ReadAllText($ManifestTemplate)
        $ManifestContent = $ManifestContent.Replace("{{IDENTITY_NAME}}", $MsixIdentityName)
        $ManifestContent = $ManifestContent.Replace("{{PUBLISHER}}", $MsixPublisher)
        $ManifestContent = $ManifestContent.Replace("{{PUBLISHER_DISPLAY_NAME}}", $MsixPublisherDisplayName)
        $ManifestContent = $ManifestContent.Replace("{{VERSION_4PART}}", $MsixVersion)

        $Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        $ManifestOut = Join-Path $MsixStage "AppxManifest.xml"
        [System.IO.File]::WriteAllText($ManifestOut, $ManifestContent, $Utf8NoBom)

        $MakePriExe = Join-Path (Split-Path -Parent $MakeAppxExe) "makepri.exe"
        if (Test-Path $MakePriExe) {
            Write-Host "==> Indexing multi-scale MSIX assets via makepri.exe..." -ForegroundColor Cyan
            $PriConfig = Join-Path $MsixStage "priconfig.xml"
            $PriOut = Join-Path $MsixStage "resources.pri"
            & $MakePriExe createconfig /cf $PriConfig /dq en-US /o | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "makepri createconfig failed with exit code $LASTEXITCODE" }
            & $MakePriExe new /pr $MsixStage /cf $PriConfig /mn $ManifestOut /of $PriOut /o
            if ($LASTEXITCODE -ne 0) { throw "makepri new failed with exit code $LASTEXITCODE" }
            Remove-Item $PriConfig -Force -ErrorAction SilentlyContinue
        }

        Copy-Item -Path (Join-Path $RootDir "dist\MePDF\*") -Destination $MsixAppDir -Recurse -Force

        Write-Host "==> Step 5/5: Creating Microsoft Store MSIX ($MsixOut)..." -ForegroundColor Cyan
        & $MakeAppxExe pack /o /d $MsixStage /p $MsixOut
        if ($LASTEXITCODE -ne 0) {
            throw "makeappx.exe failed with exit code $LASTEXITCODE"
        }

        if ($SignMsix) {
            $SignToolExe = Join-Path (Split-Path -Parent $MakeAppxExe) "signtool.exe"
            if (-not (Test-Path $SignToolExe)) {
                throw "signtool.exe not found next to makeappx.exe ($SignToolExe)."
            }
            Write-Host "==> Signing MSIX with a temporary self-signed dev certificate for local testing..." -ForegroundColor Yellow
            $Cert = New-SelfSignedCertificate `
                -Type Custom `
                -Subject $MsixPublisher `
                -KeyUsage DigitalSignature `
                -FriendlyName "MePDF Local Test Cert" `
                -CertStoreLocation "Cert:\CurrentUser\My" `
                -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
            $TempPfx = Join-Path $MsixStage "mepdf_dev_test.pfx"
            $PfxPwd = ConvertTo-SecureString -String "MePDFDevTest!" -Force -AsPlainText
            Export-PfxCertificate -Cert $Cert -FilePath $TempPfx -Password $PfxPwd | Out-Null
            & $SignToolExe sign /fd SHA256 /f $TempPfx /p "MePDFDevTest!" $MsixOut
            if ($LASTEXITCODE -ne 0) {
                throw "signtool.exe failed with exit code $LASTEXITCODE"
            }
            Remove-Item "Cert:\CurrentUser\My\$($Cert.Thumbprint)" -ErrorAction SilentlyContinue
        }

        Remove-Item $MsixStage -Recurse -Force -ErrorAction SilentlyContinue
    } else {
        Write-Warning "Windows SDK makeappx.exe was not found locally. Skipping MePDF-$Version-win64.msix."
    }
}

Write-Host "==> Done! Installers available in: $InstallersDir" -ForegroundColor Green
Get-ChildItem $InstallersDir | ForEach-Object { Write-Host " - $($_.Name) ($([math]::Round($_.Length / 1MB, 2)) MB)" }
