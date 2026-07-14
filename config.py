import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)

# File paths
KNOWLEDGE_FILE = DATA_DIR / "f.txt"
CACHE_FILE = DATA_DIR / "cache.json"
LOG_FILE = LOGS_DIR / "app.log"

# Application Configuration
POLLING_INTERVAL = float(os.getenv("POLLING_INTERVAL", "0.5"))
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "85.0"))

# API Configuration
OPENROUTER_URL = os.getenv("OPENROUTER_URL", "https://openrouter.ai/api/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "google/gemma-4-31b-it")
API_KEY = os.getenv("OPENROUTER_API_KEY", "")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))
TOP_P = float(os.getenv("TOP_P", "0.9"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))

if not API_KEY:
    print("Warning: OPENROUTER_API_KEY is not set in the environment variables.")
