import logging
import time
import traceback
import threading
from typing import Optional, Tuple, Dict, List, Any
from pathlib import Path
from rapidfuzz import fuzz, process
import config
from utils import normalize_text, load_file, append_to_file, clean_raw_question, validate_storage_record

class GlobalKnowledgeIndex:
    """
    Global Knowledge Base Search Engine.
    Loads ALL text files from the data directory into a single unified search index.
    """
    def __init__(self) -> None:
        self.global_index: Dict[str, Dict[str, str]] = {}
        self.fuzzy_list: List[str] = []
        self.write_lock = threading.Lock()
        self._initialize_global_index()

    def _initialize_global_index(self) -> None:
        """
        Reads every .txt file inside data/, parses Question/Answer pairs,
        and builds the global dictionary and fuzzy search list.
        """
        try:
            t0 = time.time()
            
            self.files_loaded = 0
            if not config.DATA_DIR.exists():
                logging.warning("Data directory does not exist.")
                return
    
            total_questions = 0
            # Only load the three required files
            target_files = ["mcq.txt", "programs.txt", "2marks.txt"]
            for target in target_files:
                filepath = config.DATA_DIR / target
                if not filepath.exists():
                    continue
                    
                self.files_loaded += 1
                content = load_file(filepath)
                
                if not content:
                    continue
    
                content = content.replace('\r\n', '\n').replace('\r', '\n')
                blocks = content.split("##")
                
                count = 0
                for block in blocks:
                    block = block.strip()
                    if not block:
                        continue
                    
                    lines = block.split('\n', 1)
                    if len(lines) >= 1:
                        q_text = lines[0].strip()
                        a_text = lines[1].strip() if len(lines) > 1 else ""
                        
                        if q_text and a_text:
                            clean_q, _ = clean_raw_question(q_text)
                            q_norm = normalize_text(clean_q)
                            if q_norm:
                                # Add to global index
                                self.global_index[q_norm] = {
                                    "answer": a_text,
                                    "source": filepath.name
                                }
                                # Add to fuzzy list
                                self.fuzzy_list.append(q_norm)
                                count += 1
                                total_questions += 1
                
            elapsed = time.time() - t0
        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")

    def classify_question(self, question: str, answer: str = "") -> tuple[str, str]:
        """
        Determine the file to save new questions based on expected answer type.
        Returns: (category_file, confidence_score)
        """
        try:
            q_lower = question.lower()
            
            # PRIORITY 1: PROGRAM
            program_keywords = [
                "write a program", "write an sql", "write a query", "write a python", 
                "write a java", "implement", "complete the following", "find and fix the error",
                "write a c ", "write a cpp", "write code"
            ]
            code_indicators = [
                "public static void main", "def ", "select * from", "select ", "#include",
                "class ", "cout <<", "system.out.println"
            ]
            
            if any(k in q_lower for k in program_keywords) or any(c in q_lower for c in code_indicators):
                return "programs.txt", "96.0%"
                
            if answer:
                # Secondary evidence: if the generated answer contains multiple lines of code
                if ("{" in answer and "}" in answer and ";" in answer) or ("def " in answer and ":" in answer) or ("import " in answer):
                    return "programs.txt", "90.0%"

            # PRIORITY 2: MCQ
            import re
            # Check for explicit options in the question text.
            option_pattern = re.compile(
                r'(?:^[a-eA-E][.)]\s|^[1-4][.)]\s|^\([a-eA-E1-4]\)\s)',
                re.MULTILINE
            )
            options_found = option_pattern.findall(question)
            if len(options_found) >= 2:
                return "mcq.txt", "98.0%"
                
            # Check if it asks for a single short answer
            mcq_keywords = [
                "what keyword", "what is the output", "what is the greatest", 
                "who is known as", "which planet", "how many", "what is the value"
            ]
            if any(k in q_lower for k in mcq_keywords):
                return "mcq.txt", "92.0%"
                
            if answer:
                # Is the answer very short? (e.g. less than 50 chars, no newline)
                if len(answer.strip()) < 50 and '\n' not in answer.strip():
                    return "mcq.txt", "85.0%"

            # PRIORITY 3: 2 MARKS
            theory_keywords = ["what is", "define", "explain", "state two", "difference between", "describe", "what are"]
            if any(k in q_lower for k in theory_keywords):
                return "2marks.txt", "95.0%"
                
            if answer:
                if len(answer.strip()) >= 50:
                    return "2marks.txt", "85.0%"

            # Fallback
            return "2marks.txt", "50.0%"
            
        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
            return "2marks.txt", "0.0%"

    def search(self, question: str) -> Optional[Tuple[str, float, str, str, str]]:
        """
        Search for a question globally using a multi-stage confidence pipeline.
        Returns: (answer, similarity_score, matched_question, source_file, strategy_used) or None.
        """
        t0 = time.time()
        try:
            if not self.global_index:
                return None
    
            clean_q, _ = clean_raw_question(question)
            q_norm = normalize_text(clean_q)
    
            # 1. Exact Match (Normalized)
            if q_norm in self.global_index:
                entry = self.global_index[q_norm]
                return (entry["answer"], 100.0, q_norm, entry["source"], "Normalized Exact Match")
    
            # Multi-Stage RapidFuzz Search
            if not self.fuzzy_list:
                return None
                
            best_overall_score = 0.0
            best_overall_match = ""
            best_strategy = ""
            
            scorers = [
                (fuzz.QRatio, "RapidFuzz Ratio"),
                (fuzz.token_sort_ratio, "RapidFuzz Token Sort Ratio"),
                (fuzz.token_set_ratio, "RapidFuzz Token Set Ratio"),
                (fuzz.partial_ratio, "RapidFuzz Partial Ratio")
            ]
            
            for scorer_func, strategy_name in scorers:
                result = process.extractOne(
                    q_norm, 
                    self.fuzzy_list, 
                    scorer=scorer_func, 
                    score_cutoff=config.CONFIDENCE_MEDIUM
                )
                if result:
                    best_match, score, _ = result
                    if score > best_overall_score:
                        best_overall_score = score
                        best_overall_match = best_match
                        best_strategy = strategy_name
                        
                        if score == 100.0:
                            break
                            
            if best_overall_score >= config.CONFIDENCE_MEDIUM:
                entry = self.global_index[best_overall_match]
                return (entry["answer"], best_overall_score, best_overall_match, entry["source"], best_strategy)
    
            return None
        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
            return None

    def add_record(self, question: str, answer: str, category_file: Optional[str] = None) -> Tuple[bool, str]:
        """
        Adds a record to the specified category file (or auto-classifies),
        and updates the global index immediately.
        Returns (True, category_file) if added, (False, duplicate_file) if duplicate.
        """
        t0 = time.time()
        try:
            with self.write_lock:
                clean_q, _ = clean_raw_question(question)
                
                # Validate before proceeding
                valid, reason = validate_storage_record(clean_q, answer, self)
                if not valid:
                    logging.warning(f"Storage Validation Failed: {reason}")
                    return False, reason
                    
                q_norm = normalize_text(clean_q)
                if not q_norm:
                    return False, "Empty normalized question"
                    
                if not category_file:
                    category_file, _ = self.classify_question(question, answer)
                    
                # Always resolve the absolute path from the ONLY valid data directory
                data_dir = Path(r"C:\Users\admin\Downloads\Bot\data").resolve()
                target_path = (data_dir / category_file).resolve()
                
                size_before = target_path.stat().st_size if target_path.exists() else 0
                
                # Append to the file (Store only the cleaned question)
                formatted_entry = f"##\n{clean_q}\n{answer}\n\n"
                t_append = time.time()
                success = append_to_file(target_path, formatted_entry)
                append_time = time.time() - t_append
                
                if not success:
                    logging.error("Failed to write to file.")
                    return False, category_file
                    
                # Validation 1: the file exists
                if not target_path.exists():
                    logging.error("Validation Failed: File does not exist after write.")
                    return False, category_file
                    
                # Validation 2: the file size increased
                size_after = target_path.stat().st_size
                if size_after <= size_before:
                    logging.error("Validation Failed: File size did not increase.")
                    return False, category_file
                    
                # Validation 3: the appended Question exists inside the file
                try:
                    with open(target_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        if clean_q.replace('\r\n', '\n') not in content.replace('\r\n', '\n'):
                            logging.error("Validation Failed: Appended question not found in file.")
                            return False, category_file
                except Exception as e:
                    logging.error(f"Validation Failed: Could not read file for verification: {e}")
                    return False, category_file
                    
                category_name = category_file.replace(".txt", "").replace("_mcq", "").replace("_programs", "").capitalize()
                
                # Immediately update Global Index
                t_idx = time.time()
                self.global_index[q_norm] = {
                    "answer": answer,
                    "source": category_file
                }
                self.fuzzy_list.append(q_norm)
                idx_time = time.time() - t_idx
                
                elapsed = time.time() - t0
                return True, category_file
        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
            return False, ""
