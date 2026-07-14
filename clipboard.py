import time
import logging
import pyperclip
from typing import Callable
import config

class ClipboardMonitor:
    """
    Monitors the Windows clipboard for text changes.
    Ignores empty content and short text.
    Triggers a callback when valid new text is detected.
    """
    def __init__(self, callback: Callable[[str], None]) -> None:
        self.callback = callback
        self.last_content = ""

    def start(self) -> None:
        """
        Start the monitoring loop.
        """
        logging.info("Starting clipboard monitor...")
        
        while True:
            try:
                current_content = pyperclip.paste()
                
                # Check if it's string (could be file/image in clipboard) and valid
                if isinstance(current_content, str):
                    current_content = current_content.strip()
                    
                    if (current_content and 
                        len(current_content) > 3 and 
                        current_content != self.last_content):
                        
                        logging.info(f"Detected new clipboard content (length: {len(current_content)})")
                        print(f"\n[Detected new clipboard text]: {current_content[:50]}...")
                        
                        # Trigger callback
                        self.callback(current_content)
                        
                        # Set to prevent re-triggering on our own copied answers
                        self.last_content = pyperclip.paste().strip()
                        
            except Exception as e:
                logging.error(f"Error reading clipboard: {e}")
                time.sleep(1.0) # Backoff on error
                
            time.sleep(config.POLLING_INTERVAL)

    def ignore_content(self, text: str) -> None:
        """
        Explicitly tell the monitor to ignore a specific string (e.g. an answer we just copied).
        """
        self.last_content = text.strip()
