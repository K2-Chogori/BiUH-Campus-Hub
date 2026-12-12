$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$cards=Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled = True' | Where-Object { $_.DefaultIPGateway }
$all=Get-CimInstance Win32_NetworkAdapter -Filter 'NetEnabled = True'
$items=foreach($card in $cards){
    $nic=$all | Where-Object InterfaceIndex -eq $card.InterfaceIndex | Select-Object -First 1
    $kind='unknown'
    $ssid=''
    if($nic.PhysicalAdapter -and $nic.Name -notmatch 'Virtual|Tunnel|VPN|VMware|TAP-|Wi-Fi Direct'){
        if($nic.AdapterTypeID -eq 9 -or $nic.Name -match 'Wireless|Wi-Fi|802.11|WLAN'){
            $kind='wifi'
            $lines=netsh.exe wlan show interfaces
            $names=@($lines | ForEach-Object { if($_ -match '^\s*SSID\s*:\s*(.+?)\s*$'){$Matches[1]} })
            if($names.Count -eq 1 -and ($lines -match ([regex]::Escape($nic.GUID.Trim('{}'))))){$ssid=$names[0]}
        } elseif($nic.AdapterTypeID -eq 0){$kind='ethernet'}
    }
    [PSCustomObject]@{idx=$card.InterfaceIndex;kind=$kind;ssid=$ssid;campus=($card.DNSDomain -eq 'hibiuh.edu.cn')
        ip=($card.IPAddress | Where-Object {$_ -match '^\d+\.'} | Select-Object -First 1)
        dns=($card.DNSServerSearchOrder | Where-Object {$_ -match '^\d+\.'} | Select-Object -First 1)
        key=($nic.GUID+'|'+$card.DefaultIPGateway[0])}
}
ConvertTo-Json -Compress -InputObject @($items)
