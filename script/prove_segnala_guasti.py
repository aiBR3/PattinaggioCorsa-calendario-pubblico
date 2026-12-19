#!/usr/bin/env python3
"""
prove_segnala_guasti.py — prove automatiche di segnala_guasti.py su risposte di GitHub costruite.

Non usa la rete e non tocca GitHub: le funzioni dello script ricevono un'API finta che tiene in memoria etichette, issue, commenti, esecuzioni e PR, e la issue degli esiti con i suoi commenti; alcune prove eseguono lo script da riga di comando con un `gh` finto, per controllare anche come passa i dati a `gh api`. Protegge queste regole (script/LEGGIMI.md, "Avvisi dei guasti"):
  - una issue per tipo: il primo guasto la apre con le due etichette e la assegna al proprietario, i successivi la commentano nominandolo;
  - una issue esterna non viene mai toccata, nemmeno se ha le stesse etichette, e le sue chiavi non contano;
  - lo stesso guasto (stessa chiave) non si segnala due volte, anche se la issue è stata chiusa;
  - il testo che arriva da fuori non porta menzioni, marcatori HTML né righe in più;
  - senza --scrivi nulla viene scritto;
  - controlla vede il workflow non attivo, la raccolta saltata, la raccolta finita male e la PR di raccolta non lavorata dall'agente, e non dà falsi allarmi nei casi normali; l'agente lo riconosce dal nome (ACCOUNT_AGENTI o l'account di gh), non dall'associazione, e il commento di un'altra persona non vale come suo lavoro;
  - controlla vede l'esito mancante dell'ultimo giorno previsto di arricchimento, rilettura e scoperta, conta solo i commenti dell'agente e del proprietario nella sola issue degli esiti aperta dal proprietario, non controlla i giorni fino all'apertura della issue, segnala come guasto del controllo la issue mancante o doppia e non segnala due volte lo stesso martedì (esito mancante e PR non lavorata);
  - esito commenta la issue degli esiti con la riga ripulita e la data di oggi, in una forma che controlla riconosce, e senza la issue si ferma senza scrivere.

Uso:
    python3 script/prove_segnala_guasti.py

Esce con 0 se tutte le prove passano, con 1 altrimenti.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PERCORSO_SCRIPT = Path(__file__).resolve().parent / "segnala_guasti.py"
if not PERCORSO_SCRIPT.is_file():
    sys.exit(f"Non trovo {PERCORSO_SCRIPT}: questo file va tenuto accanto a segnala_guasti.py")
specifica = importlib.util.spec_from_file_location("segnala_guasti", PERCORSO_SCRIPT)
sg = importlib.util.module_from_spec(specifica)
sys.modules["segnala_guasti"] = sg  # le dataclass dello script cercano il loro modulo qui
specifica.loader.exec_module(sg)

REPO = "aiBR3/PattinaggioCorsa-calendario-pubblico"
R = f"repos/{REPO}"
BOT = {"login": "github-actions[bot]", "type": "Bot"}
ESTERNO = {"login": "qualcuno", "type": "User"}
GIOVEDI = datetime(2026, 12, 10, 6, 30, tzinfo=timezone.utc)
MARTEDI_MATTINA = datetime(2026, 12, 8, 5, 10, tzinfo=timezone.utc)


def etichette(*nomi: str) -> list[dict]:
    return [{"name": nome} for nome in nomi]


def issue(numero: int, tipo: str, autore: dict = BOT, associazione: str = "NONE", stato: str = "open", corpo: str = "") -> dict:
    return {"number": numero, "title": f"Guasto: {tipo}", "state": stato, "body": corpo, "user": dict(autore), "author_association": associazione, "labels": etichette("automatico", f"guasto: {tipo}")}


def esecuzione(numero: int, creata: str, stato: str = "completed", conclusione: str | None = "success") -> dict:
    return {"id": numero, "created_at": creata, "status": stato, "conclusion": conclusione, "html_url": f"https://github.com/{REPO}/actions/runs/{numero}"}


def pr_di_raccolta(numero: int, aperta: str, ramo: str | None = None) -> dict:
    return {"number": numero, "created_at": aperta, "head": {"ref": ramo or f"raccolta/{aperta[:10]}"}, "html_url": f"https://github.com/{REPO}/pull/{numero}"}


PROPRIETARIO = {"login": "aiBR3", "type": "User"}
AGENTE = {"login": "agente", "type": "User"}
PERSONA = {"login": "una-persona", "type": "User"}  # un altro collaboratore del repository
NUMERO_ISSUE_ESITI = 3


def issue_degli_esiti(aperta: str = "2026-11-01T10:00:00Z", numero: int = NUMERO_ISSUE_ESITI, autore: dict = PROPRIETARIO, associazione: str = "OWNER", titolo: str | None = None, bloccata: bool = True) -> dict:
    """La issue degli esiti come la restituisce GitHub: aperta dal proprietario, con il titolo dello script e bloccata."""
    return {"number": numero, "title": titolo or sg.TITOLO_ISSUE_ESITI, "state": "open", "locked": bloccata, "body": "", "user": dict(autore), "author_association": associazione, "labels": [], "created_at": aperta, "html_url": f"https://github.com/{REPO}/issues/{numero}"}


def esito_registrato(numero: int, tipo: str, giorno: str, com_e_finita: str = "completata", autore: dict = AGENTE, associazione: str = "COLLABORATOR", creato: str | None = None, testo: str | None = None) -> dict:
    """Un commento della issue degli esiti come lo restituisce GitHub, con la riga nella forma dello script."""
    corpo = testo if testo is not None else sg.MODELLO_RIGA_ESITO.format(tipo=tipo, data=giorno, esito=com_e_finita, riga="3 voci: PR #200")
    return {"id": numero, "body": corpo, "user": dict(autore), "author_association": associazione, "created_at": creato or f"{giorno}T05:20:00Z"}


# La issue degli esiti aperta dopo le date delle prove di controlla più vecchie: lì non si controlla nessun esito.
ESITI_NON_ANCORA = issue_degli_esiti("2026-12-31T10:00:00Z")
ESITI_ATTIVI = issue_degli_esiti()


class ApiFinta:
    """Risponde come l'API REST di GitHub per le sole chiamate che lo script fa; ogni altra chiamata è un errore della prova."""

    def __init__(self, etichette_iniziali=None, issue_iniziali=None, commenti=None, workflow=None, esecuzioni=None, pr=None, issue_esiti=None, esiti=None):
        """issue_esiti: le issue aperte dal proprietario (di solito solo quella degli esiti); esiti: i commenti della issue degli esiti."""
        self.etichette = list(etichette_iniziali if etichette_iniziali is not None else etichette("bug", "question"))
        self.issue = list(issue_iniziali or [])
        self.commenti = {numero: list(lista) for numero, lista in (commenti or {}).items()}
        self.workflow = workflow if workflow is not None else {"state": "active"}
        self.esecuzioni = list(esecuzioni or [])
        self.pr = list(pr or [])
        self.issue_esiti = [dict(elemento) for elemento in (issue_esiti if issue_esiti is not None else [ESITI_NON_ANCORA])]
        if esiti:
            self.commenti.setdefault(NUMERO_ISSUE_ESITI, []).extend(esiti)
        self.chiamate: list[tuple[str, str, dict | None]] = []
        self.prossimo = 500
        self.autore_dei_commenti = (dict(BOT), "NONE")  # chi risulta autore dei commenti scritti: il bot nei workflow, l'account degli agenti nelle sessioni
        self.utente: dict | None = None  # la risposta di GET user (None: gh non lo dice, come nei workflow)

    def scritture(self) -> list[tuple[str, str, dict | None]]:
        return [chiamata for chiamata in self.chiamate if chiamata[0] != "GET"]

    def chiama(self, metodo, percorso, dati=None):
        self.chiamate.append((metodo, percorso, dati))
        parti = urlsplit(percorso)
        via, domanda = parti.path, parse_qs(parti.query)
        if via == f"{R}/labels":
            if metodo == "GET":
                return [dict(etichetta) for etichetta in self.etichette]
            self.etichette.append({"name": dati["name"]})
            return {"name": dati["name"], "color": dati["color"]}
        if via == f"{R}/issues":
            if metodo == "GET":
                stato = domanda["state"][0]
                if "creator" in domanda:
                    autore = domanda["creator"][0]
                    return [dict(elemento) for elemento in self.issue + self.issue_esiti if elemento["state"] == stato and elemento["user"]["login"] == autore]
                volute = set(domanda["labels"][0].split(","))
                return [dict(elemento) for elemento in self.issue if (stato == "all" or elemento["state"] == stato) and volute <= {etichetta["name"] for etichetta in elemento["labels"]}]
            self.prossimo += 1
            nuova = {"number": self.prossimo, "title": dati["title"], "state": "open", "body": dati["body"], "user": dict(BOT), "author_association": "NONE", "labels": etichette(*dati["labels"]), "assignees": [{"login": nome} for nome in dati["assignees"]]}
            self.issue.append(nuova)
            return dict(nuova)
        trovato = re.fullmatch(rf"{re.escape(R)}/issues/(\d+)/comments", via)
        if trovato:
            numero = int(trovato[1])
            if metodo == "GET":
                return [dict(commento) for commento in self.commenti.get(numero, [])]
            self.prossimo += 1
            commento = {"id": self.prossimo, "body": dati["body"], "user": dict(self.autore_dei_commenti[0]), "author_association": self.autore_dei_commenti[1], "created_at": "2026-12-10T06:30:00Z"}
            self.commenti.setdefault(numero, []).append(commento)
            return dict(commento)
        if metodo == "GET" and via == f"{R}/actions/workflows/raccolta.yml":
            return dict(self.workflow)
        if metodo == "GET" and via == f"{R}/actions/workflows/raccolta.yml/runs":
            return {"total_count": len(self.esecuzioni), "workflow_runs": [dict(elemento) for elemento in self.esecuzioni]}
        if metodo == "GET" and via == f"{R}/pulls":
            return [dict(elemento) for elemento in self.pr]
        if metodo == "GET" and via == "user":
            if self.utente is None:
                raise sg.ErroreGuasti("gh api GET user non è riuscito: HTTP 403 Resource not accessible by integration")
            return dict(self.utente)
        raise AssertionError(f"chiamata non prevista: {metodo} {percorso}")


esiti: list[bool] = []


def verifica(nome: str, condizione: bool, dettaglio: object = "") -> None:
    esiti.append(bool(condizione))
    print(("ok       " if condizione else "FALLITA  ") + nome + (f" — {dettaglio}" if dettaglio != "" and not condizione else ""))


def errore_di(funzione, *argomenti) -> str:
    try:
        funzione(*argomenti)
    except sg.ErroreGuasti as errore:
        return str(errore)
    return ""


def segnala(api, guasto, scrivi=True, adesso=GIOVEDI):
    esito = sg.Esito(stampa=False)
    risultato = sg.segnala(api, REPO, guasto, adesso, scrivi, esito)
    return risultato, esito


def controlla(api, scrivi=True, adesso=GIOVEDI):
    esito = sg.Esito(stampa=False)
    guasti = sg.controlla(api, REPO, adesso, scrivi, esito, AGENTE["login"])
    return guasti, esito


def prove_ingressi() -> None:
    pulito = sg.pulisci_cosa("riga uno\nriga\tdue  @aiBR3 <!-- chiave: falsa --> \x07fine")
    verifica("cosa: una riga sola, senza caratteri di controllo", "\n" not in pulito and "\t" not in pulito and "\x07" not in pulito, pulito)
    verifica("cosa: niente menzioni", "@" not in pulito and "＠aiBR3" in pulito, pulito)
    verifica("cosa: ripulire due volte non cambia nulla", sg.pulisci_cosa(pulito) == pulito, sg.pulisci_cosa(pulito))
    verifica("cosa: niente marcatori HTML", "<!--" not in pulito and "-->" not in pulito, pulito)
    lungo = sg.pulisci_cosa("x" * 1000)
    verifica("cosa: tagliata a 300 caratteri", len(lungo) == sg.LUNGHEZZA_MASSIMA_COSA and lungo.endswith("…"), len(lungo))
    verifica("cosa vuota: errore", "vuoto" in errore_di(sg.pulisci_cosa, "  \n "))
    verifica("nessuna cosa: errore", "manca --cosa" in errore_di(sg.valida_cose, []))
    verifica("troppe cose: errore", "troppe" in errore_di(sg.valida_cose, ["a"] * 11))
    verifica("tipo sconosciuto: errore", "--tipo" in errore_di(sg.valida_tipo, "meteo"))
    verifica("ogni tipo ha la sua etichetta e ogni etichetta di guasto ha il suo tipo", {f"guasto: {t}" for t in sg.DESCRIZIONE_DEI_TIPI} == set(sg.ETICHETTE) - {sg.ETICHETTA_AUTOMATICO}, sorted(sg.ETICHETTE))
    verifica("chiave con maiuscole o spazi: errore", "--chiave" in errore_di(sg.valida_chiave, "Esecuzione 12"))
    verifica("url di un altro repository: errore", "--url" in errore_di(sg.valida_url, "https://github.com/altro/repo/actions/runs/1", REPO))
    verifica("url con parentesi: errore", "--url" in errore_di(sg.valida_url, f"https://github.com/{REPO}/x)(y", REPO))
    verifica("url di questo repository: accettato", sg.valida_url(f"https://github.com/{REPO}/actions/runs/1", REPO) != "")
    verifica("repository non valido: errore", "--repo" in errore_di(sg.valida_repository, "solo-nome"))


def prove_account_degli_agenti() -> None:
    salvato = os.environ.pop("ACCOUNT_AGENTI", None)
    try:
        api = ApiFinta()
        api.utente = {"login": "agente"}
        verifica("account degli agenti senza ACCOUNT_AGENTI: è l'account con cui gira gh", sg.account_degli_agenti(api, "aiBR3") == "agente" and [c[1] for c in api.chiamate] == ["user"])
        api = ApiFinta()
        verifica("account degli agenti senza ACCOUNT_AGENTI e senza risposta di GET user (un workflow): errore che dice di passare la variabile", "ACCOUNT_AGENTI" in errore_di(sg.account_degli_agenti, api, "aiBR3"))
        api = ApiFinta()
        api.utente = {"login": "aiBR3"}
        errore = errore_di(sg.account_degli_agenti, api, "aiBR3")
        verifica("account degli agenti: se gh gira con l'account del proprietario, errore", "proprietario" in errore and "ACCOUNT_AGENTI" in errore)
        os.environ["ACCOUNT_AGENTI"] = " agente "
        api = ApiFinta()
        verifica("account degli agenti con ACCOUNT_AGENTI: la usa, senza chiedere a gh", sg.account_degli_agenti(api, "aiBR3") == "agente" and not api.chiamate)
        for valore, nome in (("nome con spazi", "un nome non valido"), ("AIBR3", "il nome del proprietario"), ("github-actions[bot]", "il nome del bot")):
            os.environ["ACCOUNT_AGENTI"] = valore
            errore = errore_di(sg.account_degli_agenti, ApiFinta(), "aiBR3")
            verifica(f"account degli agenti con {nome}: errore che non ripete il nome", errore != "" and valore not in errore)
    finally:
        os.environ.pop("ACCOUNT_AGENTI", None)
        if salvato is not None:
            os.environ["ACCOUNT_AGENTI"] = salvato
    verifica("e_l_agente: non distingue maiuscole e minuscole, e un nome vuoto non è l'agente", sg.e_l_agente("AGENTE", "agente") and not sg.e_l_agente("", "agente") and not sg.e_l_agente(None, "agente"))


def prove_segnala() -> None:
    guasto = sg.Guasto("raccolta", ["job di raccolta: esito failure"], f"https://github.com/{REPO}/actions/runs/77", "esecuzione-77")

    api = ApiFinta()
    risultato, _ = segnala(api, guasto)
    nuove = [dati for metodo, percorso, dati in api.scritture() if percorso == f"{R}/issues"]
    create = {dati["name"] for metodo, percorso, dati in api.scritture() if percorso == f"{R}/labels"}
    verifica("primo guasto: apre una issue", risultato == "aperta" and len(nuove) == 1, api.scritture())
    verifica("primo guasto: crea le etichette che mancano", create == set(sg.ETICHETTE), create)
    if nuove:
        verifica("issue nuova: titolo per tipo", nuove[0]["title"] == "Guasto: raccolta", nuove[0]["title"])
        verifica("issue nuova: le due etichette", nuove[0]["labels"] == ["automatico", "guasto: raccolta"], nuove[0]["labels"])
        verifica("issue nuova: assegnata al proprietario", nuove[0]["assignees"] == ["aiBR3"], nuove[0]["assignees"])
        verifica("issue nuova: testo, link e chiave", "esito failure" in nuove[0]["body"] and "/actions/runs/77" in nuove[0]["body"] and "<!-- chiave: esecuzione-77 -->" in nuove[0]["body"], nuove[0]["body"])

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE))
    segnala(api, guasto)
    verifica("etichette già presenti: non le ricrea", not [chiamata for chiamata in api.scritture() if chiamata[1] == f"{R}/labels"], api.scritture())

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(10, "raccolta")])
    risultato, _ = segnala(api, guasto)
    commenti = [dati for metodo, percorso, dati in api.scritture() if percorso == f"{R}/issues/10/comments"]
    verifica("issue dello stesso tipo aperta: la commenta e non ne apre un'altra", risultato == "commentata" and len(commenti) == 1 and not [c for c in api.scritture() if c[1] == f"{R}/issues"], api.scritture())
    if commenti:
        verifica("commento: nomina il proprietario e porta la chiave", commenti[0]["body"].startswith("@aiBR3 ") and "<!-- chiave: esecuzione-77 -->" in commenti[0]["body"], commenti[0]["body"])

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(11, "arricchimento")])
    segnala(api, guasto)
    verifica("issue aperta di un altro tipo: ne apre una nuova del tipo giusto", [c[2]["title"] for c in api.scritture() if c[1] == f"{R}/issues"] == ["Guasto: raccolta"] and not [c for c in api.scritture() if "/comments" in c[1]], api.scritture())

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(12, "raccolta", ESTERNO, "NONE")])
    segnala(api, guasto)
    verifica("issue esterna con le stesse etichette: non viene toccata", not [c for c in api.scritture() if "/issues/12" in c[1]] and len([c for c in api.scritture() if c[1] == f"{R}/issues"]) == 1, api.scritture())

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(13, "raccolta", ESTERNO, "COLLABORATOR")])
    segnala(api, guasto)
    verifica("issue aperta da un collaboratore: è degli avvisi e la commenta", [c[1] for c in api.scritture()] == [f"{R}/issues/13/comments"], api.scritture())

    pr_come_issue = issue(14, "raccolta")
    pr_come_issue["pull_request"] = {"url": "x"}
    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[pr_come_issue])
    segnala(api, guasto)
    verifica("una PR nell'elenco delle issue: ignorata", not [c for c in api.scritture() if "/issues/14" in c[1]], api.scritture())

    chiusa = issue(15, "raccolta", stato="closed")
    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[chiusa], commenti={15: [{"id": 1, "body": "@aiBR3 …\n<!-- chiave: esecuzione-77 -->", "user": dict(BOT), "author_association": "NONE"}]})
    risultato, _ = segnala(api, guasto)
    verifica("stessa chiave in una issue chiusa: già segnalato, nessuna scrittura", risultato == "già segnalato" and not api.scritture(), api.scritture())

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(16, "raccolta", stato="closed", corpo="<!-- chiave: esecuzione-77 -->")])
    risultato, _ = segnala(api, guasto)
    verifica("stessa chiave nel testo della issue: già segnalato", risultato == "già segnalato" and not api.scritture(), api.scritture())

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(17, "raccolta", ESTERNO, "NONE", stato="closed", corpo="<!-- chiave: esecuzione-77 -->")])
    risultato, _ = segnala(api, guasto)
    verifica("stessa chiave in una issue esterna: non conta, segnala", risultato == "aperta", risultato)

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(18, "raccolta", stato="closed")], commenti={18: [{"id": 2, "body": "<!-- chiave: esecuzione-77 -->", "user": dict(ESTERNO), "author_association": "NONE"}]})
    risultato, _ = segnala(api, guasto)
    verifica("stessa chiave in un commento esterno: non conta, segnala", risultato == "aperta", risultato)

    api = ApiFinta()
    risultato, esito = segnala(api, guasto, scrivi=False)
    verifica("senza --scrivi: nessuna scrittura", risultato == "a secco" and not api.scritture(), api.scritture())
    verifica("senza --scrivi: dice che cosa farebbe", any("a secco: aprirei la issue" in riga for riga in esito.righe), esito.righe)

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(19, "raccolta")])
    risultato, esito = segnala(api, guasto, scrivi=False)
    verifica("senza --scrivi, con la issue già aperta: non la commenta", risultato == "a secco" and not api.scritture() and any("a secco: commenterei la issue #19" in riga for riga in esito.righe), api.scritture())

    api = ApiFinta()
    risultato, _ = segnala(api, sg.Guasto("rilettura", ["passo 3: il push è stato rifiutato"]))
    verifica("guasto della scoperta: tipo ammesso", sg.valida_tipo("scoperta") == "scoperta")
    verifica("guasti della pubblicazione, del controllo giornaliero, del promemoria e della valutazione della fusione: tipi ammessi", sg.valida_tipo("pubblicazione") == "pubblicazione" and sg.valida_tipo("controllo") == "controllo" and sg.valida_tipo("promemoria") == "promemoria" and sg.valida_tipo("fusione") == "fusione")
    verifica("guasto senza chiave né link: apre la issue senza cercare chiavi", risultato == "aperta" and not [c for c in api.chiamate if "state=all" in c[1]], api.chiamate)

    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[issue(14, "raccolta")])
    risultato, _ = segnala(api, sg.Guasto("societa", ["aggiornamento del registro delle società: esito failure"], f"https://github.com/{REPO}/actions/runs/78", "esecuzione-78"))
    nuove = [dati for metodo, percorso, dati in api.scritture() if percorso == f"{R}/issues"]
    verifica("guasto del registro delle società: issue sua, con la sua etichetta, accanto a quella della raccolta", risultato == "aperta" and [(d["title"], d["labels"]) for d in nuove] == [("Guasto: societa", ["automatico", "guasto: societa"])] and "societa.yml" in nuove[0]["body"], api.scritture())

    class ApiCheRispondeMale(ApiFinta):
        def chiama(self, metodo, percorso, dati=None):
            risposta = super().chiama(metodo, percorso, dati)
            if metodo == "POST" and percorso == f"{R}/issues":
                risposta["labels"], risposta["assignees"] = [], []
            if metodo == "GET" and percorso.startswith(f"{R}/issues?state=open"):
                return {"messaggio": "forma sbagliata"}
            return risposta

    api = ApiCheRispondeMale()
    verifica("risposta di GitHub nella forma sbagliata: errore", "forma" in errore_di(sg.segnala, api, REPO, sg.Guasto("rilettura", ["x"]), GIOVEDI, True, sg.Esito(stampa=False)))


def prove_controlla() -> None:
    normale = dict(esecuzioni=[esecuzione(900, "2026-12-06T17:00:00Z"), esecuzione(800, "2026-11-29T16:00:00Z", conclusione="failure")], pr=[pr_di_raccolta(41, "2026-12-06T17:10:00Z")])
    commento_agente = {"id": 3, "body": "## Arricchimento del 2026-12-08", "user": {"login": "agente", "type": "User"}, "author_association": "COLLABORATOR", "created_at": "2026-12-08T05:12:00Z"}

    api = ApiFinta(commenti={41: [commento_agente]}, **normale)
    guasti, _ = controlla(api)
    verifica("tutto in ordine: nessun guasto e nessuna scrittura", guasti == [] and not api.scritture(), [g.cose for g in guasti])

    api = ApiFinta(workflow={"state": "disabled_inactivity"}, **normale)
    guasti, _ = controlla(api)
    verifica("workflow non attivo: un guasto della raccolta", [g.tipo for g in guasti] == ["raccolta", "arricchimento"] and "disabled_inactivity" in guasti[0].cose[0], [(g.tipo, g.cose) for g in guasti])
    verifica("workflow non attivo: non controlla anche le esecuzioni", not [c for c in api.chiamate if c[1].endswith("/runs?event=schedule&per_page=10")], api.chiamate)

    api = ApiFinta(commenti={41: [commento_agente]}, esecuzioni=[esecuzione(700, "2026-11-29T16:00:00Z")], pr=normale["pr"])
    guasti, _ = controlla(api)
    verifica("nessuna raccolta negli ultimi 8 giorni: guasto con chiave della settimana", len(guasti) == 1 and guasti[0].chiave == "raccolta-assente-2026w50" and "2026-11-29" in guasti[0].cose[0], [(g.chiave, g.cose) for g in guasti])
    nuove = [c[2] for c in api.scritture() if c[1] == f"{R}/issues"]
    verifica("guasto trovato da controlla: apre la issue", len(nuove) == 1 and nuove[0]["title"] == "Guasto: raccolta", api.scritture())

    api = ApiFinta(esecuzioni=[], pr=[])
    guasti, _ = controlla(api)
    verifica("nessuna raccolta a orario mai: guasto", len(guasti) == 1 and "nessuna" in guasti[0].cose[0], [g.cose for g in guasti])

    api = ApiFinta(commenti={41: [commento_agente]}, esecuzioni=[esecuzione(901, "2026-12-06T17:00:00Z", conclusione="failure")], pr=normale["pr"])
    guasti, _ = controlla(api)
    verifica("ultima raccolta finita male: guasto con la chiave dell'esecuzione", len(guasti) == 1 and guasti[0].chiave == "esecuzione-901" and guasti[0].url.endswith("/actions/runs/901"), [(g.chiave, g.url) for g in guasti])

    gia = issue(20, "raccolta", corpo="<!-- chiave: esecuzione-901 -->")
    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[gia], commenti={41: [commento_agente]}, esecuzioni=[esecuzione(901, "2026-12-06T17:00:00Z", conclusione="failure")], pr=normale["pr"])
    guasti, _ = controlla(api)
    verifica("raccolta finita male già segnalata dal job avvisi: nessuna scrittura", len(guasti) == 1 and not api.scritture(), api.scritture())

    api = ApiFinta(commenti={41: [commento_agente]}, esecuzioni=[esecuzione(902, "2026-12-06T17:00:00Z", stato="in_progress", conclusione=None)], pr=normale["pr"])
    guasti, _ = controlla(api)
    verifica("raccolta ancora in corso: nessun guasto", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(**normale)
    guasti, _ = controlla(api)
    verifica("PR di raccolta senza commenti dell'agente dopo martedì: guasto dell'arricchimento", [(g.tipo, g.chiave) for g in guasti] == [("arricchimento", "arricchimento-pr41-2026-12-08")], [(g.tipo, g.chiave) for g in guasti])

    del_proprietario = dict(commento_agente, user=dict(PROPRIETARIO), author_association="OWNER")
    api = ApiFinta(commenti={41: [del_proprietario]}, **normale)
    guasti, _ = controlla(api)
    verifica("solo un commento del proprietario: non conta come lavoro dell'agente", [g.tipo for g in guasti] == ["arricchimento"], [g.tipo for g in guasti])

    di_una_persona = dict(commento_agente, user=dict(PERSONA))
    api = ApiFinta(commenti={41: [di_una_persona]}, **normale)
    guasti, _ = controlla(api)
    verifica("solo un commento di un'altra persona che ha accesso al repository: non conta come lavoro dell'agente", [g.tipo for g in guasti] == ["arricchimento"], [g.tipo for g in guasti])

    con_altre_maiuscole = dict(commento_agente, user={"login": "AGENTE", "type": "User"})
    api = ApiFinta(commenti={41: [con_altre_maiuscole]}, **normale)
    guasti, _ = controlla(api)
    verifica("commento dell'agente con il nome scritto con altre maiuscole: conta", guasti == [], [g.tipo for g in guasti])

    vecchio = dict(commento_agente, created_at="2026-12-01T05:12:00Z")
    api = ApiFinta(commenti={41: [vecchio]}, **normale)
    guasti, _ = controlla(api)
    verifica("commento dell'agente di un martedì precedente: non conta", [g.tipo for g in guasti] == ["arricchimento"], [g.tipo for g in guasti])

    api = ApiFinta(esecuzioni=normale["esecuzioni"], pr=[pr_di_raccolta(41, "2026-12-08T04:00:00Z")])
    guasti, _ = controlla(api)
    verifica("PR aperta martedì dopo le 03:00 UTC: non si controlla", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(esecuzioni=normale["esecuzioni"], pr=[pr_di_raccolta(42, "2026-12-01T10:00:00Z", ramo="avvisi/prova"), pr_di_raccolta(43, "2026-12-01T10:00:00Z", ramo="arricchimento/2026-12-01")])
    guasti, _ = controlla(api)
    verifica("PR che non vengono da un ramo raccolta/: ignorate", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(**normale)
    guasti, _ = controlla(api, adesso=MARTEDI_MATTINA)
    verifica("martedì mattina, prima dell'arricchimento: la PR di domenica non dà allarme", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(esecuzioni=normale["esecuzioni"], pr=[pr_di_raccolta(44, "2026-11-29T17:00:00Z")])
    guasti, _ = controlla(api, adesso=MARTEDI_MATTINA)
    verifica("martedì mattina: una PR rimasta da una settimana senza lavoro del martedì prima dà allarme", [(g.tipo, g.chiave) for g in guasti] == [("arricchimento", "arricchimento-pr44-2026-12-01")], [(g.tipo, g.chiave) for g in guasti])

    api = ApiFinta(workflow={"state": "disabled_manually"}, esecuzioni=[], pr=[pr_di_raccolta(41, "2026-12-06T17:10:00Z")])
    guasti, _ = controlla(api, scrivi=False)
    verifica("controlla senza --scrivi: trova i guasti ma non scrive", len(guasti) == 2 and not api.scritture(), api.scritture())

    verifica("ultimo martedì verificabile: giovedì → martedì della stessa settimana", sg.ultimo_martedi_verificabile(GIOVEDI).isoformat() == "2026-12-08")
    verifica("ultimo martedì verificabile: martedì mattina → martedì prima", sg.ultimo_martedi_verificabile(MARTEDI_MATTINA).isoformat() == "2026-12-01")
    verifica("ultimo martedì verificabile: martedì alle 12:00 UTC → lo stesso giorno", sg.ultimo_martedi_verificabile(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)).isoformat() == "2026-12-08")


SERA = datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)  # giovedì 10: rilettura e scoperta dello stesso giorno già finite


def attivita(api, adesso=SERA):
    esito = sg.Esito(stampa=False)
    guasti = sg.guasti_delle_attivita(api, REPO, adesso, esito, AGENTE["login"])
    return guasti, esito


def prove_esiti() -> None:
    utc = timezone.utc
    verifica("ultimo giorno della scoperta: sabato 12 → il 10", sg.ultimo_giorno_verificabile(datetime(2026, 12, 12, 10, 0, tzinfo=utc), "scoperta").isoformat() == "2026-12-10")
    verifica("ultimo giorno della scoperta: il 10 prima delle 12:00 UTC → il 25 del mese prima", sg.ultimo_giorno_verificabile(datetime(2026, 12, 10, 11, 59, tzinfo=utc), "scoperta").isoformat() == "2026-11-25")
    verifica("ultimo giorno della scoperta: il 25 alle 12:00 UTC → lo stesso giorno", sg.ultimo_giorno_verificabile(datetime(2026, 12, 25, 12, 0, tzinfo=utc), "scoperta").isoformat() == "2026-12-25")
    verifica("ultimo giorno della rilettura: mercoledì → il giovedì prima", sg.ultimo_giorno_verificabile(datetime(2026, 12, 16, 20, 0, tzinfo=utc), "rilettura").isoformat() == "2026-12-10")
    verifica("ultimo giorno della rilettura: giovedì alle 12:00 UTC → lo stesso giorno", sg.ultimo_giorno_verificabile(datetime(2026, 12, 17, 12, 0, tzinfo=utc), "rilettura").isoformat() == "2026-12-17")
    verifica("attività senza giorni previsti: errore", "giorni previsti" in errore_di(sg.giorno_previsto, "raccolta", SERA.date()))

    pagina_esiti = f"https://github.com/{REPO}/issues/{NUMERO_ISSUE_ESITI}"
    completi = [esito_registrato(1, "arricchimento", "2026-12-08"), esito_registrato(2, "rilettura", "2026-12-10", "nessun giro"), esito_registrato(3, "scoperta", "2026-12-10")]
    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=completi)
    guasti, esito = attivita(api)
    verifica("esiti: tutti presenti, nessun guasto e nessuna scrittura", guasti == [] and not api.scritture() and len([riga for riga in esito.righe if riga.startswith("ok — esito")]) == 3, esito.righe)
    cercate = [percorso for metodo, percorso, dati in api.chiamate if percorso.startswith(f"{R}/issues?")]
    letture = [percorso for metodo, percorso, dati in api.chiamate if percorso.startswith(f"{R}/issues/{NUMERO_ISSUE_ESITI}/comments")]
    verifica("esiti: cerca la issue tra le aperte del proprietario e ne legge i commenti una volta sola, dal giorno più vecchio da controllare", len(cercate) == 1 and "state=open" in cercate[0] and "creator=aiBR3" in cercate[0] and len(letture) == 1 and "since=2026-12-08T00:00:00Z" in letture[0], (cercate, letture))
    verifica("issue degli esiti bloccata: nessun avviso", not [riga for riga in esito.righe if riga.startswith("ATTENZIONE")], esito.righe)

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], completi[2]])
    guasti, _ = attivita(api)
    verifica("esito della rilettura mancante: guasto della rilettura, con la chiave del giorno e il link alla issue degli esiti", [(g.tipo, g.chiave) for g in guasti] == [("rilettura", "esito-rilettura-2026-12-10")] and guasti[0].url == pagina_esiti and "non è partita" in guasti[0].cose[0], [(g.tipo, g.chiave, g.url, g.cose) for g in guasti])
    verifica("esito mancante: il testo dell'avviso sta nei limiti di --cosa e segnala accetta il link", all(len(sg.pulisci_cosa(cosa)) == len(cosa) for guasto in guasti for cosa in guasto.cose) and all(sg.valida_url(guasto.url, REPO) == guasto.url for guasto in guasti), [(g.url, g.cose) for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[esito_registrato(4, "arricchimento", "2026-12-08"), esito_registrato(5, "rilettura", "2026-12-03", "nessun giro"), esito_registrato(6, "scoperta", "2026-11-25")])
    guasti, _ = attivita(api, adesso=GIOVEDI)
    verifica("giovedì prima delle 12:00 UTC: si controllano la rilettura del giovedì prima e la scoperta del 25", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], esito_registrato(7, "rilettura", "2026-12-10", "bloccata"), completi[2]])
    guasti, esito = attivita(api)
    verifica("esito «bloccata»: nessun guasto nuovo, l'ha già segnalato l'agente", guasti == [] and any("bloccata (il guasto l'ha già segnalato l'agente)" in riga for riga in esito.righe), esito.righe)

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], esito_registrato(8, "rilettura", "2026-12-10", "bloccata", creato="2026-12-10T05:20:00Z"), esito_registrato(9, "rilettura", "2026-12-10", creato="2026-12-10T05:40:00Z"), completi[2]])
    guasti, esito = attivita(api)
    verifica("due esiti per lo stesso giorno: conta il più recente", guasti == [] and "ok — esito della rilettura del 2026-12-10: completata" in esito.righe, esito.righe)

    altri = [
        esito_registrato(10, "rilettura", "2026-12-10", autore=ESTERNO, associazione="NONE"),
        esito_registrato(11, "rilettura", "2026-12-10", autore=PERSONA, associazione="CONTRIBUTOR"),
        esito_registrato(12, "rilettura", "2026-12-03"),
        esito_registrato(13, "arricchimento", "2026-12-10"),
        esito_registrato(14, "rilettura", "2026-12-10", testo="rilettura del 2026-12-10: completata"),
        esito_registrato(15, "rilettura", "2026-12-10", testo="Ecco l'esito: rilettura del 2026-12-10 — completata: x"),
        esito_registrato(16, "rilettura", "2026-12-10", creato="2026-12-09T23:00:00Z"),
        dict(esito_registrato(17, "rilettura", "2026-12-10"), body=None),
    ]
    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], completi[2], *altri])
    guasti, _ = attivita(api)
    verifica("esiti di chi viene da fuori, di un altro giorno o di un'altra attività, scritti prima del giorno, senza testo o in un'altra forma: non contano", [g.tipo for g in guasti] == ["rilettura"], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[esito_registrato(18, "arricchimento", "2026-12-08", autore=PROPRIETARIO, associazione="OWNER"), completi[1], completi[2]])
    guasti, _ = attivita(api)
    verifica("esito scritto a mano dal proprietario: conta", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], esito_registrato(19, "rilettura", "2026-12-10", autore=BOT, associazione="NONE"), esito_registrato(20, "rilettura", "2026-12-10", autore=PERSONA, associazione="COLLABORATOR"), completi[2]])
    guasti, _ = attivita(api)
    verifica("esiti scritti dal bot di Actions o da un'altra persona che ha accesso al repository: non contano", [g.tipo for g in guasti] == ["rilettura"], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[issue_degli_esiti("2026-12-10T09:00:00Z")])
    guasti, _ = attivita(api)
    verifica("issue degli esiti aperta il giorno stesso: nessun giorno da controllare e nessuna lettura dei commenti", guasti == [] and not [c for c in api.chiamate if "/comments" in c[1]], api.chiamate)

    api = ApiFinta(issue_esiti=[issue_degli_esiti("2026-12-09T09:00:00Z")])
    guasti, _ = attivita(api)
    letture = [percorso for metodo, percorso, dati in api.chiamate if "/comments" in percorso]
    verifica("issue degli esiti aperta mercoledì: non si controlla il martedì prima, sì il giovedì", sorted(g.tipo for g in guasti) == ["rilettura", "scoperta"] and len(letture) == 1 and "since=2026-12-10T00:00:00Z" in letture[0], ([g.tipo for g in guasti], letture))

    api = ApiFinta(issue_esiti=[])
    guasti, _ = attivita(api)
    verifica("issue degli esiti mancante: un guasto del controllo, con il link alle issue e la chiave della settimana, senza leggere commenti", [(g.tipo, g.chiave) for g in guasti] == [("controllo", f"issue-esiti-{sg.settimana(SERA)}")] and guasti[0].url == f"https://github.com/{REPO}/issues" and "manca la issue aperta" in guasti[0].cose[0] and not [c for c in api.chiamate if "/comments" in c[1]], [(g.tipo, g.chiave, g.url, g.cose) for g in guasti])
    verifica("issue degli esiti mancante: chiave, link e testo accettati da segnala", all(sg.valida_chiave(g.chiave) == g.chiave and sg.valida_url(g.url, REPO) == g.url and len(sg.pulisci_cosa(g.cose[0])) == len(g.cose[0]) for g in guasti), [(g.chiave, g.url, len(g.cose[0])) for g in guasti])

    api = ApiFinta(issue_esiti=[issue_degli_esiti(titolo="Esiti"), dict(issue_degli_esiti(numero=4), pull_request={"url": "x"}), issue_degli_esiti(numero=5, associazione="COLLABORATOR")])
    guasti, _ = attivita(api)
    verifica("issue con un altro titolo, PR con lo stesso titolo o issue senza l'associazione del proprietario: non sono la issue degli esiti", [g.tipo for g in guasti] == ["controllo"] and "manca la issue aperta" in guasti[0].cose[0], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI, issue_degli_esiti(numero=4)])
    guasti, _ = attivita(api)
    verifica("due issue degli esiti aperte: un guasto del controllo che le nomina", [g.tipo for g in guasti] == ["controllo"] and "(#3, #4)" in guasti[0].cose[0], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[issue_degli_esiti(bloccata=False)], esiti=completi)
    guasti, esito = attivita(api)
    verifica("issue degli esiti non bloccata: un avviso, ma il controllo va avanti", guasti == [] and any(riga.startswith("ATTENZIONE: la issue #3 degli esiti non è bloccata") for riga in esito.righe), esito.righe)

    senza_data = issue_degli_esiti()
    del senza_data["created_at"]
    api = ApiFinta(issue_esiti=[senza_data])
    verifica("issue degli esiti senza data di apertura: errore", "data mancante" in errore_di(sg.guasti_delle_attivita, api, REPO, SERA, sg.Esito(stampa=False), AGENTE["login"]))

    class ApiConCommentiStrani(ApiFinta):
        def chiama(self, metodo, percorso, dati=None):
            risposta = super().chiama(metodo, percorso, dati)
            return {"commenti": "nessuno"} if "/comments" in percorso else risposta

    api = ApiConCommentiStrani(issue_esiti=[ESITI_ATTIVI])
    verifica("elenco dei commenti nella forma sbagliata: errore", "forma" in errore_di(sg.guasti_delle_attivita, api, REPO, SERA, sg.Esito(stampa=False), AGENTE["login"]))

    raccolta = [esecuzione(900, "2026-12-06T17:00:00Z")]
    pr41 = [pr_di_raccolta(41, "2026-12-06T17:10:00Z")]
    commento_agente = {"id": 3, "body": "## Arricchimento del 2026-12-08", "user": {"login": "agente", "type": "User"}, "author_association": "COLLABORATOR", "created_at": "2026-12-08T05:12:00Z"}

    api = ApiFinta(esecuzioni=raccolta, pr=pr41, issue_esiti=[ESITI_ATTIVI], esiti=[completi[1], completi[2]])
    guasti, esito = controlla(api, adesso=SERA)
    nuove = [c[2] for c in api.scritture() if c[1] == f"{R}/issues"]
    verifica("martedì senza esito e PR di raccolta non lavorata: un solo avviso dell'arricchimento", [(g.tipo, g.chiave) for g in guasti] == [("arricchimento", "esito-arricchimento-2026-12-08")] and len(nuove) == 1 and any(riga.startswith("nota — la PR di raccolta #41") for riga in esito.righe), ([(g.tipo, g.chiave) for g in guasti], esito.righe))

    api = ApiFinta(esecuzioni=raccolta, pr=pr41, issue_esiti=[ESITI_ATTIVI], esiti=completi)
    guasti, _ = controlla(api, adesso=SERA)
    verifica("esito del martedì presente ma PR di raccolta non lavorata: resta l'avviso della PR", [(g.tipo, g.chiave) for g in guasti] == [("arricchimento", "arricchimento-pr41-2026-12-08")], [(g.tipo, g.chiave) for g in guasti])

    api = ApiFinta(esecuzioni=raccolta, pr=pr41, commenti={41: [commento_agente]}, issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], completi[2]])
    guasti, _ = controlla(api, adesso=SERA)
    nuove = [c[2] for c in api.scritture() if c[1] == f"{R}/issues"]
    verifica("controlla, rilettura senza esito: apre la issue della rilettura con la chiave del giorno", len(nuove) == 1 and nuove[0]["title"] == "Guasto: rilettura" and "<!-- chiave: esito-rilettura-2026-12-10 -->" in nuove[0]["body"], api.scritture())

    gia = issue(30, "rilettura", stato="closed", corpo="<!-- chiave: esito-rilettura-2026-12-10 -->")
    api = ApiFinta(etichette_iniziali=etichette(*sg.ETICHETTE), issue_iniziali=[gia], esecuzioni=raccolta, pr=pr41, commenti={41: [commento_agente]}, issue_esiti=[ESITI_ATTIVI], esiti=[completi[0], completi[2]])
    guasti, _ = controlla(api, adesso=SERA)
    verifica("esito mancante già segnalato (anche con la issue chiusa): nessuna scrittura", len(guasti) == 1 and not api.scritture(), api.scritture())

    api = ApiFinta(workflow={"state": "disabled_manually"}, esecuzioni=raccolta, pr=pr41, commenti={41: [commento_agente]}, issue_esiti=[])
    guasti, _ = controlla(api, adesso=SERA)
    nuove = sorted(c[2]["title"] for c in api.scritture() if c[1] == f"{R}/issues")
    verifica("controlla senza la issue degli esiti: segnala anche gli altri guasti, ognuno nella sua issue", sorted(g.tipo for g in guasti) == ["controllo", "raccolta"] and nuove == ["Guasto: controllo", "Guasto: raccolta"], (sorted(g.tipo for g in guasti), nuove))


def prove_comando_esito() -> None:
    commento_dell_esito = f"{R}/issues/{NUMERO_ISSUE_ESITI}/comments"
    api = ApiFinta(issue_esiti=[ESITI_ATTIVI])
    esito = sg.Esito(stampa=False)
    risultato = sg.registra_esito(api, REPO, "scoperta", "completata", "3 voci nuove\n@qualcuno <b> PR #200", SERA, True, esito)
    scritti = [dati for metodo, percorso, dati in api.scritture() if percorso == commento_dell_esito]
    verifica("esito: un solo commento, nella issue degli esiti", risultato == "registrato" and len(scritti) == 1 and len(api.scritture()) == 1, api.scritture())
    if scritti:
        verifica("esito: tipo, giorno di oggi, com'è finita e riga ripulita (una riga, niente menzioni né marcatori)", scritti[0]["body"] == "scoperta del 2026-12-10 — completata: 3 voci nuove ＠qualcuno ‹b› PR #200", scritti[0]["body"])
    verifica("esito: dice dove ha scritto e che cosa", any(riga.startswith("registrato l'esito nella issue #3: «scoperta del 2026-12-10 — completata: 3 voci nuove") for riga in esito.righe), esito.righe)

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI], esiti=[esito_registrato(1, "arricchimento", "2026-12-08")])
    api.autore_dei_commenti = (dict(AGENTE), "COLLABORATOR")
    sg.registra_esito(api, REPO, "rilettura", "nessun giro", "Nessun giro previsto oggi", SERA, True, sg.Esito(stampa=False))
    sg.registra_esito(api, REPO, "scoperta", "completata", "nessuna novità: nessuna PR", SERA, True, sg.Esito(stampa=False))
    guasti, _ = attivita(api)
    verifica("esito scritto dallo script: controlla lo riconosce", guasti == [], [g.cose for g in guasti])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI])
    sg.registra_esito(api, REPO, "rilettura", "nessun giro", "x", datetime(2026, 12, 10, 23, 30, tzinfo=timezone(timedelta(hours=-2))), True, sg.Esito(stampa=False))
    verifica("esito: il giorno è quello UTC, anche da un orologio con un altro fuso", [c[2]["body"].startswith("rilettura del 2026-12-11 — ") for c in api.scritture()] == [True], api.scritture())

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI])
    sg.registra_esito(api, REPO, "arricchimento", "completata", "x" * 500, SERA, True, sg.Esito(stampa=False))
    righe = [c[2]["body"].partition(" — completata: ")[2] for c in api.scritture()]
    verifica("esito: riga tagliata a 200 caratteri", len(righe) == 1 and len(righe[0]) == sg.LUNGHEZZA_MASSIMA_RIGA_ESITO and righe[0].endswith("…"), [len(r) for r in righe])

    api = ApiFinta(issue_esiti=[ESITI_ATTIVI])
    esito = sg.Esito(stampa=False)
    risultato = sg.registra_esito(api, REPO, "rilettura", "completata", "x", SERA, False, esito)
    verifica("esito senza --scrivi: cerca la issue, non scrive, dice che cosa farebbe", risultato == "a secco" and not api.scritture() and any(riga.startswith("a secco: commenterei la issue #3 degli esiti con «rilettura del 2026-12-10 — completata: x»") for riga in esito.righe), (api.chiamate, esito.righe))

    for tipo, com_e_finita, riga, attesa in (("raccolta", "completata", "x", "--tipo"), ("rilettura", "ok", "x", "--esito"), ("rilettura", "completata", " \n ", "--riga")):
        api = ApiFinta(issue_esiti=[ESITI_ATTIVI])
        verifica(f"esito con {attesa} non valido: errore, nessuna chiamata", attesa in errore_di(sg.registra_esito, api, REPO, tipo, com_e_finita, riga, SERA, True, sg.Esito(stampa=False)) and not api.chiamate, api.chiamate)

    api = ApiFinta(issue_esiti=[])
    verifica("esito senza la issue degli esiti: errore che dice di aprirla, nessuna scrittura", "manca la issue aperta" in errore_di(sg.registra_esito, api, REPO, "rilettura", "completata", "x", SERA, True, sg.Esito(stampa=False)) and not api.scritture(), api.scritture())
    api = ApiFinta(issue_esiti=[ESITI_ATTIVI, issue_degli_esiti(numero=4)])
    verifica("esito con due issue degli esiti: errore, nessuna scrittura", "più issue aperte" in errore_di(sg.registra_esito, api, REPO, "rilettura", "completata", "x", SERA, True, sg.Esito(stampa=False)) and not api.scritture(), api.scritture())

    andata_e_ritorno = all(sg.ESPRESSIONE_RIGA_ESITO.match(sg.riga_dell_esito(tipo, SERA.date(), com_e_finita, "riga: con i due punti — e il trattino")).groups() == (tipo, "2026-12-10", com_e_finita) for tipo in sg.ATTIVITA_CON_ESITO for com_e_finita in sg.ESITI_DELLE_ATTIVITA)
    verifica("riga dell'esito: controlla riconosce ogni tipo e ogni esito che lo script scrive", andata_e_ritorno)


GH_FINTO = r'''#!/usr/bin/env python3
import json, os, sys
argomenti = sys.argv[1:]
metodo = argomenti[argomenti.index("--method") + 1]
percorso = next(a for a in argomenti if a.startswith("repos/") or a == "user")
corpo = json.loads(sys.stdin.read()) if "--input" in argomenti else None
with open(os.environ["REGISTRO_GH_FINTO"], "a", encoding="utf-8") as registro:
    registro.write(json.dumps({"metodo": metodo, "percorso": percorso, "corpo": corpo, "argomenti": argomenti}) + "\n")
if os.environ.get("GH_FINTO_FALLISCE"):
    print("HTTP 403: Resource not accessible by integration", file=sys.stderr)
    sys.exit(1)
if metodo == "GET":
    print(os.environ.get("GH_FINTO_ISSUE_ESITI", "[]") if "creator=" in percorso else "[]")
elif percorso.endswith("/labels"):
    print(json.dumps({"name": corpo["name"]}))
elif percorso.endswith("/issues"):
    print(json.dumps({"number": 7, "labels": [{"name": n} for n in corpo["labels"]], "assignees": [{"login": n} for n in corpo["assignees"]]}))
elif percorso.endswith("/comments"):
    print(json.dumps({"id": 9}))
else:
    print("non previsto", file=sys.stderr)
    sys.exit(1)
'''


def prove_riga_di_comando() -> None:
    with tempfile.TemporaryDirectory() as cartella:
        cartella = Path(cartella)
        (cartella / "gh").write_text(GH_FINTO, encoding="utf-8")
        (cartella / "gh").chmod(0o755)
        registro = cartella / "chiamate.jsonl"
        ambiente = dict(os.environ, PATH=f"{cartella}{os.pathsep}{os.environ.get('PATH', '')}", REGISTRO_GH_FINTO=str(registro))
        ambiente.pop("ACCOUNT_AGENTI", None)

        def esegui(argomenti: list[str], altro: dict | None = None) -> subprocess.CompletedProcess:
            if registro.exists():
                registro.unlink()
            return subprocess.run([sys.executable, str(PERCORSO_SCRIPT), *argomenti], capture_output=True, text=True, timeout=60, env=dict(ambiente, **(altro or {})))

        def chiamate() -> list[dict]:
            return [json.loads(riga) for riga in registro.read_text(encoding="utf-8").splitlines()] if registro.exists() else []

        esito = esegui(["segnala", "--tipo", "raccolta", "--cosa", "pattinate: lettura fallita", "--cosa", "@qualcuno guarda", "--url", f"https://github.com/{REPO}/actions/runs/5", "--chiave", "esecuzione-5", "--scrivi"])
        scritte = [chiamata for chiamata in chiamate() if chiamata["metodo"] == "POST" and chiamata["percorso"].endswith("/issues")]
        verifica("riga di comando: apre la issue passando il JSON a gh api", esito.returncode == 0 and len(scritte) == 1 and "--input" in scritte[0]["argomenti"], esito.stderr or chiamate())
        if scritte:
            corpo = scritte[0]["corpo"]
            verifica("riga di comando: etichette, assegnatario e testi ripuliti", corpo["labels"] == ["automatico", "guasto: raccolta"] and corpo["assignees"] == ["aiBR3"] and "pattinate: lettura fallita; ＠qualcuno guarda" in corpo["body"], corpo)
        verifica("riga di comando: dice che cosa ha fatto", "aperta la issue #7" in esito.stdout, esito.stdout)

        esito = esegui(["segnala", "--tipo", "meteo", "--cosa", "x", "--scrivi"])
        verifica("riga di comando, tipo sbagliato: esce con 1 senza chiamare gh", esito.returncode == 1 and not chiamate() and "ERRORE" in esito.stderr, (esito.returncode, chiamate()))
        esito = esegui(["segnala", "--tipo", "raccolta", "--scrivi"])
        verifica("riga di comando, senza --cosa: esce con 1 senza chiamare gh", esito.returncode == 1 and not chiamate(), (esito.returncode, chiamate()))
        esito = esegui(["segnala", "--tipo", "raccolta", "--cosa", "x", "--url", "https://esempio.it/", "--scrivi"])
        verifica("riga di comando, url esterno: esce con 1 senza chiamare gh", esito.returncode == 1 and not chiamate(), (esito.returncode, chiamate()))
        esito = esegui(["segnala", "--tipo", "raccolta", "--cosa", "x", "--scrivi"], {"GH_FINTO_FALLISCE": "1"})
        verifica("riga di comando, gh rifiuta: esce con 1 e riporta l'errore", esito.returncode == 1 and "403" in esito.stderr, esito.stderr)

        con_la_issue = {"GH_FINTO_ISSUE_ESITI": json.dumps([ESITI_ATTIVI])}
        esito = esegui(["esito", "--tipo", "rilettura", "--esito", "nessun giro", "--riga", "Nessun giro previsto oggi", "--scrivi"], con_la_issue)
        cercate = [chiamata for chiamata in chiamate() if chiamata["metodo"] == "GET" and "creator=aiBR3" in chiamata["percorso"]]
        scritti = [chiamata for chiamata in chiamate() if chiamata["metodo"] == "POST" and chiamata["percorso"].endswith(f"/issues/{NUMERO_ISSUE_ESITI}/comments")]
        verifica("riga di comando, esito: cerca la issue degli esiti e la commenta passando il JSON a gh api", esito.returncode == 0 and len(cercate) == 1 and len(scritti) == 1 and "--input" in scritti[0]["argomenti"] and " — nessun giro: Nessun giro previsto oggi" in scritti[0]["corpo"]["body"], esito.stderr or chiamate())
        verifica("riga di comando, esito: dice dove ha scritto e che cosa", "registrato l'esito nella issue #3: «rilettura del " in esito.stdout, esito.stdout)
        esito = esegui(["esito", "--tipo", "rilettura", "--esito", "completata", "--riga", "x", "--scrivi"])
        verifica("riga di comando, esito senza la issue degli esiti: esce con 1, lo dice e non scrive", esito.returncode == 1 and "manca la issue aperta" in esito.stderr and not [c for c in chiamate() if c["metodo"] == "POST"], (esito.returncode, esito.stderr, chiamate()))
        esito = esegui(["esito", "--tipo", "rilettura", "--esito", "fatta", "--riga", "x", "--scrivi"], con_la_issue)
        verifica("riga di comando, esito non ammesso: esce con 1 senza chiamare gh", esito.returncode == 1 and not chiamate(), (esito.returncode, chiamate()))
        esito = esegui(["esito", "--tipo", "rilettura", "--esito", "completata", "--riga", "x", "--scrivi"], dict(con_la_issue, GH_FINTO_FALLISCE="1"))
        verifica("riga di comando, esito rifiutato da gh: esce con 1 e riporta l'errore", esito.returncode == 1 and "403" in esito.stderr, esito.stderr)
        esito = esegui(["controlla"])
        verifica("riga di comando, controlla senza ACCOUNT_AGENTI e senza l'utente di gh: esce con 1 e dice di passare la variabile", esito.returncode == 1 and "ACCOUNT_AGENTI" in esito.stderr and [c["percorso"] for c in chiamate()] == ["user"], (esito.returncode, esito.stderr, chiamate()))
        esito = esegui(["riassumi-esito", "--tipo", "rilettura", "--data", "2026-12-17", "--esito", "completata", "--riga", "x"])
        verifica("riga di comando: riassumi-esito non esiste più", esito.returncode != 0 and not chiamate(), (esito.returncode, chiamate()))


def principale() -> int:
    prove_ingressi()
    prove_account_degli_agenti()
    prove_segnala()
    prove_controlla()
    prove_esiti()
    prove_comando_esito()
    prove_riga_di_comando()
    superate = esiti.count(True)
    print(f"\n{superate}/{len(esiti)} prove superate")
    return 0 if superate == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(principale())
