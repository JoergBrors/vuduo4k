# ADR 0011: background service scan as a separate, experimental plugin

Status: accepted, 2026-12-04. Not verified on hardware.

## Findings (openatv/enigma2 branch 8.0, commit 0b30ac51)
- `eComponentScan` finishes with `insertInto(db)` and `flush()`: it writes the production lamedb and offers no separate result. `eDVBScan` is not exposed to Python.
- `eDVBResourceManager.allocateRawChannel`, `reserveDemux`, `requestTsidOnid`, `frontend.tune` and `getFrontendStatus` are available to Python.
- The OpenATV 8.0.1 duo4k image ships AutoBouquetsMaker with `dvbreader.so`, which reads DVB sections. Its own scan loop blocks the GUI and may stop live TV.

## Decision
- Own plugin `SmartBouquetScan` in a second package. It tunes only through the resource manager and reads the SDT of one transponder at a time, one non-blocking step per timer tick. `dvbreader` is a dependency; no GPL code is copied.
- `eComponentScan` is not used. lamedb, tuner and Unicable settings are never written.
- Only tuners with their own configuration for 19.2E are used; never the live tuner, never linked (loopthrough, satposdepends, equal) slots, so FBC virtual tuners without own setup are left out.
- Nothing is held during recordings, stream clients, picture-in-picture or 15 minutes before a timer; a second tuner must be allocatable. Recording events and service start/end release the tuner at once.
- The application and the plugin exchange `control.json` and `status.json` in `<data>/scan`. No network port in the plugin.
- Tuning parameters come from the receiver's `satellites.xml` only. The ASTRA catalogue decides which transponders are worth scanning.

## Update 2026-12-05
On the owner's receiver only two tuners are configured (Unicable), so the spare-tuner rule would block any scan while watching TV. The user may now allow the last free tuner (`scan_last_tuner`, default off); the risk below applies then. A failing plugin reports its error in `status.json`.

## Hardware observation (owner's Duo 4K, 2026-12-05)
v0.2.1 plus the field fix of 0.2.2: plugin loads, tuners listed, one transponder (11494 H) read in standby, four services, one renamed service detected; live picture present after waking afterwards. Not observed: waking during a scan, recording, streaming, timers.

One cable, tuner B "connected through" tuner A: Enigma2 refuses to allocate a linked tuner by index while the other is in use (`allocateFrontendByIndex`), so this plugin cannot scan during live TV there. Therefore: in standby no spare tuner is required; leaving standby releases before the live service starts (hook on the Standby screen); the status names the reason.

## Not covered
NIT, PAT, PMT and EIT are not evaluated, so transponders missing from satellites.xml are not discovered. Found services are listed, not written to lamedb: no namespace or service reference is derived.

## Open risks (hardware acceptance required)
- A zap, timer or stream that needs the held tuner or its Unicable user band may fail before the plugin reacts.
- The spare-tuner probe only shows that a tuner object can be allocated, not that every transponder is reachable on it.
- Whether a raw-channel allocation interacts correctly with FBC and Unicable on the Duo 4K is unknown.
- Frontend parameter names and `dvbreader` behaviour are taken from source code, not observed.
- After an Enigma2 restart a job still marked `run` starts again from the beginning.
- The plugin assumes the default data directory `/etc/smartbouquetmanager`.
