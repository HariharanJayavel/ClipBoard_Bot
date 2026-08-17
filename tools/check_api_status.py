import os
import sys
import time
from pathlib import Path
from typing import Dict, Tuple, Any

# Ensure we use UTF-8 in the console, especially on Windows
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# Add parent directory to sys.path so we can import config and api
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import config
    from openai import OpenAI
    import openai
except ImportError as e:
    print("=========================================================")
    print("Clipboard Bot - API Status")
    print("=========================================================")
    print(f"✗ Error: Missing required dependencies or config.py: {e}")
    sys.exit(1)

def print_separator(char: str = "=", length: int = 57):
    print(char * length)

def check_configuration() -> Tuple[bool, str]:
    if not config.API_KEY:
        return False, "✗ API Key Missing (OPENROUTER_API_KEY is empty or not in .env)"
    if not config.OPENROUTER_URL:
        return False, "✗ Base URL Missing"
    if not config.MODEL_NAME:
        return False, "✗ Model Name Missing"
    return True, "Configuration Valid"

def test_api() -> Dict[str, Any]:
    client = OpenAI(
        base_url=config.OPENROUTER_URL,
        api_key=config.API_KEY,
    )
    
    result = {
        "status_code": "N/A",
        "response_time": "N/A",
        "returned": "N/A",
        "limit": "Not Available",
        "remaining": "Not Available",
        "reset": "Not Available",
        "error": None
    }
    
    try:
        t0 = time.time()
        # Use with_raw_response to access HTTP headers for rate limits
        raw_response = client.chat.completions.with_raw_response.create(
            model=config.MODEL_NAME,
            messages=[{"role": "user", "content": "Reply with exactly OK"}],
            max_tokens=5,
            temperature=0.0,
            timeout=15.0
        )
        t1 = time.time()
        
        result["response_time"] = f"{t1 - t0:.2f} seconds"
        result["status_code"] = f"{raw_response.http_response.status_code} OK"
        
        # Parse the JSON response
        parsed = raw_response.parse()
        result["returned"] = parsed.choices[0].message.content.strip()
        
        # Extract headers (OpenRouter specific headers)
        headers = raw_response.http_response.headers
        
        # OpenRouter rate limits (OpenRouter standard headers)
        if 'x-ratelimit-limit-requests' in headers:
            result["limit"] = headers.get('x-ratelimit-limit-requests', 'Not Available')
        if 'x-ratelimit-remaining-requests' in headers:
            result["remaining"] = headers.get('x-ratelimit-remaining-requests', 'Not Available')
        if 'x-ratelimit-reset-requests' in headers:
            result["reset"] = headers.get('x-ratelimit-reset-requests', 'Not Available')

    except openai.AuthenticationError as e:
        result["error"] = "✗ Invalid API Key"
    except openai.NotFoundError as e:
        result["error"] = "✗ Invalid Model Name or Endpoint"
    except openai.RateLimitError as e:
        result["error"] = "✗ Rate Limit Exceeded"
    except openai.APITimeoutError as e:
        result["error"] = "✗ Timeout"
    except openai.APIConnectionError as e:
        result["error"] = "✗ Network Connection Failed"
    except Exception as e:
        result["error"] = f"✗ OpenRouter Error: {str(e)}"
        
    return result

def main():
    print_separator("=")
    print("Clipboard Bot - API Status")
    print_separator("=")
    print("\nConfiguration")
    
    config_valid, config_msg = check_configuration()
    
    print(f"{'API Key Loaded':<21}: {'Yes' if getattr(config, 'API_KEY', '') else 'No'}")
    print(f"{'Provider':<21}: OpenRouter")
    print(f"{'Base URL':<21}: {getattr(config, 'OPENROUTER_URL', 'N/A')}")
    print(f"{'Model':<21}: {getattr(config, 'MODEL_NAME', 'N/A')}")
    
    print("\n", end="")
    print_separator("-")
    
    if not config_valid:
        print("\nConnection")
        print(f"{'Status':<21}: FAILED")
        print(f"{'Error':<21}: {config_msg}")
        print("\n", end="")
        print_separator("-")
        print("\nSummary")
        print(f"{'API Ready':<21}: NO")
        print(f"{'Clipboard Bot Ready':<21}: NO")
        print_separator("=")
        sys.exit(1)

    print("\nConnection")
    api_result = test_api()
    
    if api_result["error"]:
        print(f"{'Status':<21}: FAILED")
        print(f"{'Error':<21}: {api_result['error']}")
    else:
        print(f"{'Status':<21}: SUCCESS")
        print(f"{'HTTP Status':<21}: {api_result['status_code']}")
        print(f"{'Response Time':<21}: {api_result['response_time']}")
        
    print("\n", end="")
    print_separator("-")
    print("\nModel Response")
    print(f"{'Returned':<21}: {api_result['returned']}")
    
    print("\n", end="")
    print_separator("-")
    print("\nRate Limit Information")
    print(f"{'Limit':<21}: {api_result['limit']}")
    print(f"{'Remaining':<21}: {api_result['remaining']}")
    print(f"{'Reset':<21}: {api_result['reset']}")
    
    print("\n", end="")
    print_separator("-")
    print("\nSummary")
    is_ready = "YES" if not api_result["error"] and "OK" in api_result["returned"] else "NO"
    print(f"{'API Ready':<21}: {is_ready}")
    print(f"{'Clipboard Bot Ready':<21}: {is_ready}")
    print_separator("=")

if __name__ == "__main__":
    main()
