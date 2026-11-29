"""WebSocket server that the ESP32-S3 connects to.

- Text frames  = JSON messages (see protocol.py)
- Binary frames = raw audio from the microphone (16 kHz, 16-bit, mono)

Only ONE device (the MILO ESP32) is supported at a time.
"""

import logging
from typing import Awaitable, Callable, Optional

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from . import protocol

logger = logging.getLogger("milo.hardware")

MessageCallback = Callable[[dict], Awaitable[None]]
AudioCallback = Callable[[bytes], Awaitable[None]]


class HardwareServer:
    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = protocol.PORT,
        on_message: Optional[MessageCallback] = None,
        on_audio: Optional[AudioCallback] = None,
    ):
        self.host = host
        self.port = port
        self.on_message = on_message  # called for every JSON message from the ESP32
        self.on_audio = on_audio      # called for every audio chunk from the ESP32
        self._device: Optional[ServerConnection] = None

    @property
    def connected(self) -> bool:
        return self._device is not None

    async def send(self, msg_type: str, **fields) -> bool:
        """Send a JSON message to the ESP32. Returns False if it is not connected."""
        if self._device is None:
            return False
        try:
            await self._device.send(protocol.build_message(msg_type, **fields))
            return True
        except ConnectionClosed:
            return False

    async def send_audio(self, pcm_bytes: bytes) -> bool:
        """Send raw 16kHz 16-bit mono PCM bytes to the ESP32."""
        if self._device is None:
            return False
        try:
            await self._device.send(pcm_bytes)
            return True
        except ConnectionClosed:
            return False

    async def _handler(self, websocket: ServerConnection) -> None:
        # If the ESP32 rebooted, the old connection may still look alive.
        # The new connection always wins.
        if self._device is not None:
            await self._device.close(1000, "replaced by a new connection")
        self._device = websocket
        logger.info("ESP32 connected from %s", websocket.remote_address)

        try:
            async for message in websocket:
                if isinstance(message, bytes):
                    if self.on_audio:
                        await self.on_audio(message)
                    continue

                try:
                    data = protocol.parse_message(message)
                except ValueError as error:
                    logger.warning("Ignoring invalid message: %s", error)
                    continue

                if data["type"] == protocol.HELLO:
                    await self.send(protocol.WELCOME, server="milo-backend")
                if self.on_message:
                    await self.on_message(data)
        except ConnectionClosed:
            pass
        finally:
            if self._device is websocket:
                self._device = None
            logger.info("ESP32 disconnected")

    async def run(self) -> None:
        """Start listening. Runs until cancelled."""
        async with serve(self._handler, self.host, self.port) as server:
            logger.info("Hardware server listening on ws://%s:%d", self.host, self.port)
            await server.serve_forever()