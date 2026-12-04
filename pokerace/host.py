"""One command for anyone who hosts a PokeRace for their friends (README.md):

    python pokerace/host.py [the relay's options, e.g. --host tailscale]
    python pokerace/host.py amis [friends.py's options, e.g. --game IRE]

The race's password and the organiser's key are drawn once, at the first run, and kept in
pokerace/hote.cfg (never committed: .gitignore), so the relay and the friends' download always
agree. POKERACE_PASSWORD or POKERACE_ADMIN_KEY set in the environment win over the file.
"""
from __future__ import annotations

import asyncio
import os
import secrets
import sys
from pathlib import Path

SECRETS = Path(__file__).resolve().parent / "hote.cfg"
KEYS = ("POKERACE_PASSWORD", "POKERACE_ADMIN_KEY")
# (Lowercase letters and digits without look-alikes: a friend may have to type the password on the page.)
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
LENGTH = {"POKERACE_PASSWORD": 10, "POKERACE_ADMIN_KEY": 24}


def load(path: Path = SECRETS) -> dict:
    """The host's password and organiser's key: those of `path`, the missing ones drawn and written there."""
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in KEYS and value.strip():
                values[key.strip()] = value.strip()
    missing = [k for k in KEYS if k not in values]
    for key in missing:
        values[key] = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH[key]))
    if missing:
        path.write_text("# Made by pokerace/host.py: keep it to yourself (never in a commit, never online)\n"
                        + "".join(f"{k}={values[k]}\n" for k in KEYS), encoding="utf-8")
        if os.name == "posix":
            path.chmod(0o600)
    return values


def main(argv: list) -> None:
    for key, value in load().items():
        os.environ.setdefault(key, value)
    print(f"[pokerace] the players' password and the organiser's key: {SECRETS}", flush=True)
    if argv[:1] == ["amis"]:
        import friends
        sys.argv = ["friends.py", *argv[1:]]
        friends.main()
        return
    import server
    sys.argv = ["server.py", *argv]
    try:
        asyncio.run(server.main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
