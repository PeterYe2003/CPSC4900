import os
import glob
import shutil
import re

def organize_pdfs(base_dir="final_solutions", target_subdir="all_problems"):
    print(f"Scanning directory: {base_dir}")
    
    # Target directory for organized folders
    target_dir = os.path.join(base_dir, target_subdir)
    os.makedirs(target_dir, exist_ok=True)
    print(f"Target directory: {target_dir}")
    
    # Find all .pdf files in subdirectories (recursive)
    # We look for files that look like {ProblemName}_{Index}.pdf
    files = glob.glob(os.path.join(base_dir, "**", "*.pdf"), recursive=True)
    
    count = 0
    for file_path in files:
        # Skip files already in the target directory to avoid re-processing or self-copying issues
        if target_subdir in file_path:
            continue
            
        filename = os.path.basename(file_path)
        
        # Extract problem name. 
        # Expected format: ProblemName_Index.pdf (e.g., Analysis_10_1.pdf)
        # We want "Analysis_10"
        
        # Regex to capture everything before the last underscore and digit
        match = re.match(r"^(.*)_\d+\.pdf$", filename)
        
        if match:
            problem_name = match.group(1)
            
            # Create problem folder
            problem_folder = os.path.join(target_dir, problem_name)
            os.makedirs(problem_folder, exist_ok=True)
            
            # Destination path
            dest_path = os.path.join(problem_folder, filename)
            
            # Copy file
            try:
                shutil.copy2(file_path, dest_path)
                print(f"Copied {filename} -> {target_subdir}/{problem_name}/")
                count += 1
            except Exception as e:
                print(f"Error copying {file_path}: {e}")
        else:
            print(f"Skipping {filename} (does not match pattern ProblemName_Index.pdf)")

    print(f"\nDone. Organized {count} PDF files into {target_dir}")

if __name__ == "__main__":
    organize_pdfs()
