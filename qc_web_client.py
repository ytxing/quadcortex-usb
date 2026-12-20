"""Typed local SDK client for the single Grid Control device session."""

import base64
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from qc_mcp import protocol as P


def encode(value):
    if hasattr(value, 'SerializeToString'):
        return {'__qc_proto__': value.DESCRIPTOR.full_name,
                'data': base64.b64encode(value.SerializeToString()).decode()}
    if isinstance(value, bytes):
        return {'__qc_bytes__': base64.b64encode(value).decode()}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (tuple, list)):
        return [encode(item) for item in value]
    if isinstance(value, dict):
        return {key: encode(item) for key, item in value.items()}
    return value


def decode(value):
    if isinstance(value, list):
        return [decode(item) for item in value]
    if isinstance(value, dict):
        if '__qc_proto__' in value:
            cls = P._msg_class(P.pool().FindMessageTypeByName(value['__qc_proto__']))
            return cls.FromString(base64.b64decode(value['data']))
        if '__qc_bytes__' in value:
            return base64.b64decode(value['__qc_bytes__'])
        return {key: decode(item) for key, item in value.items()}
    return value


def request(path, payload=None, *, timeout=300):
    url = 'http://127.0.0.1:' + os.environ.get('QC_WEB_PORT', '8765') + path
    headers = {'Content-Type': 'application/json', 'X-QC-Web': '1'}
    req = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                  headers=headers)
    try:
        with urlopen(req, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as error:
        detail = json.load(error)
        raise RuntimeError(detail.get('error', str(error))) from error


class RemoteTransport:
    METHODS = {'require_setlist_position', 'get_setlist_position', 'recall_verified',
               'confirm_scene', 'read_state', 'add_block', 'delete_block', 'unassign_stomp'}

    def __init__(self, client):
        self.client = client

    def __getattr__(self, name):
        if name in self.METHODS:
            return lambda *args, **kwargs: self.client.call('transport.' + name, args, kwargs)
        metadata = self.client.metadata
        if name in metadata:
            return metadata[name]
        raise AttributeError(
            f'transport.{name} is not exposed by the Grid Control web backend; '
            'use a public ExtendedQuadCortex method, or disconnect Grid Control and '
            'call connect_extended(direct=True)')


class RemoteQuadCortex:
    def __init__(self, session):
        self.session = session['connected_at']
        self.metadata = self.call('metadata', (), {})
        P.set_version(self.metadata['protocol_version'])
        from qc_mcp import catalog
        catalog.load_from_bytes(self.call('model_repo', (), {}))
        self.transport = RemoteTransport(self)

    def call(self, method, args, kwargs):
        result = request('/api/sdk', {'method': method, 'args': encode(args),
                                     'kwargs': encode(kwargs), 'session': self.session})
        return decode(result['result'])

    def __getattr__(self, method):
        if method.startswith('_'):
            raise AttributeError(method)
        return lambda *args, **kwargs: self.call(method, args, kwargs)


def connected_backend(device_id=None):
    """Return an existing real-device session, or None when no backend is active."""
    try:
        session = request('/api/session', timeout=2)
    except URLError:
        return None
    if session.get('state') != 'connected' or session.get('mode') != 'device':
        return None
    if device_id is not None and session['device']['device_id'] != device_id:
        raise RuntimeError('The Web backend is connected to another device')
    return RemoteQuadCortex(session)
