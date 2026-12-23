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
6. Decide whether a separate send-only mirror mode should propagate local deletions,
   with deletion preview and recovery controls; do not silently conflate modes.
7. Only then package a separately versioned Windows release.

No test against a real NAS has been performed and no production settings have changed.
