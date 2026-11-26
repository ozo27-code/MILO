"""Tests for the hardware protocol and server. Run from the project root:
    python -m pytest
"""

import asyncio

import pytest
from websockets.asyncio.client import connect

from backend.hardware import protocol
from backend.hardware.server import HardwareServer


def test_build_and_parse_roundtrip():
    raw = protocol.build_message(protocol.DISPLAY, text="Hello")
    assert protocol.parse_message(raw) == {"type": "display", "text": "Hello"}


def test_parse_rejects_invalid_messages():
    for bad in ["not json", "[1, 2, 3]", '{"no_type": true}']:
        with pytest.raises(ValueError):
            protocol.parse_message(bad)


def test_server_end_to_end():
    async def scenario():
        messages, audio = [], []

        async def on_message(data):
            messages.append(data)

        async def on_audio(chunk):
            audio.append(chunk)

        server = HardwareServer("127.0.0.1", 8799, on_message, on_audio)
        task = asyncio.create_task(server.run())
        await asyncio.sleep(0.3)

        async with connect("ws://127.0.0.1:8799") as ws:
            await ws.send(protocol.build_message(protocol.HELLO, device="test"))
            welcome = protocol.parse_message(await asyncio.wait_for(ws.recv(), 2))
            assert welcome["type"] == protocol.WELCOME

            await ws.send(b"\x00" * 640)
            await asyncio.sleep(0.2)
            assert await server.send(protocol.DISPLAY, text="hi")
            shown = protocol.parse_message(await asyncio.wait_for(ws.recv(), 2))
            assert shown == {"type": "display", "text": "hi"}

        await asyncio.sleep(0.2)
        assert not server.connected
        assert messages[0]["type"] == protocol.HELLO
        assert audio == [b"\x00" * 640]

        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())
