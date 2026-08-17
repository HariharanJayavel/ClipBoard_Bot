import time
import logging
import pyperclip
import threading
import traceback
from typing import Callable, Optional
import config

class ClipboardMonitor:
    """
    Monitors the Windows clipboard for text changes.
    Ignores empty content, short text, and bot-generated clipboard writes.
    Triggers a callback when valid new USER text is detected.
    """
    def __init__(self, callback: Callable[[str], None]) -> None:
        self.callback = callback
        self.last_content = ""
        self.paused = False
        
        # Thread-safe bot-write tracking
        self._lock = threading.Lock()
        self._bot_content: Optional[str] = None  # Exact text the bot is about to copy

    def mark_bot_write(self, text: str) -> None:
        """
        Called by the bot BEFORE pyperclip.copy(answer).
        Registers the exact text so the monitor can recognize and skip it.
        Thread-safe.
        """
        with self._lock:
            self._bot_content = text.strip() if text else None

    def ignore_content(self, text: str) -> None:
        """
        Explicitly tell the monitor to ignore a specific string.
        This is used for control actions (e.g., Insert clear clipboard).
        Also sets the bot-write marker for backward compatibility.
        """
        stripped = text.strip() if text else ""
        with self._lock:
            self._bot_content = stripped if stripped else None
        self.last_content = stripped

    def _is_bot_generated(self, content: str) -> bool:
        """
        Check if the clipboard content matches a pending bot-write.
        If it matches, clear the marker (the bot event has been observed).
        Thread-safe.
        """
        with self._lock:
            if self._bot_content is not None and content == self._bot_content:
                self._bot_content = None  # Consumed — clear the marker
                return True
            return False

    def start(self) -> None:
        """
        Start the monitoring loop.
        """
        logging.info("Starting clipboard monitor...")
        
        while True:
            if self.paused:
                time.sleep(config.POLLING_INTERVAL)
                continue

            try:
                current_content = pyperclip.paste()
                
                # Check if it's string (could be file/image in clipboard) and valid
                if isinstance(current_content, str):
                    current_content = current_content.strip()
                    
                    # Skip empty or very short content
                    if not current_content or len(current_content) <= 3:
                        time.sleep(config.POLLING_INTERVAL)
                        continue
                    
                    # Skip if identical to the last processed content
                    if current_content == self.last_content:
                        time.sleep(config.POLLING_INTERVAL)
                        continue
                    
                    # Check if this was a bot-generated clipboard write
                    if self._is_bot_generated(current_content):
                        logging.info(
                            f"CLIPBOARD EVENT | Content Length: {len(current_content)} | "
                            f"Event Source: BOT | Action: IGNORED | "
                            f"Reason: Bot-generated clipboard update"
                        )
                        self.last_content = current_content
                        time.sleep(config.POLLING_INTERVAL)
                        continue
                    
                    # This is a genuine USER clipboard change
                    logging.info(
                        f"CLIPBOARD EVENT | Content Length: {len(current_content)} | "
                        f"Event Source: USER | Action: PROCESSING"
                    )
                    print(f"\n[Detected new clipboard text]: {current_content[:50]}...")
                    
                    # Trigger callback
                    self.callback(current_content)
                    
                    # Update last_content to the current clipboard state
                    # (which may have been changed by the bot during processing)
                    self.last_content = pyperclip.paste().strip()
                        
            except pyperclip.PyperclipWindowsException as e:
                # Silently ignore standard Windows clipboard locking errors
                pass
            except Exception as e:
                if "Access is denied" not in str(e):
                    logging.error(f"Error reading clipboard: {e}")
                    logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
                time.sleep(0.5) # Short Backoff on error
                
            time.sleep(config.POLLING_INTERVAL)
