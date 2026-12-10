# Weekly-report test fixtures

Fixtures for the `weekly-report-command` spec (OpenSpec `add-weekly-report-command`).

- `good/`: a complete report folder that passes every check. Its figure, `figures/lift.png`, is
  drawn by `good/scripts/lift.py` with the tests' stand-in text font, the bundled DejaVu Serif,
  not Calibri. Real report figures use Calibri; the stand-in lets the fixture be regenerated on
  any machine and match what CI draws (`tests/_weekly_report_fonts.py`).
- `merged_prs.json`: real `gh` output for the PR filter's regression table.

After regenerating `good/figures/lift.png`, update its `sha256` and the script's
`script_sha256` in `good/spec.json`, then regenerate any golden file that embeds them (the
command is in that test module's docstring).
