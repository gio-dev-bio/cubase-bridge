# Cubase Bridge

## Cubase Native 1.3.0-rc4

[Guida al controllo MCP](native/LEGGIMI.md) · [Sorgenti](native/)

Con i VST3 Bridge 0.5 già installati puoi leggere e modificare gli effetti ospitati in Cubase Rack, gestire bypass e annullamento e analizzare il mix senza il Manager. Dalla radice del repository esegui `/usr/bin/python3 native/control_config.py` per generare il profilo locale con 18 strumenti. La guida spiega anche come usare il profilo completo per Auto Mix. RC3 introduce risposte compatte, bande attive, aggiornamenti differenziali e analisi locale. La lettura su Intel è stata verificata con RC2. RC4 aggiunge la mappatura su richiesta di Pro-Q 4 e Pro-C 2/3, la lettura parallela dei Rack, l’analisi per progetto, i confronti PRE/POST e reference, la memoria locale e le statistiche delle chiamate. Test in simulazione. La scrittura su un progetto reale resta da collaudare.

## Versione precedente 0.3.0 · macOS Universal

Il download seguente contiene gli analizzatori della 0.3.0. Per il controllo degli effetti serve Cubase Rack 0.5 separato.

Versione di sviluppo da provare su una copia del progetto. I due VST3 funzionano anche senza Python. Il pacchetto di installazione non è firmato né notarizzato da Apple. I plugin hanno firma ad hoc.

## Installazione del pacchetto

1. Estrai l’archivio e verifica entrambi i file con `shasum -a 256 -c SHA256SUMS` dalla cartella estratta.
2. Chiudi Cubase e apri `Cubase-Bridge-Universal.pkg`. Controlla che non esistano doppioni nella cartella VST3 utente.
3. Riapri Cubase. Inserisci Cubase Monitor su kick e basso. Imposta i ruoli Kick e Bass. Sul basso scegli Kick come Reference e attendi Aligned durante la riproduzione.
4. Metti Cubase Balance come ultimo insert su Stereo Out. Apri Vectorscope per controllare l’immagine stereo. Una linea verticale indica segnale comune, una orizzontale indica polarità opposta. Tonal balance riporta al grafico delle frequenze.

## Bridge facoltativo

Estrai Cubase-Bridge.zip in una cartella stabile. Con Python 3.12 installato, apri il Terminale nella cartella Bridge ed esegui `bash Setup.command` e poi `bash Monitor.command`. Riproduci il progetto e verifica gli ID. Ferma il monitor con Ctrl+C prima di connettere il client MCP. Usa la versione del Bridge inclusa nel pacchetto.

## Analisi del master

Con Load WAV / AIFF puoi caricare una reference mono o stereo (40–192 kHz, massimo 20 minuti, almeno 3 secondi attivi). Lascia aperta la finestra durante la lettura. Usa un estratto del drop per confrontare sezioni simili. Show delta mostra gli scostamenti rispetto al riferimento. Ambra indica uno scostamento oltre la tolleranza, rosso indica almeno 3 secondi consecutivi nella stessa direzione. Il comando MCP master_check riassume gli scostamenti e la correlazione.

Il pacchetto 0.2.0 contiene solo Monitor. Per 0.3.0 usare la versione corrispondente del bridge. Le build GitHub sono manuali.

Sul master posizionare Cubase Balance come ultimo insert. Riprodurre la sola reference per 10 secondi attivi con Learn reference, evitando una doppia elaborazione. Tornare al mix e premere Reset meters. Confrontare sezioni simili. Le dieci bande sono normalizzate per energia, con tolleranza predefinita ±3 dB. Dopo un salto o un loop la loudness integrata riparte. I picchi ai confini possono sfuggire. Verificare sempre con un meter validato.

Il bridge aggiunge spectrum, mix_review, trend, key_candidates, snapshot, mapped_control e measure_change. Consultare README.md per il mapping. I controlli estesi sono disabilitati salvo CUBASE_BRIDGE_WRITE=1. La destinazione MIDI dipende dalle assegnazioni di Cubase e non viene selezionata tramite ID.
