from ojuny_media_creator.core.catalog import (
    CATALOG,
    PRODUCTS_BY_KEY,
    selected_attribute,
    variants_for,
)


def test_catalog_contains_products():
    assert [product.key for product in CATALOG] == [
        "ojuny",
        "minimal",
        "pro",
        "console",
        "obunny",
    ]


def test_ojuny_has_all_variants():
    product = PRODUCTS_BY_KEY["ojuny"]
    assert selected_attribute(product, product.variants["normal"], "attended") == "ojuny-iso"
    assert selected_attribute(product, product.variants["offline"], "unattended") == "unattended-iso-offline"


def test_minimal_has_no_unattended():
    product = PRODUCTS_BY_KEY["minimal"]
    assert [variant.key for variant in variants_for(product, "attended")] == ["normal", "discovery"]
    assert variants_for(product, "unattended") == []


def test_availability_filters_variants():
    product = PRODUCTS_BY_KEY["ojuny"]
    variants = variants_for(product, "attended", available_attrs=["ojuny-iso"])
    assert [variant.key for variant in variants] == ["normal"]
