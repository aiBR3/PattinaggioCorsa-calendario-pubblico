#!/usr/bin/env python3
"""
verifica.py — esegue in fila tutti i controlli di una pull request: le prove automatiche degli script su casi costruiti, i controlli dei file di dati e la generazione del calendario di prova. L'elenco sta solo qui: lo usano verifica.yml (sulle PR) e valuta_fusione.py (sui dati di una PR, con gli script di main).

Uso:
    python3 script/verifica.py            esegue tutti i controlli dalla radice del repository in cui sta questo file
    python3 script/verifica.py --elenco   stampa l'elenco dei controlli, senza eseguirli

Si ferma al primo controllo che fallisce. L'ultima riga che stampa dice sempre com'è andata: "Verifica riuscita: N controlli" oppure "Verifica fallita: DESCRIZIONE". Esce con 0 se tutti i controlli passano, con 1 altrimenti.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
URL_BASE = "https://aibr3.github.io/PattinaggioCorsa-calendario-pubblico"
TEMPO_MASSIMO = 600  # secondi per controllo: il più lungo oggi ne richiede pochi

# (descrizione, argomenti dopo l'interprete Python), nell'ordine in cui si eseguono.
CONTROLLI = [
    ("Prova i ripieghi di lettura_web.py su risposte costruite", ["script/prove_lettura_web.py"]),
    ("Prova le regole di converti_fisr.py su casi costruiti", ["script/prove_converti_fisr.py"]),
    ("Controlla la memoria dei programmi dei regolamenti", ["script/converti_fisr.py", "--solo-verifica-programmi"]),
    ("Prova le regole di converti_pattinate.py su calendari costruiti", ["script/prove_converti_pattinate.py"]),
    ("Prova il filtro delle segnalazioni su risposte costruite", ["script/prove_raccogli_segnalazioni.py"]),
    ("Controlla dati/segnalazioni.yaml", ["script/raccogli_segnalazioni.py", "verifica"]),
    ("Prova l'elenco dei comunicati FISR su pagine costruite", ["script/prove_raccogli_comunicati.py"]),
    ("Controlla dati/fisr_comunicati.yaml", ["script/raccogli_comunicati.py", "verifica"]),
    ("Prova la lettura di un comunicato su PDF costruiti", ["script/prove_leggi_comunicato.py"]),
    ("Prova intervallo_scansione.py su dati costruiti", ["script/prove_intervallo_scansione.py"]),
    ("Prova i link scritti da genera_ics.py su voci costruite", ["script/prove_genera_ics.py"]),
    ("Prova gli avvisi dei guasti su risposte di GitHub costruite", ["script/prove_segnala_guasti.py"]),
    ("Prova il promemoria mensile su risposte di GitHub costruite", ["script/prove_promemoria.py"]),
    ("Prova la valutazione della fusione su casi costruiti", ["script/prove_valuta_fusione.py"]),
    ("Prova il registro delle società su pagine costruite", ["script/prove_raccogli_societa.py"]),
    ("Controlla dati/societa.yaml", ["script/raccogli_societa.py", "--solo-verifica"]),
    ("Genera e verifica l'uscita", ["script/genera_ics.py", "--ingresso", "dati/eventi.yaml", "--uscita", "uscita", "--url-base", URL_BASE]),
]


def controlla_elenco() -> None:
    """Ogni script dell'elenco deve esistere: un nome sbagliato qui farebbe passare la verifica senza eseguire nulla."""
    mancanti = [argomenti[0] for _, argomenti in CONTROLLI if not (RADICE / argomenti[0]).is_file()]
    if mancanti:
        raise SystemExit(f"Verifica fallita: non trovo {', '.join(mancanti)} in {RADICE}")


def esegui_tutti() -> int:
    controlla_elenco()
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    for descrizione, argomenti in CONTROLLI:
        print(f"::group::{descrizione}" if in_actions else f"=== {descrizione}", flush=True)
        try:
            esito = subprocess.run([sys.executable, *argomenti], cwd=RADICE, timeout=TEMPO_MASSIMO)
            codice = esito.returncode
        except subprocess.TimeoutExpired:
            print(f"nessuna risposta in {TEMPO_MASSIMO} secondi", flush=True)
            codice = None
        if in_actions:
            print("::endgroup::", flush=True)
        if codice != 0:
            print(f"Verifica fallita: {descrizione}", flush=True)
            return 1
    print(f"Verifica riuscita: {len(CONTROLLI)} controlli", flush=True)
    return 0


def principale(argomenti: list[str] | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Esegue in fila tutti i controlli di una pull request")
    analizzatore.add_argument("--elenco", action="store_true", help="stampa l'elenco dei controlli senza eseguirli")
    opzioni = analizzatore.parse_args(argomenti)
    if opzioni.elenco:
        controlla_elenco()
        for numero, (descrizione, argomenti_controllo) in enumerate(CONTROLLI, start=1):
            print(f"{numero}. {descrizione}: python3 {' '.join(argomenti_controllo)}")
        return 0
    return esegui_tutti()


if __name__ == "__main__":
    sys.exit(principale())
