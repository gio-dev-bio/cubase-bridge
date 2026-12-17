# Cubase Bridge 0.4.0 · Auto Mix e Mid/Side

Questa build sperimentale lavora sugli insert Cubase Monitor. Calcola una prima passata sul tratto in riproduzione. Non crea automazioni lungo tutto il brano, non riscrive il progetto .cpr e non sostituisce l’ascolto critico.

## Installazione

1. Salva una copia del progetto. Chiudi Cubase e il vecchio Manager. Scegli il pacchetto per il tuo Mac. Il PKG aggiorna l’app in Applicazioni e i due VST3 nella cartella di sistema. Verifica che non esistano copie dei plug-in nella cartella utente. Il pacchetto è privo di firma Developer ID e notarizzazione.
2. Avvia Cubase Bridge. Premi **Verifica connessione**. Il test locale atteso elenca 15 strumenti. L’esito è indipendente dalla DAW e dal client esterno.
3. Per il client Desktop il pulsante **Mostra ZIP** apre nel Finder la cartella contenente l’estensione. L’archivio contiene solo due manifesti. Il client deve supportare l’importazione di plugin locali e l’avvio del processo stdio. L’installazione del PKG non abilita automaticamente il plugin nel tuo account. Per lavorare direttamente dal Manager puoi saltare questo passaggio.
4. Per il primo test tieni disattivata la porta MIDI. Il motore interno funziona senza alcun controllo MIDI.

## Prepara la sessione

Usa un solo progetto e un solo percorso per ciascun ruolo. Inserisci Cubase Monitor alla fine della catena di ogni gruppo indipendente che vuoi modificare. Escludi dal gruppo Drums il kick già assegnato al proprio Monitor e dal gruppo Music il basso separato. Evita modifiche doppie fra traccia e gruppo padre. Nessun nome scelto nel Manager isola il routing di Cubase.

| Percorso | Ruolo | Comportamento |
|---|---|---|
| Kick | Kick | Ancora di livello necessaria |
| Basso | Bass | Controllo della sovrapposizione 35–125 Hz |
| Percussioni | Drums | Correzione del livello e degli eccessi di dinamica |
| Armonie | Music | Controllo della sovrapposizione con la voce fra 900 e 4200 Hz |
| Voce principale | Voice | Riferimento per la presenza vocale |
| Ritorni | FX | Livello degli effetti |
| Solo lettura | Mix | Escluso dalla passata automatica |
| Stereo Out | Cubase Balance | Misura finale obbligatoria. Nessuna correzione diretta |

Occorrono Kick, almeno un altro gruppo attivo e Balance sul master. Usa un tratto continuo, con almeno sei finestre allineate e segnale su ogni bus. Il Manager segnala ruoli duplicati e finestre perse. Se una parte è in silenzio, usa un altro passaggio o cambia temporaneamente il suo ruolo in Mix. Per confronti tonali facoltativi usa Load WAV / AIFF in Balance e scegli una reference con arrangiamento simile.

## Primo mix

1. Per un progetto a 120 BPM in 4/4 prova un loop di due battute, pari a quattro secondi. Attendi che i meter si stabilizzino. Controlla che il master non sia già in clipping. Lascia in Play durante misura, intervento e verifica.
2. Inserisci il nome del progetto per organizzare lo **Storico**. In modalità **Monitor**, premi **Analizza**. **Assistant** abilita anche le note sui plug-in.
3. Seleziona **Control** e conferma. **Mix automatico** misura di nuovo il passaggio, regola i Monitor attivi e controlla i dati di ritorno. Un client MCP in questa modalità può applicare modifiche senza un’altra conferma. Il server riparte in Monitor.
4. Ascolta in stereo e in mono, confronta a volume percepito simile e verifica una strofa, un break e un drop. Le due finestre di misura durano quattro secondi ciascuna e possono non coincidere esattamente sul campione. Una parte con un arrangiamento diverso può dare risultati fuorvianti.
5. Usa **Annulla mix** mentre i bus sono in riproduzione. Se un’istanza non risponde, usa **Reset mix** direttamente in ogni Monitor interessato. La memoria di annullamento si perde riavviando il server. Prima di rifare il mix, azzera le modifiche della passata precedente. Se vuoi conservare le regolazioni, salva una nuova versione del progetto e verifica il richiamo. Lo storico JSON non equivale a un backup del progetto.

### Cosa decide la passata

Le differenze RMS rispetto al kick sono punti di partenza per un mix dance. Bass −1,5 dB, Voice −2 dB, Drums −3 dB, Music −4 dB e FX −9 dB. Viene applicata circa metà dello scostamento con limiti di gain e un’attenuazione comune se il master ha poco margine. Il compressore stereo collegato usa rapporto 2:1, un rilevatore di picco con costanti di 18 e 125 ms e riduzione massima di circa 3 dB. Interviene su Voice, Drums e Music solo sopra la soglia di dinamica prevista.

Una campana sottrattiva per bus, Q 1,35, usa prima la sovrapposizione spettrale e poi eventuali eccessi persistenti rispetto alla reference. La sovrapposizione non dimostra da sola un problema udibile. I controlli avviano un tentativo di ripristino se mancano conferme, se il picco di campione finale raggiunge −0,3 dBFS o la perdita mono supera 9 dB. Non è un limiter true peak. La correzione avviene nel punto di inserimento del Monitor, senza muovere i fader della MixConsole.

## Mid / Side

Apri **Mid / Side** e scegli l’istanza. La vista aggrega fino agli ultimi tre secondi di dati attivi. Mostra l’energia del centro M = (L + R) / 2 e della differenza S = (L − R) / 2 in dieci bande tra 20 Hz e 20 kHz. La quota Side equivale a 100 × S² / (M² + S²). Il trattino indica energia insufficiente.

- Per kick e basso confronta le prime due bande con la somma mono. Il motore può ridurre gradualmente il Side sotto 120 Hz con uno shelf, fino a 4 dB in automatico. Non può ricostruire il centro se i canali si annullano.
- Per voce e armonie, quando la sovrapposizione è centrale, il motore può attenuare il Mid di Music senza tagliare anche i lati. Non allarga automaticamente il master e non inverte la polarità.
- Per il controllo mirato via MCP, usa mid_side, mix_state e set_mid_side. Quest’ultimo sostituisce tutte le impostazioni M/S ed EQ dell’istanza scelta, mantenendo trim e compressione. Specifica ogni valore desiderato, prima con apply=false. Gain Mid e Side ±1,5 dB, shelf Side 0–6 dB, EQ Stereo, Mid o Side 0–3 dB. Le modifiche manuali non eseguono il controllo master automatico.

## Pro-Q 4 e altri effetti

Auto Mix utilizza il DSP di Monitor. Per pilotare un VST3 esterno è disponibile separatamente l’invio MIDI a controlli mappati a mano. Il Bridge non legge i valori interni dell’effetto, non carica istanze e non identifica il plug-in selezionato. Non ci sono conversioni universali fra valori MIDI, Hz, Q e dB.

1. In una copia del progetto, inserisci l’effetto e scegli i parametri. Per esempio, prepara in Pro-Q 4 una campana Mid e una Side. Assegna i guadagni ai primi due Quick Controls solo se l’effetto espone quelle assegnazioni.
2. In Cubase MIDI Remote associa una porta dedicata, canale 16, CC 27–34 a Quick 1–8. Verifica a mano traccia, focus, verso, scala e valori iniziali. Evita porte che pilotano strumenti o altri controlli.
3. Seleziona quella porta nel Manager solo dopo aver verificato la mappatura. In Control la porta autorizza anche i comandi MIDI di trasporto e mixer. Una prova con mapped_control e apply=false non invia nulla. Con apply=true viene inviato un valore assoluto 0–127. Un impulso inviato non dimostra che l’istanza desiderata lo abbia ricevuto.
4. Annulla mix non annulla il MIDI. Ripristina manualmente il valore originale e disattiva la porta al termine.

[Quick Controls in Cubase Pro 16](https://www.steinberg.help/r/cubase-pro/16.0/en/cubase_nuendo/topics/track_quick_controls/track_quick_controls_plugin_panel_parameters_assigning_t.html) · [Manuale FabFilter Pro-Q 4](https://www.fabfilter.com/downloads/pdf/help/ffproq4-manual.pdf)
