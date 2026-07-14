import json
import re
import datetime
from pathlib import Path
from typing import Optional, Dict, Any
import logging

def normalize_text(text: str) -> str:
    """
    Normalize text for comparison:
    - remove extra whitespace
    - convert to lowercase
    - strip leading/trailing spaces
    - remove trailing punctuation (., ?, !)
    - normalize line endings
    """
    if not text:
        return ""
    # Normalize line endings
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    # Collapse multiple spaces
    text = re.sub(r'\s+', ' ', text)
    text = text.strip().lower()
    # Remove trailing punctuation
    text = re.sub(r'[.?!]+$', '', text)
    return text.strip()

def extract_answer_tags(text: str) -> str:
    """
    Extract content inside <answer>...</answer> tags.
    If no tags are found, return the original text trimmed.
    """
    match = re.search(r"<answer>(.*?)</answer>", text, re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()

def load_json(filepath: Path) -> Dict[str, Any]:
    """
    Load a JSON file, returning an empty dict if the file is missing or corrupted.
    """
    if not filepath.exists():
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logging.error(f"Error loading JSON from {filepath}: {e}")
        return {}

def save_json(data: Dict[str, Any], filepath: Path) -> None:
    """
    Save a dictionary to a JSON file.
    """
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except OSError as e:
        logging.error(f"Error saving JSON to {filepath}: {e}")

def load_file(filepath: Path) -> str:
    """
    Load text from a file, returning an empty string on error.
    """
    if not filepath.exists():
        return ""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        logging.error(f"Error reading file {filepath}: {e}")
        return ""

def timestamp() -> str:
    """
    Return the current ISO timestamp as a string.
    """
    return datetime.datetime.now().isoformat()

def append_to_file(filepath: Path, content: str) -> None:
    """
    Safely append content to the end of a file.
    """
    try:
        with open(filepath, "a", encoding="utf-8") as f:
            # Ensure it ends with a newline
            if not content.endswith('\n'):
                content += '\n'
            f.write(content)
    except OSError as e:
        logging.error(f"Error appending to file {filepath}: {e}")
