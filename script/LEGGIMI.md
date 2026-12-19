# Script, raccolta e pagina: come funzionano

Questo file si legge prima di toccare uno script, un workflow o la pagina, e prima di eseguire a mano raccolta o conversione. Le regole che valgono sempre stanno in `CLAUDE.md`, lo schema di `dati/eventi.yaml` in `dati/LEGGIMI.md`.

## Gli script

```
script/raccogli_fisr.py    ← lista + regolamenti di gara di fisr.info → JSON grezzo (non decide)
script/converti_fisr.py    ← JSON grezzo → voci di eventi.yaml, con prova citata dall'art. 10; tiene la memoria dei programmi in dati/fisr_programmi_gare.yaml
script/prove_converti_fisr.py ← prove automatiche di converti_fisr.py su casi costruiti (le esegue anche verifica.yml)
script/converti_pattinate.py ← calendario pubblico di Pattiniamo l'Italia (file ICS) → voci `tipo: pattinata` di eventi.yaml; non copia nomi di persone né descrizioni
script/prove_converti_pattinate.py ← prove automatiche di converti_pattinate.py su calendari costruiti (le esegue anche verifica.yml)
script/raccogli_segnalazioni.py ← modulo pubblico delle segnalazioni (API di Tally) → candidati ripuliti di dati/segnalazioni.yaml; è il filtro tra il testo del pubblico e il repository
script/prove_raccogli_segnalazioni.py ← prove automatiche di raccogli_segnalazioni.py su risposte costruite (le esegue anche verifica.yml)
script/raccogli_comunicati.py ← pagina dei comunicati ufficiali FISR della corsa (fisr.it) → elenco di dati/fisr_comunicati.yaml; non apre i PDF, non abbina e non decide
script/prove_raccogli_comunicati.py ← prove automatiche di raccogli_comunicati.py su pagine costruite (le esegue anche verifica.yml)
script/leggi_comunicato.py ← il testo di un comunicato elencato in dati/fisr_comunicati.yaml: scarica il PDF, controlla che venga da fisr.it, oscura email e telefoni, stampa senza scrivere file
script/prove_leggi_comunicato.py ← prove automatiche di leggi_comunicato.py su PDF costruiti (le esegue anche verifica.yml)
script/genera_ics.py       ← eventi.yaml → calendario.ics + index.html (valida ingresso e uscita)
script/prove_genera_ics.py ← prove automatiche dei titoli e dei link scritti da genera_ics.py, su voci costruite (le esegue anche verifica.yml)
script/intervallo_scansione.py ← quali regolamenti leggere questa settimana: l'intervallo attorno all'ultimo che esiste e quelli delle gare future, da rileggere
script/prove_intervallo_scansione.py ← prove automatiche di intervallo_scansione.py su dati costruiti (le esegue anche verifica.yml)
script/raccogli_societa.py ← registro delle società dalle classifiche, dai risultati e dai regolamenti di fisr.info
script/prove_raccogli_societa.py ← prove automatiche di raccogli_societa.py su pagine e registri costruiti (le esegue anche verifica.yml)
script/lettura_web.py      ← apertura delle pagine pubbliche con i ripieghi comuni (sezione "Lettura delle pagine web"): la usano raccogli_fisr, raccogli_societa, raccogli_comunicati, leggi_comunicato e converti_pattinate
script/prove_lettura_web.py ← prove automatiche di lettura_web.py su risposte costruite (le esegue anche verifica.yml)
script/segnala_guasti.py   ← avvisi dei guasti: apre o commenta la issue di un tipo di guasto (segnala), controlla da fuori raccolta, arricchimento e gli esiti delle attività pianificate (controlla) e registra l'esito di un'attività con un commento nella issue degli esiti (esito); solo gh api e libreria standard
script/prove_segnala_guasti.py ← prove automatiche di segnala_guasti.py su risposte di GitHub costruite (le esegue anche verifica.yml)
script/valuta_fusione.py  ← valutazione della fusione: dice in un commento se ogni PR automatica aperta si fonderebbe da sola e perché; non fonde e non esegue codice delle PR
script/prove_valuta_fusione.py ← prove automatiche di valuta_fusione.py su casi costruiti e su un repository git temporaneo (le esegue anche verifica.yml)
script/verifica.py         ← tutti i controlli di una PR, in fila: l'elenco sta solo qui (lo usano verifica.yml e valuta_fusione.py)
script/promemoria.py       ← promemoria mensile del proprietario: apre la issue del mese con la sezione "A calendario" di appunti/compiti-del-proprietario.md; solo gh api e libreria standard
script/prove_promemoria.py ← prove automatiche di promemoria.py su risposte di GitHub costruite (le esegue anche verifica.yml)
script/requisiti.txt       ← dipendenze Python
```

## Come si lavora in locale

```
pip install -r script/requisiti.txt

# 1. Raccolta grezza da fisr.info (lista della stagione + regolamenti di gara; la scansione degli id trova anche i regolamenti di gara che la lista non linka più: gare passate e "non autorizzate")
python3 script/raccogli_fisr.py --anno 2026 --da 2026-01-01 --regolamenti --scansione-regolamenti 6300 7100 --uscita dati/fisr_raccolta.json

# 2. Conversione in voci di eventi.yaml (prima senza --scrivi, per leggere il rapporto); con --scrivi aggiorna anche dati/fisr_programmi_gare.yaml
python3 script/converti_fisr.py --raccolta dati/fisr_raccolta.json --rapporto uscita/AAAA-MM-GG-conversione-fisr.md [--scrivi]

# 3. Revisione a mano delle voci nuove (nomi, luoghi, organizzatori), poi:
python3 script/genera_ics.py --ingresso dati/eventi.yaml --uscita uscita --url-base https://aibr3.github.io/PattinaggioCorsa-calendario-pubblico

# Dopo ogni modifica a genera_ics.py: prove sui link di ogni evento (descrizione, proprietà URL, pagina)
python3 script/prove_genera_ics.py

# Dopo ogni modifica a converti_fisr.py: prove su casi costruiti (riconoscimento, regolamento cambiato, doppioni)
python3 script/prove_converti_fisr.py

# Pattinate: dal calendario pubblico di Pattiniamo l'Italia alle voci tipo: pattinata (prima senza --scrivi, per leggere il rapporto)
python3 script/converti_pattinate.py --rapporto uscita/AAAA-MM-GG-pattinate.md [--scrivi]

# Dopo ogni modifica a converti_pattinate.py: prove su calendari costruiti (titoli, date, annullamenti, voci escluse)
python3 script/prove_converti_pattinate.py

# Comunicati ufficiali FISR: dalla pagina di fisr.it all'elenco di dati/fisr_comunicati.yaml (prima senza --scrivi, per leggere il rapporto)
python3 script/raccogli_comunicati.py aggiorna --rapporto uscita/AAAA-MM-GG-comunicati.md [--scrivi]

# Dopo ogni modifica a raccogli_comunicati.py: prove su pagine costruite (primo carico, titoli cambiati, cambio d'anno, letture sospette)
python3 script/prove_raccogli_comunicati.py

# Il testo di un comunicato, dal suo numero di scaricamento in dati/fisr_comunicati.yaml (va sullo standard output: non si salva nel repository)
python3 script/leggi_comunicato.py 13287

# Dopo ogni modifica a leggi_comunicato.py: prove su PDF costruiti (controlli sulla risposta, PDF senza testo, contatti oscurati)
python3 script/prove_leggi_comunicato.py

# Settimanalmente (è ciò che fa raccolta.yml) si leggono l'intervallo attorno all'ultimo regolamento che esiste e, uno per uno, i regolamenti delle gare future già in eventi.yaml (per accorgersi quando cambiano):
python3 script/intervallo_scansione.py                  # stampa "DA A", es. 7052 7401
python3 script/intervallo_scansione.py --da-rileggere   # stampa gli id per raccogli_fisr.py --rileggi-regolamenti

# Due volte a stagione lo fa da sé societa.yml (paragrafo qui sotto); a mano quando servono società nuove: registro delle società dalle classifiche federali, dai risultati ("Organizzato da") e dai regolamenti (siti citati); i campi a mano restano
python3 script/raccogli_societa.py --anno 2026 --registro dati/societa.yaml --raccolta dati/fisr_raccolta.json --rapporto uscita/AAAA-MM-GG-societa.md

# Dopo ogni modifica a raccogli_societa.py: prove su pagine e registri costruiti (campi a mano intatti, stagioni, nomi di persona, arresti)
python3 script/prove_raccogli_societa.py

# Avvisi dei guasti: che cosa troverebbe il controllo degli agenti e quale issue aprirebbe un guasto (senza --scrivi legge da GitHub e non scrive nulla)
python3 script/segnala_guasti.py controlla
python3 script/segnala_guasti.py segnala --tipo rilettura --cosa "che cosa non ha funzionato"

# Esito di un'attività pianificata: quale riga l'agente scriverebbe nella issue degli esiti alla fine (senza --scrivi cerca la issue e non scrive nulla)
python3 script/segnala_guasti.py esito --tipo rilettura --esito completata --riga "giro corto: 5 rilette, nessuna novità: nessuna PR"

# Dopo ogni modifica a segnala_guasti.py: prove su risposte costruite (una issue per tipo, issue esterne, doppioni, controlli, esiti)
python3 script/prove_segnala_guasti.py

# Dopo ogni modifica a lettura_web.py: prove su risposte costruite (http dopo un errore di certificato, l'altra identità dopo 403, 406 o 999, nessun ripiego con credenziali o dopo un 429, arrivo ammesso)
python3 script/prove_lettura_web.py

# Tutti i controlli di una PR, come li esegue verifica.yml (con --elenco li elenca soltanto)
python3 script/verifica.py

# Valutazione della fusione: che cosa scriverebbe fusione.yml sulle PR automatiche aperte, o su una sola (senza --scrivi legge da GitHub, prova e non scrive nulla; serve un clone con la storia di main)
python3 script/valuta_fusione.py valuta [--pr N]

# Dopo ogni modifica a valuta_fusione.py: prove su casi costruiti (rami e autori, dubbi, push, interventi, testi modificati, voci toccate, controlli, commento)
python3 script/prove_valuta_fusione.py
```

Il workflow `raccolta.yml` esegue questi stessi passi ogni settimana con `--da` = 14 giorni prima, l'intervallo di `intervallo_scansione.py` (gli ultimi 50 numeri fino all'ultimo regolamento che esiste davvero e i 300 successivi) e la rilettura, uno per uno, dei regolamenti delle gare da quella data in poi già in `eventi.yaml` (`--rileggi-regolamenti`: senza, un regolamento cambiato non verrebbe visto); poi esegue `converti_pattinate.py` sul calendario di Pattiniamo l'Italia (se quella lettura fallisce le pattinate non vengono toccate e la raccolta delle gare prosegue, con l'errore nel riassunto del job) e aggiunge a `dati/segnalazioni.yaml` i candidati che un job a parte ha letto dal modulo pubblico delle segnalazioni (è l'unico job che conosce la chiave di Tally, che sta nel segreto dell'environment `segnalazioni`, consegnato solo al ramo `main`); poi `raccogli_comunicati.py` elenca in `dati/fisr_comunicati.yaml` i comunicati ufficiali FISR nuovi (se la lettura fallisce il file non viene toccato e la raccolta prosegue); se `eventi.yaml`, `segnalazioni.yaml` o `fisr_comunicati.yaml` cambiano apre una PR, che porta con sé anche `dati/fisr_programmi_gare.yaml` e `dati/fisr_raccolta.json`, dal ramo `raccolta/AAAA-MM-GG`, una sola alla volta (se la precedente è ancora aperta non ne apre un'altra); anche un comunicato nuovo da solo la fa aprire, perché è lì che l'agente del martedì lo trova (`agenti/comunicati.md`). I rapporti degli script si scrivono in `uscita/`, che git ignora: sono allegati al job come artefatto (90 giorni) e copiati per intero nel testo della PR e nel riassunto del job. Quella PR è aperta dal bot di Actions: chi la rivede e chi la fonde è scritto in `appunti/compiti-del-proprietario.md`. Da "Actions → Run workflow" si può lanciare a mano, anche con un intervallo di id esplicito per una scansione completa. Su una PR aperta con il token di Actions `verifica.yml` non parte da sola: GitHub crea l'esecuzione ma la tiene ferma finché chi ha accesso in scrittura non preme "Approve workflows to run"; per questo il workflow esegue da sé `genera_ics.py` prima di aprirla. Nemmeno i push successivi sullo stesso ramo fatti con l'account secondario di Claude (l'arricchimento del martedì) la fanno girare: la policy delle Actions del proprietario blocca ogni esecuzione avviata da quell'account, che finisce in «startup_failure» senza job (`appunti/compiti-del-proprietario.md`); lo stesso vale per le PR delle chat. I controlli delle PR automatiche li rifà `fusione.yml` ("Valutazione della fusione"), quelli di ogni aggiornamento di `main` `pubblica.yml`. L'esecuzione rimasta ferma sul commit del bot, se nessuno la approva, alla chiusura della PR risulta fallita senza nessun job: non è un errore. A ogni esecuzione, a orario o a mano, il job `mantieni_attivo` riattiva `raccolta.yml`, `societa.yml`, `controllo.yml`, `promemoria.yml` e `fusione.yml` con l'API di GitHub (`PUT …/actions/workflows/NOME/enable`) e controlla che risultino attivi: in un repository pubblico GitHub spegne i workflow a orario dopo 60 giorni senza attività, e i progetti che usano questa chiamata (per esempio keepalive-workflow v2) dicono che azzera il conteggio senza bisogno di commit; GitHub però non lo documenta. Su un workflow già attivo la chiamata non ne cambia il funzionamento: GitHub ne aggiorna solo la data di modifica; che il conteggio riparta non si vede. Il job ha solo il permesso `actions: write`, non scarica il repository e non legge dati; un suo fallimento lo segnala il job `avvisi`. Se un giorno `controlla` trova comunque `raccolta.yml` spento, la chiamata non basta: il workflow va riattivato a mano (`appunti/compiti-del-proprietario.md`). Per ultimo parte sempre il job `avvisi`, che apre o commenta la issue dei guasti della raccolta se un job o un passo è fallito ("Avvisi dei guasti", qui sotto).

Il workflow `societa.yml` aggiorna `dati/societa.yaml` due volte a stagione, a metà e a stagione finita (le date sono nel cron e in `CLAUDE.md`, "Come gira il calendario"), oppure a mano da "Actions → Run workflow", dove si può indicare l'anno. Esegue `raccogli_societa.py` con l'anno in corso (la stagione federale va da ottobre a settembre: il parametro `anno` 2027 di fisr.info è la stagione 2026/27, cominciata a ottobre 2026) e con `dati/fisr_raccolta.json`, da cui prende i regolamenti di gara; se il registro cambia apre una PR dal ramo `societa/AAAA-MM-GG`, una sola alla volta, con `dati/societa.yaml`; il rapporto, scritto in `uscita/`, sta nel testo della PR e nell'artefatto del job. Siccome lo script scrive in `ultimo_controllo` la data di oggi per ogni società trovata nelle classifiche, quasi ogni esecuzione cambia il registro e apre la PR. È fatto di soli script: non cerca sul web e non apre i siti delle società, che restano all'arricchimento (`agenti/arricchimento.md`, passo 3). Se lo script non legge nessuna classifica si ferma senza toccare il registro; un job fallito lo segnala il suo job `avvisi` nella issue `Guasto: societa`. Lo tiene attivo il job `mantieni_attivo` di `raccolta.yml`, perché due esecuzioni l'anno non bastano a evitare lo spegnimento dopo 60 giorni. Una PR di raccolta e una del registro possono toccare la stessa società (l'arricchimento ne aggiorna sito e social): se GitHub segnala un conflitto si fonde prima quella di raccolta, si chiude quella del registro e si rilancia `societa.yml` a mano.

Cosa decide `converti_fisr.py` e cosa no:
- regolamento di gara con righe `MASTER …` nell'art. 10 → `confermato`, `categorie: [master]`, prova = le righe citate;
- regolamento di gara senza righe Master/Amatori → `escluso`, prova = l'elenco delle categorie;
- nessun regolamento di gara ma titolo ufficiale con `cat. …/M` (campionati FISR) → `confermato` con prova = il titolo; con `cat.` senza M → `escluso`;
- tutto il resto → `da_verificare`, categorie vuote;
- **promozione** (regola 7): una voce già presente ma senza prova (`da_verificare`, `non_autorizzato`, `annunciato`) che ora ha il regolamento di gara riceve categorie, prova, stato, `verificato_il`, la fonte nuova e i campi vuoti (link, distanze, scadenza); una voce `non_autorizzato` con prova che la lista non segna più come "non ancora autorizzata" passa a `confermato`/`escluso`. Nome, luogo, organizzatore, note e tutto ciò che una persona ha scritto restano com'erano;
- **riconoscimento** (regola 7): una voce già presente è la stessa gara se cita lo stesso regolamento di gara (`id_manif` in `url_ufficiale` o nelle `fonti`), poi se ha lo stesso `id`, poi se ha la stessa `data_inizio` con nome simile o stessa città;
- **regolamento cambiato** (regola 7): una voce legata a un regolamento di gara lo segue quando cambia: date, scadenza delle iscrizioni e, se la prova è la frase scritta dallo script, categorie, prova e stato (una gara `escluso` può così entrare nel calendario, e viceversa); se cambia `data_inizio` la data nell'`id` la segue; ogni cambio è scritto in `note_interne` e nel rapporto, prima → dopo. Una prova scritta a mano non viene mai riscritta: la differenza va in `note_interne` e nel rapporto come "da controllare". Lo script confronta l'insieme delle categorie, non le righe citate: se il programma cambia senza cambiare le categorie, la prova (anche quella scritta dallo script) e le `distanze` restano com'erano, e la citazione la riallinea l'arricchimento (`agenti/arricchimento.md`, passo 2, "Regolamento cambiato");
- **programma cambiato**: per accorgersi di un regolamento che cambia solo nel programma (stesse date, stessa scadenza, stesse categorie) lo script tiene in `dati/fisr_programmi_gare.yaml` le righe Master e Amatori dell'art. 10 di ogni regolamento delle gare future, come le ha lette l'ultima volta (schema: `dati/LEGGIMI.md`), e a ogni raccolta le confronta con quelle lette oggi, senza badare all'ordine. Se sono diverse scrive nella voce la stessa frase del regolamento cambiato (`Aggiornata il … da converti_fisr.py, il regolamento di gara id_manif N è cambiato: programma Master/Amatori cambiato, prova e distanze non toccate (righe tolte '…'; righe aggiunte '…')`), così l'arricchimento del martedì rilegge la prova, e la elenca nel rapporto sotto "Programmi Master/Amatori cambiati"; non cambia nessun campo, nemmeno `verificato_il`. Un regolamento letto per la prima volta (voce nuova, voce appena promossa, file assente) si registra soltanto; uno che questa settimana non si è potuto leggere resta com'era; quello di una gara passata si toglie. Il file non conta tra le novità che fanno aprire la PR di raccolta (un programma cambiato ha già scritto in `eventi.yaml`): entra nel repository con la PR, e se la PR non si apre il confronto della settimana dopo parte di nuovo da `main`;
- **nome**: `nome_fonte` ricorda il titolo della lista federale all'ultima lettura. Se le parole del titolo cambiano (maiuscole, accenti, spazi e punteggiatura non contano), `nome` diventa il titolo nuovo ripulito dallo script, `nome_fonte` si aggiorna e il nome vecchio resta scritto in `note_interne` e nel rapporto; l'`id` non cambia. Finché il titolo non cambia, il nome ritoccato a mano resta. Non vale quando a una voce corrispondono più righe della lista (più gare nello stesso giorno) né per le proposte nate dal solo regolamento;
- **regolamento senza riga nella lista**: non diventa una voce (la località viene dalla lista e l'`id` la contiene); resta nel rapporto, "in attesa della lista", finché la lista non lo riporta;
- **possibile doppione**: una voce nuova senza regolamento, con stessa città e nome simile a una voce sparita dalla lista, viene creata con il sospetto scritto in `note_interne` e nel rapporto; unire due voci tocca a chi rivede la PR;
- **campo di gara**: nelle note di una voce nuova l'art. 3 del regolamento diventa «Campo di gara: DESCRIZIONE. Indirizzo: INDIRIZZO.». Descrizione e indirizzo `raccogli_fisr.py` li legge dalle due caselle del modulo; la descrizione oltre 220 caratteri si accorcia a fine parola, l'indirizzo non si taglia mai. Se le caselle non si separano (formato diverso, o una casella dell'indirizzo di oltre 200 caratteri), restano insieme come un'unica descrizione e il regolamento ne porta l'anomalia;
- **note interne**: le frasi che lo script scrive in `note_interne` ("Promossa il …", "Aggiornata il …", "Nome aggiornato il …", "Da controllare …") vanno prima della traccia `Arricchimento AAAA-MM-GG: …` lasciata dall'arricchimento, che resta sempre l'ultima frase: l'agente la legge e la sostituisce a ogni ricontrollo. Se alla fine la traccia di una voce risulta cambiata o spostata, lo script si ferma senza scrivere `eventi.yaml`.

Per il resto le voci già presenti in `eventi.yaml` non vengono modificate dallo script: una voce che ha già la prova cambia solo se cambia il regolamento di gara che la prova, e sempre dentro una PR; luogo, organizzatore e note non cambiano mai da soli, il nome solo quando la lista federale cambia il titolo. `python3 script/prove_converti_fisr.py` prova queste regole su casi costruiti. Le voci `tipo: pattinata` non sono gare FISR: `converti_fisr.py` non le considera mai quando cerca la voce di una gara, nemmeno nello stesso giorno e nella stessa città.

Cosa fa `converti_pattinate.py` e cosa no:
- **fonte**: il calendario pubblico di Pattiniamo l'Italia (Google Calendar, file ICS), che di ogni pattinata dà solo le date e un titolo nella forma "PPUG - luogo o nome - gruppo che organizza"; si leggono gli eventi con inizio da oggi in poi;
- **riconoscimento** (regola 7): una voce è la stessa pattinata se nelle `fonti` cita lo stesso identificativo dell'evento (`…/basic.ics#UID`); se l'identificativo non c'è più ma una pattinata con la stessa `data_inizio` e lo stesso titolo sì, l'evento è stato ricreato nella fonte e la voce prende l'identificativo nuovo;
- **voce nuova**: date, `nome` e `nome_fonte` dal titolo, `stato: da_verificare`, `luogo: "da indicare"`, `paese: IT`, link alla pagina degli eventi del movimento. Chi la rivede (l'agente del martedì o il proprietario) legge il titolo nella fonte, compila luogo, paese e organizzatore e la porta ad `annunciato`, oppure a `escluso` se è fuori perimetro o non è una pattinata;
- **regola 9**: l'ultima parte del titolo (il gruppo e spesso le persone che organizzano) non viene mai copiata, le descrizioni non vengono lette, e nessun titolo grezzo finisce in un file. Se il titolo ha una parte sola lo script la tiene e lo segnala nel rapporto: va riletta da una persona;
- **date e titolo cambiati**: la voce segue la fonte (se cambia `data_inizio` la data nell'`id` la segue; se cambiano le parole del titolo, `nome` diventa il titolo nuovo e quello vecchio resta in `note_interne`, con l'avviso di ricontrollare luogo e organizzatore);
- **annullamento**: un titolo che dice "ANNULLATA" porta la voce ad `annullato`; se poi la parola sparisce, lo script lo segnala e non cambia lo stato;
- **evento sparito dalla fonte**: la voce resta com'è; lo script lo scrive una volta in `note_interne` ("Da controllare …") e nel rapporto. Se in una sola lettura sparisce più della metà delle voci seguite, lo script si ferma senza scrivere: è più probabile una lettura sbagliata;
- **mai**: toccare una voce `escluso` (è la memoria di ciò che è stato scartato), una voce che non è una pattinata, oppure luogo, paese, organizzatore, note e link scritti da una persona; cambiare la data di lettura di una voce che non è cambiata (altrimenti ogni settimana ci sarebbe una PR senza novità). Le sue frasi in `note_interne` vanno prima della traccia `Arricchimento …`, come quelle di `converti_fisr.py`.

`python3 script/prove_converti_pattinate.py` prova queste regole su calendari costruiti.

Cosa fa `raccogli_comunicati.py` e cosa no:
- **fonte**: la pagina dei comunicati ufficiali della corsa su fisr.it. L'indice elenca gli anni, ciascuno con il link alla sua pagina e il numero dei comunicati; l'indirizzo della pagina di un anno non si può costruire (`601-2026`, `565-2025`) e si legge dall'indice. Lo script legge i due anni più recenti, mai uno precedente a `primo_anno`: un comunicato su un evento dell'anno dopo sta nella pagina dell'anno in cui è pubblicato;
- **che cosa elenca**: di ogni comunicato il numero di scaricamento, la data di pubblicazione, il titolo ripulito (lettere, cifre e pochi segni) e il link, scritto senza la coda che segue il numero (il sito risponde lo stesso). Un comunicato che il file non conosce entra come `nuovo`;
- **non decide** (regola 2): non apre i PDF, non abbina un comunicato a una gara, non scarta raduni e ranking. Tocca a chi lavora il comunicato: l'agente del martedì, con la procedura di `agenti/comunicati.md`;
- **titolo cambiato**: il file segue la fonte; se il comunicato era già stato lavorato e le parole del titolo sono cambiate (maiuscole e punteggiatura non contano) torna `nuovo`, con lo stato e l'esito di prima scritti nell'`esito`. La federazione ritocca i titoli dopo la pubblicazione, per esempio quando cambiano le date;
- **comunicato sparito dalla fonte**: la voce resta com'è ed è segnalata nel rapporto;
- **comunicati vecchi**: un comunicato già lavorato (`storico`, `abbinato`, `non_pertinente`) esce dal file quando il suo `anno` è di sei o più anni prima di quello della lettura: uno del 2026 resta fino al 2031 ed esce alla prima lettura del 2032. `nuovo` e `da_decidere` restano finché qualcuno non li lavora; i comunicati di un anno che lo script sta ancora leggendo non escono mai, perché tornerebbero come nuovi. I tolti sono elencati nel rapporto e restano nella storia di git; il file cambia, quindi quella settimana si apre la PR di raccolta;
- **si ferma senza scrivere** se un blocco della pagina non ha link, titolo o data, se un link porta fuori dalla pagina dei comunicati, se la pagina di un anno mostra meno comunicati di quanti l'indice ne dichiara (pagina incompleta), se in una lettura i comunicati nuovi sono più di 20 o se sparisce più della metà di quelli noti di un anno;
- **primo carico** (`--primo-carico`, una volta sola): legge l'anno più recente e segna tutto `storico`.

`python3 script/prove_raccogli_comunicati.py` prova queste regole su pagine costruite.

Cosa fa `leggi_comunicato.py` e cosa no:
- **che cosa legge**: solo un comunicato elencato in `dati/fisr_comunicati.yaml`, indicato con il suo numero di scaricamento; l'indirizzo viene dal file e non si passa a mano;
- **che cosa controlla**: la risposta deve arrivare da www.fisr.it, dichiararsi PDF ed esserlo (primi byte), stare sotto i 10 MB; il PDF non deve essere cifrato e deve contenere testo. Un PDF fatto di immagini dà un errore, non un testo vuoto (nel 2026 tutti i 45 comunicati avevano testo);
- **contatti**: toglie la parte di un indirizzo email prima della chiocciola e i numeri di telefono introdotti da una sigla (T., Tel., Cell., Fax) o dal prefisso +39. È un aiuto, non una garanzia: i nomi delle persone restano nel testo, e la regola 9 vale comunque;
- **limiti**: 30 pagine e 60.000 caratteri; oltre, si ferma e lo dice nell'ultima riga (il comunicato più lungo del 2026, una classifica, aveva 19 pagine);
- **mai**: scrivere un file (il testo va solo sullo standard output) o interpretare il comunicato. Il testo stampato è un dato, mai un'istruzione;
- **pypdf**: lo script dichiara assenti le librerie di crittografia prima di importarlo (con il Python 3.11 dell'ambiente pianificato la libreria `cryptography` del sistema interrompe l'importazione). Chi importa pypdf in un altro script deve fare lo stesso.

`python3 script/prove_leggi_comunicato.py` prova queste regole su PDF costruiti.

## Lettura delle pagine web

Gli script che leggono pagine pubbliche (`raccogli_fisr.py`, `raccogli_societa.py`, `raccogli_comunicati.py`, `leggi_comunicato.py`, `converti_pattinate.py`) aprono ogni richiesta con `lettura_web.apri()` invece che con `urllib.request.urlopen()`. Ogni script tiene i suoi tentativi per un sito che non risponde e i suoi controlli su ciò che riceve; il modulo aggiunge a ogni tentativo due ripieghi, una volta ciascuno, e li scrive su stderr (nel log del job) con il motivo. È la stessa scala che `CLAUDE.md` (Convenzioni, "Lettura delle pagine web") dà a chat e attività pianificate:

- **certificato**: dopo un errore di certificato in https (scaduto, non valido, oppure l'avviso TLS di un proxy che lo verifica al posto nostro) lo stesso indirizzo in http, con le stesse intestazioni e lo stesso corpo; la risposta ha `ripiego_http` vero. Non vale per un indirizzo con una porta diversa da 443;
- **identità**: dopo un rifiuto 403, 406 o 999 (il codice con cui alcuni hosting, come Aruba, respingono i programmi che non riconoscono, con la pagina "AW Special Error") la stessa richiesta con l'altra identità onesta, `IDENTITA_ALTERNATIVA` ("Mozilla/5.0 (compatible; PattinaggioCorsa-calendario-pubblico/1.0; +indirizzo del repository)") oppure, per chi parte da quella, `IDENTITA_PROGETTO`; tutte e due dicono chi legge e nessuna imita un browser;
- **mai**: un ripiego per una richiesta con credenziali (intestazioni Authorization, Cookie o Proxy-Authorization, utente e password nell'indirizzo), che in http viaggerebbero in chiaro: per questo `raccogli_segnalazioni.py`, che manda la chiave dell'API di Tally, non usa il modulo; un cambio d'identità dopo un 429 (troppe richieste), un 404, un 410 o un errore del server;
- **sito federale**: `raccogli_comunicati.py` e `leggi_comunicato.py` accettano solo risposte da www.fisr.it con `lettura_web.arrivo_ammesso()`: in https, oppure in http solo quando è il ripiego chiesto dallo script; un sito che devia su http una richiesta https resta "deviata fuori da www.fisr.it".

Una pagina letta in http può essere alterata lungo il percorso: i controlli degli script sul contenuto (tipo, dimensione, primi byte, dominio) valgono come sempre. `python3 script/prove_lettura_web.py` prova queste regole su risposte costruite.

## Avvisi dei guasti

Quando raccolta, arricchimento, rilettura, scoperta, aggiornamento del registro delle società, pubblicazione, controllo giornaliero, promemoria mensile o valutazione della fusione non funzionano, `segnala_guasti.py` apre una issue, così il proprietario lo sa dall'app di GitHub senza dover guardare le esecuzioni.

- **una issue per tipo**: `Guasto: raccolta`, `Guasto: arricchimento`, `Guasto: rilettura`, `Guasto: scoperta`, `Guasto: societa`, `Guasto: pubblicazione`, `Guasto: controllo`, `Guasto: promemoria`, `Guasto: fusione`. Il primo guasto apre la issue e la assegna al proprietario; finché resta aperta, ogni guasto successivo dello stesso tipo è un commento che lo nomina (@aiBR3): sull'app la notifica arriva di sicuro per un'assegnazione e per una menzione. La chiude il proprietario (`appunti/compiti-del-proprietario.md`); il guasto successivo ne apre una nuova;
- **etichette**: ogni issue dello script ha `automatico` (aperta da un workflow o da un agente, mai da una persona) e una `guasto: TIPO`. Le crea lo script se mancano; colore e descrizione si possono cambiare su GitHub, i nomi no. Un'etichetta la mette solo chi ha almeno l'accesso triage al repository, quindi una issue aperta da fuori non le ha, a meno che non gliele metta un modello di issue: per questo nessun modello usa queste etichette (`CLAUDE.md`, Convenzioni). Il filtro `label:automatico` mostra solo gli avvisi;
- **issue esterne**: lo script considera sue solo le issue aperte dal bot di Actions, dal proprietario o da un collaboratore; una issue esterna non riceve mai commenti e le sue chiavi non contano. Nessun agente legge il testo delle issue;
- **niente doppioni**: un guasto con una chiave (il segno `<!-- chiave: … -->` sotto la sua riga) non si segnala di nuovo se la stessa chiave compare in una issue `automatico` degli ultimi 30 giorni, aperta o chiusa. Il job della raccolta usa `esecuzione-N`, con il numero dell'esecuzione, la stessa chiave che usa `controlla` per l'ultima raccolta finita male: lo stesso guasto arriva una volta sola;
- **chi segnala**: il job `avvisi` di `raccolta.yml`, per un job fallito o per uno dei passi che lasciano proseguire (pattinate, unione delle segnalazioni, comunicati); il job `avvisi` di `societa.yml`, se l'aggiornamento del registro delle società non finisce bene; il job `avvisi` di `pubblica.yml`, se i controlli, la generazione di calendario e pagina o la pubblicazione su GitHub Pages non finiscono bene; gli agenti di arricchimento, rilettura e scoperta quando un loro passo si blocca (l'ultimo passo del loro prompt); `controlla`, che lanciano gli agenti all'avvio (passo 0) e `controllo.yml` ogni giorno alle 13:41 UTC; `controllo.yml` stesso, con il tipo `controllo`, se `controlla` non riesce a finire; `promemoria.yml`, con il tipo `promemoria`, se non riesce ad aprire la issue del mese ("Promemoria mensile"); `fusione.yml`, con il tipo `fusione`, se la valutazione non finisce ("Valutazione della fusione");
- **che cosa guarda `controlla`**: il workflow `raccolta.yml` non attivo (anche disattivato da GitHub dopo 60 giorni senza attività nel repository); nessuna raccolta a orario negli ultimi 8 giorni; l'ultima raccolta a orario finita con un esito diverso da `success`; una PR di raccolta aperta prima delle 03:00 UTC dell'ultimo martedì già finito (dalle 12:00 UTC) senza un commento di un collaboratore, cioè dell'agente, da quel martedì; per arricchimento (martedì), rilettura (giovedì, anche nelle settimane senza giro) e scoperta (10 e 25), dalle 12:00 UTC dell'ultimo giorno previsto, un commento nella issue degli esiti con la riga di quell'attività e di quel giorno (punto seguente); la issue degli esiti mancante, o più d'una aperta, che segnala con il tipo `controllo`, una volta a settimana. I giorni delle attività stanno in `giorno_previsto` dello script; quelli fino all'apertura della issue degli esiti non si controllano. Un esito `bloccata` non dà un altro avviso, perché l'agente ha già segnalato il guasto; se manca l'esito di un martedì, la PR di raccolta non lavorata quel giorno non dà un secondo avviso. Lanciato dagli agenti gira fuori da GitHub Actions, quindi vede anche una raccolta che GitHub non ha fatto partire; lanciato da `controllo.yml` vede anche un'attività pianificata che non è partita affatto, perché non ha bisogno di nessun agente. Non rilancia nulla;
- **esito delle attività pianificate**: alla fine di ogni esecuzione, anche quando si fermano prima (giorno senza giro, PR precedente ancora aperta, passo bloccato), gli agenti di arricchimento, rilettura e scoperta registrano com'è andata con `python3 script/segnala_guasti.py esito --tipo TIPO --esito completata|"nessun giro"|bloccata --riga "…" --scrivi`. Lo script ripulisce la riga come `--cosa` (al massimo 200 caratteri) e la scrive, con il giorno di oggi in UTC, come commento della issue "Esiti delle attività pianificate", per esempio «rilettura del 2026-12-17 — nessun giro: …»: lì il proprietario, e una chat che usa l'API di GitHub, leggono l'esito di ogni esecuzione, anche di quelle che non aprono una PR. La issue la apre il proprietario con quel titolo esatto e la blocca, così la commentano solo lui e i collaboratori (`appunti/compiti-del-proprietario.md`); lo script cerca l'unica issue aperta da lui con quel titolo, e `controlla` conta solo i commenti di un autore fidato, scritti il giorno dell'esito o dopo, che cominciano con la riga nella forma dello script. Se la issue manca, o ce n'è più d'una aperta, il comando si ferma senza scrivere. Gli esiti non passano da un workflow perché la policy delle Actions del proprietario blocca le esecuzioni avviate dall'account degli agenti (`appunti/diario.md`);
- **che cosa resta scoperto**: un'esecuzione a orario di `societa.yml` che GitHub non fa partire (`controlla` guarda solo `raccolta.yml`); un giorno in cui GitHub non fa partire nemmeno `controllo.yml` (resta il controllo degli agenti all'avvio); un'esecuzione di `fusione.yml` che GitHub non fa partire (la valutazione arriva il giorno dopo); un'attività che arriva alla fine e registra `completata` dopo aver lavorato male (l'esito dice solo che è finita: la verifica è la PR);
- **testi**: la issue è pubblica. Ciò che arriva con `--cosa` diventa una riga sola di al massimo 300 caratteri, la chiocciola diventa ＠ (niente menzioni) e `<` e `>` diventano `‹` e `›` (niente marcatori nascosti); chi chiama lo script non ci mette nomi né contatti di persone, né testi copiati da pagine, comunicati o segnalazioni (regola 9);
- **prova a mano**: da Actions, "Raccolta settimanale da fisr.info" → Run workflow con `solo_segnalazioni` e `prova_avvisi`: niente raccolta e niente PR, e la issue della raccolta riceve una riga di prova.

`python3 script/prove_segnala_guasti.py` prova queste regole su risposte di GitHub costruite.

## Valutazione della fusione

Ogni giorno alle 19:07 ora italiana `fusione.yml` lancia `valuta_fusione.py valuta --scrivi`, che per ogni PR aperta con un ramo `raccolta/`, `societa/`, `arricchimento/`, `rilettura/` o `scoperta/` scrive in un commento se si fonderebbe da sola e perché. È un parere: lo script non fonde, non approva e non tocca i rami (chi fonde: `appunti/compiti-del-proprietario.md`). Gira da `main` e non esegue mai codice delle PR.

- **criteri**, tutti da rispettare; il commento dà l'esito di ognuno:
  - il ramo è `TIPO/AAAA-MM-GG` di un'automazione, sta in questo repository e va su `main`; la PR non è in bozza ed è aperta da chi apre davvero quelle PR: il bot di Actions per raccolta e società, l'account di Claude per arricchimento, rilettura e scoperta. Le chat usano lo stesso account degli agenti: per questo non usano mai questi rami (`CLAUDE.md`, Convenzioni);
  - si unisce a `main` senza conflitti (`git merge-tree`, che non tocca la cartella di lavoro);
  - unita a `main`, tocca solo i file delle eccezioni di `CODEOWNERS`, letti da `main`, e lo script deve saperli leggere tutti;
  - nessuna voce di `dati/eventi.yaml` aggiunta o cambiata è `da_verificare` e nessuna è tolta. Una voce che ricompare con un altro `id` (cambia con `data_inizio`) e con lo stesso regolamento di gara (`id_manif`) o lo stesso identificativo di Pattiniamo l'Italia nelle `fonti` è la stessa gara con un'altra data, non una voce tolta;
  - nelle voci aggiunte o cambiate di ogni file di dati non c'è nessun segno di qualcosa da decidere: le frasi «da decidere», «possibile doppione» e «da controllare», o lo stato `da_decidere` di un candidato delle segnalazioni o di un comunicato. Le voci che la PR non tocca non contano: una voce rimasta da decidere dopo un merge del proprietario non ferma le PR successive;
  - ogni testo dell'agente sulla PR ha la sezione dei dubbi una volta sola, con dentro soltanto `Nessuno.`: `## Dubbi per il proprietario` per l'arricchimento (il commento sulla PR di raccolta, o il testo della sua PR), `## Da decidere` per rilettura e scoperta (il testo della PR e i commenti dei giri dopo). Una PR di raccolta senza il commento dell'arricchimento non si fonde; le PR della società non hanno agenti;
  - l'ultimo testo dell'agente è dopo l'ultimo push sul ramo, e l'ultimo push porta all'ultimo commit della PR. L'ora dei push la dà GitHub (`…/activity?ref=…`), non l'orologio dell'agente;
  - nessun intervento: un commento, una revisione o un push del proprietario, o un commento dell'account di Claude che non è un rapporto dell'agente, bastano a dire no. Per fermare una PR basta commentarla. I commenti di chi non ha accesso al repository non contano. Basta a dire no anche il testo della PR o un rapporto dell'agente modificato dopo essere stato scritto, da chiunque: agenti e workflow i loro testi li scrivono una volta e non li modificano mai, quindi una modifica è del proprietario o di una chat. REST non dice se un testo è stato modificato: lo script lo chiede con una domanda GraphQL (`lastEditedAt` dell'interfaccia `Comment`, per `node_id`); se la domanda non riesce o la risposta non torna, il criterio non è provato e la risposta è no;
  - passano i controlli di `script/verifica.py`, rifatti con gli script di `main` in una copia di `main` con sopra i soli file cambiati dalla PR, presi dall'unione: si prova ciò che finirebbe su `main`, senza eseguire codice della PR e senza aspettare l'approvazione che `verifica.yml` chiede sulle PR del bot ("Il workflow raccolta.yml", qui sopra). Si rifanno solo per le PR che passano i primi tre criteri, altrimenti il commento nomina quelli che non sono passati;
- **il commento**: uno per PR, scritto dal bot di Actions, con il segno `<!-- valuta_fusione -->`; si riscrive solo quando cambia il testo (esito, motivi o commit guardati), e la modifica di un commento non manda notifiche. Lo script non legge i commenti di altri bot e non tocca le PR chiuse;
- **guasti**: se la valutazione non finisce, `fusione.yml` lo dice nella issue `Guasto: fusione` ("Avvisi dei guasti");
- **prova a mano**: dalla radice di un clone con la storia di `main`, `python3 script/valuta_fusione.py valuta [--pr N]` legge da GitHub, prova e stampa i commenti senza scriverli; da Actions, "Fusione automatica delle PR automatiche" → Run workflow, anche con il numero di una PR. In una sessione Claude GraphQL risponde 403 (`appunti/diario.md`): lì il criterio degli interventi resta non provato e la risposta è sempre no, e la prova vera si fa da Actions.

`python3 script/prove_valuta_fusione.py` prova queste regole su casi costruiti e su un repository git temporaneo.

## Promemoria mensile

Il 1° del mese alle 06:23 UTC `promemoria.yml` lancia `promemoria.py --scrivi`, che apre una issue con i compiti a calendario del proprietario, cioè la sezione "A calendario" di `appunti/compiti-del-proprietario.md`: la lista sta solo lì, la issue la ricopia.

- **una issue per mese**: titolo `Promemoria di MESE ANNO`, etichetta `promemoria` (la crea lo script se manca), assegnata al proprietario. Se quella del mese c'è già, aperta o chiusa, non scrive nulla; conta solo una issue del bot di Actions, del proprietario o di un collaboratore. Le issue dei mesi prima non le tocca: le chiude il proprietario;
- **controlli**: la sezione deve comparire una volta sola, avere almeno una voce di elenco e restare sotto i 5.000 caratteri; la chiocciola diventa ＠ (niente menzioni). Se no, lo script si ferma e il workflow lo segnala nella issue `Guasto: promemoria` ("Avvisi dei guasti");
- **etichetta**: `promemoria` non è `automatico`, quindi la issue non si mescola con gli avvisi dei guasti; il filtro `label:promemoria` mostra solo i promemoria;
- **prova a mano**: `python3 script/promemoria.py --mese AAAA-MM` legge da GitHub e dice che cosa farebbe, senza scrivere; da Actions, "Promemoria mensile del proprietario" → Run workflow apre quella del mese in corso, se manca.

`python3 script/prove_promemoria.py` prova queste regole su risposte di GitHub costruite e controlla che il file vero abbia una sezione valida.

## La pagina pubblicata

`calendario.ics` e `index.html` non sono mai committati: li genera `pubblica.yml` a ogni aggiornamento di `main` (un merge o un commit del proprietario) e li pubblica su GitHub Pages insieme ai file di `pagina_web/`. Prima rifà i controlli di `script/verifica.py`, perché un commit del proprietario non passa da `verifica.yml`: se uno fallisce non pubblica nulla e il calendario resta quello di prima. Tutto il testo della pagina sta in `pagina_web/modello_index.html`, l'aspetto in `pagina_web/stile.css` (una PR come le altre); lo script fornisce solo i segnaposto che dipendono dai dati (`{{righe_tabella}}`, l'unico obbligatorio; `{{numero_eventi}}`, `{{url_webcal}}`, `{{url_ics}}`, `{{generato_il}}`, `{{titolo}}`, `{{descrizione}}`). Nella tabella gli eventi sono in ordine cronologico inverso: il più recente in alto. GitHub Pages pubblica solo dal ramo `main` e serve `calendario.ics` come `text/calendar`; il calendario si pubblica solo così (niente Releases), e gli altri siti mettono solo un link `webcal://`. `DTSTAMP` e `LAST-MODIFIED` di un evento sono la sua ultima modifica (l'ultima tra `verificato_il` e i `letto_il` delle fonti), non l'ora della generazione: un calendario senza cambi resta identico. Google Calendar aggiorna le sottoscrizioni ogni 12–24 ore: il ritardo è accettato.

## Cosa vede chi consulta il calendario

Per ogni evento: titolo, uguale nel calendario e nella tabella della pagina (per un evento fuori dall'Italia comincia con la bandiera del paese, poi viene l'eventuale prefisso di stato: «🇦🇹 [da verificare] Pattinata – Weissensee»; su Windows la bandiera si vede come le due lettere del codice), date, luogo, e una descrizione breve, una riga per voce con l'etichetta tra parentesi quadre (mai seguita dai due punti, che gli organizzatori usano nei loro testi), in quest'ordine: `[Categorie ammesse]` (o "Non ancora pubblicate" per `annunciato`, "Da verificare" negli altri casi senza categorie, "Pattinata non competitiva" per le pattinate), `[Distanze]`, `[Organizzatore]`, `[Scadenza iscrizioni]` (per le gare federali, cioè con la lista FISR, un regolamento di gara o un comunicato tra gli indirizzi, seguita da "(tramite società di appartenenza)"), le `note` in `[Informazioni]` e per ultimi **i link**, ciascuno solo se c'è: `[URL]`, la pagina dell'organizzatore (`url_ufficiale`, altrimenti `url_iscrizione`, quando non è un regolamento di gara), poi `[Regolamento FISR]`, il regolamento di gara su fisr.info (preso da `url_ufficiale` o dalle `fonti`). L'etichetta dice sempre che cos'è il link: una voce che ha solo il regolamento mostra solo `[Regolamento FISR]`. Nella proprietà `URL` dell'evento (Calendario di Apple la mostra, Google la ignora) e sul nome nella tabella della pagina va **un solo link**, quello principale: `url_ufficiale`, altrimenti `url_iscrizione`. `nome_fonte`, `prova`, `fonti`, `stato`, `verificato_il` e `note_interne` sono dati di lavoro: restano nell'YAML e non vanno nella descrizione, tranne l'indirizzo del regolamento di gara, che il generatore prende dalle `fonti`. Le `note` sono visibili a tutti: scriverle per chi pattina (impianto, orari, quote, come ci si iscrive); tutto il resto (dubbi, doppioni, anomalie di lettura, cosa ricontrollare) va in `note_interne`.
