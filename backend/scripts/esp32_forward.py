"""TCP forwarder on the Mac so the api container reaches the maket's ESP32 on the hotspot.

Docker Desktop cannot reach the phone hotspot's LAN; the Mac can. Run on the Mac (stdlib only):
    python3 backend/scripts/esp32_forward.py --target 172.20.10.2:80 --port 8081
with ESP32_URL=http://host.docker.internal:8081 in .env.
"""

import argparse
import asyncio
import contextlib


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()
        with contextlib.suppress(ConnectionError, OSError):
            await writer.wait_closed()


def handler(host: str, port: int, timeout_s: float):
    async def handle(client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
        try:
            esp_r, esp_w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout_s)
        except (OSError, asyncio.TimeoutError) as exc:  # noqa: UP041 (python3.9 on the Mac)
            print(f"ESP32 {host}:{port} unreachable: {exc!r}", flush=True)
            client_w.close()
            return
        await asyncio.gather(pipe(client_r, esp_w), pipe(esp_r, client_w))

    return handle


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", default="172.20.10.2:80", help="ESP32 host:port")
    parser.add_argument("--port", type=int, default=8081, help="local port")
    parser.add_argument("--timeout", type=float, default=3.0, help="connect timeout (s)")
    args = parser.parse_args()
    host, _, port = args.target.rpartition(":")
    server = await asyncio.start_server(
        handler(host, int(port), args.timeout), "0.0.0.0", args.port
    )
    print(f"0.0.0.0:{args.port} -> {host}:{port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
