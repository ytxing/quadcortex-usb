"""Context-managed Quad Cortex session and direct-control client."""

from contextlib import contextmanager

from qc_extended import ExtendedQuadCortex, backend, connect_extended

QuadCortex = ExtendedQuadCortex


@contextmanager
def connect(device_id=None):
    """Reuse Grid Control’s active device session or open USB HID directly.

    When multiple devices are connected, pass ``device_id`` from
    :func:`connected_devices`. The session owner holds the USB
    lock. Context exit closes only a directly opened connection.
    On Windows shared access beside Cortex Control requires that the selected QC
    be the only connected unit; with multiple units the app must release HID.
    """
    with connect_extended(device_id) as client:
        yield client


def connected_devices():
    """Return directly connected Quad Cortex device IDs and names."""
    return backend.list_devices()
