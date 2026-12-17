# Cubase Rack 0.5.0 · guida rapida

Cubase Rack è un effetto VST3 per macOS. Ospita fino a tre effetti VST3 in serie, nell’ordine da 01 a 03. Il Manager può leggerne i parametri e inviare modifiche mirate. Gli effetti di terze parti restano sul Mac e richiedono le rispettive licenze.

## Prima apertura

1. Salva una copia del progetto. Chiudi Cubase e Cubase Bridge. Installa il pacchetto della suite per il tuo Mac. Contiene Rack, Monitor, Balance, Manager, server MCP e lo ZIP di configurazione. Il pacchetto di sviluppo non è firmato con Developer ID né notarizzato.
2. Avvia il Manager. **Verifica connessione** deve rilevare 20 strumenti. La verifica del server è indipendente dai plug-in caricati in Cubase.
3. In Cubase inserisci **Cubase Rack** su una traccia o un gruppo mono o stereo. Scrivi un nome univoco come *Bass dopo ducking*. Il nome è manuale e l’ID di sei caratteri aiuta a distinguere più rack.
4. A trasporto fermo premi **Carica catena** su un rack vuoto. Se un file manca, usa **Scegli**. Per scegliere manualmente sono ammesse le cartelle VST3 di sistema e utente in Library/Audio/Plug-Ins. Il rack carica il primo effetto compatibile del bundle selezionato. Gli strumenti virtuali sono esclusi.
5. Premi **Apri** per controllare i preset e i livelli di ciascun effetto. Lo stato iniziale degli slot è **Bypass**. Premi il pulsante per passare ad **Attivo**. Attiva uno slot per volta e confronta allo stesso volume percepito. Usa **Su** e **Giu** per spostare l’effetto con le sue regolazioni. Rimuovi e Scegli sostituiscono lo stato dello slot.
6. Per le misure metti **Cubase Monitor** dopo il rack e **Cubase Balance** alla fine di Stereo Out. Se vuoi usare gli effetti esterni in esclusiva verifica che Monitor sia in modalità Dry. Il pulsante Mix automatico del Manager continua ad applicare il DSP interno di Monitor.

## Catena di partenza

| Slot | Effetto cercato | Prima prova |
|---|---|---|
| 01 | FabFilter Pro-Q 4 | Individua le risonanze persistenti. Su kick e basso confronta la zona di maggiore sovrapposizione prima di tagliare. |
| 02 | FabFilter Pro-C 2 | Controlla la dinamica se serve. Ascolta attacco e recupero del groove. |
| 03 | FabFilter Pro-Q 4 | Rifinitura Mid/Side. Crea una banda e seleziona Mid o Side nell’editor. Verifica anche in mono. |

Il pulsante cerca i nomi dei file FabFilter indicati e li apre con i preset di avvio locali. I ruoli sono suggerimenti. Non imposta filtri, soglie, routing M/S o sidechain al posto tuo. Se lo stesso effetto è già presente nella MixConsole, lo slot crea una nuova istanza. Evita doppie elaborazioni.

## Controllo dal client

Il pulsante **Rack VST3** del Manager elenca le istanze, gli slot e le latenze. Per rendere intenzionali le modifiche servono due abilitazioni. Seleziona **Control** nel Manager e **Controllo AI** nel solo rack da modificare. Il MIDI non serve per controllare gli effetti ospitati. Il permesso del rack viene disattivato al richiamo del progetto.

Inizia con una richiesta in sola lettura.

> Elenca i rack con rack_list. Nel rack Bass dopo ducking leggi i parametri di gain del primo slot con rack_parameters. Mostrami nome, ID, valore e unità senza modificare nulla.

Per una regolazione usa una richiesta specifica.

> Sul primo slot proponi una correzione su una banda già attiva. Usa rack_edit con apply=false. Confronta il testo restituito dal plug-in con la regolazione richiesta. Se la conversione in dB è ambigua, fermati. Dopo la mia conferma rileggi il parametro, applica una sola modifica e verifica che la nuova lettura e l’audio corrispondano.

- **rack_list** restituisce ID del rack, token per slot e stato. Le informazioni possono avere qualche secondo di ritardo.
- **rack_parameters** restituisce fino a 32 parametri per pagina. Usa search e offset per restringere la ricerca.
- **rack_edit** accetta da 1 a 16 valori normalizzati fra 0 e 1. Ogni modifica richiede ID e valore precedente. I valori normalizzati non sono Hz o dB. Un parametro cambiato nel frattempo blocca il gruppo.
- **rack_bypass** attiva o esclude un solo slot. L’anteprima è predefinita. Il bypass mantiene la latenza dichiarata.
- **rack_undo** e **Annulla** ripristinano l’ultima istantanea dello slot prima di una modifica MCP, compreso il bypass. Un nuovo comando di scrittura sostituisce l’istantanea e il ripristino può sovrascrivere successive regolazioni manuali. Nessun annullamento delle modifiche fatte fuori dal rack.

## Audio e limiti della build

Il percorso usa 64 bit quando il formato della sessione e l’effetto lo consentono. Se un effetto supporta solo 32 bit durante un’elaborazione a 64, il rack converte quel passaggio. Sui canali mono o stereo il percorso attivo è seriale. Il rack riporta la somma delle latenze dichiarate, compresi gli slot in bypass. L’aggiornamento della latenza dinamica avviene sul thread di gestione. Dopo un cambio di modalità del plug-in ricontrolla la sincronizzazione a trasporto fermo. Lo switch usa una rampa di circa 12 ms. Un effetto con latenza può rimanere in elaborazione anche in bypass.

L’ingresso sidechain è comune. Attivalo in Cubase e instrada la sorgente. Controlla l’indicazione SC e abilita l’ingresso esterno nell’effetto. Il supporto dipende dalla configurazione dei bus accettata dall’effetto.

Il rack salva ordine, bypass, riferimento al file e stato binario di ciascun effetto. Una copia mancante passa il segnale senza elaborarlo. Se un file è mancante, evita di sostituirlo e risalvare l’unica copia del progetto. Ripristina il VST3 nel percorso originale e riapri la copia salvata. Gli effetti girano nello stesso processo di Cubase. Un errore in un plug-in esterno può coinvolgere la DAW. Prova sempre il salvataggio, la riapertura e il render offline prima dell’uso in produzione.
