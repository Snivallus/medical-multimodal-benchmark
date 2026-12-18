"""v6 structural, source, audit and variable-size contrast-group checks."""
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.cfff_eval.check_v6_public import DATA, read_rows, check as check_pairs, main
if __name__ == '__main__': main()
