#!/usr/bin/env python3
"""A pretend player for trying the relay, the race page and a game's other-player view alone.

It joins a room and walks round a square of tiles on one map, saying where it is like a game
does, and prints what the relay tells it. Stand somewhere in the game, read your map and tile
from the relay's race page, and start it there: it walks beside you.

    python3 pokerace/fake_player.py --room RACE1 --name BOT --map 411 --x 172 --z 826
"""
import argparse
import asyncio
import json
import os

TILE = 16 * 4096  # one tile in the game's fixed point


async def walk(args) -> None:
    reader, writer = await asyncio.open_connection(args.host, args.port)
    hello = {"t": "hello", "v": 1, "room": args.room, "name": args.name, "game": args.game}
    if args.password:
        hello["key"] = args.password
    writer.write(json.dumps(hello).encode() + b"\n")
    if args.has is not None:
        # (What the pretend game says it can do: the pages then show only that.)
        caps = {"t": "caps", "kinds": [k for k in args.kinds.split(",") if k], "has": [h for h in args.has.split(",") if h]}
        writer.write(json.dumps(caps).encode() + b"\n")

    async def listen():
        while line := await reader.readline():
            print("<", line.decode().strip(), flush=True)

    listener = asyncio.create_task(listen())
    # Round a square: right, down, left, up (dir: 0 up, 1 down, 2 left, 3 right).
    path = [(1, 0, 3)] * args.side + [(0, 1, 1)] * args.side + [(-1, 0, 2)] * args.side + [(0, -1, 0)] * args.side
    x, z, step = args.x, args.z, 0
    try:
        while not listener.done():
            dx, dz, d = path[step % len(path)]
            # Eight in-between positions per tile, as a walk is drawn.
            for i in range(8):
                fx = (x * 16 + 8) * 4096 + dx * TILE * i // 8
                fz = (z * 16 + 8) * 4096 + dz * TILE * i // 8
                state = {"t": "state", "map": args.map, "x": x, "y": 0, "z": z, "fx": fx, "fy": args.fy, "fz": fz,
                         "dir": d, "gender": 1, "mode": 0, "field": 1}
                if args.mx is not None:
                    state["mx"] = args.mx
                writer.write(json.dumps(state).encode() + b"\n")
                await writer.drain()
                await asyncio.sleep(1 / 15)
            x, z, step = x + dx, z + dz, step + 1
    finally:
        listener.cancel()
        writer.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="A pretend PokeRace player")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4747)
    ap.add_argument("--room", default="RACE1")
    ap.add_argument("--name", default="BOT")
    ap.add_argument("--game", default="CPUE")
    ap.add_argument("--password", default=os.environ.get("POKERACE_PASSWORD"), help="the relay's, if it has one")
    ap.add_argument("--map", type=int, default=411)
    ap.add_argument("--x", type=int, default=172)
    ap.add_argument("--z", type=int, default=826)
    ap.add_argument("--mx", type=int, help="a Gen 5 game's map matrix (0: outdoors, on the grid; default: not sent)")
    ap.add_argument("--fy", type=int, default=0, help="height in the game's fixed point (copy it from the race page)")
    ap.add_argument("--side", type=int, default=4, help="tiles per side of the square")
    ap.add_argument("--has", help="what the pretend game says it can do, e.g. 'peers,badges' (games.FEATURES; default: says nothing)")
    ap.add_argument("--kinds", default="speed,invert,blackout,freeze", help="with --has: the wheel's effects it says it can do")
    try:
        asyncio.run(walk(ap.parse_args()))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
