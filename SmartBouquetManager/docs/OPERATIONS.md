# Operations
Experimental scan plugin: `opkg install smartbouquetmanager-scan.ipk` (needs AutoBouquetsMaker), then restart the GUI at a time without recordings. Remove with `opkg remove smartbouquetmanager-scan` and restart the GUI. Not tested on a receiver.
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
`packaging/build.py` is the only builder. `make package-validate` creates and checks `dist/smartbouquetmanager.ipk` and `SHA256SUMS`, byte-identical for identical sources (`SOURCE_DATE_EPOCH` sets timestamps). CI artifacts are not releases, and an artifact can exist although the platform test failed: check the `OpenATV` workflow before using it.

## Hardware-in-the-loop
`python3 tools/hil.py probe root@RECEIVER` reads model, version, missing dependencies, disk, recording state. `install ... --approve-install` additionally asks for the host name, refuses during recordings or unknown state, and verifies the checksum on the receiver. Use only with approval and a backup.

## Release
Workflow `Release` (manual, `main` only): requires CI and OpenATV workflows and the confirmation that hardware acceptance was done; creates a draft. Configure required reviewers for the `release` environment in the repository settings.

## Hardware acceptance (open)
Model `duo4k`, OpenATV 8.0.1: modules, install/upgrade/remove, boot autostart, memory and response time, real lamedb and XLSX, apply/reload/restore, recording guard, low storage, tuning of free and entitled channels.

## Local test instance
`make run` (native) and `make emulator-start` (OpenATV rootfs) work on copies under `.devrun/` and never contact a receiver. `make clean` removes build output and these copies. See [DEVELOPMENT.md](DEVELOPMENT.md).

## ASTRA list
Off until enabled in the web UI. The running service checks every 15 minutes whether the interval is due; after failures it retries after 1, 2, 4 … hours, at most once per interval. State, error and next attempt are shown in the UI; originals are in `astra-archive/` in the data directory.

## Full backup and restore
Tab "Übernahme": "Jetzt sichern" copies `lamedb`, `lamedb5` and all bouquet files to `snapshots/` in the data directory (gzip compressed, last 20). Restore needs approval and the recording check, saves the current state first and rolls back on a write error. It removes only `userbouquet.sbm_*` files unknown to the backup. With the active scan plugin the service list is reloaded too; without it reload the **service list** on the receiver, or Enigma2 may overwrite `lamedb` when it exits. Not tested on a receiver. Backups live on the same device; copy them elsewhere for disaster recovery.
