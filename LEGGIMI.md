# Anteprima sorgenti 0.3.0 — non compilata

Con Load WAV / AIFF puoi caricare una reference mono o stereo (40–192 kHz, massimo 20 minuti, almeno 3 secondi attivi). Lascia aperta la finestra durante la lettura. Usa un estratto del drop per confrontare sezioni simili. Show delta mostra gli scostamenti rispetto al riferimento. Ambra indica uno scostamento oltre la tolleranza, rosso indica almeno 3 secondi consecutivi nella stessa direzione. Il comando MCP master_check riassume gli scostamenti e la correlazione.

Il pacchetto 0.2.0 contiene solo Monitor. Per 0.3.0 usare la versione corrispondente del bridge. Le build GitHub sono manuali.

Sul master posizionare Cubase Balance come ultimo insert. Riprodurre la sola reference per 10 secondi attivi con Learn reference, evitando una doppia elaborazione. Tornare al mix e premere Reset meters. Confrontare sezioni simili. Le dieci bande sono normalizzate per energia, con tolleranza predefinita ±3 dB. Dopo un salto o un loop la loudness integrata riparte. I picchi ai confini possono sfuggire. Verificare sempre con un meter validato.

Il bridge aggiunge spectrum, mix_review, trend, key_candidates, snapshot, mapped_control e measure_change. Consultare README.md per il mapping. I controlli estesi sono disabilitati salvo CUBASE_BRIDGE_WRITE=1. La destinazione MIDI dipende dalle assegnazioni di Cubase e non viene selezionata tramite ID.

---

## Cubase Bridge + Monitor | macOS

Prototipo sorgente per Cubase Pro 16. Testare su una copia di progetto. Richiede connessione durante la build, Xcode Command Line Tools e Python 3.12 (3.10–3.11 ammessi). Da Terminale, se necessario, eseguire xcode-select --install e installare Python 3.12 da python.org. Con Homebrew è possibile usare brew install python@3.12.

## Prima installazione
1. Chiudere Cubase. Estrarre cubase-bridge in una cartella stabile e scrivibile, per esempio ~/Music/cubase-bridge.
2. Da Terminale entrare nella cartella con cd ~/Music/cubase-bridge e lanciare bash Installa.command. Lo script crea .venv, esegue i test, scarica JUCE 8.0.6 verificando SHA-256, compila il VST3 Universal, verifica le architetture e applica una firma locale ad hoc. Nessuna notarizzazione. In caso di errore leggere installazione.log. Non richiede sudo. Non spostare la cartella dopo la build.
3. Avviare Cubase. Inserire Cubase Monitor come ultimo insert su Kick, Bass e Stereo Out. Aprire ogni istanza e scegliere Bus rispettivamente Kick, Bass e Mix. Il selettore assegna solo una etichetta. Usare Reference per scegliere una seconda istanza in riproduzione.
4. Eseguire bash Monitor.command e riprodurre 16 battute. Devono comparire tre ID. Controllare che i livelli cambino e che il bypass non cambi il suono. Fermare con Ctrl+C prima di usare MCP. Se mancano dati, verificare insert attivo, riproduzione, sospensione dei canali silenziosi e porta UDP 48761 libera.

## Lettura
MAX è il massimo sample peak nella cattura, RMS e LR sono RMS stereo e correlazione L/R dell'ultima finestra. Seguono RMS stimati in dBFS nelle bande 20–60, 60–120, 120–300, 300–4000, 4000–20000 Hz. FFT Hann di 8192 campioni (186 ms a 44,1 kHz). Silenzio a -120, LR indeterminata resa come 0. Mono duplicato. Nessuna compensazione temporale tra istanze. Le misure di due canali separati non consentono di stabilire la fase reciproca. Il numero seq può saltare se il worker resta indietro. Usare in playback normale. Nessun LUFS o true peak in questa versione.

## Controllo MIDI opzionale
In Configurazione MIDI Audio > Studio MIDI aprire Driver IAC, creare un bus dedicato cubase-bridge e attivarlo. Eseguire dalla cartella:
    
    .venv/bin/python bridge.py ports
    export CUBASE_BRIDGE_PORT='nome esatto della porta restituita'

In Cubase creare una superficie MIDI Remote con ingresso su quel bus e senza ritorno verso lo stesso bus. Escluderlo da All MIDI Inputs per non registrare i comandi sulle tracce. Definire cinque pulsanti momentanei sul canale MIDI 16 (indice 15). Nel Mapping Assistant associare la pressione, senza seconda azione al rilascio, secondo la tabella.

| comando | CC | azione |
|---|---|---|
| play |20| Avvia |
| stop |21| Ferma |
| loop |22| Attiva/disattiva ciclo |
| mute |23| Mute canale selezionato |
| solo |24| Solo canale selezionato |

Provare prima .venv/bin/python bridge.py stop e poi play. Ogni pulsante invia 127 e 0. Verificare una singola commutazione per impulso. Nessuna conferma di stato dal mixer. Per disabilitare eseguire unset CUBASE_BRIDGE_PORT. Non attivare il controllo nel client prima della verifica manuale.

## Server MCP locale
Per un client compatibile con MCP stdio impostare come eseguibile /bin/bash e come unico argomento il percorso assoluto a Bridge.command. Esempio di configurazione da adattare al client e al nome utente:

    {"mcpServers":{"cubase-bridge":{"command":"/bin/bash","args":["/Users/NOME/Music/cubase-bridge/Bridge.command"]}}}

Il client avvia il processo. Chiedere di chiamare meters con seconds pari a 2 durante la riproduzione. Solo un lettore alla volta. Per abilitare control impostare anche la variabile CUBASE_BRIDGE_PORT nell'ambiente del server. Lasciare la conferma manuale delle azioni nel client. Non si installa automaticamente in alcun client. La compatibilità con il client desktop specifico va verificata. In alternativa usare .venv/bin/python bridge.py meters e condividere il JSON.

Il plugin invia solo metriche via UDP localhost senza autenticazione. Altri processi locali possono leggerle o simularle. Nessun audio inviato al bridge, nessun comando via UDP. Il client MCP può condividere i risultati con il proprio servizio remoto.

## Verifica e rimozione
Test eseguiti in Linux con GCC e Python 3.12: sintassi C++ con header JUCE, DSP di base, client/server MCP con pacchetti sintetici, uscita MIDI simulata. Da verificare su macOS: build, scansione VST3, FFT su segnale reale, IAC, carico e routing. Per disinstallare chiudere Cubase, rimuovere il bundle Cubase Monitor.vst3 dalla cartella utente ~/Library/Audio/Plug-Ins/VST3, la configurazione MCP, la superficie e il bus dedicati e la cartella cubase-bridge. Per redistribuire verificare le condizioni di licenza JUCE.
