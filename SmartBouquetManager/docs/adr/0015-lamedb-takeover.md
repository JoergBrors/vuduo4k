# ADR 0015: Taking over found services into lamedb

Status: accepted (2026-12-05). Tested with fakes only; never run on a receiver.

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

## Limits
- No PIDs or CA IDs are stored; the receiver reads them when the service is first tuned.
- No bouquet is changed. Renamed services are not updated.
- The Enigma2 calls are taken from openatv/enigma2 8.0 sources; behaviour on the receiver is unproven.
