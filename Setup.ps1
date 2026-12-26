param([string]$Source,[string]$Data,[string]$Backups,[int]$Port=0,[string]$SourceId,[string]$LanIP)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
. .\Network.ps1
if(-not (Get-Command docker -ErrorAction SilentlyContinue)){throw 'Installa Docker Desktop per Windows, attiva i container Linux e riprova.'}
docker compose version
if($LASTEXITCODE){throw 'Serve Docker Compose v2. Aggiorna Docker Desktop.'}
if((docker info --format '{{.OSType}}') -ne 'linux'){throw 'Avvia Docker Desktop in modalita container Linux.'}
$config=@{}
if(Test-Path -LiteralPath .env){
    Get-Content -LiteralPath .env -Encoding UTF8 | ForEach-Object {
        if($_ -match '^(\w+)=(.*)$'){$config[$matches[1]]=$matches[2].Trim("'")}
    }
}
if(!$Source){$Source=$config.TECA_SOURCE}
if(!$Data){$Data=$config.TECA_DATA}
if(!$Backups){$Backups=$config.TECA_BACK}
if(!$SourceId){$SourceId=$config.TECA_SOURCE_ID}
if(!$SourceId){$SourceId='primary'}
if(!$Port){$Port=[int]$config.TECA_PORT}
if(!$Port){$Port=8731}
if(!$LanIP){$LanIP=$config.TECA_LAN_IP}
$LanIP=Get-TecaPrivateAddress $LanIP
if(!$Data){$Data=Join-Path $env:LOCALAPPDATA 'Teca'}
if(!$Backups){$Backups=Join-Path $env:LOCALAPPDATA 'Teca-Backup'}
if(!$Source){$Source=Join-Path (Split-Path $PSScriptRoot -Parent) 'scan_fumetti'}
if(!(Test-Path -LiteralPath $Source -PathType Container)){
    Write-Warning 'Sorgente non disponibile. Configuro una cartella vuota per consentire il ripristino.'
    $Source=Join-Path $env:LOCALAPPDATA 'Teca-Vuota'
    [IO.Directory]::CreateDirectory($Source) | Out-Null
}
$paths=@($Source,$Data,$Backups,$PSScriptRoot) | ForEach-Object {
    $p=[IO.Path]::GetFullPath($_).TrimEnd('\','/')
    if($p -notmatch '^[A-Za-z]:[\\/].+' -or $p.Contains("'")){throw 'Usa cartelle locali dedicate senza apostrofi.'}
    $p.Replace('\','/')
}
foreach($a in 0..3){foreach($b in 0..3){if($a -ne $b -and ($paths[$a]+'/').StartsWith(($paths[$b]+'/'),[StringComparison]::OrdinalIgnoreCase)){throw 'Sorgente, dati, backup e progetto devono essere separati.'}}}
if($SourceId -notmatch '^[a-zA-Z0-9_-]+$' -or $Port -lt 1024 -or $Port -gt 65535){throw 'Porta o identificatore non valido.'}
[IO.Directory]::CreateDirectory($paths[1]) | Out-Null
[IO.Directory]::CreateDirectory($paths[2]) | Out-Null
$cfg="TECA_SOURCE='$($paths[0])'`nTECA_DATA='$($paths[1])'`nTECA_BACK='$($paths[2])'`nTECA_PORT=$Port`nTECA_SOURCE_ID=$SourceId`n"
$cfg+="TECA_LAN_IP=$LanIP`n"
$env:TECA_LAN_IP=$LanIP
[IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'),$cfg,[Text.UTF8Encoding]::new($false))
docker compose build
if($LASTEXITCODE){throw 'Build non riuscita. Verifica la connessione e ripeti Setup.ps1.'}
docker compose up -d --wait --no-build --pull never
if($LASTEXITCODE){throw 'Verifica la porta e usa docker compose logs --tail 40 teca.'}
Write-Host "Teca disponibile su http://127.0.0.1:$Port"
