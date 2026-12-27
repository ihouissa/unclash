# Load a new version

When a trade sends a new IFC file:

1. Select **Files**, then **New version** next to the old file.
2. Unclash runs the checks again. The old round stays if the new file cannot be read.
   - A file that is already in the project is refused, also when it has another name. Nothing changes.
3. Select **Compare rounds** to see what is new, fixed and still open.

![Compare rounds: fixed and new problems](pictures/compare.png)

A problem keeps its number when it is still the same problem. A clash can also disappear because a part is no longer in the file. The text says so; check that this was planned.
