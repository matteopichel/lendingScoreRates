import os
import shutil

# ------------------------
# Part 1: Copy and Clear Functions
# ------------------------

def copy_and_clear_json(today_file, yesterday_file):
    """Copy the contents of today_file to yesterday_file and then clear today_file."""
    try:
        shutil.copy(today_file, yesterday_file)
        print(f"Copied {today_file} to {yesterday_file}")
        
        # Clear the contents of the today file
        with open(today_file, 'w') as file:
            file.truncate()
        print(f"Cleared contents of {today_file}")
    
    except Exception as e:
        print(f"Error processing {today_file}: {e}")

def copy_folder(today_folder, yesterday_folder):
    """Copy all files from today_folder to yesterday_folder."""
    try:
        os.makedirs(yesterday_folder, exist_ok=True)  # Ensure the destination folder exists
        
        for filename in os.listdir(today_folder):
            source_file = os.path.join(today_folder, filename)
            destination_file = os.path.join(yesterday_folder, filename)
            
            if os.path.isfile(source_file):
                shutil.copy(source_file, destination_file)
                print(f"Copied {source_file} to {destination_file}")
    
    except Exception as e:
        print(f"Error processing folder {today_folder}: {e}")

def copy_files():
    """Copy and clear JSON files, then copy CSV files from Today Rates to Yesterday Rates."""
    json_files = [
        ("TODAY_purchase_rates.json", "YESTERDAY_purchase_rates.json"),
        ("TODAY_remo_rates.json", "YESTERDAY_remo_rates.json")
    ]
    
    for today_file, yesterday_file in json_files:
        copy_and_clear_json(today_file, yesterday_file)
    
    # Copy CSV files from the Today Rates folder to the Yesterday Rates folder.
    copy_folder("/Users/mattpj/projects/rates_new/rates/Today Rates", "/Users/mattpj/projects/rates_new/rates/Yesterday Rates")


# ------------------------
# Main Execution
# ------------------------

def main():
    copy_files()

if __name__ == "__main__":
    main()
