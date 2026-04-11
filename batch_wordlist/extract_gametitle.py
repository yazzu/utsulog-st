import os
import json
import re

def load_exclude_keywords(file_path):
    """Load exclusion keywords from a file."""
    if not os.path.exists(file_path):
        print(f"Warning: Exclude file {file_path} not found.")
        return set()
    with open(file_path, 'r', encoding='utf-8') as f:
        return {line.strip() for line in f if line.strip()}

def load_replace_keywords(file_path):
    """Load replacement mappings from a TSV file."""
    if not os.path.exists(file_path):
        print(f"Warning: Replace file {file_path} not found.")
        return {}
    replacements = {}
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            if len(parts) >= 2:
                replacements[parts[0].strip()] = parts[1].strip()
    return replacements

def main():
    """
    Extract game titles from NDJSON file based on 【】 brackets and hashtags.
    """
    input_file = os.environ.get("VIDEOS_NDJSON")
    dictionary_dir = os.environ.get("DICTIONARY", "batch_wordlist/dictionary")
    output_file = os.path.join(dictionary_dir, "03_game_title.txt")
    
    if not input_file:
        print("Error: VIDEOS_NDJSON environment variable is not set.")
        return
    if not output_file:
        print("Error: GAME_TITLE environment variable is not set.")
        return
        
    if not os.path.exists(input_file):
        print(f"Error: Input file {input_file} not found.")
        return

    # Load external dictionaries
    exclude_file = os.environ.get("EXCLUDE_KEYWORDS")
    replace_file = os.environ.get("REPLACE_KEYWORDS")
    
    exclude_keywords = load_exclude_keywords(exclude_file)
    replace_keywords = load_replace_keywords(replace_file)

    game_titles = set()
    
    print(f"Reading from {input_file}...")
    
    try:
        count = 0
        with open(input_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    title = data.get("title", "")
                    count += 1
                    
                    # Extract matches within 【】
                    all_matches = re.findall(r"【(.*?)】", title)
                    
                    for match in all_matches:
                        # Split by "/" or "／" if present
                        parts = re.split(r"[/／]", match)
                        for part in parts:
                            # Strip whitespace and hash characters from both ends
                            clean_part = part.strip().lstrip('#＃').rstrip('#＃').strip()
                            
                            if not clean_part:
                                continue
                                
                            # Rule: Game title itself must not contain # or ＃
                            if '#' in clean_part or '＃' in clean_part:
                                continue

                            # Check if matches any exclude keywords (case-insensitive)
                            should_exclude = False
                            clean_part_lower = clean_part.lower()
                            for kw in exclude_keywords:
                                kw_clean = kw.strip().lstrip('#＃').rstrip('#＃').strip().lower()
                                if kw_clean and kw_clean in clean_part_lower:
                                    should_exclude = True
                                    break

                            # Apply replacements (exclude check)
                            if clean_part in replace_keywords:
                                clean_part = replace_keywords[clean_part]
                                
                            # Skip if it's just a number
                            if clean_part.isdigit():
                                continue
                            
                            if not should_exclude and clean_part:
                                game_titles.add(clean_part)
                                
                except json.JSONDecodeError:
                    continue
                    
        print(f"Processed {count} videos.")
                    
        # Sort results
        sorted_titles = sorted(list(game_titles))
        
        # Ensure output directory exists
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            for title in sorted_titles:
                f.write(title + "\n")
                
        print(f"Successfully extracted {len(sorted_titles)} unique potential game titles to {output_file}")
        
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()
