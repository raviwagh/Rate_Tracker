import pandas as pd
from .config import DATE_FORMAT

def to_sql_date(value):
    """Convert pandas/Tk date to canonical YYYY-MM-DD string or None."""
    try:
        return pd.to_datetime(value, errors='coerce').strftime(DATE_FORMAT)
    except Exception:
        return None