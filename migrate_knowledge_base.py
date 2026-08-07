import os
import re
import sys
import time
import json
import logging
import threading
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict, Set, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv

try:
    from openai import OpenAI, RateLimitError
    from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
except ImportError:
    print("Please install required packages: pip install openai tenacity python-dotenv")
    sys.exit(1)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("migration.log"),
        logging.StreamHandler(sys.stdout)
    ]
)

@dataclass
class QAPair:
    question: str
    answer: str
    normalized_question: str

CATEGORY_MAP = {
    "QUANTITATIVE": "quantitative.txt",
    "REASONING": "reasoning.txt",
    "APTITUDE": "aptitude.txt",
    "JAVA_MCQ": "java_mcq.txt",
    "JAVA_PROGRAMS": "java_programs.txt",
    "PYTHON_MCQ": "python_mcq.txt",
    "PYTHON_PROGRAMS": "python_programs.txt",
    "SQL": "sql.txt",
    "DBMS": "dbms.txt",
    "OS": "operating_system.txt",
    "NETWORKS": "computer_networks.txt",
    "DSA": "dsa.txt",
    "C_PROGRAMS": "c_programs.txt",
    "C_MCQ": "c_mcq.txt",
    "CPP_PROGRAMS": "cpp_programs.txt",
    "CPP_MCQ": "cpp_mcq.txt",
    "MACHINE_LEARNING": "machine_learning.txt",
    "AI": "ai.txt",
    "WEB_DEVELOPMENT": "web_development.txt",
    "MISC": "miscellaneous.txt"
}

BATCH_PROMPT = """You are an AI classifier. Classify each of the following numbered questions into EXACTLY ONE of these categories:
QUANTITATIVE, REASONING, APTITUDE, JAVA_MCQ, JAVA_PROGRAMS, PYTHON_MCQ, PYTHON_PROGRAMS, SQL, DBMS, OS, NETWORKS, DSA, C_PROGRAMS, C_MCQ, CPP_PROGRAMS, CPP_MCQ, MACHINE_LEARNING, AI, WEB_DEVELOPMENT, MISC.

Rules:
- If the question asks for code/implementation, use the _PROGRAMS variant.
- If it asks for theory/concept, use the _MCQ or specific technology category.
- Do NOT explain or justify your reasoning.
- Return ONLY the exact category name for each question.

Return your answer as a numbered list matching the input, containing ONLY the category name. Example output:
1. PYTHON_PROGRAMS
2. OS
3. SQL
"""

class KnowledgeBaseMigrator:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.file_locks = {cat: threading.Lock() for cat in CATEGORY_MAP.keys()}
        self.stats_lock = threading.Lock()
        self.stats = {cat: 0 for cat in CATEGORY_MAP.keys()}
        self.stats["Total Questions"] = 0
        self.stats["Unclassified"] = 0
        
        # Load environment variables
        load_dotenv()
        self.api_key = os.environ.get("OPENROUTER_API_KEY")
        self.base_url = os.environ.get("OPENROUTER_URL", "https://openrouter.ai/api/v1")
        self.model_name = os.environ.get("MODEL_NAME", "google/gemma-4-31b-it")
        
        if not self.api_key:
            logging.warning("OPENROUTER_API_KEY not found in environment. Migration will fallback to MISC category.")
            self.client = None
        else:
            self.client = OpenAI(base_url=self.base_url, api_key=self.api_key)

    def normalize_question(self, q: str) -> str:
        """
        Normalize questions before comparison.
        Ignore case, collapse whitespace, remove trailing punctuation.
        """
        q = re.sub(r'\s+', ' ', q)
        q = q.lower()
        q = q.rstrip('.?!,;:')
        return q.strip()

    def load_existing_questions(self) -> Dict[str, Set[str]]:
        """
        Loads all existing normalized questions to prevent duplicates.
        """
        existing: Dict[str, Set[str]] = {cat: set() for cat in CATEGORY_MAP.keys()}
        for cat, filename in CATEGORY_MAP.items():
            filepath = self.data_dir / filename
            if filepath.exists():
                content = filepath.read_text(encoding='utf-8')
                blocks = re.split(r'^##\s*$', content, flags=re.MULTILINE)
                for block in blocks:
                    block = block.strip()
                    if not block:
                        continue
                    lines = block.split('\n', 1)
                    if lines:
                        q = lines[0].strip()
                        existing[cat].add(self.normalize_question(q))
        return existing

    def parse_f_txt(self, filepath: Path) -> List[QAPair]:
        """
        Reads f.txt ONLY ONCE and parses every Question/Answer pair.
        """
        logging.info(f"Parsing source file: {filepath}")
        content = filepath.read_text(encoding='utf-8')
        blocks = re.split(r'^##\s*$', content, flags=re.MULTILINE)
        
        pairs = []
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            parts = block.split('\n', 1)
            q = parts[0].strip()
            a = parts[1].strip() if len(parts) > 1 else ""
            
            if q:
                pairs.append(QAPair(
                    question=q, 
                    answer=a, 
                    normalized_question=self.normalize_question(q)
                ))
        
        logging.info(f"Successfully parsed {len(pairs)} records from {filepath.name}")
        return pairs

    @retry(
        wait=wait_exponential(multiplier=2, min=4, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(Exception)
    )
    def _call_llm_batch(self, batch: List[QAPair]) -> List[str]:
        if not self.client:
            return ["MISC"] * len(batch)
            
        content = "\n".join([f"{i+1}. {p.question}" for i, p in enumerate(batch)])
        
        response = self.client.chat.completions.create(
            messages=[
                {"role": "system", "content": BATCH_PROMPT},
                {"role": "user", "content": content}
            ],
            model=self.model_name,
            temperature=0.0
        )
        
        result_text = response.choices[0].message.content.strip()
        lines = result_text.split('\n')
        
        categories = []
        valid_cats = set(CATEGORY_MAP.keys())
        
        for line in lines:
            line = line.strip()
            if not line or '.' not in line:
                continue
            
            parts = line.split('.', 1)
            if len(parts) == 2:
                cat = parts[1].strip().upper()
                cat = re.sub(r'[^A-Z_]', '', cat)
                if cat in valid_cats:
                    categories.append(cat)
                else:
                    # Attempt partial match
                    matched = False
                    for valid in valid_cats:
                        if valid in cat:
                            categories.append(valid)
                            matched = True
                            break
                    if not matched:
                        categories.append("MISC")
        
        # Fallback padding if the model missed some questions
        if len(categories) < len(batch):
            categories.extend(["MISC"] * (len(batch) - len(categories)))
        return categories[:len(batch)]

    def _append_to_file(self, pair: QAPair, category: str, existing_questions: Dict[str, Set[str]]):
        """
        Thread-safe method to append a record to a target file incrementally.
        """
        with self.file_locks[category]:
            if pair.normalized_question not in existing_questions[category]:
                filepath = self.data_dir / CATEGORY_MAP[category]
                
                # Append incrementally
                with open(filepath, 'a', encoding='utf-8') as f:
                    f.write(f"##\n{pair.question}\n{pair.answer}\n\n")
                
                existing_questions[category].add(pair.normalized_question)
                
                with self.stats_lock:
                    self.stats[category] += 1
                    if category == "MISC":
                        self.stats["Unclassified"] += 1

    def _process_batch(self, batch: List[QAPair], existing_questions: Dict[str, Set[str]]):
        try:
            categories = self._call_llm_batch(batch)
            for pair, cat in zip(batch, categories):
                self._append_to_file(pair, cat, existing_questions)
        except RateLimitError as e:
            logging.error(f"Rate limit exhausted after retries for batch of size {len(batch)}: {e}")
            for pair in batch:
                self._append_to_file(pair, "MISC", existing_questions)
        except Exception as e:
            logging.error(f"Error processing batch of size {len(batch)}: {e}")
            # Fallback to MISC on complete failure
            for pair in batch:
                self._append_to_file(pair, "MISC", existing_questions)
                
        with self.stats_lock:
            self.stats["Total Questions"] += len(batch)

    def run_migration(self, source_file: str):
        start_time = time.time()
        filepath = self.data_dir / source_file
        
        if not filepath.exists():
            logging.error(f"Source file {filepath} not found.")
            return

        # 1. Parse all QA pairs
        pairs = self.parse_f_txt(filepath)
        if not pairs:
            logging.info("No data found to migrate.")
            return

        # 2. Load existing questions to prevent duplicates
        existing_questions = self.load_existing_questions()

        # 3. Process in batches incrementally
        batch_size = 20
        batches = [pairs[i:i + batch_size] for i in range(0, len(pairs), batch_size)]
        
        logging.info(f"Starting classification for {len(pairs)} records in {len(batches)} batches...")
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [
                executor.submit(self._process_batch, batch, existing_questions) 
                for batch in batches
            ]
            
            completed = 0
            for future in as_completed(futures):
                completed += 1
                if completed % 10 == 0:
                    logging.info(f"Progress: {completed}/{len(batches)} batches processed.")

        end_time = time.time()
        self.print_summary(end_time - start_time)

    def print_summary(self, elapsed_time: float):
        total_successfully_classified = self.stats["Total Questions"] - self.stats["Unclassified"]
        
        print("\n==================================================")
        print("MIGRATION LOG")
        print("==================================================")
        print(f"Total Questions            {self.stats['Total Questions']}")
        print(f"Successfully Classified    {total_successfully_classified}")
        print("-" * 50)
        
        # Display each category gracefully as requested
        for cat_key, file_name in CATEGORY_MAP.items():
            count = self.stats[cat_key]
            # Beautiful name mapping
            if cat_key == "MISC":
                display_name = "Miscellaneous"
            elif cat_key == "OS":
                display_name = "Operating Systems"
            elif cat_key == "DBMS":
                display_name = "DBMS"
            elif cat_key == "DSA":
                display_name = "DSA"
            elif cat_key == "SQL":
                display_name = "SQL"
            elif cat_key == "AI":
                display_name = "AI"
            else:
                display_name = cat_key.replace("_", " ").title()
                
            print(f"{display_name.ljust(26)} {count}")
            
        print(f"Unclassified               {self.stats['Unclassified']}")
        print("-" * 50)
        print(f"Migration Time             {elapsed_time:.2f} seconds")
        print("==================================================\n")

if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    data_dir = base_dir / "data"
    
    # Ensure data directory exists
    data_dir.mkdir(parents=True, exist_ok=True)
    
    migrator = KnowledgeBaseMigrator(data_dir=data_dir)
    migrator.run_migration(source_file="f.txt")
