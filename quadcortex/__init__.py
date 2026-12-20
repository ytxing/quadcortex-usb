"""Public Python interface for local Quad Cortex USB control."""

from .client import QuadCortex, connect, connected_devices
from .catalog import DeviceCatalog
from qc_mcp.transport import QCError
from qc_extended import encode_value, parameter_index, resolve_model

__all__ = [
    "QuadCortex", "DeviceCatalog", "QCError", "connect", "connected_devices",
    "encode_value", "parameter_index", "resolve_model",
]
__version__ = "0.1.0"
