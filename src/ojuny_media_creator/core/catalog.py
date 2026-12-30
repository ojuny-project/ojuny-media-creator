from dataclasses import dataclass


@dataclass(frozen=True)
class Variant:
    key: str
    label: str
    attended: str | None
    unattended: str | None
    description: str = ""


@dataclass(frozen=True)
class Product:
    key: str
    name: str
    flake: str
    variants: dict[str, Variant]
    unattended_schema: str | None = None
    description: str = ""


OJUNY_VARIANTS = {
    "normal": Variant(
        "normal",
        "Normal",
        "ojuny-iso",
        "unattended-iso",
        "Online installer ISO. Downloads packages during installation; smallest image to build and transfer.",
    ),
    "discovery": Variant(
        "discovery",
        "Discovery",
        "ojuny-iso-discovery",
        "unattended-iso-discovery",
        "Installer ISO using local Ojuny LAN cache discovery. Finds nearby cache peers and falls back to cache.nixos.org.",
    ),
    "offline": Variant(
        "offline",
        "Offline",
        "ojuny-iso-offline",
        "unattended-iso-offline",
        "Full-system offline installer ISO. Carries the default target closure and locked template inputs; larger image.",
    ),
}

MINIMAL_VARIANTS = {
    "normal": Variant(
        "normal",
        "Normal",
        "ojuny-minimal-iso",
        None,
        "Online console installer ISO with the terminal installer flow.",
    ),
    "discovery": Variant(
        "discovery",
        "Discovery",
        "ojuny-minimal-iso-discovery",
        None,
        "Console installer ISO using local LAN cache discovery.",
    ),
}

CATALOG = (
    Product(
        "ojuny",
        "Ojuny",
        "github:ojuny-project/ojuny-installer",
        OJUNY_VARIANTS,
        "ojuny",
        "Mainline Ojuny desktop template and Calamares installer. Builds attended or unattended installation media for the standard Ojuny template.",
    ),
    Product(
        "minimal",
        "Minimal",
        "github:ojuny-project/ojuny-minimal-installer",
        MINIMAL_VARIANTS,
        None,
        "Console-only Ojuny minimal installer for x86_64. Supports online and discovery installs; no desktop or offline variant.",
    ),
    Product(
        "pro",
        "Pro",
        "github:ojuny-project/ojuny-pro-installer",
        {},
        None,
        "Ojuny Pro installer. The Pro installer repository currently contains draft scope and publishes no flake outputs.",
    ),
    Product(
        "console",
        "Console",
        "github:ojuny-project/ojuny-console-installer",
        {},
        None,
        "Ojuny Console installer for living-room systems. The Console installer repository currently contains draft scope and publishes no flake outputs.",
    ),
    Product(
        "obunny",
        "Obunny",
        "github:ojuny-project/obunny-installer",
        {},
        None,
        "Obunny installer media. The Obunny installer repository currently publishes no flake outputs.",
    ),
)

PRODUCTS_BY_KEY = {product.key: product for product in CATALOG}


def get_product(key):
    return PRODUCTS_BY_KEY[key]


def variants_for(product, mode, available_attrs=None):
    if mode not in ("attended", "unattended"):
        raise ValueError(f"unknown install mode: {mode}")
    result = []
    for variant in product.variants.values():
        attribute = getattr(variant, mode)
        if attribute is None:
            continue
        if available_attrs is not None and attribute not in available_attrs:
            continue
        result.append(variant)
    return result


def selected_attribute(product, variant, mode):
    attribute = getattr(variant, mode)
    if attribute is None:
        raise ValueError(f"{product.name} has no {mode} {variant.label} installer")
    return attribute
