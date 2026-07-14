# Clipboard Assistant

An offline-first intelligent clipboard assistant built with Python. 
It continuously monitors your clipboard, answering questions via a local knowledge base, a local cache, and finally falling back to the OpenRouter API if no local answer is found.

## Features
- **Offline First:** Searches a local `knowledge.txt` and `cache.json` before hitting the network.
- **Fuzzy Matching:** Uses `RapidFuzz` for robust text matching against the local knowledge base.
- **Smart Clipboard Monitoring:** Ignores empty or excessively short clipboard texts and avoids re-triggering on its own answers.
- **Robust API Client:** Retries with exponential backoff on API failures.
- **Auto-Caching:** Automatically stores new answers in a local JSON cache.

## Folder Structure

```
Bot/
├── bot.py                 # Main application coordinator
├── config.py              # Configuration and environment settings
├── clipboard.py           # Clipboard monitoring logic
├── search.py              # Local knowledge base search engine
├── api.py                 # OpenRouter API client
├── cache.py               # Local JSON cache management
├── logger.py              # Rotating file logger
├── utils.py               # Helper functions
│
├── data/                  # Persistent data folder
│   ├── knowledge.txt      # Manual knowledge base (Question, Answer, alternate lines)
│   └── cache.json         # Auto-generated cache file
│
├── logs/                  # Log folder
│   └── app.log            # Application logs
│
├── requirements.txt       # Dependencies
└── README.md              # This file
```

## Requirements
- Python 3.8+
- Dependencies listed in `requirements.txt`

## Installation

1. Clone or extract this repository to your preferred location.
2. Install the required packages:
   ```bash
   pip install -r requirements.txt
   ```
3. Set up your environment variables. Create a `.env` file in the root directory:
   ```env
   OPENROUTER_API_KEY=your_api_key_here
   ```

## Configuration

Settings can be adjusted in `config.py`:
- `POLLING_INTERVAL`: How often the clipboard is checked (default 0.5s).
- `SIMILARITY_THRESHOLD`: The score required for a fuzzy match in the knowledge base (default 85.0).
- `MODEL_NAME`: The model used by OpenRouter.

## Usage

Run the main application:

```bash
python bot.py
```

- When the bot is running, copy any question to your clipboard.
- The assistant will search its cache and knowledge base. If not found, it queries the AI.
- The answer is automatically copied to your clipboard.
- To exit the program, press `Ctrl+S` (requires terminal focus or elevated permissions).
