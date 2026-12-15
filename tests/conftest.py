"""Shared test setup. Runs before every test.

OFFLINE ON PURPOSE: unit tests must be fast, free and give the same answer every time. A test that
calls Groq or a real website can fail because the Wi-Fi dropped, costs quota, and its answer changes.
So every socket connection is blocked: if a test ever reaches for the network, it fails loudly
instead of quietly spending money. LLM replies and HTTP responses are faked (monkeypatch) instead.
"""

import socket

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("Network access in a unit test. Fake the call with monkeypatch instead.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
