"""Entry-point shim used by both `python run_medivoice.py` and PyInstaller."""

from medivoice.main import main

if __name__ == "__main__":
    raise SystemExit(main())
