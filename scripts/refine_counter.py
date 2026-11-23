"""Executa uma única comparação v2 pré-declarada, sem acessar o teste original."""
from pathlib import Path
import sys
import json

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from src.counting.refinement import run_refinement

if __name__=="__main__":
    report=run_refinement(ROOT)
    print(json.dumps({"rows":report["rows"],"metrics":report["metrics"]},indent=2))
