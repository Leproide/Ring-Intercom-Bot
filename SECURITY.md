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

CI/CD v0.3.3: automated Python advisory scans and Trivy image scans run in GitHub Actions; release publishing is gated on successful tests and scans (fixable HIGH/CRITICAL image findings), subject to the temporary OAuthLib exception below. These checks are not a guarantee of security. Review scan output and protect release tags and maintainer accounts.

CI/CD v0.3.3: GitHub Actions verifica advisory Python e immagini Docker; i test e le scansioni devono riuscire prima della pubblicazione (vulnerabilità immagine HIGH/CRITICAL correggibili), salvo l’eccezione OAuthLib descritta sotto. Non sono una garanzia di sicurezza. Proteggi tag di release e account dei maintainer.

## Temporary OAuthLib exception / Eccezione temporanea OAuthLib

Accepted for v0.3.3 on 2026-12-06. The upstream `ring-doorbell==0.9.14` dependency requires OAuthLib 3.x, while the provided CI logs report fixes in 4.0.0/4.0.1. The release gate temporarily ignores only `PYSEC-2026-4114`, `CVE-2026-118669`, and `CVE-2026-49272` in pip-audit and the two CVE identifiers in Trivy (`.trivyignore`). These are known, unresolved dependency vulnerabilities, not verified false positives. A local deployment without incoming ports reduces some exposure but does not prove that the OAuth paths are unaffected: Ring and Telegram cloud connections remain in use. All other scanner gates remain unchanged. Review this exception for every release and remove it when a compatible patched upstream is available. To see the unfiltered Python findings, run `python -m pip_audit -r requirements.txt`. Debian fixes are applied via APT during the image build, not ignored.

Accettata per v0.3.3 il 06/12/2026. La dipendenza upstream `ring-doorbell==0.9.14` richiede OAuthLib 3.x, mentre i log CI forniti indicano correzioni in 4.0.0/4.0.1. La pipeline esclude temporaneamente solo `PYSEC-2026-4114`, `CVE-2026-118669` e `CVE-2026-49272` in pip-audit e i due identificativi CVE in Trivy (`.trivyignore`). Sono vulnerabilità note non risolte, non falsi positivi accertati. L’installazione locale senza porte in ingresso riduce parte dell’esposizione, ma non dimostra l’assenza di rischio: il bot continua a collegarsi ai cloud Ring e Telegram. Tutti gli altri controlli restano invariati. Riesaminare l’eccezione a ogni release e rimuoverla quando sarà disponibile una versione upstream compatibile e corretta. Per l’audit Python senza filtri eseguire `python -m pip_audit -r requirements.txt`. Le vulnerabilità Debian vengono affrontate aggiornando i pacchetti tramite APT, non ignorate.
