import os
import glob
import re

def reformat_solutions(base_dir="final_solutions"):
    print(f"Scanning directory: {base_dir}")
    
    # Target directories to reformat - scan all subdirectories
    target_models = [d for d in os.listdir(base_dir) if os.path.isdir(os.path.join(base_dir, d))]
    
    commands_to_add = r"""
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
"""

    for model in target_models:
        model_dir = os.path.join(base_dir, model)
        if not os.path.exists(model_dir):
            print(f"Directory not found: {model_dir}")
            continue
            
        print(f"Processing model: {model}")
        files = glob.glob(os.path.join(model_dir, "*.tex"))
        
        for file_path in files:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            original_content = content
            
            # 1. Inject Custom Commands
            if "\\newcommand{\\N}{\\mathbb{N}}" not in content:
                if "\\begin{document}" in content:
                    content = content.replace("\\begin{document}", commands_to_add + "\n\\begin{document}")
                else:
                    print(f"Warning: No \\begin{{document}} in {file_path}")
            
            # 2. Remove \title{...}, \author{...}, \date{...}, \maketitle
            content = re.sub(r'\\title\{.*?\}', '', content, flags=re.DOTALL)
            content = re.sub(r'\\author\{.*?\}', '', content, flags=re.DOTALL)
            content = re.sub(r'\\date\{.*?\}', '', content, flags=re.DOTALL)
            content = re.sub(r'\\maketitle', '', content)
            
            # 3. Remove \section{...} and \subsection{...}
            content = re.sub(r'\\section\*?\{.*?\}', '', content)
            content = re.sub(r'\\subsection\*?\{.*?\}', '', content)
            
            # 4. Remove \rhead{...} and \lhead{...} if present (cleanup)
            content = re.sub(r'\\rhead\{.*?\}', '', content)
            content = re.sub(r'\\lhead\{.*?\}', '', content)
            
            # 5. Insert \noindent \textbf{Solution:}\quad after \begin{document}
            if "\\noindent \\textbf{Solution:}\\quad" not in content:
                if "\\begin{document}" in content:
                    # We look for \begin{document} followed by potential whitespace
                    # and insert the solution prefix.
                    content = content.replace("\\begin{document}", "\\begin{document}\n\n\\noindent \\textbf{Solution:}\\quad")
            
            # Cleanup multiple newlines created by removals
            content = re.sub(r'\n{3,}', '\n\n', content)
            
            if content != original_content:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"Reformatted {os.path.basename(file_path)}")
            else:
                print(f"No changes for {os.path.basename(file_path)}")

    print("Done.")

if __name__ == "__main__":
    reformat_solutions()
