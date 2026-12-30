# ojuny-media-creator

Create Ojuny installation ISO images and persistent live USB images, then write
them to USB devices from a GTK4 application.

## Requirements

### Nix run

- Nix with flakes enabled. The application uses the host Nix installation and
  host store.
- GTK4, libadwaita and VTE4 are supplied by the package closure.
- `nixconnect` on `PATH` for the deploytarget build.
- `pkexec` and a polkit agent for USB writes.

Run it directly:

```console
$ nix run github:ojuny-project/ojuny-media-creator
```

### AppImage

The AppImage is for Linux systems without Nix. It contains the application, Nix,
`nom-cache-discovery`, `ojuny-liveimg`, a static write helper and a writable
user-owned portable Nix store.

- An x86_64 or aarch64 Linux system with AppImage support. FUSE is preferred;
  set `APPIMAGE_EXTRACT_AND_RUN=1` when FUSE is unavailable.
- Unprivileged user namespaces for `bwrap`, or ptrace access for the `proot`
  fallback.
- `pkexec` and a polkit agent for USB writes.
- Network access for building installer images and fetching flake inputs.

The first launch extracts the portable Nix store under
`$XDG_DATA_HOME/ojuny-media-creator/nix`. Later launches reuse it. Builds write
their results into that store.

## Development

```console
$ nix develop
$ pytest
$ nix flake check
```

The devshell contains Python with pytest, Go, pkg-config, GTK4, libadwaita,
VTE4, the Go helper, `nom`, `ojuny-liveimg`, Nix and the runtime tools. It sets
`PYTHONPATH` to `src`.

## Usage

The window has two sections.

### Build

- `Attended` selects a product and an available attended installer variant,
  then builds it with Nix.
- `Unattended` selects a product and available unattended variant, then opens
  the complete settings form and builds with a generated settings flake.
- `Deploytarget` runs `nixconnect build-iso --output`, polls the created job
  with `nixconnect job <id>`, and stores the resulting deploy target ISO.
- `Live image` opens template, account and size settings. A USB device can be
  selected for capacity inspection and automatic size calculation.

The initial product catalog is:

| Product | Attended | Unattended |
|---|---|---|
| Ojuny | normal, discovery, offline | normal, discovery, offline |
| Minimal | normal, discovery | unavailable |
| Pro, Console, Obunny | unavailable until their installer flakes publish outputs | unavailable |

Build output is shown in the embedded terminal. Direct Nix builds use `nom` from
`nom-cache-discovery`. Successful artifacts are linked into the cache and appear
in the Write section.

### Write

The Write section lists cached media. Each entry can be opened in its containing
folder, written, or deleted; `Clear list` removes every cache entry without
deleting Nix store paths.

Writing to a USB device requires confirmation. ISO and deploytarget entries use
the generic raw write helper. Live images use the `ojuny-liveimg install` applet
with the layout saved at build time. The helper revalidates the device as root
and refuses internal disks, read-only disks, mounted targets and the system or
live-medium disk.

## Cache

The cache is under `$XDG_CACHE_HOME/ojuny-media-creator`:

```text
cache/
  targets/<entry-id>.iso|.img   symlinks to artifacts
  entries/<entry-id>.json       metadata
  artifacts/<entry-id>/         owned live-image files
```

Deleting an entry unlinks its symlink, removes metadata and removes an owned
live-image file. It never removes Nix store paths.

## AppImage packaging

The AppImage is an ordinary AppImage container around a portable Nix runtime. It
does not use a host Nix installation and does not rely on a read-only Nix
closure mounted at `/nix`.

`AppRun` starts the unprivileged write broker outside the portable namespace and
runs the application inside a mount namespace where the writable user store is
mapped to `/nix/store`. The runtime prefers `bwrap` and falls back to `proot`.
The privileged helper is a static binary so it can run outside the portable store
under `pkexec`.

Build the AppImage:

```console
$ nix build .#packages.x86_64-linux.appimage
```

The output is `ojuny-media-creator-0.1.0-x86_64.AppImage` or the corresponding
aarch64 image. The AppImage is per architecture, not a multi-architecture image.

## Limits

- Installer variants exist only when the product installer repository publishes
  the package output.
- The AppImage needs either unprivileged user namespaces or the `proot` fallback.
  Hardened systems that block both cannot map `/nix/store` rootlessly.
- Writes need a working polkit agent.
- Raw ISO writes are full-device overwrites. An interrupted write requires
  rewriting the device.
- Live-image updates are not a separate application flow. The write path uses
  the layout recorded at build time.

## License

GPL-3.0. See `LICENSE`.
