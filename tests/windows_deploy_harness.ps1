$global:Current = $true
$global:Backup = $false
$global:NewApp = $false
$id1 = 'sha256:' + ('1' * 64)
$id2 = 'sha256:' + ('2' * 64)
$id3 = 'sha256:' + ('3' * 64)
$id4 = 'sha256:' + ('4' * 64)
$id5 = 'sha256:' + ('5' * 64)
$id6 = 'sha256:' + ('6' * 64)
$repository = $env:TEST_IMAGE_REPOSITORY
if ($env:FAIL_STAGE -eq 'initial') { $global:Current = $false }
if ($env:FAIL_STAGE -eq 'retention-rerun') {
    $stateDir = Join-Path (Split-Path -Parent $env:TEST_ENV_FILE) 'data'
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    @{current=$id2;previous=$id1} | ConvertTo-Json | Set-Content (Join-Path $stateDir 'retained-images.json')
}
if ($env:FAIL_STAGE -eq 'rerun-corrupt') {
    $stateDir = Join-Path (Split-Path -Parent $env:TEST_ENV_FILE) 'data'
    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    Set-Content (Join-Path $stateDir 'retained-images.json') '{broken'
}
function global:docker {
    $global:LASTEXITCODE = 0
    $line = $args -join ' '
    Add-Content -LiteralPath $env:TEST_LOG -Value $line
    if ($args[0] -eq 'container' -and $args[1] -eq 'inspect') {
        $exists = if ($args[2] -eq 'hw6-meals') { $global:Current } else { $global:Backup }
        if (-not $exists) { $global:LASTEXITCODE = 1 }
    } elseif ($args[0] -eq 'image' -and $args[1] -eq 'ls') {
        if ($env:FAIL_STAGE -eq 'list-images') { $global:LASTEXITCODE=1; return }
        @($id1,$id2,$id3,$id4,$id5,$id6)
    } elseif ($args[0] -eq 'image' -and $args[1] -eq 'inspect') {
        $candidate = [string]$args[2]
        $digit = $candidate.Substring(7,1)
        $tags = @("${repository}:" + ($digit * 40))
        if ($candidate -eq $id3) { $tags += 'other-project:shared' }
        if ($candidate -eq $id6) { $tags = @("${repository}:review") }
        $source = if ($candidate -eq $id4) { 'https://github.com/other/project' } else { 'https://github.com/magicjoy/HW6' }
        @(@{Id=$candidate; RepoTags=$tags; Created="2026-12-0${digit}T00:00:00Z";
            Config=@{Labels=@{'org.opencontainers.image.source'=$source}}}) | ConvertTo-Json -Depth 5 -Compress
    } elseif ($args[0] -eq 'container' -and $args[1] -eq 'ls') {
        if ($args -contains "ancestor=$id5") { 'unrelated-running-or-stopped-container' }
    } elseif ($args[0] -eq 'image' -and $args[1] -eq 'rm') {
        if ($env:FAIL_STAGE -eq 'remove-image') { $global:LASTEXITCODE=1; return }
    } elseif ($args[0] -eq 'inspect') {
        if ($args -contains '--format') { '1111111111111111111111111111111111111111' }
        elseif ($args[1] -ne 'hw6-meals' -and $env:FAIL_STAGE -ne 'bad-image') { '{"Config":{"Labels":{"org.opencontainers.image.revision":"2222222222222222222222222222222222222222"}}}' }
        else {
            $currentId = if ($global:NewApp -or $env:FAIL_STAGE -in @('retention-rerun','rerun-unknown','rerun-corrupt')) { $id2 } else { $id1 }
            @{Image=$currentId;Config=@{Labels=@{'org.opencontainers.image.revision'='1111111111111111111111111111111111111111'}}} | ConvertTo-Json -Depth 4 -Compress
        }
    } elseif ($args[0] -eq 'rename' -and $args[1] -eq 'hw6-meals') {
        if ($env:FAIL_STAGE -eq 'rename') { $global:LASTEXITCODE = 1; return }
        $global:Current = $false; $global:Backup = $true
    } elseif ($args[0] -eq 'rename') {
        $global:Current = $true; $global:Backup = $false; $global:NewApp = $false
    } elseif ($args[0] -eq 'run') {
        if ($env:FAIL_STAGE -eq 'run') { $global:LASTEXITCODE = 1; return }
        $global:Current = $true; $global:NewApp = $true
        'mock-container-id'
    } elseif ($args[0] -eq 'exec') {
        if ($global:NewApp -and $env:FAIL_STAGE -eq 'health') { $global:LASTEXITCODE = 1 }
    } elseif ($args[0] -eq 'rm' -and $args[1] -eq '-f') {
        $global:Current = $false
    } elseif ($args[0] -eq 'rm') {
        $global:Backup = $false
    } elseif ($args[0] -eq 'start') {
        $global:Current = $true
    }
}
function global:Start-Sleep {}
$extra=@{}
if ($env:USE_LOADED -eq '1') { $extra.UseLoadedImage=$true }
& $env:TEST_DEPLOY_SCRIPT -Image "${repository}:2222222222222222222222222222222222222222" `
  -Version '2222222222222222222222222222222222222222' -EnvFile $env:TEST_ENV_FILE -Port 8002 @extra
