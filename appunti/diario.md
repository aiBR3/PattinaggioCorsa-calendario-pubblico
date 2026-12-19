# Diario: cosa non ha funzionato

Scopo: non risolvere lo stesso problema due volte. Prima di tentare qualcosa, cerca qui.

Una voce per problema: un titolo e, sotto, che cosa non funziona e che cosa fare invece. Qui va solo ciò che non si deve ritentare allo stesso modo e che non è già scritto in un prompt o in un `LEGGIMI.md`; un guasto passeggero (un sito che oggi non risponde, un errore di rete) non va qui (regola 5 di `CLAUDE.md`). Quando un problema si risolve per sempre, o la sua soluzione entra in un prompt o in uno script, la voce si toglie.

## Sessione Claude: quali API di GitHub rispondono

In una sessione Claude funziona solo REST (`gh api repos/aiBR3/…`): GraphQL, `gh pr create` e `gh pr list` rispondono 403. Il proxy blocca anche le API di Pages, degli environment, dei segreti, dei permessi di Actions e dei collaboratori, e ogni chiamata verso repository non collegati alla sessione: quelle impostazioni le cambia il proprietario dalla pagina di GitHub. Blocca anche la scrittura dello stato di un commit (`POST …/statuses/SHA`: 403 «Write access to this GitHub API path is not permitted through this proxy», 2026-12-15) e la cancellazione di un ramo (`DELETE …/git/refs/heads/…`: lo stesso 403; `git push --delete` cade con «unexpected disconnect», 2026-12-19): i rami li cancella il proprietario. Per lasciare un segno su GitHub senza scrivere nel repository si commenta una issue, come fa `segnala_guasti.py esito`. Avviare un workflow non serve: dal 2026-12-19 ogni esecuzione avviata dall'account degli agenti, anche con un push su un ramo, finisce in «startup_failure» senza job, per la policy delle Actions del proprietario (`appunti/compiti-del-proprietario.md`). I ruleset si leggono (`/rulesets`, `/rules/branches/main`).

## GitHub: conflitto dopo il rinomina di una cartella

Quando una PR rinomina una cartella, GitHub segna in conflitto le PR aperte che modificano file di quella cartella, anche se `git merge` in locale le fonde senza problemi. Si fonde prima la PR del rinomina e si aprono le altre dopo; se sono già aperte, si ribasano (`git rebase origin/main`) e si spingono con `--force-with-lease=ramo:sha-remoto` (il `--force-with-lease` semplice fallisce dopo un `git fetch`).

## Account di Claude: push rifiutato con «Claude doesn't have GitHub access»

Il push dell'account di Claude passa solo se l'app Claude resta installata e attiva sull'account del proprietario ("Installed GitHub Apps"); l'autorizzazione ad agire a nome del proprietario ("Authorized GitHub Apps") invece si può revocare. Se il push viene rifiutato con quel messaggio, si controlla che l'app non sia sospesa, senza cercare altre strade per scrivere.

## Ricerca web: i siti delle piccole società

Con la ricerca normale escono giornali, PDF di altre federazioni e pattinaggio su ghiaccio; il nome della società tra virgolette e la ricerca estesa danno risultati più utili. Un sito trovato si verifica sempre aprendolo (titolo, dominio, testo): il risultato di ricerca da solo non basta.

## Social: Facebook e Instagram non si leggono

WebFetch rifiuta le pagine di Facebook e Instagram (`robots_disallowed`) e lo scaricamento dalla shell è bloccato dal controllo dei permessi della sessione: i social si leggono solo con un browser, e mai con un profilo fittizio. Tra i due, Facebook mostra di più a chi non ha fatto l'accesso (presentazione, ultimi post ed eventi delle pagine pubbliche).

## Aggregatori: le schede di ahotu.com non si aprono

Le schede di ahotu.com non si aprono né dalla shell (403) né con WebFetch (nessun testo); myswitzerland.com dalla shell risponde 406. Si salta il risultato oppure, se il titolo nomina gara e città, si fa la ricerca mirata del passo 4 di `agenti/scoperta.md` per arrivare al sito dell'organizzatore; per gli altri portali turistici si prova WebFetch (l'indirizzo è uscito da una ricerca), non la shell.

## Federazione spagnola: fep.es risponde 406 a «Mozilla/5.0»

Il sito della federazione spagnola (fep.es) risponde `406 Not Acceptable` a `curl -A "Mozilla/5.0"`, l'identificativo che usano i prompt. Risponde invece, pagine e PDF delle circolari compresi, a un identificativo che dice chi legge: `curl -sL -A "PattinaggioCorsa-calendario-pubblico/1.0 (+https://github.com/aiBR3/PattinaggioCorsa-calendario-pubblico)" INDIRIZZO` (provato il 2026-12-09). Non ci si presenta come un browser: un sito che rifiuta anche l'identificativo onesto si legge con WebFetch, che il 2026-12-09 leggeva anche la tabella del calendario, oppure resta non raggiungibile.

## Actions: per commentare una PR non basta `issues: write`

Con il token di Actions (`github.token`) e i permessi `issues: write` e `pull-requests: read`, il commento su una PR (`POST …/issues/N/comments`) risponde 403 «Resource not accessible by integration», anche se la documentazione dell'API dice che basta la scrittura su Issues oppure su Pull requests (`fusione.yml`, 2026-12-10). Un workflow che scrive o aggiorna commenti sulle PR chiede `pull-requests: write`; `issues: write` serve per le issue, come gli avvisi dei guasti.
