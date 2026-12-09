#!/usr/bin/env python3
"""
prove_segnala_guasti.py — prove automatiche di segnala_guasti.py su risposte di GitHub costruite.

Non usa la rete e non tocca GitHub: le funzioni dello script ricevono un'API finta che tiene in memoria etichette, issue, commenti, esecuzioni e PR; due prove eseguono lo script da riga di comando con un `gh` finto, per controllare anche come passa i dati a `gh api`. Protegge queste regole (script/LEGGIMI.md, "Avvisi dei guasti"):
  - una issue per tipo: il primo guasto la apre con le due etichette e la assegna al proprietario, i successivi la commentano nominandolo;
  - una issue esterna non viene mai toccata, nemmeno se ha le stesse etichette, e le sue chiavi non contano;
  - lo stesso guasto (stessa chiave) non si segnala due volte, anche se la issue è stata chiusa;
  - il testo che arriva da fuori non porta menzioni, marcatori HTML né righe in più;
  - senza --scrivi nulla viene scritto;
  - controlla vede il workflow non attivo, la raccolta saltata, la raccolta finita male e la PR di raccolta non lavorata dall'agente, e non dà falsi allarmi nei casi normali.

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
from datetime import datetime, timezone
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


class ApiFinta:
    """Risponde come l'API REST di GitHub per le sole chiamate che lo script fa; ogni altra chiamata è un errore della prova."""

    def __init__(self, etichette_iniziali=None, issue_iniziali=None, commenti=None, workflow=None, esecuzioni=None, pr=None):
        self.etichette = list(etichette_iniziali if etichette_iniziali is not None else etichette("bug", "question"))
        self.issue = list(issue_iniziali or [])
        self.commenti = {numero: list(lista) for numero, lista in (commenti or {}).items()}
        self.workflow = workflow if workflow is not None else {"state": "active"}
        self.esecuzioni = list(esecuzioni or [])
        self.pr = list(pr or [])
        self.chiamate: list[tuple[str, str, dict | None]] = []
        self.prossimo = 500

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
            commento = {"id": self.prossimo, "body": dati["body"], "user": dict(BOT), "author_association": "NONE", "created_at": "2026-12-10T06:30:00Z"}
            self.commenti.setdefault(numero, []).append(commento)
            return dict(commento)
        if metodo == "GET" and via == f"{R}/actions/workflows/raccolta.yml":
            return dict(self.workflow)
        if metodo == "GET" and via == f"{R}/actions/workflows/raccolta.yml/runs":
            return {"total_count": len(self.esecuzioni), "workflow_runs": [dict(elemento) for elemento in self.esecuzioni]}
        if metodo == "GET" and via == f"{R}/pulls":
            return [dict(elemento) for elemento in self.pr]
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
    guasti = sg.controlla(api, REPO, adesso, scrivi, esito)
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

    del_proprietario = dict(commento_agente, author_association="OWNER")
    api = ApiFinta(commenti={41: [del_proprietario]}, **normale)
    guasti, _ = controlla(api)
    verifica("solo un commento del proprietario: non conta come lavoro dell'agente", [g.tipo for g in guasti] == ["arricchimento"], [g.tipo for g in guasti])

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


GH_FINTO = r'''#!/usr/bin/env python3
import json, os, sys
argomenti = sys.argv[1:]
metodo = argomenti[argomenti.index("--method") + 1]
percorso = next(a for a in argomenti if a.startswith("repos/"))
corpo = json.loads(sys.stdin.read()) if "--input" in argomenti else None
with open(os.environ["REGISTRO_GH_FINTO"], "a", encoding="utf-8") as registro:
    registro.write(json.dumps({"metodo": metodo, "percorso": percorso, "corpo": corpo, "argomenti": argomenti}) + "\n")
if os.environ.get("GH_FINTO_FALLISCE"):
    print("HTTP 403: Resource not accessible by integration", file=sys.stderr)
    sys.exit(1)
if metodo == "GET":
    print("[]")
elif percorso.endswith("/labels"):
    print(json.dumps({"name": corpo["name"]}))
elif percorso.endswith("/issues"):
    print(json.dumps({"number": 7, "labels": [{"name": n} for n in corpo["labels"]], "assignees": [{"login": n} for n in corpo["assignees"]]}))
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


def principale() -> int:
    prove_ingressi()
    prove_segnala()
    prove_controlla()
    prove_riga_di_comando()
    superate = esiti.count(True)
    print(f"\n{superate}/{len(esiti)} prove superate")
    return 0 if superate == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(principale())
