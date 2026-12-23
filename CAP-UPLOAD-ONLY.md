# Experimental one-way synchronization

Base: official desktop v35.0.6 (24f5fe9fa587905ce19f46b54b1f6a61615c384c).
Upstream request: https://github.com/nextcloud/desktop/issues/1090 and duplicate #6121.

**Development only. Not production-ready; do not connect to valuable files.**
This is the first conservative native CLI slice, not a release or an installer.
The default client behavior is unchanged. `nextcloudcmd --experimental-upload-only`
opts into a separate journal and is intended for disposable classic sync folders.
No server modification is required.

Intended behavior:
- Upload local new files and non-conflicting local modifications.
- Do not download, propagate deletion in either direction, or rename local files.
- A local rename uploads a new copy and retains the old remote name.
- Concurrent edits/type changes report conflicts rather than overwrite a changed remote.
- Matching metadata is reconciled in the journal only.
- Do not use VFS, E2EE or legacy chunking in this experimental mode.
- Direct and modern chunked uploads use new-file conditional requests.

Validation gates before any installation:
1. Compile native source and run the upstream full test suite including new fake-folder test.
2. Extend test coverage for remote rename, nested directory deletion, read-only folders,
   incompatible names, crash/retry, parallel writes, same-size writes and modern chunked uploads.
3. Confirm journal semantics, remote-only item suppression, remote ETag invalidation and
   first sync with existing matching directory trees; test non-conflicting modification and repeated scans.
4. Verify on a disposable Windows test client with real Nextcloud test account/folder.
5. Add per-folder desktop UI, persisted mode, explicit transition reconciliation.
6. Implement the now-confirmed separate send-only mirror mode, including guarded
   local deletion/rename propagation, deletion preview and recovery controls.
7. Only then package a separately versioned Windows release.

No test against a real NAS has been performed and no production settings have changed.


## Confirmed product scope (2026-12-23)

The user wants both upload-only variants, selectable independently on each classic
folder sync connection. Keep existing two-way connections as the default.

| Event | Two-way (existing default) | Upload mirror | Upload backup |
| --- | --- | --- | --- |
| New local file | Upload | Upload | Upload |
| Local edit | Upload | Upload | Upload |
| Local rename | Synchronize | Remote rename when safe | Upload new name; retain old |
| Local deletion | Synchronize | Delete previously synchronized remote item, conditional on unchanged identity and content | Retain remote |
| Server-only new item | Download | Do not download or implicitly delete | Do not download or implicitly delete |
| Server-side edit/rename/deletion | Existing sync rules | Never modify local source; surface divergence/conflict | Never modify local source; surface divergence/conflict |
| Both sides edited | Existing conflict handling | Preserve both, ask before overwriting changed remote | Preserve both, ask before overwriting changed remote |

Mirror means an explicitly observed local deletion, not treating every
server-only file on the first run as a deletion. For a shared or remote-changed
item, stop rather than guessing. For folder removal, prove that deleting the
folder cannot delete untracked or independently modified descendants. Prefer
conditional file deletes and delete verified empty folders only; no recursive
unconditional DELETE. Use server trash/version mechanisms, mass-delete warnings,
and conditional request tests (including a race between discovery and write).
A local rename with an unsuccessful destination transfer must not lose the old
remote path. Where safe, use a conditional server MOVE with destination overwrite
disabled, otherwise retain the old copy until a successful verified transfer.

Mode selection:
- Per folder, not per account. Other connections retain their own modes and watchers.
- Only change mode while the selected connection is paused and idle.
- Experimental single-way modes initially support classic/full file sync only;
  leave virtual/on-demand exchange folders in their existing two-way mode.
- Explicit transition preview: establish/validate a new journal baseline rather
  than misinterpreting historic backup-only items as mirror deletions. Avoid
  re-uploading matching files; no global or server-side scanning changes.
- Explicitly warn on returning to two-way, since server-originated changes can
  again affect local files. Do not silently change a live connection.
- Unknown settings and older client versions must fail closed, not silently
  revert the single-way folder to two-way.
- Keep the normal Nextcloud upload engine, chunking, auth, certificate validation,
  progress and error reporting. Test changes on disposable folders before any
  work PC deployment.

Phase 1 implementation is still CLI-only backup and not compile-tested at the
time this scope is recorded. Phase 2 adds mirror, persisted per-folder mode,
desktop menu and safe baseline transitions; integration and Windows validation
are mandatory before a release.


## Fork release and update source (confirmed)

- Use a clearly identified community fork, Nextcloud CAP Edition (unofficial).
  Keep upstream version plus `-cap.N`, e.g. `35.0.6-cap.1`; internal numeric
  update version `35.0.6.1` with matching build value and monotonic CAP counter.
- Release from the user's `capskov/desktop` GitHub repository only after
  successful compilation, regression tests, isolated Windows tests and packaged
  artifact verification. No upstream release or PR without separate approval.
- CAP builds must consult only
  https://github.com/capskov/desktop/releases/latest/download/cap-update.xml
  and link notices to https://github.com/capskov/desktop/releases .
  No official endpoint or fallback. `admin/cap/make_update_manifest.py`
  generates the XML asset for each verified stable release. Do not publish
  this manifest until the corresponding installers are ready and checked.
- Notification-only is the initial secure strategy: open the fork release page.
  Do not run an official cached update or automatically execute unsigned fork
  installers. Future auto-install would require a trusted signature/digest
  verification independent of the download redirect.
- Add repository description, README documentation and topic tags for
  one-way sync / upload-only / mirror / backup so users can discover the fork.
  Keep attribution and open-source license intact. Do not present it as official.
- Test update URL, older/equal/new version, unavailable/malformed feed, no
  fallback, cached installer refusal, manual/automatic checks, and UI notification.

## Guarded mirror file-removal experiment

A separate CLI switch and journal are being tested. Only a previously observed regular file with an unchanged ETag and file ID, actually missing from the local listing, may be removed, using If-Match and ordinary trash. Never use on production. Directory removal, rename ordering, mixed upload/delete sequencing, real-server precondition tests, and GUI mode transitions are still open. Mixed changes are temporarily rejected rather than risking an early deletion.

## GUI experiment (not deployment-ready)

Set CAP_EXPERIMENTAL_SYNC_MODES=1 only for a disposable development client. A new classic folder connection can select a per-folder mode. The persisted version 14, independent GUI journal and refusal to reuse pre-existing journals prevent an older client from interpreting the same state as bidirectional. One-way configurations disallow VFS and selective sync. Existing-folder mode transition and complete directory/move support are not yet implemented. Do not use production data.

Regular-file MOVE is now experimental for mirror only. It requires the previous matching journal identity, old local path absent, target regular file present and unchanged, If-Match and Overwrite:F. A failed MOVE must not roll back the local rename. Directory MOVE, ordered mixed uploads/deletes, transitions and real server validation remain open. The originating upstream Qt search mouse test failed once on Xvfb; its pointer position was moved further inside the window without changing assertions.

## Ordered mixed operations experiment

The disposable Nextcloud 35.0.4 DAV integration job verifies stale conditional PUT, DELETE and MOVE rejection and destination overwrite refusal (run 51305365396). Mixed mirror batches now defer regular-file deletions until non-deleting operations complete. Fresh discovery and conditional remote identity checks are required again; error/conflict batches fail closed. Directory deletion and mode transitions remain incomplete. This change requires the complete CI and additional real-client tests before deployment.


## Confirmed simplified semantics (2026-12-23 18:40)

Both one-way modes treat the local PC as source of truth. Upload/overwrite
same-name files through normal WebDAV, including after remote edits or removal.
Backup preserves absent-on-PC server entries; strict mirror removes them,
including entries not present in the prior journal. Standard server version
history and trash remain in use. No download or local mutation. A failed
or interrupted operation should be retried from a fresh listing, not
treated as a conflict requiring routine decisions. A missing, unreadable
or incomplete source must not be interpreted as an empty folder.
Initial enablement/mode switching must clearly warn prior to server deletion.
The experimental implementation currently addresses regular-file decisions;
directory deletion and type changes still need verification. Real Versions
and directory conditional preconditions are now part of disposable CI.

Real server CI run 51312764781 observed a same-timestamp overwrite returning the same ETag. Tests now separate writes by over two seconds to exercise distinct modification ticks. Conditional requests are useful for normal retries, not a proof of collision-free concurrent content identity.

## Directory operations experiment

Real Nextcloud 35.0.4 confirmed that a regular WebDAV overwrite preserves the previous server content through native Versions. Its matching collection ETag DELETE returned 412 as well as stale DELETE, so strict mirror uses ordinary server-trash collection DELETE when a complete local parent listing confirms absence and the parent is readable immediately before dispatch. This matches the user's explicitly authoritative-PC model. Backup never deletes remote-only directories. Local directory recreation after remote removal and rename are covered by new fake-server tests. Type conflicts, existing-mode transitions, first activation approval, Windows install/tests remain open.


## Per-folder mode change experiment

The ninth Linux regression and actual DAV job passed (run 51322039930).
The wizard now requires explicit confirmation of both one-way modes and
explains server-only deletion for strict mirror. The folder context menu
allows switching mode while paused, with a fresh mode-specific journal,
no local content modification and a new comparison on manual resume.
Virtual files, selective sync and shared local roots are not eligible.
The previous journal is retired, not interpreted by the new mode.
This transition is not yet verified on Windows. Same-name file/directory
type conflicts remain an open implementation and testing item.


The tenth Linux CI (51327858843) compiled, with 105/106 suites
passing and the real DAV job passing. The new paused transition test
exposed a dangling AccountState pointer after destroying its sole
owning Folder. The fix holds a shared AccountState reference across
replacement. A preliminary Windows build/test run is also being
requested using the upstream Craft workflow, restricted to a change
of that workflow on the CAP branch; no package or release is published.


## File/folder collision and mode transition verification

Linux CI 51333013905 passed all 106 suites, including paused per-folder
mode transition, and the actual server DAV job. Windows preflight
51333013997 is compiling. For same-path opposite types, upload backup
reports the collision and preserves the server entry (including its
subtree). Strict mirror uses the existing remote trash DELETE job with a
fresh local opposite-type check and standard next-reconciliation upload;
the PC is unchanged. This is a rare two-pass case, not a second transport
implementation. Fake-engine checks cover both swaps and backup retention.
The disposable real DAV job tests normal trash payloads and sibling
scope. Windows integration and release verification still pending.


## Windows identity and updater preflight

Linux/real DAV run 51338961746 passed (all 106 suites and old file/folder
payloads in the native trash). Windows run 51333013997 compiled and passed
103 of 104 suites, including sync and folder tests, but UpdaterTest failed
without visible assertion text. The next Windows run explicitly captures
the Qt test text report. Added a CAP passive notification test that checks
a newer manifest with a hostile redirect cannot redirect the user away
from the fork or initiate an installer. Initial Windows brand and numeric
version are now set to Nextcloud CAP Edition / 35.0.6-cap.1 (35.0.6.1).
Distinct application/config/executable, URI and Windows shell/installer
IDs are preliminary, not proof of coexistence until the packaged
installer is independently exercised. The upstream icon and license
remain. No installer published.
