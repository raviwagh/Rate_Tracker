import logging
from .config import LOG_FILE

def setup_logging(level=logging.INFO):
    logging.basicConfig(
        filename=LOG_FILE,
        level=level,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    )
    # Optionally attach console handler for development
    console = logging.StreamHandler()
    console.setLevel(level)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")
    console.setFormatter(formatter)
    logging.getLogger().addHandler(console)