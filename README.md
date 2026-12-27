<p align="center"><img src="docs/brand/unclash.svg" width="112" height="112" alt="Unclash icon: two crossing pipes on a pink tile"></p>

<h1 align="center">Unclash</h1>

<p align="center"><b>Find the clashes in a building before the builders do.</b></p>

<p align="center">Put in one 3D file for each trade. Unclash finds where a pipe goes through a beam, sorts the problems by how serious they are, and proposes a way out. You decide.</p>

<p align="center">
  <img alt="status: in development" src="https://img.shields.io/badge/status-in%20development-d6246e?style=flat-square">
  <img alt="works with: IFC · BCF" src="https://img.shields.io/badge/works%20with-IFC%20%C2%B7%20BCF-d6246e?style=flat-square">
  <img alt="account: not needed" src="https://img.shields.io/badge/account-not%20needed-d6246e?style=flat-square">
  <img alt="AI: optional" src="https://img.shields.io/badge/AI-optional-d6246e?style=flat-square">
  <img alt="licence: Apache-2.0" src="https://img.shields.io/badge/licence-Apache--2.0-d6246e?style=flat-square">
</p>

<p align="center"><a href="https://github.com/ihouissa/all-hands-build"><img src="docs/brand/allhandsbuild.svg" width="18" height="18" align="center" alt=""></a> Part of <a href="https://github.com/ihouissa/all-hands-build"><b>All Hands Build</b></a>: open-source construction software, built together.</p>

<p align="center"><a href="#a-tour">A tour</a> · <a href="#start-it">Start it</a> · <a href="#build-it-with-us">Build it with us</a> · <a href="#what-it-cannot-do-yet">Limits</a> · <a href="#how-it-works">How it works</a></p>

<p align="center"><img src="docs/pictures/decide.png" alt="A drain and two water pipes go through a steel beam. The list of problems is on the left, the proposal on the right"></p>

<p align="center"><sub><b>A drain goes through a steel beam.</b> Unclash shows the problem, and a move that it tested against all trades.</sub></p>

> [!NOTE]
> **Unclash is for everybody who has stood on site and looked at a pipe that does not fit.** Coordinators, engineers, plumbers, electricians, students. You do not need to write code to help. [Come and say hello](https://github.com/ihouissa/unclash/discussions).

## What it does
- Reads one IFC file for each trade: structure, architecture, mechanical, plumbing, sprinklers, electrical, fire alarm.
- Finds where parts take the same space, and joins these clashes into problems. The most serious come first, with the rule and its source.
- Tests a proposal for each problem, for example "move the duct 140 mm down", against all trades.
- Shows the problem in 3D. **You** approve, change or reject it, and you can undo it.
- Exports a BCF file for other BIM tools, a report and a spreadsheet.
- Shows what is new, fixed and still open when a trade sends a new file.
- Works without AI. You can connect the AI that you already use; it can suggest, but it can never approve.

Your files stay on your computer. No account, no cloud, no tracking.

## A tour

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/pictures/building.png" alt="The whole building"><br><b>The whole building.</b> Each dot is one of the most serious problems.</td>
    <td width="50%" valign="top"><img src="docs/pictures/duct.png" alt="One problem, one proposal"><br><b>One problem, one proposal.</b> A duct cuts into a beam. Moving it 130 mm down is free in this model.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/pictures/new-project.png" alt="Your own files"><br><b>Your own files.</b> Drop in one IFC file for each trade. Unclash guesses which trade it is.</td>
    <td width="50%" valign="top"><img src="docs/pictures/export.png" alt="Export"><br><b>Export.</b> A BCF file for other BIM tools, a report, and a spreadsheet of every clash.</td>
  </tr>
</table>

The project is made up. The building is a public example model: see the credits below.

## Status
**In development.** You can use it on your own IFC files, but nobody has used it on a real project yet.

| | What was tried |
|---|---|
| Linux | The app from source, and the packages on Ubuntu |
| Windows | The installer in Wine, a Windows simulator. Not on a real Windows computer |
| Mac | The packages are built, but **they were never started** |
| Claude | Claude Code, directly and through the add-on. The add-on was not installed in Claude Desktop itself |

There is no download yet. Start it from the source, as below.

## Start it
You need [Python 3.12](https://www.python.org/downloads/) and [Node.js 22](https://nodejs.org). Open a terminal in the folder of Unclash.

**Linux and Mac**
```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm --prefix web ci
npm --prefix web run build
.venv/bin/python -m unclash.desktop
```

**Windows** (PowerShell, not tried yet)
```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
npm --prefix web ci
npm --prefix web run build
.venv\Scripts\python -m unclash.desktop
```

A window opens. If not, open http://127.0.0.1:4750 in a browser.

1. Select **Try the example**. It downloads a hospital with seven trades (224 MB), and the first run takes some minutes.
2. Select **Open the first problem**. Look at the proposal, then approve, change or reject it.

To use your own files, select **New project**. See [Open your own files](docs/open-your-files.md).

## Build it with us
Unclash is free and open source, and it is at an early stage. It gets better with help from BIM and site coordinators, engineers and the trades. **You do not need to write code.**

- **Tell us how you work.** [Share an idea](https://github.com/ihouissa/unclash/issues/new/choose), or talk about it in [Discussions](https://github.com/ihouissa/unclash/discussions).
- **Report what goes wrong.** A short [bug report](https://github.com/ihouissa/unclash/issues/new/choose) with a picture is a real help.
- **Improve the words.** Clearer guides and translations are as welcome as code.
- **Write code.** [CONTRIBUTING.md](CONTRIBUTING.md) shows how to set up, test and propose a change.

Good places to start:

- Start it on a **real Mac or Windows computer** and tell us what happened. Nobody has done that yet.
- If you coordinate models at work: is the order of the problems right? What would you put first?
- Open `.ifczip` files, or put the page in another language.

New here, or not sure? Ask. Simple questions are welcome, and we follow a short [code of conduct](CODE_OF_CONDUCT.md).

## What it cannot do yet
> **Unclash gives coordination advice. It does not replace an engineer.** It does not know loads, fire rating, insulation, hangers or site conditions.

- It does not check parts of one trade against each other.
- It does not change the IFC files, and it does not design the bends that a move needs.
- It reads IFC2x3 and IFC4 files (`.ifc`). It does not open `.ifczip`, `.rvt` or `.nwd`.
- A shape with holes is repaired, and the card says that its size is approximate. A large open surface cannot be checked. The spreadsheet names those pairs.
- No BIM coordinator has checked the order of the problems.
- English only.

## How it works
Code finds and measures each clash. Rules from published standards sort them. A person decides. No AI is inside.

- [How it works, and how it was checked](docs/how-it-works.md)
- [Open your own files](docs/open-your-files.md)
- [Decide a problem](docs/decide-a-problem.md)
- [Export the result](docs/export.md)
- [Load a new version](docs/new-version.md)
- [Connect your AI](docs/connect-your-ai.md)
- [Settings](docs/settings.md)

## All Hands Build

[All Hands Build](https://github.com/ihouissa/all-hands-build) is a family of six open-source apps for people who build things. They share one look, and each works alone.

<table>
  <tr>
    <td width="33%" align="center" valign="top"><img src="docs/brand/unclash.svg" width="56" height="56" alt=""><br><b>Unclash</b><br>Finds where the trades of a building clash, and helps you decide what to do</td>
    <td width="33%" align="center" valign="top"><img src="docs/brand/barrow.svg" width="56" height="56" alt=""><br><a href="https://github.com/ihouissa/barrow"><b>Barrow</b></a><br>Notes, issues, news and chat for a building site</td>
    <td width="33%" align="center" valign="top"><img src="docs/brand/yardwright.svg" width="56" height="56" alt=""><br><a href="https://github.com/ihouissa/yardwright"><b>Yardwright</b></a><br>Plans the work of a boatyard</td>
  </tr>
  <tr>
    <td width="33%" align="center" valign="top"><img src="docs/brand/vouch.svg" width="56" height="56" alt=""><br><a href="https://github.com/ihouissa/vouch"><b>Vouch</b></a><br>Shows what a building change does to drawings, quantities, cost and dates</td>
    <td width="33%" align="center" valign="top"><img src="docs/brand/sitehand.svg" width="56" height="56" alt=""><br><a href="https://github.com/ihouissa/sitehand"><b>Sitehand</b></a><br>From the first visit to the last payment, for small trade businesses</td>
    <td width="33%" align="center" valign="top"><img src="docs/brand/goodrepair.svg" width="56" height="56" alt=""><br><a href="https://github.com/ihouissa/goodrepair"><b>Goodrepair</b></a><br>Every room, its condition and its history, in one place</td>
  </tr>
</table>

## Contributing, licence, credits
See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). The licence is [Apache-2.0](LICENSE). [NOTICE](NOTICE) lists the work of others.

The building in the pictures is *West Riverside Hospital* by Wawan Solihin, OpenIFC Model Repository, University of Auckland, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). We converted it for display and show it as a hospital in Doha that does not exist.

Started by [Ibrahim Houissa](https://github.com/ihouissa). Everybody who helps is welcome.
