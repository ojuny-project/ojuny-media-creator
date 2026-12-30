# ojuny-media-creator implementation plan

Status: active. Date: 2026-12-29. Source design:
`docs/design/ojuny-media-creator.md`.

1. Create the Python project skeleton with `pyproject.toml`,
   `src/ojuny_media_creator/`, console entry points, and version metadata. Keep
   the GUI interpreted and import GTK only at application startup so core tests
   run without a display.

2. Implement `core/catalog.py` and `core/availability.py`. Define the product
   and installer package map, probe package attributes with cached `nix eval`,
   and expose unavailable reasons for unavailable products and variants.

3. Implement `core/cache.py`, `core/artifacts.py`, `core/paths.py`, and
   `core/devices.py`. Support XDG cache paths, atomic metadata, target symlinks,
   owned live-image artifacts, ISO9660 and live-image detection, USB filtering,
   capacity checks, and container-to-host store path conversion.

4. Implement `core/settings.py`, `core/unattended.py`, and `core/liveimg.py`.
   Define the complete unattended and live-image schemas, validation rules,
   password hashing, layout calculation, temporary settings generation, and
   exact build command construction.

5. Implement `core/log.py` and `core/build.py`. Run builds in process groups
   with PTY capture, invoke `nom` from `nom-cache-discovery`, support
   cancellation, clean temporary files, and provide adapters for attended ISOs,
   unattended ISOs, nix-connect deploytarget ISOs, and live images.

6. Implement the static Go broker and privileged helper in
   `cmd/ojuny-media-creator-helper/main.go`. Support the Unix-socket broker
   protocol, `pkexec` escalation, device revalidation, ISO chunk writing with
   progress, live-image applet invocation, and a private root namespace for the
   AppImage portable store.

7. Implement the GTK4, libadwaita and VTE4 GUI in `src/ojuny_media_creator/ui/`.
   Provide the two-section main window, product and variant dialogs, complete
   unattended and live-image forms, USB selectors, destructive confirmations,
   entry deletion and clearing, embedded logs, disabled states and error
   reporting.

8. Wire the application entry point and CLI in `app.py` and `cli.py`. Support
   `--version`, normal GUI launch, broker socket environment, and clear failure
   messages when GTK or a required external tool is missing.

9. Add Nix packaging in `flake.nix` and `nix/`. Expose the lightweight Nix run
   package using host Nix, the static helper, checks, a development shell with
   Python, pytest, Go, GTK4/VTE4 and the runtime tools, and the standalone
   AppImage built around a portable Nix store with `bwrap`/`proot` runtime.

10. Add the AppImage launcher and bundle runtime scripts. Set the portable store
    location, start the broker outside the namespace, run the GUI bundle inside
    the namespace, map store paths, and document FUSE and extraction behavior.

11. Add tests under `tests/` for core behavior, fake-tool build and write flows,
    helper argument and device validation, cache deletion, settings generation,
    and path conversion. Add a GUI import smoke test that skips cleanly without
    GTK.

12. Update `README.md` and add the release workflow. Document the Nix run and
    AppImage packaging, embedded Nix behavior, store paths, writes, limits, and
    the AppImage no-`/nix` verification path.

13. Run formatting and the available Python test suite, fix failures, and report
    the implementation status against these items.
