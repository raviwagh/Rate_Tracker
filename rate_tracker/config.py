# configuration constants
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_FILE = str(BASE_DIR / "agri_data.db")
LOG_FILE = str(BASE_DIR / "rate_tracker_log.txt")

CURRENCY_SYMBOL = "₹"
RATE_COLUMN_NAME = "Rate"
DATE_FORMAT = "%Y-%m-%d"
UI_DATE_FORMAT = "dd/mm/yyyy"

EXPIRY_ALERT_DAYS = 60
EXPIRY_IMMINENT_DAYS = 30