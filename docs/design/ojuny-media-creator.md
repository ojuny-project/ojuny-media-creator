# ojuny-media-creator design

Status: design, not implemented. Date: 2026-12-29.

## Purpose

`ojuny-media-creator` builds Ojuny installation media and live USB images, then
writes them to removable USB devices. It provides a graphical interface for
the existing installer, live-image and nix-connect tooling instead of asking
the user to enter commands.

The application is run as:

```console
$ nix run github:ojuny-project/ojuny-media-creator
```

## Goals

- Build attended and unattended installer ISOs for the available Ojuny
  products and installer variants.
- Build the nix-connect deploy target ISO through the nix-connect command.
- Build persistent live USB images with settings and automatic sizing from a
  selected USB device.
- Show a live build and write log using `nom-cache-discovery`.
- Keep built artifacts in a cache that the write half of the window reads.
- Detect an artifact's kind and use the matching write method.
- Write all devices through a validated privileged helper.
- Provide complete graphical flows for choices, settings, confirmations,
  progress, errors, deletion and clearing.
- Keep startup fast by using an interpreted application rather than compiling
  an application binary.
- Publish an AppImage for Linux systems without Nix. The AppImage carries its
  own portable Nix runtime and writable user store.

## Non-goals

- Implementing installer variants inside other repositories. A product is
  offered only when its installer repository publishes the matching output.
- Replacing the `ojuny-liveimg` install applet. The applet remains the owner of
  live-image disk layout, image writing, home creation and the liveimg marker.
- Changing nix-connect's ISO composition. The daemon keeps ownership of the
  deploy target image and its management key.
- Rebuilding, activating or changing the host system.
- Writing to internal disks or accepting a device path without USB checks.
- Providing a recovery flow for a partially written USB device.

## Application shape

The application is Python 3 with PyGObject, GTK4, libadwaita and VTE4. The
packaged application is interpreted. Its dependencies are supplied as a Nix
closure, so `nix run` substitutes the runtime instead of compiling a Rust, C++
or web application before the first window appears. The application does still
use compiled GTK, libadwaita, VTE and helper libraries from the closure.

The flake exposes:

- `packages.<system>.default`: the lightweight graphical application for use
  with a host Nix installation.
- `apps.default`: starts `ojuny-media-creator` through `nix run`.
- `checks.<system>`: package, Python tests, formatting and version checks.
- `packages.<system>.appimage`: the standalone per-architecture AppImage with an
  embedded portable Nix runtime.

The Nix package runtime closure includes:

- Python 3, PyGObject, GTK4, libadwaita and VTE4.
- `nom` from `nom-cache-discovery`.
- `ojuny-liveimg` for the live-image install applet and build contract.
- `lsblk`, `findmnt`, `umount`, `udevadm`, `sync`, `pkexec` and standard
  coreutils.
- `mkpasswd` for account password hashing.

The Nix package uses the host Nix installation and host store. It does not carry
Nix itself. The AppImage carries the application closure, Nix, `nom`, git, CA
certificates and a portable writable store. The two packages share the same
Python application and static helper.

The flake devshell contains Python with pytest, Go, pkg-config, GTK4,
libadwaita, VTE4, the Go helper, `nom`, `ojuny-liveimg`, Nix and the runtime
tools, and sets `PYTHONPATH` to `src`.

The source layout:

```text
src/ojuny_media_creator/
  app.py                    application entry point
  cli.py                    command-line options and version
  core/
    catalog.py              products, installers and package attribute map
    availability.py         nix eval availability probe and cache
    cache.py                target symlinks, metadata and artifacts
    artifacts.py            artifact detection and checksums
    build.py                build task lifecycle and adapters
    log.py                  PTY capture and nom bridge
    settings.py             unattended and live-image schemas
    unattended.py           unattended settings and build adapter
    liveimg.py              live-image settings, sizing and build adapter
    devices.py              USB discovery and safety checks
    write.py                write orchestration and progress
    paths.py                XDG and temporary paths
  ui/
    window.py               main window and sections
    build_section.py        Build section and buttons
    write_section.py        Write section and entry rows
    dialogs.py              product, variant, device and confirmation dialogs
    forms.py                unattended and live-image forms
    log_view.py             embedded VTE terminal
cmd/
  ojuny-media-creator-helper/
    main.go                 static broker and privileged write helper
```

## Main window

The window has two vertical sections.

### Build

The Build section contains four large icon tiles, each with a title and a short
subtitle:

1. `Attended`
2. `Unattended`
3. `Deploytarget`
4. `Live image`

Each tile opens its own flow. The Deploytarget tile is disabled with a tooltip
when `nixconnect` is not on `PATH`. In the Nix run package, build tiles are
disabled with a reason when host Nix is not available. In the AppImage, the
embedded portable Nix runtime satisfies the build requirement and no host Nix is
needed.

The Write section and log panel sit in a vertical `Gtk.Paned` with a wide
draggable divider, so the user can resize both sections. The log panel has a
minimum height and the Write section expands; the divider is the direct border
between them. Installer availability probes run in a background thread and are
cached; opening a build flow never blocks the GTK main loop on Nix evaluation.

### Write

The Write section lists cache entries. Each row shows:

- Artifact name and kind.
- Product and installer variant for ISOs.
- Artifact size and build time.
- Whether the target still exists.

Each row provides `Open folder`, `Write`, and `Delete`. The section also
provides `Clear list` and `Refresh`. Write and Delete are unavailable for a
broken target. Open folder launches the system file manager on the artifact's
containing directory. Clear list asks for confirmation and removes every cache
entry, not Nix store paths.

### Log

An embedded VTE4 terminal occupies a labelled docked panel at the bottom of the
window. The panel has a header with a Copy log action, monospace output and uses
the active GTK/Adwaita theme colours for its background, border, header, text
and ANSI palette so it visually belongs to the rest of the window. The terminal
accepts selection copy and Ctrl+C for the log; fallback output is selectable and
message labels are selectable. It shows the current build or write output. A
build displays the `nom-cache-discovery` view where the command supports Nix
structured logs, and the command's own output where it does not. A write displays
helper progress and the live-image applet output.

## Startup behavior

The window opens before availability probing and USB discovery finish. Catalog
availability and device lists update asynchronously. Cached availability data
is used immediately and refreshed in the background.

No Nix evaluation runs on the GTK main thread. Build and write subprocesses run
off the UI thread and feed the VTEs through queued UI callbacks. The warm
launch target is the time from `nix run` execution to first window paint,
excluding Nix substitution and build of the application closure itself.

## Product and installer catalog

The catalog maps a product to an installer flake and the exact package
attributes for each variant. Variant availability is probed for the host
system and cached with the flake reference.

The initial catalog is:

| Product | Installer flake | Attended | Unattended |
|---|---|---|---|
| Ojuny | `github:ojuny-project/ojuny-installer` | `ojuny-iso`, `ojuny-iso-discovery`, `ojuny-iso-offline` | `unattended-iso`, `unattended-iso-discovery`, `unattended-iso-offline` |
| Minimal | `github:ojuny-project/ojuny-minimal-installer` | `ojuny-minimal-iso`, `ojuny-minimal-iso-discovery` | unavailable |
| Pro | `github:ojuny-project/ojuny-pro-installer` | none until its flake exists | none |
| Console | `github:ojuny-project/ojuny-console-installer` | none until its flake exists | none |
| Obunny | `github:ojuny-project/obunny-installer` | none until its flake exists | none |

The Pro, Console and Obunny installer repositories currently contain draft
scope and no flake. They appear in the product selector as unavailable with a
reason rather than being silently omitted.

Product and installer variant selection uses a click-to-highlight list with a
detail pane. Clicking a row shows its description, package output, flake and
availability status; Continue confirms the selection. Unavailable products and
variants remain selectable for reading their information but cannot be
continued.

Availability comes from evaluating the product's installer flake package
attribute names:

```console
$ nix eval --json <installer-flake>#packages.<system> --apply builtins.attrNames
```

A missing attribute or an evaluation failure marks that combination
unavailable. The catalog lives in one table so adding a product or variant is a
data change, not a new UI branch.

Live image is not an installer product. It is built from the pinned
`ojuny-liveimg` input and the selected template.

## Build flows

### Template catalog

The base template dropdown lists every upstream Ojuny template plus a custom
template repository option:

- Mainline
- Pro (no template yet)
- Obunny (no template yet)
- Minimal
- Console
- Home server
- Modular server
- Fleet controller (no template yet)
- CI server
- Pentest server (no template yet)
- Cluster
- Custom template

Unavailable entries remain visible so their descriptions can be read, but their
selection is rejected when continuing. The custom option requires a template
repository and accepts an optional branch. Selecting an upstream template maps
to its repository flake and uses custom installation mode; Mainline maps to the
bundled mode. Pro, Obunny, Fleet controller and Pentest server are marked
unavailable until their template repositories publish flakes.

### Attended ISO

1. The user selects `Attended`.
2. The dialog lists products, with unavailable products disabled and explained.
3. The dialog lists attended variants available for the selected product.
4. The dialog shows a summary of the flake and package attribute.
5. The build starts in the background and the log panel updates live.

The build command is:

```console
$ nom build --out-link <staging-out-link> \
    <installer-flake>#packages.<host-system>.<package-attribute>
```

After success, the ISO is located under `iso/*.iso`. The result is linked into
the cache, metadata is written, the staging link is removed, and the Write list
is refreshed.

Failure leaves no cache entry. The log stays visible and the dialog reports the
exit code.

### Unattended ISO

1. The user selects `Unattended`.
2. The product selector is skipped: unattended always uses the mainline Ojuny
   installer. The dialog selects only an available unattended installer variant.
3. The dialog opens a multi-page wizard modeled on the nix-connect deploy
   wizard: Template, Account, Locale and keyboard, Target disk and storage,
   Home drive, Advanced, and Review.
4. The Template page selects any base template from the dropdown or a custom
   template repository. The mainline Ojuny installer installs that template
   through its template override.
5. Each page validates its own fields before the wizard advances. The final
   Review page validates all fields and starts the build.
6. The build runs with a generated settings flake and the same output link
   handling as attended ISOs.

The wizard uses native GTK/Adwaita preference rows: dropdowns for enumerated
choices, entry rows for free text and passwords, aligned switch rows, and an
expander for multi-line SSH keys. Conditional rows appear only when relevant:
custom template fields for custom mode, a fixed disk path for manual targeting,
root passphrase when root encryption is enabled, and home disk, filesystem,
encryption, partition or passphrase fields according to the selected home mode.

The initial schema is the complete `ojuny-installer` unattended schema:

- `mode`: `bundled` or `custom`.
- Template repository and branch for custom mode.
- Target disk or `auto`.
- Firmware: `auto`, `efi` or `bios`.
- Host name.
- Account name, full name, password and SSH public keys.
- Shell, timezone, locale and keymap.
- Swap size.
- Root encryption switch and passphrase.
- Home mode, home disk or partition, filesystem, encryption switch and
  passphrase.
- Clone path, state version, confirmation delay and final action.

Passwords and passphrases are masked in the form. The account password is
hashed with `mkpasswd`. Secret-bearing settings files are written with mode
`0600`. Plaintext secrets are never passed in argv and never written to the
log.

The generated settings files match `make-unattended-iso`:

```text
<tmp>/settings/settings.json
<tmp>/settings/flake.nix
```

The settings flake reads `settings.json` through `builtins.fromJSON`. The build
uses:

```console
$ nom build --out-link <staging-out-link> \
    <installer-flake>#packages.<host-system>.<unattended-attribute> \
    --override-input settings path:<tmp>/settings \
    --override-input ojuny-template <template-ref> \
    --no-write-lock-file
```

The adapter reproduces the validation rules in `make-unattended-iso`: root
encryption requires a passphrase, home encryption requires its own passphrase
or reuse of the encrypted root passphrase, home disk and partition values depend
on home mode, and firmware and final action are restricted to supported
values. Parity tests compare the generated settings and command shape against
`make-unattended-iso --dry-run`.

An unattended variant is offered only when the product publishes the output and
declares a settings schema. Minimal, Pro, Console and Obunny have no unattended
entry in the initial catalog.

### Deploytarget ISO

The Deploytarget button is disabled when `nixconnect` is absent. The selected
management key and ISO source remain nix-connect state; this application does
not provide alternative key selection.

The flow uses the existing nix-connect CLI and its job commands:

```console
$ nixconnect build-iso --output <staging-out-link>
$ nixconnect job <job-id>
```

`build-iso` returns the created job id and out-link path. The application polls
the job with `nixconnect job` and logs state changes until a terminal state. It
cancels the job with `nixconnect cancel` when the build is cancelled. Successful
completion resolves `iso/*.iso`, links the ISO into the cache as a deploytarget
entry, and removes the staging out-link. A missing daemon, a failed job or a
missing ISO creates no entry and reports the cause in the dialog and log.

## Live image flow

### Settings

The live-image setup uses the same multi-page wizard pattern as unattended:
Template, Account, Storage and Review. Its template dropdown offers only the
desktop templates: Mainline, Pro, Obunny, Console and Custom template. Pro and
Obunny remain unavailable until their template repositories publish flakes. The
Console template ships the `flake.modules.nixos.liveimg-base` module needed by
`ojuny-liveimg`.

It exposes the settings supported by `ojuny-liveimg`:

- Desktop template or custom template flake and branch.
- Account name, full name, password and hostname.
- Total size, root size and home size.
- Automatic sizing from a USB device dropdown.

The wizard uses native Adwaita preference rows, dropdowns for enumerated
choices, aligned switch-free controls and conditional template repository and
branch fields for custom selection. Selecting a USB device fills the size fields
from its capacity and the Review page shows the resulting split. Manual size
entry remains available.

Custom templates are used as-is unless user fields are supplied. The builtin
template requires a user because its default account has no password.

The size rules match `ojuny-liveimg`:

- Minimum total is 16 GiB.
- ESP is 4 GiB and the BIOS boot partition is 1 MiB.
- Root has an 8 GiB floor and home has a 2 GiB floor.
- Without an explicit split, root takes half the usable space with the floor,
  and home takes the remainder.
- Explicit root and home sizes must fit inside the total.

Automatic sizing opens the USB selector in inspection mode. It reads the
device capacity, computes a total size rounded down to whole GiB, rejects
capacities below the minimum, and fills the total, root and home fields. The
fields remain editable and are revalidated before building. The selected device
is not reserved or written by sizing.

### Build

The live image build invokes the `ojuny-liveimg build` app directly with the
selected settings. The app owns template preparation, image construction and
output creation; the media creator does not duplicate its build steps or call
`prepare-repo` itself.

The command passes `--output` to a cache artifact path and includes the selected
template, branch, account fields, hashed password, hostname, sizes and system.
The app logs are streamed to the log panel. The declared layout is validated
before the build and stored with the cache entry. On success the artifact is
linked and listed; on failure the pending artifact is removed.

The layout stored with the entry is required by the write half. The write half
invokes the `ojuny-liveimg install` app with the same layout, so build and write
both use the apps from the `ojuny-liveimg` repository.

## Logging

`nom-cache-discovery` supplies the `nom` executable. Direct Nix builds invoke
`nom build`, which runs Nix with internal JSON logging and renders the build
tree. Output from followed nix-connect jobs and other command streams is passed
through `nom`'s human-readable parser; unrecognized lines pass through
unchanged.

The log is displayed in VTE, so terminal updates and colours work without
parsing the rendered tree into a second model. Build cancellation terminates
the process group. Secrets are excluded before commands are launched, not
filtered from output afterward.

## Cache model

The cache root is `$XDG_CACHE_HOME/ojuny-media-creator/`, or
`~/.cache/ojuny-media-creator/` when `XDG_CACHE_HOME` is unset.

```text
cache/
  targets/
    <entry-id>.iso -> <artifact-path>
    <entry-id>.img -> <artifact-path>
  entries/
    <entry-id>.json
  artifacts/
    <entry-id>/image.img
```

ISO and deploytarget entries point at immutable Nix store artifacts. Live-image
entries point at their owned cache artifact because the liveimg builder emits a
raw file outside the Nix store.

Entry metadata contains:

- `id`: unique entry identifier.
- `kind`: `iso`, `deploytarget` or `liveimg`.
- `artifact`: resolved artifact path.
- `size`: artifact size in bytes.
- `sha256`: optional checksum recorded at import.
- `created`: build time.
- `product` and `variant` for installer ISOs.
- `layout` for live images, with total, root, home, ESP, EF02 and image sizes.

Metadata is written through a temporary file, fsync and rename. The target
symlink is created only after metadata is complete. On startup the cache scans
target symlinks and removes stale metadata for entries whose symlink is
missing. A broken symlink remains visible as an unavailable entry until the
user deletes it, or is marked broken and cannot be written.

Deleting an entry unlinks its target symlink, removes its metadata, and removes
the owned artifact directory for a live image. Nix store paths are never
removed. Clear list performs deletion for every entry after confirmation.

A GLib file monitor watches the target directory so external additions and
removals update the list. The application also refreshes after every build and
write.

## Artifact detection

Write does not rely only on the filename extension.

- ISO9660 images are identified by `CD001` at offset `0x8001`, which is sector
  16 of the image.
- Deploytarget outputs are treated as ISO images after the same check.
- Live images are identified by their recorded metadata and GPT labels
  `ojuny-os` and `ojuny-home`, or by the liveimg metadata written at build time.
- Unknown content is refused with a reason and is not written.

The artifact is read with a bounded read for detection. Checksums are computed
when needed for display or verification, not forced for every cache scan.

## USB devices and safety

Device discovery uses `lsblk -J -b` with path, size, type, read-only,
removable, transport, model and mountpoints. A writable candidate must be:

- A whole disk.
- USB or removable transport.
- Not read-only.
- Not the disk backing `/`.
- Not the disk backing the live medium.
- Not mounted and not containing a mounted partition.

Candidates show model, path and capacity. Internal disks and mounted devices
are excluded from the selector. Before a write, the artifact size must fit the
device. Live-image writes also require the device to satisfy the stored
layout's required size.

The UI validates for a useful error, but the privileged helper repeats every
check as root. Device state can change between selection and execution.

## Privileged write helper

The unprivileged application never writes a block device. The write path is
split into an unprivileged broker and a small statically linked helper binary,
`ojuny-media-creator-helper`.

The broker runs outside any portable Nix namespace and listens on a Unix socket
created with mode `0600`. The Python application sends only fixed write
requests over the socket. The broker maps each request to an argument vector
and launches the helper through `pkexec`. The helper is static so it can execute
outside the portable store and can directly access block devices as root.

The GUI cannot call `pkexec` directly from inside the AppImage portable
namespace. Setuid execution is restricted or ignored inside `bwrap` and
`proot`, so the broker is required for the AppImage. The Nix run package uses
the same broker and helper path.

The helper supports two operations:

### Write ISO

```text
ojuny-media-creator-helper write-iso --image <iso-path> --device <disk>
```

The helper revalidates the device, unmounts mounted partitions belonging to the
disk, verifies the image size and device capacity, and writes the image bytes
to the block device in fixed-size chunks with progress lines. It flushes and
fsyncs the device, runs a final sync, and reports success only after the write
completes without error.

### Write live image

```text
ojuny-media-creator-helper write-liveimg \
  --image <image-path> \
  --device <disk> \
  --size <total> \
  --root-size <root> \
  --home-size <home>
```

The helper revalidates the device and invokes the packaged `ojuny-liveimg`
install applet:

```text
ojuny-liveimg install \
  --image <image-path> \
  --device <disk> \
  --size <total> \
  --root-size <root> \
  --home-size <home> \
  --yes
```

The applet remains responsible for writing the OS image, formatting
`ojuny-home`, writing the liveimg marker and validating the USB target. The
helper streams the applet output and returns its exit status.

In the Nix run package the applet runs from the host `/nix/store`. In the
AppImage the applet lives in the portable store under the user data directory.
The helper creates a private root mount namespace as root with the bundled
static `bwrap`, binds the portable store at `/nix/store`, and then executes the
applet. This namespace is created only for the root helper process and does not
alter the host mounts.

Escalation is one `pkexec` invocation per write so the user confirms once.
Directory and file paths passed to the helper are absolute. The helper does not
accept shell fragments.

## Write flow

1. The user selects an entry and presses `Write`.
2. The application verifies the artifact and type, then opens the USB selector.
3. The user selects a device and confirms the destructive operation by name and
   capacity.
4. The application launches the helper with `pkexec` and streams output in the
   log.
5. On success the device list and entry state refresh. On failure the log and
   dialog show the failure and the cache entry remains.

Writing is not cancellable from the UI. Killing a raw write leaves an
indeterminate USB device, so the interface reports that recovery requires
rewriting the device and does not offer a cancel button.

## Concurrency and cleanup

Only one build and one write run at a time. Conflicting actions are disabled
while a task runs.

Builds run in temporary directories with mode `0700`. Temporary settings,
prepared templates and staging links are removed after success, failure or
cancellation. A build that exits nonzero never creates a cache entry.

Writes do not run while a build is active. A device refresh during a write is
allowed, but the selected device is locked in the running task.

## Availability and dependencies

- The Nix run package builds with the host Nix installation and disables build
  actions when host Nix is absent.
- The AppImage carries its own portable Nix runtime. Build actions remain
  available without a host Nix installation.
- Deploytarget requires `nixconnect` on `PATH` with `build-iso`, `job`, and
  `cancel` commands. Failed jobs and missing outputs create no entry.
- Write requires `pkexec` and a polkit agent capable of administrator
  authentication. The static helper and `ojuny-liveimg` applet are included in
  the application closure and in the AppImage.
- Live image build requires a template exposing
  `flake.modules.nixos.liveimg-base`; the existing named error from
  `ojuny-liveimg` is shown on failure.

## Packaging

### Nix run

The flake package is a Python application with wrappers for the GTK and VTE
environment and the runtime tools. `nix run` launches the GUI using host Nix.
No compilation of the application occurs after the Nix closure is substituted.
This path stays lightweight and does not embed Nix.

### AppImage

The AppImage is an ordinary AppImage container carrying a portable Nix
environment. It does not use the NixOS bundlers AppImage runtime, because that
mounts a read-only Nix closure and cannot provide a build store.

The AppImage is per architecture:

- `ojuny-media-creator-<version>-x86_64.AppImage`
- `ojuny-media-creator-<version>-aarch64.AppImage`

It is not a multi-architecture image.

The AppDir contains:

```text
AppDir/
  AppRun
  usr/bin/ojuny-media-creator-helper
  usr/bin/ojuny-media-creator-run
  usr/bin/tools/                  static busybox, bash, bwrap, proot, zstd
  usr/lib/ojuny-media-creator/store.tar.zst
  usr/lib/ojuny-media-creator/registration
  usr/share/applications/ojuny-media-creator.desktop
  usr/share/icons/...
```

`usr/lib/ojuny-media-creator/store.tar.zst` contains the application closure,
Nix, `nom`, git, CA certificates and the Nixpkgs source. It is built from the
current Nix in this flake rather than the older Nix pinned by the released
nix-portable binary.

`AppRun` sets the portable store location under
`$XDG_DATA_HOME/ojuny-media-creator/nix`, starts the unprivileged write broker
outside the portable namespace, and runs `ojuny-media-creator-run` with the
broker socket path.

The runtime:

1. Extracts missing store paths into
   `$XDG_DATA_HOME/ojuny-media-creator/nix/.nix-portable/nix/store`.
2. Loads the included Nix store registration into the writable store database.
3. Creates a mount namespace with that directory bound at `/nix/store` and
   `/nix/var/nix`.
4. Prefers `bwrap` with unprivileged user namespaces.
5. Falls back to the bundled `proot` when user namespaces are unavailable.
6. Runs the GUI inside that namespace.

Inside the namespace the GUI, Nix, `nom`, build outputs and the live-image
applet all see the same writable `/nix/store`. Nix can build and substitute from
`cache.nixos.org` and LAN caches. `nom` sees the same build store. No host Nix
installation is needed.

The application maps container paths back to host paths when creating cache
symlinks. A result seen as `/nix/store/<path>` inside the namespace is linked as
`$XDG_DATA_HOME/ojuny-media-creator/nix/.nix-portable/nix/store/<path>` in the
cache, so the symlink remains valid after the application exits.

The portable runtime is self-extracting and uses the bundled static busybox
tools for extraction. Running the AppImage requires FUSE or
`APPIMAGE_EXTRACT_AND_RUN=1`. The portable runtime then requires either
unprivileged user namespaces for `bwrap` or ptrace access for the `proot`
fallback.

The first launch extracts the store archive into the user store. Later launches
reuse it. Builds download packages into the user store, so disk use grows with
builds.

`pkexec` still requires a host polkit agent and administrator authentication
for writes.

A release workflow builds both architectures on a tag or manual dispatch,
uploads the AppImages and a `SHA256SUMS` file, and runs a smoke test in a chroot
without `/nix` using extraction mode. The smoke test checks `--version`, starts
the packaged application under a virtual display, runs a small Nix evaluation
with the embedded runtime, and exercises the `proot` fallback.

## Testing

Unit tests cover:

- Catalog mapping and availability parsing.
- Cache add, scan, delete, clear and broken symlink handling.
- ISO9660 and live-image detection.
- Unattended settings validation, password hashing and generated settings files.
- Command construction for all build adapters.
- Live-image size calculation and automatic sizing.
- USB candidate filtering and size checks.
- Helper validation with non-device and fake-device path cases.
- Broker request validation and helper argument construction.
- Log stream handling and secret redaction guarantees.

Integration tests use temporary XDG directories and fake `nix`, `nom`,
`nixconnect` and `ojuny-liveimg` executables. They verify file links, metadata,
failure cleanup, cancellation and command arguments without touching real
block devices.

AppImage tests run in a chroot without `/nix` and verify embedded Nix
evaluation, store path conversion for cache symlinks, extraction mode, and the
`proot` fallback. GUI smoke tests run under `xvfb-run` and open the main window
with a temporary cache. No test writes to a real disk.

## Limits

- The application does not implement installer variants that the product
  repositories do not publish.
- Offline ISOs and unattended ISOs exist only where the installer repository
  provides them.
- Live-image updates require the same root size as the installed image; the
  application records the layout but does not provide a separate update flow.
- Raw ISO writing is a full-device overwrite. There is no recovery after an
  interrupted write other than rewriting the device.
- The AppImage is per architecture, is larger than the Nix run package, and
  needs either unprivileged user namespaces or the `proot` fallback. If a
  hardened kernel blocks both, a rootless process cannot map `/nix/store`; the
  application reports that condition rather than requiring host Nix.
- The AppImage still depends on a working polkit agent for writes.
- No network access is needed for writing. Building installer ISOs and remote
  flakes needs the same network access as the underlying tools.
