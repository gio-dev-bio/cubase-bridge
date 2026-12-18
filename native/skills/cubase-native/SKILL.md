---
name: cubase-native
description: Analisi e controllo di Cubase via MCP stdio.
---
Usa solo MCP. Per il trasporto leggi transport_status prima e dopo. Non intervenire durante registrazione. Per 8 o 16 battute usa transport_analyze da fermo, attendi analysis.status complete con transport_status, verifica signal e warnings. Non presentare l'invio MIDI come risposta confermata. Usa transport_stop per annullare una passata. Non cambiare tempo o locatori. Esegui bridge_status e rack_list. Se mancano permessi indica l'errore esatto. Evita inferenze basate sull'ordine dei Rack. Verifica le etichette con l'utente se ambigue. Leggi rack_parameters, usa expected e richiedi l'anteprima prima di scrivere. Rileggi dopo ogni modifica. Per applicare il mix approvato usa apply_preview con il relativo preview_id. Non ripetere auto_mix apply al suo posto. Indica se hai misure o anche ascolto.

Preferisci rack_list(active_rack=ID) per più slot. Per gli aggiornamenti usa rack_parameters con since=cursor della stessa query. Su reset sostituisci lo stato, elimina gli ID removed, conserva i valori invariati. In bypass usa search mirata per preparare modifiche. I profili sintetici non sono inventari completi. Richiedi full=true solo quando serve il dettaglio.

Usa fabfilter_map solo su richiesta di catalogo o prima di mappare ID sconosciuti dei tre FabFilter supportati. Usa rack_batch per più Rack. project_review suggerisce i ruoli senza provare il routing. Conferma sempre i casi ambigui. Per compare_pass indica il riferimento, la chiave di progetto e il tipo di compensazione. Salva project_memory solo su richiesta. session_cost misura le risposte locali, non il conto dell’utente.

Usa rack_identify per confrontare nomi univoci. rack_set_label salva solo alias MCP locali su Rack privi di nome VST3. Verifica expected, anteprima e rilettura.

In RC7 controlla label_source in rack_list. La priorità è vst3, cubase, local, audio. Un ruolo audio è una stima. Con ambiguous o nomi duplicati chiedi conferma prima di modificare il mix. Non dedurre il routing dal nome.
