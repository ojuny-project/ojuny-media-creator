import os
import sys


def run_gui():
    os.environ.setdefault("GSETTINGS_BACKEND", "memory")
    try:
        from .ui.window import run
    except ImportError as error:
        print(
            f"ojuny-media-creator: GTK4 and PyGObject are required to open the window: {error}",
            file=sys.stderr,
        )
        return 1
    return run()
