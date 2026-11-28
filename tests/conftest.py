# Same module path run.sh sets: modules import each other by plain name.
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ("controller", "network", "analysis", "dashboard")] + [os.path.dirname(os.path.abspath(__file__))]
