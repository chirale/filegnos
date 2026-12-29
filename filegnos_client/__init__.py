"""Independent, standard-library client for Filegnos JSON-RPC API v1.

This package does not import the index, open SQLite, or read indexed files.
Each call opens one Unix stream connection and returns the RPC result.
"""

from .client import Client, ClientError, ConnectionError, ProtocolError, RemoteError

__all__ = ["Client", "ClientError", "ConnectionError", "ProtocolError", "RemoteError"]
