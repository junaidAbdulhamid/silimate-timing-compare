# Timing Report Comparability Guard

An independent, offline portfolio prototype inspired by Silimate’s chip-design tooling. It checks whether timing summaries describe the same analysis before calculating changes in slack. The samples are hand-authored manifests for a fictional desktop clock counter. This is not a Silimate integration, a parser for vendor reports, a static timing analyzer, or a claim that Silimate lacks a feature.

## Run the demo

Requires Python 3.9+ and no packages.

```sh
python guard.py baseline.json candidate-matched.json
python guard.py baseline.json candidate-drift.json
python -m unittest -v
```

- **Comparable:** same design, timing corner, mode, constraint revision, and set of setup/hold path pairs. Reported nanoseconds convert exactly to picoseconds. The tick-to-counter setup path moves from **−80 ps to −30 ps** (a **+50 ps** delta), but remains negative. Exit 0 means the reports are comparable, not that timing passed.
- **Withheld:** the same path appears to move from **−80 ps to +80 ps** when reading the fixture numbers, but the candidate uses the fast instead of slow timing corner and a different constraint revision. The tool does not calculate or report a delta. Missing and added paths also withhold all deltas and are listed separately.
- **Invalid input:** malformed, oversized, duplicate, or unsupported inputs are rejected. Exit 0 = comparable, 2 = withheld; exit 64 = invalid input. JSON results go to stdout; invalid-input diagnostics go to stderr.

## Manifest contract and limitations

Specify a `design`, `corner`, `mode`, `constraints_id`, `unit` (`ps` or `ns`), and nonempty `paths` list. Each path has `start`, `end`, `check` (`setup` or `hold`), and `slack` (decimal string). One row per endpoint pair and check is required. A trusted exporter would need to supply meaningful configuration identifiers, including all relevant clocks, exceptions and timing tool settings, and map path identities across design revisions. The prototype trusts the manifest's metadata; real reports with multiple paths per endpoint pair are out of scope. It does not check path feasibility, timing closure, or physical validation.

## Product inspiration

Silimate’s [January 1, 2026 year-end review](https://www.silimate.com/blog/2025-year-end-review) describes power/performance/area prediction and a chip-design debugger. The prototype explores a narrow companion check for whether two exported results are safe to compare.
