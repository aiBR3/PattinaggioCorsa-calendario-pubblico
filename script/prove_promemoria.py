#!/usr/bin/env python3
"""
prove_promemoria.py — prove automatiche di promemoria.py su risposte di GitHub costruite.

Non usa la rete e non tocca GitHub: le funzioni dello script ricevono un'API finta che tiene in memoria etichette e issue. Protegge queste regole (script/LEGGIMI.md, "Promemoria mensile"):
  - il testo della issue è la sezione "A calendario" di appunti/compiti-del-proprietario.md, fino al titolo di sezione successivo, e il file vero del repository ha una sezione valida;
  - una sezione mancante, ripetuta, vuota o senza voci di elenco ferma lo script;
  - la issue di un mese si apre una volta sola, con l'etichetta `promemoria`, assegnata al proprietario; una issue esterna con lo stesso titolo non conta;
  - senza --scrivi nulla viene scritto;
  - un mese non valido ferma lo script prima di chiamare GitHub.

Uso:
    python3 script/prove_promemoria.py

Esce con 0 se tutte le prove passano, con 1 altrimenti.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

CARTELLA = Path(__file__).resolve().parent
PERCORSO_SCRIPT = CARTELLA / "promemoria.py"
if not PERCORSO_SCRIPT.is_file():
    sys.exit(f"Non trovo {PERCORSO_SCRIPT}: questo file va tenuto accanto a promemoria.py")
sys.path.insert(0, str(CARTELLA))
specifica = importlib.util.spec_from_file_location("promemoria", PERCORSO_SCRIPT)
pm = importlib.util.module_from_spec(specifica)
sys.modules["promemoria"] = pm
specifica.loader.exec_module(pm)

REPO = "aiBR3/PattinaggioCorsa-calendario-pubblico"
R = f"repos/{REPO}"
BOT = {"login": "github-actions[bot]", "type": "Bot"}
ESTERNO = {"login": "qualcuno", "type": "User"}
PRIMO_DICEMBRE = datetime(2026, 12, 1, 7, 23, tzinfo=timezone.utc)

FILE_DI_PROVA = """# Compiti del proprietario

Introduzione.

## Che cosa gli arriva da solo

- una cosa che non è a calendario

## A calendario

- **Ogni mese, la prima cosa**: fare questo.
- **Ogni mese, la seconda cosa**: scrivere a @qualcuno.

## Quando cambia qualcosa

- un'altra cosa
"""

fallite: list[str] = []
superate = 0


class ApiFinta:
    def __init__(self, etichette: list[str] | None = None, issue: list[dict] | None = None):
        self.etichette = [{"name": nome} for nome in (etichette or [])]
        self.issue = list(issue or [])
        self.chiamate: list[tuple[str, str, dict | None]] = []

    def chiama(self, metodo: str, percorso: str, dati: dict | None = None) -> object:
        self.chiamate.append((metodo, percorso, dati))
        if metodo == "GET" and percorso.startswith(f"{R}/labels"):
            return [dict(e) for e in self.etichette]
        if metodo == "GET" and percorso.startswith(f"{R}/issues?"):
            return [dict(i) for i in self.issue]
        if metodo == "POST" and percorso == f"{R}/labels":
            self.etichette.append({"name": dati["name"]})
            return {"name": dati["name"]}
        if metodo == "POST" and percorso == f"{R}/issues":
            nuova = {"number": 100 + len(self.issue), "title": dati["title"], "user": dict(BOT), "author_association": "NONE", "labels": [{"name": n} for n in dati["labels"]]}
            self.issue.append(nuova)
            return dict(nuova)
        raise AssertionError(f"chiamata inattesa: {metodo} {percorso}")

    def scritture(self) -> list[tuple[str, str, dict | None]]:
        return [c for c in self.chiamate if c[0] != "GET"]


def verifica(nome: str, condizione: bool, dettaglio: object = "") -> None:
    global superate
    if condizione:
        superate += 1
        print(f"ok       {nome}")
    else:
        fallite.append(nome)
        print(f"FALLITA  {nome} — {dettaglio}")


def errore_di(funzione, *argomenti) -> str:
    try:
        funzione(*argomenti)
    except pm.ErrorePromemoria as errore:
        return str(errore)
    return ""


def apri(api, testo=FILE_DI_PROVA, scrivi=True, anno=2026, mese=12):
    esito = pm.sg.Esito(stampa=False)
    return pm.apri_promemoria(api, REPO, testo, pm.FILE_PREDEFINITO, anno, mese, scrivi, esito), esito


def prove_sezione() -> None:
    sezione = pm.sezione_a_calendario(FILE_DI_PROVA)
    verifica("sezione: solo le righe fino al titolo successivo", sezione.splitlines()[0].startswith("- **Ogni mese, la prima") and "un'altra cosa" not in sezione and "non è a calendario" not in sezione, sezione)
    verifica("sezione: la chiocciola non diventa una menzione", "@" not in sezione and "＠qualcuno" in sezione, sezione)
    verifica("sezione mancante: errore", "una volta sola" in errore_di(pm.sezione_a_calendario, FILE_DI_PROVA.replace("## A calendario", "## Altro")))
    verifica("sezione ripetuta: errore", "una volta sola" in errore_di(pm.sezione_a_calendario, FILE_DI_PROVA + "\n## A calendario\n\n- di nuovo\n"))
    verifica("sezione vuota: errore", "vuota" in errore_di(pm.sezione_a_calendario, "## A calendario\n\n## Dopo\n"))
    verifica("sezione senza voci di elenco: errore", "nessuna voce" in errore_di(pm.sezione_a_calendario, "## A calendario\n\nsolo testo\n"))
    vero = (CARTELLA.parent / pm.FILE_PREDEFINITO).read_text(encoding="utf-8")
    sezione_vera = pm.sezione_a_calendario(vero)
    verifica("il file vero del repository ha una sezione \"A calendario\" valida", sum(1 for riga in sezione_vera.splitlines() if riga.startswith("- ")) >= 1, sezione_vera[:200])


def prove_mese() -> None:
    verifica("mese: titolo in italiano", pm.titolo_del_mese(*pm.valida_mese("2027-01")) == "Promemoria di gennaio 2027")
    for sbagliato in ("2027-1", "2027-13", "2027-00", "1999-05", "gennaio", ""):
        verifica(f"mese non valido {sbagliato!r}: errore", "--mese" in errore_di(pm.valida_mese, sbagliato))


def prove_apertura() -> None:
    api = ApiFinta()
    risultato, _ = apri(api)
    nuove = [c for c in api.scritture() if c[1] == f"{R}/issues"]
    verifica("primo promemoria del mese: apre una issue", risultato == "aperta" and len(nuove) == 1, api.scritture())
    dati = nuove[0][2] if nuove else {}
    verifica("issue: titolo, etichetta e assegnatario", dati.get("title") == "Promemoria di dicembre 2026" and dati.get("labels") == ["promemoria"] and dati.get("assignees") == ["aiBR3"], dati)
    verifica("issue: il testo contiene la sezione e il link al file", "- **Ogni mese, la prima cosa**" in dati.get("body", "") and f"https://github.com/{REPO}/blob/main/{pm.FILE_PREDEFINITO}" in dati.get("body", ""), dati.get("body"))
    verifica("etichetta mancante: la crea", [c for c in api.scritture() if c[1] == f"{R}/labels" and c[2]["name"] == "promemoria"], api.scritture())

    risultato, _ = apri(api)
    verifica("stesso mese, seconda volta: nessuna scrittura", risultato == "c'era già" and len(api.scritture()) == 2, api.scritture())

    api = ApiFinta(etichette=["promemoria"])
    apri(api)
    verifica("etichetta già presente: non la ricrea", not [c for c in api.scritture() if c[1] == f"{R}/labels"], api.scritture())

    chiusa = {"number": 7, "title": "Promemoria di dicembre 2026", "state": "closed", "user": dict(BOT), "author_association": "NONE"}
    api = ApiFinta(etichette=["promemoria"], issue=[chiusa])
    risultato, _ = apri(api)
    verifica("issue del mese già chiusa dal proprietario: non ne apre un'altra", risultato == "c'era già" and not api.scritture(), api.scritture())

    esterna = {"number": 8, "title": "Promemoria di dicembre 2026", "user": dict(ESTERNO), "author_association": "NONE"}
    api = ApiFinta(etichette=["promemoria"], issue=[esterna])
    risultato, _ = apri(api)
    verifica("issue esterna con lo stesso titolo: non conta, apre la propria", risultato == "aperta", api.scritture())

    pr = {"number": 9, "title": "Promemoria di dicembre 2026", "user": dict(BOT), "author_association": "NONE", "pull_request": {}}
    api = ApiFinta(etichette=["promemoria"], issue=[pr])
    risultato, _ = apri(api)
    verifica("una PR con lo stesso titolo: non conta", risultato == "aperta", api.scritture())

    altro_mese = {"number": 10, "title": "Promemoria di novembre 2026", "user": dict(BOT), "author_association": "NONE"}
    api = ApiFinta(etichette=["promemoria"], issue=[altro_mese])
    risultato, _ = apri(api)
    verifica("issue del mese prima: non la tocca e apre quella nuova", risultato == "aperta" and all("/issues/10" not in c[1] for c in api.chiamate), api.chiamate)

    api = ApiFinta()
    risultato, esito = apri(api, scrivi=False)
    verifica("senza --scrivi: nessuna scrittura", risultato == "a secco" and not api.scritture() and any("a secco: aprirei" in riga for riga in esito.righe), api.scritture())

    api = ApiFinta()
    verifica("sezione non valida: nessuna chiamata a GitHub", "vuota" in errore_di(apri, api, "## A calendario\n\n## Dopo\n") and not api.chiamate, api.chiamate)


def prove_riga_di_comando() -> None:
    api = ApiFinta()
    uscita = pm.principale(["--mese", "2027-13", "--scrivi"], api=api, adesso=PRIMO_DICEMBRE)
    verifica("riga di comando, mese sbagliato: esce con 1 senza chiamare GitHub", uscita == 1 and not api.chiamate, api.chiamate)
    api = ApiFinta()
    fuori = f"../{CARTELLA.parent.name}/{pm.FILE_PREDEFINITO}"  # esiste, ma ci si arriva uscendo dal repository
    uscita = pm.principale(["--file", fuori], api=api, adesso=PRIMO_DICEMBRE)
    verifica("riga di comando, percorso che esce dal repository: esce con 1 senza chiamare GitHub", uscita == 1 and not api.chiamate, api.chiamate)
    api = ApiFinta()
    uscita = pm.principale(["--file", str(CARTELLA.parent / pm.FILE_PREDEFINITO)], api=api, adesso=PRIMO_DICEMBRE)
    verifica("riga di comando, percorso assoluto: esce con 1 senza chiamare GitHub", uscita == 1 and not api.chiamate, api.chiamate)
    api = ApiFinta()
    uscita = pm.principale(["--scrivi"], api=api, adesso=PRIMO_DICEMBRE)
    nuove = [c for c in api.scritture() if c[1] == f"{R}/issues"]
    verifica("riga di comando, senza --mese: usa il mese di oggi e il file vero", uscita == 0 and nuove and nuove[0][2]["title"] == "Promemoria di dicembre 2026", api.scritture())


def principale() -> int:
    prove_sezione()
    prove_mese()
    prove_apertura()
    prove_riga_di_comando()
    print(f"\n{superate}/{superate + len(fallite)} prove superate")
    return 0 if not fallite else 1


if __name__ == "__main__":
    sys.exit(principale())
