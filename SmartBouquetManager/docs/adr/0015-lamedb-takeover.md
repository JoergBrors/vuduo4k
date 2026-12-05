# ADR 0015: Taking over found services into lamedb

Status: accepted (2026-12-05).

## Observed on a Duo 4K, OpenATV 8.0.1 (owner, 2026-12-05, version 0.2.4)
Takeover added 14 services (636 to 650); compared with the copy taken before writing, none was missing. The database
stayed readable and the result was still correct after a GUI restart. Not observed: tuning an added service, restoring
the snapshot, waiting during a recording.

## Decision
- The user selects services in the web interface. A full snapshot is taken first.
- The application writes `scan/import.json`; only the scan plugin changes the database, inside Enigma2
  (`eDVBDB.addChannelToDB`, `saveServicelist`), because Enigma2 would overwrite an externally edited lamedb.
- Only add. A service whose SID/TSID/ONID exists is skipped. `addChannelToDB` replaces the values of an existing
  transponder, so exactly the lamedb values are passed back; if they cannot be repeated (flags, MIS, T2MI) the
  service is skipped.
- Namespace: that of the existing transponder with the same TSID/ONID. For a new transponder `0x00C00000`, only if the
  lamedb already uses it for this ONID and uses no other 19.2E namespace for it. Otherwise the service is skipped.
- New transponder values come from the receiver's `satellites.xml`.
- Requests wait during recordings, streams and close timers, and are executed at most once.
- Restoring a snapshot asks the plugin to `reloadServicelist`.

## Automation and compression (0.2.6)
- Opt-in setting `scan_auto_take` (off by default): after a finished scan the application requests all new services,
  at most 500 per request, each once per scan job, only while no recording runs. A snapshot precedes every request.
  Restoring a snapshot switches the setting off.
- Snapshots, bouquet backups and the plugin's copy are gzip compressed; older plain backups stay restorable.

## Limits
- No PIDs or CA IDs are stored; the receiver reads them when the service is first tuned.
- No bouquet is changed. Renamed services are not updated.
- The Enigma2 calls are taken from openatv/enigma2 8.0 sources; only the behaviour listed above is observed on a receiver.
