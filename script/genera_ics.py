#!/usr/bin/env python3
"""
genera_ics.py — genera calendario.ics e index.html a partire da dati/eventi.yaml.

Uso:
    python3 script/genera_ics.py --ingresso dati/eventi.yaml --uscita uscita [--url-base https://aibr3.github.io/PattinaggioCorsa-calendario-pubblico] [--oggi AAAA-MM-GG]

Cosa fa, nell'ordine:
  1. legge il file YAML e lo valida campo per campo; al primo gruppo di errori si ferma e li elenca tutti, con l'id dell'evento e il campo sbagliato;
  2. costruisce il calendario: non vengono pubblicati gli eventi con stato "escluso" e quelli finiti da più di MESI_DI_PERMANENZA mesi (restano in eventi.yaml), tutti gli altri sì (con un prefisso nel titolo se lo stato non è "confermato" o "annunciato");
  3. scrive calendario.ics e index.html nella cartella di uscita (il testo della pagina viene da pagina_web/modello_index.html) e vi copia gli altri file di pagina_web/ (stile.css…);
  4. rilegge il file .ics appena scritto e verifica che contenga esattamente gli eventi attesi, con le proprietà obbligatorie, righe conformi, la descrizione e i link calcolati dai dati e nessun avviso (VALARM).

Le gare federali (lista FISR, regolamento di gara o comunicato tra gli indirizzi) hanno accanto alla scadenza delle iscrizioni la frase "tramite società di appartenenza". I link di un evento: nella descrizione, in fondo, [URL] (la pagina dell'organizzatore) e [Regolamento FISR] (il regolamento di gara su fisr.info, preso da url_ufficiale o dalle fonti), ciascuno solo se c'è; nella proprietà URL e sul nome nella tabella della pagina un solo link, quello principale (url_ufficiale, altrimenti url_iscrizione).

Esce con codice 0 solo se tutto è andato bene; altrimenti 1 (errori nei dati o nell'uscita) o 2 (errori di uso o di sistema).
"""

from __future__ import annotations

import argparse
import calendar
import html
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

try:
    import yaml
    from icalendar import Calendar, Event
except ImportError as errore:  # pragma: no cover
    sys.exit(f"Manca una dipendenza ({errore}). Installa: pip install -r script/requisiti.txt")

# ---------------------------------------------------------------------------
# Regole del dominio (devono coincidere con lo schema di dati/eventi.yaml in dati/LEGGIMI.md e con il perimetro in CLAUDE.md)
# ---------------------------------------------------------------------------

PAESI_AMMESSI = {"IT", "CH", "ES", "PT", "FR", "AT", "DE", "SI"}
TIPI_AMMESSI = {"gara", "pattinata"}
CATEGORIE_AMMESSE = {"master", "amatori"}
STATI_AMMESSI = {
    "da_verificare",
    "annunciato",
    "confermato",
    "rinviato",
    "annullato",
    "non_autorizzato",
    "escluso",
}
STATI_NON_PUBBLICATI = {"escluso"}
MESI_DI_PERMANENZA = 16   # per quanti mesi dopo data_fine un evento resta nel calendario e nella pagina; in eventi.yaml resta sempre
# Prefisso nel titolo per gli stati che il lettore deve notare subito.
PREFISSO_TITOLO = {
    "da_verificare": "[da verificare] ",
    "non_autorizzato": "[non ancora autorizzata] ",
    "rinviato": "[RINVIATA] ",
    "annullato": "[ANNULLATA] ",
}
PAESE_SENZA_BANDIERA = "IT"
# STATUS iCalendar. Per "annullato" non usiamo CANCELLED perché alcune app nascondono gli eventi cancellati: meglio il prefisso visibile nel titolo.
STATUS_ICAL = {
    "confermato": "CONFIRMED",
    "annunciato": "TENTATIVE",
    "da_verificare": "TENTATIVE",
    "non_autorizzato": "TENTATIVE",
    "rinviato": "TENTATIVE",
}

CHIAVI_EVENTO = [
    "id", "nome", "nome_fonte", "data_inizio", "data_fine", "luogo", "paese", "tipo",
    "categorie", "distanze", "organizzatore", "url_ufficiale",
    "url_iscrizione", "scadenza_iscrizione", "stato", "fonti",
    "verificato_il", "prova", "note", "note_interne",
]
CHIAVI_FONTE = ["url", "letto_il"]

ESPRESSIONE_ID = re.compile(r"^(\d{4}-\d{2}-\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*$")
ESPRESSIONE_URL = re.compile(r"^https?://\S+$")
# Regolamento di gara FISR: corsa_trofeo_modulo.php?id_manif=N su fisr.info. Il numero identifica la gara (regola 7).
ESPRESSIONE_REGOLAMENTO_FISR = re.compile(
    r"^https?://(?:www\.)?fisr\.info/\S*?corsa_trofeo_modulo\.php\?(?:[^\s#]*&)?id_manif=(\d+)(?:[&#]\S*)?$"
)
ETICHETTA_LINK_PRINCIPALE = "URL"                    # la pagina dell'organizzatore (o, in mancanza, quella d'iscrizione)
ETICHETTA_LINK_REGOLAMENTO = "Regolamento FISR"      # il regolamento di gara su fisr.info
DOMINI_FEDERALI = ("www.fisr.info", "fisr.info", "www.fisr.it", "fisr.it")
TESTO_ISCRIZIONE_FEDERALE = "tramite società di appartenenza"   # accanto alla scadenza delle gare federali

SUFFISSO_UID = "@pattinaggiocorsa-calendario-pubblico"
NOME_CALENDARIO = "Pattinaggio corsa — gare ed eventi Master/Amatori"
DESCRIZIONE_CALENDARIO = (
    "Gare ed eventi di pattinaggio corsa aperti alle categorie Master e Amatori/Fitness in Italia e paesi vicini. Generato automaticamente da dati/eventi.yaml del repository PattinaggioCorsa-calendario-pubblico."
)
NOME_FILE_ICS = "calendario.ics"
NOME_FILE_HTML = "index.html"
CARTELLA_PAGINA = Path(__file__).resolve().parent.parent / "pagina_web"   # modello HTML, CSS e altri file statici
PERCORSO_MODELLO_HTML = CARTELLA_PAGINA / "modello_index.html"
LUNGHEZZA_MASSIMA_RIGA_ICS = 75  # ottetti, RFC 5545 §3.1


# ---------------------------------------------------------------------------
# Strutture
# ---------------------------------------------------------------------------

@dataclass
class Fonte:
    url: str
    letto_il: date


@dataclass
class Evento:
    id: str
    nome: str
    nome_fonte: str      # titolo com'è nella lista federale all'ultima lettura: dato di lavoro di converti_fisr.py, mai pubblicato
    data_inizio: date
    data_fine: date
    luogo: str
    paese: str
    tipo: str
    categorie: list[str]
    distanze: list[str]
    organizzatore: str
    url_ufficiale: str
    url_iscrizione: str
    scadenza_iscrizione: date | None
    stato: str
    fonti: list[Fonte]
    verificato_il: date | None
    prova: str
    note: str            # visibili a tutti: finiscono nella descrizione dell'evento
    note_interne: str    # dati di lavoro: restano nell'YAML

    @property
    def pubblicato(self) -> bool:
        return self.stato not in STATI_NON_PUBBLICATI

    @property
    def uid(self) -> str:
        return f"{self.id}{SUFFISSO_UID}"

    @property
    def ultima_modifica(self) -> datetime:
        """Data deterministica: l'ultima data in cui abbiamo toccato l'evento. Serve per DTSTAMP/LAST-MODIFIED senza rumore a ogni generazione."""
        date_note = [fonte.letto_il for fonte in self.fonti]
        if self.verificato_il:
            date_note.append(self.verificato_il)
        giorno = max(date_note)
        return datetime(giorno.year, giorno.month, giorno.day, tzinfo=timezone.utc)


@dataclass
class Esito:
    errori: list[str] = field(default_factory=list)
    avvisi: list[str] = field(default_factory=list)

    def errore(self, messaggio: str) -> None:
        self.errori.append(messaggio)

    def avviso(self, messaggio: str) -> None:
        self.avvisi.append(messaggio)


# ---------------------------------------------------------------------------
# 1. Lettura e validazione
# ---------------------------------------------------------------------------

def converti_data(valore, campo: str, contesto: str, esito: Esito, obbligatoria: bool) -> date | None:
    """Accetta una data YAML (già date), una stringa AAAA-MM-GG o "" se facoltativa."""
    if isinstance(valore, datetime):
        return valore.date()
    if isinstance(valore, date):
        return valore
    if valore is None or valore == "":
        if obbligatoria:
            esito.errore(f"{contesto}: '{campo}' è obbligatorio")
        return None
    if isinstance(valore, str):
        try:
            return date.fromisoformat(valore)
        except ValueError:
            esito.errore(f"{contesto}: '{campo}' non è una data AAAA-MM-GG: {valore!r}")
            return None
    esito.errore(f"{contesto}: '{campo}' deve essere una data, trovato {type(valore).__name__}")
    return None


def converti_testo(valore, campo: str, contesto: str, esito: Esito, obbligatorio: bool) -> str:
    if valore is None:
        valore = ""
    if not isinstance(valore, str):
        esito.errore(f"{contesto}: '{campo}' deve essere testo, trovato {type(valore).__name__}")
        return ""
    valore = valore.strip()
    if obbligatorio and not valore:
        esito.errore(f"{contesto}: '{campo}' è obbligatorio e non può essere vuoto")
    return valore


def converti_url(valore, campo: str, contesto: str, esito: Esito, obbligatorio: bool) -> str:
    testo = converti_testo(valore, campo, contesto, esito, obbligatorio)
    if testo and not ESPRESSIONE_URL.match(testo):
        esito.errore(f"{contesto}: '{campo}' non è un URL http(s): {testo!r}")
    return testo


def converti_lista_testi(valore, campo: str, contesto: str, esito: Esito, ammessi: set[str] | None) -> list[str]:
    if valore is None:
        return []
    if not isinstance(valore, list):
        esito.errore(f"{contesto}: '{campo}' deve essere una lista (anche vuota: [])")
        return []
    risultato: list[str] = []
    for indice, voce in enumerate(valore):
        if not isinstance(voce, str) or not voce.strip():
            esito.errore(f"{contesto}: '{campo}[{indice}]' deve essere testo non vuoto")
            continue
        voce = voce.strip()
        if ammessi is not None and voce not in ammessi:
            esito.errore(f"{contesto}: '{campo}' contiene {voce!r}; ammessi: {sorted(ammessi)}")
            continue
        if voce in risultato:
            esito.errore(f"{contesto}: '{campo}' contiene {voce!r} due volte")
            continue
        risultato.append(voce)
    return risultato


def converti_fonti(valore, contesto: str, esito: Esito) -> list[Fonte]:
    if not isinstance(valore, list) or not valore:
        esito.errore(f"{contesto}: 'fonti' deve essere una lista con almeno una voce (url + letto_il)")
        return []
    fonti: list[Fonte] = []
    for indice, voce in enumerate(valore):
        sotto_contesto = f"{contesto}, fonti[{indice}]"
        if not isinstance(voce, dict):
            esito.errore(f"{sotto_contesto}: deve essere una mappa con 'url' e 'letto_il'")
            continue
        sconosciute = set(voce) - set(CHIAVI_FONTE)
        mancanti = set(CHIAVI_FONTE) - set(voce)
        if sconosciute:
            esito.errore(f"{sotto_contesto}: chiavi sconosciute {sorted(sconosciute)}")
        if mancanti:
            esito.errore(f"{sotto_contesto}: chiavi mancanti {sorted(mancanti)}")
            continue
        url = converti_url(voce.get("url"), "url", sotto_contesto, esito, obbligatorio=True)
        letto_il = converti_data(voce.get("letto_il"), "letto_il", sotto_contesto, esito, obbligatoria=True)
        if url and letto_il:
            fonti.append(Fonte(url=url, letto_il=letto_il))
    return fonti


def numero_regolamento(indirizzo: str) -> str:
    """Il numero (id_manif) se l'indirizzo è un regolamento di gara FISR; stringa vuota in ogni altro caso."""
    if not isinstance(indirizzo, str):
        return ""
    trovato = ESPRESSIONE_REGOLAMENTO_FISR.match(indirizzo.strip())
    return trovato.group(1) if trovato else ""


def regolamenti_tra(indirizzi: list[str]) -> list[str]:
    """Gli indirizzi che sono regolamenti di gara FISR, nell'ordine dato e uno solo per numero di regolamento (lo stesso regolamento sta spesso sia in url_ufficiale sia tra le fonti)."""
    regolamenti: list[str] = []
    numeri_visti: set[str] = set()
    for indirizzo in indirizzi:
        numero = numero_regolamento(indirizzo)
        if numero and numero not in numeri_visti:
            numeri_visti.add(numero)
            regolamenti.append(indirizzo.strip())
    return regolamenti


def converti_evento(grezzo, posizione: int, esito: Esito) -> Evento | None:
    contesto = f"evento #{posizione}"
    if not isinstance(grezzo, dict):
        esito.errore(f"{contesto}: deve essere una mappa di campi, trovato {type(grezzo).__name__}")
        return None
    if isinstance(grezzo.get("id"), str) and grezzo["id"].strip():
        contesto = f"evento '{grezzo['id'].strip()}'"

    sconosciute = set(grezzo) - set(CHIAVI_EVENTO)
    mancanti = set(CHIAVI_EVENTO) - set(grezzo)
    if sconosciute:
        esito.errore(f"{contesto}: chiavi sconosciute {sorted(sconosciute)} (errore di battitura?)")
    if mancanti:
        esito.errore(f"{contesto}: chiavi mancanti {sorted(mancanti)} (anche vuote vanno scritte)")
    if sconosciute or mancanti:
        return None

    errori_prima = len(esito.errori)

    identificativo = converti_testo(grezzo["id"], "id", contesto, esito, obbligatorio=True)
    corrispondenza = ESPRESSIONE_ID.match(identificativo)
    if identificativo and not corrispondenza:
        esito.errore(f"{contesto}: 'id' deve avere la forma AAAA-MM-GG-citta-slug (minuscole, trattini): {identificativo!r}")

    nome = converti_testo(grezzo["nome"], "nome", contesto, esito, obbligatorio=True)
    nome_fonte = converti_testo(grezzo["nome_fonte"], "nome_fonte", contesto, esito, obbligatorio=False)
    data_inizio = converti_data(grezzo["data_inizio"], "data_inizio", contesto, esito, obbligatoria=True)
    data_fine = converti_data(grezzo["data_fine"], "data_fine", contesto, esito, obbligatoria=True)
    if data_inizio and data_fine and data_fine < data_inizio:
        esito.errore(f"{contesto}: 'data_fine' ({data_fine}) precede 'data_inizio' ({data_inizio})")
    if data_inizio and corrispondenza and corrispondenza.group(1) != data_inizio.isoformat():
        esito.errore(f"{contesto}: la data nell''id' ({corrispondenza.group(1)}) non coincide con 'data_inizio' ({data_inizio})")

    luogo = converti_testo(grezzo["luogo"], "luogo", contesto, esito, obbligatorio=True)
    paese = converti_testo(grezzo["paese"], "paese", contesto, esito, obbligatorio=True)

    tipo = converti_testo(grezzo["tipo"], "tipo", contesto, esito, obbligatorio=True)
    if tipo and tipo not in TIPI_AMMESSI:
        esito.errore(f"{contesto}: 'tipo' {tipo!r} non ammesso; ammessi: {sorted(TIPI_AMMESSI)}")

    categorie = converti_lista_testi(grezzo["categorie"], "categorie", contesto, esito, CATEGORIE_AMMESSE)
    distanze = converti_lista_testi(grezzo["distanze"], "distanze", contesto, esito, None)
    organizzatore = converti_testo(grezzo["organizzatore"], "organizzatore", contesto, esito, obbligatorio=False)
    url_ufficiale = converti_url(grezzo["url_ufficiale"], "url_ufficiale", contesto, esito, obbligatorio=False)
    url_iscrizione = converti_url(grezzo["url_iscrizione"], "url_iscrizione", contesto, esito, obbligatorio=False)
    scadenza_iscrizione = converti_data(grezzo["scadenza_iscrizione"], "scadenza_iscrizione", contesto, esito, obbligatoria=False)

    stato = converti_testo(grezzo["stato"], "stato", contesto, esito, obbligatorio=True)
    if stato and stato not in STATI_AMMESSI:
        esito.errore(f"{contesto}: 'stato' {stato!r} non ammesso; ammessi: {sorted(STATI_AMMESSI)}")
    # Perimetro. Un paese fuori dall'elenco è ammesso solo per una voce "escluso": è la memoria di un evento scartato proprio perché fuori perimetro, così nessuno lo ripropone; una voce esclusa non viene pubblicata.
    if paese and paese not in PAESI_AMMESSI:
        if stato != "escluso":
            esito.errore(f"{contesto}: 'paese' {paese!r} fuori perimetro; ammessi: {sorted(PAESI_AMMESSI)}; un altro paese è ammesso solo con stato 'escluso' (se il perimetro cambia, aggiorna CLAUDE.md, dati/LEGGIMI.md e questo script)")
        elif not re.fullmatch(r"[A-Z]{2}", paese):
            esito.errore(f"{contesto}: 'paese' {paese!r} deve essere un codice di due lettere maiuscole")

    fonti = converti_fonti(grezzo["fonti"], contesto, esito)
    verificato_il = converti_data(grezzo["verificato_il"], "verificato_il", contesto, esito, obbligatoria=False)
    prova = converti_testo(grezzo["prova"], "prova", contesto, esito, obbligatorio=False)
    note = converti_testo(grezzo["note"], "note", contesto, esito, obbligatorio=False)
    note_interne = converti_testo(grezzo["note_interne"], "note_interne", contesto, esito, obbligatorio=False)

    # Regole di coerenza: chi decide cita la prova.
    if categorie and not prova:
        esito.errore(f"{contesto}: 'categorie' è compilato ma 'prova' è vuota (chi decide cita la prova)")
    if stato in {"confermato", "escluso"}:
        if not prova:
            esito.errore(f"{contesto}: stato '{stato}' richiede una 'prova'")
        if not verificato_il:
            esito.errore(f"{contesto}: stato '{stato}' richiede 'verificato_il'")
    if stato == "confermato" and not categorie:
        esito.errore(f"{contesto}: stato 'confermato' senza 'categorie': cosa abbiamo confermato?")
    if verificato_il and not prova:
        esito.avviso(f"{contesto}: 'verificato_il' è compilato ma 'prova' è vuota")
    if scadenza_iscrizione and data_inizio and scadenza_iscrizione > data_inizio:
        esito.avviso(f"{contesto}: la scadenza iscrizioni ({scadenza_iscrizione}) è dopo l'inizio ({data_inizio})")

    # Il link [Regolamento FISR] della descrizione viene da qui: deve essere uno solo e riconoscibile.
    indirizzi_della_voce = [url_ufficiale, url_iscrizione, *(fonte.url for fonte in fonti)]
    regolamenti = regolamenti_tra(indirizzi_della_voce)
    if len(regolamenti) > 1:
        esito.avviso(f"{contesto}: cita {len(regolamenti)} regolamenti di gara diversi; nella descrizione va solo il primo ({regolamenti[0]})")
    for indirizzo in indirizzi_della_voce:
        if "id_manif=" in indirizzo and not numero_regolamento(indirizzo):
            esito.avviso(f"{contesto}: {indirizzo!r} somiglia a un regolamento di gara FISR ma non ha la forma attesa: non viene mostrato come [{ETICHETTA_LINK_REGOLAMENTO}]")

    if len(esito.errori) > errori_prima:
        return None
    assert data_inizio is not None and data_fine is not None  # garantito dai controlli sopra
    return Evento(
        id=identificativo, nome=nome, nome_fonte=nome_fonte, data_inizio=data_inizio, data_fine=data_fine,
        luogo=luogo, paese=paese, tipo=tipo, categorie=categorie, distanze=distanze,
        organizzatore=organizzatore, url_ufficiale=url_ufficiale, url_iscrizione=url_iscrizione,
        scadenza_iscrizione=scadenza_iscrizione, stato=stato, fonti=fonti,
        verificato_il=verificato_il, prova=prova, note=note, note_interne=note_interne,
    )


def carica_eventi(percorso: Path, esito: Esito) -> list[Evento]:
    if not percorso.is_file():
        esito.errore(f"file di ingresso non trovato: {percorso}")
        return []
    try:
        grezzo = yaml.safe_load(percorso.read_text(encoding="utf-8"))
    except yaml.YAMLError as errore:
        esito.errore(f"YAML non valido in {percorso}: {errore}")
        return []
    if grezzo is None:
        esito.avviso(f"{percorso} è vuoto: il calendario non avrà eventi")
        return []
    if not isinstance(grezzo, list):
        esito.errore(f"{percorso}: il contenuto deve essere una lista di eventi, trovato {type(grezzo).__name__}")
        return []

    eventi: list[Evento] = []
    for posizione, voce in enumerate(grezzo, start=1):
        evento = converti_evento(voce, posizione, esito)
        if evento is not None:
            eventi.append(evento)

    visti: dict[str, int] = {}
    for evento in eventi:
        if evento.id in visti:
            esito.errore(f"evento '{evento.id}': id duplicato")
        visti[evento.id] = visti.get(evento.id, 0) + 1
    return eventi


# ---------------------------------------------------------------------------
# 2. Costruzione del calendario
# ---------------------------------------------------------------------------

def formatta_data_it(giorno: date) -> str:
    return giorno.strftime("%d/%m/%Y")


def intervallo_date(evento: Evento) -> str:
    if evento.data_inizio == evento.data_fine:
        return formatta_data_it(evento.data_inizio)
    return f"da {formatta_data_it(evento.data_inizio)} a {formatta_data_it(evento.data_fine)}"


def bandiera_paese(paese: str) -> str:
    """La bandiera emoji di un codice di paese di due lettere maiuscole: Unicode la scrive come la coppia dei simboli «lettera regionale» di quelle due lettere (U+1F1E6 è la A, U+1F1FF la Z). Un codice che non è di due lettere maiuscole qui è un errore del programma, perché la validazione lo ha già rifiutato: lo script si ferma."""
    if not isinstance(paese, str) or not re.fullmatch(r"[A-Z]{2}", paese):
        raise ValueError(f"bandiera_paese: atteso un codice di due lettere maiuscole, ricevuto {paese!r}")
    bandiera = "".join(chr(0x1F1E6 + ord(lettera) - ord("A")) for lettera in paese)
    if len(bandiera) != 2 or not all(0x1F1E6 <= ord(simbolo) <= 0x1F1FF for simbolo in bandiera):
        raise ValueError(f"bandiera_paese: dal codice {paese!r} è uscito {bandiera!r}, che non è una coppia di lettere regionali")
    return bandiera


def titolo_evento(evento: Evento) -> str:
    bandiera = "" if evento.paese == PAESE_SENZA_BANDIERA else bandiera_paese(evento.paese) + " "
    return bandiera + PREFISSO_TITOLO.get(evento.stato, "") + evento.nome


def collegamento_evento(evento: Evento) -> str:
    """Il link principale, uno solo: la pagina dell'organizzatore quando c'è; altrimenti il regolamento di gara (che sta in url_ufficiale finché la pagina dell'organizzatore non è stata letta) o la pagina d'iscrizione. Va nella proprietà URL dell'evento e sul nome nella tabella della pagina."""
    return evento.url_ufficiale or evento.url_iscrizione


def collegamento_regolamento(evento: Evento) -> str:
    """Il regolamento di gara FISR della voce, cercato in url_ufficiale, in url_iscrizione e nelle fonti; stringa vuota se non c'è. Se la voce ne cita più d'uno vale il primo (la validazione lo segnala)."""
    regolamenti = regolamenti_tra([evento.url_ufficiale, evento.url_iscrizione, *(fonte.url for fonte in evento.fonti)])
    return regolamenti[0] if regolamenti else ""


def collegamenti_descrizione(evento: Evento) -> list[tuple[str, str]]:
    """Le righe dei link in fondo alla descrizione, come coppie (etichetta, indirizzo), ciascuna solo se c'è: la pagina dell'organizzatore sotto [URL], poi il regolamento di gara sotto [Regolamento FISR]. L'etichetta dice sempre che cos'è il link: una voce che ha solo il regolamento mostra solo [Regolamento FISR]."""
    righe: list[tuple[str, str]] = []
    principale = collegamento_evento(evento)
    if principale and not numero_regolamento(principale):
        righe.append((ETICHETTA_LINK_PRINCIPALE, principale))
    if regolamento := collegamento_regolamento(evento):
        righe.append((ETICHETTA_LINK_REGOLAMENTO, regolamento))
    return righe


def etichetta_categorie(evento: Evento) -> str:
    """Cosa leggere alla voce 'categorie': vale sia per la descrizione nell'ICS sia per la tabella della pagina."""
    if evento.tipo == "pattinata":
        return "Pattinata non competitiva"
    if evento.categorie:
        return ", ".join(c.capitalize() for c in evento.categorie)
    if evento.stato == "annunciato":
        return "Non ancora pubblicate"
    return "Da verificare"


def e_gara_federale(evento: Evento) -> bool:
    """Vero per una gara che ha tra i suoi indirizzi la lista federale, un regolamento di gara o un comunicato FISR. A queste gare partecipa solo chi è tesserato con una società affiliata, ed è la società a iscriverlo sul sito federale (regolamenti di gara, art. 2 e 4): una pagina pubblica di iscrizione non esiste e url_iscrizione resta vuoto."""
    if evento.tipo != "gara":
        return False
    for indirizzo in (evento.url_ufficiale, evento.url_iscrizione, *(fonte.url for fonte in evento.fonti)):
        if isinstance(indirizzo, str) and indirizzo and (urlsplit(indirizzo.strip()).hostname or "").lower() in DOMINI_FEDERALI:
            return True
    return False


def descrizione_evento(evento: Evento) -> str:
    """Testo per chi consulta il calendario: poche righe, niente dati di lavoro (prova, fonti, stato: lo stato è già nel titolo come prefisso). Le etichette stanno tra parentesi quadre: i due punti li usano gli organizzatori nei loro testi e creerebbero confusione."""
    righe: list[str] = ["[Categorie ammesse] " + etichetta_categorie(evento)]
    if evento.distanze:
        righe.append("[Distanze] " + ", ".join(evento.distanze))
    if evento.organizzatore:
        righe.append(f"[Organizzatore] {evento.organizzatore}")
    if evento.scadenza_iscrizione:
        riga = f"[Scadenza iscrizioni] {formatta_data_it(evento.scadenza_iscrizione)}"
        if e_gara_federale(evento):
            riga += f" ({TESTO_ISCRIZIONE_FEDERALE})"
        righe.append(riga)
    if evento.note:
        righe.append(f"[Informazioni] {evento.note}")
    for etichetta, indirizzo in collegamenti_descrizione(evento):
        righe.append(f"[{etichetta}] {indirizzo}")
    return "\n".join(righe)


def sottrai_mesi(giorno: date, mesi: int) -> date:
    """Lo stesso giorno di `mesi` mesi prima; se quel mese è più corto, il suo ultimo giorno (31/05 meno 3 mesi → 28/02 o 29/02)."""
    if mesi < 0:
        raise ValueError(f"i mesi da sottrarre non possono essere negativi (trovato {mesi})")
    anno, mese_da_zero = divmod(giorno.year * 12 + giorno.month - 1 - mesi, 12)
    mese = mese_da_zero + 1
    return date(anno, mese, min(giorno.day, calendar.monthrange(anno, mese)[1]))


def separa_per_permanenza(eventi: list[Evento], oggi: date) -> tuple[list[Evento], list[Evento]]:
    """Divide gli eventi in due liste: quelli ancora da mostrare e quelli finiti da più di MESI_DI_PERMANENZA mesi. Conta data_fine; nel giorno esatto in cui i mesi si compiono l'evento c'è ancora."""
    primo_giorno = sottrai_mesi(oggi, MESI_DI_PERMANENZA)
    da_mostrare = [evento for evento in eventi if evento.data_fine >= primo_giorno]
    troppo_vecchi = [evento for evento in eventi if evento.data_fine < primo_giorno]
    return da_mostrare, troppo_vecchi


def costruisci_calendario(eventi: list[Evento], url_base: str) -> Calendar:
    calendario = Calendar()
    calendario.add("prodid", "-//PattinaggioCorsa-calendario-pubblico//genera_ics//IT")
    calendario.add("version", "2.0")
    calendario.add("calscale", "GREGORIAN")
    calendario.add("method", "PUBLISH")
    calendario.add("x-wr-calname", NOME_CALENDARIO)
    calendario.add("x-wr-caldesc", DESCRIZIONE_CALENDARIO)
    calendario.add("x-wr-timezone", "Europe/Rome")
    # Suggerimento di aggiornamento per i client (RFC 7986 + estensione storica).
    calendario.add("refresh-interval", timedelta(hours=12), parameters={"value": "DURATION"})
    calendario.add("x-published-ttl", "PT12H")
    if url_base:
        calendario.add("url", f"{url_base}/{NOME_FILE_ICS}")

    for evento in sorted(eventi, key=lambda e: (e.data_inizio, e.id)):
        if not evento.pubblicato:
            continue
        voce = Event()
        voce.add("uid", evento.uid)
        voce.add("dtstamp", evento.ultima_modifica)
        voce.add("last-modified", evento.ultima_modifica)
        voce.add("dtstart", evento.data_inizio)                      # VALUE=DATE: evento di giornata intera
        voce.add("dtend", evento.data_fine + timedelta(days=1))      # DTEND escluso, come da RFC 5545
        voce.add("summary", titolo_evento(evento))
        voce.add("description", descrizione_evento(evento))
        voce.add("location", f"{evento.luogo} ({evento.paese})")
        if collegamento := collegamento_evento(evento):
            # Proprietà URL (RFC 5545 §3.8.4.6): Calendario di Apple la mostra come campo "URL" e ne accetta uno solo, il link principale; Google Calendar la ignora, per questo i link stanno anche nella descrizione (lì sono due quando ci sono sia l'organizzatore sia il regolamento).
            voce.add("url", collegamento)
        voce.add("categories", [evento.tipo, *evento.categorie])
        if evento.stato in STATUS_ICAL:
            voce.add("status", STATUS_ICAL[evento.stato])
        voce.add("transp", "TRANSPARENT")   # non segna "occupato" nelle agende
        calendario.add_component(voce)
    return calendario


# ---------------------------------------------------------------------------
# 3. Uscita: file .ics e pagina index.html
# ---------------------------------------------------------------------------

SEGNAPOSTO_OBBLIGATORI = {"righe_tabella"}   # senza la tabella la pagina non ha senso; gli altri sono facoltativi


def genera_indice_html(eventi: list[Evento], url_base: str, generato_il: datetime) -> str:
    # Nella tabella il più recente sta in alto (ordine cronologico inverso).
    pubblicati = sorted((e for e in eventi if e.pubblicato), key=lambda e: (e.data_inizio, e.id), reverse=True)
    url_ics_https = f"{url_base}/{NOME_FILE_ICS}" if url_base else NOME_FILE_ICS
    url_ics_webcal = url_ics_https.replace("https://", "webcal://", 1) if url_base else url_ics_https

    righe_tabella: list[str] = []
    for evento in pubblicati:
        nome = html.escape(titolo_evento(evento))
        if collegamento := collegamento_evento(evento):          # il link principale, lo stesso della proprietà URL nell'ICS
            nome = f'<a href="{html.escape(collegamento)}">{nome}</a>'
        categorie = etichetta_categorie(evento)                   # lo stesso testo della descrizione nell'ICS
        righe_tabella.append(
            "<tr>"
            f"<td>{html.escape(intervallo_date(evento))}</td>"
            f"<td>{nome}</td>"
            f"<td>{html.escape(evento.luogo)} ({html.escape(evento.paese)})</td>"
            f"<td>{html.escape(evento.tipo)}</td>"
            f"<td>{html.escape(categorie)}</td>"
            f"<td>{html.escape(evento.stato.replace('_', ' '))}</td>"
            "</tr>"
        )
    if not righe_tabella:
        righe_tabella.append('<tr><td colspan="6">Nessun evento pubblicato al momento.</td></tr>')

    # Tutto il testo della pagina sta nel modello; da qui arrivano solo i valori che dipendono dai dati.
    segnaposto = {
        "titolo": html.escape(NOME_CALENDARIO),
        "descrizione": html.escape(DESCRIZIONE_CALENDARIO),
        "url_webcal": html.escape(url_ics_webcal),
        "url_ics": html.escape(url_ics_https),
        "numero_eventi": str(len(pubblicati)),
        "righe_tabella": "\n".join(righe_tabella),
        "generato_il": generato_il.strftime("%d/%m/%Y alle %H:%M"),
    }
    if not PERCORSO_MODELLO_HTML.is_file():
        raise FileNotFoundError(f"modello della pagina non trovato: {PERCORSO_MODELLO_HTML}")
    pagina = PERCORSO_MODELLO_HTML.read_text(encoding="utf-8")
    mancanti = [chiave for chiave in SEGNAPOSTO_OBBLIGATORI if f"{{{{{chiave}}}}}" not in pagina]
    if mancanti:
        raise ValueError(f"{PERCORSO_MODELLO_HTML}: segnaposto obbligatori mancanti {mancanti}")
    for chiave, valore in segnaposto.items():
        pagina = pagina.replace(f"{{{{{chiave}}}}}", valore)
    if residui := re.findall(r"\{\{\s*[a-z_]+\s*\}\}", pagina):
        raise ValueError(f"{PERCORSO_MODELLO_HTML}: segnaposto sconosciuti {sorted(set(residui))}; quelli disponibili sono {sorted(segnaposto)}")
    return pagina


def file_statici_pagina() -> list[Path]:
    """Tutto ciò che sta in pagina_web/ tranne il modello: CSS, immagini, favicon…"""
    if not CARTELLA_PAGINA.is_dir():
        return []
    return sorted(p for p in CARTELLA_PAGINA.iterdir() if p.is_file() and p != PERCORSO_MODELLO_HTML and not p.name.startswith("."))


def scrivi_uscita(cartella: Path, calendario: Calendar, pagina: str) -> tuple[Path, Path, list[Path]]:
    cartella.mkdir(parents=True, exist_ok=True)
    percorso_ics = cartella / NOME_FILE_ICS
    percorso_html = cartella / NOME_FILE_HTML
    percorso_ics.write_bytes(calendario.to_ical())
    percorso_html.write_text(pagina, encoding="utf-8")
    copiati: list[Path] = []
    for sorgente in file_statici_pagina():
        destinazione = cartella / sorgente.name
        destinazione.write_bytes(sorgente.read_bytes())
        copiati.append(destinazione)
    return percorso_ics, percorso_html, copiati


# ---------------------------------------------------------------------------
# 4. Verifica dell'uscita: rileggiamo quello che abbiamo scritto
# ---------------------------------------------------------------------------

def verifica_ics(percorso_ics: Path, eventi: list[Evento], esito: Esito) -> None:
    grezzo = percorso_ics.read_bytes()
    if not grezzo:
        esito.errore(f"{percorso_ics}: file vuoto")
        return
    try:
        testo = grezzo.decode("utf-8")
    except UnicodeDecodeError as errore:
        esito.errore(f"{percorso_ics}: non è UTF-8 valido ({errore})")
        return

    righe = testo.split("\r\n")
    if righe and righe[-1] == "":
        righe.pop()
    if "\n" in testo.replace("\r\n", ""):
        esito.errore(f"{percorso_ics}: trovate righe non terminate da CRLF")
    if not righe or righe[0] != "BEGIN:VCALENDAR" or righe[-1] != "END:VCALENDAR":
        esito.errore(f"{percorso_ics}: deve iniziare con BEGIN:VCALENDAR e finire con END:VCALENDAR")
    for numero, riga in enumerate(righe, start=1):
        if len(riga.encode("utf-8")) > LUNGHEZZA_MASSIMA_RIGA_ICS:
            esito.errore(f"{percorso_ics}: riga {numero} supera {LUNGHEZZA_MASSIMA_RIGA_ICS} ottetti (manca il folding)")
            break

    try:
        calendario = Calendar.from_ical(grezzo)
    except Exception as errore:  # noqa: BLE001 — qualunque errore di parsing è un fallimento
        esito.errore(f"{percorso_ics}: non si rilegge come iCalendar ({errore})")
        return

    # Il calendario non manda avvisi: chi si iscrive decide da sé, nella propria app, se e quando essere avvisato.
    if numero_avvisi := len(calendario.walk("VALARM")):
        esito.errore(f"{percorso_ics}: contiene avvisi (componenti VALARM: {numero_avvisi}); il calendario pubblicato non deve averne")

    attesi = {evento.uid: evento for evento in eventi if evento.pubblicato}
    trovati: dict[str, int] = {}
    for componente in calendario.walk("VEVENT"):
        uid = str(componente.get("uid", ""))
        trovati[uid] = trovati.get(uid, 0) + 1
        for proprieta in ("dtstart", "dtend", "summary", "dtstamp"):
            if componente.get(proprieta) is None:
                esito.errore(f"{percorso_ics}: l'evento {uid or '(senza uid)'} non ha {proprieta.upper()}")
        inizio = componente.get("dtstart")
        if inizio is not None and not isinstance(inizio.dt, date):
            esito.errore(f"{percorso_ics}: DTSTART di {uid} non è una data")
        if uid in attesi and inizio is not None and inizio.dt != attesi[uid].data_inizio:
            esito.errore(f"{percorso_ics}: DTSTART di {uid} è {inizio.dt}, atteso {attesi[uid].data_inizio}")
        if uid in attesi:
            # Titolo, descrizione e link riletti dal file devono essere quelli calcolati dai dati: è ciò che vede chi consulta.
            titolo_atteso = titolo_evento(attesi[uid])
            if str(componente.get("summary", "")) != titolo_atteso:
                esito.errore(f"{percorso_ics}: il titolo di {uid} riletto dal file è {str(componente.get('summary', ''))!r}, atteso {titolo_atteso!r}")
            descrizione_attesa = descrizione_evento(attesi[uid])
            if str(componente.get("description", "")) != descrizione_attesa:
                esito.errore(f"{percorso_ics}: la descrizione di {uid} riletta dal file non è quella attesa")
            url_atteso = collegamento_evento(attesi[uid])
            if str(componente.get("url", "")) != url_atteso:
                esito.errore(f"{percorso_ics}: la proprietà URL di {uid} è {str(componente.get('url', ''))!r}, attesa {url_atteso!r}")

    for uid, conteggio in trovati.items():
        if conteggio > 1:
            esito.errore(f"{percorso_ics}: UID {uid} compare {conteggio} volte")
    mancanti = set(attesi) - set(trovati)
    in_piu = set(trovati) - set(attesi)
    if mancanti:
        esito.errore(f"{percorso_ics}: eventi attesi ma assenti: {sorted(mancanti)}")
    if in_piu:
        esito.errore(f"{percorso_ics}: eventi presenti ma non attesi: {sorted(in_piu)}")


def verifica_html(percorso_html: Path, eventi: list[Evento], copiati: list[Path], esito: Esito) -> None:
    testo = percorso_html.read_text(encoding="utf-8")
    if NOME_FILE_ICS not in testo:
        esito.errore(f"{percorso_html}: non contiene il collegamento a {NOME_FILE_ICS}")
    for copiato in copiati:
        sorgente = CARTELLA_PAGINA / copiato.name
        if not copiato.is_file() or copiato.stat().st_size != sorgente.stat().st_size:
            esito.errore(f"{copiato}: copia di {sorgente} mancante o incompleta")
    for riferimento in re.findall(r'(?:href|src)="([^"/:]+\.(?:css|js|png|svg|ico|jpg|webp))"', testo):
        if not (percorso_html.parent / riferimento).is_file():
            esito.errore(f"{percorso_html}: fa riferimento a '{riferimento}' che non è nella cartella di uscita (va messo in {CARTELLA_PAGINA})")
    for evento in eventi:
        if evento.pubblicato and html.escape(evento.nome) not in testo:
            esito.errore(f"{percorso_html}: manca l'evento '{evento.id}'")


# ---------------------------------------------------------------------------
# Programma principale
# ---------------------------------------------------------------------------

def stampa_rapporto(eventi: list[Evento], troppo_vecchi: list[Evento], esito: Esito, percorso_ics: Path | None) -> None:
    tolti = [e for e in troppo_vecchi if e.pubblicato]   # gli esclusi non erano pubblicati comunque
    numero_pubblicati = sum(e.pubblicato for e in eventi) - len(tolti)
    per_stato: dict[str, int] = {}
    for evento in eventi:
        per_stato[evento.stato] = per_stato.get(evento.stato, 0) + 1
    print("Rapporto genera_ics")
    print(f"  eventi letti:      {len(eventi)}")
    print(f"  eventi pubblicati: {numero_pubblicati}")
    print(f"  non pubblicati perché finiti da più di {MESI_DI_PERMANENZA} mesi: {len(tolti)}")
    for stato in sorted(per_stato):
        print(f"    - {stato}: {per_stato[stato]}")
    if percorso_ics is not None and percorso_ics.exists():
        print(f"  file scritto:      {percorso_ics} ({percorso_ics.stat().st_size} byte)")
        print(f"  file di pagina:    {', '.join(p.name for p in file_statici_pagina()) or 'nessuno'}")
    for avviso in esito.avvisi:
        print(f"  AVVISO: {avviso}")
    for errore in esito.errori:
        print(f"  ERRORE: {errore}")


def principale(argomenti: list[str] | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Genera calendario.ics e index.html da dati/eventi.yaml")
    analizzatore.add_argument("--ingresso", type=Path, default=Path("dati/eventi.yaml"), help="file YAML degli eventi")
    analizzatore.add_argument("--uscita", type=Path, default=Path("uscita"), help="cartella dove scrivere calendario.ics e index.html")
    analizzatore.add_argument("--url-base", default="", help="URL pubblico della cartella (es. https://aibr3.github.io/PattinaggioCorsa-calendario-pubblico); senza, i collegamenti sono relativi")
    analizzatore.add_argument("--oggi", default=None, help="AAAA-MM-GG (predefinito: oggi in UTC); da questa data si contano i mesi di permanenza degli eventi passati")
    opzioni = analizzatore.parse_args(argomenti)

    try:
        oggi = datetime.strptime(opzioni.oggi, "%Y-%m-%d").date() if opzioni.oggi is not None else datetime.now(timezone.utc).date()
    except ValueError:
        print(f"ERRORE: --oggi deve essere una data AAAA-MM-GG (trovato {opzioni.oggi!r})", file=sys.stderr)
        return 2

    url_base = opzioni.url_base.strip().rstrip("/")
    if url_base and not url_base.startswith("https://"):
        print(f"ERRORE: --url-base deve iniziare con https:// (trovato {url_base!r})", file=sys.stderr)
        return 2

    esito = Esito()
    eventi = carica_eventi(opzioni.ingresso, esito)
    if esito.errori:
        stampa_rapporto(eventi, [], esito, None)
        return 1
    if not url_base:
        esito.avviso("nessun --url-base: la pagina avrà collegamenti relativi e nessun link webcal://")

    da_mostrare, troppo_vecchi = separa_per_permanenza(eventi, oggi)
    calendario = costruisci_calendario(da_mostrare, url_base)
    pagina = genera_indice_html(da_mostrare, url_base, datetime.now(timezone.utc))
    percorso_ics, percorso_html, copiati = scrivi_uscita(opzioni.uscita, calendario, pagina)

    verifica_ics(percorso_ics, da_mostrare, esito)
    verifica_html(percorso_html, da_mostrare, copiati, esito)
    stampa_rapporto(eventi, troppo_vecchi, esito, percorso_ics)
    return 1 if esito.errori else 0


if __name__ == "__main__":
    sys.exit(principale())
