import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

# Try importing groq SDK
try:
    from groq import Groq, APIError, APIConnectionError, RateLimitError, AuthenticationError
except ImportError:
    print("[ERROR] Groq SDK is not installed.")
    print("\nPlease run:")
    print("pip install groq")
    sys.exit(1)

def print_separator():
    print("=========================================================")

def print_header(title: str):
    print_separator()
    print(title.center(57))
    print_separator()

def main():
    # Environment validation
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        print("[ERROR] .env file not found.")
        sys.exit(1)
        
    load_dotenv(env_path)
    
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", "").strip()
    
    if not api_key:
        print("[ERROR] GROQ_API_KEY is not configured or is empty.")
        sys.exit(1)
        
    if not model:
        print("[ERROR] GROQ_MODEL is not configured or is empty.")
        sys.exit(1)
        
    print_header("GROQ API CONNECTION TEST")
    print("\nConfiguration")
    print("---------------------------------------------------------")
    print(f"API Key Loaded       : YES")
    print(f"Model                : {model}")
    print("\n---------------------------------------------------------")
    
    # Initialize client
    client = Groq(api_key=api_key, timeout=30.0)
    
    print("\nConnection")
    print("---------------------------------------------------------")
    
    start_time = time.time()
    try:
        chat_completion = client.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": "Reply with exactly: GROQ_OK",
                }
            ],
            model=model,
            temperature=0.0,
            max_tokens=10,
        )
        response_text = chat_completion.choices[0].message.content.strip()
        elapsed_time = time.time() - start_time
        
        print(f"Status               : SUCCESS")
        print(f"Response             : {response_text}")
        print(f"Response Time        : {elapsed_time:.2f} seconds")
        
        print("\n---------------------------------------------------------")
        print("\nResult")
        print("---------------------------------------------------------")
        print(f"Groq API             : WORKING")
        print(f"Model                : AVAILABLE")
        print(f"Authentication       : VALID")
        print("")
        print_separator()
        sys.exit(0)
        
    except AuthenticationError:
        print(f"Status               : FAILED")
        print(f"\nError Type           : Authentication Error")
        print(f"Message              : Invalid API key or unauthorized.")
    except RateLimitError:
        print(f"Status               : FAILED")
        print(f"\nError Type           : Rate Limit / HTTP 429")
        print(f"Message              : Rate limit exceeded.")
    except APIConnectionError:
        print(f"Status               : FAILED")
        print(f"\nError Type           : Network / Timeout Error")
        print(f"Message              : Failed to connect to Groq API.")
    except APIError as e:
        # Check if it's a model not found error
        error_msg = str(e)
        if "model" in error_msg.lower():
            print(f"Status               : FAILED")
            print(f"\nError Type           : Model Error")
            print(f"Message              : Invalid model name or model unavailable.")
        else:
            print(f"Status               : FAILED")
            print(f"\nError Type           : Groq API Error")
            print(f"Message              : {e}")
    except Exception as e:
        print(f"Status               : FAILED")
        print(f"\nError Type           : Unexpected Error")
        print(f"Message              : {e}")

    print("\nResult               : Groq API is NOT working.")
    print_separator()
    sys.exit(1)

if __name__ == "__main__":
    main()
