"""A fake ESP32 for testing the backend WITHOUT any hardware.

Terminal 1:  python -m backend.hardware.run_server
Terminal 2:  python -m backend.hardware.fake_device
             python -m backend.hardware.fake_device --audio     (also sends a test tone)
"""

import argparse
import asyncio
import math
import random
import struct

from websockets.asyncio.client import connect

from . import protocol


def tone_chunk(start_sample: int, samples: int = 320, freq: float = 440.0) -> bytes:
    """20 ms of a sine wave: 16 kHz, 16-bit, mono (the real audio format)."""
    values = []
    for i in range(start_sample, start_sample + samples):
        value = int(8000 * math.sin(2 * math.pi * freq * i / protocol.AUDIO_SAMPLE_RATE))
        values.append(value)
    return struct.pack(f"<{samples}h", *values)


async def run(url: str, send_audio: bool) -> None:
    async with connect(url) as ws:
        print(f"[fake ESP32] connected to {url}")
        await ws.send(protocol.build_message(
            protocol.HELLO, device="fake-esp32", firmware="simulator", psram=0))

        async def receiver() -> None:
            async for message in ws:
                print(f"[laptop -> ESP32] {message}")

        async def heartbeat() -> None:
            uptime = 0
            while True:
                await asyncio.sleep(2)
                uptime += 2000
                await ws.send(protocol.build_message(protocol.HEARTBEAT, uptime_ms=uptime))

        async def fake_sensor() -> None:
            while True:
                await asyncio.sleep(5)
                await ws.send(protocol.build_message(
                    protocol.SENSOR, name="pir", value=random.choice([0, 1])))

        async def audio() -> None:
            sample = 0
            for _ in range(250):  # 250 chunks x 20 ms = 5 seconds
                await ws.send(tone_chunk(sample))
                sample += 320
                await asyncio.sleep(0.02)
            print("[fake ESP32] finished sending test audio")

        tasks = [asyncio.create_task(c()) for c in (receiver, heartbeat, fake_sensor)]
        if send_audio:
            tasks.append(asyncio.create_task(audio()))

        # stop everything as soon as the connection ends
        await asyncio.wait({tasks[0]}, return_when=asyncio.FIRST_COMPLETED)
        for task in tasks:
            task.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fake MILO ESP32")
    parser.add_argument("--url", default=f"ws://localhost:{protocol.PORT}")
    parser.add_argument("--audio", action="store_true", help="send 5 seconds of test tone")
    args = parser.parse_args()
    try:
        asyncio.run(run(args.url, args.audio))
    except KeyboardInterrupt:
        pass
    except OSError:
        print("Could not connect. Is run_server.py running?")
