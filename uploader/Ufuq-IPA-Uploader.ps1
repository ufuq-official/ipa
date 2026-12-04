param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Files)
$ErrorActionPreference = 'Stop'
$Repo = 'ufuq-official/ipa'
$Tag = 'initial'
$Source = 'https://raw.githubusercontent.com/ufuq-official/ipa/main/repo.json'
$env:GH_PROMPT_DISABLED = '0'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Find-Gh {
    $cmd = Get-Command gh.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @("$env:ProgramFiles\GitHub CLI\gh.exe","$env:LOCALAPPDATA\Programs\GitHub CLI\gh.exe")) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    return $null
}
function Run-Gh {
    & $script:Gh @args
    if ($LASTEXITCODE -ne 0) { throw "GitHub CLI failed (exit $LASTEXITCODE)." }
}
function Select-IPA {
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = 'Ufuq IPA Uploader - Select IPA files'
    $dialog.Filter = 'iOS application (*.ipa)|*.ipa'
    $dialog.Multiselect = $true
    try {
        if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
            return $dialog.FileNames
        }
    } finally { $dialog.Dispose() }
}
try {
    $Host.UI.RawUI.WindowTitle = 'Ufuq IPA Uploader'
    Write-Host 'Ufuq IPA Uploader v1.1 | ufuq-official/ipa' -ForegroundColor Cyan
    if (-not $Files) { $Files = @(Select-IPA) }
    if (-not $Files) { Write-Host 'No files selected.'; exit 0 }
    $confirm = [System.Windows.Forms.MessageBox]::Show("These IPA files will be published publicly on GitHub. Continue only if you are authorized to distribute every selected file.","Confirm publication",'YesNo','Warning')
    if ($confirm -ne [System.Windows.Forms.DialogResult]::Yes) { exit 0 }
    $script:Gh = Find-Gh
    if (-not $script:Gh) {
        Write-Host 'Installing official GitHub CLI...' -ForegroundColor Yellow
        if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
            & winget.exe install --id GitHub.cli --exact --source winget --accept-package-agreements --accept-source-agreements
        }
        $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')+';'+$env:Path
        $script:Gh = Find-Gh
        if (-not $script:Gh) {
            Start-Process 'https://github.com/cli/cli/releases/latest'
            throw 'Install the official Windows GitHub CLI MSI, then reopen this uploader.'
        }
    }
    & $script:Gh auth status --hostname github.com
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Sign in using the official GitHub browser page.' -ForegroundColor Yellow
        Run-Gh auth login --hostname github.com --web --git-protocol https
    }
    # Fetch JSON using single endpoint arguments; avoid PowerShell comma splitting.
    Write-Host 'Checking repository access...' -ForegroundColor Cyan
    $repoInfo = (Run-Gh api "repos/$Repo" | Out-String) | ConvertFrom-Json
    if ($repoInfo.permissions.push -ne $true) { throw "This GitHub account cannot publish to $Repo. Switch to your authorized account using gh auth switch." }
    Write-Host 'Reading release information...' -ForegroundColor Cyan
    $release = (Run-Gh api "repos/$Repo/releases/tags/$Tag" | Out-String) | ConvertFrom-Json
    if ($release.draft) { throw 'The target release is a draft.' }
    $existingNames = @($release.assets | ForEach-Object { $_.name })
    $digestLines = @($release.assets | ForEach-Object { $_.digest } | Where-Object { $_ })
    $temp = Join-Path ([System.IO.Path]::GetTempPath()) ("ufuq-ipa-"+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $temp | Out-Null
    $ok=0; $failed=0
    try {
        foreach ($file in $Files) {
            try {
                $item=Get-Item -LiteralPath $file
                if ($item.PSIsContainer -or $item.Extension -ne '.ipa' -or $item.Length -ge 2GB -or $item.Length -eq 0) { throw 'Invalid IPA file or size exceeds GitHub release limit.' }
                $zip=[IO.Compression.ZipFile]::OpenRead($item.FullName)
                try {
                    if (-not ($zip.Entries | Where-Object { $_.FullName -match '^Payload/[^/]+\.app/Info\.plist$' } | Select-Object -First 1)) { throw 'No iOS application Info.plist in archive.' }
                } finally { $zip.Dispose() }
                $hash=(Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
                $asset="ufuq-$hash.ipa"
                if ($existingNames -contains $asset -or $digestLines -contains "sha256:$hash") {
                    Write-Host "Already uploaded: $($item.Name)" -ForegroundColor Green
                    $ok++; continue
                }
                $stage=Join-Path $temp $asset
                Copy-Item -LiteralPath $item.FullName -Destination $stage
                if ((Get-FileHash -LiteralPath $stage -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hash) { throw 'File changed during staging.' }
                try {
                    Write-Host "Uploading: $($item.Name)" -ForegroundColor Cyan
                    Run-Gh release upload $Tag $stage --repo $Repo
                    $existingNames += $asset
                    $digestLines += "sha256:$hash"
                    $ok++
                } finally { Remove-Item -LiteralPath $stage -ErrorAction SilentlyContinue }
            } catch {
                $failed++
                Write-Host "FAILED: $file - $_" -ForegroundColor Red
            }
        }
    } finally { Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue }
    Write-Host "Uploaded or already present: $ok; Failed: $failed"
    if ($ok -gt 0) {
        Write-Host 'Requesting source and icon synchronization...' -ForegroundColor Cyan
        Run-Gh workflow run sync-catalog.yml --ref main --repo $Repo
        Write-Host 'Sync requested. Check Actions for completion before refreshing KSign / ESign.' -ForegroundColor Green
        Write-Host "Source: $Source"
        Start-Process "https://github.com/$Repo/actions/workflows/sync-catalog.yml"
    }
    if ($failed -gt 0) { exit 1 }
} catch {
    Write-Host "ERROR: $_" -ForegroundColor Red
    exit 1
}
