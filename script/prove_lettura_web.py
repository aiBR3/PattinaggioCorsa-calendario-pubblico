#!/usr/bin/env python3
"""
prove_lettura_web.py — prove automatiche di lettura_web.py su risposte costruite.

Non legge la rete: al posto di urllib.request.urlopen usa una funzione finta che restituisce, una dopo l'altra, le risposte o gli errori preparati, e ricorda le richieste ricevute. Protegge la decisione del proprietario del 2026-12-12 (script/LEGGIMI.md, "Lettura delle pagine web"):
  - dopo un errore di certificato in https si rilegge una volta lo stesso indirizzo in http, e la risposta lo dice;
  - dopo un rifiuto 403, 406 o 999 si riprova una volta con l'altra identità onesta, mai con quella di un browser;
  - nessun ripiego per gli altri errori, per un 429, né per una richiesta con credenziali;
  - un sito che devia su http una richiesta https resta rifiutato da arrivo_ammesso().
Gli indirizzi usati qui sono inventati.

Uso:
    python3 script/prove_lettura_web.py

Esce con 0 se tutte le prove passano, con 1 altrimenti (dopo averle elencate tutte).
"""

from __future__ import annotations

import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

CARTELLA_SCRIPT = Path(__file__).resolve().parent
if not (CARTELLA_SCRIPT / "lettura_web.py").is_file():
    sys.exit(f"Non trovo lettura_web.py in {CARTELLA_SCRIPT}")
sys.path.insert(0, str(CARTELLA_SCRIPT))

import lettura_web as w  # noqa: E402 — va importato dopo aver aggiunto la cartella degli script al percorso

INDIRIZZO = "https://club-di-prova.example/eventi/?pagina=2"
INDIRIZZO_HTTP = "http://club-di-prova.example/eventi/?pagina=2"
IDENTITA_SCRIPT = "PattinaggioCorsa-calendario-pubblico (script/prove)"


class RispostaFinta:
    """Ciò che serve di una risposta: l'indirizzo finale e la possibilità di segnarle un attributo."""

    def __init__(self, indirizzo: str = INDIRIZZO):
        self.indirizzo = indirizzo

    def geturl(self) -> str:
        return self.indirizzo


class RispostaSenzaAttributi:
    __slots__ = ("indirizzo",)

    def __init__(self, indirizzo: str = INDIRIZZO):
        self.indirizzo = indirizzo


def errore_certificato() -> urllib.error.URLError:
    return urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1006)"))


def avviso_del_proxy() -> urllib.error.URLError:
    return urllib.error.URLError(ssl.SSLError(1, "[SSL: TLSV1_ALERT_CERTIFICATE_EXPIRED] tlsv1 alert certificate expired (_ssl.c:2580)"))


def rifiuto(codice: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(INDIRIZZO, codice, "rifiutato", None, None)


def principale() -> int:
    esiti: list[bool] = []
    richieste: list[urllib.request.Request] = []
    messaggi: list[str] = []

    def verifica(nome: str, condizione: bool, dettaglio: object = "") -> None:
        esiti.append(bool(condizione))
        print(("ok      " if condizione else "FALLITA ") + nome + ("" if condizione else f"  →  {dettaglio!r}"))

    def rete(*esiti_preparati):
        """Una funzione finta al posto di urlopen: a ogni chiamata il prossimo esito preparato (una risposta o un errore da sollevare)."""
        coda = list(esiti_preparati)
        richieste.clear()
        messaggi.clear()

        def apri_rete(richiesta, timeout=0):
            richieste.append(richiesta)
            if not coda:
                raise AssertionError("chiamata alla rete non prevista")
            esito = coda.pop(0)
            if isinstance(esito, BaseException):
                raise esito
            return esito
        return apri_rete

    def apri(richiesta, *esiti_preparati):
        return w.apri(richiesta, timeout=5, apri_rete=rete(*esiti_preparati), registra=messaggi.append)

    def errore_di(richiesta, *esiti_preparati) -> BaseException | None:
        try:
            apri(richiesta, *esiti_preparati)
        except BaseException as errore:  # noqa: BLE001 — qui si vuole proprio l'errore, qualunque sia
            return errore
        return None

    def nuova(indirizzo: str = INDIRIZZO, **parole) -> urllib.request.Request:
        intestazioni = {"User-Agent": IDENTITA_SCRIPT, "Accept": "text/html"} | parole.pop("intestazioni", {})
        return urllib.request.Request(indirizzo, headers=intestazioni, **parole)

    # --- 1. Senza errori non cambia nulla ------------------------------------------------------------------------------
    risposta = apri(nuova(), RispostaFinta())
    verifica("1. una risposta buona arriva con una sola richiesta, all'indirizzo chiesto, con l'identità dello script",
             len(richieste) == 1 and richieste[0].full_url == INDIRIZZO and richieste[0].get_header("User-agent") == IDENTITA_SCRIPT, [r.full_url for r in richieste])
    verifica("1. la risposta dice che non è stata letta in http", risposta.ripiego_http is False and messaggi == [], (risposta.ripiego_http, messaggi))

    # --- 2. Errore di certificato: una volta in http --------------------------------------------------------------------
    risposta = apri(nuova(), errore_certificato(), RispostaFinta(INDIRIZZO_HTTP))
    verifica("2. dopo un errore di certificato si rilegge lo stesso indirizzo in http, una volta sola",
             [r.full_url for r in richieste] == [INDIRIZZO, INDIRIZZO_HTTP], [r.full_url for r in richieste])
    verifica("2. la richiesta in http tiene identità e intestazioni dello script", richieste[1].get_header("User-agent") == IDENTITA_SCRIPT and richieste[1].get_header("Accept") == "text/html", richieste[1].header_items())
    verifica("2. la risposta dice che è stata letta in http, e il ripiego è scritto nel log", risposta.ripiego_http is True and len(messaggi) == 1 and "errore di certificato" in messaggi[0] and "http://" in messaggi[0], messaggi)
    risposta = apri(nuova(), avviso_del_proxy(), RispostaFinta(INDIRIZZO_HTTP))
    verifica("2. vale anche per l'avviso di certificato scaduto mandato da un proxy", risposta.ripiego_http is True and len(richieste) == 2, len(richieste))
    corpo = b"anno=2027&regione=7"
    apri(nuova(data=corpo, method="POST"), errore_certificato(), RispostaFinta(INDIRIZZO_HTTP))
    verifica("2. un POST resta un POST con lo stesso corpo", richieste[1].get_method() == "POST" and richieste[1].data == corpo, (richieste[1].get_method(), richieste[1].data))
    apri(nuova("https://club-di-prova.example:443/eventi/"), errore_certificato(), RispostaFinta("http://club-di-prova.example/eventi/"))
    verifica("2. la porta 443 scritta nell'indirizzo non passa in http", richieste[1].full_url == "http://club-di-prova.example/eventi/", richieste[1].full_url)
    errore = errore_di(nuova(), errore_certificato(), errore_certificato())
    verifica("2. se anche http dà un errore di certificato, l'errore arriva a chi chiama dopo due richieste", isinstance(errore, urllib.error.URLError) and len(richieste) == 2, (errore, len(richieste)))

    # --- 3. Quando il ripiego in http non si fa ----------------------------------------------------------------------------
    casi_senza_http = {
        "un errore che non è di certificato (connessione rifiutata)": (nuova(), urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))),
        "un tempo scaduto": (nuova(), TimeoutError("lento")),
        "un indirizzo già in http": (nuova(INDIRIZZO_HTTP), errore_certificato()),
        "una porta diversa da 443": (nuova("https://club-di-prova.example:8443/eventi/"), errore_certificato()),
        "una richiesta con Authorization": (nuova(intestazioni={"Authorization": "Bearer segreto"}), errore_certificato()),
        "una richiesta con Cookie": (nuova(intestazioni={"Cookie": "sessione=1"}), errore_certificato()),
        "utente e password nell'indirizzo": (nuova("https://utente:segreto@club-di-prova.example/"), errore_certificato()),
    }
    for nome, (richiesta, problema) in casi_senza_http.items():
        errore = errore_di(richiesta, problema)
        verifica(f"3. nessun ripiego in http per {nome}: l'errore arriva com'è, dopo una sola richiesta", errore is problema and len(richieste) == 1 and messaggi == [], (errore, len(richieste), messaggi))

    # --- 4. Rifiuto 403, 406 o 999: una volta con l'altra identità ----------------------------------------------------------
    for codice in (403, 406, 999):
        apri(nuova(), rifiuto(codice), RispostaFinta())
        verifica(f"4. dopo un {codice} si riprova una volta con l'identità alternativa, stesse intestazioni e stesso indirizzo",
                 len(richieste) == 2 and richieste[1].full_url == INDIRIZZO and richieste[1].get_header("User-agent") == w.IDENTITA_ALTERNATIVA and richieste[1].get_header("Accept") == "text/html",
                 [(r.full_url, r.header_items()) for r in richieste])
        verifica(f"4. il cambio d'identità dopo un {codice} è scritto nel log", len(messaggi) == 1 and f"HTTP {codice}" in messaggi[0], messaggi)
    apri(nuova(intestazioni={"User-Agent": w.IDENTITA_ALTERNATIVA}), rifiuto(403), RispostaFinta())
    verifica("4. chi parte dall'identità alternativa riprova con quella del progetto", richieste[1].get_header("User-agent") == w.IDENTITA_PROGETTO, richieste[1].get_header("User-agent"))
    verifica("4. le due identità dicono chi legge e non imitano un browser", all("PattinaggioCorsa-calendario-pubblico" in identita and w.INDIRIZZO_PROGETTO in identita and "Chrome" not in identita and "Safari" not in identita and "Firefox" not in identita for identita in (w.IDENTITA_PROGETTO, w.IDENTITA_ALTERNATIVA)), (w.IDENTITA_PROGETTO, w.IDENTITA_ALTERNATIVA))
    secondo = rifiuto(403)
    errore = errore_di(nuova(), rifiuto(403), secondo)
    verifica("4. se anche l'altra identità è rifiutata, arriva il secondo rifiuto e non ci sono altri tentativi", errore is secondo and len(richieste) == 2, (errore, len(richieste)))
    for codice in (429, 404, 410, 500):
        problema = rifiuto(codice)
        errore = errore_di(nuova(), problema)
        verifica(f"4. nessun cambio d'identità dopo un {codice}", errore is problema and len(richieste) == 1, (errore, len(richieste)))
    problema = rifiuto(403)
    errore = errore_di(nuova(intestazioni={"Authorization": "Bearer segreto"}), problema)
    verifica("4. nessun cambio d'identità per una richiesta con credenziali", errore is problema and len(richieste) == 1, (errore, len(richieste)))

    # --- 5. I due ripieghi insieme ------------------------------------------------------------------------------------------
    risposta = apri(nuova(), errore_certificato(), rifiuto(403), RispostaFinta(INDIRIZZO_HTTP))
    verifica("5. errore di certificato e poi 403 in http: tre richieste, l'ultima in http con l'identità alternativa",
             len(richieste) == 3 and richieste[2].full_url == INDIRIZZO_HTTP and richieste[2].get_header("User-agent") == w.IDENTITA_ALTERNATIVA and risposta.ripiego_http is True,
             [(r.full_url, r.get_header("User-agent")) for r in richieste])

    # --- 6. Controlli su ciò che riceve e restituisce ----------------------------------------------------------------------
    for nome, argomenti in {"un indirizzo al posto della richiesta": (INDIRIZZO, 5), "un timeout zero": (nuova(), 0), "un timeout negativo": (nuova(), -1), "un timeout non numerico": (nuova(), "60"), "un timeout vero/falso": (nuova(), True)}.items():
        try:
            w.apri(*argomenti, apri_rete=rete(RispostaFinta()), registra=messaggi.append)
            fermato = False
        except (TypeError, ValueError):
            fermato = True
        verifica(f"6. si ferma con un errore chiaro per {nome}, senza chiamare la rete", fermato and richieste == [], (fermato, len(richieste)))
    errore = errore_di(nuova(), None)
    verifica("6. una risposta vuota dall'apertura è un errore chiaro", isinstance(errore, RuntimeError) and "nessuna risposta" in str(errore), errore)
    errore = errore_di(nuova(), RispostaSenzaAttributi())
    verifica("6. una risposta a cui non si può segnare il ripiego è un errore chiaro", isinstance(errore, RuntimeError) and "segnare" in str(errore), errore)

    # --- 7. Arrivo ammesso ------------------------------------------------------------------------------------------------------
    letta_in_http = RispostaFinta("http://www.fisr.it/pagina")
    letta_in_http.ripiego_http = True
    deviata_su_http = RispostaFinta("http://www.fisr.it/pagina")
    deviata_su_http.ripiego_http = False
    in_https = RispostaFinta("https://WWW.FISR.IT/pagina")
    in_https.ripiego_http = False
    altro_sito = RispostaFinta("https://esempio.example/pagina")
    altro_sito.ripiego_http = False
    altro_sito_in_http = RispostaFinta("http://esempio.example/pagina")
    altro_sito_in_http.ripiego_http = True
    verifica("7. ammessa una risposta in https dal dominio atteso (maiuscole indifferenti)", w.arrivo_ammesso(in_https, "www.fisr.it"))
    verifica("7. ammessa una risposta in http quando è il ripiego dopo un errore di certificato", w.arrivo_ammesso(letta_in_http, "www.fisr.it"))
    verifica("7. rifiutata una richiesta https che il sito ha deviato su http", not w.arrivo_ammesso(deviata_su_http, "www.fisr.it"))
    verifica("7. rifiutata una risposta da un altro dominio, in https o in http", not w.arrivo_ammesso(altro_sito, "www.fisr.it") and not w.arrivo_ammesso(altro_sito_in_http, "www.fisr.it"))
    verifica("7. rifiutata una risposta in http senza il segno del ripiego", not w.arrivo_ammesso(RispostaFinta("http://www.fisr.it/pagina"), "www.fisr.it"))

    fallite = esiti.count(False)
    print(f"{len(esiti) - fallite}/{len(esiti)} prove superate")
    return 1 if fallite else 0


if __name__ == "__main__":
    sys.exit(principale())
