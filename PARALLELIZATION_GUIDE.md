# Agent Parallelization Guide

## Overview

The agent now supports **two levels of parallelization** to significantly speed up processing:

1. **LLM-level parallelization**: Query all 6 LLMs simultaneously for each problem
2. **Problem-level parallelization**: Process multiple problems at the same time

## Performance Improvements

### Before Parallelization
- **Sequential processing**: 1 problem → 6 LLMs → wait → next problem
- Time per problem: ~30-60 seconds (5-10 seconds per LLM × 6 LLMs)
- Time for 100 problems: **50-100 minutes**

### After Parallelization (LLM-level only)
- **Parallel LLM queries**: All 6 LLMs queried simultaneously per problem
- Time per problem: ~5-10 seconds (slowest LLM)
- Time for 100 problems: **8-17 minutes** (6x faster!)

### After Full Parallelization (Both levels)
- **Parallel LLM queries + 3 problems at once**
- Time per problem: ~2-4 seconds effective
- Time for 100 problems: **3-7 minutes** (15-20x faster!)

## Usage

### Basic Usage (Parallel LLMs only)

```python
agent = MathLLMAgent()
agent.process_all_problems(
    problems_file, 
    output_dir,
    parallel_llms=True  # Default: enables parallel LLM queries
)
```

### Recommended: Full Parallelization

```python
agent = MathLLMAgent()
agent.process_all_problems(
    problems_file, 
    output_dir,
    parallel_problems=3,    # Process 3 problems simultaneously
    parallel_llms=True      # Query all LLMs in parallel
)
```

### Conservative (Sequential problems, parallel LLMs)

```python
agent = MathLLMAgent()
agent.process_all_problems(
    problems_file, 
    output_dir,
    parallel_problems=1,    # One problem at a time
    parallel_llms=True      # But LLMs in parallel
)
```

### Original Behavior (No parallelization)

```python
agent = MathLLMAgent()
agent.process_all_problems(
    problems_file, 
    output_dir,
    parallel_problems=1,    # One problem at a time
    parallel_llms=False     # LLMs queried sequentially
)
```

## Parameters

### `parallel_problems` (int, default: 1)
- Number of problems to process simultaneously
- **Recommended**: 3-5 for most systems
- Higher values = faster but more API rate limit risk
- Consider your API rate limits:
  - With 3 problems in parallel + 6 LLMs = 18 concurrent API calls
  - With 5 problems in parallel + 6 LLMs = 30 concurrent API calls

### `parallel_llms` (bool, default: True)
- Whether to query all LLMs in parallel for each problem
- **Recommended**: Always True (no downside)
- Uses asyncio to make concurrent API calls
- Each LLM is called independently, results gathered when all complete

## API Rate Limits

Be mindful of rate limits when choosing `parallel_problems`:

| Parallel Problems | Total Concurrent Calls | Risk Level |
|-------------------|------------------------|------------|
| 1                 | 6                      | Low        |
| 3                 | 18                     | Medium     |
| 5                 | 30                     | High       |
| 10                | 60                     | Very High  |

**Recommendation**: Start with `parallel_problems=3` and adjust based on rate limit errors.

## Error Handling

- Each problem is processed independently
- If one problem fails, others continue
- If one LLM fails, other LLMs still return results
- Errors are logged but don't stop the entire process

## Technical Details

### LLM Parallelization
- Uses Python's `asyncio` with `loop.run_in_executor()`
- Wraps synchronous API calls in async functions
- All 6 LLMs queried simultaneously using `asyncio.gather()`
- Results collected as they complete

### Problem Parallelization
- Uses `concurrent.futures.ThreadPoolExecutor`
- Thread pool size = `parallel_problems` parameter
- Problems processed as workers become available
- Results written immediately upon completion

### Thread Safety
- Each problem writes to separate files (no conflicts)
- API client instances are thread-safe
- No shared state between problem processing

## Examples

### Testing with a few problems
```python
agent.process_all_problems(
    "math_problems.txt", 
    "solutions",
    max_problems=5,       # Just process 5 problems
    parallel_problems=2,  # Process 2 at a time
    parallel_llms=True
)
```

### Resume from problem 50 with full parallelization
```python
agent.process_all_problems(
    "math_problems.txt", 
    "solutions",
    start_from=50,        # Resume from problem 50
    parallel_problems=3,
    parallel_llms=True
)
```

### Maximum speed (use carefully!)
```python
agent.process_all_problems(
    "math_problems.txt", 
    "solutions",
    parallel_problems=5,  # More aggressive
    parallel_llms=True
)
```

## Monitoring

The agent prints progress updates:
```
Processing problem 1: Analysis
  Querying GPT-4o...
  Querying o3...
  Querying GPT-5...
  Querying Gemini 2.5 Pro...
  Querying Opus 4.1...
  Querying Sonnet 4.5...
  ✓ Completed GPT-4o
  ✓ Completed Sonnet 4.5
  ✓ Completed Gemini 2.5 Pro
  ...
  Writing results to solutions/problem_001.txt...
  Writing LaTeX results to solutions/problem_001.tex...
Completed problem 1
```

## Troubleshooting

### Rate Limit Errors
**Symptom**: "Error querying [model]: Rate limit exceeded"
**Solution**: Reduce `parallel_problems` or add delays between problems

### Memory Issues
**Symptom**: System becomes slow or unresponsive
**Solution**: Reduce `parallel_problems` to 2 or 1

### Inconsistent Results
**Symptom**: Some problems missing responses
**Solution**: Check error messages, may need to reprocess failed problems

## Best Practices

1. **Start conservative**: Begin with `parallel_problems=1` to verify everything works
2. **Gradually increase**: Test with 3, then 5 if no issues
3. **Monitor rate limits**: Watch for rate limit errors in the first few minutes
4. **Use for large batches**: Parallelization shines with 10+ problems
5. **Check your APIs**: Verify your API keys have sufficient quotas

