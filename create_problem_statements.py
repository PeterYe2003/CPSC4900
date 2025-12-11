import os
import json
import glob

def create_problem_statements(base_dir="final_solutions/all_problems", json_path="math_problems_dict.json"):
    print(f"Loading problems from {json_path}")
    with open(json_path, 'r', encoding='utf-8') as f:
        problems_dict = json.load(f)

    print(f"Scanning directory: {base_dir}")
    # Get all subdirectories in all_problems
    problem_dirs = glob.glob(os.path.join(base_dir, "*"))
    
    for problem_dir in problem_dirs:
        if not os.path.isdir(problem_dir):
            continue
            
        folder_name = os.path.basename(problem_dir)
        # Folder name format: Section_Index (e.g., Analysis_10)
        # We need to split by the last underscore to handle sections with underscores if any (though currently sections seem to be space separated in JSON but underscores in folders?)
        # Wait, the folders created by organize_pdfs.py use the same name as the PDF prefix.
        # In agent.py, section names like "Abstract Algebra" became "Abstract Algebra_19.tex" -> "Abstract Algebra_19"
        # Let's check if spaces are preserved or replaced.
        # In agent.py: safe_section = section.replace(" ", "_") NOT DONE in process_single_problem, but filename generation uses f"{section}_{original_index}.tex"
        # Wait, let's check the folder names in all_problems.
        # "Abstract Algebra_19" -> Section: "Abstract Algebra", Index: 19
        # "Probability Theory_12" -> Section: "Probability Theory", Index: 12
        # So spaces are preserved in the folder name part corresponding to the section?
        # Let's re-verify folder names from previous `ls` output.
        # Output: "Abstract Algebra_19/"
        # So the section name has spaces.
        
        try:
            # Split by the last underscore
            last_underscore_index = folder_name.rfind('_')
            if last_underscore_index == -1:
                print(f"Skipping {folder_name}: No underscore found")
                continue
                
            section_name = folder_name[:last_underscore_index]
            problem_index_str = folder_name[last_underscore_index+1:]
            problem_index = int(problem_index_str)
            
            # Retrieve problem statement
            if section_name in problems_dict:
                problems_list = problems_dict[section_name]
                # Assuming 1-based index in folder name
                if 1 <= problem_index <= len(problems_list):
                    problem_statement = problems_list[problem_index - 1]
                    
                    # Create problem.tex
                    tex_content = r"""\documentclass{article}
\usepackage{amsmath,amssymb,amsthm}
\usepackage[margin=1in]{geometry}
\usepackage{hyperref}
\usepackage{fancyhdr}
\usepackage{bbm}

\newcommand{\N}{\mathbb{N}}
\newcommand{\normal}{\trianglelefteq}
\newcommand\Alpha{\mathrm{A}}
\newcommand{\A}{\mathcal{A}}
\newcommand{\X}{\mathcal{X}}
\newcommand{\PP}{\mathcal{P}}
\newcommand{\nat}{\mathbb{N}}
\newcommand{\bit}{\begin{itemize}}
\newcommand{\eit}{\end{itemize}}
\newcommand{\1}{\mathbbm{1}}
\newcommand{\E}{\mathbb{E}}
\newcommand{\Z}{\mathbb{Z}}
\newcommand{\R}{\mathbb{R}}
\newcommand{\B}{\mathbb{B}}
\newcommand{\BB}{\mathcal{B}}
\newcommand{\SSS}{\mathcal{S}}
\newcommand{\T}{\mathcal{T}}
\newcommand{\CC}{\mathcal{C}}
\newcommand{\C}{\mathbb{C}}
\newcommand{\Q}{\mathbb{Q}}
\newcommand{\D}{\mathcal{D}}
\newcommand{\inprob}{\overset{P}{\longrightarrow}}
\newcommand{\indist}{\overset{D}{\longrightarrow}}
\newcommand{\Log}{\text{log}}
\newcommand{\Exp}{\text{exp}}

\pagestyle{fancy}
\fancyhf{}
\rhead{Problem Statement}
\lhead{""" + f"{section_name} Problem {problem_index}" + r"""}
\cfoot{\thepage}

\begin{document}

\noindent \textbf{Problem:}

""" + problem_statement + r"""

\end{document}
"""
                    output_path = os.path.join(problem_dir, "problem.tex")
                    with open(output_path, 'w', encoding='utf-8') as f:
                        f.write(tex_content)
                    print(f"Created {output_path}")
                    
                else:
                    print(f"Skipping {folder_name}: Index {problem_index} out of range for section {section_name}")
            else:
                print(f"Skipping {folder_name}: Section {section_name} not found in JSON")
                
        except ValueError:
            print(f"Skipping {folder_name}: Invalid index format")
        except Exception as e:
            print(f"Error processing {folder_name}: {e}")

    print("Done.")

if __name__ == "__main__":
    create_problem_statements()
