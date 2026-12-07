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

function Get-Assets {
    $page = 1
    do {
        $rows = @((Run-Gh api "repos/$Repo/releases/$script:ReleaseId/assets?per_page=100&page=$page" | Out-String) | ConvertFrom-Json)
        foreach ($row in $rows) { if ($null -ne $row) { $row } }
        $page++
    } while ($rows.Count -eq 100)
}
function Find-VerifiedAsset($rows,$hash,$length) {
    $rows | Where-Object { $_.state -eq 'uploaded' -and [long]$_.size -eq $length -and $_.digest -eq "sha256:$hash" } | Select-Object -First 1
}
function Send-IPA($item,$hash,$asset) {
    $response = [IO.Path]::GetTempFileName()
    try {
        for ($attempt=1; $attempt -le 4; $attempt++) {
            $rows = @(Get-Assets)
            if (Find-VerifiedAsset $rows $hash $item.Length) { return }
            $collision = $rows | Where-Object { $_.name -eq $asset } | Select-Object -First 1
            if ($collision) {
                if ($collision.state -eq 'starter' -and [long]$collision.size -eq 0) {
                    # Only remove an empty failed upload with our exact content-addressed name.
                    Run-Gh api --method DELETE "repos/$Repo/releases/assets/$($collision.id)" | Out-Null
                } else { throw 'Asset name already exists but checksum could not be verified; no overwrite performed.' }
            }
            if ((Get-Item -LiteralPath $item.FullName).Length -ne $item.Length -or (Get-Item -LiteralPath $item.FullName).LastWriteTimeUtc -ne $item.LastWriteTimeUtc) { throw 'File changed since validation.' }
            Write-Host "Uploading $($item.Name) | attempt $attempt/4" -ForegroundColor Cyan
            # Stream the original file. The token is passed only on stdin, never in command-line arguments.
            $url = "https://uploads.github.com/repos/$Repo/releases/$script:ReleaseId/assets?name=$asset"
            $config = 'header = "Authorization: Bearer '+$script:Token+'"'
            $code = $config | & curl.exe --config - --request POST --upload-file $item.FullName --header 'Content-Type: application/octet-stream' --connect-timeout 30 --speed-limit 1024 --speed-time 120 --progress-bar --output $response --write-out '%{http_code}' $url
            $curlExit = $LASTEXITCODE
            $rows = @(Get-Assets)
            if (Find-VerifiedAsset $rows $hash $item.Length) { return }
            if ($code -match '^(401|403|404|413|422)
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
    Write-Host 'Ufuq IPA Uploader v1.2 | ufuq-official/ipa' -ForegroundColor Cyan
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
    $script:ReleaseId = $release.id
    if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { throw 'Windows curl.exe is required. Update Windows or install official curl.' }
    $script:Token = (Run-Gh auth token --hostname github.com | Out-String).Trim()
    if ($script:Token -notmatch '^[A-Za-z0-9_]+$') { throw 'Unable to read GitHub CLI authentication safely.' }
    $ok=0; $failed=0
    foreach ($file in $Files) {
        try {
            $item=Get-Item -LiteralPath $file
            if ($item.PSIsContainer -or $item.Extension -ne '.ipa' -or $item.Length -eq 0) { throw 'Invalid or empty IPA file.' }
            if ($item.Length -ge 2GB) { throw 'GitHub requires each file to be smaller than 2 GiB (2147483648 bytes).' }
            Write-Host "Checking $($item.Name) ($([math]::Round($item.Length/1MB,1)) MiB)" -ForegroundColor Cyan
            try {
                $zip=[IO.Compression.ZipFile]::OpenRead($item.FullName)
                try {
                    if (-not ($zip.Entries | Where-Object { $_.FullName -match '^Payload/[^/]+\.app/Info\.plist$' } | Select-Object -First 1)) { throw 'No iOS application Info.plist in archive.' }
                } finally { $zip.Dispose() }
            } catch { throw "Invalid or incomplete IPA archive: $($_.Exception.Message)" }
            $hash=(Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            $asset="ufuq-$hash.ipa"
            Send-IPA $item $hash $asset
            Write-Host "VERIFIED: $($item.Name)" -ForegroundColor Green
            $ok++
        } catch {
            $failed++
            Write-Host "FAILED: $file - $($_.Exception.Message)" -ForegroundColor Red
        }
    }
    $script:Token=$null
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
 -and $curlExit -eq 0) { throw "GitHub rejected upload (HTTP $code). Check permissions, size or asset conflict." }
            if ($attempt -lt 4) {
                $delay = 10 * $attempt
                Write-Host "Upload not verified (HTTP $code, curl $curlExit). Retrying in $delay seconds." -ForegroundColor Yellow
                Start-Sleep -Seconds $delay
            }
        }
        throw 'Upload not verified after four attempts. Re-run to retry; verified files will be skipped.'
    } finally { Remove-Item -LiteralPath $response -ErrorAction SilentlyContinue }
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
    Write-Host 'Ufuq IPA Uploader v1.2 | ufuq-official/ipa' -ForegroundColor Cyan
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
