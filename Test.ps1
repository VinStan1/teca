param([switch]$Browser,[switch]$Benchmark)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
function Confirm-TecaTest {
    if($LASTEXITCODE){throw 'Prova non superata. Controlla il messaggio precedente.'}
}
$tag='teca-collaudo:1'
$ui='teca-collaudo-ui:1'
$isolated=@('-e','TECA_MODE=test','-e','TECA_HOME=/tmp/teca-test','-e','TECA_BACK=/tmp/teca-back','-e','TECA_SOURCE=/tmp/teca-scans')
$extra=@()
if(Test-Path -LiteralPath .\teca-avg.pem){$extra=@('--secret','id=local_ca,src=teca-avg.pem')}
docker build @extra -t $tag .
Confirm-TecaTest
docker build --target packages -t $ui .
Confirm-TecaTest
docker run --rm --network none @isolated $tag sh -ec 'ruff check app tests --select F && python -m pytest -q'
Confirm-TecaTest
docker run --rm --network none -v "$PSScriptRoot/frontend/src:/ui/src:ro" -v "$PSScriptRoot/frontend/tsconfig.json:/ui/tsconfig.json:ro" $ui sh -ec 'npm test && npm run lint'
Confirm-TecaTest
if($Benchmark){docker run --rm --network none @isolated $tag python -m tests.benchmark; Confirm-TecaTest}
if($Browser){
    if(!(Get-Command node -ErrorAction SilentlyContinue)){throw 'Installa Node 22 e Chrome per i soli test browser.'}
    $name='teca-collaudo-'+(Get-Random -Minimum 10000 -Maximum 99999)
    $out=Join-Path $PSScriptRoot "reports\$name"
    [IO.Directory]::CreateDirectory($out) | Out-Null
    $env:TECA_REPORT=$out
    $env:TECA_TEST_CONTAINER=$name
    $env:TECA_PLAYWRIGHT=Join-Path $out 'playwright-core'
    docker run --rm --network none -v "$($out):/out" $ui cp -r /ui/node_modules/playwright-core /out
    Confirm-TecaTest
    $suites=@('tests.fixtures_source')
    if($Benchmark){$suites+='tests.benchmark'}
    foreach($module in $suites){
        docker run --rm -d --name $name -p 127.0.0.1:18731:8000 -p 127.0.0.1:18743:8443 -e TECA_LAN_IP=192.168.77.42 -e TECA_LAN_HOME=/tmp/teca-lan @isolated $tag sh -ec "python -m $module; exec python -m uvicorn app.main:api --host 0.0.0.0 --port 8000 --no-access-log --no-proxy-headers"
        Confirm-TecaTest
        try{
            $ok=$false
            foreach($i in 1..40){
                Start-Sleep -Seconds 1
                try{$ok=(Invoke-RestMethod 'http://127.0.0.1:18731/api/v1/health' -TimeoutSec 2).mode -eq 'test'}catch{}
                if($ok){break}
            }
            if(!$ok){throw 'Server delle prove non avviato.'}
            if($module -eq 'tests.fixtures_source'){node .\tests\lan.cjs; Confirm-TecaTest}
            if($module -eq 'tests.benchmark'){node .\tests\browser.cjs benchmark}else{node .\tests\browser.cjs}
            Confirm-TecaTest
        }finally{docker stop $name}
    }
}
Write-Host 'Prove concluse nel profilo temporaneo.'
