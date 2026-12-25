from types import SimpleNamespace

import pytest
from annetbox.v37 import models as v37_api_models
from annetbox.v41 import models as v41_api_models
from annetbox.v42 import models as v42_api_models

from annet.adapters.netbox.common import storage_base
from annet.adapters.netbox.common.query import NetboxQuery
from annet.adapters.netbox.common.storage_base import parse_glob
from annet.adapters.netbox.common.storage_opts import NetboxStorageOpts
from annet.adapters.netbox.v37 import storage as v37_storage
from annet.adapters.netbox.v41 import storage as v41_storage
from annet.adapters.netbox.v42 import storage as v42_storage


STORAGES = [
    pytest.param(v37_storage.NetboxStorageV37, "NetboxV37", id="v37"),
    pytest.param(v41_storage.NetboxStorageV41, "NetboxV41", id="v41"),
    pytest.param(v42_storage.NetboxStorageV42, "NetboxV42", id="v42"),
]


@pytest.mark.parametrize("storage_cls,client_name", STORAGES)
def test_storage_exposes_the_annetbox_client(storage_cls, client_name):
    storage = storage_cls(NetboxStorageOpts(url="http://localhost", token=""))

    assert type(storage.client).__name__ == client_name
    assert storage.client is storage.netbox.client


@pytest.mark.parametrize(
    "api_mod",
    [
        pytest.param(v37_api_models, id="v37"),
        pytest.param(v41_api_models, id="v41"),
        pytest.param(v42_api_models, id="v42"),
    ],
)
def test_netbox_device_site_remains_entity(api_mod):
    """Backward-compat: device.site stays an EntityWithSlug stub, not a full Site."""
    assert api_mod.Device.__annotations__["site"] is api_mod.EntityWithSlug


def test_parse_glob():
    assert parse_glob(True, NetboxQuery(["host"])) == {"name__ie": ["host"]}
    assert parse_glob(False, NetboxQuery(["host"])) == {"name__ic": ["host."]}
    assert parse_glob(True, NetboxQuery(["site:mysite"])) == {"site": ["mysite"]}
    assert parse_glob(True, NetboxQuery(["tag:mysite", "justhost"])) == {
        "name__ie": ["justhost"],
        "tag": ["mysite"],
    }
    with pytest.raises(Exception):
        parse_glob(True, NetboxQuery(["host:"]))
    with pytest.raises(Exception):
        parse_glob(True, NetboxQuery(["NONONO:param"]))


@pytest.fixture
def storage_with_unnamed_device(monkeypatch):
    storage = v42_storage.NetboxStorageV42(NetboxStorageOpts(url="http://localhost", token=""))
    devices = [
        SimpleNamespace(id=1, name="host.example.com"),
        SimpleNamespace(id=2, name=None),
    ]
    monkeypatch.setattr(storage.netbox, "list_devices", lambda query: devices)
    monkeypatch.setattr(storage_base, "make_device", lambda cls, device, storage: device)
    return storage


@pytest.mark.parametrize(
    "glob",
    [
        pytest.param("tag:mytag", id="tag"),
        pytest.param("host", id="hostname"),
    ],
)
def test_unnamed_device_is_not_resolved_by_query(storage_with_unnamed_device, glob):
    query = NetboxQuery([glob])

    assert storage_with_unnamed_device.resolve_object_ids_by_query(query) == [1]
    assert storage_with_unnamed_device.resolve_fdnds_by_query(query) == ["host.example.com"]


def test_skipped_unnamed_device_is_logged(storage_with_unnamed_device, caplog):
    storage_with_unnamed_device.resolve_object_ids_by_query(NetboxQuery(["tag:mytag"]))

    assert "Skipping NetBox device with id 2: it has no name" in caplog.messages


def test_unnamed_device_is_recorded_by_id_only():
    storage = v42_storage.NetboxStorageV42(NetboxStorageOpts(url="http://localhost", token=""))
    device = SimpleNamespace(id=2, name=None)

    storage._record_device(device)

    assert storage.get_device(2) is device
    assert not storage._name_devices
    assert not storage._short_name_devices
