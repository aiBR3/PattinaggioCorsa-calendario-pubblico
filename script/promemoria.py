#!/usr/bin/env python3
"""
promemoria.py — apre la issue del promemoria mensile del proprietario, con i compiti a calendario presi dalla sezione "A calendario" di appunti/compiti-del-proprietario.md, così la lista sta in un posto solo (decisione del proprietario, 2026-12-08). Come funziona e perché: script/LEGGIMI.md, "Promemoria mensile".

Che cosa fa: legge la sezione, controlla che contenga almeno una voce di elenco, e apre una issue intitolata "Promemoria di MESE ANNO", con l'etichetta `promemoria`, assegnata al proprietario. Se la issue di quel mese c'è già (aperta o chiusa, scritta dal bot di Actions, dal proprietario o da un collaboratore), non scrive nulla: rilanciare il workflow non crea doppioni. L'etichetta la crea se manca. Non chiude e non tocca le issue dei mesi precedenti: le chiude il proprietario.

Parla con GitHub con `gh api` (REST), attraverso la classe ApiGitHub di segnala_guasti.py; nel workflow l'autenticazione viene da GH_TOKEN. Usa solo la libreria standard.

Uso:
  python3 script/promemoria.py [--mese AAAA-MM] [--file appunti/compiti-del-proprietario.md] [--repo PROPRIETARIO/NOME] [--scrivi]
Senza --scrivi legge da GitHub e stampa che cosa farebbe, senza scrivere nulla. Senza --mese usa il mese di oggi (UTC). Esce con 0 quando ha finito, anche se la issue c'era già; con 1 quando non ha potuto fare il suo lavoro (ingressi non validi, sezione mancante o vuota, gh assente, API che non risponde o risponde in una forma inattesa).
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import segnala_guasti as sg  # noqa: E402  ApiGitHub, controlli del repository e degli autori: stanno in un posto solo

FILE_PREDEFINITO = "appunti/compiti-del-proprietario.md"
TITOLO_SEZIONE = "## A calendario"
ETICHETTA = "promemoria"
COLORE_ETICHETTA = "0e8a16"
DESCRIZIONE_ETICHETTA = "Promemoria mensile del proprietario (promemoria.yml), mai un guasto"
LUNGHEZZA_MASSIMA_SEZIONE = 5000
ESPRESSIONE_MESE = re.compile(r"^(\d{4})-(\d{2})$")
NOMI_DEI_MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]


class ErrorePromemoria(Exception):
    """Un ingresso non valido o un file senza la sezione attesa: lo script si ferma e lo dice."""


def valida_mese(testo: str) -> tuple[int, int]:
    corrispondenza = ESPRESSIONE_MESE.match(testo or "")
    if not corrispondenza:
        raise ErrorePromemoria(f"--mese deve essere nella forma AAAA-MM: ricevuto {testo!r}")
    anno, mese = int(corrispondenza.group(1)), int(corrispondenza.group(2))
    if not 1 <= mese <= 12 or not 2026 <= anno <= 2100:
        raise ErrorePromemoria(f"--mese fuori dall'intervallo ammesso (mese 01-12, anno 2026-2100): ricevuto {testo!r}")
    return anno, mese


def titolo_del_mese(anno: int, mese: int) -> str:
    return f"Promemoria di {NOMI_DEI_MESI[mese - 1]} {anno}"


def sezione_a_calendario(testo: str) -> str:
    """Le righe tra "## A calendario" e il titolo di sezione successivo, senza righe vuote ai bordi; almeno una voce di elenco."""
    righe = testo.splitlines()
    inizi = [indice for indice, riga in enumerate(righe) if riga.strip() == TITOLO_SEZIONE]
    if len(inizi) != 1:
        raise ErrorePromemoria(f"la sezione {TITOLO_SEZIONE!r} deve comparire una volta sola: trovata {len(inizi)} volte")
    corpo: list[str] = []
    for riga in righe[inizi[0] + 1:]:
        if riga.startswith("## ") or riga.startswith("# "):
            break
        corpo.append(riga)
    sezione = "\n".join(corpo).strip()
    if not sezione:
        raise ErrorePromemoria(f"la sezione {TITOLO_SEZIONE!r} è vuota")
    if not any(riga.startswith("- ") for riga in sezione.splitlines()):
        raise ErrorePromemoria(f"la sezione {TITOLO_SEZIONE!r} non contiene nessuna voce di elenco (righe che cominciano con \"- \")")
    if len(sezione) > LUNGHEZZA_MASSIMA_SEZIONE:
        raise ErrorePromemoria(f"la sezione {TITOLO_SEZIONE!r} supera {LUNGHEZZA_MASSIMA_SEZIONE} caratteri: troppo lunga per un promemoria")
    return sezione.replace("@", "＠")  # niente menzioni involontarie


def corpo_della_issue(sezione: str, anno: int, mese: int, repository: str, percorso_file: str) -> str:
    indirizzo = f"https://github.com/{repository}/blob/main/{percorso_file}"
    return (
        f"Promemoria automatico di `script/promemoria.py` per {NOMI_DEI_MESI[mese - 1]} {anno}: i compiti a calendario del proprietario, dalla sezione \"A calendario\" di [`{percorso_file}`]({indirizzo}).\n\n"
        f"{sezione}\n\n"
        "Chiudila quando hai fatto. Per cambiare la lista si cambia quella sezione, con una PR: il mese dopo la issue la riporta così com'è."
    )


def issue_del_mese(api, repository: str, titolo: str) -> dict | None:
    risposta = api.chiama("GET", f"repos/{repository}/issues?state=all&labels={quote(ETICHETTA)}&per_page=100")
    for elemento in sg.lista_di_dizionari(risposta, "issue del promemoria"):
        if "pull_request" in elemento or not sg.autore_fidato(elemento):
            continue
        if elemento.get("title") == titolo and isinstance(elemento.get("number"), int):
            return elemento
    return None


def assicura_etichetta(api, repository: str, scrivi: bool, esito: sg.Esito) -> None:
    risposta = api.chiama("GET", f"repos/{repository}/labels?per_page=100")
    esistenti = {elemento.get("name") for elemento in sg.lista_di_dizionari(risposta, "etichette")}
    if ETICHETTA in esistenti:
        return
    if not scrivi:
        esito.scrivi(f"a secco: creerei l'etichetta {ETICHETTA!r}")
        return
    creata = sg.dizionario(api.chiama("POST", f"repos/{repository}/labels", {"name": ETICHETTA, "color": COLORE_ETICHETTA, "description": DESCRIZIONE_ETICHETTA}), f"etichetta {ETICHETTA}")
    if creata.get("name") != ETICHETTA:
        raise ErrorePromemoria(f"GitHub non ha confermato la creazione dell'etichetta {ETICHETTA!r}")
    esito.scrivi(f"creata l'etichetta {ETICHETTA!r}")


def apri_promemoria(api, repository: str, testo_del_file: str, percorso_file: str, anno: int, mese: int, scrivi: bool, esito: sg.Esito) -> str:
    """Restituisce "aperta", "c'era già" o "a secco"."""
    sezione = sezione_a_calendario(testo_del_file)
    titolo = titolo_del_mese(anno, mese)
    gia = issue_del_mese(api, repository, titolo)
    if gia is not None:
        esito.scrivi(f"ok — la issue {titolo!r} c'è già (#{gia['number']}): nessuna scrittura")
        return "c'era già"
    assicura_etichetta(api, repository, scrivi, esito)
    proprietario = repository.split("/")[0]
    dati = {"title": titolo, "body": corpo_della_issue(sezione, anno, mese, repository, percorso_file), "labels": [ETICHETTA], "assignees": [proprietario]}
    if not scrivi:
        esito.scrivi(f"a secco: aprirei la issue {titolo!r}, assegnata a {proprietario}, con {sum(1 for riga in sezione.splitlines() if riga.startswith('- '))} voci")
        return "a secco"
    creata = sg.dizionario(api.chiama("POST", f"repos/{repository}/issues", dati), "issue del promemoria")
    if not isinstance(creata.get("number"), int) or creata.get("title") != titolo:
        raise ErrorePromemoria("GitHub non ha confermato l'apertura della issue del promemoria")
    esito.scrivi(f"aperta la issue #{creata['number']} {titolo!r}")
    return "aperta"


def principale(argomenti: list[str] | None = None, api=None, adesso: datetime | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Apre la issue del promemoria mensile del proprietario con la sezione \"A calendario\" dei suoi compiti")
    analizzatore.add_argument("--mese", default="", help="AAAA-MM (vuoto: il mese di oggi, UTC)")
    analizzatore.add_argument("--file", default=FILE_PREDEFINITO, help="file con la sezione \"A calendario\", relativo alla radice del repository")
    analizzatore.add_argument("--repo", default=sg.REPOSITORY_PREDEFINITO)
    analizzatore.add_argument("--scrivi", action="store_true", help="scrive su GitHub (senza: legge e stampa che cosa farebbe)")
    opzioni = analizzatore.parse_args(argomenti)
    adesso = adesso or datetime.now(timezone.utc)
    esito = sg.Esito()
    try:
        repository = sg.valida_repository(opzioni.repo)
        anno, mese = valida_mese(opzioni.mese or adesso.strftime("%Y-%m"))
        if Path(opzioni.file).is_absolute() or ".." in Path(opzioni.file).parts:
            raise ErrorePromemoria(f"--file deve essere un percorso relativo dentro il repository: ricevuto {opzioni.file!r}")
        radice = Path(__file__).resolve().parent.parent
        percorso = radice / opzioni.file
        if not percorso.is_file():
            raise ErrorePromemoria(f"non trovo {opzioni.file}")
        testo = percorso.read_text(encoding="utf-8")
        apri_promemoria(api or sg.ApiGitHub(), repository, testo, Path(opzioni.file).as_posix(), anno, mese, opzioni.scrivi, esito)
    except (ErrorePromemoria, sg.ErroreGuasti, UnicodeDecodeError) as errore:
        print(f"ERRORE: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principale())
