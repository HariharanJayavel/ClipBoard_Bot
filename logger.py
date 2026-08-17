import logging
from logging.handlers import RotatingFileHandler
from config import LOG_FILE

def setup_logging() -> None:
    """
    Configure rotating file handler and console logging.
    Max log size: 10 MB, up to 5 backups.
    """
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # File Handler
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    # Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # Add handlers (if not already added)
    if not logger.handlers:
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    # Suppress verbose third-party logs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

def log_transaction(metrics: dict) -> None:
    """
    Outputs a professional audit-style log for a single clipboard transaction.
    """
    log_lines = []
    log_lines.append("\n======================================================================")
    log_lines.append(f"Timestamp: {metrics.get('Timestamp', 'N/A')}")
    log_lines.append("======================================================================")
    
    log_lines.append("\nINPUT\n=========================================================")
    log_lines.append(f"Question Source: {metrics.get('Question Source', 'N/A')}")
    log_lines.append(f"Raw Question Length      : {metrics.get('Raw Length', 'N/A')}")
    log_lines.append(f"Normalized Question Length: {metrics.get('Normalized Length', 'N/A')}")
    log_lines.append(f"Question Preview: {metrics.get('Question Preview', 'N/A')}")
    log_lines.append(f"Normalized Question: {metrics.get('Normalized Question', 'N/A')}")
    log_lines.append(f"Detected Category: {metrics.get('Detected Category', 'N/A')}")
    log_lines.append(f"Classification Confidence: {metrics.get('Classification Confidence', 'N/A')}")
    log_lines.append(f"Question Type: {metrics.get('Question Type', 'N/A')}")

    log_lines.append("\nQuestion Parsing\n---------------------------------------------------------")
    log_lines.append(f"Raw Length          : {metrics.get('Raw Length', 'N/A')}")
    log_lines.append(f"Question Number     : {metrics.get('Question Number', 'N/A')}")
    log_lines.append(f"Answer Marker       : {metrics.get('Answer Marker', 'N/A')}")
    log_lines.append(f"Question Cleaned    : {metrics.get('Question Cleaned', 'N/A')}")
    log_lines.append(f"Options Detected    : {metrics.get('Options Detected', '0')}")
    log_lines.append(f"Answer Valid        : {metrics.get('Answer Valid', 'N/A')}")
    log_lines.append(f"Storage Validation  : {metrics.get('Storage Validation', 'N/A')}")

    log_lines.append("\nKNOWLEDGE LOOKUP\n=========================================================")
    log_lines.append(f"Cache Match       : {metrics.get('Cache Match', 'N/A')}")
    if metrics.get('Cache Match') == 'YES':
        log_lines.append(f"Cache Source      : {metrics.get('Cache Source', 'cache.json')}")
        
    log_lines.append(f"TXT Search        : {metrics.get('TXT Search', 'N/A')}")
    if metrics.get('Matched File') and metrics.get('Matched File') != 'N/A':
        log_lines.append(f"Matched File      : {metrics.get('Matched File', 'N/A')}")
        
    log_lines.append(f"API Called        : {metrics.get('API Called', 'N/A')}")
    if metrics.get('API Called') == 'YES':
        log_lines.append(f"Primary Provider  : {metrics.get('Provider', 'N/A')}")
        if metrics.get('Fallback Provider') and metrics.get('Fallback Provider') != 'N/A':
            log_lines.append(f"Fallback Provider : {metrics.get('Fallback Provider', 'N/A')}")
            log_lines.append(f"Groq Status       : {metrics.get('Fallback Status', 'N/A')}")
            
    log_lines.append(f"\nAnswer Source     : {metrics.get('Answer Source', 'N/A')}")

    log_lines.append("\nKNOWLEDGE BASE SEARCH\n=========================================================")
    log_lines.append(f"Files Loaded: {metrics.get('Files Loaded', 'N/A')}")
    log_lines.append(f"Files Searched: {metrics.get('Files Searched', 'N/A')}")
    log_lines.append(f"Search Strategy Used: {metrics.get('Search Strategy Used', 'N/A')}")
    log_lines.append(f"Exact Match: {metrics.get('Exact Match', 'N/A')}")
    log_lines.append(f"Fuzzy Match: {metrics.get('Fuzzy Match', 'N/A')}")
    log_lines.append(f"Similarity Score: {metrics.get('Similarity Score', 'N/A')}")
    log_lines.append(f"Confidence Score: {metrics.get('Confidence Score', 'N/A')}")
    log_lines.append(f"Winning Match: {metrics.get('Winning Match', 'N/A')}")
    log_lines.append(f"Matched File: {metrics.get('Matched File', 'N/A')}")
    log_lines.append(f"Matched Category: {metrics.get('Matched Category', 'N/A')}")

    if metrics.get('API Called') == 'Yes':
        log_lines.append("\nAPI\n=========================================================")
        log_lines.append(f"Provider: {metrics.get('Provider', 'N/A')}")
        log_lines.append(f"Model: {metrics.get('Model', 'N/A')}")
        log_lines.append(f"Retries: {metrics.get('Retries', 'N/A')}")
        log_lines.append(f"Status: {metrics.get('API Status', 'N/A')}")
        log_lines.append(f"Response Length: {metrics.get('Response Length', 'N/A')}")

    log_lines.append("\nKNOWLEDGE BASE\n=========================================================")
    log_lines.append(f"Duplicate Found: {metrics.get('Duplicate Found', 'N/A')}")
    log_lines.append(f"Knowledge Updated: {metrics.get('Knowledge Updated', 'N/A')}")
    log_lines.append(f"Stored File: {metrics.get('Stored File', 'N/A')}")
    log_lines.append(f"Append Status: {metrics.get('Append Status', 'N/A')}")
    log_lines.append(f"Search Index Rebuilt: {metrics.get('Search Index Rebuilt', 'N/A')}")

    log_lines.append("\nCLIPBOARD\n=========================================================")
    log_lines.append(f"Answer Copied: {metrics.get('Answer Copied', 'N/A')}")
    log_lines.append(f"Clipboard Updated: {metrics.get('Clipboard Updated', 'N/A')}")

    log_lines.append("\nPERFORMANCE\n=========================================================")
    log_lines.append(f"Knowledge Search Time: {metrics.get('Knowledge Search Time', 'N/A')}")
    log_lines.append(f"API Time: {metrics.get('API Time', 'N/A')}")
    log_lines.append(f"File Write Time: {metrics.get('File Write Time', 'N/A')}")
    log_lines.append(f"Clipboard Time: {metrics.get('Clipboard Time', 'N/A')}")
    log_lines.append(f"Total Execution Time: {metrics.get('Total Execution Time', 'N/A')}")

    log_lines.append("\nSTATUS\n=========================================================")
    log_lines.append(f"Status: {metrics.get('Status', 'N/A')}")
    log_lines.append(f"Reason Local Answer Accepted: {metrics.get('Reason Local Answer Accepted', 'N/A')}")
    log_lines.append(f"Reason API Called: {metrics.get('Reason API Called', 'N/A')}")
    log_lines.append("=========================================================")

    # Log as a single unified string
    logging.info("\n" + "\n".join(log_lines))
