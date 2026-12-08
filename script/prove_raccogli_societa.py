#!/usr/bin/env python3
"""
prove_raccogli_societa.py — prove automatiche di raccogli_societa.py su pagine e registri costruiti.

Non legge la rete e non tocca il repository: lavora su registri finti in una cartella temporanea e sostituisce le funzioni che scaricano le pagine. Protegge le regole che contano quando lo script gira da solo in societa.yml:
  - i campi compilati a mano o dall'arricchimento (nome, citta, sito, social, stato_sito, fonte_sito, note) non vengono mai toccati;
  - una società nuova entra come `senza_sito`; una società assente dalle classifiche lette resta com'era;
  - nella stessa stagione le classifiche si aggiungono, in una stagione nuova si sostituiscono;
  - un organizzatore che sembra il nome di una persona non viene trascritto da nessuna parte (regola 9);
  - senza classifiche, o con un file di raccolta che non esiste, lo script si ferma senza scrivere il registro;
  - un registro letto e riscritto senza modifiche resta identico; un registro non valido ferma lo script.

Uso:
    python3 script/prove_raccogli_societa.py

Esce con 0 se tutte le prove passano, con 1 altrimenti.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

CARTELLA_SCRIPT = Path(__file__).resolve().parent
if not (CARTELLA_SCRIPT / "raccogli_societa.py").is_file():
    sys.exit(f"Non trovo raccogli_societa.py in {CARTELLA_SCRIPT}: questo file va tenuto accanto allo script")
sys.path.insert(0, str(CARTELLA_SCRIPT))
import raccogli_societa as rs  # noqa: E402

OGGI = date(2027, 7, 1)
CAMPI_A_MANO = ["nome", "citta", "sito", "social", "stato_sito", "fonte_sito", "note"]

esiti: list[bool] = []


def verifica(nome: str, condizione: bool, dettaglio: object = "") -> None:
    esiti.append(bool(condizione))
    print(("ok       " if condizione else "FALLITA  ") + nome + (f" — {dettaglio}" if dettaglio != "" and not condizione else ""))


def si_ferma(funzione, *argomenti) -> str | None:
    """Il messaggio con cui la funzione si ferma (sys.exit), oppure None se non si ferma; un'eccezione non è un arresto previsto."""
    try:
        funzione(*argomenti)
    except SystemExit as uscita:
        return str(uscita.code)
    except Exception as errore:  # noqa: BLE001 — qui serve solo a far fallire la prova invece di interrompere le altre
        return f"eccezione inattesa {type(errore).__name__}: {errore}"
    return None


def societa_di_siena() -> dict:
    voce = rs.voce_nuova("302", "A.S.D.MENS SANA 1871")
    voce.update({"nome": "ASD MENS SANA 1871", "citta": "Siena", "regione": "Toscana", "sito": "https://www.esempio-siena.it",
                 "social": "https://www.facebook.com/esempio", "stato_sito": "sito_verificato", "fonte_sito": "regolamento di gara id_manif 1; aperto il 2026-11-06",
                 "ultima_stagione": "2025/26", "classifiche": ["Trofeo Tiezzi 2025/26"], "gare_organizzate": ["Gara vecchia (SIENA - 12/04/26)"],
                 "ultimo_controllo": date(2026, 11, 6), "note": "nota scritta a mano"})
    return voce


def societa_assente() -> dict:
    voce = rs.voce_nuova("700", "PATTINATORI ASSENTI")
    voce.update({"ultima_stagione": "2025/26", "classifiche": ["Trofeo Bonacossa 2025/26"], "gare_organizzate": ["Gara di prova (ROMA - 01/05/26)"],
                 "ultimo_controllo": date(2026, 11, 6)})
    return voce


def registro_di_prova() -> dict[str, dict]:
    return {"302": societa_di_siena(), "700": societa_assente()}


def prove_pagine() -> None:
    pagina = """<table><tr><th>Pos</th><th>Codice</th><th>Societa'</th><th>Punti</th></tr>
    <tr><td>1</td><td>302</td><td>A.S.D.MENS SANA 1871</td><td>120</td></tr>
    <tr><td>2</td><td> 81 </td><td>SKATING&nbsp;CONCOREZZO</td><td>90</td></tr>
    <tr><td>3</td><td>senza codice</td><td>SOCIETA' SENZA CODICE</td><td>10</td></tr>
    <tr><td>4</td><td>999</td><td></td><td>5</td></tr></table>"""
    verifica("classifica: righe con posizione, codice e sigla", rs.righe_classifica(pagina) == [("302", "A.S.D.MENS SANA 1871"), ("81", "SKATING CONCOREZZO")], rs.righe_classifica(pagina))
    verifica("classifica vuota: nessuna riga", rs.righe_classifica("<table><tr><td>Nessun risultato</td></tr></table>") == [])
    verifica("stagione dall'anno di fisr.info", rs.stagione_da_anno(2027) == "2026/27", rs.stagione_da_anno(2027))
    with tempfile.TemporaryDirectory() as cartella:
        raccolta = Path(cartella) / "raccolta.json"
        raccolta.write_text(json.dumps({"righe": [{"id_manif": 7101}, {"id_manif": None}, {"id_manif": "7047"}],
                                         "regolamenti_scansione": [{"id_manif": 7101}, {"id_manif": 980}]}), encoding="utf-8")
        verifica("regolamenti dal file di raccolta: unici e in ordine numerico", rs.id_regolamenti(raccolta) == ["980", "7047", "7101"], rs.id_regolamenti(raccolta))


def prove_abbinamento() -> None:
    registro = registro_di_prova()
    verifica("abbinamento: sigla identica, anche con spazi e punti diversi", rs.abbina("A.S.D. MENS SANA 1871", registro) == "302", rs.abbina("A.S.D. MENS SANA 1871", registro))
    simili = {"1": rs.voce_nuova("1", "ROLLER PESCARA"), "2": rs.voce_nuova("2", "ROLLER TEAM PESCARA"), "3": rs.voce_nuova("3", "PESCARA ROLLER CLUB")}
    verifica("abbinamento: più società troppo simili, nessuna scelta", rs.abbina("ASD Roller Club Pescara Nord", simili) is None, rs.abbina("ASD Roller Club Pescara Nord", simili))
    verifica("abbinamento: nome senza parole in comune, nessuna scelta", rs.abbina("Mario Rossi", registro) is None)


def prove_aggiornamento() -> None:
    registro = registro_di_prova()
    prima = copy.deepcopy(registro)
    classifiche = {"302": {"sigle": {"MENS SANA 1871 SIENA"}, "classifiche": {"Trofeo Tiezzi 2026/27"}, "regioni": {"Toscana"}},
                   "999": {"sigle": {"NUOVA SOCIETA ROLLER"}, "classifiche": {"Trofeo Bonacossa 2026/27"}, "regioni": {"Marche"}}}
    gare = [{"titolo": "Trofeo di Siena", "luogo_data": "SIENA - 06/06/27", "organizzato_da": "A.S.D. MENS SANA 1871"},
            {"titolo": "Gara di paese", "luogo_data": "PAESE - 13/06/27", "organizzato_da": "Mario Rossi"}]
    regolamenti = [{"id_manif": "7200", "societa": "A.S.D.MENS SANA 1871", "siti": ["www.nuovo-sito-siena.it", "https://www.esempio-siena.it"]},
                   {"id_manif": "7201", "societa": "A.S.D. MENS SANA 1871", "siti": ["https://www.nuovo-sito-siena.it"]}]
    rapporto: list[str] = []
    rs.aggiorna_registro(registro, 2027, classifiche, gare, regolamenti, OGGI, rapporto)
    siena, nuova, assente = registro["302"], registro.get("999"), registro["700"]
    verifica("campi a mano mai toccati", all(siena[c] == prima["302"][c] for c in CAMPI_A_MANO), {c: siena[c] for c in CAMPI_A_MANO if siena[c] != prima["302"][c]})
    verifica("sigle: si aggiungono, non si tolgono", siena["sigle_fisr"] == ["A.S.D.MENS SANA 1871", "MENS SANA 1871 SIENA"], siena["sigle_fisr"])
    verifica("stagione nuova: classifiche sostituite", siena["classifiche"] == ["Trofeo Tiezzi 2026/27"] and siena["ultima_stagione"] == "2026/27", (siena["classifiche"], siena["ultima_stagione"]))
    verifica("gare organizzate ricostruite dai risultati della stagione", siena["gare_organizzate"] == ["Trofeo di Siena (SIENA - 06/06/27)"], siena["gare_organizzate"])
    verifica("sito candidato dal regolamento, una volta sola e senza il sito già noto", siena["siti_candidati"] == ["https://www.nuovo-sito-siena.it"], siena["siti_candidati"])
    verifica("ultimo controllo: la data di oggi per chi è nelle classifiche", siena["ultimo_controllo"] == OGGI, siena["ultimo_controllo"])
    verifica("società nuova: entra senza sito, con sigla, regione e stagione", nuova is not None and nuova["stato_sito"] == "senza_sito" and nuova["sito"] == "" and nuova["nome_fisr"] == "NUOVA SOCIETA ROLLER" and nuova["regione"] == "Marche" and nuova["ultima_stagione"] == "2026/27", nuova)
    verifica("società assente dalle classifiche: resta com'era", assente == prima["700"], assente)
    verifica("nome di persona tra gli organizzatori: non trascritto", "Mario Rossi" not in json.dumps(registro, default=str) and "Mario Rossi" not in "\n".join(rapporto), [r for r in rapporto if "Rossi" in r])
    verifica("tutte le voci restano valide", all(not rs.valida_voce(v) for v in registro.values()), {k: rs.valida_voce(v) for k, v in registro.items() if rs.valida_voce(v)})

    rs.aggiorna_registro(registro, 2027, {"302": {"sigle": {"A.S.D.MENS SANA 1871"}, "classifiche": {"Campionato Italiano Strada 2026/27"}, "regioni": set()}}, [], [], OGGI, [])
    verifica("stessa stagione: classifiche aggiunte, non sostituite", registro["302"]["classifiche"] == ["Campionato Italiano Strada 2026/27", "Trofeo Tiezzi 2026/27"], registro["302"]["classifiche"])


def prove_file() -> None:
    with tempfile.TemporaryDirectory() as cartella_testo:
        cartella = Path(cartella_testo)
        percorso = cartella / "societa.yaml"
        rs.scrivi_registro(percorso, registro_di_prova())
        primo = percorso.read_text(encoding="utf-8")
        rs.scrivi_registro(percorso, rs.carica_registro(percorso))
        verifica("registro letto e riscritto senza modifiche: identico", percorso.read_text(encoding="utf-8") == primo)
        verifica("registro letto: voci per codice", sorted(rs.carica_registro(percorso)) == ["302", "700"])

        def registro_scritto(testo: str) -> Path:
            sbagliato = cartella / "sbagliato.yaml"
            sbagliato.write_text(testo, encoding="utf-8")
            return sbagliato

        doppio = primo + primo.split("\n\n", 1)[1]
        verifica("codice ripetuto: lo script si ferma", "duplicato" in (si_ferma(rs.carica_registro, registro_scritto(doppio)) or ""))
        verifica("stato del sito non ammesso: lo script si ferma", "stato_sito" in (si_ferma(rs.carica_registro, registro_scritto(primo.replace('"sito_verificato"', '"sito_bellissimo"'))) or ""))
        verifica("chiave sconosciuta: lo script si ferma", "sconosciute" in (si_ferma(rs.carica_registro, registro_scritto(primo.replace('  note: "nota scritta a mano"', '  note: "nota scritta a mano"\n  telefono: "000"'))) or ""))
        verifica("non è un elenco: lo script si ferma", "elenco" in (si_ferma(rs.carica_registro, registro_scritto("societa: {}\n")) or ""))


def prove_principale() -> None:
    originali = (rs.leggi_classifiche, rs.leggi_risultati, rs.leggi_regolamenti)
    letti: list[list[str]] = []
    try:
        rs.leggi_risultati = lambda anno, pausa, rapporto: []
        rs.leggi_regolamenti = lambda ids, pausa, rapporto: letti.append(ids) or []
        with tempfile.TemporaryDirectory() as cartella_testo:
            cartella = Path(cartella_testo)
            percorso = cartella / "societa.yaml"
            rs.scrivi_registro(percorso, registro_di_prova())
            prima = percorso.read_text(encoding="utf-8")
            argomenti = ["--anno", "2027", "--registro", str(percorso), "--rapporto", str(cartella / "rapporto.md")]

            rs.leggi_classifiche = lambda anno, pausa, rapporto: {}
            messaggio = si_ferma(rs.principale, argomenti)
            verifica("nessuna classifica letta: si ferma e non scrive il registro", "nessuna società" in (messaggio or "") and percorso.read_text(encoding="utf-8") == prima, messaggio)

            rs.leggi_classifiche = lambda anno, pausa, rapporto: {"302": {"sigle": {"A.S.D.MENS SANA 1871"}, "classifiche": {"Trofeo Tiezzi 2026/27"}, "regioni": set()}}
            messaggio = si_ferma(rs.principale, argomenti + ["--raccolta", str(cartella / "manca.json")])
            verifica("file di raccolta che non esiste: si ferma e non scrive il registro", "non trovato" in (messaggio or "") and percorso.read_text(encoding="utf-8") == prima, messaggio)
            verifica("anno mancante: si ferma", "--anno" in (si_ferma(rs.principale, ["--registro", str(percorso)]) or ""))

            raccolta = cartella / "raccolta.json"
            raccolta.write_text(json.dumps({"righe": [{"id_manif": 7200}], "regolamenti_scansione": []}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):  # il rapporto che lo script stampa non serve qui: si legge dal file
                esito = rs.principale(argomenti + ["--raccolta", str(raccolta)])
            scritto = rs.carica_registro(percorso)
            verifica("esecuzione completa: registro scritto e valido, rapporto con la stagione", esito == 0 and scritto["302"]["ultima_stagione"] == "2026/27" and "stagione 2026/27" in (cartella / "rapporto.md").read_text(encoding="utf-8"), esito)
            verifica("esecuzione completa: legge i regolamenti del file di raccolta", letti == [["7200"]], letti)
    finally:
        rs.leggi_classifiche, rs.leggi_risultati, rs.leggi_regolamenti = originali


def principale() -> int:
    prove_pagine()
    prove_abbinamento()
    prove_aggiornamento()
    prove_file()
    prove_principale()
    superate = sum(esiti)
    print(f"\n{superate}/{len(esiti)} prove superate")
    if not esiti:
        print("ERRORE: nessuna prova eseguita", file=sys.stderr)
        return 1
    return 0 if superate == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(principale())
