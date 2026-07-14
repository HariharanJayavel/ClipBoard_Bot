import os
import keyboard
import logging
import pyperclip

# Import our custom modules
from logger import setup_logging
import config
from cache import CacheManager
from search import LocalSearchEngine
from clipboard import ClipboardMonitor
from api import fetch_answer_from_api
from utils import append_to_file

class ClipboardAssistant:
    """
    Main application coordinator.
    """
    def __init__(self):
        self.cache = CacheManager()
        self.search_engine = LocalSearchEngine()
        self.monitor = ClipboardMonitor(callback=self.on_clipboard_change)

    def on_clipboard_change(self, question: str) -> None:
        """
        Workflow: Cache -> Knowledge Base -> OpenRouter -> Cache + Knowledge Base -> Clipboard
        """
        answer = None
        source = "None"
        matched_q = "None"
        score = 0.0

        logging.info(f"Clipboard Content: {question}")

        # 1. Check Local Cache
        answer = self.cache.get(question)
        if answer:
            source = "Cache"
            logging.info("LOCAL MATCH FOUND")
            
        # 2. Check Local Knowledge Base
        if not answer:
            search_result = self.search_engine.search(question)
            if search_result:
                answer, score, matched_q = search_result
                source = f"Knowledge Base (score: {score:.1f})"
                
                # Save answer into cache.json
                self.cache.set(question, answer)
                
                logging.info(f"LOCAL MATCH FOUND (Matched Question: {matched_q}, Score: {score:.2f})")
                
        # 3. Call OpenRouter API
        if not answer:
            logging.info("Knowledge Base Miss - Calling API")
            print("Asking OpenRouter...")
            try:
                answer = fetch_answer_from_api(question)
                if answer:
                    source = "OpenRouter"
                    
                    # Prevent duplicates before appending
                    if self.search_engine.add_record(question, answer):
                        # Save to cache
                        self.cache.set(question, answer)
                        
                        # Append to f.txt
                        formatted_entry = f"##\n{question}\n{answer}\n\n"
                        append_to_file(config.KNOWLEDGE_FILE, formatted_entry)
                        
                        logging.info("NEW QUESTION LEARNED")
                    else:
                        logging.info("Question already learned; skipped appending.")
                        
            except Exception as e:
                logging.error(f"Failed to get answer from API: {e}")
                answer = "Error: Failed to fetch answer from API."
                source = "Error"

        # 4. Copy to Clipboard
        if answer:
            print(f"[{source}] Answer: {answer}")
            pyperclip.copy(answer)
            # Prevent clipboard monitor from instantly re-triggering
            self.monitor.ignore_content(answer)
            logging.info(f"Question: {question}\nAnswer: {answer}\nSource: {source}")
            print("Copied answer to clipboard!")
        else:
            print("Failed to generate an answer.")
            
    def start(self):
        """
        Start the application.
        """
        print("Bot is running. Copy text to get an AI answer. Press Ctrl+S to exit.")
        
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
    setup_logging()
    logging.info("Application starting...")

    # Set up global hotkey for exit
    try:
        keyboard.add_hotkey("ctrl+s", save_and_exit)
    except ImportError:
        logging.warning("Keyboard module not available or lacks permissions. Ctrl+S exit disabled.")

    app = ClipboardAssistant()
    
    try:
        app.start()
    except Exception as e:
        logging.error(f"Fatal error in main: {e}")
        os._exit(1)

if __name__ == "__main__":
    main()