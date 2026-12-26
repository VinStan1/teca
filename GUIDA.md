# Teca · Guida pratica

## Aprire la collezione

Avvia Docker Desktop in modalità container Linux. Quando è pronto, fai doppio clic su **Avvia Teca.cmd** nella cartella del progetto. Il browser si apre su [Teca](http://127.0.0.1:8731) dopo il controllo del servizio. Se Teca è già in esecuzione il comando riapre il browser. Dopo l’installazione l’app funziona offline.

Chiudere la scheda del browser lascia il servizio in esecuzione. Per fermarlo, attendi la fine delle operazioni in corso oppure usa **Interrompi**, poi fai doppio clic su **Ferma Teca.cmd**. Per riaprire usa il normale comando di avvio.

## Usare Teca dal telefono o da un secondo PC

1. Dal PC principale apri [Backup e impostazioni](http://127.0.0.1:8731/archivio). Nella sezione **Accesso LAN** controlla lo stato e i permessi. Se la rete è spenta, scegli il livello, imposta la password al primo utilizzo e premi **Attiva LAN**. Il PC e Docker devono restare accesi.
2. Collegati allo stesso Wi-Fi privato e inquadra il QR. Apri il link nel browser del telefono. Il QR contiene solo l’indirizzo. Se il browser riconosce la connessione HTTPS, accedi con la password. Non serve un’app sul telefono. La sessione dura al massimo 12 ore. Premi **Esci** per terminarla prima.
3. Se il browser segnala un certificato non attendibile, verifica la connessione prima di inserire la password. Teca usa una propria autorità locale. Per chi vuole configurarla, il certificato pubblico è disponibile in **Primo accesso e certificato HTTPS** sul PC. Trasferisci il file `Teca-LAN.crt` solo con un canale fidato. Installare una radice estende la fiducia a tutti i certificati che firma. Su iPhone consulta la [guida Apple](https://support.apple.com/it-it/102390). Rimuovi la radice quando smetti di usare la funzione.
4. **Sola lettura** permette di consultare anche foto, note, prezzi, dati di catalogo e Analytics. Chi accede può salvare copie dei file visualizzati. **Modifica completa** permette anche di aggiungere foto e oggetti, correggere e cestinare elementi. Profilo, importazioni da disco, backup, ripristino e gestione rete restano sul PC principale. Ogni cambio di permesso vale per tutti i dispositivi e richiede un nuovo accesso.
5. Per fermare la condivisione scegli **Disattiva LAN**. Se il PC cambia IP, esegui il setup con il nuovo indirizzo privato e riattiva la LAN. Non aprire porte sul router. Usa una password unica e difficile da indovinare.

## Primo avvio su un altro PC

Servono Docker Desktop con Compose v2 e PowerShell. Installa Docker Desktop, avvialo e attendi che il motore Linux sia pronto. Estrai il progetto in una cartella locale. Apri PowerShell in quella cartella. Il primo setup, le ricostruzioni e le ricerche facoltative nei cataloghi online possono richiedere Internet.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start.ps1
docker compose stop
```

Il terzo comando serve solo per arrestare Teca. La policy indicata vale solo per il singolo processo. I dati predefiniti sono in `%LOCALAPPDATA%\Teca`. I backup sono in `%LOCALAPPDATA%\Teca-Backup`. La sorgente proposta è `scan_fumetti` accanto al progetto. Con sorgente assente il setup usa una cartella vuota e permette di ripristinare il backup.

Per scegliere le posizioni prima della prima importazione, sostituisci i tre percorsi di esempio con cartelle locali separate.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1 -Source "D:\Scansioni" -Data "D:\Teca" -Backups "E:\Backup Teca"
```

Cambiare `-Data` apre un archivio diverso. Per spostare un archivio già popolato crea prima un backup verificato e ripristinalo nella nuova posizione. Non trascinare la directory SQLite mentre Teca è avviata.

## Orientarsi fra le immagini

- Nella home seleziona **Per collana** per vedere un riquadro per ogni collana di albi, compresi quelli ancora da verificare. Puoi filtrare per nome. La miniatura è il primo fronte leggibile in ordine naturale di numero, anche se fa parte di una galleria. Se manca un fronte, Teca usa la prima foto leggibile. Clicca la miniatura per aprire i numeri della collana. **Panoramica** riporta alla home con gli ultimi inserimenti e i preferiti.
- In **Fumetti → Collane** scegli una collana per vedere i numeri in sequenza naturale. Le ipotesi ricavate dai nomi possono richiedere correzioni. Apri **Origine e regole di lettura** sotto la foto per vedere gli indizi.
- Premi `/` per cercare. Prova `zagor 1`. In **Esplora → Filtri** combina cartella, numero, collana, lotto e stato. Il numero 1 trova anche 001. Usa il pulsante **Singoli elementi** per aggregare per scheda. Torna ai singoli per scegliere gli esemplari.
- Le caselle sulle copertine permettono di selezionare più elementi. Maiusc seleziona un intervallo nella pagina. **Seleziona pagina** aggiunge la pagina corrente, **Tutti i … risultati** estende la selezione al filtro. La selezione resta disponibile cambiando pagina. Usa la X nella barra per azzerarla.
- Per correggere una cartella filtra il ramo, seleziona gli elementi e scegli **Correggi**. Controlla il numero degli elementi e il campo che verrà sostituito. Per consolidare due nomi scegli **Fumetti → Collane → Unisci nomi di collana** e controlla l’anteprima.
- In **Da verificare** usa **Foto identiche** o **Stesso numero** per ridurre la lista. **Conferma** dichiara gli oggetti indipendenti. Anche quando due file hanno gli stessi byte ciascun percorso resta distinto fino alla tua decisione.
- In una scheda clicca la foto per ingrandire. Usa rotella, trascinamento, frecce, rotazione e `Esc`. Il download conserva i byte originali. Nel caso di TIFF multipagina il lettore mostra la prima pagina e il download include tutte le pagine.

## Catalogazione assistita e correzione dei nomi

Apri **[Cataloga collane](http://127.0.0.1:8731/catalogazione)** dalla barra laterale oppure **Per collana → Catalogazione assistita** dalla home. Se hai già aperto una collana, premi **Cataloga collana**.

1. Filtra i nomi locali e scegli la collana che vuoi correggere. Per una rinomina manuale puoi passare direttamente al campo **Nome corretto della collana**.
2. Per consultare i cataloghi scrivi una parte distintiva del titolo in **Parole chiave**, oppure premi **Usa nome attuale** per copiarlo nel campo. **Cerca online** invia la ricerca a entrambi i cataloghi. Se il nome importato contiene un errore, prova con una parte scritta correttamente. Per titoli brevi e comuni usa **Altri risultati**.
3. In **GCD** confronta nome, anno di avvio, lingua e paese. La freccia verso l'esterno apre la scheda originale. Premi un risultato per inserirlo nella proposta. In **Wikidata** scegli la voce della serie, facendo attenzione a omonimi, personaggi, film e ristampe. Puoi usare una fonte sola o combinarle. Quando sono presenti entrambe, Teca propone prima il nome, l'editore e la lingua di GCD e arricchisce la proposta con i generi di Wikidata. L'anno di inizio della serie serve per identificarla e non diventa la data di pubblicazione degli albi.
4. Controlla **La tua proposta**. Puoi cambiare il nome e correggere tutti i valori. **Solo nome** rinomina senza aggiungere metadati o collegamenti. Per gli altri campi, lascia vuoto per ignorare un suggerimento. Teca rispetta i dati già presenti a meno che tu scelga **Sostituisci esistenti** per quel campo. Togli una fonte con la X se non corrisponde alla collana. I collegamenti salvati sono consultabili nelle schede.
5. Premi **Controlla modifiche**. L'anteprima elenca i valori prima e dopo per ciascun albo, comprese le schede da verificare. Puoi escludere singoli albi togliendo la spunta. Tutte le copie di una stessa scheda condividono la catalogazione. **Correggi proposta** riapre il modulo. Se il nome esiste già devi confermare il raggruppamento nella stessa collana. Le schede preesistenti di destinazione non vengono riscritte.
6. Solo **Applica a … albi** salva le modifiche. I numeri, i titoli personalizzati, le foto, le valutazioni e lo stato di verifica rimangono invariati. Se hai rinominato l'intera collana, puoi lasciare selezionata l'opzione che ricorda il vecchio nome nelle prossime analisi. Quando escludi alcuni albi, il vecchio nome resta disponibile.

**Annulla ultima modifica** ripristina i dati e gli alias dell'ultima operazione assistita. Lo trovi nella pagina di scelta della collana, anche dopo aver riaperto Teca. Un nuovo aggiornamento assistito sostituisce quello annullabile. Se le schede, le copie collegate o gli alias interessati sono cambiati nel frattempo, Teca blocca l'annullamento per proteggere le modifiche successive.

La consultazione è facoltativa. Il server locale invia ai cataloghi le parole digitate e poi gli identificativi pubblici necessari alla selezione. Le schede, i percorsi, le immagini e i prezzi non vengono caricati. Evita dati privati nel testo da cercare. Senza connessione puoi comunque correggere i nomi, compilare la proposta, verificare e applicare le modifiche.

Le fonti sono [Grand Comics Database](https://www.comics.org/) per serie ed editori, con metadati [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) salvo eccezioni, e [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) per le voci e i generi con dati CC0. Teca adatta le etichette e consente correzioni personali. Non scarica copertine dai cataloghi.

## Esempio guidato con Zagor 1

1. Cerca la collana e il numero. Seleziona il fronte, la sua ripetizione e il retro della stessa copia fisica. Premi **Raggruppa**. Verifica file, ruoli e miniature. Scegli il principale, ordina le foto con le frecce e assegna la copertina con la stella. Risolvi i campi discordanti prima della conferma. Tre foto rimangono in una sola galleria.
2. Se una quarta foto documenta un secondo esemplare, selezionala insieme al gruppo e scegli **Stesso albo, copie diverse → Conferma copie**. Se il secondo esemplare non ha una foto importata, apri la scheda e usa **Aggiungi copia**. Per una ristampa o una variante scegli invece **Nuova edizione**.
3. In ogni copia usa **Modifica** per salvare condizioni e difetti. Puoi registrare il valore anche dal pulsante **Aggiungi stima**. Le fasce 15–25 € e 35–45 € producono 50–70 € in totale. Con una tavola confermata e priva di stima, la copertura è 2 su 3.
4. Per collegare una tavola apri la sua scheda, espandi **Collegamenti bibliografici**, premi **Scegli una scheda**, seleziona l’albo e premi **Collega**. In alternativa scrivi il nome di un albo non posseduto. Il riferimento non crea un esemplare.
5. Per correggere un errore usa **Storico e raggruppamenti → Annulla raggruppamento**. Esamina i valori precedenti e scegli se mantenere le modifiche sul principale o ripristinare i dati precedenti. Sciogli prima il gruppo più recente. Se hai spostato altrove una foto del gruppo, riportala al principale prima di annullare. Per separare solo alcune foto usa **Organizza immagini → Separa immagini**.

## Cambiare le condizioni di un fumetto

Apri la scheda e scegli **Condizioni** sotto i comandi della copia. La scelta si salva subito e riguarda solo quell'esemplare. Anche nella vista **Tabella** puoi usare il menu sulla riga della copia. Se hai raggruppato più copie in una sola riga, apri prima la scheda e scegli la copia da aggiornare.

Nel modulo **Modifica** trovi il campo vicino a **Tipologia**. In questo caso premi **Salva** per confermare. Per una modifica multipla seleziona gli esemplari, premi **Correggi**, scegli il campo **Condizioni** e conferma con **Applica correzione**.

**Da valutare** azzera il giudizio. Puoi ritrovare le copie ancora da valutare tramite **Filtri → Condizioni**. Se una tipologia, per esempio **Da classificare**, non ha giudizi disponibili, Teca propone la scala degli albi. Le scale sono personalizzabili in **Backup e impostazioni → Scale delle condizioni**.

## Stima precisa o fascia di valore

Apri la copia e scegli **Aggiungi stima** oppure **Modifica stima**. Se hai nascosto le stime, riattivale da **Collezione → Mostra stime**.

La scheda mostra la data e l’ora italiane dell’ultimo aggiornamento della stima e del prezzo pagato. Le due date cambiano separatamente quando salvi importi diversi. Una correzione alle note o l’aggiunta di una foto non sposta l’ultimo aggiornamento. **Data di acquisto** indica quando hai comprato il pezzo e resta indipendente. **Data di riferimento** permette di annotare la data di una valutazione esterna. Se non la indichi, Teca usa il giorno della modifica. Per i prezzi pagati in passato senza una data di modifica registrata, la data comparirà dalla prossima variazione effettiva.

- Con **Stima precisa** inserisci un solo importo, ad esempio 30,50 €.
- Con **Fascia di valore** inserisci minimo e massimo, ad esempio 15 € e 25 €. Se coincidono, Teca registra una stima precisa. Se manca un estremo, la fascia resta incompleta e non entra nel totale.
- Il **Prezzo pagato** è separato dalla valutazione. Puoi lasciarlo vuoto. Un importo pari a zero è un dato valido.

Il riepilogo somma separatamente gli estremi per valuta. Con gli esempi sopra il totale è **45,50–55,50 €**. Ogni esemplare confermato e posseduto contribuisce una volta, con la sola stima corrente. Le precedenti sono consultabili in **Storico stime**. In **Esplora → Filtri → Tipo di stima** puoi distinguere importi precisi, fasce, fasce incomplete e copie senza stima.

## Cercare prezzi nei negozi

1. Apri la scheda di un albo confermato e in collezione, con collana e numero. Se hai nascosto le stime, scegli **Mostra stime**. Sotto il valore dell’esemplare apri **Cerca prezzi**.
2. Controlla il titolo. Puoi accorciarlo o adattarlo alla grafia del negozio senza rinominare la collana. Teca toglie dal testo proposto le precisazioni finali tra parentesi quadre. Per una collana senza collegamento a GCD o Wikidata, spunta **Ho verificato la collana e il numero**.
3. Premi **Cerca nei 3 negozi**. Solo a questo punto Teca invia il testo visibile e il numero del singolo albo a L’Antro dei Fumetti, iCollezionisti e Fumetteria.com. Evita dati privati nel testo. Ogni negozio mostra i risultati o segnala se il catalogo è irraggiungibile. Le ricerche identiche possono riusare i risultati per 10 minuti. Per confrontare eBay, **Cerca su eBay** apre la ricerca nel browser. Teca non scarica le pagine e non importa i risultati di eBay.
4. Controlla l’offerta originale cliccando sul titolo. I prezzi sono richieste del negozio in euro, con spedizione esclusa. Una ristampa, un allegato mancante, l’edizione o le condizioni possono cambiare molto il valore. La ricerca controlla i primi 40 risultati per negozio e può non trovare un albo descritto diversamente. Nessun risultato lascia il valore invariato.
5. Se la scheda è in euro, **Prepara stima** inserisce il prezzo in una bozza e aggiunge fonte, link e data del controllo alla nota. Puoi correggere l’importo, scegliere una fascia o chiudere. Solo **Salva** registra la stima nello storico e aggiorna Analytics. La data di riferimento della bozza è quella del controllo, l’ora di modifica del prezzo dipende dal salvataggio effettivo di un nuovo importo.

## Analytics

Apri **Analytics** nella barra laterale. All'apertura vedi gli esemplari confermati e posseduti. Il filtro **Includi provvisori** permette di esaminare anche le schede da verificare. Finché non raggruppi fronte e retro, due scansioni dello stesso oggetto potrebbero contare come due esemplari. Puoi restringere i risultati per categoria, collana e valuta. **Ripristina** torna ai filtri iniziali.

Il valore stimato usa solo le stime complete. Se ci sono fasce, muovi il cursore dal minimo al massimo. Al 50% vedi il punto medio dell’intervallo. Per esempio, una copia da 30,50 € e una da 15–25 € valgono insieme da 45,50 a 55,50 €, con punto medio di 50,50 €. La simulazione lascia intatte le schede.

**Spesa registrata** somma tutti i prezzi pagati conosciuti. **Differenza sulla spesa** confronta la stima con quanto hai pagato per le sole copie con entrambi i valori. Se conosci il costo di 7,50 € solo per la prima copia dell'esempio, la differenza è +23 €. Una cifra assente resta sconosciuta. Il prezzo pagato e la stima di uno stesso esemplare condividono la valuta. Le copie prive di importi rimangono nel conteggio della copertura.

- In **Copertura stime** scegli una voce per trovare le copie senza stima o con fascia incompleta. **Oltre 180 giorni** elenca le stime complete che non hai aggiornato negli ultimi 180 giorni.
- In **Ripartizione** confronta le collane, le categorie, gli editori o le condizioni. Premi una riga per vedere gli esemplari corrispondenti. La X toglie il filtro del gruppo.
- **Esemplari** mostra le due date di aggiornamento in ora italiana. Premi un titolo per aprire la scheda. **Esporta CSV** include tutte le pagine dell'elenco filtrato, con estremi separati e date in UTC. Il file contiene dati personali, conservalo in un posto sicuro. **Nascondi stime** nasconde gli importi e disabilita l'esportazione da questa pagina.

## Aggiungere altri pezzi

Apri **Modifica** e guarda **Immagini dell’esemplare**. Le miniature già salvate sono ingrandibili e la stella indica la copertina. Usa **Aggiungi immagini** o trascina i file nell’editor. Le nuove anteprime sono elencate in **Da aggiungere**. La X rimuove soltanto una foto ancora da caricare. Premi **Salva** per aggiungerle alle foto di quella copia. La finestra **Modifica stima** è dedicata ai valori economici e non include la galleria.

**Aggiungi** permette di salvare anche una scheda incompleta. Le date accettano anno, anno-mese e anno-mese-giorno. Inserisci gli autori come `Nome (ruolo), Nome (ruolo)`. Per una sessione di inserimento seleziona **Mantieni dati comuni**, poi **Salva e aggiungi successivo**. In Numismatica scegli la tipologia dedicata e assegna alle foto i ruoli dritto, rovescio e bordo. Prezzi e note private restano nell’archivio locale.

Per nuove scansioni usa **Importazioni → Analizza cartella → Anteprima → Importa tutto**. Controlla prima lo spazio e il percorso. In **Cartelle e regole** puoi correggere i prefissi. Le nuove regole si applicano ai successivi inserimenti. **Applica regole ai provvisori** consente di vedere l’effetto sulle voci già presenti, saltando quelle modificate. I byte cambiati allo stesso percorso producono una nuova versione. Una rinomina crea una nuova voce. La scomparsa della sorgente lascia intatte le foto già copiate.

Usa **Interrompi** per sospendere l’importazione e **Riprendi** per continuare. Se la sorgente è cambiata, ripeti l’analisi e avvia un nuovo lotto. I percorsi invariati già acquisiti verranno saltati. **Riprova errori** ripete le letture fallite. **Annulla aggiunte non modificate** mette nel cestino solo i provvisori intatti di quel lotto. Le correzioni, i gruppi e gli esemplari confermati restano protetti.

Se hai spostato la stessa sorgente riconfigurala con `Setup.ps1 -Source "D:\Nuova posizione"`. Per una sorgente indipendente assegna anche `-SourceId seconda`. Riesegui l’analisi dopo ogni modifica. Il server legge soltanto la sorgente montata in Docker.

## Backup, ripristino ed esportazione

1. Apri **Backup e impostazioni → Crea backup completo**. Attendi il messaggio di verifica con il nome del file ZIP. Durante il lavoro puoi consultare l’archivio. La verifica del backup richiede spazio temporaneo anche sul disco dati.
2. Un backup sullo stesso disco è esposto al guasto del disco. Copia il file ZIP integro su un disco esterno. Per creare e verificare direttamente su quel disco usa, con il disco collegato, `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1 -Backups "E:\Backup Teca"`. I parametri omessi mantengono le posizioni configurate. Ripristina la destinazione locale prima di scollegare il disco. Per archivi oltre 4 GB scegli un disco compatibile con file di tali dimensioni.
3. Per recuperare la collezione esegui il setup sul nuovo PC. Inserisci il file `Teca_backup_…zip` nella cartella backup indicata in Teca senza scompattarlo. Ricarica la pagina, seleziona il file, usa **Verifica backup** e poi **Ripristina come nuovo archivio**. Controlla i conteggi e premi **Apri archivio ripristinato**. Il menu **Profilo attivo** consente di tornare al precedente. Riassocia la sorgente solo per importare nuove immagini.
4. Per una copia leggibile fuori dall’app scegli **Esporta dati**. Se ti interessa una parte del catalogo, imposta prima i filtri in Esplora e scegli **Solo ultimi risultati filtrati**. Puoi esportare JSON, CSV UTF-8 per Excel e le immagini. Il file per un ripristino integrale è quello del backup completo.

I file ZIP contengono anche dati privati e originali e non sono cifrati. Conservali su dispositivi controllati. Perdita del disco, corruzione e cancellazione accidentale sono motivi per mantenere più copie verificate.
