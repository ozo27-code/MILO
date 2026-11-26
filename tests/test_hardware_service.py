"""Test the background hardware service with a fake ESP32 client."""

import time

from websockets.sync.client import connect

from backend.hardware import protocol
from backend.hardware.service import HardwareService


def test_service_talks_to_a_device():
    service = HardwareService("127.0.0.1", 8798)
    assert service.start()
    try:
        assert service.summary() == "not connected (waiting)"
        assert not service.send_display("nobody there")

        with connect("ws://127.0.0.1:8798") as ws:
            ws.send(protocol.build_message(protocol.HELLO, device="test", firmware="0"))
            assert protocol.parse_message(ws.recv(timeout=2))["type"] == protocol.WELCOME
            ws.send(protocol.build_message(protocol.SENSOR, name="pir", value=1))
            time.sleep(0.3)

            assert service.connected
            assert service.sensors == {"pir": 1}
            assert service.send_display("hi")
            shown = protocol.parse_message(ws.recv(timeout=2))
            assert shown == {"type": "display", "text": "hi"}

        time.sleep(0.3)
        assert not service.connected
    finally:
        service.stop()


def test_port_already_in_use():
    first = HardwareService("127.0.0.1", 8797)
    second = HardwareService("127.0.0.1", 8797)
    assert first.start()
    try:
        assert not second.start()
        assert second.error
    finally:
        first.stop()
        second.stop()
