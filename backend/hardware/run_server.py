"""Run the hardware server on its own, to test the ESP32 connection.

From the project root:
    python -m backend.hardware.run_server

Then type any text and press Enter to send it to the ESP32 ("display" message).
Type  exit  to quit.
"""

import asyncio
import contextlib
import logging

from . import protocol
from .server import HardwareServer


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    audio_bytes = 0
    last_report = 0

    async def on_message(data: dict) -> None:
        print(f"[ESP32] {data}")

    async def on_audio(chunk: bytes) -> None:
        nonlocal audio_bytes, last_report
        audio_bytes += len(chunk)
        one_second = protocol.AUDIO_SAMPLE_RATE * protocol.AUDIO_SAMPLE_WIDTH
        if audio_bytes - last_report >= one_second:
            last_report = audio_bytes
            print(f"[audio] received {audio_bytes / one_second:.0f} s of audio so far")

    server = HardwareServer(on_message=on_message, on_audio=on_audio)
    server_task = asyncio.create_task(server.run())

    print("Type a message to send to the ESP32, or 'exit' to quit.")
    try:
        while True:
            try:
                text = await asyncio.to_thread(input, "> ")
            except EOFError:
                break
            text = text.strip()
            if text.lower() == "exit":
                break
            if text:
                sent = await server.send(protocol.DISPLAY, text=text)
                print("sent" if sent else "no ESP32 connected")
    finally:
        server_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await server_task


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
