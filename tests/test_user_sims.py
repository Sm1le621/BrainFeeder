"""Own simulations: package validation, version history, the server API and the guest storage."""

import json

import pytest

from brainfeeder import config
from brainfeeder.services import ServiceError, user_sims
from brainfeeder.services.simulations import ManifestError


def package(name="Test", **manifest) -> dict[str, str]:
    data = {
        "format": 1, "id": "test-sim", "name": name, "subject": "physics",
        "params": [{"id": "x", "label": "X", "type": "number", "min": 0, "max": 10, "default": 1}],
        "outputs": [{"id": "y", "label": "Y"}],
        "checks": [{"params": {"x": 2}, "after_s": 0.2, "expect": {"y": [4, 0.01]}}],
        **manifest,
    }
    return {"manifest.json": json.dumps(data), "index.html": "<html></html>"}


@pytest.mark.parametrize("path", ["../x.js", "/x.js", "a/../x.js", "C:/x.js", "a\\x.js", ".x.js", "_bf/x.js", "x.exe",
                                  "con.js", "a/nul.txt", "noext", "a/b/c/d/x.js", "x.js\n"])
def test_bad_paths(path):
    assert user_sims.path_problem(path)
    with pytest.raises(ManifestError):
        user_sims.check_files({**package(), path: "x"})
    with pytest.raises(ManifestError):
        user_sims.write_package(config.data_dir() / "never", {path: "x"})


def test_check_files():
    assert user_sims.check_files({**package(), "js/model.js": "1", "lib.min.js": "2"}).id == "test-sim"
    for files, problem in [
        ({}, "no files"),
        ({"index.html": "x"}, "manifest.json is missing"),
        ({"manifest.json": package()["manifest.json"]}, "index.html is missing"),
        ({**package(), "manifest.json": "{"}, "manifest.json:"),
        ({**package(), "a.js": "1", "A.js": "2"}, "letter case"),
        ({**package(), "a.js": "x" * (user_sims.MAX_PACKAGE_BYTES + 1)}, "larger than"),
        ({**package(), **{f"f{i}.js": "" for i in range(30)}}, "too many files"),
    ]:
        with pytest.raises(ManifestError) as err:
            user_sims.check_files(files)
        assert problem in str(err.value)


def test_write_and_read_round_trip(tmp_path):
    files = {**package("Тест"), "js/a.js": "let a = 1\r\n"}
    user_sims.write_package(tmp_path / "p", {"old.js": "x"})
    user_sims.write_package(tmp_path / "p", files)
    assert user_sims.read_package(tmp_path / "p") == files
    assert [p.name for p in tmp_path.iterdir()] == ["p"]


def exercise(api):
    """The same scenario for the server client and for the guest storage."""
    assert api.list_simulations() == []
    a = api.create_simulation(package("One"), 1, 1)
    assert (a.version, a.name, a.package_id, a.checks_passed) == (1, {"en": "One"}, "test-sim", 1)
    b = api.update_simulation(a.id, package("Two"), 0, 1)
    assert (b.id, b.version, b.name, b.checks_passed) == (a.id, 2, {"en": "Two"}, 0)
    assert api.update_simulation(a.id, package("Two"), 1, 1).version == 2   # the same files: no new version
    assert api.simulation_package(a.id) == package("Two")
    assert api.simulation_package(a.id, 1) == package("One")
    c = api.restore_simulation(a.id, 1)
    assert c.version == 3 and c.sha256 == a.sha256 == user_sims.package_hash(package("One"))
    versions = api.simulation_versions(a.id)
    assert [(v.number, v.restored_from) for v in versions] == [(3, 1), (2, None), (1, None)]
    assert versions[0].created_at is not None
    assert [s.id for s in api.list_simulations()] == [a.id]
    with pytest.raises(ServiceError) as err:
        api.create_simulation({"index.html": "x"}, 0, 0)
    assert err.value.code == "bad_package" and "manifest.json is missing" in err.value.detail
    with pytest.raises(ServiceError) as err:
        api.simulation_package(a.id, 99)
    assert err.value.code == "not_found"
    api.delete_simulation(a.id)
    assert api.list_simulations() == []
    with pytest.raises(ServiceError):
        api.simulation_package(a.id)


def test_guest_storage(tmp_path):
    from brainfeeder.local_backend import LocalApi

    exercise(LocalApi(tmp_path / "guest.db"))


def test_server_storage(live_server):
    from brainfeeder.api_client import ApiClient

    api = ApiClient(live_server)
    api.token, _ = api.register("sim_owner", "so@example.com", "password123")
    exercise(api)

    mine = api.create_simulation(package("Mine"), 1, 1)
    other = ApiClient(live_server)
    other.token, _ = other.register("sim_other", "sx@example.com", "password123")
    assert other.list_simulations() == []
    for call in (lambda: other.simulation_package(mine.id), lambda: other.simulation_versions(mine.id),
                 lambda: other.update_simulation(mine.id, package("Stolen"), 0, 0),
                 lambda: other.restore_simulation(mine.id, 1)):
        with pytest.raises(ServiceError) as err:
            call()
        assert err.value.code == "not_found"
    other.delete_simulation(mine.id)
    assert [s.name for s in api.list_simulations()] == [{"en": "Mine"}]


def test_old_versions_are_dropped(tmp_path, monkeypatch):
    from brainfeeder.local_backend import LocalApi

    monkeypatch.setattr(user_sims, "MAX_VERSIONS", 3)
    api = LocalApi(tmp_path / "guest.db")
    sim = api.create_simulation(package("v1"), 0, 0)
    for i in range(2, 6):
        api.update_simulation(sim.id, package(f"v{i}"), 0, 0)
    assert [v.number for v in api.simulation_versions(sim.id)] == [5, 4, 3]
