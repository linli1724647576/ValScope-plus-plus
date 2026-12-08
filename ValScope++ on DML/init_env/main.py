import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if __package__ in (None, ""):
    sys.path.insert(0, ROOT)

from main import main as root_main


if __name__ == "__main__":
    root_main()
