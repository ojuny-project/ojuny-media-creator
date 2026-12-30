from dataclasses import dataclass

UNATTENDED_DEFAULTS = {
    "mode": "bundled",
    "disk": "auto",
    "firmware": "auto",
    "host": "ojuny",
    "username": "user",
    "fullName": "Primary account",
    "hashedPassword": None,
    "sshKeys": [],
    "shell": "",
    "timezone": "UTC",
    "locale": "en_US.UTF-8",
    "keymap": "us",
    "swapSize": "0",
    "encryption": {"enable": False, "passphrase": None},
    "home": {
        "mode": "none",
        "disk": None,
        "partition": None,
        "filesystem": "ext4",
        "encrypt": False,
        "passphrase": None,
    },
    "cloneRelative": "repos/nix-flake",
    "stateVersion": "26.11",
    "templateBranch": "",
    "confirmSeconds": 10,
    "finalAction": "reboot",
}


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    kind: str = "text"
    choices: tuple[str, ...] = ()
    group: str = "General"
    secret: bool = False


UNATTENDED_FIELDS = (
    FieldSpec("mode", "Template mode", "choice", ("bundled", "custom"), "Template"),
    FieldSpec("template", "Template repository", "text", group="Template"),
    FieldSpec("templateBranch", "Template branch", "text", group="Template"),
    FieldSpec("disk", "Target disk", "text", group="Target"),
    FieldSpec("firmware", "Firmware", "choice", ("auto", "efi", "bios"), "Target"),
    FieldSpec("host", "Host name", "text", group="Target"),
    FieldSpec("username", "Account name", "text", group="Account"),
    FieldSpec("fullName", "Full name", "text", group="Account"),
    FieldSpec("password", "Account password", "password", group="Account", secret=True),
    FieldSpec("sshKeys", "SSH public keys", "lines", group="Account"),
    FieldSpec("shell", "Shell", "choice", ("", "zsh", "bash", "fish"), "Account"),
    FieldSpec("timezone", "Timezone", "text", group="Locale"),
    FieldSpec("locale", "Locale", "text", group="Locale"),
    FieldSpec("keymap", "Console keymap", "text", group="Locale"),
    FieldSpec("swapSize", "Swap size", "text", group="Storage"),
    FieldSpec("encryption.enable", "Encrypt root", "switch", group="Storage"),
    FieldSpec(
        "encryption.passphrase",
        "Root passphrase",
        "password",
        group="Storage",
        secret=True,
    ),
    FieldSpec(
        "home.mode",
        "Home drive mode",
        "choice",
        ("none", "reformat", "existing"),
        "Home",
    ),
    FieldSpec("home.disk", "Home disk", "text", group="Home"),
    FieldSpec("home.partition", "Home partition", "text", group="Home"),
    FieldSpec(
        "home.filesystem",
        "Home filesystem",
        "choice",
        ("ext4", "btrfs", "xfs", "f2fs"),
        "Home",
    ),
    FieldSpec("home.encrypt", "Encrypt home", "switch", group="Home"),
    FieldSpec(
        "home.passphrase",
        "Home passphrase",
        "password",
        group="Home",
        secret=True,
    ),
    FieldSpec("cloneRelative", "Template path in home", "text", group="Advanced"),
    FieldSpec("stateVersion", "State version", "text", group="Advanced"),
    FieldSpec("confirmSeconds", "Confirmation seconds", "int", group="Advanced"),
    FieldSpec(
        "finalAction",
        "Final action",
        "choice",
        ("reboot", "poweroff"),
        "Advanced",
    ),
)


def get_value(data, key):
    current = data
    for part in key.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def set_value(data, key, value):
    parts = key.split(".")
    current = data
    for part in parts[:-1]:
        current = current.setdefault(part, {})
    current[parts[-1]] = value


def default_unattended():
    import copy

    return copy.deepcopy(UNATTENDED_DEFAULTS)


def validate_unattended(settings):
    errors = {}
    if settings.get("mode") not in ("bundled", "custom"):
        errors["mode"] = "mode must be bundled or custom"
    if settings.get("firmware") not in ("auto", "efi", "bios"):
        errors["firmware"] = "firmware must be auto, efi or bios"
    if not str(settings.get("disk") or "").strip():
        errors["disk"] = "disk is required"
    if not str(settings.get("host") or "").strip():
        errors["host"] = "host is required"
    if not str(settings.get("username") or "").strip():
        errors["username"] = "username is required"
    if settings.get("shell") not in ("", "zsh", "bash", "fish"):
        errors["shell"] = "shell must be empty, zsh, bash or fish"
    home = settings.get("home") or {}
    if home.get("mode") not in ("none", "reformat", "existing"):
        errors["home.mode"] = "home mode must be none, reformat or existing"
    if home.get("mode") == "reformat" and not str(home.get("disk") or "").strip():
        errors["home.disk"] = "home disk is required when home mode is reformat"
    if home.get("mode") == "existing" and not str(home.get("partition") or "").strip():
        errors["home.partition"] = "home partition is required when home mode is existing"
    if home.get("filesystem") not in ("ext4", "btrfs", "xfs", "f2fs"):
        errors["home.filesystem"] = "unsupported home filesystem"
    encryption = settings.get("encryption") or {}
    if encryption.get("enable") and not encryption.get("passphrase"):
        errors["encryption.passphrase"] = "root encryption requires a passphrase"
    if (
        home.get("mode") != "none"
        and home.get("encrypt")
        and not home.get("passphrase")
        and not (encryption.get("enable") and encryption.get("passphrase"))
    ):
        errors["home.passphrase"] = (
            "home encryption requires a passphrase or an encrypted root passphrase"
        )
    if settings.get("finalAction") not in ("reboot", "poweroff"):
        errors["finalAction"] = "final action must be reboot or poweroff"
    try:
        if int(settings.get("confirmSeconds", 10)) < 0:
            errors["confirmSeconds"] = "confirmation seconds must not be negative"
    except (TypeError, ValueError):
        errors["confirmSeconds"] = "confirmation seconds must be an integer"
    return errors
