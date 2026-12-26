function Get-TecaPrivateAddress([string]$Requested) {
    if($Requested -eq '127.0.0.1'){return '127.0.0.1'}
    try {
        $addresses=@(Get-NetIPConfiguration -ErrorAction Stop | Where-Object {
            $_.IPv4DefaultGateway -and $_.NetProfile.NetworkCategory -eq 'Private'
        } | ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object {
            $_ -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)'
        })
        if($Requested -and $Requested -in $addresses){return $Requested}
        if(!$Requested -and $addresses.Count -eq 1){return $addresses[0]}
    } catch { Write-Warning 'Impossibile controllare il profilo di rete Windows.' }
    Write-Warning 'IP privato non disponibile. Avvio Teca solo sul PC.'
    return '127.0.0.1'
}
