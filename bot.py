import os
import sys
import time
import keyboard
import logging
import pyperclip
import threading
import traceback

# Import our custom modules
from logger import setup_logging, log_transaction
import config
from search import GlobalKnowledgeIndex
from clipboard import ClipboardMonitor
from api import fetch_answer_from_api
from utils import normalize_text, normalize_question_for_storage, timestamp
from cache import CacheManager

class ClipboardAssistant:
    """
    Main application coordinator.
    Offline-First Intelligent Clipboard Assistant.
    """
    def __init__(self):
        self.search_engine = GlobalKnowledgeIndex()
        self.cache_manager = CacheManager()
        self.monitor = ClipboardMonitor(callback=self.on_clipboard_change)

    def pause_monitor(self):
        self.monitor.paused = True
        logging.info("Clipboard Bot Paused")
        print("[INFO] Clipboard Bot Paused")

    def resume_monitor(self):
        self.monitor.paused = False
        logging.info("Clipboard Bot Resumed")
        print("[INFO] Clipboard Bot Resumed")

    def clear_clipboard(self):
        pyperclip.copy("")
        self.monitor.ignore_content("")
        logging.info("Clipboard Cleared")
        print("[INFO] Clipboard Cleared")

    def _process_question(self, question: str, start_time: float) -> None:
        """
        Background thread function to process the question without blocking the monitor.
        """
        try:
            q_clean = normalize_question_for_storage(question)
            q_norm = normalize_text(q_clean)

            # Initialize logging variables
            metrics = {
                "Timestamp": timestamp(),
                "Question Source": "Clipboard",
                "Question Length": str(len(question)),
                "Question Preview": (question[:97] + '...') if len(question) > 100 else question,
                "Normalized Question": q_norm,
                "Detected Category": self.search_engine.classify_question(question).replace('.txt', ''),
                "Question Type": "Unknown",
                "Files Loaded": str(getattr(self.search_engine, 'files_loaded', 0)),
                "Files Searched": "All",
                "Exact Match": "No",
                "Fuzzy Match": "No",
                "Similarity Score": "N/A",
                "Matched File": "N/A",
                "Matched Category": "N/A",
                "API Called": "No",
                "Provider": "N/A",
                "Model": "N/A",
                "Retries": "0",
                "API Status": "N/A",
                "Response Length": "N/A",
                "Duplicate Found": "No",
                "Knowledge Updated": "No",
                "Stored File": "N/A",
                "Append Status": "N/A",
                "Search Index Rebuilt": "No",
                "Answer Copied": "No",
                "Clipboard Updated": "No",
                "Knowledge Search Time": "N/A",
                "API Time": "N/A",
                "File Write Time": "N/A",
                "Clipboard Time": "N/A",
                "Total Execution Time": "N/A",
                "Search Strategy Used": "N/A",
                "Confidence Score": "N/A",
                "Winning Match": "N/A",
                "Reason Local Answer Accepted": "N/A",
                "Reason API Called": "N/A",
                "Status": "FAILED"
            }

            # 0. Check Cache First
            answer = self.cache_manager.get(question)
            if answer:
                metrics["Exact Match"] = "Yes"
                metrics["Similarity Score"] = "100.0%"
                metrics["Knowledge Search Time"] = f"{(time.time() - start_time) * 1000:.2f} ms"
            else:
                # 1. Check Global Knowledge Index
                search_t0 = time.time()
                search_result = self.search_engine.search(question)
                metrics["Knowledge Search Time"] = f"{(time.time() - search_t0) * 1000:.2f} ms"
                
                if search_result:
                    answer_cand, score, matched_q, source_file, strategy = search_result
                    metrics["Similarity Score"] = f"{score:.2f}%" if isinstance(score, float) else f"{score}%"
                    metrics["Matched File"] = source_file
                    metrics["Matched Category"] = source_file.replace('.txt', '')
                    metrics["Search Strategy Used"] = strategy
                    metrics["Confidence Score"] = metrics["Similarity Score"]
                    metrics["Winning Match"] = matched_q
                    
                    if score >= config.CONFIDENCE_HIGH:
                        answer = answer_cand
                        metrics["Reason Local Answer Accepted"] = f"Confidence >= {config.CONFIDENCE_HIGH}%"
                        if score == 100.0:
                            metrics["Exact Match"] = "Yes"
                        else:
                            metrics["Fuzzy Match"] = "Yes"
                    else:
                        # 80-89% Medium confidence: Log it, but reject local answer
                        metrics["Fuzzy Match"] = "Yes (Rejected)"
                        metrics["Reason API Called"] = f"Medium confidence ({score:.1f}%). Falling back to API."
                        print(f"Match found with medium confidence ({score:.1f}%). Verifying via API...")
                        answer = None # Force API call
                    
            # 2. Call OpenRouter API if not found
            if not answer:
                metrics["API Called"] = "Yes"
                metrics["Provider"] = "OpenRouter"
                metrics["Model"] = config.MODEL_NAME
                if metrics["Reason API Called"] == "N/A":
                    metrics["Reason API Called"] = "No acceptable local match found"
                print("Searching locally failed or lacked confidence. Asking API...")
                
                api_start = time.time()
                try:
                    answer = fetch_answer_from_api(question)
                    api_time = time.time() - api_start
                    metrics["API Time"] = f"{api_time:.2f} seconds"
                    
                    if answer:
                        metrics["API Status"] = "Success"
                        metrics["Response Length"] = str(len(answer))
                        self.cache_manager.set(question, answer)
                        
                        # Append into the appropriate category file & update Global Index
                        fw_start = time.time()
                        added, file_name = self.search_engine.add_record(question, answer)
                        metrics["File Write Time"] = f"{(time.time() - fw_start) * 1000:.2f} ms"
                        
                        if added:
                            metrics["Knowledge Updated"] = "Yes"
                            metrics["Stored File"] = file_name
                            metrics["Append Status"] = "Success"
                            metrics["Search Index Rebuilt"] = "Yes"
                        else:
                            metrics["Knowledge Updated"] = "No"
                            metrics["Duplicate Found"] = "Yes"
                            
                except Exception as e:
                    metrics["API Time"] = f"{time.time() - api_start:.2f} seconds"
                    metrics["API Status"] = "Error"
                    logging.error(f"Failed to get answer from API: {e}")
                    answer = "Error: Failed to fetch answer from API."

            # 3. Handle Answer & Copy to Clipboard
            if answer and not answer.startswith("Error:"):
                clip_t0 = time.time()
                self.monitor.ignore_content(answer)
                pyperclip.copy(answer)
                metrics["Clipboard Time"] = f"{(time.time() - clip_t0) * 1000:.2f} ms"
                metrics["Answer Copied"] = "Yes"
                metrics["Clipboard Updated"] = "Yes"
                metrics["Status"] = "SUCCESS"
                print("[SUCCESS] Answer Copied To Clipboard")
            else:
                metrics["Status"] = "FAILED"
                print("Failed to generate an answer.")
                
            metrics["Total Execution Time"] = f"{time.time() - start_time:.2f} seconds"
            log_transaction(metrics)

        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")

    def on_clipboard_change(self, question: str) -> None:
        """
        Search Workflow: 
        Clipboard -> Global Knowledge Index (Exact -> Fuzzy) -> API
        """
        start_time = time.time()
        
        # Offload the processing to a background thread to prevent blocking the clipboard monitor
        thread = threading.Thread(
            target=self._process_question,
            args=(question, start_time),
            name=f"WorkerThread-{int(time.time())}",
            daemon=True
        )
        thread.start()
            
    def start(self):
        """
        Start the application.
        """
        print("Offline-First Bot is running. Copy text to get an AI answer. Press Ctrl+S to exit.")
        
        # Start clipboard monitor in the main thread
        try:
            self.monitor.start()
        except KeyboardInterrupt:
            logging.info("Exiting on KeyboardInterrupt.")

def save_and_exit():
    """
    Function to save and exit the program.
    """
    logging.info("Ctrl+S pressed. Exiting the program.")
    print("\nSaving and exiting the program...")
    os._exit(0)

def main():
    # Fix Windows console unicode printing issues
    sys.stdout.reconfigure(encoding='utf-8')
    setup_logging()
    logging.info("Application starting...")

    # Set up global hotkeys
    app = ClipboardAssistant()
    try:
        keyboard.add_hotkey("ctrl+s", save_and_exit)
        keyboard.add_hotkey("home", app.pause_monitor)
        keyboard.add_hotkey("end", app.resume_monitor)
        keyboard.add_hotkey("insert", app.clear_clipboard)
    except ImportError:
        logging.warning("Keyboard module not available or lacks permissions. Hotkeys disabled.")

    try:
        app.start()
    except Exception as e:
        logging.error(f"Fatal error in main: {e}")
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        os._exit(1)

if __name__ == "__main__":
    main()