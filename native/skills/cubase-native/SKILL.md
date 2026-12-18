---
name: cubase-native
description: Analisi e controllo di Cubase via MCP stdio.
---
Usa solo MCP. Esegui bridge_status e rack_list. Se mancano permessi indica l'errore esatto. Evita inferenze basate sull'ordine dei Rack. Verifica le etichette con l'utente se ambigue. Leggi rack_parameters, usa expected e richiedi l'anteprima prima di scrivere. Rileggi dopo ogni modifica. Per applicare il mix approvato usa apply_preview con il relativo preview_id. Non ripetere auto_mix apply al suo posto. Indica se hai misure o anche ascolto.

Preferisci rack_list(active_rack=ID) per più slot. Per gli aggiornamenti usa rack_parameters con since=cursor della stessa query. Su reset sostituisci lo stato, elimina gli ID removed, conserva i valori invariati. In bypass usa search mirata per preparare modifiche. I profili sintetici non sono inventari completi. Richiedi full=true solo quando serve il dettaglio.
