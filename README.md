# Cubase Bridge + Monitor
AI-powered Cubase integration with real-time VST3 audio analysis and MCP bridge

Independent project, unaffiliated with Steinberg.

Prototipo 0.2.0 per Cubase su macOS. Analizzatore VST3 JUCE e server MCP stdio con controllo MIDI opzionale. Le misure viaggiano via UDP su localhost, porta 48761. Nessun audio viene trasmesso.

## Build su GitHub
Ogni push su main avvia Actions → Cubase Bridge macOS Universal. È disponibile anche Run workflow. Aprire una build riuscita e scaricare Cubase-Bridge-Universal dalla sezione Artifacts.

1. Estrarre il download. Verificare con shasum -a 256 -c SHA256SUMS nella cartella estratta.
2. Con Cubase chiuso, installare Cubase-Bridge-Universal.pkg. Destinazione /Library/Audio/Plug-Ins/VST3 per tutti gli utenti. Evitare duplicati nella cartella VST3 utente. Build di sviluppo, firma ad hoc del plugin, PKG privo di firma Developer ID e notarizzazione. macOS può bloccare l’installazione.
3. Estrarre Cubase-Bridge.zip in una posizione stabile. Con Python 3.12 disponibile, eseguire bash Setup.command dalla cartella Bridge. Richiede Internet per installare le dipendenze. Avviare bash Monitor.command.
4. Seguire LEGGIMI.md dal punto 3 della prima installazione. Adattare i percorsi a Bridge. Per rimuovere il plugin installato via PKG usare la cartella di sistema sopra indicata.

I test automatici usano dati sintetici e una porta MIDI simulata. Verificare in Cubase su una copia del progetto. Il controllo è disattivato finché CUBASE_BRIDGE_PORT è vuota. Nessuna conferma di stato dal mixer.

## Sorgenti
Per compilare sul Mac seguire LEGGIMI.md dall'inizio. JUCE 8.0.6 viene scaricato durante la build. Verificare i termini delle dipendenze prima di distribuire binari. Nessuna licenza di riutilizzo dei sorgenti del progetto è stata scelta.

## Monitor 0.2.0

Inserisci due istanze, assegna Kick e Bass e avvia il playback. Sul basso scegli Kick in Reference. Il suffisso identifica l'istanza nella sessione. Reference si azzera chiudendo la finestra. Per il confronto non serve avviare Python. Le due istanze devono condividere processo e modulo VST3. Se hai più progetti aperti, seleziona solo tracce dello stesso progetto.

- Spectrum: spettri 20–300 Hz, ampiezza per bin FFT con finestra Hann, media energetica dei due canali. Verde per il bus, ambra per il riferimento.
- Phase: differenza angolare per bin tra le somme mono, bus meno riferimento. I punti sotto -60 dBFS su una delle due tracce vengono esclusi. Una curva vuota può indicare livello insufficiente.
- Masking: livello minore dei due segnali per bin. Un picco indica energia comune, da verificare all'ascolto. Non è un modello di mascheramento percettivo.
- AI Analysis: mostra l'ultima nota inviata dal client MCP. Chiedere al client di eseguire meters durante il playback, interpretare i dati e chiamare send_advice con instance_id completo e message (max 400 caratteri, 6 righe). Usare entro 5 minuti, testo vuoto per cancellare. Il bridge fornisce al client i meter e le cinque bande, non i grafici FFT. Non contiene un modello AI. Nessuna regolazione automatica.

Il confronto richiede stessa frequenza e identico campione di inizio indicato dall'host su finestre da 8192 campioni. Nessuna correzione dei ritardi del routing. In caso di loop molto brevi o tracce sospese potrebbero mancare dati. Lo stato in basso indica ricezione negli ultimi 10 secondi. Note e marcatori rimangono in ~/Library/Application Support/CubaseBridge e possono essere eliminati a programma chiuso. L'ID cambia ricaricando il plugin. Non inserire dati riservati nelle note.
