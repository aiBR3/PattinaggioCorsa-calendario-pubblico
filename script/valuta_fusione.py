#!/usr/bin/env python3
"""
valuta_fusione.py — per ogni pull request automatica aperta dice se si fonderebbe da sola e perché, in un commento sulla PR (uno per PR, aggiornato quando cambia). Non fonde, non approva e non tocca i rami. I criteri e il perché di ognuno: script/LEGGIMI.md, "Valutazione della fusione".

Non esegue mai codice della PR: unisce la PR a main con `git merge-tree` (senza toccare la cartella di lavoro), legge i file di dati dell'unione e rifà i controlli di `script/verifica.py` in una copia di main con sopra i soli file cambiati dalla PR, che devono essere file di dati delle eccezioni di CODEOWNERS.

Parla con GitHub solo con `gh api`, come segnala_guasti.py, da cui prende le chiamate e i controlli sulla forma delle risposte: REST per tutto, più una domanda GraphQL per PR per sapere se il testo della PR o un rapporto dell'agente sono stati modificati dopo essere stati scritti, perché REST non lo dice. Va lanciato dalla radice di un clone con la storia di main (nel workflow: actions/checkout con fetch-depth 0); i commit delle PR li scarica da sé.

L'account degli agenti (e delle chat) lo riconosce dal nome utente, che riceve con --account-agenti o dalla variabile d'ambiente ACCOUNT_AGENTI (nel workflow: la variabile del repository con lo stesso nome); il nome non sta in nessun file e lo script non lo scrive mai. Ogni altro collaboratore conta come una persona.

Uso:
  python3 script/valuta_fusione.py valuta [--pr N] [--repo R] [--account-agenti NOME] [--scrivi]
Senza --pr valuta tutte le PR aperte il cui ramo comincia come quello di un'automazione; con --pr solo quella. Senza --scrivi legge da GitHub, prova e stampa il commento che scriverebbe, senza scrivere. Esce con 0 quando ha finito, anche se nessuna PR si fonderebbe; con 1 quando non ha potuto fare il suo lavoro (ingressi non validi, git o gh che non rispondono, risposte di GitHub in una forma inattesa).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import yaml

CARTELLA_SCRIPT = Path(__file__).resolve().parent
if str(CARTELLA_SCRIPT) not in sys.path:
    sys.path.insert(0, str(CARTELLA_SCRIPT))
import segnala_guasti as sg  # noqa: E402  (chiamate a GitHub e controlli sulla forma delle risposte)

ErroreGuasti = sg.ErroreGuasti

SEGNO_COMMENTO = "<!-- valuta_fusione -->"
RAMO_PRINCIPALE = "main"
ESPRESSIONE_RAMO = re.compile(r"^(raccolta|societa|arricchimento|rilettura|scoperta)/(\d{4}-\d{2}-\d{2})$")
PREFISSI_AUTOMATICI = ("raccolta/", "societa/", "arricchimento/", "rilettura/", "scoperta/")


@dataclass(frozen=True)
class Automazione:
    """Che cosa ci si aspetta dalle PR di un ramo: chi le apre, quale agente vi scrive e in quale sezione mette i dubbi."""
    autore: str  # "bot" (il bot di Actions) oppure "agente" (l'account secondario di Claude, collaboratore del repository)
    testata_rapporto: str  # prima riga di un commento dell'agente su queste PR ("" se l'agente non vi commenta)
    sezione_dubbi: str  # titolo della sezione dei dubbi nei testi dell'agente ("" se nessun agente vi scrive)
    corpo_dell_agente: bool  # il testo della PR lo scrive l'agente
    serve_rapporto: bool  # senza un testo dell'agente la PR non si fonde (la raccolta aspetta l'arricchimento)
    chi_fa_push: frozenset = frozenset()  # chi può fare push sul ramo: "bot" e/o "agente"; un push di chiunque altro è un intervento


AUTOMAZIONI = {
    "raccolta": Automazione("bot", "## Arricchimento del ", "Dubbi per il proprietario", False, True, frozenset({"bot", "agente"})),
    "societa": Automazione("bot", "", "", False, False, frozenset({"bot"})),
    "arricchimento": Automazione("agente", "## Arricchimento del ", "Dubbi per il proprietario", True, True, frozenset({"agente"})),
    "rilettura": Automazione("agente", "## Da decidere", "Da decidere", True, True, frozenset({"agente"})),
    "scoperta": Automazione("agente", "", "Da decidere", True, True, frozenset({"agente"})),
}
ASSOCIAZIONI_DI_CHI_HA_ACCESSO = {"COLLABORATOR", "MEMBER"}  # chi può scrivere nel repository senza esserne il proprietario
ESPRESSIONE_NOME_UTENTE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

# File di dati che lo script sa leggere: dove sta l'elenco delle voci, qual è la loro chiave e, se la chiave può essere vuota, quale campo la sostituisce (dati/LEGGIMI.md; per le società senza codice FISR fa come raccogli_societa.py). None = file grezzo, senza voci da controllare.
FILE_DI_DATI = {
    "dati/eventi.yaml": ("", "id", ""),
    "dati/societa.yaml": ("", "codice_fisr", "nome_fisr"),
    "dati/segnalazioni.yaml": ("candidati", "id_segnalazione", ""),
    "dati/fisr_comunicati.yaml": ("comunicati", "id_scaricamento", ""),
    "dati/fisr_programmi_gare.yaml": ("programmi", "id_manif", ""),
    "dati/fisr_raccolta.json": None,
}
FILE_EVENTI = "dati/eventi.yaml"
ESPRESSIONE_ID_MANIF = re.compile(r"corsa_trofeo_modulo\.php\?id_manif=(\d+)")
FRASI_DA_DECIDERE = ("da decidere", "possibile doppione", "da controllare")
STATI_DA_DECIDERE = {"dati/segnalazioni.yaml": "da_decidere", "dati/fisr_comunicati.yaml": "da_decidere"}
TIPI_DI_PUSH = {"push", "force_push", "branch_creation"}
# Domanda GraphQL sulle modifiche dei testi: PullRequest e IssueComment hanno entrambi l'interfaccia Comment, con `lastEditedAt` (vuoto se il testo non è mai stato modificato) ed `editor`. I testi si cercano per `node_id`, che REST dà per la PR e per ogni commento.
DOMANDA_MODIFICHE = "query($ids: [ID!]!) { nodes(ids: $ids) { id ... on Comment { lastEditedAt editor { login } } } }"
ESPRESSIONE_NODO = re.compile(r"^[A-Za-z0-9_=+/-]{4,200}$")

MASSIMO_ELEMENTI = 100  # commenti, revisioni o push per PR: oltre, la risposta è no (lo script non sfoglia le pagine)
MASSIMO_NOMI = 8  # quanti id o file nominare in un motivo
LUNGHEZZA_MASSIMA_MOTIVO = 500
TEMPO_MASSIMO_GIT = 120
TEMPO_MASSIMO_VERIFICA = 1500


class ErroreFusione(Exception):
    """Un ingresso non valido o un comando che non risponde come deve: lo script si ferma e lo dice."""


@dataclass
class Criterio:
    nome: str
    riuscito: bool | None  # None = non provato
    motivo: str


@dataclass(frozen=True)
class Testo:
    """Un testo sulla PR di cui si chiede a GitHub se è stato modificato: il testo della PR o un rapporto dell'agente."""
    dove: str  # come lo nomina il commento ("il testo della PR", "il rapporto del AAAA-MM-GG")
    nodo: str  # il suo node_id
    autore: str  # login di chi l'ha scritto


@dataclass
class Unione:
    albero: str  # l'albero dell'unione di main e della PR ("" se non si è potuto unire)
    conflitti: list[str]
    file: list[tuple[str, str]]  # (stato di git diff, percorso) rispetto a main


# ---------- testi ----------

def pulisci(testo: object, massimo: int = LUNGHEZZA_MASSIMA_MOTIVO) -> str:
    """Una riga sola, senza caratteri di controllo, menzioni né marcatori HTML."""
    testo = str(testo)
    senza_controllo = "".join(" " if unicodedata.category(carattere).startswith("C") else carattere for carattere in testo)
    pulito = " ".join(senza_controllo.split()).replace("<", "‹").replace(">", "›").replace("@", "＠")
    if len(pulito) > massimo:
        pulito = pulito[: massimo - 1].rstrip() + "…"
    return pulito


def elenco_breve(nomi: list[str]) -> str:
    mostrati = [f"`{pulisci(nome, 120)}`" for nome in nomi[:MASSIMO_NOMI]]
    altri = len(nomi) - len(mostrati)
    return ", ".join(mostrati) + (f" e altri {altri}" if altri > 0 else "")


def sezione(testo: str, titolo: str) -> tuple[int, str]:
    """Quante volte il testo ha la sezione `## TITOLO` e, se una sola, che cosa c'è dentro fino al titolo successivo di pari o maggior livello."""
    righe = (testo or "").replace("\r\n", "\n").split("\n")
    testata = f"## {titolo}"
    posizioni = [indice for indice, riga in enumerate(righe) if riga.strip() == testata]
    if len(posizioni) != 1:
        return len(posizioni), ""
    contenuto = []
    for riga in righe[posizioni[0] + 1:]:
        if re.match(r"^#{1,2} ", riga):
            break
        contenuto.append(riga)
    return 1, "\n".join(contenuto).strip()


# ---------- CODEOWNERS e rami ----------

def leggi_eccezioni(testo: str | None) -> list[str]:
    """I file senza responsabile di CODEOWNERS: le righe con un solo percorso, senza proprietario."""
    if testo is None:
        raise ErroreFusione("CODEOWNERS non c'è su main: senza l'elenco delle eccezioni non si può valutare nessuna PR")
    eccezioni = []
    for riga in testo.splitlines():
        riga = riga.split("#", 1)[0].strip()
        if not riga:
            continue
        parti = riga.split()
        if len(parti) != 1:
            continue
        percorso = parti[0]
        if not percorso.startswith("/") or any(segno in percorso for segno in "*?[]!") or percorso.endswith("/"):
            raise ErroreFusione(f"CODEOWNERS: l'eccezione {percorso!r} non è il percorso di un file dalla radice (/cartella/file): lo script non sa leggerla")
        eccezioni.append(percorso.lstrip("/"))
    if not eccezioni:
        raise ErroreFusione("CODEOWNERS non ha eccezioni: nessun file si potrebbe fondere da solo")
    return eccezioni


def tipo_del_ramo(ramo: object) -> str | None:
    if not isinstance(ramo, str):
        return None
    trovato = ESPRESSIONE_RAMO.match(ramo)
    return trovato.group(1) if trovato else None


def login(elemento: dict) -> str:
    utente = elemento.get("user") if isinstance(elemento.get("user"), dict) else {}
    return str(utente.get("login") or "")


def e_il_bot(elemento: dict) -> bool:
    utente = elemento.get("user") if isinstance(elemento.get("user"), dict) else {}
    return utente.get("login") == sg.BOT_DI_ACTIONS and utente.get("type") == "Bot"


def e_l_agente(nome: str, agente: str) -> bool:
    """Vero se il nome utente è quello dell'account degli agenti; GitHub non distingue maiuscole e minuscole nei nomi utente."""
    return bool(nome) and nome.casefold() == agente.casefold()


def valida_agente(agente: object, proprietario: str) -> str:
    """Il nome utente dell'account degli agenti, controllato; i messaggi d'errore non lo ripetono, perché finirebbero nei log pubblici."""
    if not isinstance(agente, str) or not agente.strip():
        raise ErroreFusione("manca il nome dell'account degli agenti: passarlo con --account-agenti o con la variabile ACCOUNT_AGENTI (nel workflow: la variabile del repository con lo stesso nome)")
    agente = agente.strip()
    if not ESPRESSIONE_NOME_UTENTE.match(agente):
        raise ErroreFusione("il nome dell'account degli agenti (ACCOUNT_AGENTI) non è un nome utente di GitHub valido")
    if agente.casefold() == proprietario.casefold() or agente == sg.BOT_DI_ACTIONS:
        raise ErroreFusione("il nome dell'account degli agenti (ACCOUNT_AGENTI) è quello del proprietario o del bot di Actions: deve essere l'account secondario")
    return agente


# ---------- criteri ----------

def criterio_ramo_e_autore(pr: dict, repository: str, agente: str) -> Criterio:
    nome = "Ramo e autore di un'automazione"
    ramo = (pr.get("head") or {}).get("ref") if isinstance(pr.get("head"), dict) else None
    tipo = tipo_del_ramo(ramo)
    if tipo is None:
        return Criterio(nome, False, f"il ramo `{pulisci(ramo, 120)}` non è nella forma di un'automazione (`raccolta/`, `societa/`, `arricchimento/`, `rilettura/` o `scoperta/` seguito dalla data AAAA-MM-GG)")
    automazione = AUTOMAZIONI[tipo]
    testa = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    base = pr.get("base") if isinstance(pr.get("base"), dict) else {}
    repo_testa = (testa.get("repo") or {}).get("full_name") if isinstance(testa.get("repo"), dict) else None
    if repo_testa != repository:
        return Criterio(nome, False, "il ramo non sta in questo repository")
    if base.get("ref") != RAMO_PRINCIPALE:
        return Criterio(nome, False, f"la PR non va su `{RAMO_PRINCIPALE}`")
    if pr.get("draft") is True:
        return Criterio(nome, False, "la PR è una bozza")
    if pr.get("state") != "open":
        return Criterio(nome, False, "la PR non è aperta")
    if automazione.autore == "bot" and not e_il_bot(pr):
        return Criterio(nome, False, f"le PR `{tipo}/…` le apre il bot di Actions, questa no: può venire da una chat")
    if automazione.autore == "agente" and not e_l_agente(login(pr), agente):
        return Criterio(nome, False, f"le PR `{tipo}/…` le apre l'account di Claude, questa no: può venire da una persona")
    chi = "dal bot di Actions" if automazione.autore == "bot" else "dall'account di Claude"
    return Criterio(nome, True, f"ramo `{ramo}`, aperta {chi}")


def criterio_file(unione: Unione, eccezioni: list[str]) -> Criterio:
    nome = "Solo file di dati delle eccezioni di CODEOWNERS"
    if not unione.albero:
        return Criterio(nome, None, "non provato: la PR non si unisce a main")
    if not unione.file:
        return Criterio(nome, False, "unita a main, la PR non cambia nessun file")
    fuori = [percorso for _, percorso in unione.file if percorso not in eccezioni]
    if fuori:
        return Criterio(nome, False, f"tocca anche {elenco_breve(fuori)}: li rivede il proprietario")
    return Criterio(nome, True, f"tocca {elenco_breve([percorso for _, percorso in unione.file])}")


def criterio_unione(unione: Unione) -> Criterio:
    nome = "Si unisce a main senza conflitti"
    if unione.albero:
        return Criterio(nome, True, "nessun conflitto")
    return Criterio(nome, False, f"conflitti in {elenco_breve(unione.conflitti) or 'file che git non nomina'}")


def voci_del_file(percorso: str, testo: str | None) -> dict[str, dict]:
    """Le voci di un file di dati, per chiave. Un file assente non ha voci; un file che non si legge, o con voci senza chiave o doppie, ferma la valutazione di quella PR."""
    if testo is None:
        return {}
    dove, chiave, riserva = FILE_DI_DATI[percorso]
    try:
        dati = yaml.safe_load(testo)
    except yaml.YAMLError as errore:
        raise ErroreFusione(f"{percorso} non è YAML valido: {pulisci(errore, 200)}") from errore
    if dove:
        if not isinstance(dati, dict):
            raise ErroreFusione(f"{percorso}: atteso un oggetto con la chiave {dove!r}")
        dati = dati.get(dove)
    if dati is None:
        dati = []
    if not isinstance(dati, list) or not all(isinstance(voce, dict) for voce in dati):
        raise ErroreFusione(f"{percorso}: atteso un elenco di voci")
    voci: dict[str, dict] = {}
    for voce in dati:
        valore = str(voce.get(chiave) if voce.get(chiave) is not None else "")
        if not valore and riserva and str(voce.get(riserva) or ""):
            valore = f"senza-codice:{voce[riserva]}"
        if not valore:
            raise ErroreFusione(f"{percorso}: una voce non ha {chiave}")
        if valore in voci:
            raise ErroreFusione(f"{percorso}: {chiave} {valore} compare due volte")
        voci[valore] = voce
    return voci


def identita_della_voce(voce: dict) -> set[str]:
    """Come gli script riconoscono una voce del calendario anche quando cambia `id` (cambia con `data_inizio`): il regolamento di gara (`id_manif`) o l'identificativo della pattinata (il frammento dell'indirizzo del calendario) nelle `fonti`."""
    segni = set()
    for fonte in voce.get("fonti") or []:
        indirizzo = str(fonte.get("url") or "") if isinstance(fonte, dict) else ""
        trovato = ESPRESSIONE_ID_MANIF.search(indirizzo)
        if trovato:
            segni.add(f"id_manif={trovato.group(1)}")
        elif "#" in indirizzo:
            segni.add(indirizzo)
    return segni


def confronta_voci(percorso: str, testo_main: str | None, testo_unito: str | None) -> tuple[dict[str, dict], list[str]]:
    """Le voci aggiunte o cambiate dalla PR (come sono nell'unione) e le chiavi delle voci tolte. Una voce del calendario che ricompare con un altro `id` e la stessa identità (identita_della_voce) non è tolta: è la stessa gara con un'altra data."""
    prima = voci_del_file(percorso, testo_main)
    dopo = voci_del_file(percorso, testo_unito)
    toccate = {chiave: voce for chiave, voce in dopo.items() if prima.get(chiave) != voce}
    tolte = sorted(chiave for chiave in prima if chiave not in dopo)
    if percorso == FILE_EVENTI and tolte:
        identita_dopo = set().union(*(identita_della_voce(voce) for voce in dopo.values())) if dopo else set()
        tolte = [chiave for chiave in tolte if not (identita_della_voce(prima[chiave]) & identita_dopo)]
    return toccate, tolte


def criteri_dei_dati(unione: Unione, eccezioni: list[str], leggi_main, leggi_unito) -> tuple[Criterio, Criterio]:
    """Due criteri sulle voci toccate dei file delle eccezioni: nessuna voce del calendario `da_verificare` o tolta; nessun segno di qualcosa da decidere. Gli altri file li ferma già il criterio dei file."""
    nome_voci = "Nessuna voce del calendario toccata è `da_verificare` o tolta"
    nome_segni = "Nessun segno da decidere nelle voci toccate"
    if not unione.albero:
        return Criterio(nome_voci, None, "non provato: la PR non si unisce a main"), Criterio(nome_segni, None, "non provato: la PR non si unisce a main")
    da_verificare: list[str] = []
    tolte_eventi: list[str] = []
    segni: list[str] = []
    illeggibili: list[str] = []
    for _, percorso in unione.file:
        if percorso not in eccezioni:
            continue
        if percorso not in FILE_DI_DATI:
            illeggibili.append(percorso)
            continue
        if FILE_DI_DATI[percorso] is None:
            continue
        try:
            toccate, tolte = confronta_voci(percorso, leggi_main(percorso), leggi_unito(percorso))
        except ErroreFusione as errore:
            illeggibili.append(f"{percorso} ({errore})")
            continue
        stato_da_decidere = STATI_DA_DECIDERE.get(percorso)
        for chiave, voce in toccate.items():
            if percorso == FILE_EVENTI and voce.get("stato") == "da_verificare":
                da_verificare.append(chiave)
            if stato_da_decidere and voce.get("stato") == stato_da_decidere:
                segni.append(f"{percorso.split('/')[-1]} {chiave}: {stato_da_decidere}")
                continue
            testo_voce = yaml.safe_dump(voce, allow_unicode=True).lower()
            for frase in FRASI_DA_DECIDERE:
                if frase in testo_voce:
                    segni.append(f"{percorso.split('/')[-1]} {chiave}: «{frase}»")
                    break
        if percorso == FILE_EVENTI:
            tolte_eventi.extend(tolte)
    if illeggibili:
        motivo = f"non so leggere {elenco_breve(illeggibili)}"
        return Criterio(nome_voci, False, motivo), Criterio(nome_segni, False, motivo)
    if da_verificare or tolte_eventi:
        parti = []
        if da_verificare:
            parti.append(f"`da_verificare`: {elenco_breve(da_verificare)}")
        if tolte_eventi:
            parti.append(f"tolte: {elenco_breve(tolte_eventi)}")
        criterio_voci = Criterio(nome_voci, False, "; ".join(parti))
    else:
        criterio_voci = Criterio(nome_voci, True, "nessuna")
    criterio_segni = Criterio(nome_segni, False, elenco_breve(segni)) if segni else Criterio(nome_segni, True, "nessuno")
    return criterio_voci, criterio_segni


def classifica_commenti(commenti: list[dict], automazione: Automazione, proprietario: str, agente: str) -> tuple[list[dict], list[str]]:
    """I rapporti dell'agente (in ordine di tempo) e gli interventi del proprietario, di una chat o di un'altra persona che ha accesso al repository. I commenti del bot e quelli di chi non ha accesso al repository non contano."""
    rapporti, interventi = [], []
    for commento in commenti:
        if e_il_bot(commento):
            continue
        associazione = commento.get("author_association")
        corpo = str(commento.get("body") or "")
        giorno = str(commento.get("created_at") or "")[:10]
        if associazione == "OWNER" or login(commento) == proprietario:
            interventi.append(f"un commento del proprietario ({giorno})")
        elif e_l_agente(login(commento), agente):
            if automazione.testata_rapporto and corpo.lstrip().startswith(automazione.testata_rapporto):
                rapporti.append(commento)
            else:
                interventi.append(f"un commento dell'account di Claude che non è un rapporto dell'agente ({giorno})")
        elif associazione in ASSOCIAZIONI_DI_CHI_HA_ACCESSO:
            interventi.append(f"un commento di un'altra persona che ha accesso al repository ({giorno})")
    rapporti.sort(key=lambda commento: sg.istante(commento.get("created_at"), "commento"))
    return rapporti, interventi


def testi_dell_agente(pr: dict, rapporti: list[dict], automazione: Automazione) -> list[tuple[str, str, datetime]]:
    """(dove, testo, quando) di ogni testo dell'agente sulla PR: il corpo, se lo scrive l'agente, e i suoi rapporti nei commenti."""
    testi = []
    if automazione.corpo_dell_agente:
        testi.append(("nel testo della PR", str(pr.get("body") or ""), sg.istante(pr.get("created_at"), "PR")))
    for commento in rapporti:
        testi.append((f"nel rapporto del {str(commento.get('created_at') or '')[:10]}", str(commento.get("body") or ""), sg.istante(commento.get("created_at"), "commento")))
    return testi


def criterio_dubbi(testi: list[tuple[str, str, datetime]], automazione: Automazione) -> Criterio:
    nome = "Dubbi dell'agente: «Nessuno.»"
    if not automazione.sezione_dubbi:
        return Criterio(nome, True, "nessun agente lavora queste PR")
    if automazione.serve_rapporto and not testi:
        return Criterio(nome, False, "manca il rapporto dell'agente")
    for dove, testo, _ in testi:
        volte, contenuto = sezione(testo, automazione.sezione_dubbi)
        if volte != 1:
            return Criterio(nome, False, f"{dove} la sezione «{automazione.sezione_dubbi}» compare {volte} volte invece di una")
        if contenuto != "Nessuno.":
            return Criterio(nome, False, f"{dove} la sezione «{automazione.sezione_dubbi}» non dice soltanto «Nessuno.»")
    return Criterio(nome, True, f"«Nessuno.» in {len(testi)} {'testo' if len(testi) == 1 else 'testi'}")


def push_del_ramo(attivita: list[dict]) -> list[tuple[datetime, str, str]]:
    """(quando, chi, commit dopo il push) per ogni push del ramo. GitHub dà `timestamp` e `actor`; la documentazione mostra anche `pushed_at` e `pusher`."""
    push = []
    for elemento in attivita:
        tipo = elemento.get("activity_type") or elemento.get("push_type")
        if tipo not in TIPI_DI_PUSH:
            continue
        quando = sg.istante(elemento.get("timestamp") or elemento.get("pushed_at"), "push del ramo")
        persona = elemento.get("actor") if isinstance(elemento.get("actor"), dict) else elemento.get("pusher") if isinstance(elemento.get("pusher"), dict) else {}
        push.append((quando, str(persona.get("login") or ""), str(elemento.get("after") or "")))
    push.sort(key=lambda elemento: elemento[0])
    return push


def criterio_tempi(testi: list[tuple[str, str, datetime]], push: list[tuple[datetime, str, str]], sha_testa: str, automazione: Automazione) -> Criterio:
    nome = "Testo dell'agente dopo l'ultimo push"
    if not push:
        return Criterio(nome, False, "GitHub non elenca i push del ramo")
    ultimo_quando, _, ultimo_commit = push[-1]
    if ultimo_commit and ultimo_commit != sha_testa:
        return Criterio(nome, False, "l'ultimo push elencato da GitHub non porta all'ultimo commit della PR")
    if not automazione.serve_rapporto:
        return Criterio(nome, True, "non serve: nessun agente lavora queste PR")
    if not testi:
        return Criterio(nome, False, "manca il rapporto dell'agente")
    ultimo_testo = max(quando for _, _, quando in testi)
    if ultimo_testo <= ultimo_quando:
        return Criterio(nome, False, f"l'ultimo push ({ultimo_quando.strftime('%Y-%m-%d %H:%M')} UTC) è dopo l'ultimo testo dell'agente")
    return Criterio(nome, True, f"ultimo push {ultimo_quando.strftime('%Y-%m-%d %H:%M')} UTC, testo dopo")


def testi_da_controllare(pr: dict, rapporti: list[dict]) -> list[Testo]:
    """Il testo della PR e i rapporti dell'agente: agenti e workflow li scrivono una volta e non li modificano mai."""
    testi = [Testo("il testo della PR", str(pr.get("node_id") or ""), login(pr))]
    for commento in rapporti:
        testi.append(Testo(f"il rapporto del {str(commento.get('created_at') or '')[:10]}", str(commento.get("node_id") or ""), login(commento)))
    return testi


def modifiche_dei_testi(api, testi: list[Testo]) -> tuple[dict[str, tuple[datetime, str] | None] | None, str]:
    """Per ogni testo (per node_id) l'ultima modifica, (quando, chi), oppure None se non è mai stato modificato. Se GitHub non risponde come deve: (None, motivo), e il criterio degli interventi resta non provato."""
    nodi = [testo.nodo for testo in testi]
    if not nodi:
        return None, "nessun testo da controllare"
    for testo in testi:
        if not ESPRESSIONE_NODO.match(testo.nodo):
            return None, f"GitHub non dà l'identificativo (node_id) di {testo.dove}"
    if len(set(nodi)) != len(nodi):
        return None, "due testi con lo stesso identificativo (node_id)"
    try:
        risposta = api.chiama("POST", "graphql", {"query": DOMANDA_MODIFICHE, "variables": {"ids": nodi}})
    except ErroreGuasti as errore:
        return None, f"la domanda GraphQL non è riuscita: {errore}"
    if not isinstance(risposta, dict):
        return None, "la risposta GraphQL non è un oggetto"
    if risposta.get("errors"):
        return None, f"la risposta GraphQL ha degli errori: {risposta.get('errors')}"
    dati = risposta.get("data") if isinstance(risposta.get("data"), dict) else {}
    elementi = dati.get("nodes")
    if not isinstance(elementi, list) or len(elementi) != len(nodi):
        return None, "la risposta GraphQL non ha un elemento per ogni testo"
    modifiche: dict[str, tuple[datetime, str] | None] = {}
    for elemento in elementi:
        if not isinstance(elemento, dict) or elemento.get("id") not in nodi:
            return None, "la risposta GraphQL ha un elemento vuoto o che non è stato chiesto"
        if "lastEditedAt" not in elemento:
            return None, "la risposta GraphQL non dice se un testo è stato modificato (manca lastEditedAt)"
        if elemento["lastEditedAt"] is None:
            modifiche[elemento["id"]] = None
            continue
        try:
            quando = sg.istante(elemento["lastEditedAt"], "modifica di un testo")
        except ErroreGuasti as errore:
            return None, f"la risposta GraphQL ha una data di modifica non valida: {errore}"
        editor = elemento.get("editor") if isinstance(elemento.get("editor"), dict) else {}
        modifiche[elemento["id"]] = (quando, str(editor.get("login") or ""))
    if set(modifiche) != set(nodi):
        return None, "la risposta GraphQL non ha un elemento per ogni testo"
    return modifiche, ""


def interventi_nei_testi(testi: list[Testo], modifiche: dict[str, tuple[datetime, str] | None], proprietario: str, agente: str) -> list[str]:
    """Ogni testo modificato è un intervento: gli agenti non modificano i loro testi, quindi è stato il proprietario, una chat (che usa lo stesso account degli agenti) o un'altra persona."""
    interventi = []
    for testo in testi:
        modifica = modifiche.get(testo.nodo)
        if modifica is None:
            continue
        quando, chi = modifica
        if chi and chi == proprietario:
            da_chi = "dal proprietario"
        elif e_l_agente(chi, agente):
            da_chi = "dall'account di Claude, cioè da una chat"
        else:
            da_chi = "da un altro account"
        interventi.append(f"{testo.dove} modificato il {quando.strftime('%Y-%m-%d')} {da_chi}")
    return interventi


def interventi_nei_push(push: list[tuple[datetime, str, str]], automazione: Automazione, proprietario: str, agente: str) -> list[str]:
    """Ogni push di chi non scrive su quel ramo è un intervento: su ogni ramo scrivono solo il bot di Actions e/o l'account degli agenti (Automazione.chi_fa_push)."""
    interventi = []
    for quando, chi, _ in push:
        giorno = quando.strftime("%Y-%m-%d")
        if chi and chi == proprietario:
            interventi.append(f"un push del proprietario ({giorno})")
        elif chi == sg.BOT_DI_ACTIONS:
            if "bot" not in automazione.chi_fa_push:
                interventi.append(f"un push del bot di Actions, che su questo ramo non scrive ({giorno})")
        elif e_l_agente(chi, agente):
            if "agente" not in automazione.chi_fa_push:
                interventi.append(f"un push dell'account di Claude, che su questo ramo non scrive: una chat ({giorno})")
        else:
            interventi.append(f"un push di un altro account ({giorno})")
    return interventi


def criterio_interventi(interventi_commenti: list[str], revisioni: list[dict], commenti_revisione: list[dict], interventi_push: list[str], proprietario: str, interventi_testi: list[str], testi_non_provati: str, testi_controllati: int) -> Criterio:
    """Gli interventi di commenti, revisioni, push e testi modificati. Se non si è potuto sapere se i testi sono stati modificati (testi_non_provati) e non c'è altro: non provato, quindi no."""
    nome = "Nessun intervento del proprietario, di una chat o di un'altra persona"
    interventi = list(interventi_commenti) + list(interventi_testi)
    for revisione in revisioni:
        if revisione.get("author_association") in sg.ASSOCIAZIONI_FIDATE or login(revisione) == proprietario:
            interventi.append(f"una revisione di `{pulisci(login(revisione), 60)}`")
    for commento in commenti_revisione:
        if commento.get("author_association") in sg.ASSOCIAZIONI_FIDATE or login(commento) == proprietario:
            interventi.append(f"un commento su una riga di `{pulisci(login(commento), 60)}`")
    interventi += interventi_push
    if interventi:
        motivo = "; ".join(interventi[:MASSIMO_NOMI]) + (f" e altri {len(interventi) - MASSIMO_NOMI}" if len(interventi) > MASSIMO_NOMI else "")
        if testi_non_provati:
            motivo += f"; modifiche dei testi non controllate: {testi_non_provati}"
        return Criterio(nome, False, motivo)
    if testi_non_provati:
        return Criterio(nome, None, f"non provato: non so se i testi sono stati modificati ({testi_non_provati})")
    return Criterio(nome, True, f"nessuno; {testi_controllati} {'testo mai modificato' if testi_controllati == 1 else 'testi mai modificati'}")


def criterio_controlli(esito: tuple[bool, str] | None, motivo_non_rifatti: str) -> Criterio:
    nome = "Controlli di `script/verifica.py` con gli script di main"
    if esito is None:
        return Criterio(nome, None, f"non rifatti: {motivo_non_rifatti}")
    riuscito, riga = esito
    return Criterio(nome, riuscito, pulisci(riga, 200))


def motivo_controlli_non_rifatti(primi: list[Criterio]) -> str:
    """Perché i controlli non si rifanno: i criteri tra i primi tre che non sono passati, per nome; il dettaglio sta già nella loro riga del commento."""
    if not primi:
        raise ValueError("motivo_controlli_non_rifatti: nessun criterio ricevuto")

    def nomi(criteri: list[Criterio]) -> str:
        virgolettati = [f"«{criterio.nome}»" for criterio in criteri]
        return virgolettati[0] if len(virgolettati) == 1 else ", ".join(virgolettati[:-1]) + " e " + virgolettati[-1]

    falliti = [criterio for criterio in primi if criterio.riuscito is False]
    if falliti:
        return ("non riuscito " if len(falliti) == 1 else "non riusciti ") + nomi(falliti)
    non_provati = [criterio for criterio in primi if criterio.riuscito is None]
    if non_provati:
        return ("non provato " if len(non_provati) == 1 else "non provati ") + nomi(non_provati)
    raise ValueError("motivo_controlli_non_rifatti: i primi criteri sono tutti passati, i controlli andavano rifatti")


# ---------- commento ----------

def componi_commento(criteri: list[Criterio], sha_main: str, sha_pr: str) -> str:
    si = all(criterio.riuscito is True for criterio in criteri)
    segni = {True: "✅", False: "❌", None: "➖"}
    righe = [
        f"## Fusione automatica: {'sì' if si else 'no'}",
        "",
        f"Questa PR {'si fonderebbe' if si else 'non si fonderebbe'} da sola. È un parere di `script/valuta_fusione.py` (workflow `fusione.yml`), che non fonde nulla; i criteri e il loro perché: `script/LEGGIMI.md`, \"Valutazione della fusione\".",
        "",
    ]
    righe += [f"- {segni[criterio.riuscito]} **{criterio.nome}**: {pulisci(criterio.motivo)}" for criterio in criteri]
    righe += ["", f"Commit guardati: `{RAMO_PRINCIPALE}` a `{sha_main[:7]}`, PR a `{sha_pr[:7]}`.", "", SEGNO_COMMENTO]
    return "\n".join(righe)


def nostro_commento(commenti: list[dict]) -> dict | None:
    for commento in commenti:
        if e_il_bot(commento) and SEGNO_COMMENTO in str(commento.get("body") or "") and isinstance(commento.get("id"), int):
            return commento
    return None


def normalizza(testo: str) -> str:
    return (testo or "").replace("\r\n", "\n").strip()


# ---------- git ----------

class Git:
    """Comandi git nella cartella di un clone. Nessun comando cambia la cartella di lavoro o i rami: le unioni stanno solo negli oggetti di git."""

    def __init__(self, cartella: Path):
        self.cartella = cartella

    def esegui(self, argomenti: list[str], ammessi: tuple[int, ...] = (0,), testo: bool = True) -> subprocess.CompletedProcess:
        """Con testo=False l'uscita resta in byte: serve per copiare i file così come sono."""
        try:
            esito = subprocess.run(["git", *argomenti], cwd=self.cartella, capture_output=True, text=testo, encoding="utf-8" if testo else None, timeout=TEMPO_MASSIMO_GIT)
        except FileNotFoundError as errore:
            raise ErroreFusione("non trovo il comando git") from errore
        except subprocess.TimeoutExpired as errore:
            raise ErroreFusione(f"git {' '.join(argomenti[:2])}: nessuna risposta in {TEMPO_MASSIMO_GIT} secondi") from errore
        if esito.returncode not in ammessi:
            errori = esito.stderr if testo else (esito.stderr or b"").decode("utf-8", "replace")
            dettaglio = " ".join((errori or "").split())[:300]
            raise ErroreFusione(f"git {' '.join(argomenti[:3])} non è riuscito: {dettaglio or 'nessun dettaglio'}")
        return esito

    def ha_commit(self, sha: str) -> bool:
        return self.esegui(["cat-file", "-e", f"{sha}^{{commit}}"], ammessi=(0, 1, 128)).returncode == 0

    def assicura_commit(self, sha: str, riferimento_remoto: str) -> None:
        if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
            raise ErroreFusione(f"commit non valido nella risposta di GitHub: {sha!r}")
        if self.ha_commit(sha):
            return
        locale = "refs/remotes/valuta_fusione/" + re.sub(r"[^A-Za-z0-9]+", "-", riferimento_remoto).strip("-")
        self.esegui(["fetch", "--no-tags", "--quiet", "origin", f"+{riferimento_remoto}:{locale}"])
        if not self.ha_commit(sha):
            raise ErroreFusione(f"dopo il fetch di {riferimento_remoto} il commit {sha[:7]} non c'è: la PR è cambiata durante la valutazione, riprova")

    def unisci(self, sha_main: str, sha_pr: str) -> Unione:
        esito = self.esegui(["merge-tree", "--write-tree", "--name-only", "--no-messages", sha_main, sha_pr], ammessi=(0, 1))
        righe = [riga for riga in esito.stdout.splitlines() if riga.strip()]
        if not righe or not re.fullmatch(r"[0-9a-f]{40}", righe[0]):
            raise ErroreFusione("git merge-tree non ha restituito un albero")
        if esito.returncode == 1:
            return Unione("", sorted(set(righe[1:])), [])
        albero = righe[0]
        differenze = self.esegui(["diff", "--no-renames", "--name-status", "-z", sha_main, albero]).stdout.split("\0")
        file = []
        for indice in range(0, len(differenze) - 1, 2):
            if differenze[indice]:
                file.append((differenze[indice], differenze[indice + 1]))
        return Unione(albero, [], file)

    def leggi_byte(self, oggetto: str, percorso: str) -> bytes | None:
        esito = self.esegui(["cat-file", "-e", f"{oggetto}:{percorso}"], ammessi=(0, 1, 128))
        if esito.returncode != 0:
            return None
        return self.esegui(["cat-file", "blob", f"{oggetto}:{percorso}"], testo=False).stdout

    def leggi(self, oggetto: str, percorso: str) -> str | None:
        contenuto = self.leggi_byte(oggetto, percorso)
        if contenuto is None:
            return None
        try:
            return contenuto.decode("utf-8")
        except UnicodeDecodeError as errore:
            raise ErroreFusione(f"{percorso} non è testo UTF-8") from errore

    def prova_controlli(self, sha_main: str, unione: Unione) -> tuple[bool, str]:
        """Copia di main in una cartella a parte, con sopra i file cambiati dalla PR presi dall'unione; poi script/verifica.py di main. Restituisce (riuscito, ultima riga)."""
        temporanea = Path(tempfile.mkdtemp(prefix="valuta_fusione_"))
        copia = temporanea / "copia"
        try:
            self.esegui(["worktree", "add", "--detach", "--quiet", str(copia), sha_main])
            try:
                for stato, percorso in unione.file:
                    destinazione = copia / percorso
                    if not destinazione.resolve().is_relative_to(copia.resolve()):
                        raise ErroreFusione(f"percorso fuori dal repository: {percorso!r}")
                    if stato.startswith("D"):
                        destinazione.unlink(missing_ok=True)
                        continue
                    contenuto = self.leggi_byte(unione.albero, percorso)
                    if contenuto is None:
                        raise ErroreFusione(f"{percorso} non c'è nell'unione")
                    destinazione.parent.mkdir(parents=True, exist_ok=True)
                    destinazione.write_bytes(contenuto)
                script_verifica = copia / "script" / "verifica.py"
                if not script_verifica.is_file():
                    return False, "su main non c'è script/verifica.py"
                try:
                    esito = subprocess.run([sys.executable, str(script_verifica)], cwd=copia, capture_output=True, text=True, timeout=TEMPO_MASSIMO_VERIFICA)
                except subprocess.TimeoutExpired:
                    return False, f"i controlli non sono finiti in {TEMPO_MASSIMO_VERIFICA} secondi"
                uscita = (esito.stdout or "") + (esito.stderr or "")
                print(uscita, flush=True)
                righe = [riga for riga in (esito.stdout or "").splitlines() if riga.strip()]
                ultima = righe[-1] if righe else "nessuna uscita da script/verifica.py"
                return esito.returncode == 0 and ultima.startswith("Verifica riuscita"), ultima
            finally:
                self.esegui(["worktree", "remove", "--force", str(copia)], ammessi=(0, 128))
        finally:
            shutil.rmtree(temporanea, ignore_errors=True)


# ---------- valutazione ----------

def elenco(api, percorso: str, che_cosa: str) -> list[dict]:
    risposta = sg.lista_di_dizionari(api.chiama("GET", percorso), che_cosa)
    if len(risposta) >= MASSIMO_ELEMENTI:
        raise ErroreFusione(f"{che_cosa}: {len(risposta)} elementi o più, lo script non sfoglia le pagine")
    return risposta


def valuta_pr(api, git: Git, repository: str, numero: int, sha_main: str, eccezioni: list[str], agente: str, prova: bool = True) -> tuple[list[Criterio], str]:
    """I criteri di una PR e il commit della PR guardato. Con prova=False non esegue i controlli (per le prove automatiche dello script)."""
    proprietario = repository.split("/")[0]
    pr = sg.dizionario(api.chiama("GET", f"repos/{repository}/pulls/{numero}"), f"PR #{numero}")
    testa = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    sha_pr = str(testa.get("sha") or "")
    ramo = str(testa.get("ref") or "")
    criterio_ramo = criterio_ramo_e_autore(pr, repository, agente)
    tipo = tipo_del_ramo(ramo)
    automazione = AUTOMAZIONI.get(tipo or "", Automazione("", "", "", False, False))
    commenti = elenco(api, f"repos/{repository}/issues/{numero}/comments?per_page={MASSIMO_ELEMENTI}", f"commenti della PR #{numero}")
    revisioni = elenco(api, f"repos/{repository}/pulls/{numero}/reviews?per_page={MASSIMO_ELEMENTI}", f"revisioni della PR #{numero}")
    commenti_revisione = elenco(api, f"repos/{repository}/pulls/{numero}/comments?per_page={MASSIMO_ELEMENTI}", f"commenti sulle righe della PR #{numero}")
    attivita = elenco(api, f"repos/{repository}/activity?ref={quote('refs/heads/' + ramo, safe='/')}&per_page={MASSIMO_ELEMENTI}", f"push del ramo della PR #{numero}") if ramo else []
    git.assicura_commit(sha_pr, f"refs/pull/{numero}/head")
    unione = git.unisci(sha_main, sha_pr)
    rapporti, interventi = classifica_commenti(commenti, automazione, proprietario, agente)
    da_controllare = testi_da_controllare(pr, rapporti)
    modifiche, testi_non_provati = modifiche_dei_testi(api, da_controllare)
    interventi_testi = interventi_nei_testi(da_controllare, modifiche, proprietario, agente) if modifiche is not None else []
    testi = testi_dell_agente(pr, rapporti, automazione) if tipo else []
    push = push_del_ramo(attivita)
    criterio_voci, criterio_segni = criteri_dei_dati(unione, eccezioni, lambda percorso: git.leggi(sha_main, percorso), lambda percorso: git.leggi(unione.albero, percorso))
    criteri = [
        criterio_ramo,
        criterio_unione(unione),
        criterio_file(unione, eccezioni),
        criterio_voci,
        criterio_segni,
        criterio_dubbi(testi, automazione) if tipo else Criterio("Dubbi dell'agente: «Nessuno.»", None, "non provato: non è il ramo di un'automazione"),
        criterio_tempi(testi, push, sha_pr, automazione) if tipo else Criterio("Testo dell'agente dopo l'ultimo push", None, "non provato: non è il ramo di un'automazione"),
        criterio_interventi(interventi, revisioni, commenti_revisione, interventi_nei_push(push, automazione, proprietario, agente), proprietario, interventi_testi, testi_non_provati, len(da_controllare)),
    ]
    primi = criteri[:3]
    if all(criterio.riuscito is True for criterio in primi):
        esito = git.prova_controlli(sha_main, unione) if prova else (True, "Verifica riuscita: (non eseguita nelle prove)")
        criteri.append(criterio_controlli(esito, ""))
    else:
        criteri.append(criterio_controlli(None, motivo_controlli_non_rifatti(primi)))
    return criteri, sha_pr


def scrivi_commento(api, repository: str, numero: int, corpo: str, scrivi: bool, esito: sg.Esito) -> str:
    commenti = elenco(api, f"repos/{repository}/issues/{numero}/comments?per_page={MASSIMO_ELEMENTI}", f"commenti della PR #{numero}")
    esistente = nostro_commento(commenti)
    if esistente is not None and normalizza(str(esistente.get("body") or "")) == normalizza(corpo):
        esito.scrivi(f"PR #{numero}: il commento è già aggiornato")
        return "invariato"
    if not scrivi:
        esito.scrivi(f"PR #{numero}: a secco, {'aggiornerei' if esistente else 'scriverei'} il commento:\n{corpo}")
        return "a secco"
    if esistente is not None:
        risposta = sg.dizionario(api.chiama("PATCH", f"repos/{repository}/issues/comments/{esistente['id']}", {"body": corpo}), "commento aggiornato")
        azione = "aggiornato"
    else:
        risposta = sg.dizionario(api.chiama("POST", f"repos/{repository}/issues/{numero}/comments", {"body": corpo}), "commento nuovo")
        azione = "scritto"
    if not isinstance(risposta.get("id"), int) or normalizza(str(risposta.get("body") or "")) != normalizza(corpo):
        raise ErroreFusione(f"GitHub non ha confermato il commento sulla PR #{numero}")
    esito.scrivi(f"PR #{numero}: commento {azione}")
    return azione


def valuta(api, git: Git, repository: str, numero: int | None, scrivi: bool, esito: sg.Esito, agente: str, prova: bool = True) -> dict[int, bool]:
    agente = valida_agente(agente, repository.split("/")[0])
    riferimento = sg.dizionario(api.chiama("GET", f"repos/{repository}/git/ref/heads/{RAMO_PRINCIPALE}"), "ramo main")
    sha_main = str((riferimento.get("object") or {}).get("sha") or "") if isinstance(riferimento.get("object"), dict) else ""
    git.assicura_commit(sha_main, f"refs/heads/{RAMO_PRINCIPALE}")
    eccezioni = leggi_eccezioni(git.leggi(sha_main, "CODEOWNERS"))
    if numero is not None:
        pr = sg.dizionario(api.chiama("GET", f"repos/{repository}/pulls/{numero}"), f"PR #{numero}")
        numeri = [numero] if pr.get("state") == "open" else []
        if not numeri:
            esito.scrivi(f"PR #{numero}: non è aperta, niente da valutare")
    else:
        aperte = elenco(api, f"repos/{repository}/pulls?state=open&per_page={MASSIMO_ELEMENTI}", "PR aperte")
        numeri = []
        for richiesta in aperte:
            ramo = (richiesta.get("head") or {}).get("ref") if isinstance(richiesta.get("head"), dict) else None
            if isinstance(ramo, str) and ramo.startswith(PREFISSI_AUTOMATICI):
                if not isinstance(richiesta.get("number"), int):
                    raise ErroreFusione("PR aperte: numero mancante nella risposta di GitHub")
                numeri.append(richiesta["number"])
        if not numeri:
            esito.scrivi("Nessuna PR automatica aperta: niente da valutare")
    risultati: dict[int, bool] = {}
    for numero_pr in sorted(numeri):
        criteri, sha_pr = valuta_pr(api, git, repository, numero_pr, sha_main, eccezioni, agente, prova)
        si = all(criterio.riuscito is True for criterio in criteri)
        risultati[numero_pr] = si
        esito.scrivi(f"PR #{numero_pr}: si fonderebbe da sola: {'sì' if si else 'no'}" + ("" if si else " (" + "; ".join(criterio.nome for criterio in criteri if criterio.riuscito is not True) + ")"))
        scrivi_commento(api, repository, numero_pr, componi_commento(criteri, sha_main, sha_pr), scrivi, esito)
    esito.scrivi(f"Valutazione finita: {len(risultati)} PR, {sum(risultati.values())} si fonderebbero da sole" + ("" if scrivi else " (a secco: nessuna scrittura)"))
    return risultati


# ---------- riga di comando ----------

def principale(argomenti: list[str] | None = None, api=None, git: Git | None = None) -> int:
    analizzatore = argparse.ArgumentParser(description="Dice, con un commento, se le PR automatiche aperte si fonderebbero da sole e perché; non fonde nulla")
    modi = analizzatore.add_subparsers(dest="modo", required=True)
    modo_valuta = modi.add_parser("valuta", help="valuta le PR automatiche aperte (o una sola) e scrive il commento")
    modo_valuta.add_argument("--pr", default="", help="numero di una PR da valutare (vuoto: tutte le PR automatiche aperte)")
    modo_valuta.add_argument("--repo", default=sg.REPOSITORY_PREDEFINITO)
    modo_valuta.add_argument("--account-agenti", default=None, help="nome utente dell'account degli agenti (senza: la variabile d'ambiente ACCOUNT_AGENTI)")
    modo_valuta.add_argument("--scrivi", action="store_true", help="scrive i commenti su GitHub (senza: legge, prova e stampa che cosa scriverebbe)")
    opzioni = analizzatore.parse_args(argomenti)
    esito = sg.Esito()
    try:
        repository = sg.valida_repository(opzioni.repo)
        numero = None
        if str(opzioni.pr).strip():
            if not re.fullmatch(r"[1-9][0-9]{0,6}", str(opzioni.pr).strip()):
                raise ErroreFusione(f"--pr deve essere il numero di una PR: ricevuto {str(opzioni.pr)[:40]!r}")
            numero = int(str(opzioni.pr).strip())
        agente = valida_agente(opzioni.account_agenti if opzioni.account_agenti is not None else os.environ.get("ACCOUNT_AGENTI", ""), repository.split("/")[0])
        cartella = Path(os.getcwd())
        if git is None:
            if not (cartella / ".git").exists():
                raise ErroreFusione(f"{cartella} non è la radice di un clone git: lancia lo script dalla radice del repository")
            git = Git(cartella)
        valuta(api or sg.ApiGitHub(), git, repository, numero, opzioni.scrivi, esito, agente)
    except (ErroreFusione, ErroreGuasti) as errore:
        print(f"ERRORE: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principale())
