import logging
from typing import Optional, Dict, Any
import config
from utils import load_json, save_json, normalize_text, timestamp

class CacheManager:
    """
    Manages the local cache JSON file.
    """
    def __init__(self) -> None:
        self.cache: Dict[str, Any] = {}
        self._load_cache()

    def _load_cache(self) -> None:
        """Load cache from disk."""
        logging.info("Loading cache...")
        self.cache = load_json(config.CACHE_FILE)
        logging.info(f"Loaded {len(self.cache)} entries from cache.")

    def get(self, question: str) -> Optional[str]:
        """
        Check if an exact/normalized question exists in cache.
        """
        if not question:
            return None
            
        q_norm = normalize_text(question)
        if q_norm in self.cache:
            logging.info("Cache hit!")
            return self.cache[q_norm]["answer"]
            
        logging.info("Cache miss.")
        return None

    def set(self, question: str, answer: str) -> None:
        """
        Store an answer in cache and save to disk.
        """
        if not question or not answer:
            return

        q_norm = normalize_text(question)
        self.cache[q_norm] = {
            "answer": answer,
            "timestamp": timestamp()
        }
        
        save_json(self.cache, config.CACHE_FILE)
        logging.info("Saved answer to cache.")
