import os
import csv
import json


def process_csv(file_path):
    """
    Process the CSV file to calculate:
      - The sum of the "Rate" column (converted to float)
      - The count of rows (products)
    It normalizes header names and cleans the value by stripping extra characters.
    """
    total_rate = 0.0
    product_count = 0
    with open(file_path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        field_mapping = {field.strip().lower(): field for field in reader.fieldnames}
        rate_field = field_mapping.get("rate")
        if not rate_field:
            print(f"Warning: No 'Rate' column found in {file_path}")
            return 0.0, 0

        for row in reader:
            raw_value = row.get(rate_field, "").strip()
            for char in ['%', '$', ',']:
                raw_value = raw_value.replace(char, '')
            try:
                rate = float(raw_value) if raw_value else 0.0
            except ValueError:
                rate = 0.0
            total_rate += rate
            product_count += 1
    return total_rate, product_count


def main():
    # Load config file
    with open("config.json") as f:
        config = json.load(f)

    today_folder = config.get("today_folder", "Today Rates")
    yesterday_folder = config.get("yesterday_folder", "Yesterday Rates")

    # List all CSV files in the Today Rates folder.
    files = [f for f in os.listdir(today_folder) if f.lower().endswith('.csv')]

    results = []

    for file_name in files:
        today_file = os.path.join(today_folder, file_name)
        yesterday_file = os.path.join(yesterday_folder, file_name)

        if not os.path.exists(yesterday_file):
            print(f"Warning: {yesterday_file} does not exist. Skipping this file.")
            continue

        # Process both CSV files.
        today_total, today_count = process_csv(today_file)
        yesterday_total, yesterday_count = process_csv(yesterday_file)

        # Determine statuses.
        rate_status = "Same" if today_total == yesterday_total else "Changed"
        count_status = "Same" if today_count == yesterday_count else "Changed"

        lender_name = os.path.splitext(file_name)[0]

        results.append([
            lender_name,
            yesterday_total,
            today_total,
            rate_status,
            yesterday_count,
            today_count,
            count_status
        ])

    # Sort rows with changes first.
    results.sort(key=lambda row: (row[3] == "Same" and row[6] == "Same"))

    output_file = "rate_differences.csv"
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        header = [
            'Lender',
            'Total Rate Yesterday',
            'Total Rate Today',
            'Rate Status',
            'Product Count Yesterday',
            'Product Count Today',
            'Product Count Status'
        ]
        writer.writerow(header)
        for row in results:
            writer.writerow(row)

    print(f"Comparison complete. Results saved to '{output_file}'.")


if __name__ == "__main__":
    main()
