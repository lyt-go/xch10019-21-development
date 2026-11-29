"""Durable module records.

Every write callback runs inside one ``BEGIN IMMEDIATE`` transaction.  The
transaction may span several modules: the first read of a module loads its
snapshot, and all snapshots touched by the callback are written together when
the callback returns.  This is what lets a publication validate a use order
and a revocation land on the same serialized boundary.
"""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # (connection, {module: records}) while a write transaction is active.
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, *modules):
        """Open a write transaction covering one or more modules.

        ``rows()`` lazily loads any additional module touched by the callback,
        so a service can validate against another module without juggling
        several connections (and therefore several transaction snapshots).
        """
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            loaded: dict[str, list[dict]] = {
                module: self.read(db, module) for module in modules
            }
            token = self.active.set((db, loaded))
            try:
                yield
                for module, records in loaded.items():
                    # 用 REPLACE 而不是 UPDATE：回执台账这类不随示例数据预置的
                    # 模块第一次写入时还没有行，UPDATE 会静默丢数据。
                    db.execute(
                        "INSERT OR REPLACE INTO modules VALUES (?,?)",
                        (module, json.dumps(records, ensure_ascii=False)),
                    )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        # 台账类模块只存在于运行期，不参与业务模块计数。
        return sorted(name for name in SEED_ROWS if not name.startswith("publication_"))

    def rows(self, module):
        active = self.active.get()
        if active:
            db, loaded = active
            if module not in loaded:
                loaded[module] = self.read(db, module)
            return loaded[module]
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row.get("id") == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                if key.startswith("publication_"):
                    continue
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
