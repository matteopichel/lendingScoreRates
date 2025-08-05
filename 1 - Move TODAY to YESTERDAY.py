import os
import shutil
import json


# ------------------------
# Load Config
# ------------------------

def load_config(config_path="config.json"):
    """Load JSON config file."""
    try:
        with open(config_path, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"Failed to load config: {e}")
        return None


# ------------------------
# Copy and Clear Functions
# ------------------------

def copy_and_clear_json(today_file, yesterday_file):
    """Copy the contents of today_file to yesterday_file and then clear today_file."""
    try:
        shutil.copy(today_file, yesterday_file)
        print(f"Copied {today_file} to {yesterday_file}")

        with open(today_file, 'w') as file:
            file.truncate()
        print(f"Cleared contents of {today_file}")

    except Exception as e:
        print(f"Error processing {today_file}: {e}")


def copy_folder(today_folder, yesterday_folder):
    """Copy all files from today_folder to yesterday_folder."""
    try:
        os.makedirs(yesterday_folder, exist_ok=True)

        for filename in os.listdir(today_folder):
            source_file = os.path.join(today_folder, filename)
            destination_file = os.path.join(yesterday_folder, filename)

            if os.path.isfile(source_file):
                shutil.copy(source_file, destination_file)
                print(f"Copied {source_file} to {destination_file}")

    except Exception as e:
        print(f"Error processing folder {today_folder}: {e}")


def copy_files(config):
    """Copy and clear JSON files, then copy CSV files from Today Rates to Yesterday Rates."""
    for pair in config.get("json_files", []):
        copy_and_clear_json(pair["today"], pair["yesterday"])

    copy_folder(config["today_folder"], config["yesterday_folder"])


# ------------------------
# Main Execution
# ------------------------

def main():
    config = load_config()
    if config:
        copy_files(config)


if __name__ == "__main__":
    main()
