import json
import re
import datetime
from pathlib import Path
from typing import Optional, Dict, Any
import logging
import traceback
import unicodedata

def normalize_question_for_storage(text: str) -> str:
    """
    Extracts the actual question by removing multiple-choice options at the end.
    Preserves question formatting, blank lines, Unicode, and special characters.
    """
    try:
        if not text:
            return ""
            
        lines = text.split('\n')
        
        # Pattern to detect common option prefixes:
        # A., B., a), b), (A), (B), 1., 2., 1), (1), i), ii), (i), etc.
        # Uses non-capturing groups to enforce boundary rules safely.
        option_pattern = re.compile(
            r'^\s*(?:'
            r'[a-eA-E][.)](?:\s+|[^\w\s]|$|\w+)|'    # A. A) A.4
            r'\([a-eA-E]\)(?:\s+|[^\w\s]|$|\w+)|'    # (A) (A)4
            r'\d{1,2}\.(?:\s+|[^\w\s]|$)|'           # 1. (strictly requires space or non-word to avoid floats like 1.2)
            r'\d{1,2}\)(?:\s+|[^\w\s]|$|\w+)|'       # 1)
            r'\(\d{1,2}\)(?:\s+|[^\w\s]|$|\w+)|'     # (1)
            r'[ivxIVX]{1,4}[.)](?:\s+|[^\w\s]|$|\w+)|' # i. i)
            r'\([ivxIVX]{1,4}\)(?:\s+|[^\w\s]|$|\w+)'  # (i)
            r')'
        )
        
        # Identify all lines that start with an option prefix
        opt_indices = [i for i, line in enumerate(lines) if option_pattern.match(line)]
        
        if len(opt_indices) >= 2:
            # Assuming the first option indicates the start of the MCQ options block
            first_opt = opt_indices[0]
            
            # If the very first line is detected as an option, it is likely a numbered question.
            # Skip it and use the next detected option as the actual start of the MCQ choices.
            if first_opt == 0:
                first_opt = opt_indices[1]
                
            q_lines = lines[:first_opt]
            
            # Remove trailing empty lines from the question part
            while q_lines and not q_lines[-1].strip():
                q_lines.pop()
                
            result = "\n".join(q_lines).strip()
            if result:
                return result
                
        return text.strip()
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return text.strip()

def normalize_text(text: str) -> str:
    """
    Normalize text for comparison:
    - normalize unicode (smart quotes, em-dashes, non-breaking spaces)
    - remove leading question prefixes (1., Q1., Question 1, etc.)
    - remove extra whitespace (tabs, blank lines, multiple spaces)
    - convert to lowercase
    - remove trailing insignificant punctuation
    """
    try:
        if not text:
            return ""
            
        # Unicode normalization
        text = unicodedata.normalize('NFKC', text)
        
        # Replace smart quotes and dashes
        replacements = {
            '“': '"', '”': '"', '‘': "'", '’': "'",
            '—': '-', '–': '-', '…': '...'
        }
        for orig, rep in replacements.items():
            text = text.replace(orig, rep)
            
        # Normalize line endings
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # Strip leading question indicators: 1. Q1. Question 1 Problem 1 Exercise 1
        prefix_pattern = re.compile(
            r'^(?:[qQ]uestion|[pP]roblem|[eE]xercise|[qQ])?\s*\d+\s*[.)]?\s*', 
            re.IGNORECASE
        )
        text = prefix_pattern.sub('', text)

        # Collapse multiple spaces and newlines
        text = re.sub(r'\s+', ' ', text)
        text = text.strip().lower()
        
        # Remove trailing punctuation
        text = re.sub(r'[.?!,;:]+$', '', text)
        
        return text.strip()
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return text.strip() if text else ""

def extract_answer_tags(text: str) -> str:
    """
    Extract content inside <answer>...</answer> tags.
    If no tags are found, return the original text trimmed.
    """
    try:
        match = re.search(r"<answer>(.*?)</answer>", text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        logging.warning("extract_answer_tags: <answer> tags are missing in the response")
        return text.strip()
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return text.strip()

def load_json(filepath: Path) -> Dict[str, Any]:
    """
    Load a JSON file, returning an empty dict if the file is missing or corrupted.
    """
    try:
        if not filepath.exists():
            return {}
        with open(filepath, "r", encoding="utf-8") as f:
            result = json.load(f)
            return result
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return {}

def save_json(data: Dict[str, Any], filepath: Path) -> None:
    """
    Save a dictionary to a JSON file.
    """
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")

def load_file(filepath: Path) -> str:
    """
    Load text from a file, returning an empty string on error.
    """
    try:
        if not filepath.exists():
            return ""
        with open(filepath, "r", encoding="utf-8") as f:
            result = f.read()
            return result
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return ""

def timestamp() -> str:
    """
    Return the current ISO timestamp as a string.
    """
    return datetime.datetime.now().isoformat()

def append_to_file(filepath: Path, content: str) -> bool:
    """
    Safely append content to the end of a file.
    Returns True if successful, False otherwise.
    """
    import os
    try:
        with open(filepath, "a", encoding="utf-8") as f:
            # Ensure it ends with a newline
            if not content.endswith('\n'):
                content += '\n'
            
            bytes_written = len(content.encode('utf-8'))
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            
        return True
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return False
