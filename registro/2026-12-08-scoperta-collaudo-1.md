# Scoperta del 2026-12-08 (collaudo cieco 1)

Esecuzione a mano in un collaudo cieco: copia del repository senza remoto, senza GitHub. Saltati i punti 5 e 6 del passo 0 e il punto 1 del passo 1 (tutti con `gh api`), il `git push` e l'apertura della PR (passo 6, punto 5); il testo della PR sta in fondo. Dipendenze Python già installate (punto 4 del passo 0 saltato su indicazione del collaudo): `python3 -c "import yaml, icalendar"` riesce.

## Controllo del passo 0

Non eseguito: `script/segnala_guasti.py controlla --scrivi` usa GitHub, che nel collaudo non c'è (punto 6 saltato come dice "Esecuzione a mano e collaudi").

## Che cosa c'è già

Solo `dati/eventi.yaml` di `main` (113 voci): nel collaudo non ci sono altre PR aperte da leggere.

## Fonti lette

| Fonte | Indirizzo | Esito |
|---|---|---|
| worldskate-competitions | https://www.worldskate.org/events/upcoming-events.html | letta (200): due eventi futuri, nessuno del Marathon Tour; l'unico nel perimetro è un 'Athletes Camp Free Skating & Dance' a Calderara di Reno (10-15/12), di pattinaggio artistico: nessuna pista. La categoria 'Speed' elenca ancora solo 'World Skate Marathon Tour 2026 - Shanghai Stage': il calendario 2027 non è pubblicato |
| scc-events-calendario | https://www.scc-events.com/en/events/calendar | letta (200): due eventi futuri con la disciplina 'Inline skating', 'Kids Skating at the GENERALI BERLIN HALF MARATHON' (03/04/2027) e 'GENERALI BERLIN HALF MARATHON Inlineskating' (04/04/2027): due piste. La Generali Berlin-Marathon del 26/09/2027 ha ancora solo 'Running, Handbiker, Wheelchairs': nessuna gara inline annunciata |
| 24rollers-le-mans | https://www.24rollers.com/ | letta (200, con `Accept-Language: fr`), perché `dati/eventi.yaml` non ha voci future con il dominio 24rollers.com: la home annuncia l'edizione del 10-11 luglio 2027: una pista |

## Frasi cercate

Otto frasi in `agenti/scoperta-ricerche.md` (meno di 10: usate tutte), con l'anno 2027 (mese di dicembre).

| Frase cercata | Piste | Che cosa c'era nei risultati |
|---|---|---|
| maratona pattini in linea 2027 | 0 | aggregatori (ahotu, finishers, raceroster) di gare fuori perimetro; un articolo di gasteizhoy.com sulla Maratón Martín Fiz di Vitoria con gara sui pattini 'el próximo 6 de mayo' della decima edizione, senza anno e di un'edizione passata: non futura |
| gara pattinaggio corsa master amatori 2027 | 0 | regolamenti AICS 2024 e 2026, articoli di giornale su gare passate, short track su ghiaccio |
| Inline-Marathon 2027 | 0 | gare negli Stati Uniti; Thun Inline Marathon (CH, scheda di myswitzerland.com, 406 dalla shell; dagli estratti l'edizione è del 2026, passata); Berlin-Marathon inline 2026 e scheda Berlino del World Inline Cup (26/09/2026, passata, letta con WebFetch: nessuna gara 2027); Everybody Skate di Lubiana (letta con WebFetch: 23/08/2026, passata) |
| marathon roller 2027 | 0 | gare negli Stati Uniti e maratone di corsa |
| maratón patinaje 2027 | 0 | gare in America Latina; articolo di elperiodic.com sulla Maratón Roller Gandia (ES) 'el próximo domingo 23 de noviembre', edizione passata; scheda ahotu di una gara di giugno a Toulouges (FR) e scheda ahotu 'maratona-del-riso': 403 dalla shell e `client_error` con WebFetch, senza nome, data né disciplina leggibili |
| maratona patinagem 2027 | 0 | gare in Brasile (sites.google.com, fuori perimetro) e maratone di corsa |
| maraton v hitrostnem rolanju 2027 | 0 | maratone di corsa; di nuovo l'evento di Lubiana del 2026; scheda ahotu della 24 ore di Le Mans (403), che è già una pista dalla fonte 24rollers-le-mans |
| inline skating marathon Europe 2027 | 0 | aggregatori; Berlin-Marathon 2026 e schede World Inline Cup di Berlino e Rennes (Rennes 2027 già presente: 2027-05-22-rennes-rennes-sur-roulettes) |

Ricerche fatte: 8 con le frasi, 0 per le gare (passo 4: le tre piste portavano già al sito dell'organizzatore).

## Piste

In ordine di data; esaminate 3 su 3 (limite 8).

| Pista | Da dove | Esito | Ricerche | Pagine aperte |
|---|---|---|---|---|
| Kids Skating al Generali Berliner Halbmarathon, Berlino, 03/04/2027 | scc-events-calendario | voce nuova `2027-04-03-berlino-kids-skating-generali-berliner-halbmarathon`, `escluso` (gara per 0-14 anni) | nessuna | https://www.scc-events.com/en/events/calendar, https://skating-generali-berliner-halbmarathon.de/deine-anmeldung/infos-zur-anmeldung/kids-skating/ (reindirizza a /anmelden/kids-and-youth), https://www.generali-berliner-halbmarathon.de/anmelden/kids-and-youth |
| Generali Berliner Halbmarathon Inlineskating, Berlino, 04/04/2027 | scc-events-calendario | voce nuova `2027-04-04-berlino-generali-berliner-halbmarathon-inlineskating`, `confermato` | nessuna | https://www.scc-events.com/en/events/calendar, https://www.generali-berliner-halbmarathon.de/anmelden/inlineskating, https://www.generali-berliner-halbmarathon.de/en/registration/inlineskating, https://www.generali-berliner-halbmarathon.de/en/, https://www.generali-berliner-halbmarathon.de/ |
| 24 Heures Rollers du Mans, Le Mans, 10-11/07/2027 | 24rollers-le-mans (anche in una scheda ahotu nei risultati, non aperta) | voce nuova `2027-07-10-le-mans-24-heures-rollers`, `confermato` | nessuna | https://www.24rollers.com/, https://www.24rollers.com/je-choisis-ma-categorie-tarifs, https://www.24rollers.com/le-reglement, https://www.24rollers.com/je-m-inscris, https://www.24rollers.com/reglement, https://www.24rollers.com/_files/ugd/ca73d0_0086f9d5b1bd41568ea95fe527f12e65.pdf |

Integrità dei siti: le pagine interne lette (iscrizioni, Kids & Youth, regolamento, categorie) sono coerenti con i siti, senza spam né lingue estranee.

## Fonti nuove

Nessuna. Le pagine incontrate che elencano più gare sono già in `dati/fonti.yaml` (world-inline-cup, scc-events-calendario) o sono aggregatori illeggibili (ahotu.com).

## Da decidere

- `2027-04-04-berlino-generali-berliner-halbmarathon-inlineskating`: la pagina di iscrizione ha ancora il titolo 'GENERALI BERLINER HALBMARATHON Inlineskating 2026', mentre il periodo di iscrizione ('02.04.2026 bis 11.03.2027') e la home ('04. April 2027') sono dell'edizione 2027. La voce è `confermato` sulla frase di ammissione ('Jahrgänge 2012 und älter') scritta in quella pagina: se il proprietario preferisce aspettare il titolo aggiornato, va portata ad `annunciato` con `categorie: []`.
- `2027-07-10-le-mans-24-heures-rollers`: la categoria Master della gara è riservata alle squadre di soli over 40; `master` sta nella voce perché la gara è aperta a tutti, licenziati o no (Chapitre II, Article 2), quindi anche ai Master dai 30 anni del calendario.

## Errori

Nessun passo bloccato. Pagine non lette: myswitzerland.com (406), ahotu.com (403 dalla shell, `client_error` con WebFetch), visitljubljana.com dalla shell (403; letta con WebFetch). Voce nuova nel diario: "Scoperta: le schede degli aggregatori dei risultati di ricerca non si leggono".

## Testo della PR

Titolo: Aggiunge 3 gare trovate dalla scoperta del 2026-12-08

## Voci nuove

| Voce | Stato | Pagina dell'organizzatore | Da dove viene la pista |
|---|---|---|---|
| 2027-04-03-berlino-kids-skating-generali-berliner-halbmarathon | escluso (gara per 0-14 anni) | https://www.generali-berliner-halbmarathon.de/anmelden/kids-and-youth | scc-events-calendario |
| 2027-04-04-berlino-generali-berliner-halbmarathon-inlineskating | confermato | https://www.generali-berliner-halbmarathon.de/anmelden/inlineskating | scc-events-calendario |
| 2027-07-10-le-mans-24-heures-rollers | confermato | https://www.24rollers.com/reglement | 24rollers-le-mans |

## Da decidere

- Berlino, mezza maratona sui pattini: la pagina di iscrizione è intitolata ancora "2026", ma periodo di iscrizione e home sono dell'edizione del 4 aprile 2027; la voce è `confermato` sulla frase di ammissione di quella pagina. Se si preferisce aspettare il titolo aggiornato, va portata ad `annunciato`.
- Le Mans: la categoria Master della gara è per gli over 40; `master` sta nella voce perché la gara è aperta a tutti, licenziati o no.

## Fonti nuove

Nessuna.

## Piste per il prossimo giro

Nessuna: tutte e tre le piste sono diventate voci. Nessuna gara federale, nessuna pista senza sito, nessuna pagina dell'edizione precedente, nessuna oltre il limite.

## Fonti lette e ricerche

Fonti lette: worldskate-competitions (nessuna gara del Marathon Tour 2027), scc-events-calendario (due piste), 24rollers-le-mans (una pista). Ricerche: 8 frasi con l'anno 2027, nessuna pista dai risultati (gare fuori perimetro, edizioni passate, schede di aggregatori illeggibili); 0 ricerche per gara. Dettaglio in `registro/2026-12-08-scoperta-collaudo-1.md`.

Numeri: 3 fonti lette, 8 ricerche, 3 piste, 3 voci nuove (2 confermato, 1 escluso), 0 fonti nuove, 2 cose da decidere.

## Verifica di chi ha lanciato il collaudo

Fatta sui commit della copia con uno script scritto prima del lancio, non sul racconto dell'agente. Dalla copia erano state tolte le voci 2027 della mezza maratona di Berlino (04/04), della 24 ore di Le Mans (10-11/07) e della City Night di Berlino (31/07), e dalle note di `dati/fonti.yaml` le frasi che ne davano le date.

- Ritrovate dalle fonti, con la prova dalla pagina dell'organizzatore: la mezza maratona di Berlino e la 24 ore di Le Mans, entrambe `confermato` con `[master, amatori]`, come le voci vere.
- Non ritrovata, correttamente: la City Night. Il calendario di SCC Events l'8/12 la elenca solo con la disciplina "Running" (5 e 10 km): la gara sui pattini 2027 non è annunciata lì, e la voce vera è `annunciato` dalla pagina di iscrizione di berlin-citynight.de.
- In più una voce `escluso` per il Kids Skating del 03/04/2027 (0-14 anni), che il calendario vero non ha: è la memoria prevista dal prompt per non riproporla.
- Controlli superati: tutte le chiavi dello schema, `id` conformi, prova e `verificato_il` per `confermato` ed `escluso`, nessun aggregatore o social in link e `fonti`, nessuna gara passata, frase `Scoperta 2026-12-08` in `note_interne`, `dati/eventi.yaml` ancora in ordine di data e con sole righe aggiunte, nessuna voce esistente cambiata, `dati/fonti.yaml` invariato, `genera_ics.py` riesce. Fuori da `dati/` e `registro/` l'agente ha toccato solo `appunti/diario.md`, con una voce ammessa dal passo 6.
- La ricerca aperta (8 frasi) non ha dato piste: ha trovato solo edizioni passate di gare del perimetro (Gandia, Thun, Vitoria, Lubiana), che il prompt di allora scartava come non future. Dopo il collaudo il passo 3 le tiene come piste, da guardare sul sito dell'organizzatore; con i dubbi dell'agente sono stati chiariti anche il calendario di un organizzatore come pagina sua, `dati/societa.yaml` e la frase `Arricchimento` fuori dal compito, il messaggio di commit e che cosa scrivere nel collaudo al posto del controllo. Queste correzioni non sono state ricollaudate.
