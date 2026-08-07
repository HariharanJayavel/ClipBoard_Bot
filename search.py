import logging
import time
import traceback
from typing import Optional, Tuple, Dict, List, Any
from pathlib import Path
from rapidfuzz import fuzz, process
import config
from utils import normalize_text, load_file, append_to_file, normalize_question_for_storage

class GlobalKnowledgeIndex:
    """
    Global Knowledge Base Search Engine.
    Loads ALL text files from the data directory into a single unified search index.
    """
    def __init__(self) -> None:
        self.global_index: Dict[str, Dict[str, str]] = {}
        self.fuzzy_list: List[str] = []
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
            for filepath in config.DATA_DIR.glob("*.txt"):
                if filepath.name == "cache.json":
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
                            clean_q = normalize_question_for_storage(q_text)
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

    def classify_question(self, question: str) -> str:
        """
        Determine the file to save new questions based on keywords.
        Returns the appropriate filename.
        """
        try:
            q_lower = question.lower()
            
            if "java" in q_lower:
                if any(word in q_lower for word in ["code", "program", "write", "implement", "class", "method"]):
                    res = "java_programs.txt"
                else:
                    res = "java_mcq.txt"
            elif "python" in q_lower:
                if any(word in q_lower for word in ["code", "program", "write", "implement", "def ", "script"]):
                    res = "python_programs.txt"
                else:
                    res = "python_mcq.txt"
            elif "sql" in q_lower or "query" in q_lower or ("database" in q_lower and "code" in q_lower):
                res = "sql_mcq.txt"
            elif "dbms" in q_lower or "database" in q_lower or "normal form" in q_lower:
                res = "dbms.txt"
            elif "os" in q_lower or "operating system" in q_lower or "thread" in q_lower or "process" in q_lower:
                res = "os.txt"
            elif "network" in q_lower or "osi " in q_lower or "tcp" in q_lower or "udp" in q_lower:
                res = "cn.txt"
            elif "quantitative" in q_lower or "math" in q_lower or "calculate" in q_lower or "distance" in q_lower or "speed" in q_lower:
                res = "quantitative.txt"
            elif "reasoning" in q_lower or "logic" in q_lower or "syllogism" in q_lower or "puzzle" in q_lower:
                res = "reasoning.txt"
            elif "aptitude" in q_lower:
                res = "aptitude.txt"
            elif any(word in q_lower for word in ["dsa", "algorithm", "data structure", "tree", "graph", "sort", "search", "linked list", "array"]):
                res = "dsa.txt"
            else:
                res = "misc.txt"
            
            return res
        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
            return "misc.txt"

    def search(self, question: str) -> Optional[Tuple[str, float, str, str, str]]:
        """
        Search for a question globally using a multi-stage confidence pipeline.
        Returns: (answer, similarity_score, matched_question, source_file, strategy_used) or None.
        """
        t0 = time.time()
        try:
            if not self.global_index:
                return None
    
            clean_q = normalize_question_for_storage(question)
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
            clean_q = normalize_question_for_storage(question)
            q_norm = normalize_text(clean_q)
            if not q_norm:
                return False, ""
                
            # Duplicate Detection against the Global Index
            if q_norm in self.global_index:
                dup = self.global_index[q_norm]["source"]
                return False, dup
                
            if not category_file:
                category_file = self.classify_question(question)
                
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
