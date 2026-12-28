# Cubase Native 1.3.0 RC10 per macOS

[Scarica lo ZIP Universal](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568/artifacts/18086525992) · [Build e test](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568)

Salva il progetto, chiudi Cubase ed estrai lo ZIP. Verifica lo SHA-256 di Cubase-Native-RC10-1.3.10-Universal.pkg prima di aprirlo.

`cbe2f8a44212e5cca03ce0cf6ad1b7c3e492c2b8c668147f17e8f8e7de084002`

Servono Python 3.9 o successivo in `/usr/bin/python3` e un profilo compatibile. Il pacchetto è privo di firma Developer ID e notarizzazione Apple. Il programma salva una copia della configurazione modificata in ~/.codex/backup-CN6-*. Il backup non ripristina i VST3. Riavvia il client MCP e verifica che bridge_status mostri 1.3.0-rc10.

Il pacchetto RC10 corretto e i tre VST3 riportano 1.3.10. Il server mantiene 1.3.0-rc10. Se il vecchio installer 1.3.0.10 ha lasciato Monitor 0.4.0 sul disco, chiudi Cubase e installa il nuovo PKG direttamente. Non serve rimuovere gli insert. Il controllo finale verifica i binari e i file di versione dei VST3 tramite SHA-256. Se fallisce consulta il registro di installazione. Dopo il riavvio controlla che Cubase Monitor mostri RC10, Freeze e Clear. La ricevuta del pacchetto da sola non identifica il binario caricato.

## Monitor RC10

[Immagini di collaudo con segnali sintetici](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/52375890568/artifacts/18085458881)

1. Inserisci un Monitor sul kick e uno sul basso. Assegna i ruoli Kick e Bass. Nel Monitor del basso seleziona Kick in Reference. Usa un solo progetto.
2. In Spectrum scegli 20–300 Hz. Hold mantiene i picchi. Freeze congela la lettura. Clear cancella la cronologia visiva. Reset mix agisce invece sul suono.
3. In Phase i punti indicano la fase del bus meno quella della reference, in mono. Occorrono almeno cinque finestre allineate sopra −60 dBFS e coerenza al quadrato di almeno 0,72. Un vuoto indica dati insufficienti. Il colore rosa segnala una perdita superiore a 3 dB rispetto alla somma delle potenze.
4. L’oscilloscopio mostra 180 ms. Kick trigger indica un attacco rilevato. In Free run manca un attacco affidabile. La curva viola rappresenta la somma campione per campione. Due segnali identici danno +3,01 dB rispetto alla somma delle potenze. Lag positivo indica che il bus è in ritardo. Se il confronto è ambiguo entro ±12 ms, la stima viene nascosta.
5. In Masking le tacche oro indicano attacchi. La percentuale indica quanto spesso entrambe le tracce superano −48 dBFS nella banda. Le finestre brevi privilegiano il tempo. Per il sub usa Spectrum o Phase.

Il report MCP usa finestre da 8.192 campioni e omette l’angolo quando le misure sono instabili. Il grafico Phase usa finestre più lunghe. Le misure possono differire. Il timer grafico punta a 60 Hz. Le prestazioni effettive dipendono dal sistema.

## Primo confronto

Ricarica la reference, soprattutto sopra i 64 kHz. Indica in secondi l'inizio e la fine del chorus prima dell'importazione. Attiva Loop average, avvia il passaggio equivalente e azzera i meter. Il profilo tonale usa dieci bande. Per le basse usa 32.768 campioni a 44,1 e 48 kHz e 65.536 a 88,2 e 96 kHz. Il grafico di fase usa queste stesse lunghezze.

## Anteprima e ripristino

Lavora su una copia. Usa Balance sullo Stereo Out e Monitor su gruppi indipendenti. Servono Kick e almeno un altro ruolo attivo. Evita il doppio conteggio del kick nel gruppo Drums. Controlla che la registrazione sia ferma e avvia il loop. Chiedi auto_mix con action preview. Dopo aver verificato le proposte, usa apply_preview con il relativo preview_id entro 120 secondi nella stessa sessione. Controlla status e mix_state. Se il master arriva a −0,3 dBFS di picco campione o oltre, il server tenta il ripristino.

Monitor parte neutro. L'elaborazione avviene dentro l'insert e può restare nel progetto salvato. Per annullare usa auto_mix con action undo prima di chiudere il server oppure Reset mix sul singolo Monitor. Il test MCP è simulato. Controlla in Cubase la riproduzione, la latenza e il consumo CPU.

## Etichette automatiche

`rack_list` indica la fonte in `label_source`. Il nome manuale del Rack ha priorità, seguito dal nome ricevuto da Cubase, dall’alias locale e infine dalla stima audio. Per i Rack senza nome, riproduci una sezione rappresentativa per almeno otto secondi. Il rilevatore analizza il primo canale prima degli effetti e cerca due finestre consecutive concordi di quattro secondi. Il risultato può essere Kick, Bass o nessuna etichetta. Le stime duplicate vengono scartate. Verifica le stime sul progetto prima di intervenire sul mix.

## Trasporto
- transport_status interroga Cubase e mostra i dati ricevuti, inclusi BPM, posizione primaria e secondaria, locatori, Cycle e stato di registrazione. Valori assenti indicano dati non ancora ricevuti.
- transport_play e transport_stop seguono il trasporto del progetto. transport_pause riposiziona il cursore sulla posizione musicale campionata prima dello stop. La precisione dipende dalla frequenza di aggiornamento di MIDI Remote.
- transport_locate richiede il trasporto fermo. Esempio: bar=17, beat=1, sixteenth=1, tick=0. transport_loop con enabled=true o false usa i locatori esistenti.
- transport_analyze con bars=8 oppure 16 parte da fermo. start_bar=0 usa l'inizio della battuta corrente. Con start_bar=17 e bars=8 il driver richiede lo stop all'arrivo alla battuta 25. La lettura avviene a intervalli, senza precisione al campione. Non spostare il cursore durante l'analisi. Cycle viene temporaneamente disattivato e ripristinato a fine passaggio. La posizione finale dipende dalle preferenze di Stop.
- Leggi analysis in transport_status fino al completamento. Sono disponibili picco, RMS mediano, True Peak se ricevuto e numero di frame per Monitor. Non vengono registrati file audio. Il riepilogo resta in memoria fino al prossimo passaggio o riavvio. Verifica signal, warnings e stato. transport_stop annulla. Limite 120 secondi. Il driver richiede lo stop se non riceve conferme per 4 secondi durante il passaggio. Se si chiude il client controlla manualmente Stop e Cycle.
- Collaudo eseguito in simulazione. Verificare su Cubase prima di lavorare sul progetto definitivo. Il profilo Control aggiornato offre 29 strumenti.

## Documentazione delle versioni precedenti
# Cubase Native 1.3.0 RC5

Con il profilo cubase_control RC4 già configurato, estrai lo ZIP, apri Terminale nella cartella estratta ed esegui /bin/sh Aggiorna.command. Riavvia il client. Controlla bridge_status e rack_identify. Lo script salva un backup config.pre-rc5-* in ~/.codex e installa una copia stabile in ~/Library/Application Support/CubaseNative-RC5. Per tornare indietro ripristina la sezione cubase_control dal backup.

rack_identify confronta i nomi dei Rack e dei Monitor attivi. Usa un progetto aperto alla volta. Un nome univoco non dimostra il routing audio. Per un Rack senza nome usa rack_set_label con rack, expected, label e apply=false, verifica l'anteprima, poi apply=true in Control con Rack armato. Usa label vuota per cancellare l'alias. Gli alias locali sono associati all'ID Rack e rimangono in CubaseBridge/NativeLabels. Controllali nelle copie dei progetti. I nomi VST3 hanno precedenza. Non cambia la GUI di Cubase. Il profilo aggiornato espone 20 strumenti. Non include il trasporto.

## Note precedenti RC4

# Cubase Native 1.3.0 RC4 per macOS

Server MCP autonomo per i VST3 Cubase Bridge 0.5. Richiede Python 3.9 o successivo in /usr/bin/python3. Nessun pacchetto pip. RC4 verificata in simulazione. Apple Silicon da verificare. Non sostituisce i VST3 e non aggiorna la finestra del Manager.

Lo ZIP RC4 include il server. Importalo direttamente come plugin senza reinstallare il PKG. Le istruzioni per la configurazione manuale del PKG riguardano il server RC1 separato.

## Installazione RC4

Per il profilo cubase_control standard RC2 o RC3 esegui `/bin/sh Aggiorna.command` dalla cartella estratta. Lo script esegue i test, installa CubaseNative-RC4 accanto alla precedente versione e aggiorna percorso e lista strumenti del profilo. Conserva la versione precedente e un backup config.pre-rc4-* in ~/.codex. Per tornare indietro ripristina la sezione cubase_control dal backup. Dopo l’aggiornamento riavvia il client e controlla bridge_status. L’importazione del solo plugin in Monitor non aggiorna il profilo Control.

## Strumenti RC4

1. Apri un progetto per volta. Controlla rack_list e identifica le tracce con etichette univoche. fabfilter_map richiede rack, slot e token correnti. Accetta solo Pro-Q 4, Pro-C 2 e Pro-C 3. La prima scansione esplicita legge tutte le pagine del Rack anche in bypass e scarta i valori. Restituisce numero e firma del catalogo. Con query="*" e offset a passi di 24 ottieni ID, nomi, unità, passi e automazione se esposti. Per singoli controlli usa query mirata. Cache di 32 cataloghi per sessione, refresh=true dopo variazioni strutturali. Per le modifiche usa sempre dati freschi da rack_parameters e l’anteprima. Le scale dipendono dall’istanza. Una scansione non certifica l’esito di una scrittura.
2. rack_batch accetta 1–8 ID distinti e usa fino a quattro letture parallele di Rack diversi. Le scritture seguono il percorso precedente. Gli slot di uno stesso Rack vengono interrogati in sequenza.
3. project_review acquisisce da 0,3 a 5 secondi dai Monitor che inviano dati, con un massimo di 128 istanze in cache. Ripeti lo stesso loop per le pagine successive. I ruoli suggeriti derivano dalle etichette e vanno verificati. Le coppie escludono Master e Mix. Possibile mascheramento se in almeno metà delle finestre coincidenti (minimo due) entrambi superano −55 dB nella banda con scarto massimo di 9 dB e RMS oltre −70 dB. Sono euristiche. Senza tempo o bande adeguati il confronto è incompleto.
4. compare_pass richiede chiave project scelta dall’utente, instance_id e action. Salva pre e poi post sullo stesso loop e Monitor. Servono almeno due posizioni comuni e metà della cattura più lunga. Per una reference legittimamente disponibile, riproducila attraverso un Monitor e usa reference, poi compare sulla traccia da confrontare. Vengono salvate soltanto misure. Gli scarti per banda sono corrente meno base dopo compensazione RMS numerica. Nessun effetto su ascolto o fader.
5. project_memory usa una chiave diversa per progetto e una lista di ID Rack. save sostituisce lo snapshot compatto precedente, recall mostra un Rack alla volta con offset, diff elenca le differenze. Non salva preset completi e non richiama valori nel progetto. I dati persistono in ~/Library/Application Support/CubaseBridge/NativeStudio. Per rimuoverli a server chiuso elimina i JSON interessati. Usa la stessa chiave per riaprire il confronto.
6. session_cost aggrega le ultime 256 chiamate per strumento, in byte UTF-8 del testo in uscita e millisecondi di elaborazione inclusa l’acquisizione. Se l’interprete isolato dispone di tiktoken e del vocabolario locale o200k_base, conta anche i token di quel testo. In caso contrario restituisce null. Non misura il contesto completo o la fatturazione.

Esegui anche `/usr/bin/python3 -IB test_studio.py`. I test usano dati simulati.

## Risposte compatte

- Per più slot usa rack_list con active_rack pari all’ID verificato. Il server esegue le interrogazioni locali in sequenza. Non è una fotografia simultanea. Controlla gli errori dei singoli slot.
- rack_parameters ignora gli slot in bypass. Pro-Q 4 verifica Used ed Enabled delle 24 bande e riassume forma, frequenza, gain, Q, pendenza e posizione quando esposti. Per Pro-C 2/3 legge controlli principali per nome, escludendo Release manuale se Auto Release è attivo. Il protocollo 0.5 non fornisce un flag universale di attività dei singoli parametri. Per plugin sconosciuti richiede una ricerca esplicita. Le letture mirate possono richiedere più scambi locali.
- Per modificare un parametro non incluso o in bypass usa search. Il valore normalizzato mantiene la precisione originale. Per i metadati completi richiedi full=true con offset a passi di 32.
- Riutilizza cursor come since nella stessa query. Unchanged indica assenza di variazioni, removed elenca gli ID usciti dal riepilogo. Con reset sostituisci tutto. La memoria del server mantiene fino a 64 istantanee e 2048 descrizioni strutturali. Ogni lettura ricontrolla i valori live.
- meters e mix_review riassumono livelli, correlazione, bande e avvisi. spectrum restituisce il massimo per ottava. Usa full=true per i dettagli e la fase. Le risposte compatte cambiano lo schema rispetto a RC2.

Test simulati con `/usr/bin/python3 -IB test_compact.py`. I byte misurano il JSON delle risposte, non i token né il traffico locale. RC4 da verificare su Cubase reale.

## Profilo cubase_control per il checkout Git

Dalla radice del repository esegui `/usr/bin/python3 native/control_config.py`. Copia il blocco generato in `~/.codex/config.toml`, sostituendo solo l'eventuale sezione omonima. Il comando stampa il percorso assoluto del launcher e lascia intatte le impostazioni. Rigenera il blocco se sposti la cartella. Riavvia il client e apri una sessione nuova. Usa un solo server per progetto.

Questo profilo espone 18 strumenti dei 26 disponibili e abilita Control per tutta la sessione. Per tornare in sola lettura rimuovi `--control` dagli argomenti e riavvia. I comandi Auto Mix e apply_preview richiedono il profilo completo. I percorsi JSON sotto indicano l'installazione di sistema del PKG, da adattare al checkout. Esegui il test dalla cartella native.

## Installazione alternativa

1. Conserva una copia del progetto. Arresta il server del Manager 0.5 per liberare la porta di telemetria. Per i soli Rack la porta non serve. Evita altri client che scrivono sugli stessi slot.
2. Installa il PKG locale non firmato solo se ne hai verificato la provenienza. In alternativa usa la cartella estratta dallo ZIP e sostituisci il percorso di launch.sh nei JSON con quello assoluto effettivo. Non disattivare le protezioni di macOS.
3. In un client MCP locale che supporta stdio registra la voce cubase-native di Monitor.json nella sezione mcpServers. Conserva tutte le altre voci. Il pacchetto non modifica la configurazione del client. Disattiva la vecchia registrazione cubase-bridge nel client durante la prova. Riavvia il client e apri una sessione nuova. Per i client che supportano il formato plugin dello ZIP sono inclusi anche manifest e .mcp.json in modalità Monitor.
4. Chiedi bridge_status, tools/list e rack_list. Il nome server atteso è cubase-native, versione 1.3.0-rc4, con 26 strumenti. In Cubase apri il progetto e verifica che le istanze siano attive. Usa etichette univoche per identificare kick e tom. Non associare gli ID per ordine.
5. Per modificare l'audio usa al posto di Monitor.json la configurazione Control.json. L'opzione --control autorizza il processo per tutta la sessione, indipendentemente dal Manager. Solo un client fidato su una copia del progetto. Il Rack richiede anche Controllo AI attivo. I comandi sui Monitor agiscono per ruolo, un solo progetto e un solo bus per ruolo. Per revocare arresta il processo e ripristina la configurazione Monitor. --assistant consente anche note.

## Accesso ed errori

Il client deve poter avviare il server locale e consentire accesso alla cartella ~/Library/Application Support/CubaseBridge/Racks. La lettura dello stato usa i file .live degli ultimi 4 secondi. Anche rack_parameters deve scrivere una richiesta .cmd e leggere la risposta .reply. Se mailbox_writable è false, verifica i permessi del processo ospite per quella cartella. Una sandbox che nega l'accesso resta un limite. Nessuna modifica automatica dei permessi.

Il canale MCP e i Rack non usano HTTP o TCP. I VST3 Monitor e Balance 0.5 inviano ancora i dati via UDP locale 48761. Il listener parte su richiesta con meters. Occorrono la porta libera e accesso alla cartella padre per conferme e comandi di mix. In caso di porta occupata o vietata resta disponibile il percorso Rack se autorizzato. Il server non controlla il trasporto MIDI, i fader della MixConsole o il caricamento di nuovi effetti. I cambi di gain Auto Mix interessano i Monitor.

## Prova

Da Terminale dopo l'installazione esegui il test isolato, che usa solo dati simulati.

    /usr/bin/python3 -I -B test_native.py

Nel client chiedi rack_list e poi rack_parameters con rack e token completi dello slot e search Threshold per Pro-C 2. Usa rack_edit con apply false e una lista changes di id, expected e value normalizzati. Verifica requested_text, poi usa apply true sui soli valori approvati e rileggi. Il bypass è separato. rack_undo ripristina l'ultimo stato dello slot e può sovrascrivere modifiche manuali successive. Se manca la risposta rileggi prima di riprovare.

Per il mix tieni il loop attivo. Usa auto_mix con action preview, poi apply_preview con il preview_id nella stessa sessione entro 120 secondi. Se cambia il passaggio, i valori restano quelli approvati. Se cambia lo stato dei bus l'operazione può essere respinta. I controlli successivi possono causare un ripristino. Verifica status e mix_state. La modalità apply diretta è disabilitata. Per annullare usa auto_mix con action undo prima di chiudere il server. Nessun salvataggio del progetto automatico.

Per tornare alla versione precedente arresta cubase-native, rimuovi la relativa registrazione e riattiva il precedente server. Il PKG installa solo in /Library/Application Support/CubaseNative.

