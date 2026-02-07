import os
import sys
import glob
import subprocess
import logging

# Configure logging to output to both file and console
script_dir = os.path.dirname(os.path.abspath(__file__))
log_file = os.path.join(script_dir, "batch_to_vtt.py.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

def load_skip_list():
    """Load skip list from blacklist.txt and multispeaker_list.txt"""
    skip_set = set()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)
    
    skip_files = [
        os.path.join(project_root, "data", "blacklist.txt"),
        os.path.join(project_root, "data", "multispeaker_list.txt"),
    ]
    
    for skip_file in skip_files:
        if os.path.exists(skip_file):
            with open(skip_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        skip_set.add(line)
            logging.info(f"Loaded {skip_file}")
        else:
            logging.warning(f"Skip list file not found: {skip_file}")
    
    return skip_set

def batch_to_vtt(mp3_dir, vtt_dir):
    if not os.path.isdir(mp3_dir):
        logging.error(f"Directory {mp3_dir} not found.")
        return

    # Load skip list
    skip_set = load_skip_list()
    logging.info(f"Total files in skip list: {len(skip_set)}")

    # Create output directory if it doesn't exist
    if not os.path.exists(vtt_dir):
        os.makedirs(vtt_dir)
        logging.info(f"Created output directory: {vtt_dir}")

    # Find all mp3 files in the target directory
    mp3_files = glob.glob(os.path.join(mp3_dir, "*.mp3"))
    
    if not mp3_files:
        logging.warning(f"No mp3 files found in {mp3_dir}")
        return

    logging.info(f"Found {len(mp3_files)} mp3 files in {mp3_dir}")

    # Get the directory where this script is located to find to_vtt.py
    script_dir = os.path.dirname(os.path.abspath(__file__))
    to_vtt_script = os.path.join(script_dir, "to_vtt.py")

    if not os.path.exists(to_vtt_script):
        logging.error(f"to_vtt.py not found at {to_vtt_script}")
        return

    for mp3_file in mp3_files:
        basename = os.path.splitext(os.path.basename(mp3_file))[0]
        mp3_basename = os.path.basename(mp3_file)
        
        # Check if the file is in the skip list
        if mp3_basename in skip_set:
            logging.info(f"Skip (in skip list): {mp3_basename}")
            continue
        
        # vtt file is saved to the specified vtt_directory
        vtt_file = os.path.join(vtt_dir, f"{basename}.vtt")

        if os.path.exists(vtt_file):
            logging.info(f"Skip: {vtt_file} already exists.")
            continue

        logging.info(f"Processing: {mp3_file} -> {vtt_file}")
        
        try:
            # Run to_vtt.py as a subprocess
            mp3_abs_path = os.path.abspath(mp3_file)
            vtt_abs_path = os.path.abspath(vtt_file)
            
            result = subprocess.run(
                [sys.executable, to_vtt_script, mp3_abs_path, vtt_abs_path],
                cwd=mp3_dir, # cwd allows to_vtt.py to access local resources if needed, though arguments are absolute
                capture_output=False,
                check=False
            )

            if result.returncode != 0:
                logging.error(f"Error processing {mp3_file}. Exit code: {result.returncode}. Skipping...")
            
        except Exception as e:
            logging.error(f"Unexpected error processing {mp3_file}: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python batch_to_vtt.py <mp3_directory> <vtt_directory>")
    else:
        mp3_dir = sys.argv[1]
        vtt_dir = sys.argv[2]
        batch_to_vtt(mp3_dir, vtt_dir)
