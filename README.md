# Teca

Catalogo personale per fumetti, tavole e numismatica di base. La modalità di esecuzione prevista è **Docker Compose con un solo servizio**. Segui [la guida pratica](GUIDA.md) per avvio, importazione, correzioni, backup e ripristino.

## Installazione e operazioni

Su Windows usa Docker Desktop in modalità Linux, Compose v2 e PowerShell 5.1 o successivo. Apri PowerShell nella cartella che contiene `compose.yaml`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start.ps1 -NoBrowser
docker compose ps
docker compose exec -T teca python -m app.cli status
docker compose stop
```

Il setup crea le directory richieste, salva `.env` in UTF-8 senza BOM, esegue la build e avvia l’app con il controllo di salute. I parametri sono `-Source`, `-Data`, `-Backups`, `-SourceId` e `-Port`. Ripetere il setup conserva le altre impostazioni e i dati. Per la sola consultazione su un PC privo della sorgente è sufficiente una cartella vuota. Gli eseguibili Python e Node del PC non partecipano alla normale installazione.

- Se Docker non risponde, avvia Docker Desktop e verifica `docker info` e `docker compose version`.
- Se la porta è occupata, usa `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1 -Port 8732`. La nuova origine sarà `http://127.0.0.1:8732`. Il browser si apre solo dopo la risposta del controllo di salute.
- Per la diagnosi usa `docker compose logs --tail 40 teca`. Il log operativo ruotato è nella directory dati. La build esclude la configurazione reale, gli originali, gli archivi e i report.
- Se il servizio si arresta durante un lotto, verifica il riepilogo al riavvio. Riprendi lo stesso lavoro con la stessa analisi oppure ripeti l’analisi per acquisire i soli cambiamenti. Evita di intervenire direttamente nel database.
- Un disco esterno configurato come destinazione deve essere collegato prima di avviare il container. Per tornare alla cartella locale imposta `-Backups "$env:LOCALAPPDATA\Teca-Backup"` con il setup.
- Gli script di avvio usano `docker compose up -d --wait --no-build --pull never`. Non scaricano pacchetti o immagini. Il comando `docker compose stop` preserva i bind mount. Non sono necessarie modifiche al firewall.

## Struttura

Il Dockerfile multistadio usa immagini Node 22 e Python 3.12 fissate per digest. Nella build, `npm ci` legge il lockfile e Vite compila Vue 3 e TypeScript. La fase finale contiene FastAPI, un solo worker Uvicorn e i file statici. La porta 8000 del container viene pubblicata solo sul loopback IPv4 di Windows. Le route SPA, i media e le API `/api/v1` condividono l’origine. Non c’è un server di sviluppo attivo.

| Componente | Responsabilità |
| --- | --- |
| `backend/app/db.py` e `migrations` | Connessioni SQLAlchemy 2, transazioni SQLite, chiavi esterne, versione Alembic e profili |
| `catalog.py` e `query.py` | Schede, copie, stime in centesimi, cronologia, azioni massive, gruppi e ricerca paginata |
| `parser.py` e `review.py` | Deduzioni spiegabili, alias, regole conservative e suggerimenti |
| `imports.py` e `media.py` | Censimento, ripresa, copie controllate con hash, originali e derivati |
| `backups.py` | SQLite Backup API, ZIP64 con manifest, controlli, ripristino isolato e export |
| `main.py` e `cli.py` | Servizio HTTP locale, stato dei lavori e comandi di amministrazione |
| `frontend/src` | Router, stato Vue reattivo, registro dei campi, griglia, lettore, confronto, editor e gestione archivio |

Il filesystem del container è in sola lettura salvo `/tmp`, `/data`, `/lan` e `/backups`. La sorgente `/source` è in sola lettura. Le modifiche al catalogo richiedono l’intestazione del profilo attivo e superano i controlli di Host e Origin.

## Accesso LAN

L’interfaccia amministrativa resta su loopback. `Network.ps1` individua un solo IPv4 privato su una rete Windows privata con gateway. Puoi specificarlo con `Setup.ps1 -LanIP 192.168.1.10`. Per mantenere solo l’accesso dal PC usa `-LanIP 127.0.0.1`. Il normale avvio verifica il profilo prima di avviare un container fermo. Configura la rete solo sul Wi-Fi domestico, senza inoltro di porte sul router. Quando porti il PC altrove, arresta il servizio prima di cambiare rete.

Compose riserva la porta TCP 8743 sull’indirizzo configurato e la collega alla porta 8443 del container. Al primo avvio la LAN è spenta. Attivandola in **Backup e impostazioni**, il processo avvia un secondo listener Uvicorn HTTPS. Il listener identifica le richieste remote indipendentemente dagli header del client. Condivide database, lock e servizio di catalogazione con l’app locale. Mantieni un solo worker. Il QR contiene esclusivamente l’URL. Quando la LAN è spenta il listener HTTPS è fermo anche se Docker riserva ancora la porta.

Il volume Docker `teca-lan` conserva la modalità, l’IPv4, un verificatore PBKDF2 con sale casuale e il materiale TLS dell’installazione. Non rientra nei backup della collezione. Rimuovere il volume richiede una nuova configurazione e un nuovo certificato sui dispositivi. Le sessioni in memoria durano al massimo 12 ore, tramite cookie Secure, HttpOnly e SameSite Strict. Cambiando modalità, password o profilo e riavviando il server si revocano gli accessi. Dopo sei tentativi falliti in un minuto viene temporaneamente limitato il login. Il permesso è comune a chi conosce la password. Vedi la [guida pratica](GUIDA.md) per collegare i dispositivi.

Il profilo iniziale è `personal`. Ogni profilo contiene `catalog.sqlite`, `originals`, `cache` e `tmp`. I percorsi interni degli originali derivano dall’hash e sono sempre relativi al profilo. L’identità di un’occorrenza combina sorgente, percorso e versione del contenuto. I profili ripristinati ricevono un nuovo identificatore. Le preferenze e i dati fondamentali sono in SQLite. L’analisi di lavoro e lo stato dell’ultimo job sono file locali rigenerabili.

Le schede hanno dati comuni e metadati flessibili JSON. Gli autori con ruolo si inseriscono come testo separato da virgole. Copie, stime, riferimenti bibliografici, contenuti, occorrenze, collegamenti alle foto, operazioni di gruppo e lotti hanno relazioni dedicate. I dati precedenti al raggruppamento restano nell’evento. Le stime sono sommate solo per gli esemplari confermati e posseduti con intervallo completo, una volta per copia e per valuta. I prezzi di acquisto usano una rappresentazione decimale a due cifre. Nella colonna di esportazione delle stime gli estremi sono in centesimi.

Il database usa il journal SQLite predefinito. Il servizio serializza le modifiche, permette letture durante le elaborazioni e usa transazioni brevi per l’importazione. Non eseguire più servizi sul medesimo profilo. Prima di ogni futura migrazione di un archivio popolato prepara una copia completa verificata. La versione 1 rifiuta schemi diversi da `0001` e non tenta conversioni su un archivio sconosciuto. La verifica del backup ricontrolla percorsi, schema, vincoli e hash e richiede spazio temporaneo nella directory dati. Il ripristino usa una directory indipendente resa selezionabile solo al termine.

## Stime e calcoli

La modalità è derivata dagli importi in centesimi. Una stima precisa salva lo stesso valore in `low` e `high`. Le API di elenco e storico e gli export CSV e JSON restituiscono `estimate_kind` con valori `exact`, `range`, `partial` o `missing`. L’assenza di una riga di stima corrente equivale a `missing`. Il filtro `GET /api/v1/items?estimate_kind=range` seleziona le fasce complete con estremi diversi.

Per ciascuna valuta, `GET /api/v1/summary` include in `stats.values` le somme `low` e `high`, il numero di copie valutate `valued` e i conteggi `exact_count` e `range_count`. Prezzi di acquisto, stime superate, incomplete, copie non possedute e provvisori non partecipano alla somma. Non serve migrare gli archivi esistenti.

## Date dei prezzi e collane

Per una stima, `estimates.created` indica in UTC l'ultima variazione degli importi o della valuta. La data di riferimento `stamp` rimane modificabile e per una nuova valutazione viene proposta la data italiana (Europe/Rome). Modificare solo note o data di riferimento conserva l'ora di aggiornamento del prezzo. Il prezzo pagato ha un timestamp indipendente, `paidUpdatedAt`, nei dati dell'esemplare. Per i vecchi prezzi pagati privi di timestamp la data resta sconosciuta fino alla prima variazione.

`GET /api/v1/series` raggruppa gli albi attivi anche quando sono ancora da confermare. Per ogni collana seleziona il primo fronte leggibile in ordine naturale di numero, cercando in tutta la galleria. Se manca un fronte usa la prima foto leggibile oppure un segnaposto. Gli albi privi di collana si aprono con il filtro `no_series`.

## Catalogazione assistita

La pagina `/catalogazione` offre la correzione manuale offline e la ricerca online su richiesta. Il browser usa soltanto il servizio locale. `POST /api/v1/series/lookup` accetta il catalogo, il testo o ID pubblico e la pagina. `sources.py` accede via HTTPS agli endpoint [Grand Comics Database](https://www.comics.org/api/) per nome di collana ed editore e alle funzioni [wbsearchentities e wbgetentities](https://www.mediawiki.org/wiki/Wikibase/API) di Wikidata. Gli host sono fissi, i redirect sono disabilitati e la cache conserva fino a 96 risultati in memoria per il riuso nei 15 minuti successivi. La rete non viene consultata all'avvio o durante le importazioni. I campi e la copertura dei cataloghi possono cambiare.

`series_edit.py` limita le modifiche al nome e ai dati editoriali delle schede di albi attivi. `POST /api/v1/series/preview` calcola le differenze. L'approvazione su `/series/apply` ricalcola l'anteprima nella transazione di scrittura e richiede il medesimo identificativo di proposta. Le modifiche intervenute su schede, appartenenza ai gruppi o alias invalidano la proposta. L'operazione controlla anche le collisioni con la destinazione. Gli identificativi di fonte e i generi sono nei campi flessibili delle schede. L'ultima operazione annullabile è conservata nelle impostazioni del profilo tramite `lastSeriesChange`. `GET /api/v1/series/history` restituisce il riepilogo e `POST /api/v1/series/undo` esegue il ripristino con controllo delle revisioni. Non occorre migrare il database.

## Ricerca prezzi

Nella scheda di un albo, `PriceSearch.vue` interroga su richiesta `POST /api/v1/items/{i}/prices` una volta per negozio. L’endpoint verifica possesso, conferma, tipo, revisione e collana collegata o verificata manualmente. Ricava il numero dalla scheda e chiude la transazione prima della chiamata HTTPS. Sono supportati numeri interi con eventuale lettera, bis o ter.

`backend/app/market.py` consulta gli endpoint pubblici [WooCommerce Store API](https://developer.woocommerce.com/docs/apis/store-api/resources-endpoints/products) di L’Antro dei Fumetti, iCollezionisti e Fumetteria.com. Le destinazioni sono fisse, senza redirect. Il servizio filtra titolo, numero, disponibilità e prezzo intero in centesimi di euro. Esclude i lotti riconosciuti e accetta solo link del negozio. Restano da verificare manualmente edizione, allegati e stato della copia. Ogni negozio ha un limite di una richiesta alla volta e almeno due secondi tra gli avvii. La cache in memoria riusa fino a 96 risultati per 10 minuti. Il servizio non esegue scansioni in background e non consulta eBay. Il link eBay è una normale ricerca aperta dall’utente nel browser.

I risultati non sono salvati in SQLite. L’utente può trasferire un prezzo richiesto nell’editor di stima, modificarlo e salvarlo con una nota sulla fonte. Le ricerche non aggiornano lo storico e non incidono sui totali. Le stime in valute diverse dall’euro restano separate.

Su PC con ispezione HTTPS, Docker potrebbe non riconoscere la CA locale già attendibile in Windows. In questo caso si può montare il solo certificato pubblico in sola lettura in `/etc/ssl/certs/<subject_hash>.0` con `compose.override.yaml` e impostare `SSL_CERT_DIR=/etc/ssl/certs` nel servizio. Usa il valore di `openssl x509 -subject_hash -noout` del certificato. Mantieni la verifica TLS attiva. Sia l’override sia i file PEM restano esclusi da Git.

## Analytics

La pagina `/analytics` usa `GET /api/v1/analytics`. Il servizio restituisce una riga per copia attiva posseduta, senza gallerie, percorsi o note. Gli importi sono centesimi interi o null. Le stime storiche restano fuori dai calcoli. Per i nuovi prezzi pagati senza stima, `paidCurrency` conserva la valuta nei dati della copia.

Il modulo `frontend/src/analytics.ts` somma gli importi con BigInt e arrotonda al centesimo solo dopo aver applicato la percentuale scelta. Raggruppamenti e filtri vengono calcolati nel browser locale. Per la differenza rispetto alla spesa si confrontano sottoinsiemi identici di esemplari. Nessuna conversione di valuta viene applicata.

## CLI locale

Con il servizio attivo, `docker compose exec -T teca python -m app.cli analyze` stampa conteggi aggregati applicando il parser di base senza modificare il catalogo. Per usare le regole del profilo scegli l’analisi dell’interfaccia. `docker compose exec -T teca python -m app.cli bootstrap` esegue l’analisi configurata e il primo caricamento solo su un profilo personale vuoto. `docker compose exec -T teca python -m app.cli backup` crea e verifica un backup completo. `docker compose exec -T teca python -m app.cli check` controlla l’integrità. Le operazioni usano il servizio che possiede il database.

## Verifiche isolate

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Test.ps1 -Browser -Benchmark
```

Le prove usano container temporanei e profili sotto `/tmp/teca-*`. Non montano le directory personali. Il primo comando esegue build, Ruff per i controlli F, pytest, Vitest e controllo TypeScript. La variante con browser richiede Chrome, Node locale e le porte locali 18731 e 18743. Playwright proviene dalla build isolata. I report di prova sono sotto `reports`, esclusa da Git. La prova LAN usa un certificato temporaneo e un indirizzo di prova rediretto a loopback. Gli altri test girano con rete Docker disattivata.

Il comando seguente avvia, solo su richiesta, una collezione sintetica di 10.000 elementi leggeri in un container temporaneo. Apri `http://127.0.0.1:18732`. Arresta la demo con `docker stop teca-demo`. La demo non monta dati personali.

```powershell
docker run --rm -d --name teca-demo -p 127.0.0.1:18732:8000 -e TECA_MODE=test -e TECA_HOME=/tmp/teca-demo -e TECA_BACK=/tmp/teca-back -e TECA_SOURCE=/tmp/teca-scans teca-local:1.0.0 sh -ec "python -m tests.benchmark && exec python -m uvicorn app.main:api --host 0.0.0.0 --port 8000 --no-access-log"
```

## Estensioni e limiti

Per introdurre una terza categoria, ad esempio francobolli, aggiungi `stamp_item` a `KINDS`, aggiorna il vincolo tramite una nuova migrazione Alembic con backup preventivo e aggiungi i campi specialistici a `CARD` con le rispettive validazioni. Estendi `kinds`, `registry` e `fields` in `lib.ts`, la scala condizioni e le viste di navigazione e dettaglio. Adegua il filtro Fumetti per includere solo le tipologie fumettistiche. Aggiungi un parser dedicato se serve, poi testa salvataggio, filtri, esportazione e ripristino.

La versione attuale lavora con una sorgente montata alla volta. Il passaggio di cartella e disco backup avviene dal setup. I numeri dedotti, i suggerimenti e le collane sono da confermare. Non sono inclusi OCR, confronto percettivo, ricerca delle lacune, tema scuro o importazione specialistica numismatica. Il lettore mostra la prima pagina dei TIFF multipagina. L’originale completo rimane scaricabile. Limiti di decodifica e formato possono produrre segnaposto. Gli upload manuali supportano fino a 512 MiB per richiesta, il servizio di importazione limita il singolo file a 2 GiB. La prova su 10.000 elementi riutilizza le stesse immagini e non misura la decodifica di 10.000 scansioni ad alta risoluzione.
