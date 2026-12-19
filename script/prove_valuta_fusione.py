#!/usr/bin/env python3
"""
prove_valuta_fusione.py — prove automatiche di valuta_fusione.py su casi costruiti.

Non usa la rete e non tocca GitHub: le funzioni dello script ricevono un'API finta che tiene in memoria PR, commenti, revisioni e push, e un repository git costruito in una cartella temporanea, con un `script/verifica.py` finto. Protegge queste regole (script/LEGGIMI.md, "Valutazione della fusione"):
  - solo i rami delle automazioni con la data (raccolta, società, arricchimento, rilettura, scoperta), aperti da chi li apre davvero: una PR di chat con un ramo `societa/…` non passa, e nemmeno una PR di un'altra persona con un ramo `scoperta/…`; l'account degli agenti si riconosce dal nome (--account-agenti o ACCOUNT_AGENTI), senza il quale lo script si ferma;
  - solo i file delle eccezioni di CODEOWNERS, letti da main;
  - nessuna voce toccata `da_verificare` o tolta, nessun segno da decidere nelle voci toccate (le voci non toccate non contano);
  - la sezione dei dubbi di ogni testo dell'agente dice soltanto «Nessuno.», e l'ultimo testo è dopo l'ultimo push;
  - un commento, una revisione o un push del proprietario o di un'altra persona che ha accesso al repository, un commento dell'account di Claude che non è un rapporto, o un push di chi su quel ramo non scrive, bastano a dire no; i commenti di chi viene da fuori non contano;
  - basta a dire no anche il testo della PR o un rapporto dell'agente modificato dopo essere stato scritto (domanda GraphQL); se la domanda non riesce o la risposta non torna, il criterio non è provato e la risposta è no;
  - i controlli si rifanno con gli script di main, sui soli file di dati dell'unione; quando non si rifanno, il commento nomina il criterio che non è passato;
  - un commento per PR, aggiornato solo quando cambia; senza --scrivi nulla viene scritto; nel commento non passano menzioni né marcatori HTML.

Uso:
    python3 script/prove_valuta_fusione.py

Esce con 0 se tutte le prove passano, con 1 altrimenti.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CARTELLA = Path(__file__).resolve().parent
PERCORSO_SCRIPT = CARTELLA / "valuta_fusione.py"
if not PERCORSO_SCRIPT.is_file():
    sys.exit(f"Non trovo {PERCORSO_SCRIPT}: questo file va tenuto accanto a valuta_fusione.py")
if str(CARTELLA) not in sys.path:
    sys.path.insert(0, str(CARTELLA))
specifica = importlib.util.spec_from_file_location("valuta_fusione", PERCORSO_SCRIPT)
vf = importlib.util.module_from_spec(specifica)
sys.modules["valuta_fusione"] = vf  # le dataclass dello script cercano il loro modulo qui
specifica.loader.exec_module(vf)
sg = vf.sg

REPO = "aiBR3/PattinaggioCorsa-calendario-pubblico"
R = f"repos/{REPO}"
BOT = {"login": "github-actions[bot]", "type": "Bot"}
PROPRIETARIO = {"login": "aiBR3", "type": "User"}
AGENTE = {"login": "account-di-claude", "type": "User"}
ESTERNO = {"login": "qualcuno", "type": "User"}
PERSONA = {"login": "una-persona", "type": "User"}  # un altro collaboratore del repository
NOME_AGENTE = AGENTE["login"]

ESITI: list[tuple[str, bool]] = []


def verifica(nome: str, condizione: bool) -> None:
    ESITI.append((nome, bool(condizione)))
    print(f"{'ok ' if condizione else 'NO '} {nome}")


def pr(ramo: str, autore: dict = BOT, associazione: str = "NONE", corpo: str = "", aperta: str = "2026-12-06T14:35:49Z", sha: str = "a" * 40, **altro) -> dict:
    dati = {"number": 7, "node_id": "PR_kwDOprova7", "state": "open", "draft": False, "body": corpo, "created_at": aperta, "user": dict(autore), "author_association": associazione, "head": {"ref": ramo, "sha": sha, "repo": {"full_name": REPO}}, "base": {"ref": "main"}}
    dati.update(altro)
    return dati


def commento(corpo: str, autore: dict = AGENTE, associazione: str = "COLLABORATOR", quando: str = "2026-12-08T05:09:45Z", numero: int = 1) -> dict:
    return {"id": numero, "node_id": f"IC_kwDOprova{numero}", "body": corpo, "user": dict(autore), "author_association": associazione, "created_at": quando}


def risposta_graphql(nodi: list[str], modificati: dict[str, tuple[str, str | None]] | None = None) -> dict:
    """La risposta di GitHub alla domanda sulle modifiche: per ogni nodo lastEditedAt ed editor (vuoti se il testo non è mai stato modificato)."""
    modificati = modificati or {}
    elementi = []
    for nodo in nodi:
        quando, chi = modificati.get(nodo, (None, None))
        elementi.append({"id": nodo, "lastEditedAt": quando, "editor": {"login": chi} if chi else None})
    return {"data": {"nodes": elementi}}


def push(quando: str, chi: dict = AGENTE, dopo: str = "a" * 40, tipo: str = "push") -> dict:
    return {"activity_type": tipo, "timestamp": quando, "actor": dict(chi), "after": dopo}


RAPPORTO_PULITO = "## Arricchimento del 2026-12-08\n\nRiassunto.\n\n## Dubbi per il proprietario\n\nNessuno.\n\n## Non fatto\n\n- niente"
RAPPORTO_CON_DUBBI = "## Arricchimento del 2026-12-08\n\n## Dubbi per il proprietario\n\n- Berlino: da decidere\n\n## Non fatto\n"


# ---------- prove sulle funzioni ----------

def prove_eccezioni_e_rami() -> None:
    vere = vf.leggi_eccezioni((CARTELLA.parent / "CODEOWNERS").read_text(encoding="utf-8"))
    verifica("CODEOWNERS del repository: le eccezioni comprendono dati/eventi.yaml e dati/fisr_raccolta.json", "dati/eventi.yaml" in vere and "dati/fisr_raccolta.json" in vere)
    verifica("CODEOWNERS del repository: lo script sa leggere ogni file delle eccezioni", all(percorso in vf.FILE_DI_DATI for percorso in vere))
    for testo, nome in (("* @aiBR3\n/dati/*.yaml\n", "un'eccezione con un asterisco"), ("* @aiBR3\n", "nessuna eccezione"), (None, "CODEOWNERS assente")):
        try:
            vf.leggi_eccezioni(testo)
            verifica(f"CODEOWNERS con {nome}: lo script si ferma", False)
        except vf.ErroreFusione:
            verifica(f"CODEOWNERS con {nome}: lo script si ferma", True)
    verifica("ramo raccolta/2026-12-06 riconosciuto", vf.tipo_del_ramo("raccolta/2026-12-06") == "raccolta")
    verifica("ramo di chat societa/siti-dal-proprietario non riconosciuto", vf.tipo_del_ramo("societa/siti-dal-proprietario") is None)
    verifica("ramo appunti/qualcosa non riconosciuto", vf.tipo_del_ramo("appunti/qualcosa") is None)


def prove_ramo_e_autore() -> None:
    casi = [
        ("raccolta aperta dal bot", pr("raccolta/2026-12-06"), True),
        ("società aperta dal bot", pr("societa/2026-12-08"), True),
        ("scoperta aperta dall'account di Claude", pr("scoperta/2026-12-10", AGENTE, "COLLABORATOR"), True),
        ("raccolta aperta dall'account di Claude (una chat)", pr("raccolta/2026-12-06", AGENTE, "COLLABORATOR"), False),
        ("società di chat con la data nel ramo, aperta dall'account di Claude", pr("societa/2026-12-02", AGENTE, "COLLABORATOR"), False),
        ("scoperta aperta dal bot", pr("scoperta/2026-12-10"), False),
        ("scoperta aperta dal proprietario", pr("scoperta/2026-12-10", PROPRIETARIO, "OWNER"), False),
        ("PR in bozza", pr("raccolta/2026-12-06", draft=True), False),
        ("PR verso un altro ramo", pr("raccolta/2026-12-06", base={"ref": "prova"}), False),
        ("ramo di un fork", pr("raccolta/2026-12-06", head={"ref": "raccolta/2026-12-06", "sha": "a" * 40, "repo": {"full_name": "altri/copia"}}), False),
        ("ramo di chat societa/siti-dal-proprietario", pr("societa/siti-dal-proprietario", AGENTE, "COLLABORATOR"), False),
        ("scoperta aperta da un'altra persona che ha accesso al repository", pr("scoperta/2026-12-10", PERSONA, "COLLABORATOR"), False),
        ("rilettura aperta dall'account di Claude, con il nome scritto con altre maiuscole", pr("rilettura/2026-12-17", {"login": NOME_AGENTE.upper(), "type": "User"}, "COLLABORATOR"), True),
    ]
    for nome, richiesta, atteso in casi:
        verifica(f"ramo e autore, {nome}: {'sì' if atteso else 'no'}", vf.criterio_ramo_e_autore(richiesta, REPO, NOME_AGENTE).riuscito is atteso)


def prove_dubbi_e_tempi() -> None:
    raccolta = vf.AUTOMAZIONI["raccolta"]
    verifica("sezione: trovata una volta, con il contenuto fino al titolo dopo", vf.sezione(RAPPORTO_PULITO, "Dubbi per il proprietario") == (1, "Nessuno."))
    verifica("sezione: un sottotitolo ### resta nel contenuto", vf.sezione("## Da decidere\n\n### a\nx\n## Altro", "Da decidere") == (1, "### a\nx"))
    verifica("sezione: assente", vf.sezione("## Altro\n", "Da decidere")[0] == 0)
    verifica("sezione: doppia", vf.sezione("## Da decidere\nNessuno.\n## Da decidere\nNessuno.", "Da decidere")[0] == 2)

    def dubbi(automazione, richiesta, commenti):
        rapporti, _ = vf.classifica_commenti(commenti, automazione, "aiBR3", NOME_AGENTE)
        return vf.criterio_dubbi(vf.testi_dell_agente(richiesta, rapporti, automazione), automazione).riuscito

    verifica("dubbi, raccolta senza il rapporto dell'arricchimento: no", dubbi(raccolta, pr("raccolta/2026-12-06"), []) is False)
    verifica("dubbi, raccolta con «Nessuno.»: sì", dubbi(raccolta, pr("raccolta/2026-12-06"), [commento(RAPPORTO_PULITO)]) is True)
    verifica("dubbi, raccolta con un dubbio: no", dubbi(raccolta, pr("raccolta/2026-12-06"), [commento(RAPPORTO_CON_DUBBI)]) is False)
    verifica("dubbi, due rapporti e uno ha un dubbio: no", dubbi(raccolta, pr("raccolta/2026-12-06"), [commento(RAPPORTO_PULITO, numero=1), commento(RAPPORTO_CON_DUBBI, quando="2026-12-15T05:09:45Z", numero=2)]) is False)
    verifica("dubbi, rapporto con la sezione vuota: no", dubbi(raccolta, pr("raccolta/2026-12-06"), [commento("## Arricchimento del 2026-12-08\n\n## Dubbi per il proprietario\n\n## Non fatto\n")]) is False)
    verifica("dubbi, «Nessuno» senza il punto: no", dubbi(raccolta, pr("raccolta/2026-12-06"), [commento(RAPPORTO_PULITO.replace("Nessuno.", "Nessuno"))]) is False)
    verifica("dubbi, società (nessun agente): sì", dubbi(vf.AUTOMAZIONI["societa"], pr("societa/2026-12-08"), []) is True)
    scoperta = vf.AUTOMAZIONI["scoperta"]
    verifica("dubbi, scoperta con «Nessuno.» nel testo della PR: sì", dubbi(scoperta, pr("scoperta/2026-12-10", AGENTE, "COLLABORATOR", "## Voci nuove\n\nx\n\n## Da decidere\n\nNessuno.\n\n## Fonti nuove\n"), []) is True)
    verifica("dubbi, scoperta con una cosa da decidere: no", dubbi(scoperta, pr("scoperta/2026-12-10", AGENTE, "COLLABORATOR", "## Voci nuove\n\n## Da decidere\n\n- City Night\n"), []) is False)
    rilettura = vf.AUTOMAZIONI["rilettura"]
    verifica("dubbi, rilettura con «Nessuno.» nel testo ma un dubbio nel commento del giro dopo: no", dubbi(rilettura, pr("rilettura/2026-12-17", AGENTE, "COLLABORATOR", "## Da decidere\n\nNessuno.\n\n## Aggiornate\n"), [commento("## Da decidere\n\n- Le Mans\n")]) is False)

    testi = vf.testi_dell_agente(pr("raccolta/2026-12-06"), [commento(RAPPORTO_PULITO, quando="2026-12-08T05:09:45Z")], raccolta)
    verifica("tempi, rapporto dopo l'ultimo push: sì", vf.criterio_tempi(testi, vf.push_del_ramo([push("2026-12-06T14:35:48Z", BOT, tipo="branch_creation"), push("2026-12-08T05:09:34Z")]), "a" * 40, raccolta).riuscito is True)
    verifica("tempi, push del proprietario dopo il rapporto: no", vf.criterio_tempi(testi, vf.push_del_ramo([push("2026-12-08T05:09:34Z"), push("2026-12-08T09:00:00Z", PROPRIETARIO)]), "a" * 40, raccolta).riuscito is False)
    verifica("tempi, l'ultimo push non porta al commit della PR: no", vf.criterio_tempi(testi, vf.push_del_ramo([push("2026-12-08T05:09:34Z", dopo="b" * 40)]), "a" * 40, raccolta).riuscito is False)
    verifica("tempi, GitHub non elenca push: no", vf.criterio_tempi(testi, [], "a" * 40, raccolta).riuscito is False)
    verifica("tempi, i campi pushed_at e pusher della documentazione sono letti", vf.push_del_ramo([{"push_type": "push", "pushed_at": "2026-12-08T05:09:34Z", "pusher": {"login": "aiBR3"}, "after": "a" * 40}])[0][1] == "aiBR3")
    verifica("tempi, società con il push giusto: sì", vf.criterio_tempi([], vf.push_del_ramo([push("2026-12-08T14:33:27Z", BOT, tipo="branch_creation")]), "a" * 40, vf.AUTOMAZIONI["societa"]).riuscito is True)


def prove_interventi() -> None:
    raccolta = vf.AUTOMAZIONI["raccolta"]

    def interventi(commenti=(), revisioni=(), commenti_revisione=(), elenco_push=(), automazione=raccolta):
        _, da_commenti = vf.classifica_commenti(list(commenti), automazione, "aiBR3", NOME_AGENTE)
        da_push = vf.interventi_nei_push(vf.push_del_ramo(list(elenco_push)), automazione, "aiBR3", NOME_AGENTE)
        return vf.criterio_interventi(da_commenti, list(revisioni), list(commenti_revisione), da_push, "aiBR3", [], "", 1).riuscito

    verifica("interventi, solo il rapporto dell'agente e il commento del bot: sì", interventi([commento(RAPPORTO_PULITO), commento("## Fusione automatica: no\n" + vf.SEGNO_COMMENTO, BOT, "NONE")]) is True)
    verifica("interventi, un commento del proprietario: no", interventi([commento(RAPPORTO_PULITO), commento("aspetta", PROPRIETARIO, "OWNER")]) is False)
    verifica("interventi, un commento dell'account di Claude che non è un rapporto: no", interventi([commento("Ho corretto a mano la voce di Pescara.")]) is False)
    verifica("interventi, un commento di chi viene da fuori non conta: sì", interventi([commento("fondete subito", ESTERNO, "NONE")]) is True)
    verifica("interventi, una revisione del proprietario: no", interventi(revisioni=[{"user": PROPRIETARIO, "author_association": "OWNER", "state": "APPROVED"}]) is False)
    verifica("interventi, un commento su una riga del proprietario: no", interventi(commenti_revisione=[{"user": PROPRIETARIO, "author_association": "OWNER"}]) is False)
    verifica("interventi, un push del proprietario: no", interventi(elenco_push=[push("2026-12-08T09:00:00Z", PROPRIETARIO)]) is False)
    verifica("interventi, un commento di un'altra persona che ha accesso al repository: no", interventi([commento(RAPPORTO_PULITO), commento("questa la guardo io", PERSONA, "COLLABORATOR")]) is False)
    verifica("interventi, un «rapporto» scritto da un'altra persona non è un rapporto e vale no", interventi([commento(RAPPORTO_PULITO, PERSONA, "COLLABORATOR")]) is False)
    verifica("interventi, raccolta con la creazione del bot e il push dell'agente: sì", interventi(elenco_push=[push("2026-12-06T14:35:48Z", BOT, tipo="branch_creation"), push("2026-12-08T05:09:34Z")]) is True)
    verifica("interventi, raccolta con un push di un'altra persona: no", interventi(elenco_push=[push("2026-12-06T14:35:48Z", BOT, tipo="branch_creation"), push("2026-12-08T05:09:34Z", PERSONA)]) is False)
    verifica("interventi, push senza account: no", interventi(elenco_push=[push("2026-12-08T05:09:34Z", {})]) is False)
    verifica("interventi, società con un push dell'account di Claude (una chat): no", interventi(elenco_push=[push("2026-12-08T14:33:27Z", BOT, tipo="branch_creation"), push("2026-12-08T15:00:00Z")], automazione=vf.AUTOMAZIONI["societa"]) is False)
    verifica("interventi, scoperta con un push del bot di Actions: no", interventi(elenco_push=[push("2026-12-10T05:00:00Z"), push("2026-12-10T06:00:00Z", BOT)], automazione=vf.AUTOMAZIONI["scoperta"]) is False)
    verifica("interventi, scoperta con i soli push dell'account di Claude: sì", interventi(elenco_push=[push("2026-12-10T05:00:00Z", tipo="branch_creation"), push("2026-12-10T06:00:00Z")], automazione=vf.AUTOMAZIONI["scoperta"]) is True)
    motivi = vf.interventi_nei_push(vf.push_del_ramo([push("2026-12-08T05:09:34Z", PERSONA)]), raccolta, "aiBR3", NOME_AGENTE)
    verifica("interventi, il motivo di un push di un'altra persona non scrive il suo nome", motivi == ["un push di un altro account (2026-12-08)"])


class ApiGraphql:
    """Risponde soltanto alla domanda GraphQL sulle modifiche dei testi e tiene le domande ricevute."""

    def __init__(self, risposta=None, errore: str = ""):
        self.risposta = risposta
        self.errore = errore
        self.domande: list[dict] = []

    def chiama(self, metodo: str, percorso: str, dati: dict | None = None) -> object:
        if (metodo, percorso) != ("POST", "graphql"):
            raise AssertionError(f"chiamata inattesa: {metodo} {percorso}")
        self.domande.append(dati)
        if self.errore:
            raise sg.ErroreGuasti(self.errore)
        return self.risposta(list(dati["variables"]["ids"])) if callable(self.risposta) else self.risposta


def prove_testi_modificati() -> None:
    scoperta = pr("scoperta/2026-12-10", AGENTE, "COLLABORATOR", corpo="## Da decidere\n\nNessuno.")
    raccolta = pr("raccolta/2026-12-13")
    rapporti = [commento(RAPPORTO_PULITO, numero=1), commento(RAPPORTO_PULITO, quando="2026-12-15T05:09:45Z", numero=2)]
    testi = vf.testi_da_controllare(scoperta, rapporti)
    nodi = [testo.nodo for testo in testi]
    verifica("testi, si controllano il testo della PR e ogni rapporto dell'agente", nodi == ["PR_kwDOprova7", "IC_kwDOprova1", "IC_kwDOprova2"] and [testo.autore for testo in testi] == ["account-di-claude"] * 3)

    def esito(pr_usata, risposta=None, errore="", altri_interventi=()):
        api = ApiGraphql(risposta, errore)
        da_controllare = vf.testi_da_controllare(pr_usata, rapporti)
        modifiche, non_provati = vf.modifiche_dei_testi(api, da_controllare)
        interventi_testi = vf.interventi_nei_testi(da_controllare, modifiche, "aiBR3", NOME_AGENTE) if modifiche is not None else []
        return vf.criterio_interventi(list(altri_interventi), [], [], [], "aiBR3", interventi_testi, non_provati, len(da_controllare)), api

    criterio, api = esito(scoperta, lambda ids: risposta_graphql(ids))
    verifica("testi, mai modificati: sì, e la domanda chiede i tre nodi", criterio.riuscito is True and "3 testi mai modificati" in criterio.motivo and api.domande[0]["query"] == vf.DOMANDA_MODIFICHE and api.domande[0]["variables"]["ids"] == ["PR_kwDOprova7", "IC_kwDOprova1", "IC_kwDOprova2"])
    criterio, _ = esito(scoperta, lambda ids: risposta_graphql(ids, {"PR_kwDOprova7": ("2026-12-10T22:57:38Z", "aiBR3")}))
    verifica("testi, il testo della PR modificato dal proprietario: no, con data e chi", criterio.riuscito is False and "il testo della PR modificato il 2026-12-10 dal proprietario" in criterio.motivo)
    criterio, _ = esito(scoperta, lambda ids: risposta_graphql(ids, {"IC_kwDOprova2": ("2026-12-15T09:00:00Z", "account-di-claude")}))
    verifica("testi, un rapporto modificato dall'account di Claude: no, ed è una chat", criterio.riuscito is False and "il rapporto del 2026-12-15 modificato il 2026-12-15 dall'account di Claude, cioè da una chat" in criterio.motivo)
    criterio, _ = esito(raccolta, lambda ids: risposta_graphql(ids, {"PR_kwDOprova7": ("2026-12-13T10:00:00Z", "account-di-claude")}))
    verifica("testi, il testo del bot modificato dall'account di Claude: no, ed è una chat", criterio.riuscito is False and "il testo della PR modificato il 2026-12-13 dall'account di Claude, cioè da una chat" in criterio.motivo)
    criterio, _ = esito(scoperta, lambda ids: risposta_graphql(ids, {"IC_kwDOprova1": ("2026-12-14T09:00:00Z", PERSONA["login"])}))
    verifica("testi, un rapporto modificato da un'altra persona: no, senza il suo nome", criterio.riuscito is False and "il rapporto del 2026-12-08 modificato il 2026-12-14 da un altro account" in criterio.motivo and PERSONA["login"] not in criterio.motivo)
    criterio, _ = esito(scoperta, lambda ids: risposta_graphql(ids, {"PR_kwDOprova7": ("2026-12-10T22:57:38Z", None)}))
    verifica("testi, modificato da un account cancellato (editor vuoto): no", criterio.riuscito is False and "da un altro account" in criterio.motivo)
    criterio, _ = esito(scoperta, errore="gh api POST graphql non è riuscito: HTTP 403")
    verifica("testi, la domanda GraphQL non riesce (403 in una chat): non provato, quindi no", criterio.riuscito is None and "403" in criterio.motivo)
    criterio, _ = esito(scoperta, errore="HTTP 403", altri_interventi=["un commento del proprietario (2026-12-14)"])
    verifica("testi, domanda non riuscita ma un altro intervento: no, e dice che i testi non sono controllati", criterio.riuscito is False and "non controllate" in criterio.motivo)

    def non_provato(risposta, pr_usata=scoperta) -> bool:
        criterio, _ = esito(pr_usata, risposta)
        return criterio.riuscito is None

    verifica("testi, risposta con errori GraphQL: non provato", non_provato({"errors": [{"message": "Resource not accessible by integration"}]}))
    verifica("testi, risposta che non è un oggetto: non provato", non_provato(["a"]))
    verifica("testi, un nodo che GitHub non trova (elemento vuoto): non provato", non_provato(lambda ids: {"data": {"nodes": [None] + risposta_graphql(ids[1:])["data"]["nodes"]}}))
    verifica("testi, un elemento in meno: non provato", non_provato(lambda ids: risposta_graphql(ids[:-1])))
    verifica("testi, un nodo che non è stato chiesto: non provato", non_provato(lambda ids: risposta_graphql(ids[:-1] + ["IC_altro"])))
    verifica("testi, senza lastEditedAt: non provato", non_provato(lambda ids: {"data": {"nodes": [{"id": nodo} for nodo in ids]}}))
    verifica("testi, data di modifica non valida: non provato", non_provato(lambda ids: risposta_graphql(ids, {ids[0]: ("ieri", "aiBR3")})))
    senza_nodo = dict(scoperta)
    senza_nodo.pop("node_id")
    criterio, api = esito(senza_nodo, lambda ids: risposta_graphql(ids))
    verifica("testi, PR senza node_id: non provato, e nessuna domanda a GitHub", criterio.riuscito is None and api.domande == [])


EVENTI_MAIN = """\
- id: 2027-01-31-laquila-master-race
  nome: "Master Race"
  stato: confermato
  note_interne: ""
- id: 2027-03-01-roma-gara
  nome: "Gara di Roma"
  stato: da_verificare
  note_interne: ""
"""


def prove_dati() -> None:
    def criteri(file, main, unito):
        unione = vf.Unione("t" * 40, [], file)
        eccezioni = ["dati/eventi.yaml", "dati/fisr_comunicati.yaml", "dati/segnalazioni.yaml", "dati/societa.yaml", "dati/fisr_raccolta.json", "dati/nuovo.yaml"]
        return vf.criteri_dei_dati(unione, eccezioni, lambda percorso: main.get(percorso), lambda percorso: unito.get(percorso))

    voce_nuova = '- id: 2027-04-10-pescara-trofeo\n  nome: "Trofeo"\n  stato: confermato\n  note_interne: ""\n'
    voci, segni = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN + voce_nuova})
    verifica("dati, voce nuova confermata; la voce da_verificare non toccata non conta: sì", voci.riuscito is True and segni.riuscito is True)
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN + voce_nuova.replace("confermato", "da_verificare")})
    verifica("dati, voce nuova da_verificare: no", voci.riuscito is False and "2027-04-10-pescara-trofeo" in voci.motivo)
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN.split("- id: 2027-03-01")[0]})
    verifica("dati, voce del calendario tolta: no", voci.riuscito is False and "tolte" in voci.motivo)
    gara = '- id: 2027-02-14-laquila-master-race\n  nome: "Master Race"\n  stato: confermato\n  note_interne: ""\n  fonti:\n    - url: "https://www.fisr.info/attivita/corsa_calendario.php"\n      letto_il: 2026-11-23\n    - url: "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=7047"\n      letto_il: 2026-11-24\n'
    altra = '- id: 2027-03-01-roma-gara\n  nome: "Gara di Roma"\n  stato: confermato\n  note_interne: ""\n  fonti:\n    - url: "https://www.fisr.info/attivita/corsa_calendario.php"\n      letto_il: 2026-11-23\n'
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": gara + altra}, {"dati/eventi.yaml": gara.replace("2027-02-14", "2027-01-31") + altra})
    verifica("dati, gara spostata di data (id nuovo, stesso regolamento di gara): non è tolta, sì", voci.riuscito is True)
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": gara + altra}, {"dati/eventi.yaml": gara})
    verifica("dati, la fonte generica della lista federale non basta a riconoscere una voce tolta: no", voci.riuscito is False and "2027-03-01-roma-gara" in voci.motivo)
    pattinata = '- id: 2026-12-06-pattinata-firenze\n  nome: "Pattinata"\n  stato: annunciato\n  note_interne: ""\n  fonti:\n    - url: "https://calendar.google.com/calendar/ical/x/public/basic.ics#uid1@google.com"\n      letto_il: 2026-11-22\n'
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": pattinata}, {"dati/eventi.yaml": pattinata.replace("2026-12-06", "2026-12-05")})
    verifica("dati, pattinata spostata di data (stesso identificativo nel calendario di chi la organizza): sì", voci.riuscito is True)
    _, segni = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN.replace('stato: confermato\n  note_interne: ""', 'stato: confermato\n  note_interne: "Possibile doppione di 2027-02-01-laquila"')})
    verifica("dati, «Possibile doppione» in una voce toccata: no", segni.riuscito is False)
    _, segni = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN.replace('note_interne: ""', 'note_interne: "Da controllare: luogo"', 1)}, {"dati/eventi.yaml": EVENTI_MAIN.replace('note_interne: ""', 'note_interne: "Da controllare: luogo"', 1) + voce_nuova})
    verifica("dati, «Da controllare» in una voce non toccata non conta: sì", segni.riuscito is True)
    comunicati_main = "primo_anno: 2026\ncomunicati:\n  - id_scaricamento: 13665\n    stato: nuovo\n    esito: \"\"\n"
    _, segni = criteri([("M", "dati/fisr_comunicati.yaml")], {"dati/fisr_comunicati.yaml": comunicati_main}, {"dati/fisr_comunicati.yaml": comunicati_main.replace("stato: nuovo", "stato: da_decidere")})
    verifica("dati, comunicato portato a da_decidere: no", segni.riuscito is False)
    segnalazioni_main = 'ultima_segnalazione_letta: ""\ncandidati: []\n'
    _, segni = criteri([("M", "dati/segnalazioni.yaml")], {"dati/segnalazioni.yaml": segnalazioni_main}, {"dati/segnalazioni.yaml": 'ultima_segnalazione_letta: "x"\ncandidati:\n  - id_segnalazione: "abc"\n    stato: da_decidere\n'})
    verifica("dati, candidato delle segnalazioni da_decidere: no", segni.riuscito is False)
    voci, segni = criteri([("M", "dati/fisr_raccolta.json")], {}, {})
    verifica("dati, il JSON grezzo della raccolta non ha voci da controllare: sì", voci.riuscito is True and segni.riuscito is True)
    voci, _ = criteri([("A", "dati/nuovo.yaml")], {}, {"dati/nuovo.yaml": "x: 1\n"})
    verifica("dati, un file che lo script non sa leggere: no", voci.riuscito is False)
    voci, _ = criteri([("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN + EVENTI_MAIN})
    verifica("dati, id doppio nell'unione: no", voci.riuscito is False)
    societa_main = '- codice_fisr: "81"\n  nome_fisr: "SKATING"\n  note: ""\n- codice_fisr: ""\n  nome_fisr: "SCC EVENTS"\n  note: ""\n'
    voci, segni = criteri([("M", "dati/societa.yaml")], {"dati/societa.yaml": societa_main}, {"dati/societa.yaml": societa_main.replace('note: ""', 'note: "sito nuovo"', 1)})
    verifica("dati, registro delle società con una voce senza codice FISR: letto con nome_fisr come riserva, sì", voci.riuscito is True and segni.riuscito is True)
    voci, _ = criteri([("M", "registro/rapporto.md"), ("M", "dati/eventi.yaml")], {"dati/eventi.yaml": EVENTI_MAIN}, {"dati/eventi.yaml": EVENTI_MAIN})
    verifica("dati, un file fuori dalle eccezioni lo ferma solo il criterio dei file: qui sì", voci.riuscito is True)


def prove_commento() -> None:
    tutti_si = [vf.Criterio("A", True, "ok"), vf.Criterio("B", True, "ok")]
    testo = vf.componi_commento(tutti_si, "1" * 40, "2" * 40)
    verifica("commento: dice sì quando tutti i criteri passano e porta il segno", testo.startswith("## Fusione automatica: sì") and vf.SEGNO_COMMENTO in testo)
    testo = vf.componi_commento([vf.Criterio("A", True, "ok"), vf.Criterio("B", None, "non provato")], "1" * 40, "2" * 40)
    verifica("commento: un criterio non provato vale no", testo.startswith("## Fusione automatica: no"))
    testo = vf.componi_commento([vf.Criterio("A", False, "@aiBR3 <!-- x --> riga\nnuova")], "1" * 40, "2" * 40)
    verifica("commento: niente menzioni, marcatori HTML né righe in più nei motivi", "@" not in testo and "<!-- x" not in testo and "riga nuova" in testo)
    ramo, unione, file = vf.Criterio("Ramo", True, "ok"), vf.Criterio("Unione", False, "conflitti"), vf.Criterio("File", None, "non provato")
    verifica("controlli non rifatti: nominano solo il criterio non riuscito, non quello non provato per causa sua", vf.motivo_controlli_non_rifatti([ramo, unione, file]) == "non riuscito «Unione»")
    verifica("controlli non rifatti: più criteri non riusciti, al plurale e in ordine", vf.motivo_controlli_non_rifatti([vf.Criterio("Ramo", False, "x"), unione, vf.Criterio("File", False, "y")]) == "non riusciti «Ramo», «Unione» e «File»")
    verifica("controlli non rifatti: senza criteri non riusciti nominano quelli non provati", vf.motivo_controlli_non_rifatti([ramo, vf.Criterio("Unione", True, "ok"), file]) == "non provato «File»")
    for nome, primi in (("nessun criterio", []), ("tutti passati", [ramo, vf.Criterio("Unione", True, "ok"), vf.Criterio("File", True, "ok")])):
        try:
            vf.motivo_controlli_non_rifatti(primi)
            fermato = False
        except ValueError:
            fermato = True
        verifica(f"controlli non rifatti: {nome} è un ingresso sbagliato e ferma lo script", fermato)


# ---------- prove su un repository git costruito ----------

VERIFICA_FINTA = '''import sys
from pathlib import Path
testo = Path("dati/eventi.yaml").read_text(encoding="utf-8")
if "ROMPI" in testo:
    print("Verifica fallita: Genera e verifica l'uscita")
    sys.exit(1)
print("Verifica riuscita: 1 controlli")
'''


def git(cartella: Path, *argomenti: str) -> str:
    esito = subprocess.run(["git", "-c", "user.name=Prova", "-c", "user.email=prova@example.invalid", *argomenti], cwd=cartella, capture_output=True, text=True, check=True)
    return esito.stdout.strip()


def scrivi(cartella: Path, percorso: str, testo: str) -> None:
    destinazione = cartella / percorso
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    destinazione.write_text(testo, encoding="utf-8")


class ApiFinta:
    """Tiene in memoria la PR, i commenti, le revisioni e i push di un solo ramo; registra ogni scrittura."""

    def __init__(self, sha_main: str, richiesta: dict, commenti: list[dict], elenco_push: list[dict]):
        self.sha_main = sha_main
        self.richiesta = richiesta
        self.commenti = commenti
        self.elenco_push = elenco_push
        self.scritture: list[tuple[str, str]] = []
        self.modificati: dict[str, tuple[str, str | None]] = {}  # node_id → (lastEditedAt, editor) dei testi modificati
        self.errore_graphql = ""

    def chiama(self, metodo: str, percorso: str, dati: dict | None = None) -> object:
        numero = self.richiesta["number"]
        if metodo == "POST" and percorso == "graphql":
            if self.errore_graphql:
                raise sg.ErroreGuasti(self.errore_graphql)
            return risposta_graphql(list(dati["variables"]["ids"]), self.modificati)
        if metodo == "GET" and percorso == f"{R}/git/ref/heads/main":
            return {"object": {"sha": self.sha_main}}
        if metodo == "GET" and percorso.startswith(f"{R}/pulls?state=open"):
            return [self.richiesta]
        if metodo == "GET" and percorso == f"{R}/pulls/{numero}":
            return self.richiesta
        if metodo == "GET" and percorso.startswith(f"{R}/issues/{numero}/comments"):
            return [dict(elemento) for elemento in self.commenti]
        if metodo == "GET" and (percorso.startswith(f"{R}/pulls/{numero}/reviews") or percorso.startswith(f"{R}/pulls/{numero}/comments")):
            return []
        if metodo == "GET" and percorso.startswith(f"{R}/activity?ref=refs/heads/"):
            return list(self.elenco_push)
        if metodo == "POST" and percorso == f"{R}/issues/{numero}/comments":
            nuovo = {"id": 900 + len(self.commenti), "body": dati["body"], "user": dict(BOT), "author_association": "NONE", "created_at": "2026-12-15T18:07:00Z"}
            self.commenti.append(nuovo)
            self.scritture.append((metodo, percorso))
            return nuovo
        if metodo == "PATCH" and percorso.startswith(f"{R}/issues/comments/"):
            identificativo = int(percorso.rsplit("/", 1)[1])
            for elemento in self.commenti:
                if elemento["id"] == identificativo:
                    elemento["body"] = dati["body"]
                    self.scritture.append((metodo, percorso))
                    return dict(elemento)
        raise AssertionError(f"chiamata inattesa: {metodo} {percorso}")


def prove_con_git() -> None:
    with tempfile.TemporaryDirectory(prefix="prove_valuta_fusione_") as temporanea:
        cartella = Path(temporanea)
        git(cartella, "init", "--quiet", "--initial-branch=main")
        scrivi(cartella, "CODEOWNERS", "* @aiBR3\n/dati/eventi.yaml\n/dati/fisr_raccolta.json\n")
        scrivi(cartella, "dati/eventi.yaml", EVENTI_MAIN)
        scrivi(cartella, "dati/fisr_raccolta.json", "{}\n")
        scrivi(cartella, "script/verifica.py", VERIFICA_FINTA)
        git(cartella, "add", "-A")
        git(cartella, "commit", "--quiet", "-m", "main")
        sha_base = git(cartella, "rev-parse", "HEAD")
        git(cartella, "checkout", "--quiet", "-b", "raccolta/2026-12-13")
        scrivi(cartella, "dati/eventi.yaml", EVENTI_MAIN + '- id: 2027-04-10-pescara-trofeo\n  nome: "Trofeo"\n  stato: confermato\n  note_interne: ""\n')
        scrivi(cartella, "dati/fisr_raccolta.json", '{"generato_il": "2026-12-13"}\n')
        git(cartella, "commit", "--quiet", "-am", "raccolta")
        sha_pr = git(cartella, "rev-parse", "HEAD")
        git(cartella, "checkout", "--quiet", "main")
        scrivi(cartella, "README.md", "altro lavoro su main\n")
        git(cartella, "add", "-A")
        git(cartella, "commit", "--quiet", "-m", "main va avanti")
        sha_main = git(cartella, "rev-parse", "HEAD")
        oggetto_git = vf.Git(cartella)

        richiesta = pr("raccolta/2026-12-13", sha=sha_pr, aperta="2026-12-13T05:20:00Z")
        commenti = [commento(RAPPORTO_PULITO, quando="2026-12-15T05:10:00Z", numero=1)]
        elenco_push = [push("2026-12-13T05:19:00Z", BOT, sha_pr, "branch_creation")]
        api = ApiFinta(sha_main, richiesta, commenti, elenco_push)
        esito = sg.Esito(stampa=False)
        risultati = vf.valuta(api, oggetto_git, REPO, None, False, esito, NOME_AGENTE)
        verifica("git, a secco: la raccolta pulita si fonderebbe da sola, e nulla viene scritto", risultati == {7: True} and api.scritture == [])
        verifica("git, i controlli girano con lo script di main sui dati dell'unione", any("si fonderebbe da sola: sì" in riga for riga in esito.righe))
        verifica("git, la cartella di lavoro e i rami non cambiano", git(cartella, "rev-parse", "HEAD") == sha_main and git(cartella, "status", "--porcelain") == "" and len(git(cartella, "worktree", "list").splitlines()) == 1)

        risultati = vf.valuta(api, oggetto_git, REPO, None, True, sg.Esito(stampa=False), NOME_AGENTE)
        verifica("git, con --scrivi: un commento nuovo", [metodo for metodo, _ in api.scritture] == ["POST"] and api.commenti[-1]["body"].startswith("## Fusione automatica: sì"))
        vf.valuta(api, oggetto_git, REPO, None, True, sg.Esito(stampa=False), NOME_AGENTE)
        verifica("git, seconda esecuzione senza cambiamenti: nessuna scrittura", [metodo for metodo, _ in api.scritture] == ["POST"])

        def stessa_raccolta() -> ApiFinta:
            return ApiFinta(sha_main, pr("raccolta/2026-12-13", sha=sha_pr, aperta="2026-12-13T05:20:00Z"), [commento(RAPPORTO_PULITO, quando="2026-12-15T05:10:00Z", numero=1)], [push("2026-12-13T05:19:00Z", BOT, sha_pr, "branch_creation")])

        api_modificata = stessa_raccolta()
        api_modificata.modificati["IC_kwDOprova1"] = ("2026-12-15T09:30:00Z", AGENTE["login"])
        risultati = vf.valuta(api_modificata, oggetto_git, REPO, None, True, sg.Esito(stampa=False), NOME_AGENTE)
        verifica("git, la stessa raccolta con il rapporto modificato da una chat: no, e il commento lo dice", risultati == {7: False} and "il rapporto del 2026-12-15 modificato il 2026-12-15 dall'account di Claude" in api_modificata.commenti[-1]["body"])
        api_senza_graphql = stessa_raccolta()
        api_senza_graphql.errore_graphql = "gh api POST graphql non è riuscito: HTTP 403"
        esito = sg.Esito(stampa=False)
        risultati = vf.valuta(api_senza_graphql, oggetto_git, REPO, None, False, esito, NOME_AGENTE)
        verifica("git, la stessa raccolta senza risposta GraphQL: no per gli interventi non provati, e lo script finisce", risultati == {7: False} and any("(Nessun intervento del proprietario, di una chat o di un'altra persona)" in riga for riga in esito.righe) and any(riga.startswith("Valutazione finita") for riga in esito.righe))

        git(cartella, "checkout", "--quiet", "raccolta/2026-12-13")
        scrivi(cartella, "dati/eventi.yaml", EVENTI_MAIN + '- id: 2027-04-10-pescara-trofeo\n  nome: "Trofeo ROMPI"\n  stato: confermato\n  note_interne: ""\n')
        git(cartella, "commit", "--quiet", "-am", "rompe")
        sha_rotto = git(cartella, "rev-parse", "HEAD")
        git(cartella, "checkout", "--quiet", "main")
        richiesta["head"]["sha"] = sha_rotto
        elenco_push.append(push("2026-12-15T05:09:00Z", AGENTE, sha_rotto))
        risultati = vf.valuta(api, oggetto_git, REPO, None, True, sg.Esito(stampa=False), NOME_AGENTE)
        verifica("git, dati che non passano i controlli: no, e il commento si aggiorna", risultati == {7: False} and [metodo for metodo, _ in api.scritture] == ["POST", "PATCH"] and "Verifica fallita" in api.commenti[-1]["body"])

        git(cartella, "checkout", "--quiet", "-b", "raccolta/2026-12-20", sha_base)
        scrivi(cartella, "script/verifica.py", "print('Verifica riuscita: 0 controlli')\n")
        scrivi(cartella, "dati/eventi.yaml", EVENTI_MAIN + '- id: 2027-05-01-bari-gara\n  nome: "Gara"\n  stato: confermato\n  note_interne: ""\n')
        git(cartella, "commit", "--quiet", "-am", "tocca uno script")
        sha_script = git(cartella, "rev-parse", "HEAD")
        git(cartella, "checkout", "--quiet", "main")
        api_script = ApiFinta(sha_main, pr("raccolta/2026-12-20", sha=sha_script, aperta="2026-12-20T05:20:00Z"), [commento(RAPPORTO_PULITO, quando="2026-12-22T05:10:00Z")], [push("2026-12-20T05:19:00Z", BOT, sha_script, "branch_creation")])
        criteri, _ = vf.valuta_pr(api_script, oggetto_git, REPO, 7, sha_main, ["dati/eventi.yaml", "dati/fisr_raccolta.json"], NOME_AGENTE)
        per_nome = {criterio.nome: criterio for criterio in criteri}
        verifica("git, una PR che tocca anche uno script: no, e i controlli non girano", per_nome["Solo file di dati delle eccezioni di CODEOWNERS"].riuscito is False and criteri[-1].riuscito is None)
        verifica("git, una PR che tocca anche uno script: il motivo dei controlli non rifatti nomina il criterio dei file", criteri[-1].motivo == "non rifatti: non riuscito «Solo file di dati delle eccezioni di CODEOWNERS»")

        git(cartella, "checkout", "--quiet", "-b", "raccolta/2026-12-27", sha_base)
        scrivi(cartella, "README.md", "testo diverso\n")
        git(cartella, "add", "-A")
        git(cartella, "commit", "--quiet", "-m", "conflitto")
        sha_conflitto = git(cartella, "rev-parse", "HEAD")
        git(cartella, "checkout", "--quiet", "main")
        unione = oggetto_git.unisci(sha_main, sha_conflitto)
        verifica("git, una PR in conflitto con main: nessun albero e il file in conflitto nominato", unione.albero == "" and unione.conflitti == ["README.md"])
        api_conflitto = ApiFinta(sha_main, pr("raccolta/2026-12-27", sha=sha_conflitto, aperta="2026-12-27T05:20:00Z"), [commento(RAPPORTO_PULITO, quando="2026-12-29T05:10:00Z")], [push("2026-12-27T05:19:00Z", BOT, sha_conflitto, "branch_creation")])
        criteri, _ = vf.valuta_pr(api_conflitto, oggetto_git, REPO, 7, sha_main, ["dati/eventi.yaml", "dati/fisr_raccolta.json"], NOME_AGENTE)
        verifica("git, una PR in conflitto: il motivo dei controlli non rifatti nomina solo il conflitto, non i file non provati", criteri[-1].riuscito is None and criteri[-1].motivo == "non rifatti: non riuscito «Si unisce a main senza conflitti»")


def prove_riga_di_comando() -> None:
    risultato = vf.principale(["valuta", "--pr", "12; rm -rf /", "--account-agenti", NOME_AGENTE], api=object(), git=vf.Git(Path(".")))
    verifica("riga di comando: --pr che non è un numero ferma lo script con 1", risultato == 1)
    salvato = os.environ.pop("ACCOUNT_AGENTI", None)
    try:
        for nome, argomenti in (("senza l'account degli agenti", []), ("con un nome utente non valido", ["--account-agenti", "nome con spazi"]), ("con il nome del proprietario", ["--account-agenti", "AIBR3"]), ("con il nome del bot di Actions", ["--account-agenti", "github-actions[bot]"])):
            uscita = io.StringIO()
            with contextlib.redirect_stderr(uscita):
                risultato = vf.principale(["valuta", *argomenti], api=ApiChiamataVietata(), git=vf.Git(Path(".")))
            verifica(f"riga di comando, {nome}: si ferma con 1 prima di chiamare GitHub, senza ripetere il nome", risultato == 1 and "ERRORE" in uscita.getvalue() and "nome con spazi" not in uscita.getvalue())
        os.environ["ACCOUNT_AGENTI"] = "AIBR3"
        uscita = io.StringIO()
        with contextlib.redirect_stderr(uscita):
            risultato = vf.principale(["valuta"], api=ApiChiamataVietata(), git=vf.Git(Path(".")))
        verifica("riga di comando: il nome lo prende anche dalla variabile ACCOUNT_AGENTI (qui quello del proprietario, che lo ferma)", risultato == 1 and "proprietario" in uscita.getvalue())
    finally:
        os.environ.pop("ACCOUNT_AGENTI", None)
        if salvato is not None:
            os.environ["ACCOUNT_AGENTI"] = salvato


class ApiChiamataVietata:
    """Un'API che non deve mai essere chiamata: lo script deve fermarsi prima."""

    def chiama(self, metodo: str, percorso: str, dati: dict | None = None) -> object:
        raise AssertionError(f"chiamata inattesa: {metodo} {percorso}")


def main() -> int:
    prove_eccezioni_e_rami()
    prove_ramo_e_autore()
    prove_dubbi_e_tempi()
    prove_interventi()
    prove_testi_modificati()
    prove_dati()
    prove_commento()
    prove_con_git()
    prove_riga_di_comando()
    falliti = [nome for nome, riuscito in ESITI if not riuscito]
    print(f"\n{len(ESITI) - len(falliti)}/{len(ESITI)} prove passate")
    if falliti:
        print("Fallite:\n" + "\n".join(f"- {nome}" for nome in falliti))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
