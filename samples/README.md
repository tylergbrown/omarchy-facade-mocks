# Samples

| File | What it shows |
|---|---|
| `probe-in-real-bar.png` | The probe plugin running in the real Omarchy 4.0.4 bar (`probe ✓`), recording the facades. |
| `diff-report.md` | `fmock diff --markdown`: mocks vs the real recording. MATCH, with every documented deviation and its reason. |
| `diff-summary.txt` | The same diff as console output. |
| `test-run.txt` | `fmock test tests examples -v`: 60 tests (34 self-tests, 26 plugin tests for Waybar Bridge, Later and Lend Mode), all passing. |
| `lint-example.txt` | `fmock lint` on a small widget with four 4.0.4 pitfalls. |
| `load-lend-mode.json` | `fmock load ../lend-mode --real lend --settings '{"minutes": 30}' --click left`: the real Lend Mode CLI in a sandbox with no PIN set; the click opens setup. |
| `findings.md` | What the recording taught us about Omarchy 4.0.4, plus the Waybar Bridge double-run. |

Paths in the outputs are shortened to `<plugins>` and `<sandbox>`.
