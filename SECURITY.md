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

CI/CD v0.3.2: automated Python advisory scans and Trivy image scans run in GitHub Actions; release publishing is gated on successful tests and scans (fixable HIGH/CRITICAL image findings). These checks are not a guarantee of security. Review scan output and protect release tags and maintainer accounts.

CI/CD v0.3.2: GitHub Actions verifica advisory Python e immagini Docker; i test e le scansioni devono riuscire prima della pubblicazione (vulnerabilità immagine HIGH/CRITICAL correggibili). Non sono una garanzia di sicurezza. Proteggi tag di release e account dei maintainer.
