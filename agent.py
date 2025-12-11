import os
import re
import json
from typing import List, Dict
from datetime import datetime
import time
import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import anthropic
import openai
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class RateLimiter:
    """Rate limiter to throttle API requests per provider."""
    
    def __init__(self, max_concurrent_per_provider: int = 2, delay_between_requests: float = 1.0):
        """
        Initialize rate limiter.
        
        Args:
            max_concurrent_per_provider: Maximum concurrent requests per provider (default: 2)
            delay_between_requests: Delay in seconds between requests (default: 0.5)
        """
        self.max_concurrent_per_provider = max_concurrent_per_provider
        self.delay_between_requests = delay_between_requests
        
        # Semaphores will be created per event loop (lazy initialization)
        self._semaphores = {}
        self._locks = {}
        
        # Track last request time per provider for rate limiting (thread-safe with threading.Lock)
        self.last_request_time = {
            "openai": 0.0,
            "anthropic": 0.0,
            "google": 0.0,
            "qwen_local": 0.0,   # NEW
            "deepseek": 0.0      # NEW
        }
        self._time_lock = threading.Lock()
    
    def _get_semaphore(self, provider: str):
        """Get or create semaphore for the current event loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # Fallback if no running loop
            loop = asyncio.get_event_loop()
        loop_id = id(loop)
        
        if loop_id not in self._semaphores:
            self._semaphores[loop_id] = {
                "openai": asyncio.Semaphore(self.max_concurrent_per_provider),
                "anthropic": asyncio.Semaphore(self.max_concurrent_per_provider),
                "google": asyncio.Semaphore(self.max_concurrent_per_provider),
                "qwen_local": asyncio.Semaphore(self.max_concurrent_per_provider),  # NEW
                "deepseek": asyncio.Semaphore(self.max_concurrent_per_provider),    # NEW
            }
            self._locks[loop_id] = asyncio.Lock()
        
        return self._semaphores[loop_id][provider], self._locks[loop_id]
    
    async def acquire(self, provider: str):
        """Acquire permission to make a request for a provider."""
        semaphore, request_lock = self._get_semaphore(provider)
        
        # Acquire semaphore (limits concurrent requests)
        await semaphore.acquire()
        
        # Enforce delay between requests (using thread-safe time tracking)
        sleep_duration = 0.0
        with self._time_lock:
            current_time = time.time()
            time_since_last = current_time - self.last_request_time[provider]
            if time_since_last < self.delay_between_requests:
                sleep_duration = self.delay_between_requests - time_since_last
                self.last_request_time[provider] = current_time + sleep_duration
            else:
                self.last_request_time[provider] = current_time
        
        # Sleep if needed (outside the lock to avoid blocking)
        if sleep_duration > 0:
            await asyncio.sleep(sleep_duration)
    
    def release(self, provider: str):
        """Release the semaphore after request completes."""
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.get_event_loop()
            loop_id = id(loop)
            if loop_id in self._semaphores:
                self._semaphores[loop_id][provider].release()
        except RuntimeError:
            # Event loop might be closed, ignore
            pass


class MathLLMAgent:
    """Agent to query multiple LLMs with math problems."""
    
    def __init__(self, max_concurrent_per_provider: int = 2, delay_between_requests: float = 0.5, temperature: float = 1.0):
        """
        Initialize API clients.
        
        Args:
            max_concurrent_per_provider: Maximum concurrent requests per provider (default: 2)
            delay_between_requests: Delay in seconds between requests (default: 0.5)
            temperature: Temperature for model generation (default: 1.0)
        """
        self.temperature = temperature
        # Get API keys from environment
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
        self.google_api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY") # NEW
        
        self.qwen_local_api_key = os.getenv("QWEN_LOCAL_API_KEY", "ollama")
        self.qwen_local_base_url = os.getenv("QWEN_LOCAL_BASE_URL", "http://localhost:11434/v1")

        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY not found in environment")
        if not self.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY not found in environment")
        if not self.google_api_key:
            raise ValueError("GEMINI_API_KEY (or GOOGLE_API_KEY) not found in environment")
        if not self.deepseek_api_key:
             # Just warning instead of error to avoid breaking existing users who don't have this key yet
             print("Warning: DEEPSEEK_API_KEY not found in environment. DeepSeek models will fail if queried.")
        
        # Initialize clients
        self.openai_client = openai.OpenAI(api_key=self.openai_api_key)
        self.anthropic_client = anthropic.Anthropic(api_key=self.anthropic_api_key)
        self.google_client = genai.Client(api_key=self.google_api_key)
        
        # Initialize DeepSeek client (using OpenAI compatibility)
        self.deepseek_client = openai.OpenAI(
            api_key=self.deepseek_api_key,
            base_url="https://api.deepseek.com"
        )
        
        self.qwen_local_client = openai.OpenAI(
            api_key=self.qwen_local_api_key,           # required but ignored by Ollama
            base_url=self.qwen_local_base_url,        # e.g. "http://localhost:11434/v1"
        )
        # Initialize rate limiter.
        self.rate_limiter = RateLimiter(
            max_concurrent_per_provider=max_concurrent_per_provider,
            delay_between_requests=delay_between_requests
        )
        
        # Define LLM configurations
        self.llms = {
            # "DeepSeek Prover V2": {
            #     "provider": "deepseek",
            #     "model": "deepseek-ai/DeepSeek-Prover-V2-671B", 
            #     "uses_completion_tokens": False,
            #     "supports_temperature": True
            # },
            # "gpt-5-pro-2025-10-06": {
            #     "provider": "openai",
            #     "model": "gpt-5-pro-2025-10-06",
            #     "uses_completion_tokens": False,
            #     "supports_temperature": False,
            #     "use_responses_api": True,
            # },
            # "Claude Sonnet 4.5": {
            #     "provider": "anthropic",
            #     "model": "claude-sonnet-4-5",
            #     "uses_completion_tokens": False,
            #     "supports_temperature": False
            # },
            # "Gemini 3.0 Pro Preview": {
            #     "provider": "google",
            #     "model": "gemini-3-pro-preview",
            #     "uses_completion_tokens": False,
            #     "supports_temperature": True
            # },
            "o3-deep-research": {
               "provider": "openai",
               "model": "o3-deep-research",
               "uses_completion_tokens": False,
               "supports_temperature": False,
               "use_responses_api": True
            }
        }
        
        # System message for setting context
        self.system_message = """You are an expert mathematician with deep knowledge across all areas of mathematics including analysis, algebra, topology, number theory, combinatorics, and more.

When solving problems:
1. Provide complete, rigorous proofs with all steps fully justified
2. Use precise mathematical language and notation
3. Ensure and verify that each step follows logically from previous statements
4. Cite key theorems or definitions being used
5. Address edge cases and verify assumptions

Format your solution in clean LaTeX suitable for direct compilation. Use appropriate environments and display math for key equations. Your solutions should be at the level of a professional mathematician."""
        
        # Simple, direct user message template
        self.user_message_template = """Solve the following mathematics problem. Provide a complete, rigorous solution in LaTeX format.

Problem: {problem}"""

    def parse_problems(self, filepath: str) -> List[Dict[str, str]]:
        """Parse math problems from LaTeX file."""
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        problems = []
        
        # Find all sections
        sections = re.split(r'\\section\*\{([^}]+)\}', content)
        
        current_section = None
        for i, part in enumerate(sections):
            if i == 0:
                continue  # Skip content before first section
            
            if i % 2 == 1:  # Section name
                current_section = part
            else:  # Section content
                # Find all items in this section
                items = re.findall(r'\\item\s+(.*?)(?=\\item|\\end\{enumerate\}|$)', part, re.DOTALL)
                for item in items:
                    # Clean up the problem text
                    problem_text = item.strip()
                    if problem_text:
                        problems.append({
                            "section": current_section,
                            "problem": problem_text
                        })
        
        return problems
    
    def query_openai(self, model: str, prompt: str, uses_completion_tokens: bool = False, supports_temperature: bool = True, use_responses_api: bool = False) -> str:
        """Query OpenAI models."""
        try:
            # Use the Responses API for models that require it.
            # Use the Responses API for models that require it.
            if use_responses_api:
                params = {
                    "model": model,
                    "max_output_tokens": 16384,
                }
                
                # Special handling for o3-deep-research
                if "o3-deep-research" in model:
                    params["tools"] = [{"type": "web_search"}]
                    params["instructions"] = self.system_message + "\n\nYou MAY use the internet to verify steps, find standard references, or confirm equivalences to known results."
                    # mimic o3agent.py: use simple string content input
                    params["input"] = [
                        {"role": "user", "content": prompt}
                    ]
                    params["max_tool_calls"] = 50
                else:
                    # Standard behavior for other models (like GPT-5)
                    params["input"] = [
                        {"role": "system", "content": [{"type": "input_text", "text": self.system_message}]},
                        {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
                    ]

                if supports_temperature:
                    params["temperature"] = self.temperature

                response = self.openai_client.responses.create(**params)

                # 1) Try the convenience .output_text (preferred for o3)
                if getattr(response, "output_text", None):
                    return response.output_text

                # 2) Response payload exposes output blocks with explicit types (e.g., output_text).
                text_chunks = []
                for item in getattr(response, "output", None) or []:
                    for block in getattr(item, "content", None) or []:
                        if getattr(block, "type", None) == "output_text" and getattr(block, "text", None):
                            text_chunks.append(block.text)

                if text_chunks:
                    return "\n".join(text_chunks)
                
                # Check for error field
                if getattr(response, "error", None):
                    return f"Error from API: {response.error}"
                
                # Debug logging if still nothing found
                attributes = dir(response)
                print(f"DEBUG: Response attributes: {attributes}")
                print(f"DEBUG: Full response: {response}")

                return f"Error: No text content found in response for {model}"

            params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": self.system_message},
                    {"role": "user", "content": prompt}
                ]
            }
            
            # Set temperature for models that support it
            # Models that don't support temperature (like o3) will use their default (1.0)
            if supports_temperature:
                params["temperature"] = self.temperature
            
            # Some models use max_completion_tokens instead of max_tokens
            if uses_completion_tokens:
                params["max_completion_tokens"] = 16384
                # Add reasoning effort for o3 models
                if "o3" in model or "o1" in model:
                    params["reasoning_effort"] = "high"
            else:
                params["max_tokens"] = 16384
            
            response = self.openai_client.chat.completions.create(**params)
            return response.choices[0].message.content
        except Exception as e:
            return f"Error querying {model}: {str(e)}"
    
    def query_anthropic(self, model: str, prompt: str) -> str:
        """Query Anthropic models."""
        try:
            response = self.anthropic_client.messages.create(
                model=model,
                max_tokens=16384,
                temperature=self.temperature,
                system=self.system_message,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                thinking={                           # enables extended thinking
                    "type": "enabled",
                    "budget_tokens": 10000             # set how many internal reasoning tokens the model can use
                }
            )
            # When thinking mode is enabled, response.content may contain ThinkingBlock objects
            # We need to find the TextBlock (the actual response)
            for block in response.content:
                if hasattr(block, 'text'):
                    return block.text
            # Fallback: if no text block found, return error
            return f"Error: No text content found in response for {model}"
        except Exception as e:
            return f"Error querying {model}: {str(e)}"
    
    def query_google(self, model: str, prompt: str) -> str:
        """Query Gemini models (e.g. Gemini 2.5 Pro) with Google Search grounding."""
        try:
            grounding_tool = types.Tool(google_search=types.GoogleSearch())
            config = types.GenerateContentConfig(
                system_instruction=self.system_message,
                temperature=self.temperature,
                max_output_tokens= 16384,
                tools=[grounding_tool],
            )

            for attempt in range(3):  # simple retry loop
                response = self.google_client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )

                # 1) Try the convenience .text
                if getattr(response, "text", None):
                    return response.text

                # 2) Manually extract text parts, being careful with None values
                text_chunks = []

                candidates = getattr(response, "candidates", None) or []
                for cand in candidates:
                    content = getattr(cand, "content", None)
                    if not content:
                        continue

                    parts = getattr(content, "parts", None) or []
                    for part in parts:
                        text = getattr(part, "text", None)
                        if text:
                            text_chunks.append(text)

                if text_chunks:
                    return "\n".join(text_chunks)

                # 3) If still nothing, log and retry
                finish_reason = None
                if getattr(response, "candidates", None):
                    finish_reason = response.candidates[0].finish_reason
                print(
                    f"[Gemini warning] Empty response on attempt {attempt+1}; "
                    f"finish_reason={finish_reason}, "
                    f"usage={getattr(response, 'usage_metadata', None)}"
                )

            # If all attempts fail:
            return f"Error: No text content found in response for {model} after retries."

        except Exception as e:
            return f"Error querying {model}: {str(e)}"

    
    def query_qwen_local(self, model: str, prompt: str) -> str:
        """Query a local Qwen 2.5 model via Ollama's OpenAI-compatible API."""
        try:
            params = {
                "model": model,  # e.g. "qwen2.5"
                "messages": [
                    {"role": "system", "content": self.system_message},
                    {"role": "user", "content": prompt},
                ],
                "temperature": self.temperature,
                "max_tokens": 2048,  # local model; keep reasonably small
            }

            response = self.qwen_local_client.chat.completions.create(**params)
            return response.choices[0].message.content
        except Exception as e:
            return f"Error querying {model} (local Qwen): {str(e)}"

    def query_deepseek(self, model: str, prompt: str) -> str:
        """Query DeepSeek models."""
        try:
            params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": self.system_message},
                    {"role": "user", "content": prompt}
                ],
                "temperature": self.temperature,
                "max_tokens": 8192
            }
            
            response = self.deepseek_client.chat.completions.create(**params)
            return response.choices[0].message.content
        except Exception as e:
            return f"Error querying {model}: {str(e)}"


    def query_llm(self, llm_name: str, problem: str) -> str:
        """Query a specific LLM with a problem."""
        config = self.llms[llm_name]
        prompt = self.user_message_template.format(problem=problem)
        
        print(f"  Querying {llm_name}...")
        
        if config["provider"] == "openai":
            uses_completion_tokens = config.get("uses_completion_tokens", False)
            supports_temperature = config.get("supports_temperature", True)
            use_responses_api = config.get("use_responses_api", False)
            return self.query_openai(
                config["model"],
                prompt,
                uses_completion_tokens,
                supports_temperature,
                use_responses_api,
            )
        elif config["provider"] == "anthropic":
            return self.query_anthropic(config["model"], prompt)
        elif config["provider"] == "google":
            return self.query_google(config["model"], prompt)
        elif config["provider"] == "qwen_local":   # NEW
            return self.query_qwen_local(config["model"], prompt)
        elif config["provider"] == "deepseek":
            return self.query_deepseek(config["model"], prompt)
        else:
            return f"Unknown provider: {config['provider']}"
    
    async def query_llm_async(self, llm_name: str, problem: str) -> tuple[str, str]:
        """Query a specific LLM with a problem asynchronously.
        
        Returns:
            Tuple of (llm_name, response)
        """
        config = self.llms[llm_name]
        provider = config["provider"]
        prompt = self.user_message_template.format(problem=problem)
        
        # Acquire rate limiter permission
        await self.rate_limiter.acquire(provider)
        
        try:
            print(f"  Querying {llm_name}...")
            
            # Run the synchronous API call in a thread pool
            loop = asyncio.get_event_loop()
            
            if provider == "openai":
                uses_completion_tokens = config.get("uses_completion_tokens", False)
                supports_temperature = config.get("supports_temperature", True)
                use_responses_api = config.get("use_responses_api", False)
                response = await loop.run_in_executor(
                    None, 
                    lambda: self.query_openai(
                        config["model"],
                        prompt,
                        uses_completion_tokens,
                        supports_temperature,
                        use_responses_api,
                    )
                )
            elif provider == "anthropic":
                response = await loop.run_in_executor(
                    None,
                    lambda: self.query_anthropic(config["model"], prompt)
                )
            elif provider == "google":
                response = await loop.run_in_executor(
                    None,
                    lambda: self.query_google(config["model"], prompt)
                )
            elif provider == "qwen_local":  # NEW
                response = await loop.run_in_executor(
                    None,
                    lambda: self.query_qwen_local(config["model"], prompt),
                )
            elif provider == "deepseek":
                response = await loop.run_in_executor(
                    None,
                    lambda: self.query_deepseek(config["model"], prompt)
                )
            else:
                response = f"Unknown provider: {provider}"
            
            print(f"  ✓ Completed {llm_name}")
            return (llm_name, response)
        except Exception as e:
            error_msg = f"Error querying {llm_name}: {str(e)}"
            print(f"  ✗ {error_msg}")
            return (llm_name, error_msg)
        finally:
            # Always release the semaphore
            self.rate_limiter.release(provider)
    
    async def query_all_llms_parallel(self, problem: str) -> Dict[str, str]:
        """Query all LLMs in parallel for a single problem.
        
        Args:
            problem: The problem text to query
            
        Returns:
            Dictionary mapping LLM names to responses
        """
        # Create tasks for all LLMs
        tasks = [self.query_llm_async(llm_name, problem) for llm_name in self.llms.keys()]
        
        # Wait for all tasks to complete
        results = await asyncio.gather(*tasks)
        
        # Convert list of tuples to dictionary
        return dict(results)
    

    def process_single_problem(self, problem_data: Dict, problem_number: int, output_dir: str, use_parallel: bool = True):
        """Process a single problem and save to individual files.
        
        Args:
            problem_data: Dictionary containing problem information
            problem_number: The problem number (1-indexed)
            output_dir: Directory to save the output files
            use_parallel: Whether to query LLMs in parallel (default: True)
        """
        print(f"Processing problem {problem_number}: {problem_data['section']}")
        
        problem_results = {
            "problem_number": problem_number,
            "section": problem_data["section"],
            "problem": problem_data["problem"],
            "responses": {}
        }
        
        # Query each LLM (in parallel if enabled)
        if use_parallel:
            # Run async queries in parallel
            problem_results["responses"] = asyncio.run(
                self.query_all_llms_parallel(problem_data["problem"])
            )
        else:
            # Sequential queries (original behavior)
            for llm_name in self.llms.keys():
                response = self.query_llm(llm_name, problem_data["problem"])
                problem_results["responses"][llm_name] = response
        
        # Write results to model-specific folders
        if "original_index" in problem_data:
            safe_section = self._sanitize_folder_name(problem_data["section"])
            base_filename = f"{safe_section}_{problem_data['original_index']}"
        else:
            base_filename = f"problem_{problem_number:03d}"
        
        for llm_name, response in problem_results["responses"].items():
            # Create model-specific folder (sanitize folder name for filesystem)
            safe_model_name = self._sanitize_folder_name(llm_name)
            model_dir = os.path.join(output_dir, safe_model_name)
            os.makedirs(model_dir, exist_ok=True)
            
            # Write LaTeX file for this model
            tex_output = os.path.join(model_dir, f"{base_filename}.tex")
            
            print(f"  Writing {llm_name} LaTeX results to {tex_output}...")
            self.write_single_model_latex_results(problem_results, llm_name, response, tex_output)
        
        print(f"Completed problem {problem_number}\n")
        
        return problem_results
    
    def process_all_problems(
        self, 
        problems_file: str, 
        output_dir: str, 
        start_from: int = 1, 
        max_problems: int = None,
        parallel_problems: int = 1,
        parallel_llms: bool = True
    ):
        """Process all problems and save each to individual files.
        
        Args:
            problems_file: Path to the input file with problems
            output_dir: Directory to save output files
            start_from: Problem number to start from (1-indexed)
            max_problems: Maximum number of problems to process (None = all)
            parallel_problems: Number of problems to process in parallel (default: 1 for sequential)
            parallel_llms: Whether to query LLMs in parallel within each problem (default: True)
        """
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        print("Parsing problems...")
        problems = self.parse_problems(problems_file)
        total_problems = len(problems)
        print(f"Found {total_problems} problems\n")
        
        # Determine which problems to process
        start_idx = start_from - 1  # Convert to 0-indexed
        end_idx = total_problems if max_problems is None else min(start_idx + max_problems, total_problems)
        
        problems_to_process = problems[start_idx:end_idx]
        print(f"Processing problems {start_from} to {start_idx + len(problems_to_process)}")
        print(f"Parallelization: {parallel_problems} problem(s) at a time, LLMs in parallel: {parallel_llms}\n")
        
        if parallel_problems > 1:
            # Process multiple problems in parallel using ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=parallel_problems) as executor:
                # Submit all problems to the executor
                future_to_problem = {}
                for i, problem_data in enumerate(problems_to_process):
                    problem_number = start_idx + i + 1
                    future = executor.submit(
                        self.process_single_problem,
                        problem_data,
                        problem_number,
                        output_dir,
                        parallel_llms
                    )
                    future_to_problem[future] = problem_number
                
                # Process completed futures as they finish
                for future in as_completed(future_to_problem):
                    problem_number = future_to_problem[future]
                    try:
                        future.result()
                    except Exception as e:
                        print(f"ERROR processing problem {problem_number}: {str(e)}")
                        print("Continuing to next problem...\n")
        else:
            # Process each problem sequentially (original behavior)
            for i, problem_data in enumerate(problems_to_process):
                problem_number = start_idx + i + 1
                try:
                    self.process_single_problem(problem_data, problem_number, output_dir, parallel_llms)
                except Exception as e:
                    print(f"ERROR processing problem {problem_number}: {str(e)}")
                    print("Continuing to next problem...\n")
                    continue
        
        print(f"Done! All solutions saved to {output_dir}")

    def run_specific_problems(
        self,
        problems_list: List[Dict],
        output_dir: str,
        parallel_problems: int = 1,
        parallel_llms: bool = True
    ):
        """Process a specific list of problems and save each to individual files.
        
        Args:
            problems_list: List of problem dictionaries to process.
            output_dir: Directory to save output files.
            parallel_problems: Number of problems to process in parallel (default: 1 for sequential).
            parallel_llms: Whether to query LLMs in parallel within each problem (default: True).
        """
        os.makedirs(output_dir, exist_ok=True)
        
        print(f"Processing {len(problems_list)} specific problems.")
        print(f"Parallelization: {parallel_problems} problem(s) at a time, LLMs in parallel: {parallel_llms}\n")
        
        if parallel_problems > 1:
            with ThreadPoolExecutor(max_workers=parallel_problems) as executor:
                future_to_problem = {}
                for i, problem_data in enumerate(problems_list):
                    # Use original_index if available, otherwise use a sequential number
                    problem_number = problem_data.get("original_index", i + 1)
                    future = executor.submit(
                        self.process_single_problem,
                        problem_data,
                        problem_number,
                        output_dir,
                        parallel_llms
                    )
                    future_to_problem[future] = problem_number
                
                for future in as_completed(future_to_problem):
                    problem_number = future_to_problem[future]
                    try:
                        future.result()
                    except Exception as e:
                        print(f"ERROR processing problem {problem_number}: {str(e)}")
                        print("Continuing to next problem...\n")
        else:
            for i, problem_data in enumerate(problems_list):
                problem_number = problem_data.get("original_index", i + 1)
                try:
                    self.process_single_problem(problem_data, problem_number, output_dir, parallel_llms)
                except Exception as e:
                    print(f"ERROR processing problem {problem_number}: {str(e)}")
                    print("Continuing to next problem...\n")
                    continue
        
        print(f"Done! All solutions saved to {output_dir}")
    
    def _sanitize_folder_name(self, name: str) -> str:
        """Sanitize a model name to be filesystem-safe."""
        # Replace characters that are problematic in folder names
        safe_name = name.replace("/", "_").replace("\\", "_").replace(":", "_")
        safe_name = safe_name.replace("*", "_").replace("?", "_").replace('"', "_")
        safe_name = safe_name.replace("<", "_").replace(">", "_").replace("|", "_")
        # Remove leading/trailing spaces and dots
        safe_name = safe_name.strip(" .")
        return safe_name
    
    def write_single_model_results(self, problem_result: Dict, llm_name: str, response: str, output_file: str):
        """Write a single model's response to a text file."""
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write(f"MATH PROBLEM - {llm_name} RESPONSE\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 80 + "\n\n")
            
            f.write("=" * 80 + "\n")
            f.write(f"PROBLEM {problem_result['problem_number']}\n")
            f.write(f"Section: {problem_result['section']}\n")
            f.write("=" * 80 + "\n\n")
            
            f.write("PROBLEM STATEMENT:\n")
            f.write("-" * 80 + "\n")
            f.write(problem_result['problem'] + "\n")
            f.write("-" * 80 + "\n\n")
            
            f.write(f"\n{'*' * 80}\n")
            f.write(f"{llm_name} RESPONSE:\n")
            f.write(f"{'*' * 80}\n\n")
            f.write(response + "\n\n")
    
    def write_single_model_latex_results(self, problem_result: Dict, llm_name: str, response: str, output_file: str):
        """Write a single model's response to a LaTeX file."""
        with open(output_file, 'w', encoding='utf-8') as f:
            # LaTeX preamble
            f.write("\\documentclass[12pt]{article}\n")
            f.write("\\usepackage{amsmath,amssymb,amsthm}\n")
            f.write("\\usepackage[margin=1in]{geometry}\n")
            f.write("\\usepackage{hyperref}\n")
            f.write("\\usepackage{fancyhdr}\n")
            f.write("\\pagestyle{fancy}\n")
            f.write("\\fancyhf{}\n")
            f.write(f"\\rhead{{{llm_name} Solution}}\n")
            f.write("\\lhead{Generated: " + datetime.now().strftime('%Y-%m-%d') + "}\n")
            f.write("\\cfoot{\\thepage}\n\n")
            f.write(f"\\title{{Math Problem {problem_result['problem_number']} - {llm_name}}}\n")
            f.write("\\author{LLM Solution}\n")
            f.write("\\date{" + datetime.now().strftime('%B %d, %Y') + "}\n\n")
            f.write("\\begin{document}\n\n")
            f.write("\\maketitle\n\n")
            
            # Section for the problem
            f.write(f"\\section{{Problem {problem_result['problem_number']}: {problem_result['section']}}}\n\n")
            
            # Problem statement
            f.write("\\subsection*{Problem Statement}\n\n")
            f.write(problem_result['problem'] + "\n\n")
            
            # LLM response
            safe_name = llm_name.replace(".", "").replace("-", " ")
            f.write(f"\\subsection{{{safe_name} Solution}}\n\n")
            
            # Handle errors
            if response.startswith("Error"):
                f.write("\\textit{" + response.replace("_", "\\_").replace("#", "\\#") + "}\n\n")
            else:
                # Extract and clean LaTeX content
                latex_content = response
                
                # Extract from code blocks if present
                if "```latex" in response or "```tex" in response:
                    latex_match = re.search(r'```(?:latex|tex)\n(.*?)```', response, re.DOTALL)
                    if latex_match:
                        latex_content = latex_match.group(1)
                
                # Remove document structure elements
                latex_content = re.sub(r'\\documentclass(\[.*?\])?\{.*?\}', '', latex_content)
                latex_content = re.sub(r'\\usepackage(\[.*?\])?\{.*?\}', '', latex_content, flags=re.MULTILINE)
                latex_content = re.sub(r'\\begin\{document\}', '', latex_content)
                latex_content = re.sub(r'\\end\{document\}', '', latex_content)
                latex_content = re.sub(r'\\title\{.*?\}', '', latex_content)
                latex_content = re.sub(r'\\author\{.*?\}', '', latex_content)
                latex_content = re.sub(r'\\date\{.*?\}', '', latex_content)
                latex_content = re.sub(r'\\maketitle', '', latex_content)
                
                # Remove multiple blank lines
                latex_content = re.sub(r'\n\s*\n\s*\n+', '\n\n', latex_content)
                
                f.write(latex_content.strip() + "\n\n")
            
            f.write("\\end{document}\n")
    
    def write_results(self, results: List[Dict], output_file: str):
        """Write results to a formatted text file."""
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("MATH PROBLEMS LLM RESPONSES\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total Problems: {len(results)}\n")
            f.write("=" * 80 + "\n\n")
            
            for result in results:
                f.write("=" * 80 + "\n")
                f.write(f"PROBLEM {result['problem_number']}\n")
                f.write(f"Section: {result['section']}\n")
                f.write("=" * 80 + "\n\n")
                
                f.write("PROBLEM STATEMENT:\n")
                f.write("-" * 80 + "\n")
                f.write(result['problem'] + "\n")
                f.write("-" * 80 + "\n\n")
                
                for llm_name, response in result['responses'].items():
                    f.write(f"\n{'*' * 80}\n")
                    f.write(f"{llm_name} RESPONSE:\n")
                    f.write(f"{'*' * 80}\n\n")
                    f.write(response + "\n\n")
                
                f.write("\n\n")
    
    def write_latex_results(self, results: List[Dict], output_file: str):
        """Write results to a LaTeX file."""
        with open(output_file, 'w', encoding='utf-8') as f:
            # LaTeX preamble
            f.write("\\documentclass[12pt]{article}\n")
            f.write("\\usepackage{amsmath,amssymb,amsthm}\n")
            f.write("\\usepackage[margin=1in]{geometry}\n")
            f.write("\\usepackage{hyperref}\n")
            f.write("\\usepackage{fancyhdr}\n")
            f.write("\\pagestyle{fancy}\n")
            f.write("\\fancyhf{}\n")
            f.write("\\rhead{Math Problems LLM Responses}\n")
            f.write("\\lhead{Generated: " + datetime.now().strftime('%Y-%m-%d') + "}\n")
            f.write("\\cfoot{\\thepage}\n\n")
            f.write("\\title{Math Problems LLM Responses}\n")
            f.write("\\author{Multi-LLM Analysis}\n")
            f.write("\\date{" + datetime.now().strftime('%B %d, %Y') + "}\n\n")
            f.write("\\begin{document}\n\n")
            f.write("\\maketitle\n\n")
            f.write("\\tableofcontents\n")
            f.write("\\newpage\n\n")
            
            for result in results:
                # Section for each problem
                f.write(f"\\section{{Problem {result['problem_number']}: {result['section']}}}\n\n")
                
                # Problem statement
                f.write("\\subsection*{Problem Statement}\n\n")
                f.write(result['problem'] + "\n\n")
                
                # Each LLM response
                for llm_name, response in result['responses'].items():
                    # Clean up the LLM name for LaTeX section
                    safe_name = llm_name.replace(".", "").replace("-", " ")
                    f.write(f"\\subsection{{{safe_name} Solution}}\n\n")
                    
                    # Handle errors
                    if response.startswith("Error"):
                        f.write("\\textit{" + response.replace("_", "\\_").replace("#", "\\#") + "}\n\n")
                        continue
                    
                    # Extract and clean LaTeX content
                    latex_content = response
                    
                    # Extract from code blocks if present
                    if "```latex" in response or "```tex" in response:
                        latex_match = re.search(r'```(?:latex|tex)\n(.*?)```', response, re.DOTALL)
                        if latex_match:
                            latex_content = latex_match.group(1)
                    
                    # Remove document structure elements
                    latex_content = re.sub(r'\\documentclass(\[.*?\])?\{.*?\}', '', latex_content)
                    latex_content = re.sub(r'\\usepackage(\[.*?\])?\{.*?\}', '', latex_content, flags=re.MULTILINE)
                    latex_content = re.sub(r'\\begin\{document\}', '', latex_content)
                    latex_content = re.sub(r'\\end\{document\}', '', latex_content)
                    latex_content = re.sub(r'\\title\{.*?\}', '', latex_content)
                    latex_content = re.sub(r'\\author\{.*?\}', '', latex_content)
                    latex_content = re.sub(r'\\date\{.*?\}', '', latex_content)
                    latex_content = re.sub(r'\\maketitle', '', latex_content)
                    
                    # Remove multiple blank lines
                    latex_content = re.sub(r'\n\s*\n\s*\n+', '\n\n', latex_content)
                    
                    f.write(latex_content.strip() + "\n\n")
                
                f.write("\\newpage\n\n")
            
            f.write("\\end{document}\n")


    def load_problems_from_json(self, filepath: str, filter_criteria: Dict[str, List[int]] = None) -> List[Dict[str, str]]:
        """Load problems from a JSON hashmap with optional filtering.
        
        Args:
            filepath: Path to the JSON file
            filter_criteria: Dictionary mapping section names to list of 1-based indices
            
        Returns:
            List of problem dictionaries
        """
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        problems = []
        
        if filter_criteria:
            for section, indices in filter_criteria.items():
                if section in data:
                    section_problems = data[section]
                    for idx in indices:
                        # Convert 1-based index to 0-based
                        zero_idx = idx - 1
                        if 0 <= zero_idx < len(section_problems):
                            problems.append({
                                "section": section,
                                "problem": section_problems[zero_idx],
                                "original_index": idx
                            })
                        else:
                            print(f"Warning: Index {idx} out of bounds for section '{section}'")
                else:
                    print(f"Warning: Section '{section}' not found in JSON")
        else:
            # Load all problems if no filter provided
            for section, section_problems in data.items():
                for i, problem in enumerate(section_problems):
                    problems.append({
                        "section": section,
                        "problem": problem,
                        "original_index": i + 1
                    })
                    
        return problems

    def run_specific_problems(self, problems: List[Dict], output_dir: str, parallel_llms: bool = True, parallel_problems: int = 1):
        """Run specific loaded problems.
        
        Args:
            problems: List of problem dictionaries to process
            output_dir: Directory to save results
            parallel_llms: Whether to query LLMs in parallel for each problem
            parallel_problems: Number of problems to process in parallel
        """
        os.makedirs(output_dir, exist_ok=True)
        
        print(f"Processing {len(problems)} specific problems...")
        print(f"Parallelization: {parallel_problems} problem(s) at a time, LLMs in parallel: {parallel_llms}\n")
        
        if parallel_problems > 1:
            # Process multiple problems in parallel using ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=parallel_problems) as executor:
                # Submit all problems to the executor
                future_to_problem = {}
                for i, problem_data in enumerate(problems):
                    # Use a unique problem number based on loop index
                    problem_number = i + 1 
                    future = executor.submit(
                        self.process_single_problem,
                        problem_data,
                        problem_number,
                        output_dir,
                        parallel_llms
                    )
                    future_to_problem[future] = problem_number
                
                # Process completed futures as they finish
                for future in as_completed(future_to_problem):
                    problem_number = future_to_problem[future]
                    try:
                        future.result()
                    except Exception as e:
                        print(f"ERROR processing problem {problem_number}: {str(e)}")
                        print("Continuing to next problem...\n")
        else:
            # Sequential processing (original behavior)
            for i, problem_data in enumerate(problems):
                problem_number = i + 1 
                try:
                    self.process_single_problem(problem_data, problem_number, output_dir, parallel_llms)
                except Exception as e:
                    print(f"ERROR processing problem {problem_data['section']} #{problem_data.get('original_index')}: {str(e)}")
                    continue
                
        print(f"Done! All solutions saved to {output_dir}")


if __name__ == "__main__":
    import glob
    
    # Initialize agent
    agent = MathLLMAgent(max_concurrent_per_provider=5, delay_between_requests=2.0)
    
    print("Loading all problems to check for missing o3-deep-research solutions...")
    # Load all problems without filtering first
    all_problems = agent.load_problems_from_json("math_problems_dict.json", filter_criteria=None)
    
    print(f"Total problems in JSON: {len(all_problems)}")
    
    problems_to_run = []
    
    # Target specific model folder
    target_model = "o3-deep-research"
    safe_model_name = agent._sanitize_folder_name(target_model)
    print(f"Checking for solutions in: final_solutions/{safe_model_name}")

    for p in all_problems:
        idx = p["original_index"]
        section = p["section"]
        
        # Sanitize section name for file matching
        safe_section = agent._sanitize_folder_name(section)
        
        # Check if solutions exist in the o3 folder specifically
        # Pattern 1: Raw output -> final_solutions/o3/Section_Idx.tex
        # Pattern 2: Anonymized -> final_solutions/o3/Section_Idx_*.tex
        
        raw_pattern = os.path.join("final_solutions", safe_model_name, f"{safe_section}_{idx}.tex")
        anon_pattern = os.path.join("final_solutions", safe_model_name, f"{safe_section}_{idx}_*.tex")
        
        existing_raw = glob.glob(raw_pattern)
        existing_anon = glob.glob(anon_pattern)
        
        # If no files found for this problem index in the o3 folder, add it
        if not existing_raw and not existing_anon:
            problems_to_run.append(p)
            
    print(f"Found {len(problems_to_run)} problems that do NOT have o3 solutions.")
    
    if problems_to_run:
        # Sort by section and then index for cleaner output
        problems_to_run.sort(key=lambda x: (x["section"], x["original_index"]))
        
        # Run with moderate parallelism (3 problems at a time)
        print("Starting o3-deep-research generation for missing problems...")
        agent.run_specific_problems(problems_to_run, "final_solutions", parallel_llms=True, parallel_problems=3)
    else:
        print("All problems already have o3 solutions! Nothing to do.")
