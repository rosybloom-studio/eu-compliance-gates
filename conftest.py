"""Make the repository root importable when pytest is run without installing.

pytest adds a conftest.py's directory to sys.path only in the default import
mode; this makes `pytest` (not just `python -m pytest`) work from the repo.
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
