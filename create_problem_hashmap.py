import re
import json
import os

INPUT_FILE = 'math_problems_mixed.txt'
OUTPUT_FILE = 'math_problems_dict.json'

def parse_mixed_problems(file_path):
    if not os.path.exists(file_path):
        print(f"Error: File {file_path} not found.")
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split content by section
    # Regex to find sections: \section*{Name}
    # We use capturing group to keep the delimiter or just finditer
    
    sections = {}
    
    # Find all sections
    # Structure is usually:
    # \section*{Name}
    # \begin{enumerate}
    # \item ...
    # \end{enumerate}
    
    # Let's find all section blocks
    section_matches = list(re.finditer(r'\\section\*\{(.*?)\}', content))
    
    for i, match in enumerate(section_matches):
        section_name = match.group(1).strip()
        start_index = match.end()
        
        # Determine end index (start of next section or end of file)
        if i + 1 < len(section_matches):
            end_index = section_matches[i+1].start()
        else:
            end_index = len(content)
            
        section_content = content[start_index:end_index]
        
        # Extract items within this section
        # Look for enumerate block
        enumerate_match = re.search(r'\\begin\{enumerate\}(.*?)\\end\{enumerate\}', section_content, re.DOTALL)
        
        problems = []
        if enumerate_match:
            enum_content = enumerate_match.group(1)
            # Split by \item
            # Note: The first split might be empty if \item is at the start
            # Split by \item that appears at the start of a line (ignoring whitespace)
            # This avoids splitting nested \item tags that might be within the text of a problem
            items = re.split(r'\n\s*\\item\s+', enum_content)
            print(f"Section '{section_name}': Found {len(items)} raw splits")
            
            for item in items:
                cleaned_item = item.strip()
                if cleaned_item:
                    # Remove trailing \\ if present (often used for newlines in LaTeX lists)
                    if cleaned_item.endswith(r'\\'):
                        cleaned_item = cleaned_item[:-2].strip()
                    problems.append(cleaned_item)
                else:
                    print(f"  Skipping empty item in '{section_name}'")
        
        if problems:
            sections[section_name] = problems
            print(f"Parsed section '{section_name}': {len(problems)} problems")
        else:
            print(f"Warning: No problems found in section '{section_name}'")

    return sections

def main():
    print(f"Parsing {INPUT_FILE}...")
    problem_map = parse_mixed_problems(INPUT_FILE)
    
    if problem_map:
        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
            json.dump(problem_map, f, indent=4, ensure_ascii=False)
        print(f"Successfully created {OUTPUT_FILE}")
        print(f"Total sections: {len(problem_map)}")
        total_problems = sum(len(p) for p in problem_map.values())
        print(f"Total problems: {total_problems}")

if __name__ == "__main__":
    main()
