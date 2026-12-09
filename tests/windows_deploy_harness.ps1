$global:Current = $true
$global:Backup = $false
$global:NewApp = $false
function global:docker {
    $global:LASTEXITCODE = 0
    $line = $args -join ' '
    Add-Content -LiteralPath $env:TEST_LOG -Value $line
    if ($args[0] -eq 'container' -and $args[1] -eq 'inspect') {
        $exists = if ($args[2] -eq 'hw6-meals') { $global:Current } else { $global:Backup }
        if (-not $exists) { $global:LASTEXITCODE = 1 }
    } elseif ($args[0] -eq 'inspect') {
        if ($args -contains '--format') { '1111111111111111111111111111111111111111' }
        elseif ($args[1] -ne 'hw6-meals' -and $env:FAIL_STAGE -ne 'bad-image') { '{"Config":{"Labels":{"org.opencontainers.image.revision":"2222222222222222222222222222222222222222"}}}' }
        else { '{"Config":{"Labels":{"org.opencontainers.image.revision":"1111111111111111111111111111111111111111"}}}' }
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
& $env:TEST_DEPLOY_SCRIPT -Image 'ghcr.io/magicjoy/hw6:2222222222222222222222222222222222222222' `
  -Version '2222222222222222222222222222222222222222' -EnvFile $env:TEST_ENV_FILE -Port 8002 @extra
