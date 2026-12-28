#!/usr/bin/env python3
"""
prove_converti_fisr.py — prove automatiche di converti_fisr.py su casi costruiti.

Non legge la rete e non tocca dati/eventi.yaml: costruisce righe di lista e regolamenti di gara finti e controlla come converti_fisr.py riconosce una voce esistente e cosa fa quando un regolamento cambia (regola 7 di CLAUDE.md).

Uso:
    python3 script/prove_converti_fisr.py

Esce con 0 se tutte le prove passano, con 1 alla prima che fallisce (dopo averle elencate tutte).
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

PERCORSO_SCRIPT = Path(__file__).resolve().parent / "converti_fisr.py"
if not PERCORSO_SCRIPT.is_file():
    sys.exit(f"Non trovo {PERCORSO_SCRIPT}: questo file va tenuto accanto a converti_fisr.py")
specifica = importlib.util.spec_from_file_location("converti_fisr", PERCORSO_SCRIPT)
if specifica is None or specifica.loader is None:
    sys.exit(f"Non riesco a caricare {PERCORSO_SCRIPT}")
convertitore = importlib.util.module_from_spec(specifica)
specifica.loader.exec_module(convertitore)

FUNZIONI_ATTESE = ("costruisci_evento", "corrisponde_esistente", "promuovi", "aggiorna_dal_regolamento",
                   "segnala_possibili_doppioni", "emetti_evento", "numeri_regolamento", "aggiorna_nome", "normalizza_nome",
                   "aggiungi_a_note_interne", "coda_arricchimento", "righe_del_programma", "descrivi_cambio_programma",
                   "carica_programmi", "emetti_programmi", "verifica_programmi", "titolo_non_basta_a_escludere", "principale")
mancanti = [nome for nome in FUNZIONI_ATTESE if not callable(getattr(convertitore, nome, None))]
if mancanti:
    sys.exit(f"converti_fisr.py non ha più le funzioni {mancanti}: le prove vanno aggiornate insieme allo script")


def regolamento_finto(numero: str, categorie: list[str], dal: str = "2027-03-10", al: str = "2027-03-10", entro: str = "2027-03-05") -> dict:
    righe = [{"categoria": categoria, "sesso": sesso, "distanza": "3000 m", "tipo": "punti"} for categoria in categorie for sesso in ("F", "M")]
    return {"id_manif": numero, "url": f"https://www.fisr.info/attivita/corsa_trofeo_modulo.php?id_manif={numero}", "scaricata": True,
            "denominazione": "1° Trofeo di Prova", "dal": dal, "al": al, "societa": "A.S.D. PROVA", "campo_gara": "Pista di prova.",
            "categoria_manifestazione": "B", "disciplina": "pista", "iscrizioni_entro": entro, "righe_programma": righe,
            "categorie_programma": list(categorie), "righe_master_amatori": []}


def riga_finta(data: str = "2027-03-10", non_autorizzata: bool = False, titolo: str = "1° Trofeo di Prova") -> dict:
    return {"evento": titolo, "data_inizio": data, "data_fine": data, "localita": "PROVA", "organizzatore": "A.S.D. PROVA",
            "non_autorizzata": non_autorizzata, "anomalie": [], "scadenza_iscrizioni": "", "stagione": "2026/27", "id_manif": "",
            "formato": "7_celle", "data_grezza": data}


def voce_scritta(proposta: dict) -> dict:
    """La proposta come finirebbe in eventi.yaml: senza i campi di lavoro (quelli che iniziano con '_')."""
    return {chiave: copy.deepcopy(valore) for chiave, valore in proposta.items() if not chiave.startswith("_")}


esiti: list[bool] = []


def verifica(nome: str, condizione: bool, dettaglio: object = "") -> None:
    esiti.append(bool(condizione))
    print(("ok       " if condizione else "FALLITA  ") + nome + (f" — {dettaglio}" if dettaglio != "" and not condizione else ""))


def principale() -> int:
    c = convertitore

    # 1. Regolamento cambiato: gara esclusa che ora ammette i Master e parte un giorno prima (come L'Aquila 2027)
    voce = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10"), regolamento_finto("9000", ["ALLIEVI"]), "2026-11-01"))
    id_vecchio = voce["id"]
    proposta = c.costruisci_evento(riga_finta("2027-03-09", non_autorizzata=True),
                                   regolamento_finto("9000", ["ALLIEVI", "MASTER OVER 30"], dal="2027-03-09", al="2027-03-10", entro="2027-03-04"), "2026-11-16")
    verifica("1. riconosciuta dal numero del regolamento anche con la data cambiata", c.corrisponde_esistente(proposta, [voce]) is voce)
    cambiamenti, dubbi = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {id_vecchio})
    verifica("1. categorie, stato e prova seguono il regolamento", voce["categorie"] == ["master"] and voce["stato"] == "non_autorizzato" and "MASTER OVER 30" in voce["prova"], voce)
    verifica("1. date e scadenza seguono il regolamento", (str(voce["data_inizio"]), str(voce["scadenza_iscrizione"])) == ("2027-03-09", "2027-03-04"), voce)
    verifica("1. la data nell'id segue data_inizio", voce["id"] == "2027-03-09" + id_vecchio[10:], voce["id"])
    verifica("1. il cambio è scritto in note_interne", "Aggiornata il 2026-11-16 da converti_fisr.py" in voce["note_interne"] and id_vecchio in voce["note_interne"])
    verifica("1. nome, luogo e organizzatore non cambiano", (voce["nome"], voce["luogo"], voce["organizzatore"]) == ("1° Trofeo di Prova", "Prova", "A.S.D. Prova"), voce)
    prima = copy.deepcopy(voce)
    verifica("1. una seconda lettura uguale non cambia nulla", c.aggiorna_dal_regolamento(voce, proposta, "2026-11-23", {voce["id"]}) == ([], []) and voce == prima)

    # 2. Prova scritta a mano: non si riscrive, si segnala (una volta sola)
    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9001", ["ALLIEVI"]), "2026-11-01"))
    voce["prova"] = "Regolamento, art. 9-10: categorie ammesse Allievi."
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9001", ["ALLIEVI", "MASTER OVER 30"]), "2026-11-16")
    cambiamenti, dubbi = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]})
    verifica("2. prova a mano: categorie e stato restano", not cambiamenti and voce["categorie"] == [] and voce["stato"] == "escluso", cambiamenti)
    verifica("2. prova a mano: segnalata in note_interne", len(dubbi) == 1 and "Da controllare (converti_fisr.py)" in voce["note_interne"], dubbi)
    nota = voce["note_interne"]
    c.aggiorna_dal_regolamento(voce, proposta, "2026-11-23", {voce["id"]})
    verifica("2. la segnalazione non si ripete ogni settimana", voce["note_interne"] == nota)

    # 3. 'amatori' dalla pagina dell'organizzatore resta quando il regolamento toglie i Master
    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9002", ["ALLIEVI", "MASTER OVER 30"]), "2026-11-01"))
    voce["categorie"] = ["master", "amatori"]
    voce["prova"] += " Pagina dell'organizzatore, sezione 'Programma': '21K Fitness'."
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9002", ["ALLIEVI"]), "2026-11-16")
    c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]})
    verifica("3. resta 'amatori', va via 'master'", voce["categorie"] == ["amatori"], voce["categorie"])
    verifica("3. la prova dell'organizzatore resta accanto alla frase nuova", "nessuna riga Master o Amatori." in voce["prova"] and voce["prova"].endswith("'21K Fitness'."), voce["prova"])
    verifica("3. con una categoria rimasta lo stato resta confermato", voce["stato"] == "confermato", voce["stato"])

    # 4. Il regolamento toglie i Master a una gara confermata: esclusa; le distanze vecchie si segnalano, non si cancellano
    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9003", ["MASTER OVER 30"]), "2026-11-01"))
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9003", ["ALLIEVI"]), "2026-11-16")
    cambiamenti, dubbi = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]})
    verifica("4. confermato → escluso", voce["stato"] == "escluso" and voce["categorie"] == [], (voce["stato"], voce["categorie"]))
    verifica("4. distanze vecchie segnalate, non cancellate", voce["distanze"] != [] and any("distanze" in dubbio for dubbio in dubbi), dubbi)

    # 5. Riga senza regolamento con la data cambiata: non si unisce, si scrive il sospetto
    vecchia = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10"), None, "2026-11-01"))
    nuova = c.costruisci_evento(riga_finta("2027-03-17"), None, "2026-11-16")
    verifica("5. senza numero di regolamento una data diversa non viene riconosciuta", c.corrisponde_esistente(nuova, [vecchia]) is None)
    segnalazioni = c.segnala_possibili_doppioni([nuova], [vecchia], set(), "2026-11-02")
    verifica("5. sospetto di doppione scritto nella voce nuova", len(segnalazioni) == 1 and "Possibile doppione di " + vecchia["id"] in nuova["note_interne"], segnalazioni)
    altra = c.costruisci_evento(riga_finta("2027-03-17"), None, "2026-11-16")
    verifica("5. nessun sospetto se la voce vecchia è ancora in lista (due gare vere con lo stesso nome)", c.segnala_possibili_doppioni([altra], [vecchia], {id(vecchia)}, "2026-11-02") == [])

    # 6. Autorizza solo la lista: un regolamento senza riga in lista non promuove una voce non_autorizzato
    voce = voce_scritta(c.costruisci_evento(riga_finta(non_autorizzata=True), regolamento_finto("9005", ["MASTER OVER 30"]), "2026-11-01"))
    verifica("6. premessa: non_autorizzato con prova", voce["stato"] == "non_autorizzato" and bool(voce["prova"]), voce["stato"])
    solo_regolamento = c.costruisci_evento(None, regolamento_finto("9005", ["MASTER OVER 30"]), "2026-11-16")
    verifica("6. riconosciuta dal numero anche senza riga in lista", c.corrisponde_esistente(solo_regolamento, [voce]) is voce)
    verifica("6. senza la lista nessuna promozione", c.promuovi(voce, solo_regolamento, "2026-11-16") == [] and voce["stato"] == "non_autorizzato", voce["stato"])
    dalla_lista = c.costruisci_evento(riga_finta(non_autorizzata=False), regolamento_finto("9005", ["MASTER OVER 30"]), "2026-11-16")
    c.promuovi(voce, dalla_lista, "2026-11-16")
    verifica("6. promossa quando la lista non la segna più come non autorizzata", voce["stato"] == "confermato", voce["stato"])

    # 7. Cambio di data con l'id nuovo già occupato
    voce = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10"), regolamento_finto("9006", ["MASTER OVER 30"]), "2026-11-01"))
    proposta = c.costruisci_evento(riga_finta("2027-03-12"), regolamento_finto("9006", ["MASTER OVER 30"], dal="2027-03-12", al="2027-03-12"), "2026-11-16")
    occupati = {voce["id"], "2027-03-12" + voce["id"][10:]}
    c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", occupati)
    verifica("7. l'id nuovo non ne copre un altro", voce["id"] == "2027-03-12" + proposta["id"][10:] + "-2", voce["id"])

    # 8. Voce legata a un altro regolamento: non si tocca
    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9007", ["ALLIEVI"]), "2026-11-01"))
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9099", ["MASTER OVER 30"]), "2026-11-16")
    prima = copy.deepcopy(voce)
    verifica("8. regolamento diverso: nessun cambio", c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]}) == ([], []) and voce == prima)

    # 9. I campi di lavoro non finiscono in eventi.yaml
    testo = c.emetti_evento(proposta)
    verifica("9. nessun campo di lavoro nel testo scritto", not any(chiave in testo for chiave in proposta if chiave.startswith("_")), testo)

    # 10. Voce nata dalla sola lista (senza prova); poi arriva il regolamento, che dà un'altra data d'inizio
    voce = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10", non_autorizzata=True), None, "2026-11-01"))
    id_vecchio = voce["id"]
    proposta = c.costruisci_evento(riga_finta("2027-03-10"), regolamento_finto("9010", ["MASTER OVER 30"], dal="2027-03-11", al="2027-03-11"), "2026-11-16")
    verifica("10. riconosciuta dalla data della lista anche se il regolamento ne dà un'altra", c.corrisponde_esistente(proposta, [voce]) is voce, proposta["id"])
    promozione = c.promuovi(voce, proposta, "2026-11-16")
    cambiamenti, dubbi = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {id_vecchio})
    verifica("10. promossa con la prova del regolamento", bool(promozione) and voce["categorie"] == ["master"] and voce["stato"] == "confermato", promozione)
    verifica("10. una volta legata al regolamento ne segue la data, e l'id con lei", str(voce["data_inizio"]) == "2027-03-11" and voce["id"].startswith("2027-03-11-"), (voce["id"], cambiamenti))

    # 11. Il nome segue la fonte quando la lista federale cambia il titolo (e solo allora)
    voce = voce_scritta(c.costruisci_evento(riga_finta(titolo="GRAN PREMIO DI PROVA - VI Memorial Tizio Caio"), regolamento_finto("9011", ["MASTER OVER 30"]), "2026-11-01"))
    voce["nome"] = "Gran Premio di Prova — VI Memorial Tizio Caio"       # ritoccato a mano
    id_prima = voce["id"]
    stessa = c.costruisci_evento(riga_finta(titolo="Gran premio  di prova - VI MEMORIAL TIZIO CAIO Attivita' non ancora autorizzata"), regolamento_finto("9011", ["MASTER OVER 30"]), "2026-11-09")
    verifica("11. stesse parole (cambiano solo maiuscole, spazi e la dicitura 'non autorizzata'): il ritocco a mano resta",
             c.aggiorna_nome(voce, stessa, "2026-11-09", True) == ([], False) and voce["nome"] == "Gran Premio di Prova — VI Memorial Tizio Caio", voce["nome"])
    cambiata = c.costruisci_evento(riga_finta(titolo="MEMORIAL TIZIO CAIO - GRAN PREMIO DI PROVA - VII edizione"), regolamento_finto("9011", ["MASTER OVER 30"]), "2026-11-16")
    rinomina, registrato = c.aggiorna_nome(voce, cambiata, "2026-11-16", True)
    verifica("11. titolo cambiato: il nome diventa quello nuovo, con maiuscole normali", bool(rinomina) and voce["nome"] == "Memorial Tizio Caio - Gran Premio di Prova - VII edizione", voce["nome"])
    verifica("11. nome_fonte ricorda il titolo nuovo com'è nella fonte", voce["nome_fonte"] == "MEMORIAL TIZIO CAIO - GRAN PREMIO DI PROVA - VII edizione", voce["nome_fonte"])
    verifica("11. il nome vecchio resta scritto in note_interne e l'id non cambia", "Gran Premio di Prova — VI Memorial Tizio Caio" in voce["note_interne"] and voce["id"] == id_prima, voce["id"])
    verifica("11. una seconda lettura uguale non cambia nulla", c.aggiorna_nome(voce, cambiata, "2026-11-23", True) == ([], False))

    # 12. Prima lettura: il titolo si registra, il nome non cambia
    voce = voce_scritta(c.costruisci_evento(riga_finta(titolo="1° Trofeo di Prova"), None, "2026-11-01"))
    voce["nome"], voce["nome_fonte"] = "Primo Trofeo di Prova (a mano)", ""
    proposta = c.costruisci_evento(riga_finta(titolo="1° TROFEO DI PROVA BIS"), None, "2026-11-16")
    rinomina, registrato = c.aggiorna_nome(voce, proposta, "2026-11-16", True)
    verifica("12. nome_fonte vuoto: titolo registrato, nome intatto", rinomina == [] and registrato and voce["nome"] == "Primo Trofeo di Prova (a mano)" and voce["nome_fonte"] == "1° TROFEO DI PROVA BIS", voce)

    # 13. Più righe della lista per la stessa voce, o proposta dal solo regolamento: il nome non si tocca
    voce = voce_scritta(c.costruisci_evento(riga_finta(titolo="Trofeo Alfa"), None, "2026-11-01"))
    prima = copy.deepcopy(voce)
    altra_gara = c.costruisci_evento(riga_finta(titolo="Trofeo Beta"), None, "2026-11-16")
    verifica("13. due righe per la stessa voce: non si sceglie un titolo", c.aggiorna_nome(voce, altra_gara, "2026-11-16", False) == ([], False) and voce == prima)
    solo_regolamento = c.costruisci_evento(None, regolamento_finto("9013", ["MASTER OVER 30"]), "2026-11-16")
    verifica("13. proposta dal solo regolamento: il nome non si tocca", c.aggiorna_nome(voce, solo_regolamento, "2026-11-16", True) == ([], False) and voce == prima)

    # 14. Maiuscole tratto per tratto, e posizione del campo nel file
    verifica("14. titolo maiuscolo solo in parte", c.normalizza_nome("INTERNAZIONALI D'ITALIA OPEN INDOOR -VII Memorial Tizio Caio") == "Internazionali d'Italia Open Indoor - VII Memorial Tizio Caio",
             c.normalizza_nome("INTERNAZIONALI D'ITALIA OPEN INDOOR -VII Memorial Tizio Caio"))
    verifica("14. un titolo già scritto bene resta com'è", c.normalizza_nome("3° Trofeo della Befana - Tappa GPG") == "3° Trofeo della Befana - Tappa GPG", c.normalizza_nome("3° Trofeo della Befana - Tappa GPG"))
    righe_scritte = c.emetti_evento(altra_gara).split("\n")
    verifica("14. nome_fonte è scritto subito dopo nome", righe_scritte[1].startswith("  nome: ") and righe_scritte[2] == '  nome_fonte: "Trofeo Beta"', righe_scritte[:3])

    # 15. Le frasi dello script vanno prima della traccia dell'arricchimento, che resta l'ultima frase di note_interne
    traccia = "Arricchimento 2026-11-06: sito non trovato; ricerche: 'Club di Prova pattinaggio' | 'Trofeo di Prova 2027'; pagine: nessuna."
    verifica("15. senza traccia la frase va in fondo", c.aggiungi_a_note_interne("Nota a mano.", "Frase dello script.") == "Nota a mano. Frase dello script.")
    verifica("15. con la traccia la frase va subito prima", c.aggiungi_a_note_interne("Nota a mano. " + traccia, "Frase dello script.") == "Nota a mano. Frase dello script. " + traccia,
             c.aggiungi_a_note_interne("Nota a mano. " + traccia, "Frase dello script."))
    verifica("15. note con la sola traccia", c.aggiungi_a_note_interne(traccia, "Frase dello script.") == "Frase dello script. " + traccia)
    verifica("15. note vuote o frase vuota", c.aggiungi_a_note_interne("", "Frase dello script.") == "Frase dello script." and c.aggiungi_a_note_interne(None, "") == ""
             and c.aggiungi_a_note_interne(traccia, "") == traccia)
    traccia_vecchia = "Arricchimento 2026-10-20: sito non raggiungibile; ricerche: nessuna; pagine: nessuna."
    verifica("15. due tracce (dati vecchi): la frase va prima dell'ultima", c.aggiungi_a_note_interne(traccia_vecchia + " " + traccia, "Frase dello script.") == traccia_vecchia + " Frase dello script. " + traccia)
    verifica("15. coda_arricchimento dà la traccia, o niente", c.coda_arricchimento("Nota a mano. " + traccia) == traccia and c.coda_arricchimento("Nota a mano.") == "" and c.coda_arricchimento(None) == "")

    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9015", ["MASTER OVER 30"], entro="2027-03-05"), "2026-11-01"))
    voce["note_interne"] = (str(voce["note_interne"]) + " Nota a mano. " + traccia).strip()
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9015", ["MASTER OVER 30"], entro="2027-03-06"), "2026-11-16")
    cambiamenti, _ = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]})
    verifica("15. regolamento cambiato: la frase dello script c'è e la traccia resta in coda",
             bool(cambiamenti) and "Aggiornata il 2026-11-16 da converti_fisr.py" in voce["note_interne"] and voce["note_interne"].endswith(traccia), voce["note_interne"])
    rinominata = c.costruisci_evento(riga_finta(titolo="Memorial Nuovo - Trofeo di Prova"), regolamento_finto("9015", ["MASTER OVER 30"], entro="2027-03-06"), "2026-11-23")
    rinomina, _ = c.aggiorna_nome(voce, rinominata, "2026-11-23", True)
    nota = voce["note_interne"]
    verifica("15. nome cambiato: la traccia resta in coda, una sola", bool(rinomina) and nota.endswith(traccia) and nota.count("Arricchimento ") == 1, nota)
    verifica("15. le frasi dello script restano in ordine di data, tutte prima della traccia",
             0 <= nota.find("Nota a mano.") < nota.find("Aggiornata il 2026-11-16") < nota.find("Nome aggiornato il 2026-11-23") < nota.find(traccia), nota)

    voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_finto("9016", ["ALLIEVI"]), "2026-11-01"))
    voce["prova"] = "Regolamento, art. 9-10: categorie ammesse Allievi."
    voce["note_interne"] = (str(voce["note_interne"]) + " " + traccia).strip()
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9016", ["ALLIEVI", "MASTER OVER 30"]), "2026-11-16")
    _, dubbi = c.aggiorna_dal_regolamento(voce, proposta, "2026-11-16", {voce["id"]})
    verifica("15. segnalazione 'Da controllare': prima della traccia", bool(dubbi) and "Da controllare (converti_fisr.py)" in voce["note_interne"] and voce["note_interne"].endswith(traccia), voce["note_interne"])

    voce = voce_scritta(c.costruisci_evento(riga_finta(non_autorizzata=True), None, "2026-11-01"))
    voce["note_interne"] = (str(voce["note_interne"]) + " " + traccia).strip()
    proposta = c.costruisci_evento(riga_finta(), regolamento_finto("9017", ["MASTER OVER 30"]), "2026-11-16")
    promozione = c.promuovi(voce, proposta, "2026-11-16")
    verifica("15. promozione: la frase dello script c'è e la traccia resta in coda",
             bool(promozione) and "Promossa il 2026-11-16 da converti_fisr.py" in voce["note_interne"] and voce["note_interne"].endswith(traccia), voce["note_interne"])

    # 16. Le pattinate non sono gare FISR: stessa data e stessa città non bastano a scambiarle
    pattinata = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10"), None, "2026-11-01"))
    pattinata.update({"id": "2027-03-10-pattinata-prova", "nome": "Pattinata – Prova", "tipo": "pattinata", "stato": "annunciato"})
    prima = copy.deepcopy(pattinata)
    proposta = c.costruisci_evento(riga_finta("2027-03-10"), regolamento_finto("9018", ["MASTER OVER 30"]), "2026-11-16")
    verifica("16. una pattinata nello stesso giorno e nella stessa città non viene scambiata per la gara", c.corrisponde_esistente(proposta, [pattinata]) is None)
    gara = voce_scritta(c.costruisci_evento(riga_finta("2027-03-10"), None, "2026-11-01"))
    verifica("16. la gara vera viene ancora riconosciuta, anche con la pattinata accanto", c.corrisponde_esistente(proposta, [pattinata, gara]) is gara)
    nuova = voce_scritta(c.costruisci_evento(riga_finta("2027-03-20", titolo="Pattinata Prova Trofeo"), None, "2026-11-16"))
    segnalazioni = c.segnala_possibili_doppioni([nuova], [pattinata], set(), "2027-01-01")
    verifica("16. una pattinata non viene segnalata come gara sparita dalla lista", segnalazioni == [] and pattinata == prima, segnalazioni)

    # 17-23. Programma cambiato senza che cambino date, scadenza o categorie: giri completi dello script in una cartella temporanea
    def regolamento_con_righe(numero: str, righe: list[tuple[str, str, str, str]]) -> dict:
        regolamento = regolamento_finto(numero, ["MASTER OVER 30"])
        regolamento["righe_programma"] = [{"categoria": a, "sesso": b, "distanza": d, "tipo": t} for a, b, d, t in righe]
        return regolamento

    programma_base = [("MASTER OVER 30", "F", "3000 m", "punti"), ("MASTER OVER 30", "M", "3000 m", "punti"), ("ALLIEVI", "M", "1000 m", "sprint")]
    with tempfile.TemporaryDirectory() as cartella:
        cartella = Path(cartella)
        eventi, programmi, raccolta = cartella / "eventi.yaml", cartella / "fisr_programmi_gare.yaml", cartella / "raccolta.json"
        voce = voce_scritta(c.costruisci_evento(riga_finta(), regolamento_con_righe("9100", programma_base), "2026-11-01"))
        # la seconda gara è futura alla prima lettura e passata dalla terza: la sua voce di memoria deve sparire
        regolamento_breve = regolamento_finto("9101", ["MASTER OVER 30"], dal="2026-11-25", al="2026-11-25", entro="2026-11-20")
        regolamento_breve["denominazione"] = "Gara Breve"
        passata = voce_scritta(c.costruisci_evento(riga_finta("2026-11-25", titolo="Gara Breve"), regolamento_breve, "2026-11-01"))
        eventi.write_text("# prova\n\n" + "\n".join(c.emetti_evento(v) for v in (passata, voce)), encoding="utf-8")

        def giro(letto_il: str, righe_programma: list[tuple[str, str, str, str]]) -> tuple[int, str]:
            raccolta.write_text(json.dumps({"generato_il": letto_il + "T06:00:00+00:00", "fonte": "prova", "filtro_da": "2026-11-01",
                                            "righe": [riga_finta()], "regolamenti_scansione": [regolamento_con_righe("9100", righe_programma), regolamento_breve]}), encoding="utf-8")
            uscita = io.StringIO()
            with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(io.StringIO()):
                codice = c.principale(["--raccolta", str(raccolta), "--eventi", str(eventi), "--programmi", str(programmi), "--scrivi"])
            return codice, uscita.getvalue()

        def voce_letta() -> dict:
            return next(v for v in c.yaml.safe_load(eventi.read_text(encoding="utf-8")) if str(v["id"]) == voce["id"])

        codice, rapporto = giro("2026-11-16", programma_base)
        memoria = c.carica_programmi(programmi)
        verifica("17. primo carico: il programma si registra senza segnalazioni", codice == 0 and list(memoria) == ["9100", "9101"] and "Aggiornata il" not in str(voce_letta().get("note_interne")) and "primo carico" in rapporto, (codice, memoria))
        verifica("17. il file scritto supera la verifica", c.verifica_programmi(programmi) == 0)
        voce_prima = voce_letta()
        codice, _ = giro("2026-11-23", list(reversed(programma_base)))
        verifica("18. stesse righe in un altro ordine: nessun cambiamento, letto_il resta quello della prima lettura", codice == 0 and voce_letta() == voce_prima and c.carica_programmi(programmi)["9100"]["letto_il"] == "2026-11-16")
        cambiato = [r for r in programma_base if r[1] != "M"] + [("MASTER OVER 30", "M", "5000 m", "eliminazione")]
        codice, rapporto = giro("2026-11-30", cambiato)
        dopo = voce_letta()
        nota = str(dopo.get("note_interne"))
        verifica("19. programma cambiato: la frase che l'arricchimento riconosce, con le righe tolte e aggiunte",
                 codice == 0 and "Aggiornata il 2026-11-30 da converti_fisr.py, il regolamento di gara id_manif 9100 è cambiato: programma Master/Amatori cambiato" in nota
                 and "'MASTER OVER 30 | M | 3000 m | punti'" in nota and "'MASTER OVER 30 | M | 5000 m | eliminazione'" in nota and "ALLIEVI" not in nota, nota)
        verifica("19. prova, distanze, stato e verificato_il non cambiano", all(dopo.get(campo) == voce_prima.get(campo) for campo in ("prova", "distanze", "stato", "categorie", "verificato_il", "data_inizio")), dopo)
        verifica("19. il rapporto lo elenca nella sua sezione, non tra i regolamenti cambiati", "## Programmi Master/Amatori cambiati (prova e distanze non toccate, decide chi rivede): 1" in rapporto and "## Regolamenti cambiati (voci aggiornate, prima → dopo): 0" in rapporto, rapporto)
        memoria = c.carica_programmi(programmi)
        verifica("19. la memoria tiene la lettura nuova e toglie la gara passata", list(memoria) == ["9100"] and memoria["9100"]["letto_il"] == "2026-11-30", memoria)
        codice, _ = giro("2026-12-07", cambiato)
        verifica("20. una seconda lettura uguale non riscrive la frase", codice == 0 and str(voce_letta().get("note_interne")) == nota)
        # 21. un regolamento non letto in questa raccolta (sito irraggiungibile) resta in memoria, finché la gara non è passata
        raccolta_senza = json.loads(raccolta.read_text(encoding="utf-8"))
        raccolta_senza["generato_il"], raccolta_senza["regolamenti_scansione"] = "2026-12-14T06:00:00+00:00", []
        raccolta.write_text(json.dumps(raccolta_senza), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            codice = c.principale(["--raccolta", str(raccolta), "--eventi", str(eventi), "--programmi", str(programmi), "--scrivi"])
        verifica("21. regolamento non letto: la memoria resta com'era", codice == 0 and c.carica_programmi(programmi) == memoria)
        # 22. file ritoccato a mano o rovinato: lo script si ferma senza scrivere eventi.yaml
        testo_eventi = eventi.read_text(encoding="utf-8")
        programmi.write_text(programmi.read_text(encoding="utf-8").replace('id_manif: "9100"', "id_manif: 9100"), encoding="utf-8")
        codice, _ = giro("2026-12-21", programma_base)
        verifica("22. file non valido: si ferma e non scrive eventi.yaml", codice == 1 and eventi.read_text(encoding="utf-8") == testo_eventi)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            verifica("22. --solo-verifica-programmi lo segnala", c.principale(["--solo-verifica-programmi", "--programmi", str(programmi)]) == 1)
    # 23. righe con testo strano nel regolamento: nel file entrano sempre valide
    strano = regolamento_con_righe("9102", [("MASTER | OVER 30", "F\n", "x" * 200, ""), ("ALLIEVI", "M", "1000 m", "sprint")])
    righe = c.righe_del_programma(strano)
    verifica("23. separatore e lunghezze corretti, solo righe Master/Amatori", len(righe) == 1 and righe[0].count(" | ") == 3 and bool(c.ESPRESSIONE_RIGA_PROGRAMMA.fullmatch(righe[0])), righe)

    # 24. campo di gara: l'indirizzo resta intero, la descrizione si accorcia a fine parola (Pordenone, regolamento 7109: «Via S…»)
    lunga = "Circuito stradale chiuso al traffico di 42 km " + "con passaggio per molti paesi diversi " * 6 + "e arrivo in città."
    frase = c.frase_campo_di_gara(lunga, "Via San Valentino")
    descrizione = frase.split(" Indirizzo: ")[0].removeprefix("Campo di gara: ")
    verifica("24. descrizione lunga: accorciata a fine parola, entro il limite, e l'indirizzo intero in coda", frase.endswith("Indirizzo: Via San Valentino.") and descrizione.endswith("…") and len(descrizione) <= c.LUNGHEZZA_MASSIMA_DESCRIZIONE_CAMPO and descrizione[:-1] in lunga and lunga[len(descrizione) - 1] == " ", frase)
    verifica("24. descrizione corta: intera, con il punto, e l'indirizzo senza il punto doppio del modulo", c.frase_campo_di_gara("Pista mt 175 con curve sopraelevate", "via B. Croce Imola.") == "Campo di gara: Pista mt 175 con curve sopraelevate. Indirizzo: via B. Croce Imola.")
    verifica("24. caselle non separate (formato vecchio): via la coda del CAP, come prima", c.frase_campo_di_gara("Pista di prova, Via Roma 1. CAP della località 00100.", "") == "Campo di gara: Pista di prova, Via Roma 1.")
    verifica("24. solo indirizzo, o nulla", c.frase_campo_di_gara("", "Piazza Grande 1") == "Indirizzo: Piazza Grande 1." and c.frase_campo_di_gara(" ", "") == "")
    verifica("24. parola più lunga del limite: tagliata lo stesso, mai oltre il limite", c.accorcia_a_fine_parola("x" * 300, 220) == "x" * 219 + "…")
    try:
        c.frase_campo_di_gara(None, "")
        fermato = False
    except ValueError:
        fermato = True
    verifica("24. ingresso che non è un testo: si ferma", fermato)
    con_indirizzo = dict(regolamento_finto("9103", ["MASTER OVER 30"]), campo_gara="Pista di prova", indirizzo_campo_gara="Via della Prova 3")
    voce = c.costruisci_evento(riga_finta(), con_indirizzo, "2026-12-15")
    verifica("24. la voce nuova ha descrizione e indirizzo nelle note", "Campo di gara: Pista di prova. Indirizzo: Via della Prova 3." in voce["note"], voce["note"])

    # 25. campionati italiani su strada, di maratona e di mezza maratona: un titolo senza la M non basta a escludere Master e Amatori
    stati_attesi = {
        "Campionato Italiano strada cat. R/A/J/S - Trofeo Skate Italia cat. R12": "da_verificare",      # Sulmona 2027
        "Campionati Italiani su strada - cat. R/A/J/S": "da_verificare",
        "Campionato Italiano Maratona cat. J/S": "da_verificare",
        "Campionato Italiano Maratona cat.J/S Campionato Italiano Mezza Maratona cat. Allievi": "da_verificare",
        "Campionati Italiani su strada cat. MASTER": "da_verificare",
        "Campionato Italiano su strada cat. A/J/S/M": "confermato",
        "Campionati Italiani su strada cat. Master - Ferrara": "confermato",
        "Campionato Italiano 1/2 maratona cat. Allievi - Campionato Italiano maratona cat. J/S/M": "confermato",
        "Campionato Italiano Strada cat. R - Trofeo Skate Italia su strada cat. R12": "escluso",
        "Campionato Italiano Mezza Maratona cat. Allievi": "da_verificare",
        "Campionato Italiano 1/2 maratona cat. Allievi": "da_verificare",
        "Campionato Italiano Mezza Matatona cat. A": "da_verificare",      # l'errore di battitura è della lista del 2025
        "Campionato Regionale Mezza Maratona cat. Allievi": "escluso",
        "Campionato Italiano Strada cat. R - Trofeo Mezza Maratona cat. R12": "escluso",
        "Campionato Italiano Pista cat. A/J/S": "escluso",
        "Campionato Italiano Pista 2021/2022 cat. A/J/S": "escluso",
        "Campionato Italiano Indoor cat. A/J/S": "escluso",
        "Campionato Italiano pista cat. A/J/S - Campionato Italiano strada cat. R": "escluso",
        "Campionati Europei strada cat. A/J/S": "escluso",
    }
    for titolo, stato_atteso in stati_attesi.items():
        voce = c.costruisci_evento(riga_finta(titolo=titolo), None, "2026-12-28")
        prova_coerente = bool(voce["prova"]) == (stato_atteso != "da_verificare") and bool(voce["verificato_il"]) == bool(voce["prova"])
        verifica(f"25. «{titolo}» → {stato_atteso}", voce["stato"] == stato_atteso and voce["categorie"] == (["master"] if stato_atteso == "confermato" else []) and prova_coerente, (voce["stato"], voce["categorie"], voce["prova"]))
    senza_sigla = "Campionato Italiano strada cat. R/A/J/S"
    for stato_scritto in ("annunciato", "da_verificare"):
        voce = voce_scritta(c.costruisci_evento(riga_finta(titolo=senza_sigla), None, "2026-12-28"))
        voce["stato"] = stato_scritto
        prima = copy.deepcopy(voce)
        verifica(f"25. voce {stato_scritto} e titolo senza M: resta com'è", c.promuovi(voce, c.costruisci_evento(riga_finta(titolo=senza_sigla), None, "2027-01-03"), "2027-01-03") == [] and voce == prima, voce)
        c.promuovi(voce, c.costruisci_evento(riga_finta(titolo=senza_sigla + "/M"), None, "2027-03-07"), "2027-03-07")
        verifica(f"25. voce {stato_scritto} e titolo che aggiunge la M: confermata", voce["stato"] == "confermato" and voce["categorie"] == ["master"] and bool(voce["prova"]), voce)
    try:
        c.titolo_non_basta_a_escludere(None)
        fermato = False
    except ValueError:
        fermato = True
    verifica("25. titolo che non è un testo: si ferma", fermato)

    superate = sum(esiti)
    print(f"\n{superate}/{len(esiti)} prove superate")
    if not esiti:
        print("ERRORE: nessuna prova eseguita", file=sys.stderr)
        return 1
    return 0 if superate == len(esiti) else 1


if __name__ == "__main__":
    sys.exit(principale())
