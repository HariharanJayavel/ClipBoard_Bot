import logging
from logging.handlers import RotatingFileHandler
from config import LOG_FILE

def setup_logging() -> None:
    """
    Configure rotating file handler and console logging.
    Max log size: 10 MB, up to 5 backups.
    """
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # File Handler
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    # Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # Add handlers (if not already added)
    if not logger.handlers:
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
