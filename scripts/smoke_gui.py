"""Run the same offline GUI check used by the packaged executable."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __name__ == "__main__":
    from inventario_app.diagnostics import main
    raise SystemExit(main())
