# Only replace the action on the user's existing interactive reconnect task.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidateSet('Install','Restore')][string]$Mode,
      [switch]$Agree)
$ErrorActionPreference='Stop'
$name='BiUH Auto Reconnect'
$hub=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python=Join-Path $hub '.venv\Scripts\python.exe'
$pythonw=Join-Path $hub '.venv\Scripts\pythonw.exe'
$entry=Join-Path $hub 'recovery_worker.py'
$argLine='"'+$entry+'"'
function Get-ReconnectTask { Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction Stop }
function Stop-ReconnectTask {
    Stop-ScheduledTask -TaskName $name -TaskPath '\'
    for($i=0;$i -lt 18;$i++){
        if((Get-ReconnectTask).State -ne 'Running'){return}
        Start-Sleep -Milliseconds 500
    }
    throw 'The previous task has not exited.'
}
function Set-ReconnectAction($target) {
    Set-ScheduledTask -TaskName $name -TaskPath '\' -Action $target | Out-Null
    $actual=(Get-ReconnectTask).Actions[0]
    if($actual.Execute -ne $target.Execute -or $actual.Arguments -ne $target.Arguments -or $actual.WorkingDirectory -ne $target.WorkingDirectory){throw 'Action mismatch.'}
}
Push-Location -LiteralPath $hub
try{
    $task=Get-ReconnectTask
    if($task.Actions.Count -ne 1 -or $task.Principal.LogonType -ne 'Interactive' -or $task.Principal.RunLevel -ne 'Limited' -or $task.State -eq 'Disabled'){throw 'Unexpected task type or state.'}
    $old=$task.Actions[0]
    $homeDir=& $python -c "from src.managed import HOME; print(HOME)"
    if($LASTEXITCODE -ne 0 -or !$homeDir){throw 'Missing Hub environment.'}
    $backup=Join-Path $homeDir 'before-hub.xml'
    $control=Join-Path $homeDir 'control.json'
    $status=Join-Path $homeDir 'status.json'
    if($Mode -eq 'Install'){
        if(!$Agree){throw 'User acceptance of the BiUH IT Code of Practice and installation consent required.'}
        if($old.Arguments -ne ('"'+(Join-Path $old.WorkingDirectory 'reconnect.py')+'"') -or (Split-Path $old.Execute -Leaf) -ne 'pythonw.exe'){throw 'Not the original reconnect action.'}
        if((Test-Path -LiteralPath $control) -or !(Test-Path -LiteralPath $pythonw) -or !(Test-Path -LiteralPath $entry)){throw 'Already configured or missing worker.'}
        & $python -c "from src.settings import Settings;assert Settings().secret('campus')"
        if($LASTEXITCODE -ne 0){throw 'Save a campus account in Hub Settings first.'}
        New-Item -ItemType Directory -Force -Path $homeDir | Out-Null
        Export-ScheduledTask -TaskName $name -TaskPath '\' | Set-Content -Encoding Unicode -LiteralPath $backup
        $next=New-ScheduledTaskAction -Execute $pythonw -Argument $argLine -WorkingDirectory $hub
    }else{
        if($old.Execute -ne $pythonw -or $old.Arguments -ne $argLine){throw 'This copy of Hub does not own the task.'}
        $xml=[xml](Get-Content -LiteralPath $backup -Raw)
        $saved=$xml.Task.Actions.Exec
        if($saved.Arguments -ne ('"'+(Join-Path $saved.WorkingDirectory 'reconnect.py')+'"') -or !(Test-Path -LiteralPath (Join-Path $saved.WorkingDirectory 'reconnect.py'))){throw 'Invalid rollback action.'}
        $next=New-ScheduledTaskAction -Execute $saved.Command -Argument $saved.Arguments -WorkingDirectory $saved.WorkingDirectory
    }
    $prior=New-ScheduledTaskAction -Execute $old.Execute -Argument $old.Arguments -WorkingDirectory $old.WorkingDirectory
    $changed=$false
    try{
        if($Mode -eq 'Install'){
            & $python -c "from src.managed import Background;b=Background();b.watch(False);b.watch(True)"
            if($LASTEXITCODE -ne 0){throw 'Cannot initialize control.'}
        }
        # Updating an action does not replace an already running instance.
        Set-ReconnectAction $next
        $changed=$true
        Stop-ReconnectTask
        $started=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        Start-ScheduledTask -TaskName $name -TaskPath '\'
        if($Mode -eq 'Install'){
            $ready=$false
            for($i=0;$i -lt 65;$i++){
                Start-Sleep -Seconds 1
                if(!(Test-Path -LiteralPath $status)){continue}
                $s=Get-Content -LiteralPath $status -Encoding UTF8 -Raw | ConvertFrom-Json
                if($s.heartbeat -ge $started -and !$s.busy -and $s.state -ne 'Unchecked' -and $s.monitoring -and !$s.armed -and (Get-Process -Id $s.pid -ErrorAction SilentlyContinue)){
                    Write-Output "Read-only check $($s.network) $($s.state) $($s.last)"
                    $ready=$true
                    break
                }
            }
            if(!$ready -or $s.state -ne 'Online'){throw 'Read-only verification failed.'}
            & $python -c "from src.managed import Background,Settings;b=Background();b.settings=Settings();assert b.settings.secret('campus');b.arm(True)"
            if($LASTEXITCODE -ne 0){throw 'Cannot arm worker.'}
            Start-Sleep -Seconds 4
            & $python -c "from src.managed import Background;s=Background().snapshot();assert s['armed'] and s['monitoring'] and s['vault']"
            if($LASTEXITCODE -ne 0){throw 'Worker did not confirm activation.'}
        }
        Start-Sleep -Seconds 2
        if((Get-ReconnectTask).State -ne 'Running'){throw 'Task is not running.'}
        if($Mode -eq 'Restore' -and (Test-Path -LiteralPath $control)){Remove-Item -LiteralPath $control}
        Write-Output "$Mode verified. Task is running."
    }catch{
        if($changed){
            Set-ReconnectAction $prior
            Stop-ReconnectTask
            Start-ScheduledTask -TaskName $name -TaskPath '\'
        }
        if($Mode -eq 'Install' -and (Test-Path -LiteralPath $control)){Remove-Item -LiteralPath $control}
        throw
    }
}finally{Pop-Location}
