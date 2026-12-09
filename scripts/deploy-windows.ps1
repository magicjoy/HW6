param(
    [Parameter(Mandatory=$true)][string]$Image,
    [Parameter(Mandatory=$true)][string]$Version,
    [Parameter(Mandatory=$true)][string]$EnvFile,
    [int]$Port = 8000,
    [switch]$UseLoadedImage
)
$ErrorActionPreference = 'Stop'
if ($Image -notmatch '^(ghcr\.io/[a-z0-9._/-]+|hw6-meals):[a-f0-9]{40}$' -or
    $Version -notmatch '^[a-f0-9]{40}$' -or -not $Image.EndsWith(":$Version")) {
    throw 'Expected an immutable image matching the commit SHA.'
}
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Invalid local port.' }
if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) { throw 'Runtime .env file is missing.' }
$EnvFile = (Resolve-Path -LiteralPath $EnvFile).Path
$lockDir = Join-Path (Split-Path -Parent $EnvFile) 'data'
[System.IO.Directory]::CreateDirectory($lockDir) | Out-Null
$lock = [System.IO.File]::Open((Join-Path $lockDir 'deploy.lock'), 'OpenOrCreate', 'ReadWrite', 'None')

function Invoke-Docker {
    param([string[]]$Arguments)
    $output = & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker $($Arguments[0]) failed (exit $LASTEXITCODE)." }
    return $output
}
function Test-Container {
    param([string]$Name)
    try {
        & docker container inspect $Name 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}
function Test-Health {
    param([string]$Expected)
    $code = @'
import json,os,urllib.request
with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3) as r:
    d=json.load(r)
assert d['status']=='ok' and d['version']==os.environ['EXPECTED_VERSION']
'@
    try {
        Invoke-Docker -Arguments @('exec','-e',"EXPECTED_VERSION=$Expected",'hw6-meals','python','-c',$code) | Out-Null
        return $true
    } catch { return $false }
}

function Remove-OldDeploymentImages {
    param([string]$CurrentId, [string]$PreviousId)
    # Only remove project-owned immutable tags in the repository being deployed.
    # Never prune globally, force image deletion, or touch caches/volumes.
    try {
        $idPattern = '^sha256:[a-f0-9]{64}$'
        if ($CurrentId -notmatch $idPattern) { throw 'Current image ID could not be verified.' }
        $statePath = Join-Path $lockDir 'retained-images.json'
        if (-not $PreviousId -or $PreviousId -eq $CurrentId) {
            $PreviousId = ''
            if (Test-Path -LiteralPath $statePath -PathType Leaf) {
                $retained = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
                if ($retained.current -eq $CurrentId -and $retained.previous -is [string] -and
                    $retained.previous -match $idPattern -and $retained.previous -ne $CurrentId) {
                    $PreviousId = $retained.previous
                }
            }
        }
        if ($PreviousId -and $PreviousId -notmatch $idPattern) { throw 'Previous image ID could not be verified.' }
        @{current=$CurrentId;previous=$PreviousId} | ConvertTo-Json |
            Set-Content -LiteralPath $statePath -Encoding UTF8
        if (-not $PreviousId) {
            Write-Output 'Image cleanup deferred until a distinct previous deployment is known.'
            return
        }
        $repository = $Image.Substring(0, $Image.LastIndexOf(':'))
        $tagPattern = '^' + [regex]::Escape($repository) + ':[a-f0-9]{40}$'
        $imageIds = @(Invoke-Docker -Arguments @('image','ls','--quiet','--no-trunc','--filter',"reference=${repository}:*") |
            Sort-Object -Unique)
        foreach ($imageId in $imageIds) {
            if ($imageId -eq $CurrentId -or $imageId -eq $PreviousId) { continue }
            if ($imageId -notmatch $idPattern) { throw 'Unexpected image ID in cleanup inventory.' }
            $candidate = @(((Invoke-Docker -Arguments @('image','inspect',$imageId)) -join [Environment]::NewLine) | ConvertFrom-Json)[0]
            if ($candidate.Id -ne $imageId -or
                $candidate.Config.Labels.'org.opencontainers.image.source' -ne 'https://github.com/magicjoy/HW6') { continue }
            $tags = @($candidate.RepoTags | Where-Object { $_ -is [string] -and $_ -match $tagPattern })
            if (-not $tags.Count) { continue }
            # Includes stopped containers, and protects shared/descendant use too.
            $users = @(Invoke-Docker -Arguments @('container','ls','--all','--quiet','--filter',"ancestor=$imageId"))
            if ($users.Count) { continue }
            foreach ($tag in $tags) {
                try {
                    Invoke-Docker -Arguments @('image','rm',$tag) | Out-Null
                    Write-Output "Removed old deployment tag $tag"
                } catch {
                    Write-Warning "Image cleanup skipped $tag; the verified app remains running."
                }
            }
        }
    } catch {
        Write-Warning 'Image cleanup could not complete; the verified app remains running.'
    }
}

$previous = $false
$previousImageId = ''
$stage = 'untouched'
try {
    if ($UseLoadedImage) {
        $loaded = ((Invoke-Docker -Arguments @('inspect',$Image)) -join [Environment]::NewLine) | ConvertFrom-Json
        if ($loaded[0].Config.Labels.'org.opencontainers.image.revision' -ne $Version) {
            throw 'Loaded image revision does not match the expected commit.'
        }
    } else {
        Invoke-Docker -Arguments @('pull',$Image) | Out-Null
    }
    Invoke-Docker -Arguments @('volume','create','hw6-meal-data') | Out-Null
    if (Test-Container 'hw6-meals') {
        if (Test-Container 'hw6-meals-previous') { throw 'Recovery container already exists. Inspect it before retrying.' }
        $inspection = ((Invoke-Docker -Arguments @('inspect','hw6-meals')) -join [Environment]::NewLine) | ConvertFrom-Json
        $previousVersion = $inspection[0].Config.Labels.'org.opencontainers.image.revision'
        $previousImageId = $inspection[0].Image
        $previous = $true
        $stage = 'stopping'
        Invoke-Docker -Arguments @('stop','--time','20','hw6-meals') | Out-Null
        $stage = 'stopped'
        Invoke-Docker -Arguments @('rename','hw6-meals','hw6-meals-previous') | Out-Null
        $stage = 'renamed'
    }
    $stage = 'replacing'
    Invoke-Docker -Arguments @('run','-d','--name','hw6-meals','--restart','unless-stopped','--init',
        '-p',"127.0.0.1:${Port}:8000",'--read-only','--tmpfs','/tmp:rw,noexec,nosuid,size=32m',
        '--cap-drop','ALL','--security-opt','no-new-privileges:true','--env-file',$EnvFile,
        '-e','DATA_DIR=/data','-e','HOST=0.0.0.0','-e','PORT=8000','-e',"APP_VERSION=$Version",
        '-v','hw6-meal-data:/data',$Image) | Out-Null
    $healthy = $false
    for ($i=0; $i -lt 30; $i++) {
        if (Test-Health $Version) { $healthy=$true; break }
        Start-Sleep -Seconds 2
    }
    if (-not $healthy) { throw 'New deployment failed health/version verification.' }
    # Once verified, cleanup errors must not tear down the healthy replacement.
    $stage = 'verified'
    if ($previous) { Invoke-Docker -Arguments @('rm','hw6-meals-previous') | Out-Null }
    # Cleanup is best effort and happens only after the replacement is verified.
    try {
        $currentInspection = ((Invoke-Docker -Arguments @('inspect','hw6-meals')) -join [Environment]::NewLine) | ConvertFrom-Json
        Remove-OldDeploymentImages -CurrentId $currentInspection[0].Image -PreviousId $previousImageId
    } catch {
        Write-Warning 'Could not inspect the current image for cleanup; the verified app remains running.'
    }
    Write-Output "Deployed and verified $Version on http://127.0.0.1:$Port"
} catch {
    $failure = $_
    if ($stage -ne 'untouched' -and $stage -ne 'verified') {
        if ($stage -eq 'replacing') {
            try { Invoke-Docker -Arguments @('rm','-f','hw6-meals') | Out-Null } catch {}
        }
        if ($previous) {
            if ($stage -eq 'renamed' -or $stage -eq 'replacing') {
                Invoke-Docker -Arguments @('rename','hw6-meals-previous','hw6-meals') | Out-Null
            }
            Invoke-Docker -Arguments @('start','hw6-meals') | Out-Null
            $recovered=$false
            for ($i=0; $i -lt 15; $i++) {
                if (Test-Health $previousVersion) { $recovered=$true; break }
                Start-Sleep -Seconds 2
            }
            if ($recovered) { Write-Output "Rolled back to $previousVersion" }
            else { Write-Warning 'Previous container started but health check failed.' }
        }
    }
    throw $failure
} finally {
    $lock.Dispose()
}
