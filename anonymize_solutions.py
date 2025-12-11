import os
import json
import random
import glob
import re
from collections import defaultdict

def anonymize_solutions(base_dir="final_solutions"):
    print(f"Scanning directory: {base_dir}")
    
    # Load existing mapping if available
    json_path = os.path.join(base_dir, "solution_codes.json")
    existing_mapping = {}
    known_files = set()
    
    if os.path.exists(json_path):
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                existing_mapping = json.load(f)
            print(f"Loaded existing mapping with {len(existing_mapping)} problems.")
            
            # Build set of known files to skip
            for problem, mapping in existing_mapping.items():
                for idx_str, model in mapping.items():
                    # Expected format: base_dir/ModelName/ProblemName_Index.tex
                    # Note: idx_str is the suffix number
                    filename = f"{problem}_{idx_str}.tex"
                    # The file should be in the model's directory
                    file_path = os.path.join(base_dir, model, filename)
                    known_files.add(os.path.abspath(file_path))
                    
        except json.JSONDecodeError:
            print("Error reading existing JSON. Starting fresh.")
    
    # Find all .tex files in subdirectories
    files = glob.glob(os.path.join(base_dir, "*", "*.tex"))
    
    problem_groups = defaultdict(list)
    
    new_files_count = 0
    for file_path in files:
        # Resolve absolute path for comparison
        abs_path = os.path.abspath(file_path)
        
        # Skip if this file is already recorded in our mapping
        if abs_path in known_files:
            continue
            
        filename = os.path.basename(file_path)
        dirname = os.path.dirname(file_path)
        model_name = os.path.basename(dirname)
        
        # We assume the file is a "raw" output from agent.py
        # Its name is {SafeSection}_{OriginalIndex}.tex
        # We treat this as the problem name.
        problem_name = os.path.splitext(filename)[0]
        
        problem_groups[problem_name].append({
            "model": model_name,
            "path": file_path,
            "filename": filename
        })
        new_files_count += 1
    
    if not problem_groups:
        print("No new raw files found to anonymize.")
        return

    print(f"Found {new_files_count} new files to process.")
    
    files_renamed = 0
    
    for problem, items in problem_groups.items():
        # Determine starting index for this problem
        start_idx = 1
        if problem in existing_mapping:
            # Find max index used so far
            indices = [int(k) for k in existing_mapping[problem].keys()]
            if indices:
                start_idx = max(indices) + 1
            print(f"Appending to existing problem: {problem} (starting at index {start_idx})")
        else:
            print(f"Processing new problem: {problem} ({len(items)} models)")
            existing_mapping[problem] = {}
        
        # Shuffle the items to randomize assignment
        random.shuffle(items)
        
        for i, item in enumerate(items):
            current_idx = start_idx + i
            model = item["model"]
            original_path = item["path"]
            
            # New filename: ProblemName_Index.tex
            new_filename = f"{problem}_{current_idx}.tex"
            new_path = os.path.join(os.path.dirname(original_path), new_filename)
            
            # Rename file
            if original_path != new_path:
                try:
                    os.rename(original_path, new_path)
                    print(f"  Renamed {item['filename']} -> {new_filename} (Model: {model})")
                    files_renamed += 1
                except OSError as e:
                    print(f"  Error renaming {original_path}: {e}")
            
            # Update mapping
            existing_mapping[problem][str(current_idx)] = model
            
    # Save mapping to JSON
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(existing_mapping, f, indent=4)
        
    print(f"\nSaved updated mapping to {json_path}")
    print(f"Total files renamed: {files_renamed}")
    print("Done.")

if __name__ == "__main__":
    anonymize_solutions()
