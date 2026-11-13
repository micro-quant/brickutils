"""Puts logicbricks/python on sys.path, as the workers that run the bricks do, so the library's
modules import by their names from there, such as brickutils.df.filter, wherever pytest runs from."""
import sys
from pathlib import Path

PYTHON_BRICKS = str(Path(__file__).resolve().parent / "logicbricks" / "python")
if PYTHON_BRICKS not in sys.path:
    sys.path.insert(0, PYTHON_BRICKS)
