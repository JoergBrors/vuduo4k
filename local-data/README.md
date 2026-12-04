# Local receiver data (not in git)
Everything here except this file is ignored. Put copies of originals here:

    local-data/enigma2/   lamedb, lamedb5, bouquets.tv, bouquets.radio, userbouquet.*
    local-data/tuxbox/    satellites.xml
    local-data/astra/     *.xlsx or listing.json

`make data-check` parses them and prints counts only. `make run` and the
emulator work on copies; the originals are never modified.
