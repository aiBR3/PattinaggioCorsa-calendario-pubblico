#!/usr/bin/env python3
"""
segnala_guasti.py — avvisa il proprietario quando la raccolta, l'arricchimento, la rilettura, la scoperta, l'aggiornamento del registro delle società, la pubblicazione, il controllo giornaliero, il promemoria mensile o la valutazione della fusione non funzionano: una issue per tipo di guasto, assegnata a lui. Come funziona e perché: script/LEGGIMI.md, "Avvisi dei guasti".

Quattro comandi:
  segnala         apre la issue del tipo indicato, con le etichette `automatico` e `guasto: TIPO`, assegnata al proprietario; se una issue di quel tipo è già aperta, vi aggiunge un commento che lo nomina. Lo usano i job "avvisi" di raccolta.yml, societa.yml e pubblica.yml, controllo.yml quando il controllo stesso non finisce, promemoria.yml quando non riesce ad aprire la issue del mese, fusione.yml quando la valutazione non finisce e gli agenti quando un passo si blocca.
  controlla       guarda da fuori se raccolta, arricchimento, rilettura e scoperta hanno fatto il loro lavoro e segnala da sé ciò che non va: il workflow raccolta.yml non è attivo; nessuna raccolta a orario negli ultimi 8 giorni; l'ultima raccolta a orario è finita male; una PR di raccolta aperta da prima dell'ultimo martedì non ha commenti dell'agente da quel martedì; manca l'esito dell'ultimo giorno previsto di un'attività pianificata. Lo lanciano gli agenti all'avvio e, ogni giorno, controllo.yml.
  esito           registra l'esito di un'attività pianificata avviando esito.yml, con il tipo, il giorno, com'è finita e una riga di riassunto nel titolo dell'esecuzione. Lo usano gli agenti alla fine, anche quando si fermano prima.
  riassumi-esito  controlla i dati di un esito e ne stampa il riassunto in Markdown, senza chiamare GitHub. Lo usa esito.yml.

Una issue esterna non viene mai toccata: lo script considera sue solo le issue aperte dal bot di Actions, dal proprietario o da un collaboratore, e non legge il loro testo se non per cercare i propri segni `<!-- chiave: … -->`, che servono a non segnalare due volte lo stesso guasto (memoria di 30 giorni, aperte e chiuse). Ciò che arriva con --cosa e con --riga viene ripulito: una riga sola, al massimo 300 caratteri (200 per --riga), senza menzioni (la chiocciola diventa ＠) né marcatori HTML.

Parla con GitHub solo con `gh api` (REST): nelle attività pianificate GraphQL non funziona. Nel workflow l'autenticazione viene da GH_TOKEN. Usa solo la libreria standard.

Uso:
  python3 script/segnala_guasti.py segnala --tipo raccolta|arricchimento|rilettura|scoperta|societa|pubblicazione|controllo|promemoria|fusione --cosa "…" [--cosa "…"] [--url URL] [--chiave CHIAVE] [--scrivi]
  python3 script/segnala_guasti.py controlla [--scrivi]
  python3 script/segnala_guasti.py esito --tipo arricchimento|rilettura|scoperta --esito completata|"nessun giro"|bloccata --riga "…" [--scrivi]
  python3 script/segnala_guasti.py riassumi-esito --tipo … --data AAAA-MM-GG --esito … --riga "…"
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
GIOVEDI = 3  # date.weekday()
ORA_VERIFICA = time(12, 0, tzinfo=timezone.utc)  # da qui le attività pianificate del mattino (orari in agenti/attivita-pianificata.md) sono finite da un pezzo
ORA_LIMITE_APERTURA = time(3, 0, tzinfo=timezone.utc)  # una PR di raccolta aperta prima di quest'ora del martedì andava lavorata quel giorno
PREFISSO_RAMO_RACCOLTA = "raccolta/"
RAMO_PRINCIPALE = "main"

# Esito delle attività pianificate: i nomi e i valori stanno solo qui; esito.yml li ripete nelle sue scelte e prove_segnala_guasti.py controlla che coincidano.
WORKFLOW_ESITI = "esito.yml"
ATTIVITA_CON_ESITO = {
    "arricchimento": "dell'arricchimento",
    "rilettura": "della rilettura",
    "scoperta": "della scoperta",
}
# I giorni in cui partono (funzione giorno_previsto): se in agenti/attivita-pianificata.md cambia il giorno di un'attività, cambia anche qui.
GIORNI_DEL_MESE_DELLA_SCOPERTA = (10, 25)
ESITI_DELLE_ATTIVITA = ("completata", "nessun giro", "bloccata")
LUNGHEZZA_MASSIMA_RIGA_ESITO = 200
MODELLO_TITOLO_ESITO = "{tipo} del {data} — {esito}: {riga}"
ESPRESSIONE_TITOLO_ESITO = re.compile("^(" + "|".join(map(re.escape, ATTIVITA_CON_ESITO)) + r") del (\d{4}-\d{2}-\d{2}) — (" + "|".join(map(re.escape, ESITI_DELLE_ATTIVITA)) + ")(?:: |$)")
ESPRESSIONE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


def pulisci_riga(testo: object, opzione: str, lunghezza_massima: int, se_vuota: str) -> str:
    """Una riga sola, senza caratteri di controllo, menzioni né marcatori HTML, al massimo lunghezza_massima caratteri."""
    if not isinstance(testo, str):
        raise ErroreGuasti(f"{opzione} deve essere un testo")
    senza_controllo = "".join(" " if unicodedata.category(carattere).startswith("C") else carattere for carattere in testo)
    pulito = " ".join(senza_controllo.split())
    pulito = pulito.replace("<", "‹").replace(">", "›").replace("@", "＠")  # sostituzioni che si possono ripetere senza cambiare il risultato
    if not pulito:
        raise ErroreGuasti(se_vuota)
    if len(pulito) > lunghezza_massima:
        pulito = pulito[: lunghezza_massima - 1].rstrip() + "…"
    return pulito


def pulisci_cosa(testo: str) -> str:
    return pulisci_riga(testo, "--cosa", LUNGHEZZA_MASSIMA_COSA, "--cosa è vuoto: scrivere che cosa non ha funzionato")


def pulisci_riga_esito(testo: str) -> str:
    return pulisci_riga(testo, "--riga", LUNGHEZZA_MASSIMA_RIGA_ESITO, "--riga è vuota: scrivere i numeri e il link alla PR, oppure dove si è fermata l'attività")


def valida_attivita(tipo: str) -> str:
    if tipo not in ATTIVITA_CON_ESITO:
        raise ErroreGuasti(f"--tipo deve essere una di {', '.join(ATTIVITA_CON_ESITO)}: ricevuto {tipo!r}")
    return tipo


def valida_esito_attivita(valore: str) -> str:
    if valore not in ESITI_DELLE_ATTIVITA:
        raise ErroreGuasti(f"--esito deve essere uno di {', '.join(ESITI_DELLE_ATTIVITA)}: ricevuto {valore!r}")
    return valore


def valida_data(testo: str) -> date:
    if not isinstance(testo, str) or not ESPRESSIONE_DATA.match(testo):
        raise ErroreGuasti(f"--data deve essere nella forma AAAA-MM-GG: ricevuto {testo!r}")
    try:
        return date.fromisoformat(testo)
    except ValueError as errore:
        raise ErroreGuasti(f"--data non è un giorno del calendario: {testo!r}") from errore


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

def giorno_previsto(tipo: str, giorno: date) -> bool:
    """Vero se l'attività pianificata del tipo parte quel giorno (agenti/attivita-pianificata.md): l'arricchimento il martedì, la rilettura il giovedì (anche nelle settimane senza giro), la scoperta il 10 e il 25."""
    if tipo == "arricchimento":
        return giorno.weekday() == MARTEDI
    if tipo == "rilettura":
        return giorno.weekday() == GIOVEDI
    if tipo == "scoperta":
        return giorno.day in GIORNI_DEL_MESE_DELLA_SCOPERTA
    raise ErroreGuasti(f"attività senza giorni previsti: {tipo!r}")


def ultimo_giorno_verificabile(adesso: datetime, tipo: str) -> date:
    """L'ultimo giorno previsto per l'attività del tipo che è già finito: alle ORA_VERIFICA di quel giorno o prima di adesso."""
    giorno = adesso.date()
    while not giorno_previsto(tipo, giorno) or datetime.combine(giorno, ORA_VERIFICA) > adesso:
        giorno -= timedelta(days=1)
    return giorno


def ultimo_martedi_verificabile(adesso: datetime) -> date:
    """L'ultimo martedì il cui arricchimento è già finito: alle ORA_VERIFICA di quel giorno o prima di adesso."""
    return ultimo_giorno_verificabile(adesso, "arricchimento")


def chiave_esito(tipo: str, giorno: date) -> str:
    return f"esito-{tipo}-{giorno.isoformat()}"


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


def guasti_dell_arricchimento(api, repository: str, adesso: datetime, esito: Esito, esito_mancante: bool = False) -> list[Guasto]:
    """Le PR di raccolta non lavorate dall'ultimo arricchimento. Con esito_mancante (manca anche l'esito di quel martedì) non danno un secondo avviso: è lo stesso guasto."""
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
        if esito_mancante:
            esito.scrivi(f"nota — la PR di raccolta #{numero} non ha commenti dell'agente da martedì {martedi.isoformat()}: rientra nell'esito mancante dell'arricchimento di quel giorno, nessun secondo avviso")
            continue
        esito.scrivi(f"GUASTO — la PR di raccolta #{numero} non ha commenti dell'agente da martedì {martedi.isoformat()}")
        url = str(richiesta.get("html_url") or f"https://github.com/{repository}/pull/{numero}")
        guasti.append(Guasto("arricchimento", [f"la PR di raccolta #{numero}, aperta il {aperta_il.date().isoformat()}, non ha commenti dell'agente da martedì {martedi.isoformat()}: l'arricchimento di quel giorno non l'ha lavorata (l'esito è nella pagina dell'attività pianificata)"], url, f"arricchimento-pr{numero}-{martedi.isoformat()}"))
    if da_controllare == 0:
        esito.scrivi(f"ok — nessuna PR di raccolta aperta da prima di martedì {martedi.isoformat()}")
    return guasti


def guasti_delle_attivita(api, repository: str, adesso: datetime, esito: Esito) -> list[Guasto]:
    """Per ogni attività pianificata, l'esito dell'ultimo giorno previsto già finito: ci vuole un'esecuzione riuscita di esito.yml, avviata da main, con il titolo di quel tipo e di quel giorno. I giorni fino a quello in cui esito.yml è arrivato su main non si controllano: allora gli agenti non registravano ancora l'esito."""
    pagina_actions = f"https://github.com/{repository}/actions/workflows/{WORKFLOW_ESITI}"
    workflow = dizionario(api.chiama("GET", f"repos/{repository}/actions/workflows/{WORKFLOW_ESITI}"), "workflow degli esiti")
    stato = workflow.get("state")
    if not isinstance(stato, str) or not stato:
        raise ErroreGuasti("workflow degli esiti: stato mancante nella risposta di GitHub")
    nato_il = istante(workflow.get("created_at"), "workflow degli esiti").date()
    da_controllare: dict[str, date] = {}
    for tipo, nome in ATTIVITA_CON_ESITO.items():
        giorno = ultimo_giorno_verificabile(adesso, tipo)
        if giorno <= nato_il:
            esito.scrivi(f"ok — esito {nome} del {giorno.isoformat()}: non si controlla, {WORKFLOW_ESITI} è arrivato su main il {nato_il.isoformat()}")
            continue
        da_controllare[tipo] = giorno
    if not da_controllare:
        return []
    dal = min(da_controllare.values()).isoformat()
    risposta = dizionario(api.chiama("GET", f"repos/{repository}/actions/workflows/{WORKFLOW_ESITI}/runs?event=workflow_dispatch&branch={RAMO_PRINCIPALE}&created={quote('>=' + dal, safe='')}&per_page=100"), "esecuzioni degli esiti")
    trovate: dict[tuple[str, date], list[tuple[datetime, str, dict]]] = {}
    for esecuzione in lista_di_dizionari(risposta.get("workflow_runs"), "esecuzioni degli esiti"):
        titolo = esecuzione.get("display_title")
        if esecuzione.get("event") != "workflow_dispatch" or esecuzione.get("head_branch") != RAMO_PRINCIPALE or not isinstance(titolo, str):
            continue
        corrisponde = ESPRESSIONE_TITOLO_ESITO.match(titolo)
        if not corrisponde:
            continue
        try:
            giorno = date.fromisoformat(corrisponde[2])
        except ValueError:
            continue
        trovate.setdefault((corrisponde[1], giorno), []).append((istante(esecuzione.get("created_at"), "esecuzione degli esiti"), corrisponde[3], esecuzione))
    guasti: list[Guasto] = []
    for tipo, giorno in da_controllare.items():
        nome = f"{ATTIVITA_CON_ESITO[tipo]} del {giorno.isoformat()}"
        elenco = sorted(trovate.get((tipo, giorno), []), key=lambda trovata: trovata[0], reverse=True)
        riuscite = [trovata for trovata in elenco if trovata[2].get("status") == "completed" and trovata[2].get("conclusion") == "success"]
        if riuscite:
            com_e_finita = riuscite[0][1]
            esito.scrivi(f"ok — esito {nome}: {com_e_finita}" + (" (il guasto l'ha già segnalato l'agente)" if com_e_finita == "bloccata" else ""))
            continue
        if any(trovata[2].get("status") != "completed" for trovata in elenco):
            esito.scrivi(f"ok — esito {nome}: l'esecuzione di {WORKFLOW_ESITI} è ancora in corso")
            continue
        if elenco:
            ultima = elenco[0][2]
            cosa = f"l'esito {nome} è arrivato, ma l'esecuzione di {WORKFLOW_ESITI} è finita con esito `{ultima.get('conclusion')}`: il motivo è nell'esecuzione"
            url = str(ultima.get("html_url") or pagina_actions)
        else:
            cosa = f"nessun esito {nome} in {WORKFLOW_ESITI}: l'attività pianificata non è partita o si è fermata prima della fine (che cosa è successo lo dice la pagina dell'attività)"
            url = pagina_actions
        if stato != "active":
            cosa += f"; il workflow {WORKFLOW_ESITI} non è attivo (stato `{stato}`): va riattivato dalla sua pagina in Actions (Enable workflow)"
        esito.scrivi(f"GUASTO — {cosa}")
        guasti.append(Guasto(tipo, [cosa], url, chiave_esito(tipo, giorno)))
    return guasti


def controlla(api, repository: str, adesso: datetime, scrivi: bool, esito: Esito) -> list[Guasto]:
    guasti_raccolta = guasti_della_raccolta(api, repository, adesso, esito)
    guasti_esiti = guasti_delle_attivita(api, repository, adesso, esito)
    chiave_martedi = chiave_esito("arricchimento", ultimo_martedi_verificabile(adesso))
    esito_mancante = any(guasto.chiave == chiave_martedi for guasto in guasti_esiti)
    guasti = guasti_raccolta + guasti_dell_arricchimento(api, repository, adesso, esito, esito_mancante) + guasti_esiti
    if guasti:
        chiavi_note = chiavi_gia_segnalate(api, repository, adesso)
        for guasto in guasti:
            segnala(api, repository, guasto, adesso, scrivi, esito, chiavi_note)
    esito.scrivi(f"Controllo finito: {len(guasti)} guasti trovati" + ("" if scrivi or not guasti else " (a secco: nessuna scrittura)"))
    return guasti


# ---------- esito delle attività pianificate ----------

def titolo_dell_esito(tipo: str, giorno: date, com_e_finita: str, riga: str) -> str:
    return MODELLO_TITOLO_ESITO.format(tipo=tipo, data=giorno.isoformat(), esito=com_e_finita, riga=riga)


def registra_esito(api, repository: str, tipo: str, com_e_finita: str, riga: str, adesso: datetime, scrivi: bool, esito: Esito) -> str:
    """Avvia esito.yml da main con i dati dell'esito di oggi (UTC); restituisce in breve che cosa ha fatto. Che l'esecuzione sia andata bene lo controlla poi `controlla`."""
    tipo = valida_attivita(tipo)
    com_e_finita = valida_esito_attivita(com_e_finita)
    riga = pulisci_riga_esito(riga)
    giorno = adesso.astimezone(timezone.utc).date()
    titolo = titolo_dell_esito(tipo, giorno, com_e_finita, riga)
    if not scrivi:
        esito.scrivi(f"a secco: avvierei {WORKFLOW_ESITI} con il titolo «{titolo}»")
        return "a secco"
    dati = {"ref": RAMO_PRINCIPALE, "inputs": {"tipo": tipo, "data": giorno.isoformat(), "esito": com_e_finita, "riga": riga}}
    risposta = api.chiama("POST", f"repos/{repository}/actions/workflows/{WORKFLOW_ESITI}/dispatches", dati)
    if risposta is not None and not isinstance(risposta, dict):
        raise ErroreGuasti(f"avvio di {WORKFLOW_ESITI}: la risposta di GitHub ha una forma inattesa")
    esito.scrivi(f"registrato l'esito: «{titolo}»")
    return "registrato"


def riassunto_dell_esito(tipo: str, data: str, com_e_finita: str, riga: str) -> str:
    """Il riassunto in Markdown che esito.yml scrive nella pagina dell'esecuzione, dopo aver controllato i dati ricevuti."""
    tipo = valida_attivita(tipo)
    giorno = valida_data(data)
    com_e_finita = valida_esito_attivita(com_e_finita)
    riga = pulisci_riga_esito(riga)
    return f"### Esito {ATTIVITA_CON_ESITO[tipo]} del {giorno.isoformat()}\n\n- com'è finita: {com_e_finita}\n- {riga}"


# ---------- riga di comando ----------

def principale(argomenti: list[str] | None = None, api=None, adesso: datetime | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Avvisi dei guasti di raccolta, arricchimento, rilettura, scoperta, registro delle società, pubblicazione, controllo giornaliero, promemoria mensile e valutazione della fusione: una issue per tipo, assegnata al proprietario; esito delle attività pianificate")
    modi = analizzatore.add_subparsers(dest="modo", required=True)
    modo_segnala = modi.add_parser("segnala", help="apre o commenta la issue di un tipo di guasto")
    modo_segnala.add_argument("--tipo", required=True, help=", ".join(DESCRIZIONE_DEI_TIPI))
    modo_segnala.add_argument("--cosa", action="append", help="che cosa non ha funzionato, in una riga, senza dati di persone (ripetibile)")
    modo_segnala.add_argument("--url", default="", help="indirizzo di questo repository su GitHub con i dettagli (esecuzione, PR)")
    modo_segnala.add_argument("--chiave", default="", help="identifica il guasto: se è già stata segnalata negli ultimi 30 giorni non si scrive nulla")
    modo_controlla = modi.add_parser("controlla", help="controlla raccolta, arricchimento, rilettura e scoperta e segnala ciò che non va")
    modo_esito = modi.add_parser("esito", help=f"registra l'esito di oggi di un'attività pianificata avviando {WORKFLOW_ESITI}")
    modo_riassumi = modi.add_parser("riassumi-esito", help=f"controlla i dati di un esito e ne stampa il riassunto in Markdown (lo usa {WORKFLOW_ESITI}); non chiama GitHub")
    for modo in (modo_esito, modo_riassumi):
        modo.add_argument("--tipo", required=True, help=", ".join(ATTIVITA_CON_ESITO))
        modo.add_argument("--esito", required=True, help=", ".join(ESITI_DELLE_ATTIVITA))
        modo.add_argument("--riga", required=True, help=f"in una riga, al massimo {LUNGHEZZA_MASSIMA_RIGA_ESITO} caratteri: i numeri e il link alla PR, oppure dove si è fermata; senza dati di persone")
    modo_riassumi.add_argument("--data", required=True, help="giorno dell'esecuzione, AAAA-MM-GG")
    for modo in (modo_segnala, modo_controlla, modo_esito):
        modo.add_argument("--repo", default=REPOSITORY_PREDEFINITO)
        modo.add_argument("--scrivi", action="store_true", help="scrive su GitHub (senza: legge e stampa che cosa farebbe)")
    opzioni = analizzatore.parse_args(argomenti)
    adesso = adesso or datetime.now(timezone.utc)
    esito = Esito()
    try:
        if opzioni.modo == "riassumi-esito":
            print(riassunto_dell_esito(opzioni.tipo, opzioni.data, opzioni.esito, opzioni.riga))
            return 0
        repository = valida_repository(opzioni.repo)
        if opzioni.modo == "segnala":
            guasto = Guasto(valida_tipo(opzioni.tipo), valida_cose(opzioni.cosa), valida_url(opzioni.url, repository), valida_chiave(opzioni.chiave))
            segnala(api or ApiGitHub(), repository, guasto, adesso, opzioni.scrivi, esito)
        elif opzioni.modo == "esito":
            registra_esito(api or ApiGitHub(), repository, opzioni.tipo, opzioni.esito, opzioni.riga, adesso, opzioni.scrivi, esito)
        else:
            controlla(api or ApiGitHub(), repository, adesso, opzioni.scrivi, esito)
    except ErroreGuasti as errore:
        print(f"ERRORE: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principale())
