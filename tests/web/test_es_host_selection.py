import sys
from pathlib import Path
from types import ModuleType

import pytest

from web.settings.configuration import PendingAPIConfigModule, load_configuration

ALTERNATE_HOST = "http://alternate:9200"
SHARED_HOST = "http://shared:9200"
LOCAL_HOST = "http://localhost:9200"
CONFIG_DIR = Path(__file__).resolve().parents[2] / "config_web"


@pytest.mark.parametrize(
    "environment, shared_host",
    [
        ("dev", SHARED_HOST),
        ("ci", SHARED_HOST),
        (None, None),
    ],
)
def test_api_without_alternate_host_uses_standard_host(monkeypatch, environment, shared_host):
    monkeypatch.delenv("PENDING_API_ENV", raising=False)
    monkeypatch.delenv("ES_HOST", raising=False)
    if environment is not None:
        monkeypatch.setenv("PENDING_API_ENV", environment)
    if shared_host is not None:
        monkeypatch.setenv("ES_HOST", shared_host)
    monkeypatch.setenv("ALT_ES_HOST", ALTERNATE_HOST)

    other = ModuleType("other_api")
    other.ES_HOST = "http://localhost:9200"
    assert PendingAPIConfigModule(other).ES_HOST == (shared_host or other.ES_HOST)


@pytest.mark.parametrize(
    "api, doc_type, expected_index",
    [
        ("hpo", "phenotype", "pending-hpo"),
        ("ncit", "node", "pending-ncit"),
        ("annotator_extra", "node", "pending-annotator_extra"),
    ],
)
@pytest.mark.parametrize(
    "environment, supplied_alt_host, expected_host",
    [
        ("dev", ALTERNATE_HOST, LOCAL_HOST),
        (None, None, LOCAL_HOST),
        ("ci", ALTERNATE_HOST, ALTERNATE_HOST),
        ("test", ALTERNATE_HOST, ALTERNATE_HOST),
        ("prod", ALTERNATE_HOST, ALTERNATE_HOST),
        (None, ALTERNATE_HOST, ALTERNATE_HOST),
        (None, SHARED_HOST, SHARED_HOST),
    ],
)
def test_selects_host_with_the_same_index(
    monkeypatch, api, doc_type, expected_index, environment, supplied_alt_host, expected_host
):
    if environment is None:
        monkeypatch.delenv("PENDING_API_ENV", raising=False)
    else:
        monkeypatch.setenv("PENDING_API_ENV", environment)
    if supplied_alt_host is None:
        monkeypatch.delenv("ALT_ES_HOST", raising=False)
    else:
        monkeypatch.setenv("ALT_ES_HOST", supplied_alt_host)
    monkeypatch.setenv("ES_HOST", SHARED_HOST)

    config_path = CONFIG_DIR / f"{api}.py"
    config = load_configuration(str(config_path))

    assert config.ES_HOST == expected_host
    assert config.ES_INDEX == expected_index
    assert config.ES_INDICES == {doc_type: expected_index}


def test_loads_hpo_file_without_importing_config_package(monkeypatch):
    """Load HPO routing without initializing the other API configurations."""
    monkeypatch.setitem(sys.modules, "config_web", None)
    monkeypatch.delenv("PENDING_API_ENV", raising=False)
    monkeypatch.setenv("ES_HOST", SHARED_HOST)
    monkeypatch.setenv("ALT_ES_HOST", ALTERNATE_HOST)

    config = load_configuration(str(CONFIG_DIR / "hpo.py"))

    assert config.ES_HOST == ALTERNATE_HOST


@pytest.mark.parametrize("allowed_apis, expected_host", [(["hpo"], ALTERNATE_HOST), ([], SHARED_HOST)])
@pytest.mark.parametrize("source", ["config_web", "config_web.hpo", str(CONFIG_DIR / "hpo.py")])
def test_package_allowlist_controls_alternate_host(monkeypatch, allowed_apis, expected_host, source):
    import config_web

    monkeypatch.delenv("PENDING_API_ENV", raising=False)
    monkeypatch.setenv("ES_HOST", SHARED_HOST)
    monkeypatch.setenv("ALT_ES_HOST", ALTERNATE_HOST)
    monkeypatch.setattr(config_web, "USE_ALT_ES_HOST", allowed_apis)

    config = load_configuration(source)
    if source == "config_web":
        config = next(module for module in config.modules if module.API_PREFIX == "hpo")

    assert config.ES_HOST == expected_host
