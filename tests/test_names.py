from importsentry.names import is_valid_pypi_name, normalize_pypi


def test_normalize_merges_separators_and_case():
    assert normalize_pypi("Py_YAML") == "py-yaml"
    assert normalize_pypi("zope.interface") == "zope-interface"
    assert normalize_pypi("  Requests ") == "requests"


def test_invalid_names_are_rejected():
    assert is_valid_pypi_name("requests")
    assert not is_valid_pypi_name("-bad")
    assert not is_valid_pypi_name("has space")
    assert not is_valid_pypi_name("")
