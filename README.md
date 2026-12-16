# Cubase Bridge + Monitor
AI-powered Cubase integration with real-time VST3 audio analysis and MCP bridge

Independent project, unaffiliated with Steinberg.

Prototipo 0.1.0 per Cubase su macOS. Analizzatore VST3 JUCE e server MCP stdio con controllo MIDI opzionale. Le misure viaggiano via UDP su localhost, porta 48761. Nessun audio viene trasmesso.

## Build su GitHub
Ogni push su main avvia Actions → Cubase Bridge macOS Universal. È disponibile anche Run workflow. Aprire una build riuscita e scaricare Cubase-Bridge-Universal dalla sezione Artifacts.

1. Estrarre il download. Verificare con shasum -a 256 -c SHA256SUMS nella cartella estratta.
2. Con Cubase chiuso, installare Cubase-Bridge-Universal.pkg. Destinazione /Library/Audio/Plug-Ins/VST3 per tutti gli utenti. Evitare duplicati nella cartella VST3 utente. Build di sviluppo, firma ad hoc del plugin, PKG privo di firma Developer ID e notarizzazione. macOS può bloccare l’installazione.
3. Estrarre Cubase-Bridge.zip in una posizione stabile. Con Python 3.12 disponibile, eseguire bash Setup.command dalla cartella Bridge. Richiede Internet per installare le dipendenze. Avviare bash Monitor.command.
4. Seguire LEGGIMI.md dal punto 3 della prima installazione. Adattare i percorsi a Bridge. Per rimuovere il plugin installato via PKG usare la cartella di sistema sopra indicata.

I test automatici usano dati sintetici e una porta MIDI simulata. Verificare in Cubase su una copia del progetto. Il controllo è disattivato finché CUBASE_BRIDGE_PORT è vuota. Nessuna conferma di stato dal mixer.

## Sorgenti
Per compilare sul Mac seguire LEGGIMI.md dall'inizio. JUCE 8.0.6 viene scaricato durante la build. Verificare i termini delle dipendenze prima di distribuire binari. Nessuna licenza di riutilizzo dei sorgenti del progetto è stata scelta.
