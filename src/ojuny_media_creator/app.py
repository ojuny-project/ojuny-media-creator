import argparse
import os
import sys

from . import __version__


def build_parser():
    parser = argparse.ArgumentParser(prog="ojuny-media-creator")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument(
        "--check",
        action="store_true",
        help="check runtime dependencies and exit",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    if args.check:
        from .core.catalog import CATALOG
        from .core.paths import cache_root
        from .core.availability import resolve_nix
        print(f"version: {__version__}")
        print(f"cache: {cache_root()}")
        print(f"nix: {resolve_nix() or 'missing'}")
        print(f"products: {', '.join(product.name for product in CATALOG)}")
        try:
            import gi

            gi.require_version("Gtk", "4.0")
            gi.require_version("Adw", "1")
            print("gtk: available")
        except (ImportError, ValueError) as error:
            print(f"gtk: missing ({error})")
            return 1
        return 0
    from .cli import run_gui

    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
