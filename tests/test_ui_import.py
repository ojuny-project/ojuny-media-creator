import pytest


def test_gui_module_imports_when_available():
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
    except (ImportError, ValueError):
        pytest.skip("GTK4 and libadwaita are not available")
    from ojuny_media_creator.ui import window

    assert hasattr(window, "main")
