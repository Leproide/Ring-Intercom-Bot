# Security policy / Politica di sicurezza

This is beta software for controlling your own authorized Ring Intercom devices. It is not a certified access-control or emergency system. Keep another means of entry. Current supported development branch: latest release / main.

## Reporting / Segnalazioni

Please use GitHub's private vulnerability reporting feature if available, or ask the maintainer for a private reporting channel without publishing exploit details or credentials in an issue. Include version, impact and reproducible steps with synthetic IDs/tokens only. Never include a real Ring or Telegram token, a state directory or personal audit history.

Usa la funzione GitHub di segnalazione privata delle vulnerabilità se disponibile; altrimenti chiedi al maintainer un canale privato senza pubblicare dettagli sfruttabili o credenziali. Includi versione, impatto e passaggi riproducibili con ID e token fittizi. Non allegare dati reali, database o token.

## Threat model / Modello di minaccia

- Numeric Telegram identity and private chat are the trust boundary; compromised authorized accounts or a compromised host are out of scope for the bot's authorization layer.
- A single trusted administrator controls all configured devices. No per-device ACL exists. Official Ring permissions are separate.
- The application reserves permission and quota before dispatch, persists duplicate event IDs and does not automatically retry unlock calls; underlying libraries and remote systems are outside its direct control. A timeout is not evidence that the door stayed closed.
- Telegram acknowledgement is retried once only. No callback opening if acknowledgement fails. Old text opening requests and expired doorbell buttons are rejected. Already dispatched commands cannot be cancelled.
- Tokens and local state are not encrypted by the application. Protect host permissions, backups and accounts with 2FA. Treat logs as sensitive. Do not expose state through a web server or commit it to Git.
- Keep dependencies patched; a local application review is not an independent penetration test or a completed dependency vulnerability scan.

Il confine di fiducia è costituito dall'identità Telegram numerica, dalla chat privata e dall'host. Un account autorizzato compromesso o un host compromesso può consentire accessi. L'admin controlla tutti i dispositivi configurati. Proteggi file, backup, token e account; non pubblicarli. Nessun audit indipendente o certificazione è stato effettuato.

Docker v0.3.1 defaults to a host bind mount. The explicit `host-acl` policy allows startup on `/data` when Docker Desktop cannot enforce POSIX modes; this is not verification of the Windows host ACL. Keep the directory private on the host. On Linux Docker set `RINGBOT_STATE_PERMISSIONS=posix` to enforce mode 0700; native Linux remains strict. The application still requires write access and retains its instance lock and authorization checks.

Docker v0.3.1 usa un bind mount. La modalità esplicita `host-acl` permette l'avvio su `/data` se Docker Desktop non può applicare i permessi POSIX; non verifica le ACL Windows, che devono essere protette sull'host. Su Docker Linux imposta `RINGBOT_STATE_PERMISSIONS=posix` per imporre 0700; Linux nativo mantiene il controllo. Restano attivi il controllo di scrittura, il lock e le autorizzazioni.

CI/CD v0.3.4: automated Python advisory scans and Trivy image scans run in GitHub Actions; release publishing is gated on successful tests and scans (fixable HIGH/CRITICAL image findings). These checks are not a guarantee of security. Review scan output and protect release tags and maintainer accounts.

CI/CD v0.3.4: GitHub Actions verifica advisory Python e immagini Docker; i test e le scansioni devono riuscire prima della pubblicazione (vulnerabilità immagine HIGH/CRITICAL correggibili). Non sono una garanzia di sicurezza. Proteggi tag di release e account dei maintainer.

## Historical OAuthLib exception / Eccezione storica OAuthLib

**Removed in v0.3.4 / Rimossa nella v0.3.4.** Upstream `ring-doorbell==0.11.0` permits OAuthLib 4.x; the project now requires `oauthlib>=4.0.1,<5` and removes all the former audit exceptions. The following assessment is retained for historical context only. The new dependency resolution and scans must still pass CI. / La nuova dipendenza permette OAuthLib 4.x; i vecchi filtri sono rimossi. La valutazione seguente è conservata soltanto a fini storici. La risoluzione delle dipendenze e le scansioni devono ancora superare la CI.

**Applicability assessment: not affected in the current client-only architecture.**

Accepted for v0.3.3 on 2026-12-06. `ring-doorbell==0.9.14` requires OAuthLib 3.x, while the fixes for the advisories below require 4.x. The installed package contains affected server-side functionality, but Ring Intercom Bot does not use it.

| Advisory | Affected server-side functionality | Applicability to this project |
|---|---|---|
| [CVE-2026-118669](https://github.com/advisories/GHSA-7984-qgvg-3j9c) | Client identity checks during token grant authorization | Not affected: no authorization server or grant validation |
| [CVE-2026-49272](https://github.com/advisories/GHSA-3jp2-3mrg-2vxc) | Device authorization grant validation | Not affected: no device code validation or token issuance endpoint |
| [CVE-2026-49265 / PYSEC-2026-4114](https://github.com/advisories/GHSA-xpv3-w29h-x7cv) | PKCE verifier comparison in authorization code grants | Not affected: no server-side PKCE verification |

### Technical rationale (English)

Ring Intercom Bot is an OAuth client, not an OAuth authorization server. Its Ring integration uses `ring_doorbell.Auth`, which in the pinned upstream release uses `LegacyApplicationClient` to request tokens from Ring's remote authorization server. Token refresh also happens against Ring's remote service. The bot does not issue OAuth tokens, validate incoming OAuth grants, or expose the affected authorization endpoints.

Based on the documented advisory scope and the reviewed authentication path, the vulnerable server-side code is not reachable through the bot's intended execution paths. Package-level scanners correctly identify the installed affected version, but do not establish that the affected functionality is used by this application. The exception is based on that distinction, not simply on local deployment, the absence of inbound ports or the use of 2FA.

The v0.3.3 release gate excluded only `PYSEC-2026-4114`, `CVE-2026-118669` and `CVE-2026-49272` in pip-audit and the two HIGH CVEs (`CVE-2026-118669` and `CVE-2026-49272`) in Trivy (`.trivyignore`). All other scanner gates remain unchanged. The dependency itself is not patched by these exclusions. Review the assessment on dependency or authentication architecture changes and remove the exceptions when compatible patched upstream versions become available. To see the unfiltered Python findings, run `python -m pip_audit -r requirements.txt`. Debian fixes are applied via APT during the image build, not ignored.

### Motivazione tecnica (Italiano)

**Valutazione di applicabilità: il progetto non è interessato da queste specifiche vulnerabilità nell'attuale architettura esclusivamente client.**

Ring Intercom Bot opera come client OAuth, non come server di autorizzazione. L'integrazione Ring utilizza `ring_doorbell.Auth`, che nella release upstream vincolata impiega `LegacyApplicationClient` per richiedere i token al server remoto di Ring. Anche il rinnovo dei token avviene presso il servizio remoto. Il bot non emette token OAuth, non valida grant OAuth in ingresso e non espone gli endpoint di autorizzazione interessati.

Le tre vulnerabilità elencate nella tabella riguardano rispettivamente i controlli dell'identità del client durante l'autorizzazione dei grant, la validazione dei device code e il confronto del verificatore PKCE, tutti lato server. In base agli advisory e al flusso di autenticazione esaminato, il codice vulnerabile non risulta raggiungibile attraverso i percorsi applicativi previsti dal bot. Gli scanner identificano correttamente la versione interessata della dipendenza, ma non stabiliscono se le funzionalità vulnerabili siano utilizzate dal progetto. L'eccezione è motivata da questa distinzione, non semplicemente dall'installazione in locale, dall'assenza di porte in ingresso o dall'uso della 2FA.

L'eccezione, introdotta nella v0.3.3 il 06/12/2026, escludeva solo `PYSEC-2026-4114`, `CVE-2026-118669` e `CVE-2026-49272` in pip-audit e le due CVE HIGH (`CVE-2026-118669` e `CVE-2026-49272`) in Trivy (`.trivyignore`). Tutti gli altri controlli restano invariati. Le esclusioni non correggono la dipendenza stessa. La valutazione va riesaminata quando cambiano le dipendenze o l'architettura di autenticazione; le esclusioni verranno rimosse quando sarà disponibile una versione upstream compatibile e corretta. Per visualizzare i risultati Python senza filtri eseguire `python -m pip_audit -r requirements.txt`. Le vulnerabilità Debian vengono affrontate tramite aggiornamenti APT durante la build, non ignorate.

### References / Riferimenti

- [OAuthLib advisories: CVE-2026-118669](https://github.com/advisories/GHSA-7984-qgvg-3j9c), [CVE-2026-49272](https://github.com/advisories/GHSA-3jp2-3mrg-2vxc), [CVE-2026-49265](https://github.com/advisories/GHSA-xpv3-w29h-x7cv)
- [PyPA advisory PYSEC-2026-4114](https://osv.dev/vulnerability/PYSEC-2026-4114)
- [Ring upstream authentication implementation (0.9.14 source commit)](https://github.com/python-ring-doorbell/python-ring-doorbell/blob/28fd01c47130350614d555b3b4e360aa9a9e4c71/ring_doorbell/auth.py)
- [Project Ring client implementation](ring_client.py)

This assessment is limited to the listed advisories and the current architecture; it is not an independent security certification. / La valutazione è limitata agli advisory indicati e all'architettura attuale; non costituisce una certificazione indipendente di sicurezza.
