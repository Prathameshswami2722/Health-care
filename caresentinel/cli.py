"""Local lifecycle commands."""

import argparse
import getpass
import os

from .store import Store, create_user, row, uid


def seed_demo(store, password):
    with store.transaction(write=True) as db:
        hospital = row(db, "SELECT id FROM hospitals WHERE name=? AND synthetic=1", ("CareSentinel Demo Hospital",))
        if hospital:
            return hospital["id"]
        key = uid()
        db.execute("INSERT INTO hospitals VALUES(?,?,1)", (key, "CareSentinel Demo Hospital"))
        for role in ("admin", "doctor", "nurse", "coordinator", "patient", "caregiver", "researcher"):
            create_user(db, key, f"demo.{role}", password, role)
        return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("migrate", "seed-demo"))
    parser.add_argument("--db", default=os.getenv("CARESENTINEL_DB", ".caresentinel/platform.db"))
    args = parser.parse_args()
    store = Store(args.db)
    store.migrate()
    if args.action == "seed-demo":
        password = os.getenv("CARESENTINEL_DEMO_PASSWORD") or getpass.getpass("Password for local demo accounts: ")
        seed_demo(store, password)
        print("Synthetic hospital available. Sign in as demo.admin, demo.doctor, demo.coordinator, or demo.patient.")


if __name__ == "__main__":
    main()
