# Publishing / Pubblicazione

Use a fresh extraction of the source ZIP, never the running installation. / Usa una copia pulita dello ZIP, mai la directory del bot operativo.

PowerShell, inside `Ring-Intercom-Bot`:

```powershell
gh auth status
git init -b main
git add .
git diff --cached --stat
git status --short
git commit -m "Initial public release v0.3.2"
gh repo create Leproide/Ring-Intercom-Bot --public --source=. --remote=origin --push --description "Self-hosted Telegram bot for Ring Intercom: access permissions, temporary guests, audit logs and notifications. Windows, Linux and Docker."
gh repo edit Leproide/Ring-Intercom-Bot --add-topic "ring,ring-intercom,telegram,telegram-bot,python,self-hosted,home-automation,smart-home,access-control,intercom,door-lock,docker,docker-compose,windows,linux,sqlite,iot,security,raspberry-pi"
gh api --method PUT repos/Leproide/Ring-Intercom-Bot/private-vulnerability-reporting
```

Check the Tests and Security workflows in Actions (`gh run list --limit 10`). Only when they pass, push the tag:

```powershell
git tag -a v0.3.2 -m "Ring Intercom Bot v0.3.2"
git push origin v0.3.2
gh run list --workflow docker-publish.yml --limit 5
```

The tag workflow tests, scans, publishes both container architectures and creates the GitHub Release with the ZIP and SHA-256 file. Do not create the release manually. GHCR packages may initially be private: in GitHub Packages > ring-intercom-bot > Package settings, make the package public so unauthenticated pulls work. No custom registry token or Ring/Telegram credentials are needed. Do not commit any state or backups. Release numeric versions in increasing order; each successful publication updates the minor and `latest` aliases. Review security gates rather than bypassing them. Future releases: update changelog, commit and push main, check Actions, then push a new version tag.

Il workflow del tag esegue test e scansioni, pubblica entrambe le architetture e crea la release con ZIP e checksum. Non creare la release manualmente. Il package GHCR può essere inizialmente privato: in Packages > ring-intercom-bot > Package settings rendilo pubblico per permettere il pull anonimo. Non occorrono token personalizzati del registry o credenziali Ring/Telegram. Non committare dati o backup. Pubblica versioni in ordine crescente; ogni pubblicazione riuscita aggiorna i tag minor e `latest`. Verifica i controlli falliti anziché aggirarli. Per le release successive aggiorna il changelog, committa e pusha main, controlla Actions e poi pubblica il nuovo tag.
