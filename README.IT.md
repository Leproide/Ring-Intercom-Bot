# Ring Intercom Bot

[English 🇬🇧](README.md) · [Changelog](CHANGELOG.md) · [Sicurezza](SECURITY.md)

![Python](https://img.shields.io/badge/Python-3.11%2F3.12-blue) ![Windows](https://img.shields.io/badge/Windows-supportato-blue) ![Linux](https://img.shields.io/badge/Linux-supportato-orange) ![Docker](https://img.shields.io/badge/Docker-supportato-blue) ![Licenza](https://img.shields.io/badge/Licenza-GPLv3-green)

[![Tests](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/tests.yml) [![Security](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/security.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/security.yml) [![Release](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/Leproide/Ring-Intercom-Bot/actions/workflows/docker-publish.yml)

Bot Telegram self-hosted per la gestione degli accessi ai propri Ring Intercom. Apri il portone, concedi e revoca permessi e ricevi notifiche del citofono da una chat privata Telegram. Ispirato a [Broadlink-Gate-Bot](https://github.com/Leproide/Broadlink-Gate-Bot), implementato indipendentemente in Python.

Non richiede Home Assistant, MQTT, porte in ingresso né un server web pubblico. Richiede Internet, Telegram e il cloud Ring. L'integrazione Ring utilizza API non ufficiali: è software beta, non un sistema di accesso per emergenze.

## Indice

- [Funzionalità](#funzionalità)
- [Installazione](#installazione)
- [Utilizzo del bot](#utilizzo-del-bot)
- [Permessi e sicurezza](#permessi-e-sicurezza)
- [Configurazione e dati persistenti](#configurazione-e-dati-persistenti)
- [Aggiornamento e migrazione Docker](#aggiornamento-e-migrazione-docker)
- [Risoluzione dei problemi](#risoluzione-dei-problemi)
- [Test e limitazioni](#test-e-limitazioni)
- [CI/CD e release](#cicd-e-release)
- [Licenza](#licenza)

## Funzionalità

- Tastiera Telegram persistente con **🚪 Apri** e **🏠 Menu** sotto il campo di scrittura, senza cercare vecchi messaggi.
- Apertura immediata con un tap, senza conferma. Selezione automatica dell'unico interfono; portone predefinito configurabile per più dispositivi.
- Gestione grafica da Telegram: approvazione/rifiuto richieste, elenco utenti, dettaglio ed eliminazione con conferma.
- Accessi permanenti, temporanei di 24 ore o 7 giorni e monouso (un tentativo entro 24 ore); scadenze e quota controllate prima dell'invio.
- Notifiche Ring opzionali per suonate e comandi di apertura; apertura dalle notifiche recenti e preferenze individuali.
- Registro con nome, username se noto, ID numerico, portone, esito e data/ora italiana (`GG/MM/AAAA HH:MM:SS CET/CEST`, Europe/Rome). Lo storico rimane dopo l'eliminazione dell'utente.
- Stato interfono e batteria se fornita da Ring, modalità manutenzione e log applicativi con rotazione.
- SQLite persistente per permessi, rate limiting e protezione dai duplicati. Login Ring guidato con 2FA e rinnovo token; nessuna password Ring salvata.
- Rete Telegram: timeout espliciti, tentativi di avvio, recupero automatico del long polling tramite libreria e un secondo tentativo di acknowledgement dei pulsanti. Nessun reinvio applicativo di un'apertura già inoltrata.
- Windows, Linux, Docker Compose, systemd e NSSM opzionale; interfaccia italiana e inglese.

## Installazione

Usa Python 3.11 o 3.12 oppure Docker con Compose v2. Crea un bot dedicato con [@BotFather](https://t.me/BotFather), recupera il tuo ID Telegram numerico da una fonte attendibile e verifica che l'account Ring possa già aprire l'interfono dall'app ufficiale. Abilita la 2FA su entrambi gli account. Non condividere il token del bot.

### Windows (PowerShell)

Estrai la release in una cartella privata, apri PowerShell al suo interno ed esegui:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\Run.ps1
```

In alternativa, configurazione manuale:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe ring_bot.py setup
.\.venv\Scripts\python.exe ring_bot.py run
```

Per avvio e riavvio automatici puoi usare [NSSM](https://nssm.cc/) (da installare separatamente). Ferma prima l'istanza in esecuzione. Da PowerShell amministrativa:

```powershell
$Root = (Resolve-Path .).Path
nssm install RingIntercomBot "$Root\.venv\Scripts\python.exe" "ring_bot.py run"
nssm set RingIntercomBot AppDirectory "$Root"
nssm set RingIntercomBot Start SERVICE_AUTO_START
nssm set RingIntercomBot AppExit Default Restart
```

In `services.msc` configura il servizio con un account locale dedicato non privilegiato, con lettura/esecuzione sulla cartella del progetto e modifica su `data`. Limita le ACL NTFS dei dati agli amministratori attendibili e a tale account. Avvia con `nssm start RingIntercomBot`.

### Linux (Debian / Ubuntu)

```bash
sudo apt update && sudo apt install -y python3 python3-venv
bash install.sh
bash run.sh
```

Esegui come utente normale, non root. `data` deve essere privata (`chmod 700 data`). Su Fedora installa Python e pip con `sudo dnf install python3 python3-pip` e usa gli stessi script con una versione Python supportata.

### Linux systemd

Per una nuova installazione, dalla directory estratta:

```bash
sudo useradd --system --user-group --home-dir /var/lib/ring-intercom-bot --shell /usr/sbin/nologin ringbot
sudo install -d -m 755 /opt/ring-intercom-bot
sudo cp ring_bot.py ring_client.py permissions.py requirements.txt /opt/ring-intercom-bot/
sudo python3 -m venv /opt/ring-intercom-bot/.venv
sudo /opt/ring-intercom-bot/.venv/bin/python -m pip install -r /opt/ring-intercom-bot/requirements.txt
sudo install -d -o ringbot -g ringbot -m 700 /var/lib/ring-intercom-bot
sudo -u ringbot env RINGBOT_DATA_DIR=/var/lib/ring-intercom-bot /opt/ring-intercom-bot/.venv/bin/python /opt/ring-intercom-bot/ring_bot.py setup
sudo install -m 644 deploy/ring-intercom-bot.service /etc/systemd/system/ring-intercom-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now ring-intercom-bot
sudo journalctl -u ring-intercom-bot -f
```

Salta `useradd` se esiste già l'utente dedicato. Per migrare una configurazione esistente, arrestala, esegui un backup, copia tutti i dati in `/var/lib/ring-intercom-bot`, imposta il proprietario `ringbot:ringbot` e salta il setup. Il servizio si riavvia in caso di errore fatale.

### Docker Compose (Windows Docker Desktop / Linux)

Il bind mount `./data:/data` è predefinito. Non vengono creati volumi Docker per lo stato. Conserva questa directory accanto al Compose. Per una nuova installazione, crea prima `data`.

Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force ./data | Out-Null
```

Linux (Bash, filesystem locale):

```bash
mkdir -p data
sudo chown -R 10001:10001 ./data
sudo chmod 700 ./data
printf 'RINGBOT_STATE_PERMISSIONS=posix\n' >> .env
```

Se `.env` contiene già la chiave, modifica quella esistente invece di duplicarla. Da entrambi i sistemi:

```bash
docker compose build
docker compose run --rm ringbot setup
docker compose up -d
docker compose logs -f
```

Se hai già configurato il bot, salta `setup`. Il container usa UID 10001, nessuna capability, filesystem root in sola lettura e nessuna porta pubblicata. `docker compose down` non cancella la cartella host. La modalità Docker predefinita `host-acl` tenta di applicare 0700; se il mount non lo permette, prosegue con un avviso e verifica la scrittura effettiva. Su Windows proteggi `data` con ACL NTFS private; il container non può verificarle. Su Linux usa `posix` per imporre il controllo 0700 anche in Docker. Fuori da Docker il controllo POSIX resta attivo su Linux. Non usare filesystem di rete SMB/NFS per SQLite: i lock e WAL potrebbero non funzionare correttamente.

### Container precompilato (GHCR)

Le immagini del progetto vengono pubblicate al rilascio di tag di versione su `ghcr.io/leproide/ring-intercom-bot` per `linux/amd64` e `linux/arm64` (anche Raspberry Pi OS a 64 bit). Scarica `docker-compose.ghcr.yml` dalla release o dal repository. Prepara `data` e i permessi host come descritto sopra. Non viene usato alcun volume nominato.

Per una nuova installazione:

```bash
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml run --rm ringbot setup
docker compose -f docker-compose.ghcr.yml up -d
docker compose -f docker-compose.ghcr.yml logs -f
```

Se il bot è già configurato, arresta la vecchia installazione, fai il backup di `data` e salta il setup. Dalla stessa directory del progetto Compose esegui:

```bash
docker compose down
docker compose -f docker-compose.ghcr.yml pull
docker compose -f docker-compose.ghcr.yml up -d
```

Per gli aggiornamenti successivi usa `pull` e `up -d` con il Compose GHCR. `latest` indica l'ultimo tag numerico pubblicato (ancora beta finché il progetto è pre-1.0); imposta `RINGBOT_IMAGE_TAG=0.3.5` in `.env` per selezionare questa versione precisa. I tag di versione sono consigliati per aggiornamenti controllati; per un deployment immutabile usa il digest dell'immagine. Entrambe le varianti Compose usano gli stessi dati sull'host e non devono girare insieme. Su Docker Desktop mantieni `data` su un filesystem locale fidato con ACL restrittive; su Linux nativo usa `RINGBOT_STATE_PERMISSIONS=posix` come indicato sopra.

Il download anonimo sarà disponibile dopo che il maintainer avrà reso pubblico il package GHCR. Prima di allora serve un account GitHub autorizzato e autenticato al registry. Un errore del registry o delle verifiche di sicurezza può ritardare la pubblicazione: controlla il workflow di release prima di usare l'immagine.

### Configurazione iniziale

La procedura guidata richiede il token BotFather, ID numerico admin, email e password Ring, eventuale codice 2FA, ID degli interfoni autorizzati, eventuale portone predefinito e lingua (`it`/`en`). Password e token vengono inseriti senza visualizzazione. Seleziona solo i dispositivi destinati alla condivisione. Avvia il bot e invia `/start` in chat privata. Prima di condividerlo verifica stato, apertura autorizzata con qualcuno presente al portone, rifiuto di un accesso non autorizzato, revoca e manutenzione.

## Utilizzo del bot

Dopo l’aggiornamento invia `/start` una volta nella chat privata per installare la tastiera persistente. **🚪 Apri** invia un comando testuale nuovo e apre immediatamente l’interfono unico o predefinito, senza conferma. Con più portoni e nessun predefinito mostra la selezione. **🏠 Menu** richiama il menu inline esistente, con le funzioni amministrative per l’admin. La tastiera rimane disponibile anche quando arrivano messaggi e notifiche (la visibilità effettiva dipende dal client Telegram).

Chi non ha accesso vede **🔑 Richiedi accesso** anziché **🚪 Apri**. Approvazione e revoca aggiornano la tastiera; un ospite monouso riceve la tastiera di richiesta accesso dopo aver consumato il tentativo. Un utente scaduto può ancora vedere la vecchia tastiera fino alla prossima interazione, ma ogni apertura viene autorizzata nuovamente prima dell’invio. Restano attivi i controlli su comandi obsoleti, rate limiting, duplicati, quota e manutenzione.

| Comando / pulsante | Comportamento |
|---|---|
| `/start`, `/menu`, 🏠 Menu | Installa/aggiorna la tastiera persistente e mostra il menu in base ai permessi |
| `/id` | ID Telegram numerico |
| `/open`, `apri`, `open`, `🚪`, `🔓`, 🚪 Apri, Apri portone | Apre immediatamente il predefinito, altrimenti seleziona il portone |
| Altri portoni | Seleziona e apre direttamente un altro dispositivo configurato |
| `/status`, Stato | Connessione, batteria se fornita, stato push in tempo reale, ultimo evento e preferenze personali (non ospiti) |
| `/request`, 🔑 Richiedi accesso | Invia richiesta all'amministratore |
| Notifiche ON/OFF | Abilita/disabilita le proprie notifiche (admin e permanenti) |
| Utenti / Richieste | Admin: dettaglio, approvazione, rifiuto, eliminazione |
| Registro | Admin: tentativi di apertura paginati, più recenti per primi |
| Manutenzione | Admin: abilita/disabilita il blocco aperture tramite bot |
| Portone predefinito | Admin: imposta il predefinito globale o chiedi ogni volta |

I comandi testuali di apertura più vecchi di 60 secondi sono rifiutati per ridurre il rischio di aperture ritardate dopo un'interruzione. I pulsanti delle notifiche del citofono scadono dopo due minuti; le vecchie callback di apertura delle versioni precedenti vengono rifiutate. Invia `/start` dopo un aggiornamento. Il menu principale rimane riutilizzabile: proteggi l'account Telegram da accessi non autorizzati.

Un solo interfono è sempre selezionato automaticamente. Con più interfoni, il predefinito è globale e viene salvato in SQLite. Il menu Altri portoni permette comunque la scelta. Non ci sono ACL per singolo portone.

L'eliminazione richiede conferma, revoca l'accesso e rimuove le richieste pendenti, mantenendo lo storico. Un utente rimosso può richiedere nuovamente l'accesso. L'admin è protetto dall'eliminazione. Le richieste scadono dopo 24 ore; lo stesso utente deve attendere almeno 60 secondi tra invii, anche dopo un rifiuto.

La modalità manutenzione blocca **tutte le nuove aperture tramite bot, amministratore incluso**, senza eliminare autorizzazioni né spegnere il bot. Stato, notifiche e amministrazione restano disponibili; le scadenze continuano a decorrere. Lo stato è persistente e registrato. Non blocca l'app Ring ufficiale e non annulla comandi già inviati.

Una risposta positiva di Ring indica che il comando è stato accettato, non che un sensore abbia confermato l'apertura fisica. In caso di esito incerto controlla il portone prima di riprovare. Gli eventi generati direttamente da Ring non identificano con certezza l'autore; non vengono duplicati nel registro aperture. Per le vecchie voci senza nome registrato può comparire il nome storico attualmente noto o soltanto l'ID.

## Permessi e sicurezza

| Funzione | Admin | Permanente | Ospite | Estraneo |
|---|---|---|---|---|
| Aprire portoni configurati | Sì | Sì | Sì, se valido | No |
| Stato interfono | Sì | Sì | Sì | No |
| Notifiche | Attivabili | Attivabili | No | No |
| Approvare, eliminare, registro, manutenzione, predefinito | Sì | No | No | No |
| Richiedere accesso | — | — | A scadenza | Sì |

Autorizzazione per ID numerico Telegram, non username, esclusivamente da chat private. Rate limiting predefinito: 10 secondi globale e 30 secondi per utente. Prenotazione dell'apertura e protezione dai duplicati persistenti e atomiche in SQLite. L'accesso monouso viene consumato prima dell'invio a Ring e non viene rimborsato in caso di esito incerto. Se l'acknowledgement di un pulsante fallisce per problemi di rete viene tentato una seconda volta; se fallisce ancora, l'apertura non viene inviata. Nessun reinvio automatico applicativo dell'apertura.

Il database è vincolato all'amministratore e agli ID dei dispositivi. Cambiare amministratore o portoni richiede una nuova directory dati e nuove approvazioni. Non riutilizzare i permessi di un altro portone. Al primo aggiornamento di un DB precedente, verifica gli ID configurati prima di avviare.

Usa un host attendibile, account protetti e permessi filesystem restrittivi. I token sono salvati in chiaro localmente: usa disco e backup cifrati se necessario. Il bot non revoca permessi concessi separatamente nell'app Ring ufficiale. Vedi [SECURITY.md](SECURITY.md).

## Configurazione e dati persistenti

`config.example.json` è un esempio, non una configurazione operativa. Il setup crea `data/config.json`. Arresta il bot prima di modificarlo.

| Chiave | Funzione / default |
|---|---|
| `admin_id` | ID numerico amministratore (obbligatorio) |
| `device_ids` | ID API Ring autorizzati (obbligatori) |
| `default_device_id` | `null` oppure ID autorizzato; prevale l'impostazione Telegram persistente |
| `language` | `it` o `en` |
| `push_notifications` | `true`: registra e mantiene la connessione Ring/FCM con riconnessione automatica |
| `global_cooldown_seconds` | `10` (1–3600) |
| `user_cooldown_seconds` | `30` (1–3600) |

`RINGBOT_DATA_DIR` cambia la directory dati, `RINGBOT_TOKEN` sostituisce il token Telegram salvato. Non passare credenziali come argomenti da riga di comando. I dati includono `config.json`, `telegram-token.json`, `ring-token.json`, eventuale `ring-push.json`, `permissions.sqlite3` (con WAL/SHM), `instance.lock`, `bot.log` e log ruotati. Sono informazioni private. Su Linux usa 0700 per la directory, su Windows ACL NTFS ristrette. Il lock impedisce due processi sulla stessa directory; non eseguire due copie con lo stesso token anche usando directory diverse.

Esegui il backup dell'intera directory dati a bot fermo. Ripristina l'intero backup coerente, non solo il DB o il token. Per ruotare credenziali, arresta il bot, revoca quelle compromesse nei rispettivi servizi e ripeti il setup con gli stessi ID di admin e dispositivi. Controlla poi le preferenze: il setup riscrive i valori base di configurazione.

## Aggiornamento e migrazione Docker

### Aggiornamento da v0.1.0–v0.3.1

Arresta bot o servizio ed esegui il backup completo dei dati. Sovrascrivi i sorgenti con la release preservando `data`, `.venv` e le personalizzazioni Compose/mount/servizi. Aggiorna dipendenze e riavvia:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\Run.ps1
```

```bash
.venv/bin/python -m pip install -r requirements.txt
bash run.sh
```

Per Docker con bind mount esistente, mantieni `./data` e avvia con `docker compose up -d --build`. Se usavi un volume nominato, a bot fermo copia prima tutti i dati dal volume alla cartella host `data` e verifica il backup; non cancellare il vecchio volume. Per systemd aggiorna i file in `/opt/ring-intercom-bot`, le dipendenze nel suo virtual environment e poi `sudo systemctl restart ring-intercom-bot`. Non ripetere il setup. Invia `/start` per aggiornare il menu. Le migrazioni SQLite sono automatiche; conserva un backup prima di aggiornare o tornare a una versione precedente.

### Migrare da nativo a Docker senza riautenticarsi

Ferma l'istanza nativa e fai backup di `data`. Se il servizio usa un percorso dati personalizzato, copia l'intera directory in `./data`. Il Compose predefinito monta già `./data`. Su Linux usa la modalità `posix` descritta sopra e assegna la proprietà all'UID 10001 del container (modifica il proprietario sul filesystem host):

```bash
sudo chown -R 10001:10001 ./data
sudo chmod 700 ./data
```

Su Windows Docker Desktop limita le ACL host e consenti a Docker l'accesso alla cartella; non occorrono i comandi POSIX di ownership. Da PowerShell o Bash:

```bash
docker compose up -d --build
docker compose logs -f
```

Non serve più `compose.bind.yml`, mantenuto solo per compatibilità. Non eseguire `setup`: token, permessi, registro e preferenze sono già nella directory montata. Copia i dati soltanto a bot fermo; non eseguire contemporaneamente nativo e Docker.

## Risoluzione dei problemi

| Sintomo | Azione |
|---|---|
| Errore rete polling Telegram | Controlla Internet/DNS/proxy/firewall verso `api.telegram.org:443`. PTB ritenta il polling; sono previsti cinque tentativi aggiuntivi di bootstrap. Per errori fatali usa i restart dei servizi/container. |
| Acknowledgement pulsante fallito | Il bot ritenta una volta; se fallisce ancora non invia l'apertura relativa. Riprova dopo il ripristino della connettività. |
| Bot non risponde, `Conflict` | Arresta eventuali altre istanze con lo stesso token; verifica webhook o altri poller. |
| Apertura incerta / timeout | Verifica fisicamente il portone prima di riprovare. Nessun reinvio automatico. |
| Push in RICONNESSIONE / notifiche assenti | Controlla `push_notifications`, preferenze personali, connettività in uscita verso Ring e FCM (anche TCP 5228–5230), e `docker compose logs -f`. I tentativi di registrazione ripartono automaticamente. Se il vecchio cache FCM è inutilizzabile, arresta il bot, rinomina solo `data/ring-push.json` e riavvia per registrarlo nuovamente. Non cancellare `ring-token.json`. Lo stato CONNESSO non garantisce la consegna di ogni evento. |
| Ring non disponibile | Verifica l'app ufficiale, le credenziali, Internet e la compatibilità. Alcuni impianti richiedono una suonata recente. |
| Vecchi pulsanti rifiutati | Invia `/start` e usa il nuovo menu. |
| Docker chiede il setup | Verifica progetto Compose e mount di `/data` con `docker compose config`. Non sovrascrivere o reinizializzare il vecchio stato. |
| Permission denied / directory dati | Controlla proprietà, UID 10001 del container e ACL host private. Su Docker Desktop Windows usa la modalità predefinita `host-acl` e verifica che Docker possa scrivere nella cartella locale. |
| `State directory must be private` | Su Windows usa v0.3.1 o successiva con il bind mount predefinito; su Linux imposta proprietà e modalità 0700. |

Log: `data/bot.log` (nativo), `docker compose logs -f` (Docker), `journalctl -u ring-intercom-bot -f` (systemd). I log distinguono polling e handler e non stampano direttamente il testo grezzo delle eccezioni. Verifica che non contengano informazioni sensibili prima di condividerli.

## Test e limitazioni

```bash
python -m unittest discover -s tests -v
python -m compileall -q ring_bot.py ring_client.py permissions.py
python -m pip install pip-audit
python -m pip_audit -r requirements.txt
```

81 test locali superati per v0.3.5, inclusi 12 nuovi test simulati della tastiera rapida. Le aperture Ring e le notifiche delle suonate sono state confermate dal maintainer sul dispositivo fisico con la v0.3.4. La nuova tastiera persistente è stata collaudata con update Telegram simulati; non sono stati verificati la visualizzazione sul client Telegram reale, l’installazione delle dipendenze in questo ambiente e la pipeline CI della nuova release. La nuova release richiede OAuthLib >=4.0.1 e non applica più le eccezioni storiche; consulta [SECURITY.md](SECURITY.md).

Dipendenze dirette vincolate: `ring-doorbell==0.11.0`, `oauthlib>=4.0.1,<5`, `python-telegram-bot==22.6`; dipendenze transitive e dati fuso orario non completamente bloccati a versione. La registrazione push viene ritentata in background con attesa progressiva; la libreria ripristina le connessioni interrotte. La consegna dipende da Ring/FCM. Non è previsto polling dello storico come fallback. API Ring non ufficiali e soggette a cambiamenti. Mancano ACL per singolo dispositivo e conferma fisica dell'apertura. Mantieni sempre un'altra modalità di ingresso.

## CI/CD e release

- `tests.yml`: Windows/Linux, Python 3.11/3.12; import delle dipendenze reali e test unitari.
- `security.yml`: `pip-audit` e Trivy su push in main, pull request, ogni settimana e manualmente. Trivy blocca vulnerabilità HIGH/CRITICAL dell'immagine per cui esiste una correzione; quelle senza fix e a gravità inferiore non bloccano la release. `pip-audit` verifica le dipendenze Python risolte. Entrambi gli scanner bloccano i risultati secondo la politica descritta; le eccezioni OAuthLib della v0.3.3 sono state rimosse. La build Docker applica gli aggiornamenti Debian disponibili.
- `docker-publish.yml`: al push di un tag numerico `vMAJOR.MINOR.PATCH` esegue entrambi i workflow, compila e prova AMD64 e ARM64, scansiona entrambe le immagini effettive e soltanto dopo le pubblica su GHCR. Crea i tag per architettura, versione, minor e `latest`, oltre alla GitHub Release con ZIP dei sorgenti tracciati da Git e checksum SHA-256. Pubblica i tag in ordine crescente, perché `latest` e il tag minor seguono l'ultima pubblicazione riuscita. Non serve un PAT separato: vengono usati i permessi circoscritti di `GITHUB_TOKEN`.
- Le PR ordinarie di aggiornamento di Dependabot sono disattivate (`open-pull-requests-limit: 0`); possono ancora essere aperte PR di sicurezza, se abilitate nel repository.

Maintainer: pubblica i sorgenti puliti su `main`, verifica i workflow, poi crea e pubblica il nuovo tag di versione. Non creare tag da un'installazione operativa contenente dati. Dopo la prima pubblicazione riuscita, apri Packages nel repository, seleziona l'immagine e imposta la visibilità pubblica nelle impostazioni del package. Se un controllo fallisce, verifica i log, correggi il problema e pubblica una nuova versione anziché disattivare i controlli. La CI non richiede token Ring o Telegram. Vedi [RELEASING.md](RELEASING.md).

## Licenza

GPL-3.0-only per il codice originale del progetto. [python-ring-doorbell](https://github.com/python-ring-doorbell/python-ring-doorbell) (LGPL-3.0-or-later) e [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) sono dipendenze esterne. Progetto non affiliato a Ring, Amazon o Telegram.
