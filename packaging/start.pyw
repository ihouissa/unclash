"""The file that the icon starts."""
import os
import sys
from pathlib import Path

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unclash.desktop import main  # noqa: E402

main()
