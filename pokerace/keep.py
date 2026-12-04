"""PokeRace: a room's state as JSON can keep it, for the relay's file across restarts (server.py).

JSON has no sets, tuples, keys that are not text, nor classes: kept() marks them ({"__s": [...]},
{"__t": [...]}, {"__d": [[key, value], ...]}, {"__c": class name, its fields...}) and restored()
makes them again. Only the classes it is given are made again, with the fields they have now (a
field added since takes its default, one gone is dropped).
"""
from __future__ import annotations

import dataclasses


def kept(value):
    """`value` with what JSON cannot hold marked."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {"__c": type(value).__name__, **{f.name: kept(getattr(value, f.name)) for f in dataclasses.fields(value)}}
    if isinstance(value, dict):
        if all(isinstance(k, str) and not k.startswith("__") for k in value):
            return {k: kept(v) for k, v in value.items()}
        return {"__d": [[kept(k), kept(v)] for k, v in value.items()]}
    if isinstance(value, (set, frozenset)):
        return {"__s": [kept(v) for v in value]}
    if isinstance(value, tuple):
        return {"__t": [kept(v) for v in value]}
    if isinstance(value, list):
        return [kept(v) for v in value]
    return value


def restored(value, classes: dict):
    """`value` as kept() left it (read back from JSON) made again; `classes`: name -> class, the
    only ones it may make (another is a ValueError)."""
    if isinstance(value, list):
        return [restored(v, classes) for v in value]
    if not isinstance(value, dict):
        return value
    if "__c" in value:
        cls = classes.get(value["__c"])
        if cls is None:
            raise ValueError("no such class: %r" % value["__c"])
        names = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: restored(v, classes) for k, v in value.items() if k in names})
    if "__d" in value:
        return {restored(k, classes): restored(v, classes) for k, v in value["__d"]}
    if "__s" in value:
        return {restored(v, classes) for v in value["__s"]}
    if "__t" in value:
        return tuple(restored(v, classes) for v in value["__t"])
    return {k: restored(v, classes) for k, v in value.items()}
