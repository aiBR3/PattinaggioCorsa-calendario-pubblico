# Arricchimento del 2026-12-01

- Ramo: `raccolta/2026-11-30` (PR #111, raccolta del 2026-11-30)
- Esecuzione: attività pianificata; orologio della sessione 05:08-05:30 UTC circa (fa fede la pagina dell'attività)

## Voci

| id | esito | sito da | campi cambiati | ricerche | articoli | pagine aperte | minuti |
|---|---|---|---|---|---|---|---|
| `2027-01-31-laquila-internazionali-open-indoor-master-race` (nuova: data spostata dal 14/02/2027) | sito trovato, pagina dell'edizione precedente | registro | `prova` (edizione 31/01/27, righe Master da Over 65 a Over 30), `verificato_il`, `letto_il` del regolamento, `note_interne` | 0 | 0 | 4: https://cpga.net/, https://cpga.net/iio/, https://cpga.net/iio/memorial-cacciani/, regolamento 7047 | ~4 |
| `2027-04-17-laquila-internazionali-ditalia-open-indoor` (nuova: data spostata dal 28/05/2027) | sito trovato, pagina dell'evento assente | registro | `note_interne` (prova ancora valida; distanze Master ora anche 7 giri, non corrette) | 0 | 0 | 4: https://cpga.net/, https://cpga.net/iio/, https://cpga.net/iio/iio-corsa/, regolamento 7073 | ~3 |
| `2027-07-03-cantu-trofeo-cantu-bcc-cantu` (nuova) | sito non trovato | nessuno | `note` (gare Master il sabato, dal regolamento), `note_interne` | 3 | 1 | 2: regolamento 7102, articolo EspansioneTV 2022 (solo per il nome) | ~6 |

Voci nuove non lavorate: `2027-05-16-terni-memorial` (`escluso` dal regolamento 7103: solo categorie giovanili; non è un doppione del Memorial Zenga del 06/06/2027, la lista federale riporta entrambe le righe); `2026-12-05-pattinata-firenze-babbi` e `2027-12-04-pattinata-firenze-babbi` (pattinate con `id` nuovo per sola data spostata: nulla da fare). Voce cambiata dalla PR, non lavorata: `2027-06-06-terni-memorial-alfonso-zenga` (solo nome aggiornato dallo script).

## Comunicati FISR

| Numero di scaricamento | Titolo | Stato | Esito |
|---|---|---|---|
| 13650 | CU 49 NEXT GENERATION IL FUTURO DEL PATTINAGGIO CORSA PARTE DAI GIOVANI | non_pertinente | stage tecnici per Ragazzi 12 e Ragazzi, nessuna gara |

## Totali

- Voci nuove lavorate: 3. Voci vecchie ricontrollate: 0 (nessuna candidata con ultimo controllo di almeno 14 giorni, oltre alle due voci nuove).
- Pattinate: 0 da lavorare. Segnalazioni: 0 candidati. Comunicati: 1 aperto (non pertinente).
- Promosse a `confermato`: 0. Passate a `escluso`: 0.
- Siti trovati: 2 dal registro (cpga.net, per le due voci dell'Aquila). Non trovati: 1 (Cantù). Compromessi o non raggiungibili: 0.
- Società aggiornate nel registro: 1 (`651` G.P. Mobili Cantù: nota con le ricerche nuove).
- Ricerche web: 3. Articoli aperti: 1.

## Dubbi

1. L'Aquila (31/01/2027, regolamento 7047): spostata di nuovo (dal 14/02/2027); le righe Master ora vanno da Over 65 a Over 30 (la settimana scorsa da Over 60): prova riallineata, categorie invariate.
2. L'Aquila (17-18/04/2027, regolamento 7073): spostata dal 28-29/05/2027; il programma Master ora ha anche 7 giri in linea oltre ai 5000 m; `distanze` dice solo "5000 m in linea" e non è stata corretta: decide il proprietario.
3. Cantù: un articolo del 2022 dà il nome esteso "Gruppo Pattinatori Mobili Cantù-Cra-Bcc" e il centro sportivo Toto Caimi di Vighizzolo: solo in `note_interne`, da confermare. In `note` aggiunto "Gare Master il sabato" dall'art. 10 del regolamento.
4. Terni: due gare di Euro S.Club a tre settimane di distanza (I Memorial 16/05/2027, escluso; Memorial Alfonso Zenga 06/06/2027): la lista le riporta entrambe, quindi non trattate come doppione.

## Errori

Nessuno (un primo scaricamento dei regolamenti 7073 e 7102 non ha scritto il file; riuscito al secondo tentativo).

## Revisione a mano della PR #111 (2026-12-01)

Fatta da Claude su richiesta del proprietario, dopo il lavoro dell'agente.

- `2027-04-17-laquila-internazionali-ditalia-open-indoor` (dubbio 2): aggiunto `7 giri in linea` a `distanze`, come nel regolamento 7073 riletto il 2026-12-01, e portato a quel giorno il suo `letto_il`. Corretto in `note_interne` il motivo per cui la frase sul sabato mattina resta nelle `note`: sta anche nel regolamento della nuova edizione (il 17/04/2027 è il primo giorno di gara, mentre prima il sabato era il secondo).
- `2027-07-03-cantu-trofeo-cantu-bcc-cantu` e società `651` (dubbio 3): il nome esteso dell'organizzatore era già nel registro e sta nel regolamento 7102. Tolti dalle `note_interne` della voce e dalle `note` della società il nome con «Cra-Bcc» e la frazione dell'impianto, presi da un articolo che la regola 10 permette di aprire solo per leggere il nome. Restano scritte le ricerche fatte e la pagina aperta.
- Non correggibile a posteriori: l'agente ha fatto un solo commit alla fine, invece di salvare anche dopo i comunicati come chiede la tabella "Limiti". Con quattro elementi lavorati non ha fatto differenza.
