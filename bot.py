import os
import sys
import time
import traceback
from pathlib import Path

# --- GLOBAL CONSOLE FIX ---
# When running via pythonw.exe, run_as_admin.bat, or launch.vbs, 
# there is no console attached, so sys.stdout and sys.stderr are None.
# Any call to print() or sys.stdout.reconfigure() will raise an AttributeError,
# causing the script to crash silently before logging can even be configured.
# We must reassign them to os.devnull to ensure safe execution in background.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# Set up logging FIRST, before importing any third-party or custom modules
# that might throw exceptions during initialization.
try:
    from logger import setup_logging, log_transaction
    setup_logging()
    import logging
except Exception as e:
    # If logging fails, write a fatal error to the current directory
    with open("startup_fatal_error.log", "w") as f:
        f.write(f"FATAL: Failed to initialize logging: {e}\n{traceback.format_exc()}")
    os._exit(1)

# Now safely import the remaining modules inside a global exception handler
try:
    import keyboard
    import pyperclip
    import threading
    import queue

    import config
    from search import GlobalKnowledgeIndex
    from clipboard import ClipboardMonitor
    from api import fetch_answer_from_api, log_final_session_summary
    from utils import normalize_text, clean_raw_question, timestamp
    from cache import CacheManager
except Exception as e:
    logging.critical(f"FATAL: Failed to import modules: {e}\n{traceback.format_exc()}")
    os._exit(1)

class ClipboardAssistant:
    """
    Main application coordinator.
    Offline-First Intelligent Clipboard Assistant.
    """
    def __init__(self, search_engine):
        self.search_engine = search_engine
        self.cache_manager = CacheManager()
        self.monitor = ClipboardMonitor(callback=self.on_clipboard_change)
        self.queue = queue.Queue()
        self.shutdown_event = threading.Event()
        self.api_only_mode = False
        
        # Start the single persistent daemon worker thread
        self.worker_thread = threading.Thread(
            target=self._queue_worker,
            name="QueueWorkerThread",
            daemon=True
        )
        self.worker_thread.start()

    def pause_monitor(self):
        self.monitor.paused = True
        logging.info("Clipboard Bot Paused")
        print("[INFO] Clipboard Bot Paused")

    def resume_monitor(self):
        self.monitor.paused = False
        logging.info("Clipboard Bot Resumed")
        print("[INFO] Clipboard Bot Resumed")

    def clear_clipboard(self):
        self.monitor.mark_bot_write("")
        pyperclip.copy("")
        self.monitor.ignore_content("")
        logging.info("Clipboard Cleared")
        print("[INFO] Clipboard Cleared")

    def enable_api_only_mode(self):
        self.api_only_mode = True
        logging.info("[MODE] API-ONLY MODE ENABLED")
        print("[MODE] API-ONLY MODE ENABLED")

    def enable_normal_mode(self):
        self.api_only_mode = False
        logging.info("[MODE] NORMAL MODE ENABLED")
        print("[MODE] NORMAL MODE ENABLED")

    def _queue_worker(self) -> None:
        """
        Daemon thread worker function that processes questions sequentially from the queue.
        """
        while not self.shutdown_event.is_set():
            try:
                # Block for 0.5s waiting for a new question
                item = self.queue.get(timeout=0.5)
                if item is None:
                    self.queue.task_done()
                    continue
                
                question, start_time = item
                logging.info(f"[INFO] Processing queued question. Queue size: {self.queue.qsize()}")
                
                try:
                    self._process_question(question, start_time)
                except Exception as e:
                    logging.error(f"Error in queue worker processing: {e}\nStack Trace:\n{traceback.format_exc()}")
                finally:
                    self.queue.task_done()
                    logging.info("[INFO] Question processing completed.")
                    
            except queue.Empty:
                continue
            except Exception as e:
                logging.error(f"Queue worker thread encountered an exception: {e}\nStack Trace:\n{traceback.format_exc()}")

    def _process_question(self, question: str, start_time: float) -> None:
        """
        Background thread function to process the question without blocking the monitor.
        """
        try:
            if self.api_only_mode:
                logging.info("Mode: API-ONLY\nSource: API")
                print("Mode: API-ONLY\nSource: API")
                
                api_start = time.time()
                answer = None
                api_metadata = {}
                try:
                    answer, api_metadata = fetch_answer_from_api(question)
                except Exception as e:
                    logging.error(f"Failed to get answer from API in API-only mode: {e}")
                    
                provider = api_metadata.get("Final Answer Source", "N/A")
                if provider == "OpenRouter":
                    model = api_metadata.get("Model", "N/A")
                    status = api_metadata.get("API Status", "N/A")
                elif provider == "Groq":
                    model = api_metadata.get("Fallback Model", "N/A")
                    status = api_metadata.get("Fallback Status", "N/A")
                else:
                    provider = "N/A"
                    model = "N/A"
                    status = "FAILED"
                    
                logging.info(f"Mode: API-ONLY\nProvider: {provider}\nModel: {model}\nStatus: {status}")
                print(f"Mode: API-ONLY\nProvider: {provider}\nModel: {model}\nStatus: {status}")
                
                if answer and not answer.startswith("Error:"):
                    # Append to api_only_reference.txt
                    try:
                        ref_path = config.DATA_DIR / "api_only_reference.txt"
                        formatted_entry = f"##\n{question}\n{answer}\n\n"
                        from utils import append_to_file
                        append_to_file(ref_path, formatted_entry)
                    except Exception as e:
                        logging.error(f"Failed to write to api_only_reference.txt: {e}")
                    
                    # Copy to clipboard
                    self.monitor.mark_bot_write(answer)
                    self.monitor.ignore_content(answer)
                    pyperclip.copy(answer)
                    print("[SUCCESS] Answer Copied To Clipboard")
                else:
                    print("Failed to generate an answer.")
                
                return

            clean_q, parse_metrics = clean_raw_question(question)
            q_norm = normalize_text(clean_q)

            # Initialize logging variables
            metrics = {
                "Timestamp": timestamp(),
                "Question Source": "Clipboard",
                "Raw Length": parse_metrics.get("Raw Length", "N/A"),
                "Normalized Length": parse_metrics.get("Normalized Length", "N/A"),
                "Question Number": parse_metrics.get("Question Number", "N/A"),
                "Answer Marker": parse_metrics.get("Answer Marker", "N/A"),
                "Question Cleaned": parse_metrics.get("Question Cleaned", "N/A"),
                "Options Detected": parse_metrics.get("Options Detected", "0"),
                "Answer Valid": "N/A",
                "Storage Validation": "N/A",
                "Question Preview": (question[:97] + '...') if len(question) > 100 else question,
                "Normalized Question": q_norm,
                "Detected Category": "N/A",
                "Classification Confidence": "N/A",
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
                "Fallback Used": "No",
                "Fallback Provider": "N/A",
                "Fallback Model": "N/A",
                "Fallback Status": "N/A",
                "Final Answer Source": "N/A",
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
                "Status": "FAILED",
                "Cache Match": "NO",
                "Cache Source": "N/A",
                "TXT Search": "SKIPPED",
                "Answer Source": "N/A"
            }

            # 0. Initial Classification based on question
            cat_file, cat_conf = self.search_engine.classify_question(question)
            metrics["Detected Category"] = cat_file.replace('.txt', '').upper()
            metrics["Classification Confidence"] = cat_conf

            # 0. Check Cache First
            answer = self.cache_manager.get(clean_q)
            if answer:
                metrics["Cache Match"] = "YES"
                metrics["Cache Source"] = "cache.json"
                metrics["TXT Search"] = "SKIPPED"
                metrics["API Called"] = "NO"
                metrics["Answer Source"] = "CACHE"
                metrics["Knowledge Search Time"] = f"{(time.time() - start_time) * 1000:.2f} ms"
            else:
                # 1. Check Global Knowledge Index (TXT Files)
                metrics["TXT Search"] = "YES"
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
                        metrics["API Called"] = "NO"
                        metrics["Answer Source"] = "TXT"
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
                    
            # 2. Call API if not found
            if not answer:
                metrics["API Called"] = "YES"
                if metrics["Reason API Called"] == "N/A":
                    metrics["Reason API Called"] = "No acceptable local match found"
                print("Searching locally failed or lacked confidence. Asking API...")
                
                api_start = time.time()
                try:
                    answer, api_metadata = fetch_answer_from_api(question)
                    metrics.update(api_metadata)
                    
                    api_time = time.time() - api_start
                    metrics["API Time"] = f"{api_time:.2f} seconds"
                    
                    if answer:
                        metrics["Response Length"] = str(len(answer))
                        self.cache_manager.set(clean_q, answer)
                        
                        provider_used = metrics.get('Provider', 'OPENROUTER')
                        if metrics.get('Fallback Used') == 'Yes':
                            provider_used = metrics.get('Fallback Provider', 'GROQ')
                        metrics["Answer Source"] = provider_used.upper()
                        
                        # Append into the appropriate category file & update Global Index
                        fw_start = time.time()
                        added, file_name = self.search_engine.add_record(clean_q, answer)
                        metrics["File Write Time"] = f"{(time.time() - fw_start) * 1000:.2f} ms"
                        
                        if added:
                            metrics["Knowledge Updated"] = "Yes"
                            metrics["Stored File"] = file_name
                            metrics["Append Status"] = "Success"
                            metrics["Search Index Rebuilt"] = "Yes"
                            metrics["Storage Validation"] = "PASSED"
                            metrics["Answer Valid"] = "YES"
                        else:
                            metrics["Knowledge Updated"] = "No"
                            if "Duplicate" in file_name:
                                metrics["Duplicate Found"] = "Yes"
                                metrics["Append Status"] = "Duplicate"
                                metrics["Storage Validation"] = "PASSED (Skipped Write)"
                                metrics["Answer Valid"] = "YES"
                            else:
                                metrics["Storage Validation"] = "FAILED"
                                metrics["Append Status"] = f"Failed: {file_name}"
                                if "Invalid API Answer" in file_name:
                                    metrics["Answer Valid"] = "NO"
                                    logging.warning("Invalid API Answer - Knowledge Base Update Skipped")
                                else:
                                    metrics["Answer Valid"] = "YES"
                            
                except Exception as e:
                    metrics["API Time"] = f"{time.time() - api_start:.2f} seconds"
                    metrics["API Status"] = "Error"
                    logging.error(f"Failed to get answer from API: {e}")
                    answer = "Error: Failed to fetch answer from API."

            # 3. Handle Answer & Copy to Clipboard
            storage_failed = (metrics.get("Storage Validation") == "FAILED")
            
            if answer and not answer.startswith("Error:"):
                clip_t0 = time.time()
                # Mark the answer BEFORE copying so the monitor knows to skip it
                self.monitor.mark_bot_write(answer)
                self.monitor.ignore_content(answer)
                pyperclip.copy(answer)
                metrics["Clipboard Time"] = f"{(time.time() - clip_t0) * 1000:.2f} ms"
                metrics["Answer Copied"] = "Yes"
                metrics["Clipboard Updated"] = "Yes"
                
                if storage_failed:
                    metrics["Status"] = "PARTIAL_SUCCESS"
                else:
                    metrics["Status"] = "SUCCESS"
                print("[SUCCESS] Answer Copied To Clipboard")
                
                if metrics.get("Cache Match") == "YES":
                    src = "cache.json"
                elif metrics.get("Answer Source") == "TXT":
                    src = metrics.get("Matched File", "local txt")
                elif metrics.get("API Called") == "YES":
                    src = "API"
                else:
                    src = "Unknown"
                logging.info(f"Mode: NORMAL\nSource: {src}")
                print(f"Mode: NORMAL\nSource: {src}")
            else:
                metrics["Status"] = "FAILED"
                print("Failed to generate an answer.")
                
            metrics["Total Execution Time"] = f"{time.time() - start_time:.2f} seconds"
            log_transaction(metrics)

        except Exception as e:
            logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")

    def on_clipboard_change(self, question: str) -> None:
        """
        Add the question to the processing queue to be executed sequentially.
        """
        start_time = time.time()
        logging.info(f"[INFO] Clipboard question queued. Queue size: {self.queue.qsize() + 1}")
        self.queue.put((question, start_time))
            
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
    try:
        log_final_session_summary()
    except Exception as e:
        logging.error(f"Failed to log final session summary: {e}")
    os._exit(0)

def perform_startup_audit():
    """
    Performs a thorough startup audit and logs exactly where startup stops if an error occurs.
    """
    audit_lines = [
        "=========================================",
        "Clipboard Bot Startup",
        "========================================="
    ]
    
    try:
        audit_lines.append(f"Python Version             : {sys.version.split(' ')[0]}")
        audit_lines.append(f"Current Working Directory  : {os.getcwd()}")
        audit_lines.append(f"Project Root               : {config.BASE_DIR}")
        
        audit_lines.append(f"Data Folder Found          : {'Yes' if config.DATA_DIR.exists() else 'No'}")
        audit_lines.append(f"Logs Folder Found          : {'Yes' if config.LOGS_DIR.exists() else 'No'}")
        
        env_path = config.BASE_DIR / ".env"
        audit_lines.append(f".env Loaded                : {'Yes' if env_path.exists() else 'No'}")
        
        openrouter_configured = bool(getattr(config, 'API_KEY', ''))
        groq_configured = bool(getattr(config, 'GROQ_API_KEY', ''))
        audit_lines.append(f"OpenRouter Configured      : {'Yes' if openrouter_configured else 'No'}")
        audit_lines.append(f"Groq Configured            : {'Yes' if groq_configured else 'No'}")
        
        if not openrouter_configured and not groq_configured:
            audit_lines.append("API Error                  : Neither OpenRouter nor Groq is configured!")
            raise Exception("Neither OPENROUTER_API_KEY nor GROQ_API_KEY is configured.")
        
        try:
            # Simple check if keyboard is accessible
            keyboard.is_pressed('ctrl')
            audit_lines.append("Keyboard Initialized       : Yes")
        except Exception as e:
            audit_lines.append(f"Keyboard Initialized       : Error - {e}")
            
        try:
            # Simple check if clipboard is accessible
            pyperclip.paste()
            audit_lines.append("Clipboard Initialized      : Yes")
        except Exception as e:
            audit_lines.append(f"Clipboard Initialized      : Error - {e}")
            
        try:
            search_engine = GlobalKnowledgeIndex()
            audit_lines.append(f"Knowledge Base Loaded      : Yes ({getattr(search_engine, 'files_loaded', 0)} files)")
        except Exception as e:
            audit_lines.append(f"Knowledge Base Loaded      : Error - {e}")
            raise e
            
        audit_lines.append("Monitoring Started         : Yes")
        audit_lines.append("=========================================")
        logging.info("\n" + "\n".join(audit_lines))
        
        return search_engine
    except Exception as e:
        audit_lines.append(f"STARTUP FAILED AT          : {type(e).__name__} - {e}")
        audit_lines.append("=========================================")
        logging.critical("\n" + "\n".join(audit_lines))
        logging.critical(f"Stack Trace:\n{traceback.format_exc()}")
        os._exit(1)

def main():
    logging.info("Application starting...")
    search_engine = perform_startup_audit()

    # Set up global hotkeys
    app = ClipboardAssistant(search_engine)
    try:
        keyboard.add_hotkey("ctrl+s", save_and_exit)
        keyboard.add_hotkey(82, app.pause_monitor)
        keyboard.add_hotkey("end", app.resume_monitor)
        keyboard.add_hotkey("insert", app.clear_clipboard)
        keyboard.add_hotkey("F7", app.enable_api_only_mode)
        keyboard.add_hotkey("F6", app.enable_normal_mode)
    except ImportError:
        msg = (
            "\n[WARNING] Global hotkeys could not be registered.\n"
            "[WARNING] Administrator privileges may be required.\n"
            "[WARNING] Please try running the bot using run_as_admin.bat"
        )
        logging.warning(msg)
        print(msg)
    except Exception as e:
        msg = (
            f"\n[WARNING] Keyboard module encountered an error binding hotkeys: {e}\n"
            "[WARNING] Administrator privileges may be required.\n"
            "[WARNING] Please try running the bot using run_as_admin.bat"
        )
        logging.warning(msg)
        print(msg)

    try:
        app.start()
    except Exception as e:
        logging.error(f"Fatal error in main: {e}")
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        os._exit(1)

if __name__ == "__main__":
    main()