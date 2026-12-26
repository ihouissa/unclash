# Open your own files

You need one IFC file for each trade, and at least two trades. All files must use the same coordinates.

1. Select **Projects**, then **New project**.
2. Give the project a name, and drop in the IFC files.
3. Look at the trade next to each file. Unclash guesses it from the name or from the parts inside. Correct it if it is wrong.
   - One file with all services? Choose **Several trades in one**. Unclash sorts the parts.
   - Two files for one trade are allowed. They are not checked against each other.
4. Select **Find the clashes**. You can stop the run; then nothing changes.

![New project with three IFC files. Unclash guessed the trade of each file.](pictures/new-project.png)

## Warnings
- **Heights differ:** the ground level is not the same in all files. This can make false clashes. Ask the trades which height is right.
- **These files do not meet:** a file is at another place, so no clash can be found there. Export it again with the same coordinates.
- **The end of this file is missing:** the copy or download broke off. Copy it again.

To add a file later, select **Files**, then **Add a file**.
