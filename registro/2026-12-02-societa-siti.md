# Registro delle società: siti e social indicati dal proprietario (2026-12-02)

Il proprietario ha restituito la tabella "società | url" delle 104 società che in `dati/societa.yaml` erano `senza_sito` o `solo_social`; ogni riga è stata riabbinata per nome (`nome`, o `nome_fisr` se vuoto: nessun doppione). Le scelte sui casi dubbi sono del proprietario. Il risultato voce per voce sta in `dati/societa.yaml` (`fonte_sito`, `note`): qui c'è solo ciò che lì non sta.

- Righe: 104, tutte abbinate. 82 voci cambiate; 22 uguali (6 senza indirizzo, 16 con lo stesso social di prima).
- Siti aperti dalla shell con `curl`: 27 indirizzi. Al primo giro (20 secondi di attesa) non hanno risposto pattinaggiocaronno.it, gruppopattinaggio.it, pattinatorilibertas.it e piaceskaters.it; al secondo giro, poco dopo, tutti e quattro hanno risposto 200 con nome e pattinaggio nel testo: guasto passeggero.
- gpmobilicantu.it e skyroller.it caricano il testo con JavaScript e non dichiarano `<meta name="fragment">`: dalla shell arriva una pagina senza testo, quindi `sito_da_verificare`.
- pattinaggiocivitanova.it è fatto con Tilda: lettere cirilliche nei commenti del codice, nelle etichette dei riquadri e come prima lettera di due parole (titolo e un pulsante); il testo è in italiano e non ci sono pagine estranee, quindi non è un segno di sito compromesso. Il titolo in `fonte_sito` è scritto con lettere latine.
- Non usati: il sito trovato per Nuova Rinascita Pattinaggio (è di un'altra società), quello trovato per Team Roller Senigallia (personale di un istruttore) e la pagina Facebook indicata anche per il codice 4448 (assegnata al 1901): i motivi sono nelle `note` delle voci.
- Pagine Facebook e profili Instagram: non aperti (voce di diario del 2026-12-02).
- Il nome della pagina Facebook di A.S.D. Roller Team Centro Italia richiama il dominio rollerteamcentroitalia.it, che dalla shell non ha risposto: resta solo il social.
