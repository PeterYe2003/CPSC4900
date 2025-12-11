import json

def main():
    with open('rephrased_problems-full.json', 'r') as f:
        problems = json.load(f)
    
    ids = [p['original_id'] for p in problems]
    ids.sort()
    
    print(f"Count: {len(ids)}")
    print(f"Min ID: {min(ids)}")
    print(f"Max ID: {max(ids)}")
    
    expected_ids = set(range(1, 227))
    actual_ids = set(ids)
    
    missing = expected_ids - actual_ids
    print(f"Missing IDs: {missing}")

if __name__ == "__main__":
    main()
