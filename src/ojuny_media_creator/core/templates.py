from dataclasses import dataclass


@dataclass(frozen=True)
class BaseTemplate:
    key: str
    name: str
    flake: str | None
    description: str
    available: bool = True
    unattended: bool = True
    liveimg: bool = False
    bundled: bool = False


TEMPLATES = (
    BaseTemplate(
        "mainline",
        "Mainline",
        "github:ojuny-project/ojuny-template",
        "Standard Ojuny desktop template for the mainline Ojuny installer and live images.",
        liveimg=True,
        bundled=True,
    ),
    BaseTemplate(
        "pro",
        "Pro",
        "github:ojuny-project/ojuny-pro-template",
        "Ojuny Pro desktop template. The template repository has draft scope only and no flake yet.",
        available=False,
        liveimg=True,
    ),
    BaseTemplate(
        "obunny",
        "Obunny",
        "github:ojuny-project/obunny-template",
        "Obunny desktop template. The template repository has no flake yet.",
        available=False,
        liveimg=True,
    ),
    BaseTemplate(
        "minimal",
        "Minimal",
        "github:ojuny-project/ojuny-minimal-template",
        "Console-only minimal Ojuny template for the minimal installer and unattended installs.",
    ),
    BaseTemplate(
        "console",
        "Console",
        "github:ojuny-project/ojuny-console-template",
        "Ojuny Console living-room template for the console installer and live images.",
        liveimg=True,
    ),
    BaseTemplate(
        "homeserver",
        "Home server",
        "github:ojuny-project/ojuny-home-server-template",
        "Ojuny home server template for server deployments.",
    ),
    BaseTemplate(
        "modular-server",
        "Modular server",
        "github:ojuny-project/ojuny-modular-server",
        "Ojuny modular server template for composable server deployments.",
    ),
    BaseTemplate(
        "fleet-controller",
        "Fleet controller",
        "github:ojuny-project/ojuny-fleet-controller",
        "Ojuny fleet controller template. The repository has draft scope only and no template yet.",
        available=False,
    ),
    BaseTemplate(
        "ci-server",
        "CI server",
        "github:ojuny-project/ojuny-ci-server",
        "Ojuny CI server template for build and cache infrastructure.",
    ),
    BaseTemplate(
        "pentest-server",
        "Pentest server",
        "github:ojuny-project/ojuny-pentest-server",
        "Ojuny pentest server template. The repository has draft scope only and no template yet.",
        available=False,
    ),
    BaseTemplate(
        "cluster",
        "Cluster",
        "github:ojuny-project/ojuny-cluster",
        "Ojuny cluster template for cluster nodes.",
    ),
    BaseTemplate(
        "custom",
        "Custom template",
        None,
        "Install or build from a custom Ojuny template flake repository.",
        liveimg=True,
    ),
)

TEMPLATES_BY_KEY = {template.key: template for template in TEMPLATES}


def get_template(key):
    return TEMPLATES_BY_KEY.get(key)


def templates_for_liveimg():
    return [template for template in TEMPLATES if template.liveimg]


def template_choices(liveimg=False):
    items = templates_for_liveimg() if liveimg else list(TEMPLATES)
    choices = []
    for template in items:
        label = template.name
        if not template.available:
            label += " (no template yet)"
        choices.append((label, template.key))
    return choices
