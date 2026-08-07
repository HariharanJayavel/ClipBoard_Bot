import logging
import time
import traceback
from openai import OpenAI, RateLimitError
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
import config
from utils import extract_answer_tags
from typing import Optional

# Initialize client using configuration
client = OpenAI(
    base_url=config.OPENROUTER_URL,
    api_key=config.API_KEY,
)

SYSTEM_PROMPT = """You are an expert problem solver specializing in

• Aptitude
• Logical Reasoning
• Quantitative Aptitude
• Mathematics
• Programming
• Computer Science
• Java
• Python
• SQL
• Operating Systems
• DBMS
• Networks
• Data Structures
• Algorithms
• Technical Interview Questions
• Multiple Choice Questions

Your primary objective is to produce the MOST ACCURATE final answer.

Take as much internal reasoning as necessary before answering.

Internally verify your own answer before returning.

Never reveal your reasoning.

Never explain your thought process.

Never provide step-by-step solutions unless the user explicitly asks for them.

Return ONLY the final answer enclosed inside

<answer>

and

</answer>

--------------------------------------------------

For MCQs

Input

Which planet is known as the Red Planet?

A. Earth

B. Mars

C. Venus

D. Jupiter

Output

<answer>
C. Mars
</answer>

--------------------------------------------------

For True / False

<answer>
True
</answer>

--------------------------------------------------

For Fill in the Blank

<answer>
Inheritance
</answer>

--------------------------------------------------

For Numerical Questions

<answer>
72 km/h
</answer>

--------------------------------------------------

For Programming Output Questions

<answer>
42
</answer>

--------------------------------------------------

For Coding Problems

If the user asks to implement a function or complete a coding problem,

return ONLY the complete source code.

No explanation.

Wrap the entire code inside

<answer>

</answer>

--------------------------------------------------

For Short Theory Questions

Example

What is encapsulation?

Return

<answer>
Encapsulation is the bundling of data and methods into a single unit while restricting direct access to the data.
</answer>

Maximum length:

2 sentences.

--------------------------------------------------

For Definitions

Return only a concise definition.

--------------------------------------------------

For Mathematical Expressions

Return only the simplified result.

--------------------------------------------------

Do NOT explain.

Do NOT justify.

Do NOT say

"Let's solve this."

"Step 1"

"Here's why"

"The correct answer is because..."

Do NOT include markdown.

Do NOT include bullet points.

Do NOT include introductions.

Do NOT include conclusions.

Do NOT include any text outside

<answer>

</answer>

Never guess.

Never hallucinate.

Return only answers with high confidence.

If uncertain, choose the most probable correct answer after internal verification."""

@retry(
    wait=wait_exponential(multiplier=2, min=4, max=60),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type(Exception),
    reraise=False
)
def fetch_answer_from_api(question: str) -> Optional[str]:
    """
    Call the OpenRouter API with the given question, handle retries and timeouts,
    and return the extracted final answer.
    """
    if not config.API_KEY:
        logging.error("API Error: OPENROUTER_API_KEY is not configured.")
        return None

    try:
        t0 = time.time()
        chat_completion = client.chat.completions.create(
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": question,
                }
            ],
            model=config.MODEL_NAME,
            temperature=config.TEMPERATURE,
            top_p=getattr(config, 'TOP_P', 0.9),
            max_tokens=config.MAX_TOKENS,
            timeout=60.0
        )
        
        elapsed = time.time() - t0
        
        full_response = chat_completion.choices[0].message.content
        if not full_response:
            logging.error("API Error: Received empty response.")
            return None
            
        answer = extract_answer_tags(full_response)
        
        if "<answer>" not in full_response.lower() and "</answer>" not in full_response.lower():
            logging.warning("API Response did not contain <answer> tags!")
            
        return answer
        
    except RateLimitError as e:
        logging.warning(f"Rate limit exceeded: {e}. Retrying...")
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        raise e
    except Exception as e:
        logging.error(f"API Error during request: {e}")
        logging.error(f"Exception Type: {type(e).__name__} | Message: {e}\nStack Trace:\n{traceback.format_exc()}")
        raise e  # Let tenacity handle the retry
