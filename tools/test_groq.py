import os
import sys
import time
import json
import re
import random
import argparse
from pathlib import Path
from dotenv import load_dotenv

# Ensure we use UTF-8 in the console
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# Add parent directory to sys.path so we can import config and api
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Load environment variables
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

# Import config and api from the workspace if available, else use fallbacks
try:
    import config
    TEMPERATURE = getattr(config, "TEMPERATURE", 0.1)
    TOP_P = getattr(config, "TOP_P", 0.9)
    MAX_TOKENS = getattr(config, "MAX_TOKENS", 2048)
except ImportError:
    TEMPERATURE = 0.1
    TOP_P = 0.9
    MAX_TOKENS = 2048

try:
    import api
    SYSTEM_PROMPT = getattr(api, "SYSTEM_PROMPT", "")
except ImportError:
    SYSTEM_PROMPT = """You are an expert problem solver specializing in technical topics.
Your primary objective is to produce the MOST ACCURATE final answer.
Return ONLY the final answer enclosed inside <answer> and </answer>."""

# Initialize OpenAI client pointing to Groq's endpoint
try:
    from openai import OpenAI
    client = OpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=GROQ_API_KEY
    )
except ImportError:
    print("[ERROR] openai Python package is required. Please install it using: pip install openai")
    sys.exit(1)

def load_category_questions(filepath: Path) -> list:
    if not filepath.exists():
        print(f"[WARNING] File {filepath} not found.")
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"[ERROR] Failed to read {filepath}: {e}")
        return []

    content = content.replace('\r\n', '\n').replace('\r', '\n')
    blocks = content.split("##")
    
    questions = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        
        lines = block.split('\n', 1)
        if len(lines) >= 1:
            q_text = lines[0].strip()
            a_text = lines[1].strip() if len(lines) > 1 else ""
            if q_text and a_text:
                questions.append((q_text, a_text))
    return questions

def extract_answer_tags(content: str) -> tuple:
    """
    Extracts answer between <answer> and </answer> tags.
    Returns (extracted_content, status).
    """
    match = re.search(r'<answer>(.*?)</answer>', content, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip(), "SUCCESS"
    return content.strip(), "FORMAT FAILURE"

def parse_option(ans: str) -> tuple:
    """
    Tries to parse option prefix (a-e or 1-4) from answer.
    Returns (option_prefix, option_text).
    """
    match = re.match(r'^([a-e1-4])[\s.)-]+(.*)$', ans, re.IGNORECASE)
    if match:
        return match.group(1).lower(), match.group(2).strip().lower()
    return None, ans.strip().lower()

def evaluate_mcq(model_ans: str, expected_ans: str) -> tuple:
    m_clean = model_ans.strip()
    e_clean = expected_ans.strip()
    
    if m_clean.lower() == e_clean.lower():
        return "PASS", ""
        
    m_opt, m_txt = parse_option(m_clean)
    e_opt, e_txt = parse_option(e_clean)
    
    if e_opt:
        m_opt_only = m_clean.strip().strip('.').strip(')').strip(']').lower()
        if m_opt_only == e_opt:
            return "PASS", f"Matched option letter '{e_opt.upper()}'."
            
        if m_clean.lower() == e_txt:
            return "PASS", f"Matched option text '{e_txt}'."
            
        if m_opt:
            if m_opt == e_opt:
                return "PASS", f"Matched option letter '{e_opt.upper()}' with text '{m_txt}'."
            if m_txt == e_txt:
                return "PASS", f"Matched option text '{e_txt}' with letter '{m_opt.upper()}'."
                
        # Check for ambiguity: multiple options mentioned
        opts_mentioned = re.findall(r'\b[a-e1-4]\b', m_clean.lower())
        if len(set(opts_mentioned)) > 1:
            return "FAIL", f"Ambiguous answer (mentions multiple options: {', '.join(set(opts_mentioned))})."

    # Fallback to alphanumeric-only match
    m_alnum = re.sub(r'[^a-zA-Z0-9]', '', m_clean).lower()
    e_alnum = re.sub(r'[^a-zA-Z0-9]', '', e_clean).lower()
    if m_alnum == e_alnum and m_alnum:
        return "PASS", ""
        
    # Substring check for short answers / MCQs without options
    m_lower = m_clean.lower()
    e_lower = e_clean.lower()
    if e_lower and m_lower and (e_lower in m_lower or m_lower in e_lower):
        return "REVIEW REQUIRED", "Potential answer overlap. Manual review required."
        
    return "FAIL", f"Expected '{expected_ans}', got '{model_ans}'."

def evaluate_numerical(model_ans: str, expected_ans: str) -> tuple:
    m_clean = model_ans.strip()
    e_clean = expected_ans.strip()
    
    if m_clean.lower() == e_clean.lower():
        return "PASS", ""
        
    def clean_units(val):
        val = val.lower()
        val = re.sub(r'\s*(?:km/h|km/hr|km/hour|kilometers per hour|kilometers/hour|km|meters|m|sec|seconds|s|hr|hours|h)\b', '', val)
        val = re.sub(r'[^\w.,-]', '', val)
        return val.strip()
        
    m_norm = clean_units(m_clean)
    e_norm = clean_units(e_clean)
    
    if m_norm == e_norm and m_norm:
        return "PASS", ""
        
    try:
        m_num = re.findall(r'-?\d+(?:\.\d+)?', m_norm)
        e_num = re.findall(r'-?\d+(?:\.\d+)?', e_norm)
        if m_num and e_num:
            if float(m_num[0]) == float(e_num[0]):
                return "PASS", f"Numerically equivalent: {m_num[0]} == {e_num[0]}"
    except Exception:
        pass
        
    if e_norm and m_norm and (e_norm in m_norm or m_norm in e_norm):
        return "REVIEW REQUIRED", "Potential numerical equivalence. Manual review required."
        
    return "FAIL", f"Expected '{expected_ans}', got '{model_ans}'."

def evaluate_programming(model_ans: str, expected_ans: str) -> tuple:
    m_clean = model_ans.strip()
    e_clean = expected_ans.strip()
    
    if not m_clean:
        return "FAIL", "No code provided."
        
    if m_clean.lower() == e_clean.lower():
        return "PASS", ""
        
    if len(e_clean) < 30 and "\n" not in e_clean:
        mcq_res, _ = evaluate_mcq(model_ans, expected_ans)
        if mcq_res == "PASS":
            return "PASS", ""
        num_res, _ = evaluate_numerical(model_ans, expected_ans)
        if num_res == "PASS":
            return "PASS", ""
        if num_res == "REVIEW REQUIRED":
            return "REVIEW REQUIRED", "Potential numerical output format difference."
        return "FAIL", "Programming output mismatch."
        
    def normalize_code(code_str):
        lines = code_str.split('\n')
        clean_lines = []
        for line in lines:
            line_no_comment = line.split('#')[0].split('//')[0].strip()
            if line_no_comment:
                line_no_comment = re.sub(r'\s+', ' ', line_no_comment)
                clean_lines.append(line_no_comment)
        return "\n".join(clean_lines)

    m_norm = normalize_code(m_clean)
    e_norm = normalize_code(e_clean)
    
    if m_norm == e_norm:
        return "PASS", "Code matches after normalizing whitespace and comments."
        
    keywords = ["def", "class", "public", "void", "fn", "function", "var", "val", "import", "return", "select", "from", "where", "#include", "int", "char", "print"]
    m_lower = m_clean.lower()
    has_code_keywords = any(k in m_lower for k in keywords)
    
    if not has_code_keywords:
        return "FAIL", "Response does not appear to contain valid source code."
        
    return "REVIEW REQUIRED", "Code has structural differences. Manual verification required."

def evaluate_2marks(model_ans: str, expected_ans: str) -> tuple:
    m_clean = model_ans.strip().lower()
    e_clean = expected_ans.strip().lower()
    
    if m_clean == e_clean:
        return "PASS", "Exact match."
        
    stopwords = {
        "the", "is", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "with", "by", 
        "about", "against", "between", "into", "through", "during", "before", "after", "above", 
        "below", "from", "up", "down", "of", "off", "over", "under", "again", "further", "then", 
        "once", "here", "there", "when", "where", "why", "how", "all", "any", "both", "each", 
        "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only", "own", "same", 
        "so", "than", "too", "very", "s", "t", "can", "will", "just", "don", "should", "now"
    }
    
    def get_keywords(text):
        words = re.findall(r'\b[a-z]{3,}\b', text)
        return set(w for w in words if w not in stopwords)
        
    m_words = get_keywords(m_clean)
    e_words = get_keywords(e_clean)
    
    if not e_words:
        return ("PASS" if m_clean == e_clean else "FAIL"), "Empty expected keywords."
        
    intersection = m_words.intersection(e_words)
    overlap_ratio = len(intersection) / len(e_words)
    
    if overlap_ratio >= 0.75:
        return "PASS", f"High keyword overlap ({overlap_ratio:.1%})."
    elif overlap_ratio >= 0.35:
        return "REVIEW REQUIRED", f"Moderate keyword overlap ({overlap_ratio:.1%}). Manual review recommended."
    else:
        return "FAIL", f"Low keyword overlap ({overlap_ratio:.1%}). Missing key concepts: {list(e_words - m_words)[:5]}"

def extract_usage(response) -> tuple:
    if not response or not hasattr(response, "usage") or response.usage is None:
        return "UNAVAILABLE", None, None, None
        
    usage = response.usage
    if isinstance(usage, dict):
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
    else:
        prompt_tokens = getattr(usage, "prompt_tokens", None)
        completion_tokens = getattr(usage, "completion_tokens", None)
        total_tokens = getattr(usage, "total_tokens", None)
        
    if prompt_tokens is None or completion_tokens is None or total_tokens is None:
        return "UNAVAILABLE", None, None, None
        
    return "AVAILABLE", prompt_tokens, completion_tokens, total_tokens

def call_groq_with_retry(messages, model, temperature, top_p, max_tokens, max_retries, delay_between) -> tuple:
    backoff = 2.0
    import openai
    for attempt in range(max_retries + 1):
        try:
            if attempt > 0:
                sleep_time = backoff * (2 ** (attempt - 1))
                print(f"\n[WARNING] Rate limit encountered (429). Retrying in {sleep_time:.2f} seconds...")
                time.sleep(sleep_time)
                
            response = client.chat.completions.create(
                messages=messages,
                model=model,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                timeout=60.0
            )
            return "SUCCESS", response, None
        except openai.RateLimitError as e:
            if attempt == max_retries:
                return "API ERROR", None, f"Rate limit exceeded (429) after {max_retries} retries: {e}"
        except Exception as e:
            return "API ERROR", None, f"API call failed: {e}"

def get_percentile(data, percentile):
    if not data:
        return 0.0
    sorted_data = sorted(data)
    n = len(sorted_data)
    idx = (n - 1) * percentile
    floor_idx = int(idx)
    ceil_idx = min(floor_idx + 1, n - 1)
    if floor_idx == ceil_idx:
        return sorted_data[floor_idx]
    return sorted_data[floor_idx] * (ceil_idx - idx) + sorted_data[ceil_idx] * (idx - floor_idx)

def main():
    parser = argparse.ArgumentParser(description="Groq Model Evaluation Tool")
    parser.add_argument("--limit", type=int, default=None, help="Number of questions per category to test")
    parser.add_argument("--category", type=str, default=None, choices=["mcq", "programs", "2marks"], help="Specific category to test")
    parser.add_argument("--random", action="store_true", help="Enable random sampling of questions")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducible sampling")
    parser.add_argument("--model", type=str, default="openai/gpt-oss-120b", help="Model name to evaluate")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between requests in seconds")
    parser.add_argument("--max-retries", type=int, default=5, help="Max retries for rate limits (HTTP 429)")
    parser.add_argument("--verbose", action="store_true", help="Detailed per-question log output")
    
    args = parser.parse_args()

    if not GROQ_API_KEY:
        print("[ERROR] GROQ_API_KEY environment variable is not configured. Please set it in .env.")
        sys.exit(1)

    print(f"Testing Groq model: {args.model}")

    project_root = Path(__file__).resolve().parents[1]
    # Load questions
    all_questions = {}
    categories = ["mcq", "programs", "2marks"]
    for cat in categories:
        filename = f"{cat}.txt"
        filepath = project_root / "data" / filename
        all_questions[cat] = load_category_questions(filepath)

    active_categories = [args.category] if args.category else categories
    
    # Build test set
    test_set = []
    for cat in active_categories:
        cat_qs = all_questions.get(cat, [])
        if not cat_qs:
            continue
        
        if args.random:
            if args.seed is not None:
                random.seed(args.seed)
            sampled = random.sample(cat_qs, min(len(cat_qs), args.limit)) if args.limit else list(cat_qs)
        else:
            sampled = cat_qs[:args.limit] if args.limit else list(cat_qs)
            
        for q, a in sampled:
            test_set.append({
                "category": cat,
                "question": q,
                "expected": a
            })

    total_test_count = len(test_set)
    if total_test_count == 0:
        print("[WARNING] No questions found to evaluate.")
        sys.exit(0)

    print(f"Total questions selected: {total_test_count}")
    
    results = []
    response_times = []
    
    # In-memory stats
    stats = {
        "PASS": 0,
        "FAIL": 0,
        "REVIEW REQUIRED": 0,
        "API ERROR": 0,
        "FORMAT FAILURE": 0,
        "Total Prompt Tokens": 0,
        "Total Completion Tokens": 0,
        "Total Tokens": 0,
        "Successful Requests": 0
    }
    
    category_stats = {
        cat: {
            "total": 0, "pass": 0, "fail": 0, "review": 0, "api_error": 0, "format_failure": 0,
            "response_times": [], "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
            "successful_requests": 0
        }
        for cat in categories
    }

    failure_patterns = set()

    for idx, item in enumerate(test_set, start=1):
        cat = item["category"]
        question = item["question"]
        expected = item["expected"]
        
        if idx > 1 and args.delay > 0:
            time.sleep(args.delay)

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question}
        ]

        t0 = time.time()
        api_status, response, error_msg = call_groq_with_retry(
            messages=messages,
            model=args.model,
            temperature=TEMPERATURE,
            top_p=TOP_P,
            max_tokens=MAX_TOKENS,
            max_retries=args.max_retries,
            delay_between=args.delay
        )
        elapsed = time.time() - t0

        model_answer = ""
        result = "FAIL"
        reason = ""
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        tokens_status = "UNAVAILABLE"

        category_stats[cat]["total"] += 1

        if api_status == "SUCCESS":
            stats["Successful Requests"] += 1
            category_stats[cat]["successful_requests"] += 1
            response_times.append(elapsed)
            category_stats[cat]["response_times"].append(elapsed)

            # Token usage extraction
            tokens_status, p_tok, c_tok, t_tok = extract_usage(response)
            if tokens_status == "AVAILABLE":
                prompt_tokens = p_tok
                completion_tokens = c_tok
                total_tokens = t_tok

                stats["Total Prompt Tokens"] += prompt_tokens
                stats["Total Completion Tokens"] += completion_tokens
                stats["Total Tokens"] += total_tokens

                category_stats[cat]["prompt_tokens"] += prompt_tokens
                category_stats[cat]["completion_tokens"] += completion_tokens
                category_stats[cat]["total_tokens"] += total_tokens

            raw_content = response.choices[0].message.content
            model_answer, format_status = extract_answer_tags(raw_content)

            if format_status == "FORMAT FAILURE":
                result = "FORMAT FAILURE"
                reason = "Model failed to output answer wrapped in <answer> tags."
                stats["FORMAT FAILURE"] += 1
                category_stats[cat]["format_failure"] += 1
                failure_patterns.add("Formatting failures")
            else:
                if cat == "mcq":
                    eval_res, eval_reason = evaluate_mcq(model_answer, expected)
                    result = eval_res
                    reason = eval_reason
                elif cat == "programs":
                    eval_res, eval_reason = evaluate_programming(model_answer, expected)
                    result = eval_res
                    reason = eval_reason
                elif cat == "2marks":
                    eval_res, eval_reason = evaluate_2marks(model_answer, expected)
                    result = eval_res
                    reason = eval_reason

                stats[result] += 1
                if result == "PASS":
                    category_stats[cat]["pass"] += 1
                elif result == "FAIL":
                    category_stats[cat]["fail"] += 1
                    if cat == "mcq":
                        failure_patterns.add("MCQ errors")
                    elif cat == "programs":
                        failure_patterns.add("Programming errors")
                    elif cat == "2marks":
                        failure_patterns.add("Technical theory errors")
                elif result == "REVIEW REQUIRED":
                    category_stats[cat]["review"] += 1

        else:
            result = "API ERROR"
            reason = error_msg
            stats["API ERROR"] += 1
            category_stats[cat]["api_error"] += 1

        results.append({
            "question": question,
            "category": cat,
            "expected_answer": expected,
            "model_answer": model_answer if api_status == "SUCCESS" else f"[API ERROR: {error_msg}]",
            "result": result,
            "response_time": elapsed if api_status == "SUCCESS" else None,
            "prompt_tokens": prompt_tokens if tokens_status == "AVAILABLE" else None,
            "completion_tokens": completion_tokens if tokens_status == "AVAILABLE" else None,
            "total_tokens": total_tokens if tokens_status == "AVAILABLE" else None,
            "reason": reason
        })

        print(f"[{idx}/{total_test_count}] {cat.upper():<8} {result:<15} {elapsed:.2f}s")

        if args.verbose or result in ["FAIL", "REVIEW REQUIRED", "FORMAT FAILURE", "API ERROR"]:
            print("---------------------------------------------------------")
            print(f"Question #{idx}")
            print(f"Category        : {cat.upper()}")
            print(f"Question        : {question}")
            print(f"Expected        : {expected}")
            print(f"Model           : {model_answer}")
            print(f"Result          : {result}")
            if reason:
                print(f"Reason          : {reason}")
            if api_status == "SUCCESS":
                print(f"Response Time   : {elapsed:.2f} seconds")
                if tokens_status == "AVAILABLE":
                    print(f"Prompt Tokens   : {prompt_tokens}")
                    print(f"Completion Tokens: {completion_tokens}")
                    print(f"Total Tokens    : {total_tokens}")
                else:
                    print("Token Usage     : UNAVAILABLE")
            print("---------------------------------------------------------")

    # Generate calculations
    total_valid_eval = stats["PASS"] + stats["FAIL"] + stats["FORMAT FAILURE"]
    overall_accuracy = (stats["PASS"] / total_valid_eval * 100) if total_valid_eval > 0 else 0.0

    avg_resp = sum(response_times) / len(response_times) if response_times else 0.0
    min_resp = min(response_times) if response_times else 0.0
    max_resp = max(response_times) if response_times else 0.0
    med_resp = get_percentile(response_times, 0.50)
    p95_resp = get_percentile(response_times, 0.95)

    succ_req = stats["Successful Requests"]
    avg_prompt = stats["Total Prompt Tokens"] / succ_req if succ_req > 0 else 0
    avg_completion = stats["Total Completion Tokens"] / succ_req if succ_req > 0 else 0
    avg_total = stats["Total Tokens"] / succ_req if succ_req > 0 else 0

    report_lines = []
    report_lines.append("=========================================================")
    report_lines.append("GROQ GPT-OSS 120B EVALUATION")
    report_lines.append("=========================================================")
    report_lines.append(f"Provider:               Groq")
    report_lines.append(f"Model:                  {args.model}")
    report_lines.append(f"Questions Tested:       {total_test_count}")
    report_lines.append(f"PASS:                   {stats['PASS']}")
    report_lines.append(f"FAIL:                   {stats['FAIL']}")
    report_lines.append(f"REVIEW REQUIRED:        {stats['REVIEW REQUIRED']}")
    report_lines.append(f"API ERRORS:             {stats['API ERROR']}")
    report_lines.append(f"FORMAT FAILURES:        {stats['FORMAT FAILURE']}")
    report_lines.append(f"Accuracy:               {overall_accuracy:.2f}%")
    report_lines.append("Accuracy is measured against the existing knowledge-base answers.")
    report_lines.append(f"Average Response Time:   {avg_resp:.2f} seconds")
    report_lines.append(f"Median Response Time:    {med_resp:.2f} seconds")
    report_lines.append(f"Fastest Response:       {min_resp:.2f} seconds")
    report_lines.append(f"Slowest Response:       {max_resp:.2f} seconds")
    report_lines.append(f"P95 Response Time:       {p95_resp:.2f} seconds")
    report_lines.append(f"Total Prompt Tokens:     {stats['Total Prompt Tokens']}")
    report_lines.append(f"Total Completion Tokens: {stats['Total Completion Tokens']}")
    report_lines.append(f"Total Tokens:            {stats['Total Tokens']}")
    report_lines.append(f"Average Prompt Tokens:   {avg_prompt:.2f}")
    report_lines.append(f"Average Completion:     {avg_completion:.2f}")
    report_lines.append(f"Average Total Tokens:    {avg_total:.2f}")
    report_lines.append("=========================================================\n")

    report_lines.append("PER-CATEGORY STATISTICS")
    report_lines.append("=========================================================")
    for cat in categories:
        c_data = category_stats[cat]
        c_valid = c_data["pass"] + c_data["fail"] + c_data["format_failure"]
        c_acc = (c_data["pass"] / c_valid * 100) if c_valid > 0 else 0.0
        c_avg_resp = sum(c_data["response_times"]) / len(c_data["response_times"]) if c_data["response_times"] else 0.0
        
        report_lines.append(f"{cat.upper()}")
        report_lines.append(f"Total:                  {c_data['total']}")
        report_lines.append(f"Pass:                   {c_data['pass']}")
        report_lines.append(f"Fail:                   {c_data['fail']}")
        report_lines.append(f"Review:                 {c_data['review']}")
        report_lines.append(f"Accuracy:               {c_acc:.2f}%")
        report_lines.append(f"Average Response Time:   {c_avg_resp:.2f}s")
        report_lines.append(f"Total Tokens:            {c_data['total_tokens']}")
        report_lines.append("-" * 57)

    def get_rating(acc_val):
        if acc_val >= 95.0: return "Excellent"
        if acc_val >= 90.0: return "Very Good"
        if acc_val >= 80.0: return "Good"
        if acc_val >= 70.0: return "Moderate"
        return "Poor"

    mcq_total_valid = category_stats["mcq"]["pass"] + category_stats["mcq"]["fail"] + category_stats["mcq"]["format_failure"]
    mcq_acc = (category_stats["mcq"]["pass"] / mcq_total_valid * 100) if mcq_total_valid > 0 else 0.0

    prog_total_valid = category_stats["programs"]["pass"] + category_stats["programs"]["fail"] + category_stats["programs"]["format_failure"]
    prog_acc = (category_stats["programs"]["pass"] / prog_total_valid * 100) if prog_total_valid > 0 else 0.0

    marks_total_valid = category_stats["2marks"]["pass"] + category_stats["2marks"]["fail"] + category_stats["2marks"]["format_failure"]
    marks_acc = (category_stats["2marks"]["pass"] / marks_total_valid * 100) if marks_total_valid > 0 else 0.0

    mcq_rating = get_rating(mcq_acc) if mcq_total_valid > 0 else "N/A"
    prog_rating = get_rating(prog_acc) if prog_total_valid > 0 else "N/A"
    marks_rating = get_rating(marks_acc) if marks_total_valid > 0 else "N/A"
    overall_rating = get_rating(overall_accuracy)

    if avg_resp <= 1.0: speed_rating = "Excellent"
    elif avg_resp <= 2.0: speed_rating = "Good"
    elif avg_resp <= 5.0: speed_rating = "Moderate"
    else: speed_rating = "Poor"

    format_failure_ratio = stats["FORMAT FAILURE"] / total_test_count if total_test_count > 0 else 0.0
    if format_failure_ratio == 0: format_rating = "Excellent"
    elif format_failure_ratio <= 0.05: format_rating = "Good"
    elif format_failure_ratio <= 0.15: format_rating = "Moderate"
    else: format_rating = "Poor"

    report_lines.append("\nMODEL ASSESSMENT")
    report_lines.append("=========================================================")
    report_lines.append("Note: The following quality ratings are project evaluation guidance thresholds and not scientific benchmarks.")
    report_lines.append(f"Accuracy:               {overall_rating}")
    report_lines.append(f"Reasoning:              {overall_rating}")
    report_lines.append(f"Programming:            {prog_rating}")
    report_lines.append(f"MCQ:                    {mcq_rating}")
    report_lines.append(f"2-Mark:                 {marks_rating}")
    report_lines.append(f"Speed:                  {speed_rating}")
    report_lines.append(f"Format Compliance:      {format_rating}")
    report_lines.append(f"Overall Suitability:    {overall_rating}")
    report_lines.append("=========================================================\n")

    report_lines.append("FAILURE ANALYSIS")
    report_lines.append("=========================================================")
    if not failure_patterns:
        report_lines.append("No failure patterns identified in the current run.")
    else:
        report_lines.append("The following failure patterns were identified from test results:")
        for pattern in sorted(list(failure_patterns)):
            report_lines.append(f"- {pattern}")
    report_lines.append("=========================================================")

    report_text = "\n".join(report_lines)
    print(report_text)

    # Save TXT Report
    reports_dir = project_root / "reports"
    reports_dir.mkdir(exist_ok=True)
    report_file_path = reports_dir / f"groq_gpt_oss_120b_evaluation_report.txt"
    try:
        with open(report_file_path, "w", encoding="utf-8") as f:
            f.write(report_text)
        print(f"\n[INFO] Saved evaluation report to {report_file_path}")
    except Exception as e:
        print(f"[ERROR] Failed to save evaluation report: {e}")

    # Save JSON results
    json_file_path = reports_dir / f"groq_gpt_oss_120b_evaluation_results.json"
    try:
        with open(json_file_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=4, ensure_ascii=False)
        print(f"[INFO] Saved evaluation results to {json_file_path}")
    except Exception as e:
        print(f"[ERROR] Failed to save evaluation results: {e}")

if __name__ == "__main__":
    main()
