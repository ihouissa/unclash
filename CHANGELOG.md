# Changelog

## 1.0.0, first public version (not released yet)
- Projects from your own IFC files (IFC2x3 and IFC4), one file for each trade or one for several trades.
- Exact clashes between trades, joined into problems, with severity from published rules.
- Tested proposals. A person approves, changes or rejects, and can undo.
- A changed proposal needs a real number: a distance from 1 to 3000 mm, or a free space from 0 to 1000 mm. An empty or negative value is refused, and an approval saves the change that was tested and shown.
- The check settings need a number too. An empty field was read as 0 mm and made every touch a clash.
- 3D view, for computer and phone, light and dark.
- The page works without 3D graphics too, for example on a remote desktop. It was blank there. Now the list, the decisions and the export work, and a message says how to get the model back.
- Export: BCF 2.1, report, spreadsheet.
- The BCF file and the report leave out an approval when a new file changed that place, until a person checks it again.
- "Check again" also sees a part that moved while the overlap stayed as deep as before.
- "Also decide the places like this one" leaves out the places that have a decision. An approval could replace an earlier rejection there without a word.
- "Next" stays inside the filter: on the card, on the first screen and in the chat. It opened problems that the list did not show. After the last one it says so, and offers to remove the filter.
- Compare rounds when a trade sends a new file.
- A file that is already in the project is refused, so a wrong choice cannot lock the project or make an empty round.
- Connection for your own AI (MCP), with an add-on for Claude Desktop.
- Packages for Windows, Mac and Linux. See the status in the README.
