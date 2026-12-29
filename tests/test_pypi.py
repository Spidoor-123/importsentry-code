import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from importsentry.registry.pypi import JSON_URL, SIMPLE_URL, PyPIClient, parse_pypi_json

FIXTURE = Path(__file__).parent / "fixtures" / "pypi" / "requests.json"  # recorded response


def test_parse_recorded_requests_response():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    meta = parse_pypi_json("requests", data, datetime.now(UTC))
    assert meta.exists is True
    assert meta.name == "requests"
    assert meta.first_release.year == 2011
    assert meta.n_releases > 100
    assert meta.owners  # at least one owner listed


@pytest.fixture
def client(tmp_path):
    return PyPIClient(cache_dir=tmp_path, backoff=0)  # no waiting in tests


@respx.mock
def test_missing_package_is_reported_as_not_existing(client):
    respx.get(JSON_URL.format(name="made-up-pkg")).mock(return_value=httpx.Response(404))
    meta = client.get_metadata("made_up_pkg")
    assert meta.exists is False
    assert meta.name == "made-up-pkg"


@respx.mock
def test_server_error_is_retried_then_succeeds(client):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    route = respx.get(JSON_URL.format(name="requests")).mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json=data)]
    )
    respx.get(SIMPLE_URL.format(name="requests")).mock(
        return_value=httpx.Response(200, json={"project-status": {"status": "active"}})
    )
    meta = client.get_metadata("requests")
    assert route.call_count == 2
    assert meta.exists is True
    assert meta.project_status == "active"


@respx.mock
def test_network_failure_means_could_not_verify(client):
    respx.get(JSON_URL.format(name="requests")).mock(side_effect=httpx.ConnectError("offline"))
    meta = client.get_metadata("requests")
    assert meta.exists is None  # never silently "exists" or "missing"
    assert "gave up" in meta.error


@respx.mock
def test_second_lookup_comes_from_cache(client):
    route = respx.get(JSON_URL.format(name="made-up-pkg")).mock(return_value=httpx.Response(404))
    client.get_metadata("made-up-pkg")
    client.get_metadata("made-up-pkg")
    assert route.call_count == 1


def test_invalid_name_makes_no_request(client):
    meta = client.get_metadata("has space")
    assert meta.exists is False
    assert meta.error == "not a valid PyPI name"
    