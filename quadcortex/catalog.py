"""Device model and parameter catalog helpers."""

import json
from pathlib import Path
from importlib.resources import files

from qc_catalog import DATA, sync_official
from qc_extended import catalog, encode_value, parameter_index, resolve_model


class DeviceCatalog:
    """Search the active bundled/device model catalog without opening USB."""

    @staticmethod
    def search(query=None, category=None):
        return catalog.find(query=query, category=category)

    @staticmethod
    def categories():
        return catalog.categories()

    @staticmethod
    def official_devices(refresh=False):
        """Return the cached Neural DSP device list; refresh it only on request."""
        path = DATA / "official-devices.json"
        if refresh:
            return sync_official()
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        bundled = files("quadcortex").joinpath("data/official-devices.json")
        if bundled.is_file():
            return json.loads(bundled.read_text(encoding="utf-8"))
        raise RuntimeError("No official device list cached; call official_devices(refresh=True)")

    @staticmethod
    def device_matches():
        path = DATA / "device-mappings.json"
        if not path.exists():
            raise RuntimeError("No device mappings cached; connect the QC and refresh its model catalog first")
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def model(model):
        return resolve_model(model)

    @staticmethod
    def encode(model_id, parameter, value):
        index = parameter_index(model_id, parameter)
        return encode_value(model_id, index, value)
