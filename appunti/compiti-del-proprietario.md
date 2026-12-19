# Compiti del proprietario

Che cosa fa il proprietario (aiBR3) e come. I procedimenti che applica solo lui stanno qui e solo qui; gli altri file rimandano. Le regole che dicono ad agenti e script che cosa lasciargli restano invece nei loro prompt e nei `LEGGIMI.md`, perché è lì che le leggono: qui c'è come gli arriva ogni cosa e dove sta la regola. La configurazione delle attività pianificate sta in `agenti/attivita-pianificata.md`.

## Che cosa gli arriva da solo

- **Issue dei guasti** (filtro `label:automatico`; come nascono: `script/LEGGIMI.md`, "Avvisi dei guasti"): le guarda, rimedia e le chiude; il guasto successivo ne apre una nuova. Un workflow a orario spento (`raccolta.yml` o `societa.yml`) che la riattivazione automatica non ha rimesso in funzione si riattiva a mano dalla sua pagina in Actions.
- **Issue del promemoria** (filtro `label:promemoria`; come nasce: `script/LEGGIMI.md`, "Promemoria mensile"): il 1° del mese, con la lista della sezione "A calendario"; la chiude quando ha fatto.
- **Pull request.** Ogni PR aspetta la sua approvazione: in `CODEOWNERS` tutti i file sono suoi, e un commit successivo annulla l'approvazione. Dopo che ha approvato, la PR di una persona la fonde chi l'ha aperta, quella di una chat la fonde lui o la chat se glielo chiede, quelle degli agenti le fonde lui (regola 1 di `CLAUDE.md`). Lui può fondere anche senza approvare: nel ruleset "main protetto" è nella lista di chi scavalca le regole, quindi spunta "Merge without waiting for requirements to be met (bypass rules)" e preme "Bypass rules and merge". I controlli sulle PR non sono obbligatori, perché `verifica.yml` gira solo per lui (policy "workflow protetti"): li rifà `pubblica.yml` dopo ogni fusione, e se uno fallisce non pubblica nulla. Sulle PR automatiche `fusione.yml` scrive ogni giorno, in un commento che si aggiorna, se si fonderebbero da sole e perché (`script/LEGGIMI.md`, "Valutazione della fusione"): è un parere, non fonde; un commento, una revisione o un push del proprietario lo fanno rispondere no. Le cose da decidere stanno in cima al testo della PR o al commento dell'agente; le decide lui:

| Che cosa decide | Dove sta la regola che ferma l'agente |
|---|---|
| Voci nate da una segnalazione (`da_verificare`, con la frase che proverebbe le categorie in `note_interne`): conferma facoltativa (Procedimenti) | `agenti/arricchimento.md`, passo 2, "Segnalazioni del modulo pubblico" |
| Candidati delle segnalazioni `da_decidere`, comprese le correzioni, il cui testo sta solo nel modulo | lo stesso paragrafo |
| Comunicati `da_decidere`: una gara per Master o Amatori che il calendario non ha | `agenti/comunicati.md`, "Per ogni comunicato", punto 5 |
| Possibili doppioni | `agenti/arricchimento.md`, passo 2, "Doppioni"; `script/LEGGIMI.md`, "possibile doppione" |
| Un regolamento di gara cambiato che smentisce le categorie | `agenti/arricchimento.md`, passo 2, "Regolamento cambiato" |
| Organizzatore o luogo diversi da quelli scritti; un `sito` del registro che è di un altro soggetto | `agenti/arricchimento.md`, passo 3, punti 8 e 2 |
| Date o luoghi cambiati, gare annullate o rinviate, campi contraddetti, pagine sparite o sospette (rilettura): le applica lui sul ramo della PR, o le chiede in una chat | `agenti/rilettura-mensile.md`, passo 3, punto 7 |
| Fonti nuove della scoperta, sempre `da_verificare`: le attiva o le scarta lui | `agenti/scoperta.md`, passo 5 |

- **Testo libero delle segnalazioni**: annuncio e note restano nel modulo e li legge solo lui; `testo_in_tally: true` in `dati/segnalazioni.yaml` dice che ci sono (`dati/LEGGIMI.md`).
- **Notifica dell'app Claude a fine attività**: l'esito in breve di ogni esecuzione, anche di una rilettura o di una scoperta senza novità, sta anche nella issue "Esiti delle attività pianificate" (`agenti/attivita-pianificata.md`). Quella issue la apre lui una volta, con quel titolo esatto, e la blocca ("Lock conversation"): resta aperta, una sola e con quel titolo, perché è lì che gli agenti scrivono e che il controllo legge; ogni esito è un commento, e se le notifiche non gli servono le spegne con "Unsubscribe" sulla issue. Un'attività che non parte, o non arriva alla fine, apre la issue del suo guasto; che cosa resta scoperto: `script/LEGGIMI.md`, "Avvisi dei guasti".

## A calendario

- **Ogni mese, Skate Terminal**: si legge a mano come dicono le `note` della fonte `skate-terminal` in `dati/fonti.yaml`, anche chiedendolo a Claude in una chat; una pista diventa una voce solo dalla pagina dell'organizzatore.
- **Ogni mese, le fonti `da_verificare`** di `dati/fonti.yaml`: da attivare o scartare (procedimento "Attivare una fonte" di `appunti/compiti-del-proprietario.md`).

## Quando cambia qualcosa

- **Commit diretti.** Nel ruleset "main protetto" è nella lista di chi scavalca le regole in modalità "Always allow": può fare commit su `main` da git o dalla pagina di GitHub, senza PR. Force push e cancellazione di `main` restano bloccati anche per lui dal ruleset "main no force push", che non ha nessuno nella lista di chi scavalca. Un commit che non passa i controlli non viene pubblicato (`script/LEGGIMI.md`).
- **Attività pianificate**: si creano e si cambiano dalla loro pagina (orario, modello, impegno, testo). Quando un testo di `agenti/attivita-pianificata.md` cambia, appena è su `main` va ricopiato nell'attività.
- **Frasi della scoperta**: `agenti/scoperta-ricerche.md`.
- **Limiti dei prompt**: si ritarano, nelle tabelle "Limiti" dei prompt, quando le PR elencano una volta dopo l'altra voci lasciate fuori (sezioni "Non fatto" e "Non rilette").
- **Segreti e impostazioni di GitHub** (la chiave di Tally nell'environment `segnalazioni`, la variabile del repository `ACCOUNT_AGENTI` con il nome utente dell'account degli agenti, che serve a `fusione.yml` e a `controllo.yml` e va cambiata se cambia quell'account, i ruleset, i permessi di Actions, la policy delle Actions "workflow protetti", che lascia avviare i workflow solo a lui: quelli avviati dall'account degli agenti, anche con un push su un ramo, non partono): li vede e li cambia solo lui.
- **Testi della pagina e del README**: suoi.

## Procedimenti

Le modifiche si fanno sul ramo della PR, anche dalla pagina di GitHub, o si chiedono a Claude in una chat; i campi e gli stati sono quelli di `dati/LEGGIMI.md`.

- **Confermare una voce nata da una segnalazione**, facoltativo: se il proprietario non lo fa, il ricontrollo del martedì la riprende almeno 14 giorni dopo e, se la pagina dà la prova, la porta a `confermato` da sé (`agenti/arricchimento.md`, passo 2, caso (a), e passo 3, punto 7). Per farlo prima: aprire la pagina in `fonti`; se la frase proposta in `note_interne` c'è ed è dell'edizione giusta, metterla in `prova` con il punto della pagina dove sta, compilare `categorie` e portare la voce a `confermato` con `verificato_il` di quel giorno. Se la pagina esclude Master e Amatori, `escluso`; se non convince, la voce resta `da_verificare`.
- **Unire due voci doppione**: resta la voce che gli script riconoscono, cioè quella con il regolamento di gara (`id_manif`) nelle `fonti`, o per una pattinata quella con l'identificativo di Pattiniamo l'Italia nelle `fonti`: togliendola, la raccolta la ricreerebbe. Ci si portano le `fonti` e i dati che le mancano, con la frase `Unita il AAAA-MM-GG con ID` in `note_interne`, e l'altra si toglie dal file.
- **Evento annunciato solo sul social della società che organizza**, quando ha tempo: manda in una chat del progetto lo screenshot e il link del post e conferma la frase con le categorie; la chat scrive la voce come dice `dati/LEGGIMI.md` ("Voce nata da un post social") e apre la PR.
- **Attivare una fonte**: prima di passare `stato` ad `attiva`, controllare che sia la pagina di chi organizza, di una federazione o di un circuito, non di un aggregatore, di un giornale o di un social; che dall'ambiente delle attività si apra (lo dice il testo della PR che l'ha aggiunta); che le `note` dicano che cosa offre e come si legge, perché l'agente la legge come dicono loro; che abbia `metodo: agente` e `gare` in `copre`, altrimenti la scoperta non la apre. Poi `ultimo_controllo` di quel giorno. Se non va, `stato: scartata`, con il motivo nelle `note`.
