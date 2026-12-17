# Cubase Bridge 0.4.0

**[Guida al mix automatico e al Mid/Side](AUTO-MIX.md)** · [Compilazione e installer per macOS](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50070097135)

La versione 0.4 include Manager, due VST3 e lo ZIP di configurazione. Il DSP di Monitor è disattivato all’inizio e può cambiare l’audio quando autorizzi Control. La modalità Assistant permette di inviare note. Usa una copia del progetto.

![Esempio Mid/Side del basso con dati simulati](docs/Mid-Side.png)

## Archivio della versione 0.3.0

Versione di sviluppo da provare su una copia del progetto. I due VST3 funzionano anche senza Python. Il pacchetto di installazione non è firmato né notarizzato da Apple. I plugin hanno firma ad hoc.

## Cubase Bridge Manager

**Scarica l’app per macOS** · [Apple Silicon](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733/artifacts/17110608394) · [Intel](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733/artifacts/17111700176) · [Test su macOS](https://github.com/gio-dev-bio/cubase-bridge/actions/runs/50044059733)

![Cubase Bridge Manager](docs/Cubase-Bridge-Manager.png)

1. Accedi a GitHub e scarica lo ZIP per il tuo Mac. Estrailo, apri il DMG e trascina **Cubase Bridge** in **Applicazioni**. Python e server sono inclusi. L’app ha firma ad hoc e non è notarizzata da Apple.
2. Chiudi il vecchio Bridge o Monitor.command per liberare la porta UDP 48761. Apri l’app e premi **Verifica connessione**. Il test locale può riuscire anche con Cubase chiuso.
3. Scegli **Configura client…** e seleziona il file JSON del client con la sezione `mcpServers`. Dopo la conferma, l’app salva una copia di sicurezza e aggiorna la voce `cubase-bridge`. Puoi anche usare **Copia configurazione**. Riavvia il client.
4. Per verificare il collegamento con Cubase, riproduci una traccia con Monitor o Balance inserito e chiedi al client di eseguire `meters`. Verifica che compaiano i bus previsti.

Chiudendo la finestra, il server resta attivo. Usa l’icona nella barra dei menu per riaprire l’app oppure **Esci** per arrestarla. Il riavvio azzera le acquisizioni A/B. I controlli MIDI sono disattivati nel Manager. I link agli archivi GitHub scadono il 17 marzo 2027.

## Installazione separata dei plug-in VST3

1. Estrai l’archivio e verifica entrambi i file con `shasum -a 256 -c SHA256SUMS` dalla cartella estratta.
2. Chiudi Cubase e apri `Cubase-Bridge-Universal.pkg`. Controlla che non esistano doppioni nella cartella VST3 utente.
3. Riapri Cubase. Inserisci Cubase Monitor su kick e basso. Imposta i ruoli Kick e Bass. Sul basso scegli Kick come Reference e attendi Aligned durante la riproduzione.
4. Metti Cubase Balance come ultimo insert su Stereo Out. Apri Vectorscope per controllare l’immagine stereo. Una linea verticale indica segnale comune, una orizzontale indica polarità opposta. Tonal balance riporta al grafico delle frequenze.

## Alternativa per chi usa il Bridge da Terminale

Estrai Cubase-Bridge.zip in una cartella stabile. Con Python 3.12 installato, apri il Terminale nella cartella Bridge ed esegui `bash Setup.command` e poi `bash Monitor.command`. Riproduci il progetto e verifica gli ID. Ferma il monitor con Ctrl+C prima di connettere il client MCP. Usa la versione del Bridge inclusa nel pacchetto.

## Analisi del master

Con Load WAV / AIFF puoi caricare una reference mono o stereo (40–192 kHz, massimo 20 minuti, almeno 3 secondi attivi). Lascia aperta la finestra durante la lettura. Usa un estratto del drop per confrontare sezioni simili. Show delta mostra gli scostamenti rispetto al riferimento. Ambra indica uno scostamento oltre la tolleranza, rosso indica almeno 3 secondi consecutivi nella stessa direzione. Il comando MCP master_check riassume gli scostamenti e la correlazione.

Il pacchetto 0.2.0 contiene solo Monitor. Per 0.3.0 usare la versione corrispondente del bridge. La build dei VST3 si avvia manualmente.

Sul master posizionare Cubase Balance come ultimo insert. Riprodurre la sola reference per 10 secondi attivi con Learn reference, evitando una doppia elaborazione. Tornare al mix e premere Reset meters. Confrontare sezioni simili. Le dieci bande sono normalizzate per energia, con tolleranza predefinita ±3 dB. Dopo un salto o un loop la loudness integrata riparte. I picchi ai confini possono sfuggire. Verificare sempre con un meter validato.

Il bridge aggiunge spectrum, mix_review, trend, key_candidates, snapshot, mapped_control e measure_change. Consultare README.md per il mapping. Nel Bridge da Terminale i controlli estesi sono disabilitati salvo CUBASE_BRIDGE_WRITE=1. La destinazione MIDI dipende dalle assegnazioni di Cubase e non viene selezionata tramite ID.

