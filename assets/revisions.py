"""Local SQLite snapshots for small asset sets. Immutable blobs and optimistic publication."""

import hashlib
import json
import sqlite3
from contextlib import closing


def affected(graph, changed):
    dirty = set(changed)
    done = set()
    busy = set()

    def visit(name):
        if name in busy:
            raise ValueError("cyclic shot dependency")
        if name in done or name not in graph:
            return
        busy.add(name)
        for dep in graph[name]:
            visit(dep)
            if dep in dirty:
                dirty.add(name)
        busy.remove(name)
        done.add(name)

    for name in graph:
        visit(name)
    return sorted(dirty.intersection(graph))


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def publish(db, expected, author, sources, graph):
    """Submit a complete snapshot with an expected head number. Keep the live DB on a local disk."""
    if not (
        type(expected) is int
        and expected >= 0
        and isinstance(author, str)
        and author.strip()
        and sources
        and graph
        and not sources.keys() & graph.keys()
    ):
        raise ValueError("invalid snapshot")
    if any(not isinstance(k, str) or not k.strip() for k in [*sources, *graph]) or any(
        not isinstance(v, bytes) or not v for v in sources.values()
    ):
        raise ValueError("named binary sources required")
    if any(
        not isinstance(deps, list)
        or not deps
        or any(d not in graph and d not in sources for d in deps)
        for deps in graph.values()
    ):
        raise ValueError("missing dependency")
    affected(graph, [])
    hashes = {k: _digest(v) for k, v in sources.items()}
    payload = json.dumps([hashes, graph], sort_keys=True)
    with closing(sqlite3.connect(db, timeout=10)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "CREATE TABLE IF NOT EXISTS blobs(id TEXT PRIMARY KEY, content BLOB NOT NULL)"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS snapshots(rev INTEGER PRIMARY KEY, author TEXT, payload TEXT, digest TEXT)"
        )
        head = con.execute("SELECT coalesce(max(rev),0) FROM snapshots").fetchone()[0]
        if head != expected:
            raise ValueError(f"stale edit, head is {head}")
        con.executemany(
            "INSERT OR IGNORE INTO blobs VALUES(?,?)",
            [(hashes[k], v) for k, v in sources.items()],
        )
        con.execute(
            "INSERT INTO snapshots VALUES(?,?,?,?)",
            (head + 1, author, payload, _digest(payload.encode())),
        )
        return head + 1


def read(db, rev):
    from pathlib import Path

    if type(rev) is not int or rev < 1 or not Path(db).is_file():
        raise ValueError("missing revision")
    with closing(
        sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    ) as con:
        row = con.execute(
            "SELECT payload,digest FROM snapshots WHERE rev=?", (rev,)
        ).fetchone()
        if not row or _digest(row[0].encode()) != row[1]:
            raise ValueError("missing or changed revision")
        hashes, graph = json.loads(row[0])
        sources = {}
        for name, key in hashes.items():
            blob = con.execute(
                "SELECT content FROM blobs WHERE id=?", (key,)
            ).fetchone()
            if not blob or _digest(blob[0]) != key:
                raise ValueError("missing or changed asset")
            sources[name] = blob[0]
        return sources, graph


def restore(db, expected, author, rev):
    return publish(db, expected, author, *read(db, rev))
