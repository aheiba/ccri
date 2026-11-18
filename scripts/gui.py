"""Open the local graphical application; no web framework or external services."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri.gui import main

if __name__ == "__main__":
    try:
        if not (3, 11) <= sys.version_info[:2] <= (3, 13):
            raise RuntimeError("CCRI needs Python 3.11-3.13. Update python-runtime.txt to use the prepared Python 3.12 runtime.")
        main()
    except Exception as error:
        folder = Path(__file__).resolve().parents[1] / "work/gui"
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "startup-error.txt"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"Could not open CCRI Lab:\n\n{error}\n\nDetails saved in {log}", "CCRI Lab", 16)
        else:
            raise
