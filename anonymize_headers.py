import os
import glob
import re

def anonymize_headers(base_dir="final_solutions"):
    print(f"Scanning directory: {base_dir}")
    
    files = glob.glob(os.path.join(base_dir, "**", "*.tex"), recursive=True)
    
    for file_path in files:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        original_content = content
        
        # 1. Anonymize \rhead{...}
        # Replace \rhead{ModelName Solution} with \rhead{Solution}
        content = re.sub(r'\\rhead\{.*?\}', r'\\rhead{Solution}', content)
        
        # 2. Anonymize \title{...}
        # Replace \title{...} with \title{}
        content = re.sub(r'\\title\{.*?\}', r'\\title{}', content)
        
        # 3. Anonymize \subsection{ModelName Solution}
        # Replace \subsection{... Solution} with \subsection{Solution}
        # Be careful not to replace "Problem Statement"
        # The pattern seems to be \subsection{ModelName Solution}
        content = re.sub(r'\\subsection\{.*?Solution\}', r'\\subsection{Solution}', content)
        
        if content != original_content:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"Anonymized {file_path}")
        else:
            print(f"No changes needed for {file_path}")

    print("Done.")

if __name__ == "__main__":
    anonymize_headers()
