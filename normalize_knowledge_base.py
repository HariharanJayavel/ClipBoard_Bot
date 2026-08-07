import os
import re
import string
import time

def normalize_question(q):
    """Normalize question for duplicate detection."""
    q = q.lower()
    q = re.sub(r'\s+', ' ', q)
    q = q.strip(string.punctuation + " ")
    return q

def parse_block(block_text):
    """
    Parse a block of text into Question and Answer.
    Returns (question, answer). If parsing fails, returns (None, None) or (q, "").
    """
    lines = block_text.split('\n')
    
    # Remove leading empty lines
    while lines and not lines[0].strip():
        lines.pop(0)
    # Remove trailing empty lines
    while lines and not lines[-1].strip():
        lines.pop()
        
    if not lines:
        return None, None
        
    if len(lines) < 2:
        return lines[0].strip(), ""
        
    # Check for MCQ pattern 1: "Question XAnswer"
    mcq_marker_idx = -1
    for i, line in enumerate(lines):
        if re.match(r'^Question\s+\d+Answer$', line.strip(), re.IGNORECASE):
            mcq_marker_idx = i
            break
            
    if mcq_marker_idx != -1:
        q_lines = lines[:mcq_marker_idx]
        ans = ""
        # The correct answer is typically the last non-empty line
        for i in range(len(lines)-1, mcq_marker_idx, -1):
            if lines[i].strip():
                ans = lines[i].strip()
                break
        return "\n".join(q_lines).strip(), ans
        
    # Check for MCQ pattern 2: "Answer" keyword
    answer_marker_idx = -1
    for i, line in enumerate(lines):
        s = line.strip().lower()
        if s == 'answer' or s == 'answer:':
            answer_marker_idx = i
            break
            
    if answer_marker_idx != -1:
        ans_lines = lines[answer_marker_idx+1:]
        ans = "\n".join(ans_lines)
        ans = re.sub(r'^(\s*\n)+', '', ans)
        ans = re.sub(r'(\n\s*)+$', '', ans)
        
        # Question is everything before the first option (A., B., etc.)
        first_opt_idx = answer_marker_idx
        for i in range(answer_marker_idx):
            if re.match(r'^[A-Ea-e]\.\s*', lines[i].strip()):
                first_opt_idx = i
                break
        q_lines = lines[:first_opt_idx]
        return "\n".join(q_lines).strip(), ans
        
    # Check for MCQ pattern 3: Multiple options (A., B., C., D.) without "Answer" keyword
    opt_indices = []
    for i, line in enumerate(lines):
        if re.match(r'^[A-Ea-e]\.\s*', line.strip()):
            opt_indices.append(i)
            
    if len(opt_indices) >= 3:
        first_opt = opt_indices[0]
        q_lines = lines[:first_opt]
        ans = ""
        # Answer is the last non-empty line
        for i in range(len(lines)-1, first_opt, -1):
            if lines[i].strip():
                ans = lines[i].strip()
                break
        return "\n".join(q_lines).strip(), ans
        
    # Non-MCQ: Code or Theory
    first_empty = -1
    for i, line in enumerate(lines):
        if line.strip() == '':
            first_empty = i
            break
            
    if first_empty != -1:
        q_lines = lines[:first_empty]
        ans_lines = lines[first_empty+1:]
        
        # Preserve indentation of the answer/code
        ans = "\n".join(ans_lines)
        ans = re.sub(r'^(\s*\n)+', '', ans)
        ans = re.sub(r'(\n\s*)+$', '', ans)
        return "\n".join(q_lines).strip(), ans
    else:
        # No empty line found, assume first line is Question, rest is Answer
        ans_lines = lines[1:]
        ans = "\n".join(ans_lines)
        ans = re.sub(r'^(\s*\n)+', '', ans)
        ans = re.sub(r'(\n\s*)+$', '', ans)
        return lines[0].strip(), ans

def main():
    data_dir = 'data'
    if not os.path.exists(data_dir):
        print(f"Directory {data_dir} not found!")
        return
        
    review_file = os.path.join(data_dir, 'review.txt')
    
    start_time = time.time()
    
    files_processed = 0
    records_processed = 0
    records_fixed = 0
    mcq_options_removed = 0
    duplicate_questions_removed = 0
    malformed_records = 0
    records_sent_to_review = 0
    
    seen_questions = set()
    review_blocks = []
    
    if os.path.exists(review_file):
        os.remove(review_file)
        
    for filename in os.listdir(data_dir):
        if not filename.endswith('.txt'):
            continue
        if filename == 'review.txt':
            continue
            
        filepath = os.path.join(data_dir, filename)
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            print(f"Error reading {filename}: {e}")
            continue
            
        # Split by ## on its own line
        blocks = re.split(r'^##\s*$', content, flags=re.MULTILINE)
        
        new_records = []
        file_records_processed = 0
        
        for block in blocks:
            block_stripped = block.strip()
            if not block_stripped:
                continue
                
            file_records_processed += 1
            records_processed += 1
            
            q, a = parse_block(block_stripped)
            
            if not q or not a:
                malformed_records += 1
                records_sent_to_review += 1
                review_blocks.append(block_stripped)
                continue
                
            # Duplicate detection
            norm_q = normalize_question(q)
            if norm_q in seen_questions:
                duplicate_questions_removed += 1
                continue
                
            seen_questions.add(norm_q)
            
            # Check for MCQ / formatting fixes
            is_mcq = bool(re.search(r'(?i)^Question\s+\d+Answer$', block_stripped, re.MULTILINE) or 
                          re.search(r'(?i)^answer:$|^answer$', block_stripped, re.MULTILINE) or 
                          len(re.findall(r'^[A-Ea-e]\.\s*', block_stripped, re.MULTILINE)) >= 3)
                          
            if is_mcq:
                mcq_options_removed += 1
                records_fixed += 1
            elif block_stripped != f"{q}\n{a}":
                records_fixed += 1
                
            new_records.append((q, a))
            
        if file_records_processed > 0:
            files_processed += 1
            with open(filepath, 'w', encoding='utf-8') as f:
                for idx, (q, a) in enumerate(new_records):
                    # Write in the exact standard format
                    f.write(f"##\n{q}\n{a}\n")
                    if idx < len(new_records) - 1:
                        f.write("\n")
                    
    if review_blocks:
        with open(review_file, 'w', encoding='utf-8') as f:
            for rb in review_blocks:
                f.write(f"##\n{rb}\n\n")
                
    migration_time = time.time() - start_time
    
    print("=========================================================")
    print("MIGRATION REPORT")
    print("=========================================================")
    print(f"Files Processed: {files_processed}")
    print(f"Records Processed: {records_processed}")
    print(f"Records Fixed: {records_fixed}")
    print(f"MCQ Options Removed: {mcq_options_removed}")
    print(f"Duplicate Questions Removed: {duplicate_questions_removed}")
    print(f"Malformed Records: {malformed_records}")
    print(f"Records Sent To Review: {records_sent_to_review}")
    print(f"Migration Time: {migration_time:.2f} seconds")
    print("=========================================================")

if __name__ == '__main__':
    main()
