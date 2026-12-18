# Cubase Native 1.3.0 RC2 per macOS

Server MCP autonomo per i VST3 Cubase Bridge 0.5. Richiede Python 3.9 o successivo in /usr/bin/python3. Nessun pacchetto pip. Testato su Intel con Python 3.9.6. Apple Silicon da verificare. Non sostituisce i VST3 e non aggiorna la finestra del Manager.

Lo ZIP RC2 include il server. Importalo direttamente come plugin senza reinstallare il PKG. Le istruzioni per la configurazione manuale del PKG riguardano il server RC1 separato.

## Profilo cubase_control per il checkout Git

Dalla radice del repository esegui `/usr/bin/python3 native/control_config.py`. Copia il blocco generato in `~/.codex/config.toml`, sostituendo solo l'eventuale sezione omonima. Il comando stampa il percorso assoluto del launcher e lascia intatte le impostazioni. Rigenera il blocco se sposti la cartella. Riavvia il client e apri una sessione nuova. Usa un solo server per progetto.

Questo profilo espone 12 strumenti dei 20 disponibili e abilita Control per tutta la sessione. Per tornare in sola lettura rimuovi `--control` dagli argomenti e riavvia. I comandi Auto Mix e apply_preview richiedono il profilo completo. I percorsi JSON sotto indicano l'installazione di sistema del PKG, da adattare al checkout. Esegui il test dalla cartella native.

## Installazione alternativa

1. Conserva una copia del progetto. Arresta il server del Manager 0.5 per liberare la porta di telemetria. Per i soli Rack la porta non serve. Evita altri client che scrivono sugli stessi slot.
2. Installa il PKG locale non firmato solo se ne hai verificato la provenienza. In alternativa usa la cartella estratta dallo ZIP e sostituisci il percorso di launch.sh nei JSON con quello assoluto effettivo. Non disattivare le protezioni di macOS.
3. In un client MCP locale che supporta stdio registra la voce cubase-native di Monitor.json nella sezione mcpServers. Conserva tutte le altre voci. Il pacchetto non modifica la configurazione del client. Disattiva la vecchia registrazione cubase-bridge nel client durante la prova. Riavvia il client e apri una sessione nuova. Per i client che supportano il formato plugin dello ZIP sono inclusi anche manifest e .mcp.json in modalità Monitor.
4. Chiedi bridge_status, tools/list e rack_list. Il nome server atteso è cubase-native, versione 1.3.0-rc2, con 20 strumenti. In Cubase apri il progetto e verifica che le istanze siano attive. Usa etichette univoche per identificare kick e tom. Non associare gli ID per ordine.
5. Per modificare l'audio usa al posto di Monitor.json la configurazione Control.json. L'opzione --control autorizza il processo per tutta la sessione, indipendentemente dal Manager. Solo un client fidato su una copia del progetto. Il Rack richiede anche Controllo AI attivo. I comandi sui Monitor agiscono per ruolo, un solo progetto e un solo bus per ruolo. Per revocare arresta il processo e ripristina la configurazione Monitor. --assistant consente anche note.

## Accesso ed errori

Il client deve poter avviare il server locale e consentire accesso alla cartella ~/Library/Application Support/CubaseBridge/Racks. La lettura dello stato usa i file .live degli ultimi 4 secondi. Anche rack_parameters deve scrivere una richiesta .cmd e leggere la risposta .reply. Se mailbox_writable è false, verifica i permessi del processo ospite per quella cartella. Una sandbox che nega l'accesso resta un limite. Nessuna modifica automatica dei permessi.

Il canale MCP e i Rack non usano HTTP o TCP. I VST3 Monitor e Balance 0.5 inviano ancora i dati via UDP locale 48761. Il listener parte su richiesta con meters. Occorrono la porta libera e accesso alla cartella padre per conferme e comandi di mix. In caso di porta occupata o vietata resta disponibile il percorso Rack se autorizzato. Il server non controlla il trasporto MIDI, i fader della MixConsole o il caricamento di nuovi effetti. I cambi di gain Auto Mix interessano i Monitor.

## Prova

Da Terminale dopo l'installazione esegui il test isolato, che usa solo dati simulati.

    /usr/bin/python3 -I -B test_native.py

Nel client chiedi rack_list e poi rack_parameters con rack e token completi dello slot e search Threshold per Pro-C 2. Usa rack_edit con apply false e una lista changes di id, expected e value normalizzati. Verifica requested_text, poi usa apply true sui soli valori approvati e rileggi. Il bypass è separato. rack_undo ripristina l'ultimo stato dello slot e può sovrascrivere modifiche manuali successive. Se manca la risposta rileggi prima di riprovare.

Per il mix tieni il loop attivo. Usa auto_mix con action preview, poi apply_preview con il preview_id nella stessa sessione entro 120 secondi. Se cambia il passaggio, i valori restano quelli approvati. Se cambia lo stato dei bus l'operazione può essere respinta. I controlli successivi possono causare un ripristino. Verifica status e mix_state. auto_mix con action apply ricalcola. Per annullare usa auto_mix con action undo prima di chiudere il server. Nessun salvataggio del progetto automatico.

Per tornare alla versione precedente arresta cubase-native, rimuovi la relativa registrazione e riattiva il precedente server. Il PKG installa solo in /Library/Application Support/CubaseNative.
