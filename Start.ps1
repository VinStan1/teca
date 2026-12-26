param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
if(!(Test-Path .env)){throw 'Esegui Setup.ps1 prima di avviare Teca.'}
$port=(Get-Content .env -Encoding UTF8 | Select-String '^TECA_PORT=').ToString().Split('=')[1]
$url="http://127.0.0.1:$port"
function Test-TecaHealth {
    try {return (Invoke-RestMethod "$url/api/v1/health" -TimeoutSec 3).app -eq 'Teca'} catch {return $false}
}
if(!(Test-TecaHealth)){
    . .\Network.ps1
    $lanSetting=Get-Content .env -Encoding UTF8 | Select-String '^TECA_LAN_IP='
    if($lanSetting){
        $env:TECA_LAN_IP=Get-TecaPrivateAddress $lanSetting.ToString().Split('=')[1].Trim("'")
    }else{$env:TECA_LAN_IP='127.0.0.1'}
    $client=New-Object Net.Sockets.TcpClient
    try{$client.Connect('127.0.0.1',[int]$port)}catch{}
    $busy=$client.Connected
    $client.Dispose()
    if($busy){throw "Porta $port occupata. Attendi oppure configura una porta libera con Setup.ps1 -Port 8732."}
    $source=(Get-Content .env -Encoding UTF8 | Select-String '^TECA_SOURCE=').ToString().Substring(12).Trim("'")
    if(!(Test-Path -LiteralPath $source -PathType Container)){
        Write-Warning 'Sorgente non disponibile. Avvio con gli originali gestiti.'
        $env:TECA_SOURCE=Join-Path $env:LOCALAPPDATA 'Teca-Vuota'
        [IO.Directory]::CreateDirectory($env:TECA_SOURCE) | Out-Null
        $env:TECA_SOURCE=$env:TECA_SOURCE.Replace('\','/')
    }
    docker compose up -d --wait --no-build --pull never
    if($LASTEXITCODE){throw 'Avvia Docker Desktop. Se manca la build, esegui Setup.ps1.'}
}
if(!(Test-TecaHealth)){throw 'Teca non risponde. Esegui docker compose logs teca.'}
Write-Host $url
if(!$NoBrowser){Start-Process $url}
