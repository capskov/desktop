# Nextcloud CAP Edition — per-folder upload-only synchronization

Community fork of Nextcloud Desktop v35.0.6 (24f5fe9fa587905ce19f46b54b1f6a61615c384c).
Upstream feature requests: https://github.com/nextcloud/desktop/issues/1090 and #6121.
This branch is under validation. Do not install an unvalidated CI artifact on production data.

## Synchronization modes

Select independently for each classic/full-file folder connection.

| Event | Bidirectional (default) | Upload backup | Upload mirror |
| --- | --- | --- | --- |
| New or edited local files | Original behavior | Upload | Upload |
| Server edit at same path | Original behavior | Overwrite with PC version | Overwrite with PC version |
| Remote deletion of local item | Original behavior | Restore local version | Restore local version |
| Server-only item | Original behavior | Keep | Delete within selected folder |
| Local rename or delete | Original behavior | Upload new name, retain old remote | Mirror local change |
| Change local data from server | Original behavior | Never | Never |

One-way modes treat the local PC as authoritative. They reuse the normal Nextcloud DAV upload, authentication, retry and version mechanisms. Independent server edits overwritten through normal DAV use native server Versions; mirror deletes use native Trash. Server retention is governed by the server policy, not the client. An unreadable/incomplete/unavailable local source must not be treated as an empty mirror. A same-path file/directory type collision preserves remote data and reports an error in backup; mirror replaces the remote type via ordinary trash and fresh reconciliation.

On first enable, read and accept the warning. Mirror deletes server-only files and directories even on its first scan, within the selected scope only. Do not point mirror at an archive or an account root unless the full local tree is deliberately authoritative. Change modes on an idle paused connection; the mode-specific journal is independent. Returning to two-way allows incoming server changes again. One-way modes do not support VFS or selective sync; other connections can use the original two-way mode.

The branded Windows build exposes the modes by default. CAP_EXPERIMENTAL_SYNC_MODES=0 disables them for troubleshooting; other builds may opt in with =1. For isolated CLI tests use nextcloudcapcmd --experimental-upload-only or --experimental-upload-mirror. No server modification is required.

## Verified development milestones

- Linux 106/106 and Windows 104/104 regression suites passed repeatedly; real disposable Nextcloud 35.0.4 DAV tests verify conditional operations, versions and trash.
- Windows NSIS candidate (CI run 51401485952) installed, ran, uninstalled and coexisted with signed official 35.0.6 (run 51419757835).
- The same installed Windows CLI passed actual localhost WSL1 Nextcloud 35.0.4 integration in run 51425580011: both modes, initial remote-only file/directory handling, independent server edit overwrite, native version retrieval, local rename, missing source, sibling unaffected.
- The current source enables the modes by default for branded Windows and adds wizard tests. New build, full MSI shell integration, final packaged-client regression, GUI and release verification are still pending. Prior artifacts remain test-only.

## Release and updates

Nextcloud CAP Edition is an unofficial community fork, not a Nextcloud GmbH release. Retain GPL licensing, credit upstream, and keep original bidirectional behavior. The CAP-branded release uses its own executable, config, URI and installation identity, version scheme 35.0.6-cap.N. Only the fork's GitHub release feed is used:
https://github.com/capskov/desktop/releases/latest/download/cap-update.xml .
Initial updates are notification-only; no official fallback or unattended unsigned installer execution. A verified release will include matching source, package checksums, and manifest from admin/cap/make_update_manifest.py. No release until final checks pass.
