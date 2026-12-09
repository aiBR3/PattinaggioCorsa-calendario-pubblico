#!/usr/bin/env python3
"""
segnala_guasti.py — avvisa il proprietario quando la raccolta, l'arricchimento, la rilettura, la scoperta, l'aggiornamento del registro delle società, la pubblicazione, il controllo giornaliero, il promemoria mensile o la valutazione della fusione non funzionano: una issue per tipo di guasto, assegnata a lui. Come funziona e perché: script/LEGGIMI.md, "Avvisi dei guasti".

Due comandi:
  segnala    apre la issue del tipo indicato, con le etichette `automatico` e `guasto: TIPO`, assegnata al proprietario; se una issue di quel tipo è già aperta, vi aggiunge un commento che lo nomina. Lo usano i job "avvisi" di raccolta.yml, societa.yml e pubblica.yml, controllo.yml quando il controllo stesso non finisce, promemoria.yml quando non riesce ad aprire la issue del mese, fusione.yml quando la valutazione non finisce e gli agenti quando un passo si blocca.
  controlla  guarda da fuori se raccolta e arricchimento hanno fatto il loro lavoro e segnala da sé ciò che non va: il workflow raccolta.yml non è attivo; nessuna raccolta a orario negli ultimi 8 giorni; l'ultima raccolta a orario è finita male; una PR di raccolta aperta da prima dell'ultimo martedì non ha commenti dell'agente da quel martedì. Lo lanciano gli agenti all'avvio e, ogni giorno, controllo.yml.

Una issue esterna non viene mai toccata: lo script considera sue solo le issue aperte dal bot di Actions, dal proprietario o da un collaboratore, e non legge il loro testo se non per cercare i propri segni `<!-- chiave: … -->`, che servono a non segnalare due volte lo stesso guasto (memoria di 30 giorni, aperte e chiuse). Ciò che arriva con --cosa viene ripulito: una riga sola, al massimo 300 caratteri, senza menzioni (la chiocciola diventa ＠) né marcatori HTML.

Parla con GitHub solo con `gh api` (REST): nelle attività pianificate GraphQL non funziona. Nel workflow l'autenticazione viene da GH_TOKEN. Usa solo la libreria standard.

Uso:
  python3 script/segnala_guasti.py segnala --tipo raccolta|arricchimento|rilettura|scoperta|societa|pubblicazione|controllo|promemoria|fusione --cosa "…" [--cosa "…"] [--url URL] [--chiave CHIAVE] [--scrivi]
  python3 script/segnala_guasti.py controlla [--scrivi]
Senza --scrivi legge da GitHub e stampa che cosa farebbe, senza scrivere nulla. Esce con 0 quando ha finito, anche se ha trovato guasti; con 1 quando non ha potuto fare il suo lavoro (ingressi non validi, gh assente, API che non risponde o risponde in una forma inattesa).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import quote

REPOSITORY_PREDEFINITO = "aiBR3/PattinaggioCorsa-calendario-pubblico"
ESPRESSIONE_REPOSITORY = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")

# Le etichette stanno solo qui: lo script le crea se mancano e non cambia quelle che esistono già (colore e descrizione si possono ritoccare su GitHub).
ETICHETTA_AUTOMATICO = "automatico"
DESCRIZIONE_DEI_TIPI = {
    "raccolta": "nella raccolta della domenica (`raccolta.yml`)",
    "arricchimento": "nell'arricchimento del martedì (`agenti/arricchimento.md`)",
    "rilettura": "nella rilettura del giovedì (`agenti/rilettura-mensile.md`)",
    "scoperta": "nella scoperta del 10 e del 25 del mese (`agenti/scoperta.md`)",
    "societa": "nell'aggiornamento del registro delle società (`societa.yml`)",
    "pubblicazione": "nella pubblicazione del calendario su GitHub Pages (`pubblica.yml`)",
    "controllo": "nel controllo giornaliero dei guasti (`controllo.yml`)",
    "promemoria": "nel promemoria mensile del proprietario (`promemoria.yml`)",
    "fusione": "nella valutazione della fusione delle PR automatiche (`fusione.yml`)",
}
ETICHETTE = {
    ETICHETTA_AUTOMATICO: ("ededed", "Aperta da un workflow o da un agente, mai da una persona"),
    "guasto: raccolta": ("b60205", "Guasto della raccolta della domenica (raccolta.yml)"),
    "guasto: arricchimento": ("b60205", "Guasto dell'arricchimento del martedì"),
    "guasto: rilettura": ("b60205", "Guasto della rilettura del giovedì"),
    "guasto: scoperta": ("b60205", "Guasto della scoperta del 10 e del 25 del mese"),
    "guasto: societa": ("b60205", "Guasto dell'aggiornamento del registro delle società (societa.yml)"),
    "guasto: pubblicazione": ("b60205", "Guasto della pubblicazione su GitHub Pages (pubblica.yml)"),
    "guasto: controllo": ("b60205", "Guasto del controllo giornaliero (controllo.yml)"),
    "guasto: promemoria": ("b60205", "Guasto del promemoria mensile (promemoria.yml)"),
    "guasto: fusione": ("b60205", "Guasto della valutazione della fusione delle PR automatiche (fusione.yml)"),
}

BOT_DI_ACTIONS = "github-actions[bot]"
ASSOCIAZIONI_FIDATE = {"OWNER", "COLLABORATOR"}
ASSOCIAZIONE_AGENTE = "COLLABORATOR"  # l'account secondario delle sessioni Claude è collaboratore del repository

LUNGHEZZA_MASSIMA_COSA = 300
MASSIMO_COSE = 10
LUNGHEZZA_MASSIMA_URL = 300
ESPRESSIONE_CHIAVE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
ESPRESSIONE_SEGNO_CHIAVE = re.compile(r"<!-- chiave: ([a-z0-9][a-z0-9-]{0,79}) -->")
GIORNI_MEMORIA_CHIAVI = 30

WORKFLOW_RACCOLTA = "raccolta.yml"
GIORNI_SENZA_RACCOLTA = 8  # la raccolta parte ogni domenica: dopo 8 giorni senza un'esecuzione a orario, una è saltata
ESITI_BUONI = {"success", "skipped", "neutral"}
MARTEDI = 1  # date.weekday()
ORA_VERIFICA_MARTEDI = time(12, 0, tzinfo=timezone.utc)  # da qui l'arricchimento del martedì (06:07 ora italiana) è finito da un pezzo
ORA_LIMITE_APERTURA = time(3, 0, tzinfo=timezone.utc)  # una PR di raccolta aperta prima di quest'ora del martedì andava lavorata quel giorno
PREFISSO_RAMO_RACCOLTA = "raccolta/"


class ErroreGuasti(Exception):
    """Un ingresso non valido o una risposta di GitHub inattesa: lo script si ferma e lo dice."""


@dataclass
class Guasto:
    tipo: str
    cose: list[str]
    url: str = ""
    chiave: str = ""


@dataclass
class Esito:
    righe: list[str] = field(default_factory=list)
    stampa: bool = True

    def scrivi(self, riga: str) -> None:
        self.righe.append(riga)
        if self.stampa:
            print(riga)


class ApiGitHub:
    """Chiamate REST con `gh api`. Il percorso è relativo (repos/…); il corpo, se c'è, passa in JSON dallo standard input."""

    def chiama(self, metodo: str, percorso: str, dati: dict | None = None) -> object:
        comando = ["gh", "api", "--method", metodo, "-H", "Accept: application/vnd.github+json", percorso]
        if dati is not None:
            comando += ["--input", "-"]
        try:
            esito = subprocess.run(comando, input=json.dumps(dati) if dati is not None else None, capture_output=True, text=True, timeout=60)
        except FileNotFoundError as errore:
            raise ErroreGuasti("non trovo il comando gh (GitHub CLI)") from errore
        except subprocess.TimeoutExpired as errore:
            raise ErroreGuasti(f"gh api {metodo} {percorso}: nessuna risposta in 60 secondi") from errore
        if esito.returncode != 0:
            dettaglio = " ".join((esito.stderr or esito.stdout or "").split())[:300]
            raise ErroreGuasti(f"gh api {metodo} {percorso} non è riuscito: {dettaglio or 'nessun dettaglio'}")
        testo = esito.stdout.strip()
        if not testo:
            return None
        try:
            return json.loads(testo)
        except json.JSONDecodeError as errore:
            raise ErroreGuasti(f"gh api {metodo} {percorso}: la risposta non è JSON") from errore


# ---------- controlli sugli ingressi ----------

def valida_repository(repository: str) -> str:
    if not ESPRESSIONE_REPOSITORY.match(repository or ""):
        raise ErroreGuasti(f"--repo non è nella forma proprietario/nome: {repository!r}")
    return repository


def valida_tipo(tipo: str) -> str:
    if tipo not in DESCRIZIONE_DEI_TIPI:
        raise ErroreGuasti(f"--tipo deve essere uno di {', '.join(DESCRIZIONE_DEI_TIPI)}: ricevuto {tipo!r}")
    return tipo


def valida_chiave(chiave: str) -> str:
    if chiave and not ESPRESSIONE_CHIAVE.match(chiave):
        raise ErroreGuasti(f"--chiave ammette solo minuscole, cifre e trattini (al massimo 80 caratteri): {chiave!r}")
    return chiave


def valida_url(url: str, repository: str) -> str:
    if not url:
        return ""
    prefisso = f"https://github.com/{repository}/".lower()
    if len(url) > LUNGHEZZA_MASSIMA_URL or not url.lower().startswith(prefisso) or any(carattere.isspace() for carattere in url) or any(segno in url for segno in "<>()[]\"'"):
        raise ErroreGuasti(f"--url deve essere un indirizzo di questo repository su GitHub ({prefisso}…), senza spazi né parentesi: {url[:100]!r}")
    return url


def pulisci_cosa(testo: str) -> str:
    """Una riga sola, senza caratteri di controllo, menzioni né marcatori HTML, al massimo LUNGHEZZA_MASSIMA_COSA caratteri."""
    if not isinstance(testo, str):
        raise ErroreGuasti("--cosa deve essere un testo")
    senza_controllo = "".join(" " if unicodedata.category(carattere).startswith("C") else carattere for carattere in testo)
    pulito = " ".join(senza_controllo.split())
    pulito = pulito.replace("<", "‹").replace(">", "›").replace("@", "＠")  # sostituzioni che si possono ripetere senza cambiare il risultato
    if not pulito:
        raise ErroreGuasti("--cosa è vuoto: scrivere che cosa non ha funzionato")
    if len(pulito) > LUNGHEZZA_MASSIMA_COSA:
        pulito = pulito[: LUNGHEZZA_MASSIMA_COSA - 1].rstrip() + "…"
    return pulito


def valida_cose(cose: list[str] | None) -> list[str]:
    if not cose:
        raise ErroreGuasti("manca --cosa: scrivere che cosa non ha funzionato")
    if len(cose) > MASSIMO_COSE:
        raise ErroreGuasti(f"troppe --cosa ({len(cose)}): al massimo {MASSIMO_COSE}")
    return [pulisci_cosa(cosa) for cosa in cose]


# ---------- letture da GitHub, con controllo della forma ----------

def lista_di_dizionari(risposta: object, che_cosa: str) -> list[dict]:
    if not isinstance(risposta, list) or not all(isinstance(elemento, dict) for elemento in risposta):
        raise ErroreGuasti(f"{che_cosa}: attesa una lista, la risposta di GitHub ha un'altra forma")
    return risposta


def dizionario(risposta: object, che_cosa: str) -> dict:
    if not isinstance(risposta, dict):
        raise ErroreGuasti(f"{che_cosa}: atteso un oggetto, la risposta di GitHub ha un'altra forma")
    return risposta


def istante(testo: object, che_cosa: str) -> datetime:
    if not isinstance(testo, str):
        raise ErroreGuasti(f"{che_cosa}: data mancante nella risposta di GitHub")
    try:
        valore = datetime.fromisoformat(testo.replace("Z", "+00:00"))
    except ValueError as errore:
        raise ErroreGuasti(f"{che_cosa}: data non valida nella risposta di GitHub: {testo!r}") from errore
    if valore.tzinfo is None:
        raise ErroreGuasti(f"{che_cosa}: data senza fuso orario nella risposta di GitHub: {testo!r}")
    return valore.astimezone(timezone.utc)


def autore_fidato(elemento: dict) -> bool:
    """Vero per una issue o un commento scritti dal bot di Actions, dal proprietario o da un collaboratore: mai per chi viene da fuori."""
    utente = elemento.get("user") if isinstance(elemento.get("user"), dict) else {}
    if utente.get("login") == BOT_DI_ACTIONS and utente.get("type") == "Bot":
        return True
    return elemento.get("author_association") in ASSOCIAZIONI_FIDATE


def nomi_delle_etichette(elemento: dict) -> set[str]:
    etichette = elemento.get("labels") if isinstance(elemento.get("labels"), list) else []
    return {etichetta.get("name") for etichetta in etichette if isinstance(etichetta, dict) and isinstance(etichetta.get("name"), str)}


def issue_aperta_del_tipo(api, repository: str, tipo: str) -> dict | None:
    etichette = quote(f"{ETICHETTA_AUTOMATICO},guasto: {tipo}", safe=",")
    risposta = api.chiama("GET", f"repos/{repository}/issues?state=open&labels={etichette}&sort=created&direction=asc&per_page=100")
    for elemento in lista_di_dizionari(risposta, "issue aperte"):
        if "pull_request" in elemento or not autore_fidato(elemento):
            continue
        if {ETICHETTA_AUTOMATICO, f"guasto: {tipo}"} <= nomi_delle_etichette(elemento) and isinstance(elemento.get("number"), int):
            return elemento
    return None


def chiavi_gia_segnalate(api, repository: str, adesso: datetime) -> set[str]:
    """I segni `<!-- chiave: … -->` nelle issue `automatico` (aperte e chiuse) toccate negli ultimi GIORNI_MEMORIA_CHIAVI giorni e nei loro commenti, solo se scritti da un autore fidato."""
    dal = (adesso - timedelta(days=GIORNI_MEMORIA_CHIAVI)).strftime("%Y-%m-%dT%H:%M:%SZ")
    risposta = api.chiama("GET", f"repos/{repository}/issues?state=all&labels={ETICHETTA_AUTOMATICO}&since={dal}&per_page=100")
    chiavi: set[str] = set()
    for elemento in lista_di_dizionari(risposta, "issue degli avvisi"):
        if "pull_request" in elemento or not autore_fidato(elemento) or not isinstance(elemento.get("number"), int):
            continue
        chiavi.update(ESPRESSIONE_SEGNO_CHIAVE.findall(str(elemento.get("body") or "")))
        commenti = api.chiama("GET", f"repos/{repository}/issues/{elemento['number']}/comments?since={dal}&per_page=100")
        for commento in lista_di_dizionari(commenti, f"commenti della issue #{elemento['number']}"):
            if autore_fidato(commento):
                chiavi.update(ESPRESSIONE_SEGNO_CHIAVE.findall(str(commento.get("body") or "")))
    return chiavi


def assicura_etichette(api, repository: str, scrivi: bool, esito: Esito) -> None:
    risposta = api.chiama("GET", f"repos/{repository}/labels?per_page=100")
    esistenti = {elemento.get("name") for elemento in lista_di_dizionari(risposta, "etichette")}
    for nome, (colore, descrizione) in ETICHETTE.items():
        if nome in esistenti:
            continue
        if scrivi:
            creata = dizionario(api.chiama("POST", f"repos/{repository}/labels", {"name": nome, "color": colore, "description": descrizione}), f"etichetta {nome}")
            if creata.get("name") != nome:
                raise ErroreGuasti(f"GitHub non ha confermato la creazione dell'etichetta {nome!r}")
            esito.scrivi(f"creata l'etichetta {nome!r}")
        else:
            esito.scrivi(f"a secco: creerei l'etichetta {nome!r}")


# ---------- segnala ----------

def riga_del_guasto(adesso: datetime, cose: list[str], url: str, chiave: str) -> str:
    riga = f"- **{adesso.strftime('%Y-%m-%d %H:%M')} UTC**: " + "; ".join(cose)
    if url:
        riga += f" ([dettagli]({url}))"
    if chiave:
        riga += f"\n<!-- chiave: {chiave} -->"
    return riga


def segnala(api, repository: str, guasto: Guasto, adesso: datetime, scrivi: bool, esito: Esito, chiavi_note: set[str] | None = None) -> str:
    """Apre o commenta la issue del tipo del guasto; restituisce in breve che cosa ha fatto. chiavi_note evita di rileggere le issue quando controlla segnala più guasti di fila."""
    tipo = valida_tipo(guasto.tipo)
    cose = valida_cose(guasto.cose)
    url = valida_url(guasto.url, repository)
    chiave = valida_chiave(guasto.chiave)
    if chiave:
        if chiavi_note is None:
            chiavi_note = chiavi_gia_segnalate(api, repository, adesso)
        if chiave in chiavi_note:
            esito.scrivi(f"già segnalato (chiave {chiave}): nessuna scrittura")
            return "già segnalato"
    proprietario = repository.split("/")[0]
    etichetta_tipo = f"guasto: {tipo}"
    riga = riga_del_guasto(adesso, cose, url, chiave)
    assicura_etichette(api, repository, scrivi, esito)
    aperta = issue_aperta_del_tipo(api, repository, tipo)
    if aperta is not None:
        numero = aperta["number"]
        corpo = f"@{proprietario} un altro guasto {DESCRIZIONE_DEI_TIPI[tipo]}:\n\n{riga}"
        if not scrivi:
            esito.scrivi(f"a secco: commenterei la issue #{numero} con: {' '.join(corpo.split())}")
            return "a secco"
        commento = dizionario(api.chiama("POST", f"repos/{repository}/issues/{numero}/comments", {"body": corpo}), "commento")
        if not isinstance(commento.get("id"), int):
            raise ErroreGuasti(f"GitHub non ha confermato il commento sulla issue #{numero}")
        if chiave and chiavi_note is not None:
            chiavi_note.add(chiave)
        esito.scrivi(f"commentata la issue #{numero} ({etichetta_tipo})")
        return "commentata"
    titolo = f"Guasto: {tipo}"
    corpo = (
        f"Avviso automatico di `script/segnala_guasti.py`: qualcosa non ha funzionato {DESCRIZIONE_DEI_TIPI[tipo]}.\n\n"
        f"{riga}\n\n"
        "I guasti successivi dello stesso tipo arrivano qui come commenti, finché la issue resta aperta. Chiudila quando hai guardato: il guasto successivo ne aprirà una nuova. Come funzionano questi avvisi: `script/LEGGIMI.md`, \"Avvisi dei guasti\"."
    )
    if not scrivi:
        esito.scrivi(f"a secco: aprirei la issue {titolo!r} con le etichette {ETICHETTA_AUTOMATICO!r} e {etichetta_tipo!r}, assegnata a {proprietario}: {' '.join(riga.split())}")
        return "a secco"
    creata = dizionario(api.chiama("POST", f"repos/{repository}/issues", {"title": titolo, "body": corpo, "labels": [ETICHETTA_AUTOMATICO, etichetta_tipo], "assignees": [proprietario]}), "issue nuova")
    if not isinstance(creata.get("number"), int):
        raise ErroreGuasti("GitHub non ha confermato l'apertura della issue")
    numero = creata["number"]
    if chiave and chiavi_note is not None:
        chiavi_note.add(chiave)
    esito.scrivi(f"aperta la issue #{numero} ({etichetta_tipo})")
    mancanti = {ETICHETTA_AUTOMATICO, etichetta_tipo} - nomi_delle_etichette(creata)
    if mancanti:
        esito.scrivi(f"ATTENZIONE: la issue #{numero} risulta senza le etichette {sorted(mancanti)}: il prossimo guasto non la ritroverà")
    assegnatari = {utente.get("login") for utente in (creata.get("assignees") or []) if isinstance(utente, dict)}
    if proprietario not in assegnatari:
        esito.scrivi(f"ATTENZIONE: la issue #{numero} non risulta assegnata a {proprietario}: la notifica potrebbe non arrivare")
    return "aperta"


# ---------- controlla ----------

def ultimo_martedi_verificabile(adesso: datetime) -> date:
    """L'ultimo martedì il cui arricchimento è già finito: alle ORA_VERIFICA_MARTEDI di quel giorno o prima di adesso."""
    giorno = adesso.date()
    while giorno.weekday() != MARTEDI or datetime.combine(giorno, ORA_VERIFICA_MARTEDI) > adesso:
        giorno -= timedelta(days=1)
    return giorno


def settimana(adesso: datetime) -> str:
    anno, numero, _ = adesso.isocalendar()
    return f"{anno}w{numero:02d}"


def guasti_della_raccolta(api, repository: str, adesso: datetime, esito: Esito) -> list[Guasto]:
    pagina_actions = f"https://github.com/{repository}/actions/workflows/{WORKFLOW_RACCOLTA}"
    workflow = dizionario(api.chiama("GET", f"repos/{repository}/actions/workflows/{WORKFLOW_RACCOLTA}"), "workflow della raccolta")
    stato = workflow.get("state")
    if not isinstance(stato, str) or not stato:
        raise ErroreGuasti("workflow della raccolta: stato mancante nella risposta di GitHub")
    if stato != "active":
        esito.scrivi(f"GUASTO — il workflow {WORKFLOW_RACCOLTA} non è attivo (stato {stato})")
        return [Guasto("raccolta", [f"il workflow {WORKFLOW_RACCOLTA} non è attivo (stato `{stato}`): le raccolte a orario non partono finché non lo si riattiva dalla sua pagina in Actions (Enable workflow)"], pagina_actions, f"raccolta-workflow-{settimana(adesso)}")]
    esito.scrivi(f"ok — il workflow {WORKFLOW_RACCOLTA} è attivo")
    risposta = dizionario(api.chiama("GET", f"repos/{repository}/actions/workflows/{WORKFLOW_RACCOLTA}/runs?event=schedule&per_page=10"), "esecuzioni della raccolta")
    esecuzioni = lista_di_dizionari(risposta.get("workflow_runs"), "esecuzioni della raccolta")
    esecuzioni = sorted(esecuzioni, key=lambda esecuzione: istante(esecuzione.get("created_at"), "esecuzione della raccolta"), reverse=True)
    ultima = esecuzioni[0] if esecuzioni else None
    if ultima is None or istante(ultima.get("created_at"), "esecuzione della raccolta") < adesso - timedelta(days=GIORNI_SENZA_RACCOLTA):
        quando = istante(ultima.get("created_at"), "esecuzione della raccolta").date().isoformat() if ultima else "nessuna"
        esito.scrivi(f"GUASTO — nessuna raccolta a orario negli ultimi {GIORNI_SENZA_RACCOLTA} giorni (l'ultima: {quando})")
        return [Guasto("raccolta", [f"nessuna raccolta a orario negli ultimi {GIORNI_SENZA_RACCOLTA} giorni (l'ultima: {quando}): GitHub può averla lasciata cadere; si può lanciare a mano dalla pagina del workflow in Actions (Run workflow)"], pagina_actions, f"raccolta-assente-{settimana(adesso)}")]
    quando = istante(ultima.get("created_at"), "esecuzione della raccolta").date().isoformat()
    if not isinstance(ultima.get("id"), int):
        raise ErroreGuasti("esecuzione della raccolta: numero mancante nella risposta di GitHub")
    if ultima.get("status") != "completed":
        esito.scrivi(f"ok — la raccolta a orario del {quando} è ancora in corso ({ultima.get('status')})")
        return []
    conclusione = ultima.get("conclusion")
    if conclusione in ESITI_BUONI:
        esito.scrivi(f"ok — la raccolta a orario del {quando} è finita con esito {conclusione}")
        return []
    esito.scrivi(f"GUASTO — la raccolta a orario del {quando} è finita con esito {conclusione}")
    url = str(ultima.get("html_url") or pagina_actions)
    return [Guasto("raccolta", [f"la raccolta a orario del {quando} è finita con esito `{conclusione}`"], url, f"esecuzione-{ultima['id']}")]


def guasti_dell_arricchimento(api, repository: str, adesso: datetime, esito: Esito) -> list[Guasto]:
    martedi = ultimo_martedi_verificabile(adesso)
    inizio_martedi = datetime.combine(martedi, time(0, 0, tzinfo=timezone.utc))
    limite_apertura = datetime.combine(martedi, ORA_LIMITE_APERTURA)
    guasti: list[Guasto] = []
    da_controllare = 0
    for richiesta in lista_di_dizionari(api.chiama("GET", f"repos/{repository}/pulls?state=open&per_page=100"), "PR aperte"):
        ramo = (richiesta.get("head") or {}).get("ref") if isinstance(richiesta.get("head"), dict) else None
        if not isinstance(ramo, str) or not ramo.startswith(PREFISSO_RAMO_RACCOLTA):
            continue
        numero = richiesta.get("number")
        if not isinstance(numero, int):
            raise ErroreGuasti("PR aperte: numero mancante nella risposta di GitHub")
        aperta_il = istante(richiesta.get("created_at"), f"PR #{numero}")
        if aperta_il >= limite_apertura:
            continue
        da_controllare += 1
        commenti = lista_di_dizionari(api.chiama("GET", f"repos/{repository}/issues/{numero}/comments?since={inizio_martedi.strftime('%Y-%m-%dT%H:%M:%SZ')}&per_page=100"), f"commenti della PR #{numero}")
        dell_agente = [commento for commento in commenti if commento.get("author_association") == ASSOCIAZIONE_AGENTE and istante(commento.get("created_at"), f"commento della PR #{numero}") >= inizio_martedi]
        if dell_agente:
            esito.scrivi(f"ok — la PR di raccolta #{numero} ha un commento dell'agente da martedì {martedi.isoformat()}")
            continue
        esito.scrivi(f"GUASTO — la PR di raccolta #{numero} non ha commenti dell'agente da martedì {martedi.isoformat()}")
        url = str(richiesta.get("html_url") or f"https://github.com/{repository}/pull/{numero}")
        guasti.append(Guasto("arricchimento", [f"la PR di raccolta #{numero}, aperta il {aperta_il.date().isoformat()}, non ha commenti dell'agente da martedì {martedi.isoformat()}: l'arricchimento di quel giorno non l'ha lavorata (l'esito è nella pagina dell'attività pianificata)"], url, f"arricchimento-pr{numero}-{martedi.isoformat()}"))
    if da_controllare == 0:
        esito.scrivi(f"ok — nessuna PR di raccolta aperta da prima di martedì {martedi.isoformat()}")
    return guasti


def controlla(api, repository: str, adesso: datetime, scrivi: bool, esito: Esito) -> list[Guasto]:
    guasti = guasti_della_raccolta(api, repository, adesso, esito) + guasti_dell_arricchimento(api, repository, adesso, esito)
    if guasti:
        chiavi_note = chiavi_gia_segnalate(api, repository, adesso)
        for guasto in guasti:
            segnala(api, repository, guasto, adesso, scrivi, esito, chiavi_note)
    esito.scrivi(f"Controllo finito: {len(guasti)} guasti trovati" + ("" if scrivi or not guasti else " (a secco: nessuna scrittura)"))
    return guasti


# ---------- riga di comando ----------

def principale(argomenti: list[str] | None = None, api=None, adesso: datetime | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Avvisi dei guasti di raccolta, arricchimento, rilettura, scoperta, registro delle società, pubblicazione, controllo giornaliero, promemoria mensile e valutazione della fusione: una issue per tipo, assegnata al proprietario")
    modi = analizzatore.add_subparsers(dest="modo", required=True)
    modo_segnala = modi.add_parser("segnala", help="apre o commenta la issue di un tipo di guasto")
    modo_segnala.add_argument("--tipo", required=True, help=", ".join(DESCRIZIONE_DEI_TIPI))
    modo_segnala.add_argument("--cosa", action="append", help="che cosa non ha funzionato, in una riga, senza dati di persone (ripetibile)")
    modo_segnala.add_argument("--url", default="", help="indirizzo di questo repository su GitHub con i dettagli (esecuzione, PR)")
    modo_segnala.add_argument("--chiave", default="", help="identifica il guasto: se è già stata segnalata negli ultimi 30 giorni non si scrive nulla")
    modo_controlla = modi.add_parser("controlla", help="controlla raccolta e arricchimento e segnala ciò che non va")
    for modo in (modo_segnala, modo_controlla):
        modo.add_argument("--repo", default=REPOSITORY_PREDEFINITO)
        modo.add_argument("--scrivi", action="store_true", help="scrive su GitHub (senza: legge e stampa che cosa farebbe)")
    opzioni = analizzatore.parse_args(argomenti)
    adesso = adesso or datetime.now(timezone.utc)
    esito = Esito()
    try:
        repository = valida_repository(opzioni.repo)
        if opzioni.modo == "segnala":
            guasto = Guasto(valida_tipo(opzioni.tipo), valida_cose(opzioni.cosa), valida_url(opzioni.url, repository), valida_chiave(opzioni.chiave))
            segnala(api or ApiGitHub(), repository, guasto, adesso, opzioni.scrivi, esito)
        else:
            controlla(api or ApiGitHub(), repository, adesso, opzioni.scrivi, esito)
    except ErroreGuasti as errore:
        print(f"ERRORE: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principale())
