# Math Problem Rephrasing Pipeline

This project provides a pipeline to rephrase mathematical problems using Large Language Models (LLMs) to avoid copyright issues, while preserving the original LaTeX formatting and structure. It also includes tools for selective merging and data organization.

## Key Features

- **Automated Rephrasing**: Uses Google's Gemini models to rephrase math problems while maintaining their mathematical meaning.
- **Selective Merging**: Allows mixing original and rephrased problems based on a boolean mask (`needs_replace.txt`).
- **LaTeX Preservation**: Ensures the output remains valid LaTeX, organized by sections.
- **Data Organization**: Generates JSON hashmaps for easy programmatic access to problems.

## Workflow

### 1. Rephrase Problems
Run `rephrase_problems.py` to process the original LaTeX file and generate rephrased versions.

```bash
python rephrase_problems.py --input math_problems_full.txt --output rephrased_problems-full.json --model gemini-flash-latest
```
*   **Input**: `math_problems_full.txt` (Original LaTeX)
*   **Output**: `rephrased_problems-full.json` (Intermediate JSON)

### 2. Merge Problems
Run `verify_and_merge.py` to create the final mixed LaTeX file. This script uses `needs_replace.txt` to decide whether to use the original or rephrased version for each problem.

```bash
python verify_and_merge.py
```
*   **Inputs**: `math_problems_full.txt`, `rephrased_problems-full.json`, `needs_replace.txt`
*   **Output**: `math_problems_mixed.txt`

### 3. Create Problem Hashmap
Run `create_problem_hashmap.py` to generate a JSON dictionary of the final problems, categorized by section.

```bash
python create_problem_hashmap.py
```
*   **Input**: `math_problems_mixed.txt`
*   **Output**: `math_problems_dict.json`

### 4. Convert JSON to LaTeX (Optional)
If you need a pure LaTeX file from the rephrased JSON (without mixing), use `json_to_latex.py`.

```bash
python json_to_latex.py
```
*   **Input**: `rephrased_problems-full.json`
*   **Output**: `math_problems_full_rephrased.txt`

## File Structure

- **`math_problems_full.txt`**: The source LaTeX file containing original problems.
- **`math_problems_mixed.txt`**: The final output LaTeX file with a mix of original and rephrased problems.
- **`math_problems_dict.json`**: A JSON hashmap where keys are section names (e.g., "Analysis") and values are lists of problem strings.
- **`needs_replace.txt`**: A text file containing a Python list of booleans (mask) indicating which problems should be replaced.
- **`data_visualization/`**: Directory containing charts and analysis of the problem set.

## Requirements

- Python 3.x
- `google-generativeai`
- `python-dotenv`

Set your `GOOGLE_API_KEY` in a `.env` file or as an environment variable.

## Solution Processing Pipeline

This pipeline details the steps to generate, anonymize, and organize solutions from multiple LLMs.

### 1. Generate Solutions
Run `agent.py` to query LLMs and generate solutions for the problems in `math_problems_dict.json`.
```bash
python agent.py
```

### 2. Anonymize Solutions
Run `anonymize_solutions.py` to rename solution files with random suffixes and generate a mapping file (`solution_codes.json`).
```bash
python anonymize_solutions.py
```

### 3. Reformat and Clean LaTeX
Run `reformat_solutions.py` to standardize the LaTeX format (remove titles/sections, add "Solution:" prefix) and inject custom LaTeX commands.
```bash
python reformat_solutions.py
```

### 4. Create Problem Statements
Run `create_problem_statements.py` to generate a `problem.tex` file in each problem folder containing the original problem statement.
```bash
python create_problem_statements.py
```

### 5. Compile PDFs
Use `latexmk` to compile the solution and problem files into PDFs.
```bash
# Example for a specific folder
cd final_solutions/gpt-5-pro-2025-10-06
for f in *.tex; do latexmk -pdf -silent "$f"; done
```

### 6. Organize PDFs
Run `organize_pdfs.py` to collect all anonymized solution PDFs and problem PDFs into a structured directory `final_solutions/all_problems`.
```bash
python organize_pdfs.py
```

