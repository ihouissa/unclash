# Settings

## In the app
| Setting | Where | Start value |
|---|---|---|
| Ignore overlaps under | Files, Checks | 10 mm |
| Clearance to keep | Files, Checks | 0 mm |
| Colours: like this device, light, dark | More | Like this device |

Overlaps to ignore can be 0 to 200 mm, and clearance 0 to 300 mm. An empty field is not 0: Unclash asks for a number. If you change a value but do not run the checks, the old value stays in use.

## Where projects are
| Computer | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\Unclash` |
| Mac | `~/Library/Application Support/Unclash` |
| Linux | `~/.local/share/unclash` |

To make a copy of your work, close Unclash and copy this folder.

## For technical users
Set these before you start Unclash.

| Name | What it does |
|---|---|
| `UNCLASH_DATA` | Another folder for the projects |
| `UNCLASH_WINDOW=browser` | Open in the normal browser, not in an app window |
| `UNCLASH_LLM_URL`, `UNCLASH_LLM_MODEL` | A language model on your own computer or private network, for the chat. Other addresses are refused. Off by default |

`python -m unclash.server --host <address> --port 4750` starts the service without a window. Read [SECURITY.md](../SECURITY.md) before you use an address that other computers can reach.
