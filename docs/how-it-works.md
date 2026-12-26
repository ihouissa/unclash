# How Unclash works

```mermaid
flowchart LR
  A[IFC file of each trade] --> B[Read and repair the shapes]
  B --> C[Measure each overlap]
  C --> D[Sort, join and rank by rules]
  D --> E[Test proposals]
  E --> F{A person decides}
  F --> G[BCF, report, spreadsheet]
  H[Your own AI, if you want] -. looks and suggests .-> E
```

## From files to problems
1. **Read.** IfcOpenShell turns each IFC file into shapes. Repeated parts are stored once. Older files (IFC2x3) use general classes; Unclash takes the real one from the part type.
2. **Repair.** Many files hold shapes whose faces point both ways, or that have holes. Unclash turns the faces and closes holes. If it had to close a hole, the card says that the size is approximate.
3. **Measure.** For each pair of parts that can touch, Manifold computes the exact overlap of the two solids. The overlap is itself a solid, so its depth, size and volume are measured.
4. **Sort.** Rules decide what a clash is: through a beam, a slab opening, two services that cross, a pipe inside a wall. Normal cases are set aside, not deleted.
5. **Join.** Clashes on the same pipe run, or in the same place, become one problem with a lasting ID.
6. **Rank.** Severity 1 to 4, from published rules. `unclash/rules.py` holds each rule with its source.
7. **Propose.** An opening, a move, or a question to the engineer. Each move is tested against all trades.

## How it was checked
- **The engine.** On four pairs of trades in a hospital and on three other buildings, we compared it with a separate open source engine on the same shapes. On the three other buildings, both found the same 2,385 clashes, and Unclash found one more.
- **Old and new files.** The IFC2x3 and IFC4 versions of the hospital structure and plumbing gave the same 760 clashes. The older version gave one more.
- **Sizes.** 18,939 pipe and duct sizes were compared with the profiles in the source files. None was wrong. 607 have no clear size, so Unclash shows none.
- **Not checked.** No BIM coordinator has scored the ranking. In a published study, two experts disagreed on 89 of 415 clashes, so no list is a perfect answer.

## Published rules
| Rule | Source |
|---|---|
| Four severity levels; a beam against a main duct is Level 1 | Ashghal BIM Standards S0301, section 2.2 (Qatar) |
| Service size limits 50 mm and 100 mm; doors, windows, beams and columns are high priority | New Zealand BIM Handbook, Appendix B |
| Beam and column hits are errors; slab crossings are normally planned | Applied Sciences 9(24) 5324 |
| A service that only partly enters a slab cannot take a sleeve; openings over 250 mm may need extra steel | Yu et al., JCDE 13(4), 2026 |
| Size limits for holes in steel beams | SCI P355, Table 2.1 |
| Drains stay first, small services move first | Trade practice, not a standard |

## AI
Unclash has no AI inside and starts none. It is an MCP server: a person adds it to the AI app they already have.

- **An AI cannot decide.** The commands to approve, reject and undo do not exist for it. The service accepts them only from the open page.
- **Text is checked.** `unclash/guard.py` blocks a message in Unclash if it uses an ID or a number that the code did not return. It cannot check that the sentence is right, and it does not see what the AI says in its own window.
- **Text from IFC files is data.** Names in a file can hold instructions meant for an AI. They are marked as untrusted, and the worst they can lead to is a suggestion that a person sees.

## Privacy and safety
- The app listens on `127.0.0.1` only. It refuses requests for other host names and from other web pages.
- It uses the internet for one thing: the example model, when you ask for it.
- [Settings](settings.md) says where your projects are.
- Unclash has no password. [SECURITY.md](../SECURITY.md) says what that means.
- A program with full access to your computer can still act as you.
