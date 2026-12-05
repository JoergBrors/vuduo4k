"""Add found services to Enigma2's database. Only adds; independent of Enigma2.

Rules: a service that already exists is never touched, an existing transponder is
never given different tuning values, and a namespace is used only if the receiver's
own entries prove it. Everything else is skipped with a reason.
"""

ASTRA_NAMESPACE = 192 << 16
TOLERANCE_KHZ = 5000
# lamedb "s" line: frequency:symbol_rate:polarisation:fec:position:inversion:flags[:system:modulation:rolloff:pilot]
DVBS_DEFAULTS = ["0", "1", "0", "2"]


def tuning(line):
    """All values of a satellite transponder, or None if they cannot be repeated exactly."""
    values = line.split(":")
    if len(values) == 7:
        values += DVBS_DEFAULTS
    if len(values) != 11 or "," in line or values[6] != "0":
        return None
    frequency, symbol_rate, polarization, fec, _, inversion, _, system, modulation, rolloff, pilot = map(int, values)
    return {"frequency": frequency, "symbol_rate": symbol_rate, "polarization": polarization, "fec": fec,
            "system": system, "modulation": modulation, "inversion": inversion, "rolloff": rolloff, "pilot": pilot}


def read_lamedb(text):
    """({(sid, tsid, onid)}, {(namespace, tsid, onid): tuning or None}) of a lamedb version 4."""
    lines = text.splitlines()
    if not lines or "/4/" not in lines[0]:
        raise ValueError("Unbekanntes lamedb-Format")
    services, transponders = set(), {}
    section, number, current = None, 0, None
    for line in lines[1:]:
        if line in ("transponders", "services"):
            section, number = line, 0
        elif line == "end":
            section = None
        elif section == "transponders":
            if line.startswith("\t"):
                kind, _, values = line.strip().partition(" ")
                if current and kind == "s":
                    transponders[current] = tuning(values)
            elif line != "/":
                current = tuple(int(part, 16) for part in line.split(":")[:3])
                transponders[current] = None
        elif section == "services":
            if number % 3 == 0:
                sid, _, tsid, onid = (int(part, 16) for part in line.split(":")[:4])
                services.add((sid, tsid, onid))
            number += 1
    if not services or not transponders:
        raise ValueError("lamedb enthält keine lesbaren Einträge")
    return services, transponders


def clean(text, forbidden=""):
    """Names go into a line based file: no control characters, bounded."""
    return "".join(" " if c in forbidden else c for c in str(text) if c.isprintable())[:100].strip()


def same(first, second):
    return first["polarization"] == second["polarization"] \
        and abs(first["frequency"] - second["frequency"]) <= TOLERANCE_KHZ


def plan(requested, text):
    """Split requested services into (to add with namespace, skipped with reason)."""
    services, transponders = read_lamedb(text)
    proven = {onid for (namespace, _, onid) in transponders if namespace == ASTRA_NAMESPACE}
    foreign = {onid for (namespace, _, onid) in transponders
               if namespace != ASTRA_NAMESPACE and namespace >> 16 == 192}
    add, skipped, seen = [], [], set()
    for item in requested:
        key = (item["sid"], item["tsid"], item["onid"])
        name = clean(item["name"])
        reason = None
        namespaces = [n for (n, tsid, onid) in transponders if (tsid, onid) == key[1:] and n >> 16 == 192]
        if key in services or key in seen:
            reason = "bereits vorhanden"
        elif not name or not all(0 < value <= 0xFFFF for value in key):
            reason = "Name oder Kennung unbrauchbar"
        elif namespaces:
            namespace = namespaces[0]
            existing = transponders[(namespace,) + key[1:]]
            if len(namespaces) > 1 or not existing or not same(existing, item["transponder"]):
                reason = "Transponderkennung gehört in der lamedb zu anderen Empfangswerten"
            else:  # Enigma2 replaces a transponder's values when a service is added: repeat them exactly
                item = dict(item, transponder=existing)
        elif item["onid"] in proven and item["onid"] not in foreign:
            namespace = ASTRA_NAMESPACE
        else:
            reason = "Namespace durch vorhandene Einträge nicht belegbar"
        if reason:
            skipped.append({"name": name, "reason": reason})
            continue
        seen.add(key)
        new_transponder = not namespaces
        transponders.setdefault((namespace,) + key[1:], item["transponder"])
        reference = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (item["service_type"], key[0], key[1], key[2], namespace)
        add.append(dict(item, name=name, provider=clean(item["provider"], ",:"), reference=reference,
                        new_transponder=new_transponder))
    return add, skipped
