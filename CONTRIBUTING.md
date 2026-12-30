# Contributing

You can help without code: tell us how you work, report a fault, improve a guide or translate. [Start a discussion](https://github.com/ihouissa/unclash/discussions) or [open an issue](https://github.com/ihouissa/unclash/issues/new/choose). The [README](README.md#build-it-with-us) lists good places to start, and we follow a short [code of conduct](CODE_OF_CONDUCT.md).

The rest of this page is for people who want to change the code.

Thank you for your help. Bug reports with an IFC file that you may share are the most useful thing. Never attach files that belong to a client.

**To propose a change:** open an issue first if it is large. Then make a branch, keep the change small, run the tests, and open a pull request that says what changes for the user.

## Start from the source
Follow **Start it** in the [README](README.md). Then add the tools for the tests:

```bash
.venv/bin/pip install -r requirements-dev.txt        # Windows: .venv\Scripts\pip
```
`python -m unclash.server --port 4750` starts the service without a window. `./run.sh` puts it on your Tailscale network, to use it from a phone.

## Tests
```bash
.venv/bin/python -m pytest -q tests
npm --prefix web run types
```
`tests/test_page.py` opens the built page in Chrome or Edge. Run `npm --prefix web run build` first, or it is skipped.

A change to clash results needs a test with a known answer. See `tests/conftest.py` for the small building.

## Where things are
| File | Job |
|---|---|
| `intake.py` | Looks into a file and guesses its trade. |
| `convert.py` | IFC to a cache, one time for each file version. |
| `clash.py` | Repairs shapes and measures overlaps. |
| `runs.py`, `sort.py` | Follows pipe runs, names each clash, joins clashes into problems. |
| `rules.py` | Severity, with the source of each rule. |
| `propose.py` | Openings and moves, tested against all trades. |
| `project.py`, `workspace.py` | Files, rounds, lasting IDs, decision log. |
| `commands.py`, `guard.py` | One command set for the page, the chat and MCP. What an AI may do and say. |
| `server.py`, `desktop.py` | The local service and the app window. |
| `mcp_tools.py`, `addon.py`, `bridge.mjs` | MCP, and the Claude Desktop add-on. |
| `web/` | The page. Read `DESIGN.md` first. `web/src/family` is a copy of a shared UI pack: do not edit it here. |
| `packaging/build.py` | Makes all downloads on one Linux computer. Its first lines name the tools that it needs. |

## Rules we keep
- Code measures; AI never makes up a value. An AI can never approve.
- No paid service, no account, no tracking.
- Say what is not known. Do not hide a pair that could not be checked.
- By contributing you agree that your work is under Apache-2.0.
