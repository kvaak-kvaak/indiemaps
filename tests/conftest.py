import socket

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never reach the network: fetching runs on GitHub Actions only (DECISIONS D1). Several
    tests pretend to be on Actions to get past actions_only(); this keeps them offline anyway."""
    def refuse(*args, **kwargs):
        raise OSError('network disabled in tests')
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    monkeypatch.setattr(socket, 'create_connection', refuse)
