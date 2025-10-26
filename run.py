"""
Top-level entry point. Keeps side-effects minimal.
"""
from rate_tracker.logging_setup import setup_logging
from rate_tracker.datastore import DataStore
from rate_tracker.ui.app import start_ui
from rate_tracker.config import DB_FILE

def main():
    setup_logging()
    ds = DataStore(DB_FILE)
    # Optionally do migrations here: ds.migrate_from_csvs_if_needed(...)
    start_ui(ds)

if __name__ == "__main__":
    main()