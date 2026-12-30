import json
import os
import re
from dataclasses import dataclass

GIB = 1024**3
MIB = 1024**2
ESP_SIZE = 4 * GIB
EF02_SIZE = 1 * MIB
MIN_TOTAL = 16 * GIB
ROOT_FLOOR = 8 * GIB
HOME_FLOOR = 2 * GIB
UNITS = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4, "P": 1024**5}


class SizeError(ValueError):
    pass


def parse_size(value):
    if isinstance(value, int):
        return value
    text = str(value).strip().upper()
    if not text:
        raise SizeError("empty size")
    unit = ""
    if text[-1] in UNITS:
        unit = text[-1]
        text = text[:-1]
    if not text.isdigit():
        raise SizeError(f"invalid size: {value}")
    return int(text) * UNITS[unit]


def format_gib(value):
    return f"{(value + GIB - 1) // GIB}G"


def format_size(value):
    for unit, factor in (("G", GIB), ("M", MIB), ("K", 1024)):
        if value % factor == 0:
            return f"{value // factor}{unit}"
    return str(value)


@dataclass(frozen=True)
class Layout:
    total: int
    root: int
    home: int
    esp: int = ESP_SIZE
    ef02: int = EF02_SIZE
    home_partition: int = 4

    @property
    def image_size(self):
        return self.root + self.esp + self.ef02

    @property
    def image_size_gib(self):
        return format_gib(self.image_size)

    @property
    def required_size(self):
        image_file = parse_size(format_gib(self.image_size))
        return max(image_file, self.image_size + self.home)

    def settings(self):
        return {
            "size": format_gib(self.total),
            "rootSize": format_gib(self.root),
            "homeSize": format_gib(self.home),
            "espSize": format_size(self.esp),
            "ef02Size": format_size(self.ef02),
            "imageSize": format_gib(self.image_size),
        }

    def as_dict(self):
        return {
            "total": self.total,
            "root": self.root,
            "home": self.home,
            "esp": self.esp,
            "ef02": self.ef02,
            "home_partition": self.home_partition,
        }

    @classmethod
    def from_dict(cls, value):
        return cls(
            total=int(value["total"]),
            root=int(value["root"]),
            home=int(value["home"]),
            esp=int(value.get("esp", ESP_SIZE)),
            ef02=int(value.get("ef02", EF02_SIZE)),
            home_partition=int(value.get("home_partition", 4)),
        )


def compute_layout(size=None, root_size=None, home_size=None):
    if size is None:
        if root_size is None or home_size is None:
            raise SizeError("--size or both --root-size and --home-size are required")
        total = parse_size(root_size) + parse_size(home_size) + ESP_SIZE + EF02_SIZE
    else:
        total = parse_size(size)
        if total < MIN_TOTAL:
            raise SizeError(f"--size must be at least {format_gib(MIN_TOTAL)}")
        usable = total - ESP_SIZE - EF02_SIZE
        if root_size is not None and home_size is not None:
            root = parse_size(root_size)
            home = parse_size(home_size)
            if root + home > usable:
                raise SizeError("--root-size and --home-size exceed --size")
        elif root_size is not None:
            root = parse_size(root_size)
            home = usable - root
        elif home_size is not None:
            home = usable - parse_size(home_size)
        else:
            root = max(ROOT_FLOOR, usable // 2)
            root = parse_size(format_gib(root))
            home = usable - root
    if root < ROOT_FLOOR:
        raise SizeError(f"--root-size must be at least {format_gib(ROOT_FLOOR)}")
    if home < HOME_FLOOR:
        raise SizeError(f"--home-size must be at least {format_gib(HOME_FLOOR)}")
    if total < ESP_SIZE + EF02_SIZE + root + home:
        raise SizeError("the selected sizes exceed --size")
    return Layout(total=total, root=root, home=home)


def auto_layout(device_size):
    total = (int(device_size) // GIB) * GIB
    while total >= MIN_TOTAL:
        layout = compute_layout(total)
        if layout.required_size <= device_size:
            return layout
        total -= GIB
    raise SizeError("USB device is too small for a live image")


def normalize_template(value):
    if not value:
        return None
    if value.startswith(("github:", "git+", "path:", "file:", "flake:")):
        return value
    match = re.fullmatch(r"https?://github\.com/([^/]+)/([^/#?]+)/?", value)
    if match:
        owner, repo = match.group(1), match.group(2)
        if repo.endswith(".git"):
            repo = repo[:-4]
        return f"github:{owner}/{repo}"
    return value


def apply_branch(template, branch):
    if not branch:
        return template
    if not template:
        raise SizeError("--branch needs a template")
    if template.startswith(("github:", "gitlab:")):
        return f"{template.rstrip('/')}/{branch}"
    if template.startswith(("git+", "git://", "http://", "https://", "ssh://", "git@")):
        separator = "&" if "?" in template else "?"
        return f"{template}{separator}ref={branch}"
    raise SizeError(f"--branch does not apply to the template reference {template!r}")


LIVEIMG_FIELDS = (
    ("template", "Template", "text", ""),
    ("branch", "Template branch", "text", ""),
    ("username", "Account name", "text", "user"),
    ("fullname", "Full name", "text", "Primary account"),
    ("password", "Password", "password", ""),
    ("hostname", "Host name", "text", "ojuny"),
    ("size", "Total size", "text", "32G"),
    ("rootSize", "Root size", "text", ""),
    ("homeSize", "Home size", "text", ""),
    ("autoDevice", "Auto-size USB device", "text", ""),
)


def build_live_image_config(values):
    config = {key: values.get(key, default) for key, _, _, default in LIVEIMG_FIELDS}
    config["template"] = normalize_template(config.get("template") or None)
    config["branch"] = config.get("branch") or None
    config["password"] = config.get("password") or None
    return config


def validate_live_image_config(config):
    errors = {}
    template = config.get("template")
    branch = config.get("branch")
    if branch and not template:
        errors["branch"] = "a branch requires a template"
    if not template and not str(config.get("username") or "").strip():
        errors["username"] = "the builtin template needs an account name"
    if not template and not config.get("password"):
        errors["password"] = "the builtin template needs a password"
    if not str(config.get("hostname") or "").strip():
        errors["hostname"] = "hostname is required"
    try:
        layout = compute_layout(
            config.get("size") or None,
            config.get("rootSize") or None,
            config.get("homeSize") or None,
        )
    except SizeError as error:
        errors["size"] = str(error)
    return errors


def layout_from_config(config):
    return compute_layout(
        config.get("size") or None,
        config.get("rootSize") or None,
        config.get("homeSize") or None,
    )


def write_live_settings_flake(root, layout):
    from pathlib import Path

    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    values = layout.settings()
    text = (
        "{\n"
        "  outputs = _: {\n"
        "    settings = {\n"
        f'      size = "{values["size"]}";\n'
        f'      rootSize = "{values["rootSize"]}";\n'
        f'      homeSize = "{values["homeSize"]}";\n'
        f'      espSize = "{values["espSize"]}";\n'
        f'      ef02Size = "{values["ef02Size"]}";\n'
        f'      imageSize = "{values["imageSize"]}";\n'
        "    };\n"
        "  };\n"
        "}\n"
    )
    path = directory / "flake.nix"
    path.write_text(text, encoding="utf-8")
    return directory
