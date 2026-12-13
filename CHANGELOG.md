# Changelog

## v0.3.5 — 2026-12-13

- Add persistent Telegram reply keyboard for one-tap opening and access to the existing menu, in Italian and English.
- Show a request-access button instead of opening for unauthorized users; refresh on approval, revocation and one-attempt exhaustion.
- Route keyboard openings through existing fresh-message, authorization, maintenance, quota, replay and cooldown checks.
- Add 12 simulated keyboard tests (81 total); no changes to Ring integration, dependencies, Docker bind mount or database schema.
- Update both READMEs and release instructions.

## v0.3.4 — 2026-12-11

- Update Ring dependency to 0.11.0, with upstream fixes to push decoding and listener recovery.
- Install event callback before startup; retry failed initial FCM registration with bounded backoff without blocking Telegram.
- Report live push status, personal notification preferences and latest event; log delivery diagnostics without raw credentials or payloads.
- Deduplicate notifications and reject stale/invalid events; keep opening authorization and notification button expiry checks.
- Require OAuthLib 4.0.1 or newer in the 4.x series; remove historical pip-audit and Trivy exclusions.
- Add 12 simulated push tests. Live Ring/FCM and CI validation pending. Existing state and bind mount unchanged.

## v0.3.3 — 2026-12-06

- Apply available Debian package upgrades during Docker builds; request fresh, uncached builds in CI.
- Temporarily accept the known OAuthLib upstream advisories PYSEC-2026-4114, CVE-2026-118669 and CVE-2026-49272 in the release gates; see SECURITY.md. Other findings still block under the existing policy.
- Disable ordinary Dependabot update PRs; security updates may still be proposed.
- No application, data schema or bind-mount changes.

## v0.3.2 — 2026-12-06

- Add tag-driven multiarch GHCR publishing (AMD64/ARM64), smoke tests, security gates and automatic GitHub source ZIP releases with SHA-256 checksums.
- Add prebuilt-image Compose file using the existing `./data:/data` bind mount, scheduled dependency/image scans and Dependabot.
- Update English and Italian installation, CI/CD and release documentation. No application or database schema changes from v0.3.1.

## v0.3.1 — 2026-12-06

- Use `./data:/data` as the default Docker bind mount; remove the image volume declaration and named volume configuration.
- Fix startup on Docker Desktop when Windows-backed mounts reject `chmod` or report synthetic POSIX permissions. Explicit host-ACL policy is scoped to the mounted `/data`; native Linux remains strict. Add a real write-access probe.
- Keep existing data, SQLite schema, authorization and network retry logic unchanged. Update both READMEs and security policy.

## v0.3.0 — 2026-12-06

- Telegram: explicit API and polling timeouts; five bootstrap retries; differentiated polling, callback, conflict and rate-limit diagnostics; one retry of callback acknowledgement, fail closed if unavailable. No application-level replay of Ring openings.
- Reject stale text opening commands, expired notification buttons and legacy opening callbacks.
- Bind the device scope to SQLite and require fresh permissions for changed scope. Stage Ring credentials during setup before replacing existing credentials; do not silently reuse approvals for new doors.
- Rate-limit access requests after submission or denial; recheck notification recipients and protect audit access.
- Harden Docker build context and runtime; document native-to-Docker bind mount migration.
- Complete English/Italian READMEs and security policy; add CI and regression tests.
- Existing configuration and SQLite permissions retained on normal upgrade; back up before first migration.

## v0.2.0

- Immediate opening, automatic selection for one intercom, configurable shared default.
- Paginated user management and removal; historical actor names retained in audit.
- Italian timestamps with daylight-saving handling; opening event deduplication.

## v0.1.0

- Initial Telegram/Ring integration, 2FA, SQLite permissions, temporary and one-attempt access, notifications, maintenance, Windows/Linux/Docker deployment.
