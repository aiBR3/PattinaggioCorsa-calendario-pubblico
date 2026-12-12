#!/usr/bin/env python3
"""lettura_web.py — apre una richiesta HTTP con i due ripieghi che valgono per tutti gli script che leggono pagine pubbliche: dopo un errore di certificato in https, lo stesso indirizzo in http; dopo un rifiuto 403, 406 o 999 (il codice con cui alcuni hosting, come Aruba, respingono i programmi), la stessa richiesta con l'altra identità onesta. Le regole e il perché stanno in script/LEGGIMI.md, "Lettura delle pagine web".

Uso, al posto di urllib.request.urlopen(richiesta, timeout=60):

    risposta = lettura_web.apri(richiesta, timeout=60)

I tentativi per un sito che non risponde restano a ciascuno script: questo modulo fa al massimo i due ripieghi, una volta ciascuno, e lo scrive su stderr (nel log del job). La risposta ha l'attributo `ripiego_http`, vero solo se è stata letta in http dopo un errore di certificato: `arrivo_ammesso()` lo usa per distinguere il ripiego voluto da un sito che devia la richiesta su http. Una richiesta con credenziali (intestazioni Authorization, Cookie, Proxy-Authorization, oppure utente e password nell'indirizzo) non ha nessun ripiego: in http viaggerebbero in chiaro. Dopo un 429 (troppe richieste) l'identità non cambia: sarebbe aggirare un limite che il sito mette apposta.
"""

from __future__ import annotations

import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

INDIRIZZO_PROGETTO = "https://github.com/aiBR3/PattinaggioCorsa-calendario-pubblico"
IDENTITA_PROGETTO = f"PattinaggioCorsa-calendario-pubblico/1.0 (+{INDIRIZZO_PROGETTO})"
IDENTITA_ALTERNATIVA = f"Mozilla/5.0 (compatible; PattinaggioCorsa-calendario-pubblico/1.0; +{INDIRIZZO_PROGETTO})"
CODICI_ALTRA_IDENTITA = frozenset({403, 406, 999})
INTESTAZIONI_CON_CREDENZIALI = frozenset({"authorization", "cookie", "proxy-authorization"})


def registra_su_stderr(messaggio: str) -> None:
    print(f"lettura_web: {messaggio}", file=sys.stderr)


def errore_di_certificato(errore: BaseException) -> bool:
    """Vero se l'errore viene dal certificato del sito: scaduto, non valido o non verificabile. Riconosce sia l'errore di verifica di Python sia l'avviso TLS che manda un proxy quando è lui a verificare il certificato."""
    if isinstance(errore, urllib.error.HTTPError):
        return False
    motivo = errore.reason if isinstance(errore, urllib.error.URLError) else errore
    if isinstance(motivo, ssl.SSLCertVerificationError):
        return True
    return isinstance(motivo, ssl.SSLError) and "CERTIFICATE" in str(motivo).upper()


def ha_credenziali(richiesta: urllib.request.Request) -> bool:
    intestazioni = {nome.lower() for nome, _ in richiesta.header_items()}
    parti = urllib.parse.urlsplit(richiesta.full_url)
    return bool(intestazioni & INTESTAZIONI_CON_CREDENZIALI) or parti.username is not None or parti.password is not None


def indirizzo_in_http(indirizzo: str) -> str | None:
    """Lo stesso indirizzo in http, oppure None se non si può: non è https, oppure ha una porta diversa da 443."""
    parti = urllib.parse.urlsplit(indirizzo)
    if parti.scheme.lower() != "https" or not parti.hostname:
        return None
    try:
        porta = parti.port
    except ValueError:
        return None
    if porta not in (None, 443):
        return None
    ospite = parti.hostname if ":" not in parti.hostname else f"[{parti.hostname}]"
    return urllib.parse.urlunsplit(("http", ospite, parti.path, parti.query, parti.fragment))


def copia_richiesta(richiesta: urllib.request.Request, *, indirizzo: str | None = None, identita: str | None = None) -> urllib.request.Request:
    """Una richiesta nuova con le stesse intestazioni, lo stesso corpo e lo stesso metodo; cambiano solo l'indirizzo o l'identità, se indicati."""
    intestazioni = {nome: valore for nome, valore in richiesta.headers.items() if identita is None or nome.lower() != "user-agent"}
    if identita is not None:
        intestazioni["User-Agent"] = identita
    return urllib.request.Request(indirizzo or richiesta.full_url, data=richiesta.data, headers=intestazioni, method=richiesta.get_method())


def altra_identita(richiesta: urllib.request.Request) -> str:
    attuale = richiesta.get_header("User-agent", "")
    return IDENTITA_PROGETTO if attuale == IDENTITA_ALTERNATIVA else IDENTITA_ALTERNATIVA


def _apri_con_altra_identita(richiesta, timeout: float, apri_rete: Callable, registra: Callable[[str], None]):
    try:
        return apri_rete(richiesta, timeout=timeout)
    except urllib.error.HTTPError as rifiuto:
        if rifiuto.code not in CODICI_ALTRA_IDENTITA or ha_credenziali(richiesta):
            raise
        try:
            rifiuto.close()
        except Exception:  # noqa: BLE001 — chiudere la risposta del rifiuto è solo pulizia: un errore qui non cambia l'esito
            pass
        identita = altra_identita(richiesta)
        registra(f"{richiesta.full_url}: rifiutato con HTTP {rifiuto.code}, riprovato una volta con l'identità «{identita}»")
        return apri_rete(copia_richiesta(richiesta, identita=identita), timeout=timeout)


def apri(richiesta: urllib.request.Request, timeout: float, apri_rete: Callable | None = None, registra: Callable[[str], None] | None = None):
    """Apre la richiesta come urllib.request.urlopen, con i due ripieghi. Solleva gli stessi errori di urlopen quando nemmeno i ripieghi riescono, o quando non si applicano. `apri_rete` e `registra` servono alle prove."""
    if not isinstance(richiesta, urllib.request.Request):
        raise TypeError(f"lettura_web.apri vuole un urllib.request.Request, non {type(richiesta).__name__}")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError(f"lettura_web.apri vuole un timeout positivo in secondi, non {timeout!r}")
    apri_rete = apri_rete or urllib.request.urlopen
    registra = registra or registra_su_stderr
    try:
        risposta = _apri_con_altra_identita(richiesta, timeout, apri_rete, registra)
        ripiego_http = False
    except (urllib.error.URLError, OSError) as errore:
        indirizzo = indirizzo_in_http(richiesta.full_url)
        if not errore_di_certificato(errore) or indirizzo is None or ha_credenziali(richiesta):
            raise
        motivo = errore.reason if isinstance(errore, urllib.error.URLError) else errore
        registra(f"{richiesta.full_url}: errore di certificato ({str(motivo)[:160]}), riletto una volta in http://")
        risposta = _apri_con_altra_identita(copia_richiesta(richiesta, indirizzo=indirizzo), timeout, apri_rete, registra)
        ripiego_http = True
    if risposta is None:
        raise RuntimeError(f"{richiesta.full_url}: l'apertura non ha restituito nessuna risposta")
    try:
        risposta.ripiego_http = ripiego_http
    except AttributeError as errore:
        raise RuntimeError(f"{richiesta.full_url}: alla risposta non si può segnare se è stata letta in http ({errore})") from errore
    return risposta


def arrivo_ammesso(risposta, dominio: str) -> bool:
    """Vero se l'indirizzo finale della risposta (dopo i reindirizzamenti) è sul dominio atteso, in https, oppure in http solo quando è stato il ripiego dopo un errore di certificato. Un sito che devia una richiesta https su http resta rifiutato."""
    arrivo = urllib.parse.urlsplit(risposta.geturl())
    if (arrivo.hostname or "").lower() != dominio.lower():
        return False
    schema = arrivo.scheme.lower()
    return schema == "https" or (schema == "http" and getattr(risposta, "ripiego_http", False) is True)
