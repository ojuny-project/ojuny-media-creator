from ojuny_media_creator.core.templates import (
    TEMPLATES,
    get_template,
    template_choices,
    templates_for_liveimg,
)


def test_template_catalog_contains_all_entries():
    keys = [template.key for template in TEMPLATES]
    assert keys == [
        "mainline",
        "pro",
        "obunny",
        "minimal",
        "console",
        "homeserver",
        "modular-server",
        "fleet-controller",
        "ci-server",
        "pentest-server",
        "cluster",
        "custom",
    ]


def test_unavailable_templates_are_marked():
    for key in ("pro", "obunny", "fleet-controller", "pentest-server"):
        assert get_template(key).available is False
    for key in ("mainline", "minimal", "console", "ci-server", "cluster"):
        assert get_template(key).available is True


def test_liveimg_only_lists_desktop_templates():
    keys = [template.key for template in templates_for_liveimg()]
    assert keys == ["mainline", "pro", "obunny", "console", "custom"]
    labels = {value: label for label, value in template_choices(liveimg=True)}
    assert labels["pro"] == "Pro (no template yet)"
    assert labels["obunny"] == "Obunny (no template yet)"
