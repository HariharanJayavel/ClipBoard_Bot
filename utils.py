import json
import re
import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
import logging
import traceback
import unicodedata

def remove_answer_marker(text: str) -> Tuple[str, bool]:
    lines = text.split('\n')
    cleaned = []
    removed = False
    
    # Matches standalone metadata lines like "18Answer", "Answer:", "Question 18 Answer"
    pattern = re.compile(r'^\s*(?:Question\s*\d*\s*)?\d*\s*Answer\s*:?\s*$', re.IGNORECASE)
    
    for line in lines:
        if pattern.match(line):
            removed = True
        else:
            cleaned.append(line)
            
    return "\n".join(cleaned).strip(), removed

def remove_question_metadata(text: str) -> Tuple[str, str]:
    # Remove leading Question 18: or Q18. etc.
    pattern = re.compile(r'^\s*(?:Question|Q)?\s*(\d+)\s*[.:)]?\s*', re.IGNORECASE)
    match = pattern.search(text)
    
    if match and match.start() == 0:
        q_num = match.group(1)
        cleaned = pattern.sub('', text, count=1).strip()
        return cleaned, q_num
        
    return text.strip(), "None"

def extract_question_from_input(text: str) -> Tuple[str, int]:
    lines = text.split('\n')
    
    # Find the last index of "Conclusions:" or "Statements:" to protect them
    protect_idx = -1
    for i, line in enumerate(lines):
        if re.search(r'^(Statements|Conclusions)\s*:', line, re.IGNORECASE):
            protect_idx = i
            
    # Letter-based option pattern (a. b. c. d. / A) B) etc.)
    letter_option_pattern = re.compile(
        r'^\s*(?:'
        r'[a-eA-E][.)](?:\s+|[^\w\s]|$)|'
        r'\([a-eA-E]\)(?:\s+|[^\w\s]|$)'
        r')'
    )
    
    # Numeric option pattern (1. 2. 3. / 1) 2) etc.)
    numeric_option_pattern = re.compile(
        r'^\s*(?:'
        r'\d{1,2}\.(?:\s+|[^\w\s]|$)|'
        r'\d{1,2}\)(?:\s+|[^\w\s]|$)|'
        r'\(\d{1,2}\)(?:\s+|[^\w\s]|$)'
        r')'
    )
    
    # Scan for letter-based options (always safe to detect)
    letter_opt_indices = []
    for i in range(protect_idx + 1, len(lines)):
        if letter_option_pattern.match(lines[i]):
            letter_opt_indices.append(i)
    
    # Scan for numeric options — only treat as an option block if there are
    # at least 2 consecutive numeric lines (a real numbered list).
    # A single "13. P is the daughter..." is a question number, not an option.
    numeric_opt_indices = []
    for i in range(protect_idx + 1, len(lines)):
        if numeric_option_pattern.match(lines[i]):
            numeric_opt_indices.append(i)
    
    # Require at least 2 numeric lines to consider them as options
    if len(numeric_opt_indices) < 2:
        numeric_opt_indices = []
    
    # Merge and sort all detected option indices
    opt_indices = sorted(set(letter_opt_indices + numeric_opt_indices))
            
    if opt_indices:
        first_opt = opt_indices[0]
        # Make sure we don't cut the very first line of the prompt unless it's a standalone option
        if first_opt == 0 and len(lines) > 1 and not (letter_option_pattern.match(lines[1]) or (len(numeric_opt_indices) >= 2 and numeric_option_pattern.match(lines[1]))):
            if len(opt_indices) > 1:
                first_opt = opt_indices[1]
            else:
                first_opt = len(lines)
                
        q_lines = lines[:first_opt]
        # Remove trailing empty lines
        while q_lines and not q_lines[-1].strip():
            q_lines.pop()
            
        options_removed = len(lines) - first_opt
        result = "\n".join(q_lines).strip()
        
        # SAFETY: never return empty when original had content
        if not result and text.strip():
            logging.warning("extract_question_from_input: Safety fallback activated — returning original text.")
            return text.strip(), 0
            
        return result, options_removed
        
    return text.strip(), 0

def clean_raw_question(text: str) -> Tuple[str, dict]:
    try:
        if not text:
            return "", {}
            
        original_text = text
        
        text, ans_marker_removed = remove_answer_marker(text)
        text, options_detected = extract_question_from_input(text)
        text, q_num = remove_question_metadata(text)
        
        # Re-run answer marker removal just in case removing options exposed an answer marker at the bottom
        text, ans_marker_removed2 = remove_answer_marker(text)
        
        # MANDATORY SAFETY: Never return empty when original had content
        if not text.strip() and original_text.strip():
            logging.warning("clean_raw_question: Normalization fallback activated. Returning cleaned original.")
            # Fall back to just stripping the question number from the original
            text, q_num = remove_question_metadata(original_text.strip())
            if not text.strip():
                text = original_text.strip()
        
        is_cleaned = "YES" if text != original_text.strip() else "NO"
        
        metrics = {
            "Raw Length": str(len(original_text)),
            "Normalized Length": str(len(text)),
            "Question Number": q_num,
            "Answer Marker": "Removed" if (ans_marker_removed or ans_marker_removed2) else "None",
            "Question Cleaned": is_cleaned,
            "Options Detected": str(options_detected)
        }
        
        return text, metrics
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        return text.strip() if text else original_text.strip(), {}

def validate_answer(answer: str, question: str) -> bool:
    if not answer or not answer.strip():
        return False
        
    answer_lower = answer.lower()
    
    invalid_phrases = [
        "please provide", "i need the", "provide the full", 
        "more information", "cannot answer", "cannot determine",
        "missing options", "provide the options"
    ]
    if any(phrase in answer_lower for phrase in invalid_phrases):
        return False
        
    # If the answer is just a short question, likely API asking for clarification
    if answer.strip().endswith('?') and len(answer.split()) < 20:
        if any(word in answer_lower for word in ["what", "how", "can you", "please"]):
            return False
            
    return True

def validate_storage_record(question: str, answer: str, search_engine) -> Tuple[bool, str]:
    if not question.strip():
        return False, "Question is empty"
    if not answer.strip():
        return False, "Answer is empty"
        
    # Check if question ends with Answer marker (should have been cleaned, but verify)
    if re.search(r'(?im)^\s*(?:Question\s*\d*\s*)?\d*\s*Answer\s*:?\s*$', question):
        return False, "Question contains 'Answer' marker"
        
    # Check API conversational response
    if not validate_answer(answer, question):
        return False, "Invalid API Answer"
        
    # Check duplicates
    q_norm = normalize_text(question)
    if q_norm in getattr(search_engine, 'global_index', {}):
        return False, "Duplicate Question"
        
    return True, "PASSED"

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
        
        original_text = text
            
        # Unicode normalization
        text = unicodedata.normalize('NFKC', text)
        
        # Replace smart quotes and dashes
        replacements = {
            '\u201c': '"', '\u201d': '"', '\u2018': "'", '\u2019': "'",
            '\u2014': '-', '\u2013': '-', '\u2026': '...'
        }
        for orig, rep in replacements.items():
            text = text.replace(orig, rep)
            
        # Normalize line endings
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # Strip leading question indicators: 1. Q1. Question 1 Problem 1 Exercise 1
        # Only match when the prefix is clearly structural (followed by a space)
        prefix_pattern = re.compile(
            r'^(?:(?:[qQ]uestion|[pP]roblem|[eE]xercise|[qQ])\.?\s*\d+|\d+)\s*[.):)]?\s+', 
            re.IGNORECASE
        )
        text = prefix_pattern.sub('', text)

        # Collapse multiple spaces and newlines
        text = re.sub(r'\s+', ' ', text)
        text = text.strip().lower()
        
        # Remove trailing punctuation
        text = re.sub(r'[.?!,;:]+$', '', text)
        
        result = text.strip()
        
        # SAFETY: Never return empty when original had content
        if not result and original_text.strip():
            logging.warning("normalize_text: Safety fallback activated — returning lowered original.")
            result = re.sub(r'\s+', ' ', original_text).strip().lower()
        
        return result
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
    Save a dictionary to a JSON file atomically.
    """
    import os
    try:
        temp_path = filepath.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        # Atomically replace the target file
        os.replace(temp_path, filepath)
    except Exception as e:
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        if 'temp_path' in locals() and temp_path.exists():
            try:
                temp_path.unlink()
            except:
                pass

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
