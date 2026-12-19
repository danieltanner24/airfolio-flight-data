# Daily airline flight observations

Public open data only. No user records are used. This database is available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Credit [adsb.lol contributors](https://www.adsb.lol/docs/open-data/historical) and [MrAirspace](https://github.com/MrAirspace/aircraft-flight-schedules). Airport coordinates come from [OurAirports](https://ourairports.com/data/) under their public domain dedication.

The index at days/days.json maps UTC departure dates to SHA-256 checksums of days/YYYY-MM-DD.zip. Each ZIP contains flights.csv without a header. Columns are radio callsign, first observation (Unix seconds), estimated origin and destination ICAO codes, estimated registration and ICAO aircraft type.

The processor reads readsb replay files from the daily adsb.lol GitHub releases, groups positions by aircraft address and callsign, and joins interrupted segments across UTC midnight. It selects the nearest airfield within 6 km at each end. The address mapping in registry.csv uses unique registration and type combinations from MrAirspace 2026 Q3 airline observations. Missing coverage, nearby airports, aircraft changes, reused addresses and callsign changes can produce missing or incorrect matches. This is an observational dataset, not an official schedule. The latest day is provisional and is rebuilt when the next day arrives. No operational use.

The daily workflow checks twice daily for new data. To run locally on Linux, install Python 3.12 and isal, compile with `cc -O3 -shared -fPIC replay.c -o replay.so` and run `python3 update.py`. Existing archives are preserved when sources are unavailable. The source database and resulting daily ZIPs are subject to the ODbL share-alike terms.

## Recorded tracks

The paths.json index maps UTC dates to 16 SHA-256 digests in shard order. Each release at tracks-YYYY-MM-DD contains YYYY-MM-DD-N.zip where N is the numeric part of the callsign modulo 16. The tracks.csv file has the six daily columns and a seventh field of space-separated UnixTime:latitude:longitude samples, coordinates in ten-thousandths of a degree. We retain roughly one observed point per minute and the segment endpoint. Reception gaps are common. Callsigns must have three letters followed by digits. Registration estimates use the registry snapshot above, which can be less accurate for older flights.

The scheduled job adds recent days, revisits provisional tracks and backfills up to six additional missing dates per run toward January 2024. Failed older days are deferred for a week. Only public observation data is processed. No individual requests are needed for backfill. Release assets are under the same ODbL terms as the index. Publishing from a local run additionally requires the GitHub CLI with repository write access and python3 publish.py.
