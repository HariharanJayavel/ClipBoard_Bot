import logging
from typing import Optional, Tuple, Dict, List
from rapidfuzz import fuzz, process
import config
from utils import normalize_text, load_file

class LocalSearchEngine:
    """
    Search engine for searching the local knowledge base.
    The file is read and parsed once during initialization.
    """
    def __init__(self) -> None:
        self.knowledge_base: Dict[str, str] = {}
        self._load_knowledge()

    def _load_knowledge(self) -> None:
        """
        Reads data/f.txt and populates the in-memory knowledge base.
        Parses blocks separated by '##'.
        """
        logging.info("Loading knowledge base into memory...")
        content = load_file(config.KNOWLEDGE_FILE)
        
        if not content:
            logging.warning("Knowledge base is empty or missing.")
            return

        # Normalize line endings before splitting
        content = content.replace('\r\n', '\n').replace('\r', '\n')
        
        # Split by ##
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
                    q_norm = normalize_text(q_text)
                    if q_norm:
                        self.knowledge_base[q_norm] = a_text
                        count += 1
                
        logging.info(f"Loaded {count} entries from knowledge base.")

    def add_record(self, question: str, answer: str) -> bool:
        """
        Updates the in-memory dictionary if the question does not already exist.
        Returns True if added, False if duplicate.
        """
        q_norm = normalize_text(question)
        if not q_norm:
            return False
            
        if q_norm in self.knowledge_base:
            return False
            
        self.knowledge_base[q_norm] = answer
        return True

    def search(self, question: str) -> Optional[Tuple[str, float, str]]:
        """
        Search for a question.
        Returns: (answer, similarity_score, matched_question) or None.
        Search order:
        1. Exact Match
        2. Fuzzy Match (if score >= SIMILARITY_THRESHOLD)
        """
        if not self.knowledge_base:
            return None

        q_norm = normalize_text(question)

        # 1. Exact / Normalized Match
        if q_norm in self.knowledge_base:
            logging.info("Exact match found in knowledge base.")
            return (self.knowledge_base[q_norm], 100.0, q_norm)

        # 2. Fuzzy Match
        questions = list(self.knowledge_base.keys())
        
        # extractOne returns (match, score, index)
        result = process.extractOne(
            q_norm, 
            questions, 
            scorer=fuzz.QRatio, 
            score_cutoff=config.SIMILARITY_THRESHOLD
        )
        
        if result:
            best_match, score, _ = result
            answer = self.knowledge_base[best_match]
            logging.info(f"Fuzzy match found in knowledge base with score {score:.2f}")
            return (answer, score, best_match)

        return None
