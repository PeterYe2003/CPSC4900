import os
import json
import uuid
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional

from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables (API keys)
load_dotenv()

# Lock for thread-safe printing
PRINT_LOCK = threading.Lock()

def _say(msg: str) -> None:
    with PRINT_LOCK:
        print(msg, flush=True)

def parse_problems_json(filepath: str) -> List[Dict]:
    """
    Parses math_problems_dict.json and flattens it into a list of problem dicts.
    Each dict contains: section, problem, index (1-based index within that section).
    """
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    problems = []
    # Data structure: {"Section Name": ["Problem 1", "Problem 2", ...], ...}
    for section, problem_list in data.items():
        for i, prob_text in enumerate(problem_list, 1):
            problems.append({
                "section": section,
                "problem": prob_text,
                "index": i
            })
    return problems

def solve_problem_online(client: OpenAI, problem_text: str, model: str = "o3-deep-research") -> Dict:
    """
    Uses the OpenAI 'responses' API (if available) or standard chat completions
    to solve a math problem using o3-deep-research (or other models).
    """
    try:
        req_id = uuid.uuid4().hex[:6]
        preview = problem_text.strip().replace("\n", " ")[:100]
        _say(f"[{datetime.utcnow().isoformat()}Z] Req {req_id}: Sending to model '{model}'...\n    Problem: \"{preview}...\"")

        instructions = """You are an expert mathematician with deep knowledge across all areas of mathematics including analysis, algebra, topology, number theory, combinatorics, and more.

When solving problems:
1. Provide complete, rigorous proofs with all steps fully justified
2. Use precise mathematical language and notation
3. Ensure and verify that each step follows logically from previous statements
4. Cite key theorems or definitions being used
5. Address edge cases and verify assumptions

Format your solution in clean LaTeX suitable for direct compilation. Use appropriate environments and display math for key equations. Your solutions should be at the level of a professional mathematician."""

        # Using the simplified string input format that worked
        response = client.responses.create(
            model=model,
            instructions=instructions,
            input=[
                {
                    "role": "user", 
                    "content": f"""Solve the following mathematics problem. Provide a complete, rigorous solution in LaTeX format. Problem: {problem_text}"""
                }
            ],
            tools=[{"type": "web_search"}],
            # some implementations might prefer discrete integers for max_tool_calls
            max_tool_calls=50, 
        )

        output_text = getattr(response, "output_text", None)
        if not output_text:
            # Fallback parsing consistent with agent.py discovery
            text_chunks = []
            for item in getattr(response, "output", None) or []:
                for block in getattr(item, "content", None) or []:
                    if getattr(block, "type", None) == "output_text" and getattr(block, "text", None):
                        text_chunks.append(block.text)
            if text_chunks:
                output_text = "\n".join(text_chunks)

        if not output_text:
             return {"status": "error", "result": f"No text content found. Response: {response}"}

        return {"status": "ok", "result": output_text}

    except Exception as e:
        return {"status": "error", "result": str(e)}

def clean_latex_content(content: str) -> str:
    """
    Strips markdown formatting if present (e.g. ```latex ... ```).
    """
    content = content.strip()
    # Remove starting markdown block
    if content.startswith("```"):
        # Find the first newline
        newline_idx = content.find("\n")
        if newline_idx != -1:
            content = content[newline_idx+1:]
    
    # Remove ending markdown block
    if content.endswith("```"):
        content = content[:-3]
    
    return content.strip()

def solve_all_problems(
    input_json: str,
    output_base_dir: str,
    model: str = "o3-deep-research",
    parallel_problems: int = 3,
    max_problems: int = None
):
    # Ensure output directory exists
    os.makedirs(output_base_dir, exist_ok=True)
    
    client = OpenAI() # Uses env vars
    
    all_problems = parse_problems_json(input_json)
    
    # Filter for unsolved problems
    problems_to_solve = []
    
    for p in all_problems:
        # Check for standard name or suffixed name (e.g. Analysis_1.tex or Analysis_1_3.tex)
        section = p['section']
        idx = p['index']
        base_name = f"{section}_{idx}"
        
        # Check exact match
        exact_path = os.path.join(output_base_dir, f"{base_name}.tex")
        if os.path.exists(exact_path):
            continue
            
        # Check for suffixed versions (e.g. Analysis_1_*.tex)
        # We need to be careful not to match Analysis_10 when looking for Analysis_1
        # So we look for base_name + "_" or base_name + "."
        
        # List all files in directory once is more efficient but for simplicity/robustness:
        # We can just check if any file starts with f"{base_name}_" and ends with .tex
        # BUT we must ensure the directory exists first.
        
        found_suffix = False
        if os.path.exists(output_base_dir):
            for fname in os.listdir(output_base_dir):
                if fname.startswith(f"{base_name}_") and fname.endswith(".tex"):
                    found_suffix = True
                    break
        
        if found_suffix:
            continue

        # If we get here, neither exact nor suffixed version exists
        problems_to_solve.append((p, exact_path))
            
    total = len(all_problems)
    remaining = len(problems_to_solve)
    
    print(f"Total problems: {total}")
    print(f"Already solved: {total - remaining}")
    
    if max_problems:
        print(f"Limiting execution to first {max_problems} missing problems.")
        problems_to_solve = problems_to_solve[:max_problems]
        remaining = len(problems_to_solve)

    print(f"Remaining to solve: {remaining}\n")
    
    if remaining == 0:
        print("All problems solved!")
        return

    print(f"Starting execution with {parallel_problems} parallel threads...")
    
    with ThreadPoolExecutor(max_workers=parallel_problems) as executor:
        # Map future to (problem_data, output_path)
        futures = {
            executor.submit(solve_problem_online, client, p_data["problem"], model): (p_data, path)
            for p_data, path in problems_to_solve
        }
        
        for future in as_completed(futures):
            p_data, out_path = futures[future]
            try:
                res = future.result()
                if res["status"] == "ok":
                    # Save to file
                    content = clean_latex_content(res["result"])
                    with open(out_path, "w", encoding="utf-8") as f:
                        f.write(content)
                    _say(f"✔ Saved: {os.path.basename(out_path)}")
                else:
                    _say(f"✘ Error on {os.path.basename(out_path)}: {res['result']}")
            except Exception as e:
                _say(f"✘ Exception on {os.path.basename(out_path)}: {e}")

if __name__ == "__main__":
    solve_all_problems(
        input_json="math_problems_dict.json",
        output_base_dir="final_solutions/o3-deep-research",
        model="o3-deep-research",
        parallel_problems=3,
        max_problems=80
    )