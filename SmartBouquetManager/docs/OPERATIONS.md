# Operations
Installation: [INSTALL.md](INSTALL.md). Log: `/tmp/smartbouquetmanager.log` (reset at start). PID: `/var/run/smartbouquetmanager.pid`.

## Workflow
1. Upload XLSX, check the preview, import.
2. Review unmatched and ambiguous channels.
3. Build bouquets; save (drafts only).
4. "Übernahme": check the diff, apply.
5. Without OpenWebif, reload the service lists on the receiver. Do not edit bouquets on the receiver between apply and reload: Enigma2 may write its in-memory state over the new files.

## Recovery
- UI: restore a backup. If files changed afterwards, restore is refused.
- Interrupted apply: rolled back automatically at next start.
- Manual: `/etc/smartbouquetmanager/backups/<id>/` holds the previous files; `manifest.json` lists them (`create` entries must be deleted).
- The 20 newest backups are kept.

## Build
`make package` creates `dist/smartbouquetmanager.ipk` and `SHA256SUMS`, byte-identical for identical sources (set `SOURCE_DATE_EPOCH` to change timestamps). CI artifacts are not releases. Releasing needs explicit approval.

## Hardware acceptance (open)
Model `duo4k`, OpenATV 8.0.1: modules, install/upgrade/remove, boot autostart, memory and response time, real lamedb and XLSX, apply/reload/restore, recording guard, low storage, tuning of free and entitled channels.
