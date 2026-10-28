"""Standalone mock tool: search_knowledge. JSON stdin, JSON stdout."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evalkit.mock import cli

if __name__ == "__main__":
    cli("search_knowledge")
