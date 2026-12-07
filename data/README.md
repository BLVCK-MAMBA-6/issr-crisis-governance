# Alabama county adjacency

`alabama_counties.json` is a frozen, offline extract from:

https://www2.census.gov/geo/docs/reference/county_adjacency.txt

It contains all 67 Alabama county names/FIPS codes and their reciprocal in-state county edges. Self-neighbors and neighboring counties outside Alabama are excluded. Census adjacency can include boundaries across water; this is contiguity rather than a road-travel or distance measure. The JSON records its source URL and exact source-byte SHA-256. No county populations or observed mental-health measures are included.

The file was retrieved December 1, 2026. The source is the Census reference listing at this URL; no unsupported claim about a particular boundary vintage is made. Every runtime output fingerprints the frozen JSON so changes remain visible.

Optional maintainer rebuild (requires network access):

```text
python tools/build_geography.py
```

To rebuild from saved source bytes:

```text
python tools/build_geography.py --source /path/to/county_adjacency.txt
```

All simulations, tests and ordinary CLI runs use the existing snapshot offline.
