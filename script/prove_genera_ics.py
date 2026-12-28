#!/usr/bin/env python3
"""
prove_genera_ics.py — prove automatiche dei titoli e dei link che genera_ics.py scrive per ogni evento, su voci costruite.

Non legge la rete e non tocca il repository: costruisce voci finte, le fa passare dalla validazione di genera_ics.py e controlla i link; l'ultima prova scrive un eventi.yaml in una cartella temporanea, esegue lo script per intero e rilegge il file .ics prodotto. Protegge la decisione del 2026-11-17:
  - nella descrizione, in fondo, [URL] è la pagina dell'organizzatore e [Regolamento FISR] è il regolamento di gara (preso da url_ufficiale o dalle fonti), ciascuno solo se c'è, in quest'ordine;
  - una voce che ha solo il regolamento mostra solo [Regolamento FISR];
  - la proprietà URL dell'evento resta un solo link, quello principale.
E le decisioni del 2026-11-22 sulle pattinate: un paese fuori perimetro è ammesso solo per una voce esclusa; una pattinata di cui si conosce solo la data è valida come 'annunciato', senza categorie né prova.
E la decisione del 2026-12-09 sulla bandiera del paese nel titolo degli eventi fuori dall'Italia.
E la decisione del 2026-12-27 sugli eventi passati: dopo 16 mesi dalla data di fine escono dal calendario e dalla pagina.
E la decisione del 2026-12-28 sugli avvisi: il calendario pubblicato non ne contiene.

Uso:
    python3 script/prove_genera_ics.py

Esce con 0 se tutte le prove passano, con 1 altrimenti.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

CARTELLA_SCRIPT = Path(__file__).resolve().parent
PERCORSO_SCRIPT = CARTELLA_SCRIPT / "genera_ics.py"
if not PERCORSO_SCRIPT.is_file():
    sys.exit(f"Non trovo {PERCORSO_SCRIPT}: questo file va tenuto accanto a genera_ics.py")
sys.path.insert(0, str(CARTELLA_SCRIPT))

import genera_ics  # noqa: E402 — va importato dopo aver aggiunto la cartella degli script al percorso
from icalendar import Alarm, Calendar  # noqa: E402 — genera_ics ha già controllato che la dipendenza ci sia

REGOLAMENTO = "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=7047"
ALTRO_REGOLAMENTO = "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=7073"
LISTA = "https://www.fisr.info/attivita/corsa_calendario.php"
ORGANIZZATORE = "https://club-di-prova.example/gara-2027"
ISCRIZIONE = "https://club-di-prova.example/iscrizioni"

VALORI_BASE = {
    "id": "2027-05-28-prova-gara-di-prova",
    "nome": "Gara di prova",
    "data_inizio": "2027-05-28",
    "data_fine": "2027-05-29",
    "luogo": "Prova (PR)",
    "paese": "IT",
    "tipo": "gara",
    "categorie": ["master"],
    "distanze": ["5000 m"],
    "organizzatore": "Club di prova",
    "url_ufficiale": "",
    "url_iscrizione": "",
    "scadenza_iscrizione": "",
    "stato": "confermato",
    "fonti": [{"url": LISTA, "letto_il": "2026-11-17"}],
    "verificato_il": "2026-11-17",
    "prova": "Art. 10: MASTER OVER 30",
    "note": "Ritrovo alle 8.",
    "note_interne": "",
}


def voce_grezza(**modifiche) -> dict:
    """Una voce completa secondo lo schema di genera_ics.py: le chiavi che lo schema dovesse aggiungere in futuro e che qui non hanno un valore vengono scritte vuote."""
    voce = {chiave: VALORI_BASE.get(chiave, "") for chiave in genera_ics.CHIAVI_EVENTO}
    sconosciute = set(modifiche) - set(voce)
    if sconosciute:
        raise ValueError(f"campi non previsti dallo schema: {sorted(sconosciute)}")
    voce.update(modifiche)
    return voce


def fonti(*indirizzi: str) -> list[dict]:
    return [{"url": indirizzo, "letto_il": "2026-11-17"} for indirizzo in indirizzi]


def evento_valido(**modifiche) -> tuple[genera_ics.Evento, genera_ics.Esito]:
    esito = genera_ics.Esito()
    evento = genera_ics.converti_evento(voce_grezza(**modifiche), 1, esito)
    if evento is None:
        raise AssertionError(f"la voce di prova non supera la validazione: {esito.errori}")
    return evento, esito


def righe_link(**modifiche) -> list[tuple[str, str]]:
    evento, _ = evento_valido(**modifiche)
    return genera_ics.collegamenti_descrizione(evento)


def uguale(ottenuto, atteso, cosa: str) -> None:
    if ottenuto != atteso:
        raise AssertionError(f"{cosa}: ottenuto {ottenuto!r}, atteso {atteso!r}")


# ---------------------------------------------------------------------------
# Prove
# ---------------------------------------------------------------------------

def prova_riconosce_il_regolamento() -> None:
    casi = {
        REGOLAMENTO: "7047",
        "http://fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=12": "12",
        "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?anno=2026&id_manif=7047": "7047",
        "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=7047&stampa=1": "7047",
        "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=": "",
        "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif=abc": "",
        LISTA: "",
        "https://club-di-prova.example/corsa_trofeo_modulo.php?id_manif=7047": "",
        ORGANIZZATORE: "",
        "": "",
    }
    for indirizzo, atteso in casi.items():
        uguale(genera_ics.numero_regolamento(indirizzo), atteso, f"numero_regolamento({indirizzo!r})")


def prova_solo_regolamento() -> None:
    righe = righe_link(url_ufficiale=REGOLAMENTO, fonti=fonti(LISTA, REGOLAMENTO))
    uguale(righe, [("Regolamento FISR", REGOLAMENTO)], "voce con il solo regolamento")
    evento, _ = evento_valido(url_ufficiale=REGOLAMENTO, fonti=fonti(LISTA, REGOLAMENTO))
    uguale(genera_ics.collegamento_evento(evento), REGOLAMENTO, "link principale della voce con il solo regolamento")


def prova_organizzatore_e_regolamento() -> None:
    righe = righe_link(url_ufficiale=ORGANIZZATORE, fonti=fonti(LISTA, REGOLAMENTO, ORGANIZZATORE))
    uguale(righe, [("URL", ORGANIZZATORE), ("Regolamento FISR", REGOLAMENTO)], "voce con organizzatore e regolamento")
    evento, _ = evento_valido(url_ufficiale=ORGANIZZATORE, fonti=fonti(LISTA, REGOLAMENTO, ORGANIZZATORE))
    uguale(genera_ics.collegamento_evento(evento), ORGANIZZATORE, "link principale con organizzatore e regolamento")


def prova_solo_organizzatore() -> None:
    righe = righe_link(url_ufficiale=ORGANIZZATORE, fonti=fonti(ORGANIZZATORE))
    uguale(righe, [("URL", ORGANIZZATORE)], "voce con la sola pagina dell'organizzatore")


def prova_nessun_link() -> None:
    righe = righe_link(fonti=fonti(LISTA))
    uguale(righe, [], "voce senza link (la lista federale non è un regolamento)")
    evento, _ = evento_valido(fonti=fonti(LISTA))
    descrizione = genera_ics.descrizione_evento(evento)
    if "[URL]" in descrizione or "[Regolamento FISR]" in descrizione:
        raise AssertionError(f"una voce senza link non deve avere righe di link: {descrizione!r}")


def prova_iscrizione_al_posto_del_link_ufficiale() -> None:
    righe = righe_link(url_iscrizione=ISCRIZIONE, fonti=fonti(LISTA, REGOLAMENTO))
    uguale(righe, [("URL", ISCRIZIONE), ("Regolamento FISR", REGOLAMENTO)], "voce senza url_ufficiale, con iscrizione e regolamento")


def prova_regolamento_ufficiale_con_iscrizione() -> None:
    # Come prima della decisione: se url_ufficiale c'è, url_iscrizione non compare.
    righe = righe_link(url_ufficiale=REGOLAMENTO, url_iscrizione=ISCRIZIONE, fonti=fonti(LISTA, REGOLAMENTO))
    uguale(righe, [("Regolamento FISR", REGOLAMENTO)], "voce con regolamento in url_ufficiale e una pagina d'iscrizione")


def prova_due_regolamenti_diversi() -> None:
    evento, esito = evento_valido(url_ufficiale=ORGANIZZATORE, fonti=fonti(REGOLAMENTO, ALTRO_REGOLAMENTO))
    uguale(genera_ics.collegamenti_descrizione(evento), [("URL", ORGANIZZATORE), ("Regolamento FISR", REGOLAMENTO)],
           "voce con due regolamenti: vale il primo")
    if not any("regolamenti di gara diversi" in avviso for avviso in esito.avvisi):
        raise AssertionError(f"manca l'avviso sui due regolamenti: {esito.avvisi}")
    _, esito_uno = evento_valido(url_ufficiale=REGOLAMENTO, fonti=fonti(LISTA, REGOLAMENTO))
    if esito_uno.avvisi:
        raise AssertionError(f"lo stesso regolamento in url_ufficiale e nelle fonti non deve dare avvisi: {esito_uno.avvisi}")


def prova_indirizzo_che_somiglia_a_un_regolamento() -> None:
    strano = "https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif="
    evento, esito = evento_valido(url_ufficiale=strano, fonti=fonti(LISTA))
    uguale(genera_ics.collegamenti_descrizione(evento), [("URL", strano)], "indirizzo non riconosciuto come regolamento")
    if not any("somiglia a un regolamento" in avviso for avviso in esito.avvisi):
        raise AssertionError(f"manca l'avviso sull'indirizzo non riconosciuto: {esito.avvisi}")


def prova_i_link_chiudono_la_descrizione() -> None:
    evento, _ = evento_valido(url_ufficiale=ORGANIZZATORE, fonti=fonti(LISTA, REGOLAMENTO))
    righe = genera_ics.descrizione_evento(evento).split("\n")
    uguale(righe[-2:], [f"[URL] {ORGANIZZATORE}", f"[Regolamento FISR] {REGOLAMENTO}"], "ultime due righe della descrizione")
    uguale(righe[-3], "[Informazioni] Ritrovo alle 8.", "riga prima dei link")
    uguale(righe[0], "[Categorie ammesse] Master", "prima riga della descrizione")


def riga_scadenza(**modifiche) -> str:
    """La riga della scadenza nella descrizione, o stringa vuota se non c'è."""
    evento, _ = evento_valido(**modifiche)
    return next((riga for riga in genera_ics.descrizione_evento(evento).split("\n") if riga.startswith("[Scadenza iscrizioni]")), "")


def prova_iscrizione_alle_gare_federali() -> None:
    frase = f"[Scadenza iscrizioni] 20/05/2027 ({genera_ics.TESTO_ISCRIZIONE_FEDERALE})"
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20"), frase, "gara della lista federale")
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20", fonti=fonti(REGOLAMENTO)), frase, "gara con il solo regolamento tra le fonti")
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20", url_ufficiale=ALTRO_REGOLAMENTO, fonti=fonti(ORGANIZZATORE)), frase, "gara con il regolamento come link principale")
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20", fonti=fonti("https://www.fisr.it/corsa/comunicati-ufficiali/category/601-2026.html?download=13652")), frase, "gara con un comunicato FISR")
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20", fonti=fonti(ORGANIZZATORE), paese="DE", url_iscrizione=ISCRIZIONE), "[Scadenza iscrizioni] 20/05/2027", "gara estera: nessuna frase")
    uguale(riga_scadenza(scadenza_iscrizione="2027-05-20", fonti=fonti("https://fisr.info.esempio.example/gara", "https://esempio.example/?r=www.fisr.info")), "[Scadenza iscrizioni] 20/05/2027", "indirizzi che contengono fisr.info senza esserlo")
    uguale(riga_scadenza(), "", "gara federale senza scadenza: nessuna riga")


def testo_yaml(voce: dict) -> str:
    righe = []
    for indice, (chiave, valore) in enumerate(voce.items()):
        inizio = "- " if indice == 0 else "  "
        if chiave == "fonti":
            righe.append(f"{inizio}fonti:")
            for fonte in valore:
                righe.append(f"    - url: \"{fonte['url']}\"")
                righe.append(f"      letto_il: {fonte['letto_il']}")
        elif isinstance(valore, list):
            righe.append(f"{inizio}{chiave}: [" + ", ".join(f'"{elemento}"' for elemento in valore) + "]")
        elif chiave in {"data_inizio", "data_fine", "scadenza_iscrizione", "verificato_il"} and valore:
            righe.append(f"{inizio}{chiave}: {valore}")
        else:
            righe.append(f"{inizio}{chiave}: \"{valore}\"")
    return "\n".join(righe) + "\n"


def prova_file_ics_per_intero() -> None:
    voci = [
        voce_grezza(id="2027-05-28-prova-con-due-link", nome="Gara con due link", url_ufficiale=ORGANIZZATORE, scadenza_iscrizione="2027-05-20",
                    fonti=fonti(LISTA, REGOLAMENTO, ORGANIZZATORE)),
        voce_grezza(id="2027-05-28-prova-con-il-solo-regolamento", nome="Gara con il solo regolamento", url_ufficiale=ALTRO_REGOLAMENTO,
                    fonti=fonti(LISTA, ALTRO_REGOLAMENTO)),
        voce_grezza(id="2027-05-28-prova-esclusa", nome="Gara esclusa", stato="escluso", categorie=[], url_ufficiale=REGOLAMENTO,
                    fonti=fonti(LISTA, REGOLAMENTO)),
        voce_grezza(id="2027-05-28-prova-in-austria", nome="Gara in Austria", paese="AT", stato="da_verificare", categorie=[], prova="",
                    verificato_il="", url_ufficiale=ORGANIZZATORE, fonti=fonti(ORGANIZZATORE)),
    ]
    with tempfile.TemporaryDirectory() as cartella:
        ingresso = Path(cartella) / "eventi.yaml"
        uscita = Path(cartella) / "uscita"
        ingresso.write_text("".join(testo_yaml(voce) for voce in voci), encoding="utf-8")
        esecuzione = subprocess.run([sys.executable, str(PERCORSO_SCRIPT), "--ingresso", str(ingresso), "--uscita", str(uscita),
                                     "--url-base", "https://prova.example/calendario", "--oggi", "2027-01-01"], capture_output=True, text=True, timeout=120)
        if esecuzione.returncode != 0:
            raise AssertionError(f"genera_ics.py è uscito con {esecuzione.returncode}:\n{esecuzione.stdout}\n{esecuzione.stderr}")
        calendario = Calendar.from_ical((uscita / "calendario.ics").read_bytes())
        eventi = {str(componente.get("summary")): componente for componente in calendario.walk("VEVENT")}
        pagina = (uscita / "index.html").read_text(encoding="utf-8")
    titolo_austria = "🇦🇹 [da verificare] Gara in Austria"
    uguale(sorted(eventi), sorted(["Gara con due link", "Gara con il solo regolamento", titolo_austria]), "titoli degli eventi pubblicati, riletti dal file .ics")
    if f'<a href="{ORGANIZZATORE}">{titolo_austria}</a>' not in pagina:
        raise AssertionError("nella pagina il nome dell'evento in Austria deve avere la bandiera, come nel calendario")

    due_link = eventi["Gara con due link"]
    uguale(str(due_link.get("description")).split("\n")[-2:], [f"[URL] {ORGANIZZATORE}", f"[Regolamento FISR] {REGOLAMENTO}"],
           "ultime righe della descrizione riletta dal file (due link)")
    uguale(str(due_link.get("url")), ORGANIZZATORE, "proprietà URL riletta dal file (due link)")
    if f"[Scadenza iscrizioni] 20/05/2027 ({genera_ics.TESTO_ISCRIZIONE_FEDERALE})" not in str(due_link.get("description")).split("\n"):
        raise AssertionError("nella descrizione riletta dal file manca la frase sulle iscrizioni accanto alla scadenza")

    solo_regolamento = eventi["Gara con il solo regolamento"]
    uguale(str(solo_regolamento.get("description")).split("\n")[-1], f"[Regolamento FISR] {ALTRO_REGOLAMENTO}",
           "ultima riga della descrizione riletta dal file (solo regolamento)")
    if "[URL]" in str(solo_regolamento.get("description")):
        raise AssertionError("la voce con il solo regolamento non deve avere la riga [URL]")
    uguale(str(solo_regolamento.get("url")), ALTRO_REGOLAMENTO, "proprietà URL riletta dal file (solo regolamento)")

    if f'<a href="{ORGANIZZATORE}">Gara con due link</a>' not in pagina:
        raise AssertionError("nella pagina il nome dell'evento con due link deve puntare alla pagina dell'organizzatore")


def errori_di(**modifiche) -> list[str]:
    """Gli errori di validazione di una voce di prova (lista vuota se la voce è valida)."""
    esito = genera_ics.Esito()
    genera_ics.converti_evento(voce_grezza(**modifiche), 1, esito)
    return list(esito.errori)


def prova_paese_fuori_perimetro_solo_per_le_voci_escluse() -> None:
    """Decisione 2026-11-22: un'uscita fuori perimetro resta nel file come voce esclusa, per non riproporla."""
    esclusa = {"paese": "PL", "stato": "escluso", "categorie": [], "prova": "Fuori perimetro: Lontanopoli (Polonia)."}
    uguale(errori_di(**esclusa), [], "voce esclusa con un paese fuori perimetro")
    for stato in ("annunciato", "da_verificare", "confermato", "annullato"):
        categorie = ["master"] if stato == "confermato" else []
        if not any("fuori perimetro" in errore for errore in errori_di(paese="PL", stato=stato, categorie=categorie)):
            raise AssertionError(f"una voce '{stato}' con paese PL doveva essere rifiutata")
    if not any("due lettere" in errore for errore in errori_di(**{**esclusa, "paese": "Polonia"})):
        raise AssertionError("un paese che non è un codice di due lettere doveva essere rifiutato anche per una voce esclusa")
    uguale(errori_di(paese="AT"), [], "un paese del perimetro resta valido per ogni stato")


def prova_pattinata_annunciata() -> None:
    """Decisione 2026-11-22: una pattinata di cui si sa solo la data entra come 'annunciato', senza categorie né prova; la fonte è il calendario con l'identificativo dell'evento come frammento dell'indirizzo."""
    calendario = "https://calendar.google.com/calendar/ical/prova%40group.calendar.google.com/public/basic.ics#abc123@google.com"
    pagina = "https://movimento-di-prova.example/eventi/"
    evento, esito = evento_valido(id="2027-05-28-pattinata-val-prova", nome="Pattinata – Val di Prova", tipo="pattinata", stato="annunciato", categorie=[],
                                  distanze=[], prova="", verificato_il="", note="", url_ufficiale=pagina, fonti=fonti(calendario))
    uguale(esito.errori, [], "errori di validazione")
    uguale(genera_ics.titolo_evento(evento), "Pattinata – Val di Prova", "titolo senza prefisso di stato")
    descrizione = genera_ics.descrizione_evento(evento).splitlines()
    uguale(descrizione[0], "[Categorie ammesse] Pattinata non competitiva", "prima riga della descrizione")
    uguale(descrizione[-1], f"[URL] {pagina}", "ultima riga della descrizione")
    uguale(genera_ics.collegamenti_descrizione(evento), [("URL", pagina)], "link della descrizione")


def prova_bandiera_nel_titolo() -> None:
    # Le bandiere attese sono scritte a mano, così la prova non ripete il calcolo dello script.
    attese = {"CH": "🇨🇭", "ES": "🇪🇸", "PT": "🇵🇹", "FR": "🇫🇷", "AT": "🇦🇹", "DE": "🇩🇪", "SI": "🇸🇮"}
    uguale(set(attese), genera_ics.PAESI_AMMESSI - {genera_ics.PAESE_SENZA_BANDIERA}, "paesi del perimetro con la bandiera")
    for paese, bandiera in attese.items():
        uguale(genera_ics.bandiera_paese(paese), bandiera, f"bandiera di {paese}")
        evento, _ = evento_valido(paese=paese)
        uguale(genera_ics.titolo_evento(evento), f"{bandiera} Gara di prova", f"titolo di una gara confermata in {paese}")
    evento, _ = evento_valido(id="2027-05-28-pattinata-weissensee", nome="Pattinata – Weissensee", paese="AT", tipo="pattinata",
                              stato="da_verificare", categorie=[], distanze=[], prova="", verificato_il="", fonti=fonti(ORGANIZZATORE))
    uguale(genera_ics.titolo_evento(evento), "🇦🇹 [da verificare] Pattinata – Weissensee", "la bandiera viene prima del prefisso dello stato")
    evento, _ = evento_valido(stato="annullato")
    uguale(genera_ics.titolo_evento(evento), "[ANNULLATA] Gara di prova", "un evento in Italia non ha la bandiera")
    for codice in ("it", "ITA", "I", "", None):
        try:
            genera_ics.bandiera_paese(codice)
        except ValueError:
            continue
        raise AssertionError(f"bandiera_paese({codice!r}) doveva fermarsi")


def prova_sottrai_mesi() -> None:
    casi = {(date(2028, 9, 29), 16): date(2027, 5, 29), (date(2027, 4, 1), 16): date(2025, 12, 1), (date(2027, 12, 31), 12): date(2026, 12, 31),
            (date(2027, 6, 30), 16): date(2026, 2, 28), (date(2025, 6, 30), 16): date(2024, 2, 29), (date(2027, 5, 28), 0): date(2027, 5, 28)}
    for (giorno, mesi), atteso in casi.items():
        uguale(genera_ics.sottrai_mesi(giorno, mesi), atteso, f"{giorno} meno {mesi} mesi")
    try:
        genera_ics.sottrai_mesi(date(2027, 5, 28), -1)
    except ValueError:
        return
    raise AssertionError("sottrai_mesi con un numero negativo doveva fermarsi")


def prova_eventi_passati_da_oltre_16_mesi() -> None:
    """Decisione 2026-12-27: un evento resta pubblicato per 16 mesi dalla data di fine, poi esce dal calendario e dalla pagina; il file degli eventi non cambia."""
    uguale(genera_ics.MESI_DI_PERMANENZA, 16, "mesi di permanenza")
    voci = [
        voce_grezza(nome="Gara di due giorni"),                                                                     # finisce il 2027-05-29
        voce_grezza(id="2027-05-28-prova-un-giorno", nome="Gara di un giorno", data_fine="2027-05-28"),
        voce_grezza(id="2028-10-01-prova-futura", nome="Gara futura", data_inizio="2028-10-01", data_fine="2028-10-01"),
        voce_grezza(id="2027-05-01-prova-esclusa", nome="Gara esclusa", data_inizio="2027-05-01", data_fine="2027-05-01", stato="escluso", categorie=[]),
    ]
    attesi = {
        "2028-09-28": (["Gara di due giorni", "Gara di un giorno", "Gara futura"], 0),   # il giorno in cui la gara di un giorno compie 16 mesi: c'è ancora
        "2028-09-29": (["Gara di due giorni", "Gara futura"], 1),
        "2028-09-30": (["Gara futura"], 2),
        "2030-03-01": ([], 3),                                                          # nessun evento da mostrare: l'uscita resta valida
    }
    with tempfile.TemporaryDirectory() as cartella:
        ingresso = Path(cartella) / "eventi.yaml"
        ingresso.write_text("".join(testo_yaml(voce) for voce in voci), encoding="utf-8")
        prima = ingresso.read_bytes()

        def esegui(oggi: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(PERCORSO_SCRIPT), "--ingresso", str(ingresso), "--uscita", str(Path(cartella) / "uscita"), "--oggi", oggi],
                                  capture_output=True, text=True, timeout=120)

        for oggi, (nomi, tolti) in attesi.items():
            esecuzione = esegui(oggi)
            uguale(esecuzione.returncode, 0, f"codice di uscita con --oggi {oggi} ({esecuzione.stdout} {esecuzione.stderr})")
            calendario = Calendar.from_ical((Path(cartella) / "uscita" / "calendario.ics").read_bytes())
            pagina = (Path(cartella) / "uscita" / "index.html").read_text(encoding="utf-8")
            uguale(sorted(str(c.get("summary")) for c in calendario.walk("VEVENT")), nomi, f"eventi nel calendario il {oggi}")
            uguale(sorted(voce["nome"] for voce in voci if voce["nome"] in pagina), nomi, f"eventi nella pagina il {oggi}")
            if f"finiti da più di 16 mesi: {tolti}\n" not in esecuzione.stdout or f"eventi pubblicati: {len(nomi)}\n" not in esecuzione.stdout:
                raise AssertionError(f"i conti del rapporto del {oggi} non tornano: {esecuzione.stdout}")
        for sbagliata in ("28/09/2028", "2028-02-30", ""):
            uguale(esegui(sbagliata).returncode, 2, f"codice di uscita con --oggi {sbagliata!r}")
        uguale(ingresso.read_bytes(), prima, "eventi.yaml dopo le esecuzioni")


def prova_nessun_avviso_nel_calendario() -> None:
    """Decisione 2026-12-28: il calendario generato non ha avvisi e, se una modifica ne aggiungesse uno, la verifica dell'uscita lo rifiuterebbe."""
    evento, _ = evento_valido()

    def errori_della_verifica(con_avviso: bool) -> list[str]:
        calendario = genera_ics.costruisci_calendario([evento], "")
        if con_avviso:
            avviso = Alarm()
            avviso.add("action", "DISPLAY")
            avviso.add("description", "Avviso di prova")
            avviso.add("trigger", timedelta(days=-1))
            calendario.walk("VEVENT")[0].add_component(avviso)
        with tempfile.TemporaryDirectory() as cartella:
            percorso = Path(cartella) / "calendario.ics"
            percorso.write_bytes(calendario.to_ical())
            esito_verifica = genera_ics.Esito()
            genera_ics.verifica_ics(percorso, [evento], esito_verifica)
        return esito_verifica.errori

    uguale(errori_della_verifica(con_avviso=False), [], "errori della verifica sul calendario generato")
    errori = errori_della_verifica(con_avviso=True)
    if len(errori) != 1 or "VALARM: 1" not in errori[0]:
        raise AssertionError(f"un calendario con un avviso doveva dare un solo errore, sul VALARM; trovati {errori}")


PROVE = [
    prova_riconosce_il_regolamento,
    prova_solo_regolamento,
    prova_organizzatore_e_regolamento,
    prova_solo_organizzatore,
    prova_nessun_link,
    prova_iscrizione_al_posto_del_link_ufficiale,
    prova_regolamento_ufficiale_con_iscrizione,
    prova_due_regolamenti_diversi,
    prova_indirizzo_che_somiglia_a_un_regolamento,
    prova_i_link_chiudono_la_descrizione,
    prova_iscrizione_alle_gare_federali,
    prova_file_ics_per_intero,
    prova_paese_fuori_perimetro_solo_per_le_voci_escluse,
    prova_pattinata_annunciata,
    prova_bandiera_nel_titolo,
    prova_sottrai_mesi,
    prova_eventi_passati_da_oltre_16_mesi,
    prova_nessun_avviso_nel_calendario,
]


def principale() -> int:
    fallite = 0
    for prova in PROVE:
        try:
            prova()
        except AssertionError as errore:
            fallite += 1
            print(f"FALLITA  {prova.__name__}: {errore}")
        except Exception as errore:  # noqa: BLE001 — un errore imprevisto è una prova fallita, non un'interruzione
            fallite += 1
            print(f"ERRORE   {prova.__name__}: {type(errore).__name__}: {errore}")
        else:
            print(f"ok       {prova.__name__}")
    print(f"{len(PROVE) - fallite}/{len(PROVE)} prove superate")
    return 1 if fallite else 0


if __name__ == "__main__":
    sys.exit(principale())
