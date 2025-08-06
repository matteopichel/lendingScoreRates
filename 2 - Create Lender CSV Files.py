import json
import pandas as pd
import os
import re

# ------------------------
# Load config
# ------------------------
with open("config.json") as f:
    config = json.load(f)

# Define a mapping of fields to include and their corresponding column names
field_mapping = {
    "lender": "Lender",
    "productDescription": "Lender's Reference",
    "initialRateType": "Rate Type",
    "initialRateValue": "Rate",
    "initialPeriod": "Initial Period",
    "revertRate": "Revert Rate",
    "maxLtv": "Max LTV",
    "cashback": "Cashback",
    "minLoanPolicy": "Min Loan",
    "maxLoanPolicy": "Max Loan",
    "productCode": "Product Code"
}

# Define the list of specified lenders
specified_lenders = [
    "Aldermore", "Barclays", "Bluestone", "Coventry", 
    "Kensington", "Kent Reliance", "Melton Building Society Credit Repair",
    "Metro", "Norton Home Loans", "Pepper", "Precise", "Skipton",
    "Tandem", "The Mortgage Lender", "United Trust Bank", "Vida",
    "West One", "Atom Bank", "Generation Home"
]

normalized_specified_lenders = {l.lower().strip() for l in specified_lenders}

print("Purchase JSON path:", config["paths"]["purchase_json"])
print("Remortgage JSON path:", config["paths"]["remo_json"])


def load_json_data(file_path):
    """Load JSON data from a given file path and flatten numeric wrappers."""
    if not os.path.exists(file_path):
        print(f"Error: JSON file '{file_path}' not found!")
        return []
    with open(file_path) as json_file:
        raw = json.load(json_file)
    data = raw if isinstance(raw, list) else [raw]

    for prod in data:
    # Flatten numeric wrappers for general fields
        for k in ("cashback", "revertRate", "initialRateValue"):
            v = prod.get(k)
            if isinstance(v, dict) and "parsedValue" in v:
                prod[k] = v["parsedValue"]

    # Handle maxLtv: use baseValues if available
        if "baseValues" in prod and isinstance(prod["baseValues"], dict):
            base_max_ltv = prod["baseValues"].get("maxLtv", {})
            if isinstance(base_max_ltv, dict) and "parsedValue" in base_max_ltv:
                prod["maxLtv"] = base_max_ltv["parsedValue"]
            else:
                v = prod.get("maxLtv")
                if isinstance(v, dict) and "parsedValue" in v:
                    prod["maxLtv"] = v["parsedValue"]
        else:
            v = prod.get("maxLtv")
            if isinstance(v, dict) and "parsedValue" in v:
                prod["maxLtv"] = v["parsedValue"]

    # Flatten any fees entries
        fees = prod.get("fees")
        if isinstance(fees, dict):
            for fk, fv in list(fees.items()):
                if isinstance(fv, dict) and "parsedValue" in fv:
                    fees[fk] = fv["parsedValue"]

    return data

# ------------------------
# Use config paths
# ------------------------
purchase_data = load_json_data(config["paths"]["purchase_json"])
remo_data     = load_json_data(config["paths"]["remo_json"])

# Mark purchase/remo
for prod in purchase_data:
    prod["Customer Type"] = "HOMEMOVER,FTB"
for prod in remo_data:
    prod["Customer Type"] = "REMORTGAGE"

json_data = purchase_data + remo_data

used_bluestone_rtb_keys = set()
used_bluestone_none_keys = set()
used_westone_product_codes = set()

# Debug info
print(f"Loaded {len(json_data)} entries from JSON.")
lender_names_in_json = set(p.get("lender", "MISSING") for p in json_data)
print(f"Lenders in JSON: {lender_names_in_json}")

product_data = []
for product in json_data:
    lender = product.get("lender", "Unknown").strip()
    if lender.lower() not in normalized_specified_lenders:
        continue

    # Skip trackers or discounts
    rt = (product.get("initialRateType") or "").strip().lower()
    if rt in ["tracker", "discount"]:
        continue

    # fees
    fees = product.get("fees", {})
    fee_dict = {
        "Valuation Fee": fees.get("0", 0),
        "Upfront Fee": fees.get("1", 0),
        "Arrangement Fee": fees.get("3", 0),
        "TT": fees.get("4", 0),
        "Exit Fee": fees.get("11", 0)
    }

    # main row
    row = {field_mapping[k]: product.get(k, None) for k in field_mapping}
    row.update(fee_dict)

    # Default scheme & type from JSON
    row["Customer Type"] = product.get("Customer Type", "HOMEMOVER,FTB")
    row["Purchase Scheme"] = "NONE"

    # Shared Ownership
    if product.get("sharedOwnership") in [1, 2]:
        row["Customer Type"] = "ALL"
        row["Purchase Scheme"] = "SHARED_OWNERSHIP"

    # Right to Buy
    if product.get("rightToBuy") in [1, 2]:
        row["Customer Type"] = "ALL"
        row["Purchase Scheme"] = "RIGHT_TO_BUY"

    # -----------------------
    # Coventry
    # -----------------------

    if lender.lower() == "coventry":
        # 1 - Set Min Loan to £1 for all rows
        row["Min Loan"] = "£1"
        row["Valuation Fee"] = "£0.00"

# -----------------------
# Generation Home
# -----------------------
    if lender.lower() == "generation home":
        ref_val = (row.get("Lender's Reference") or "").strip()
        ref_val_lower = ref_val.lower()

     # 1) Starts with "GB" — remove
        if ref_val.startswith("HB"):
            continue

    # 2) Contains "Retention" — remove
        if "retention" in ref_val_lower:
            continue

    # 3) Ends with "IO" — remove
        if ref_val.endswith("IO") or ref_val.endswith("- IO"):
            continue

    # 4) Customer Type is "REMORTGAGE" — remove
        if row.get("Customer Type", "").strip().upper() == "REMORTGAGE":
            continue

    # 5) Expand "HOMEMOVER,FTB" to include REMORTGAGE
        if row.get("Customer Type") == "HOMEMOVER,FTB":
            row["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"

# 6) Set all surviving rows to have reference "Core"
        row["Lender's Reference"] = "Core"
        row["Valuation Fee"] = "..."

    # -----------------------
    # Mansfield
    # -----------------------

    if lender.lower() == "mansfield":
        ref_val = row.get("Lender's Reference", "")
        ref_val_lower = ref_val.lower()
        if "product transfer" in ref_val_lower:
            continue
        if "further advance" in ref_val_lower:
            continue
        if "shared ownership" in ref_val_lower:
            continue
        if ref_val_lower.startswith("fixed"):
            row["Lender's Reference"] = "Standard Residential Lending"
        elif "versatility" in ref_val_lower and "plus" not in ref_val_lower:
            row["Lender's Reference"] = "Versatility"
        elif "versatility" in ref_val_lower and "plus" in ref_val_lower:
            row["Lender's Reference"] = "Versatility Plus"
        elif "credit repair" in ref_val_lower:
            row["Lender's Reference"] = "Credit Repair"
        row["Customer Type"] = "HOMEMOVER,FTB"
        row["Purchase Scheme"] = "NONE"
        row["Valuation Fee"] = "..."
    
    # -----------------------
    # Atom Bank
    # -----------------------

    if lender.lower() == "atom bank":
        ref_val_lower = row.get("Lender's Reference", "").lower()
        if "retention" in ref_val_lower:
            continue
        if "fadv" in ref_val_lower:
            continue
        product_code = row.get("Product Code", "")
        if not product_code.startswith("NP"):
            continue
        if row.get("Customer Type") in ["HOMEMOVER,FTB", "REMORTGAGE"]:
            row["Lender's Reference"] = "Near Prime"
        row["Valuation Fee"] = "£0.00"
        if row.get("Customer Type") == "HOMEMOVER,FTB":
            duplicate_row = row.copy()
            duplicate_row["Customer Type"] = "ALL"
            duplicate_row["Purchase Scheme"] = "RIGHT_TO_BUY"
            duplicate_row["Lender's Reference"] = "Near Prime RTB"
            product_data.append(duplicate_row)
    
    # -----------------------
    # Pepper
    # -----------------------
    if lender.lower() == "pepper":
        fv_flag = product.get("freeVal", None)
        if fv_flag is True:
            row["Valuation Fee"] = "£0.00"
        elif fv_flag is False:
            row["Valuation Fee"] = "..."
        row["Upfront Fee"] = "£0.00"
        orig_ref = row.get("Lender's Reference", "")
        ref_lower = orig_ref.lower()
        if "ret" in ref_lower:
            continue

        if " dmp " in ref_lower:
            m = re.match(r"pepper\s+(\d+)\s+dmp", ref_lower)
            if m:
                row["Lender's Reference"] = f"Pepper {m.group(1)} DMP"
            product_data.append(row)
            continue
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            row["Max LTV"] = "95"
        elif row["Purchase Scheme"] == "RIGHT_TO_BUY":
            row["Max LTV"] = "100"
        ref_val = row.get("Lender's Reference", "")
        if re.search(r"\bFH\b", ref_val, re.IGNORECASE):
            continue
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            if ref_val.lower().startswith("pepper 48"):
                row["Lender's Reference"] = "Pepper 48 Shared Ownership"
            elif ref_val.lower().startswith("pepper 36"):
                row["Lender's Reference"] = "Pepper 36 Shared Ownership"
            elif ref_val.lower().startswith("pepper 24"):
                row["Lender's Reference"] = "Pepper 24 Shared Ownership"
        elif row["Purchase Scheme"] == "RIGHT_TO_BUY":
            if ref_val.lower().startswith("pepper 48"):
                row["Lender's Reference"] = "Pepper 48 RTB"
            elif ref_val.lower().startswith("pepper 36"):
                row["Lender's Reference"] = "Pepper 36 RTB"
            elif ref_val.lower().startswith("pepper 24"):
                row["Lender's Reference"] = "Pepper 24 RTB"
        else:
            ref_val_lower = ref_val.lower()
            if ref_val_lower.startswith("pepper 12 bko"):
                row["Lender's Reference"] = "Pepper 12 Bankruptcy/IVA"
            elif ref_val_lower.startswith("pepper 24 bko"):
                row["Lender's Reference"] = "Pepper 24 Bankruptcy/IVA"
            else:
                for num in ["48", "36", "24", "18", "12", "6"]:
                    if ref_val_lower.startswith(f"pepper {num} light"):
                        row["Lender's Reference"] = f"Pepper {num} Light"
                        break
                    elif ref_val_lower.startswith(f"pepper {num}"):
                        row["Lender's Reference"] = f"Pepper {num}"
                        break
        if row.get("Customer Type") == "HOMEMOVER,FTB":
            row["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"
        if row.get("Customer Type") == "REMORTGAGE":
            continue
        if row.get("Purchase Scheme") in ["RIGHT_TO_BUY", "SHARED_OWNERSHIP"]:
            existing_codes = {
                r["Product Code"]
                for r in product_data
                if r.get("Product Code") == row.get("Product Code")
                and r.get("Purchase Scheme") in ["RIGHT_TO_BUY", "SHARED_OWNERSHIP"]
            }
            if row.get("Product Code") in existing_codes:
                continue

    # -----------------------
    # Melton
    # -----------------------

    if lender.lower() == "melton building society credit repair":
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            continue
        if "product transfer" in (row.get("Lender's Reference", "").lower()):
            continue
        ref_val = row.get("Lender's Reference", "")
        ref_val_lower = ref_val.lower().strip()
        if "near prime" in ref_val_lower and "enhance" in ref_val_lower:
            row["Lender's Reference"] = "Near Prime Enhance"
        elif "near prime" in ref_val_lower:
            row["Lender's Reference"] = "Near Prime"
        if "credit assist" in ref_val_lower:
            row["Lender's Reference"] = "Credit Assist"
        if "credit recovery" in ref_val_lower:
            row["Lender's Reference"] = "Credit Recovery"
        row["Valuation Fee"] = "..."

    # -----------------------
    # Skipton
    # -----------------------

    skipton_product_codes = set()
    if lender.lower() == "skipton":
        row["Valuation Fee"] = "£0.00"
        if row.get("Product Code", "").startswith("PF"):
            continue
        try:
            max_ltv = float(str(row.get("Max LTV", "0")).replace("%", "").strip())
        except:
            max_ltv = 0
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP" and max_ltv > 90:
            continue
        if "help to buy" in row.get("Lender's Reference", "").lower():
            continue
        if "new build only" in row.get("Lender's Reference", "").lower():
            continue
        if "track record only" in row.get("Lender's Reference", "").lower():
            continue
        if product.get("existingCustomer") == 1 and product.get("productTransfer") == 1 and product.get("furtherAdvance") is None and product.get("cashback", 0) == 0:
            continue
        if "shared ownership" in row.get("Lender's Reference", "").lower():
            continue
        if row.get("Product Code") in skipton_product_codes:
            continue
        skipton_product_codes.add(row.get("Product Code"))
        if row.get("Cashback") is None:
            row["Cashback"] = 0.0
        row["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"
        row["Purchase Scheme"] = "NONE"
        row["Lender's Reference"] = "Core"
        product_data.append(row)

        duplicate_row = row.copy()
        duplicate_row["Customer Type"] = "ALL"
        duplicate_row["Purchase Scheme"] = "RIGHT_TO_BUY"
        duplicate_row["Lender's Reference"] = "Core RTB"
        product_data.append(duplicate_row)
        continue

    # -----------------------
    # Tandem
    # -----------------------

    if lender.lower() == "tandem":
        row["Valuation Fee"] = "..."
        product_code = (row.get("Product Code") or "").strip()
        match = re.match(r"(T[0-3])", product_code, re.IGNORECASE)
        if match:
            row["Lender's Reference"] = match.group(1).upper()
        try:
            rate_value = float(row["Rate"])
            row["Revert Rate"] = rate_value + 0.50
        except:
            row["Revert Rate"] = row["Rate"]

    # -----------------------
    # Vida
    # -----------------------

    if lender.lower() == "vida":
        orig_ref = row.get("Lender's Reference", "")
        ref_lower = orig_ref.lower()
        if "3mc" in ref_lower:
            continue
        if row["Purchase Scheme"] == "RIGHT_TO_BUY" and "packager" in ref_lower:
            continue
        if row["Purchase Scheme"] == "RIGHT_TO_BUY":
            row["Max LTV"] = "100"
        cust_type = row.get("Customer Type", "")
        if cust_type in ["HOMEMOVER,FTB", "REMORTGAGE"] and (
            ref_lower.startswith("vida packager -2") or
            ref_lower.startswith("vida packager -5")
        ):
            for new_ref in ["Vida 6 Refer", "Vida 24 Refer", "Vida 36 Refer"]:
                nr = row.copy()
                nr["Lender's Reference"] = new_ref
                if "fee" in ref_lower and "saver" in ref_lower:
                    nr["Valuation Fee"] = "£0.00"
                    nr["Upfront Fee"]   = "£0.00"
                else:
                    nr["Valuation Fee"] = "..."
                    nr["Upfront Fee"]   = "£195.00"
                product_data.append(nr)
            continue
        if row["Purchase Scheme"] == "NONE":
            if ref_lower.startswith("vida 36"):
                row["Lender's Reference"] = "Vida 36"
            elif ref_lower.startswith("vida 6"):
                row["Lender's Reference"] = "Vida 6"
            elif ref_lower.startswith("vida 24"):
                row["Lender's Reference"] = "Vida 24"
        elif row["Purchase Scheme"] == "RIGHT_TO_BUY":
            if ref_lower.startswith("vida 36"):
                row["Lender's Reference"] = "Vida 36 RTB"
            elif ref_lower.startswith("vida 6"):
                row["Lender's Reference"] = "Vida 6 RTB"
            elif ref_lower.startswith("vida 24"):
                row["Lender's Reference"] = "Vida 24 RTB"
        if "fee" in ref_lower and "saver" in ref_lower:
            row["Valuation Fee"] = "£0.00"
            row["Upfront Fee"]   = "£0.00"
        else:
            row["Valuation Fee"] = "..."
            row["Upfront Fee"]   = "£195.00"

    # -----------------------
    # Aldermore
    # -----------------------
    if lender.lower() == "aldermore":
        ref_val = row.get("Lender's Reference", "")
        if "Product Switch" in ref_val:
            continue
        ref_mod = re.sub(r"Standard\s+Level\s+1\s*\d+\.?\d*%?", "Level 1", ref_val)
        ref_mod = re.sub(r"Standard\s+Level\s+2\s*\d+\.?\d*%?", "Level 2", ref_mod)
        ref_mod = re.sub(r"Standard\s+Level\s+3\s*\d+\.?\d*%?", "Level 3", ref_mod)
        ref_mod = re.sub(r"High\s+LTV\s+Level\s+1(?:\s+Mortgage\s+Range)?\s*\d+\.?\d*%?", "Level 1", ref_mod)
        ref_mod = re.sub(r"High\s+LTV\s+Level\s+2(?:\s+Mortgage\s+Range)?\s*\d+\.?\d*%?", "Level 2", ref_mod)
        row["Lender's Reference"] = ref_mod
        row["Valuation Fee"] = "£0.00"

    # -----------------------
    # Kensington
    # -----------------------
    if lender.lower() == "kensington":
        orig_ref = row.get("Lender's Reference", "")
        ref_lower = orig_ref.lower()
        if "select fft" in ref_lower:
            continue
        if "FV" in orig_ref:
            row["Valuation Fee"] = "£0.00"
        else:
            row["Valuation Fee"] = "..."
        if ref_lower.startswith("select, 65"):
            row["Lender's Reference"] = "Select"
        if (row.get("Rate Type") or "").lower().strip() == "variable":
            continue
        if ref_lower.startswith("heroes") or ref_lower.startswith("htb") or ref_lower.startswith("own new") or ref_lower.startswith("professional"):
            continue
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            match_so = re.search(r"(?i)shared\s*own,\s*(\d+)", orig_ref)
            if match_so:
                row["Max LTV"] = match_so.group(1)
            row["Lender's Reference"] = "Select Shared Ownership"
        elif row["Purchase Scheme"] == "RIGHT_TO_BUY":
            row["Lender's Reference"] = "Core RTB"
            row["Max LTV"] = "100"
        elif row["Purchase Scheme"] == "NONE":
            if "select, 75" in ref_lower or "select, 80" in ref_lower or "select, 85" in ref_lower:
                row["Lender's Reference"] = "Select"
            elif "select, 90" in ref_lower or "select, 95" in ref_lower:
                row["Lender's Reference"] = "Select above 85%"
            elif ref_lower.startswith("core"):
                row["Lender's Reference"] = "Core"
            elif ref_lower.startswith("resi 12"):
                row["Lender's Reference"] = "RESI 12"
            elif ref_lower.startswith("resi 6"):
                row["Lender's Reference"] = "RESI 6"
        if row.get("Lender's Reference", "").lower().startswith("resi 6"):
            row["Customer Type"] = "HOMEMOVER"

    # -----------------------
    # West One
    # -----------------------
    if lender.lower() == "west one":
        ref_val = row.get("Lender's Reference", "")
        ref_lower = ref_val.lower()
        if "second charge" in ref_lower:
            continue
        if (row.get("Rate Type") or "").lower().strip() == "variable":
            continue
        if row["Purchase Scheme"] == "NONE":
            if "near prime" in ref_lower:
                row["Lender's Reference"] = "Near Prime"
                row["Customer Type"] = "HOMEMOVER"
            elif "prime plus" in ref_lower:
                row["Lender's Reference"] = "Prime Plus"
            elif "prime core" in ref_lower or "resi1 prime core" in ref_lower:
                row["Lender's Reference"] = "Prime"
            elif "prime lti" in ref_lower or "resi1 prime lti" in ref_lower:
                row["Lender's Reference"] = "Prime"
            elif "prime" in ref_lower:
                row["Lender's Reference"] = "Prime"
            elif "platinum" in ref_lower:
                row["Lender's Reference"] = "Platinum"
            elif "premier" in ref_lower:
                row["Lender's Reference"] = "Premier"
        elif row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            row["Lender's Reference"] = "Shared Ownership"
            row["Max LTV"] = "100"
        elif row["Purchase Scheme"] == "RIGHT_TO_BUY":
            row["Lender's Reference"] = "Right to Buy"
            row["Max LTV"] = "100"
        row["Valuation Fee"] = "..."
        try:
            max_ltv_val = float(str(row.get("Max LTV", "")).replace("%", "").strip())
        except:
            max_ltv_val = 0.0
        if max_ltv_val == 95 and row["Customer Type"] == "REMORTGAGE":
            continue
        if max_ltv_val == 95 and row["Customer Type"] == "HOMEMOVER,FTB":
            row["Customer Type"] = "FTB"
        if row.get("Customer Type") == "HOMEMOVER,FTB":
            row["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"
        code_check = row.get("Product Code", "").strip()
        if code_check in used_westone_product_codes:
            continue
        used_westone_product_codes.add(code_check)

    # -----------------------
    # Bluestone
    # -----------------------
    if lender.lower() == "bluestone":
        row["Valuation Fee"] = 0
        if row.get("Lender's Reference", "").lower().startswith("3mc"):
            continue
        product_code = (row.get("Product Code") or "").lower().strip()
        if product_code in ["pt", "depositunlock"]:
            continue
        p_scheme = str(row.get("Purchase Scheme", "NONE")).upper().strip()
        code_map = {
            "clear": "CLEAR",
            "a": "A", "aa": "AA", "aaa": "AAA", "bbb": "BBB"
        }
        if product_code in code_map:
            base_ref = code_map[product_code]
            if p_scheme == "RIGHT_TO_BUY":
                row["Lender's Reference"] = f"{base_ref} - RTB"
            else:
                row["Lender's Reference"] = base_ref
        row["Valuation Fee"] = "£0.00"
        ref_val = row.get("Lender's Reference", "")
        if ref_val in ["A", "AA", "AAA", "BBB"] and p_scheme == "NONE":
            try:
                old_rate = float(row["Rate"]) if row["Rate"] is not None else None
            except:
                old_rate = None
            if old_rate is not None:
                row2 = row.copy()
                row2["Lender's Reference"] = f"{ref_val} Insolvency"
                row2["Rate"] = old_rate + 1.0
                rate_str_2      = f"{row2['Rate']:.2f}%"
                revert_str_2    = str(row2.get("Revert Rate", "")).strip()
                max_ltv_str_2   = str(row2.get("Max LTV", "")).strip()
                init_period_str_2 = str(row2.get("Initial Period", "")).strip()
                cashback_str_2  = str(row2.get("Cashback", "")).strip()
                base_code_2     = str(row2.get("Product Code", "")).strip()
                components_2 = [base_code_2]
                if rate_str_2:
                    components_2.append(rate_str_2)
                if revert_str_2:
                    components_2.append(f"Revert {revert_str_2}")
                if max_ltv_str_2:
                    components_2.append(max_ltv_str_2)
                if init_period_str_2:
                    components_2.append(init_period_str_2)
                if cashback_str_2:
                    components_2.append(f"Cashback {cashback_str_2}")
                row2["Product Code"] = " ".join(components_2)
                if row2.get("Customer Type") == "HOMEMOVER,FTB":
                    row2["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"
                if row2.get("Customer Type") == "REMORTGAGE":
                    continue
                dedup_key_2 = (
                    row2.get("Product Code", "").strip(),
                    row2.get("Purchase Scheme", "").strip()
                )
                if dedup_key_2 in used_bluestone_none_keys:
                    continue
                used_bluestone_none_keys.add(dedup_key_2)
                product_data.append(row2)
        if row.get("Lender's Reference") == "CLEAR":
            try:
                max_ltv_val = float(str(row.get("Max LTV", "")).replace("%", "").strip())
            except:
                max_ltv_val = 0.0
            if max_ltv_val == 90:
                row["Max Loan"] = 400000
        rate_str      = str(row.get("Rate", "")).strip()
        revert_str    = str(row.get("Revert Rate", "")).strip()
        max_ltv_str   = str(row.get("Max LTV", "")).strip()
        init_period_str = str(row.get("Initial Period", "")).strip()
        cashback_str  = str(row.get("Cashback", "")).strip()
        base_code     = str(row.get("Product Code", "")).strip()
        components = [base_code]
        if rate_str:
            components.append(rate_str)
        if revert_str:
            components.append(f"Revert {revert_str}")
        if max_ltv_str:
            components.append(max_ltv_str)
        if init_period_str:
            components.append(init_period_str)
        if cashback_str:
            components.append(f"Cashback {cashback_str}")
        row["Product Code"] = " ".join(components)
        if row.get("Customer Type") == "HOMEMOVER,FTB":
            row["Customer Type"] = "HOMEMOVER,FTB,REMORTGAGE"
        if row.get("Customer Type") == "REMORTGAGE":
            continue
        dedup_key = (
            row.get("Product Code", "").strip(),
            row.get("Purchase Scheme", "").strip()
        )
        if row.get("Purchase Scheme") == "NONE":
            if dedup_key in used_bluestone_none_keys:
                continue
            used_bluestone_none_keys.add(dedup_key)
        elif row.get("Purchase Scheme") == "RIGHT_TO_BUY":
            if dedup_key in used_bluestone_rtb_keys:
                continue
            used_bluestone_rtb_keys.add(dedup_key)
        product_data.append(row)

# -----------------------
# Precise
# -----------------------
    if lender.lower() == "precise":
        ref_val       = row.get("Lender's Reference", "")
        ref_val_lower = ref_val.lower()

        # a) Still drop any debt/help/transfer deals
        if any(x in ref_val_lower for x in ["debt", "help", "transfer"]):
            continue

        # b) NEW: for NONE, pull out Tier 0–5 anywhere in the text
        if row["Purchase Scheme"] == "NONE":
            m = re.search(r"Tier\s*([0-5])", ref_val, re.IGNORECASE)
            if m:
                row["Lender's Reference"] = f"Tier {m.group(1)}"

        # c) RTB logic unchanged
        if row["Purchase Scheme"] == "RIGHT_TO_BUY":
            match_rtb = re.search(
                r"\(right\s+to\s+buy\s+(\d+)%\s+dpp\)",
                ref_val,
                re.IGNORECASE
            )
            if match_rtb:
                row["Max LTV"] = match_rtb.group(1)
            row["Lender's Reference"] = "Right to Buy"

        # d) Valuation fee default
        row["Valuation Fee"] = "..."

     # -----------------------
    # Kent Reliance
    # -----------------------
    if lender.lower() == "kent reliance":
        ref_val = row.get("Lender's Reference", "")
        ref_val_lower = ref_val.lower().strip()
        if "income flexibility" in ref_val_lower:
            continue
        if "product transfer" in ref_val_lower:
            continue
        if row["Purchase Scheme"] == "NONE":
            if "core" in ref_val_lower:
                row["Lender's Reference"] = "Core"
            try:
                max_ltv_val = float(str(row.get("Max LTV", "")).replace("%", "").strip())
            except:
                max_ltv_val = 0.0
            if "extra" in ref_val_lower:
                if max_ltv_val in [75.0, 80.0]:
                    row["Lender's Reference"] = "Extra Flex 80%"
                elif max_ltv_val == 85.0:
                    row["Lender's Reference"] = "Extra Flex 85%"
        elif row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            match_so = re.search(r"so\s*(\d+)%\s*stv", ref_val, re.IGNORECASE)
            if match_so:
                row["Max LTV"] = match_so.group(1)
            row["Lender's Reference"] = "Shared Ownership"
        row["Valuation Fee"] = "..."

    # -----------------------
    # Metro
    # -----------------------
    if lender.lower() == "metro":
        ref_val_lower = (row.get("Lender's Reference") or "").lower().strip()
        if "near prime" not in ref_val_lower:
            continue
        row["Lender's Reference"] = "Near Prime"
        row["Valuation Fee"] = "..."
        if row.get("Customer Type") == "REMORTGAGE":
            row["Valuation Fee"] = "£0.00"

    # -----------------------
    # The Mortgage Lender
    # -----------------------
    if lender.lower() == "the mortgage lender":
        row["Valuation Fee"] = "..."
        ref_val = (row.get("Lender's Reference") or "").lower().strip()
        if "product" in ref_val:
            continue
        if row["Purchase Scheme"] == "NONE":
            if "rl0" in ref_val:
                row["Lender's Reference"] = "RL0"
            elif "rl1" in ref_val:
                row["Lender's Reference"] = "RL1"
            elif "rl2" in ref_val:
                row["Lender's Reference"] = "RL2"
            elif "rl3" in ref_val:
                row["Lender's Reference"] = "RL3"
        if row["Purchase Scheme"] == "SHARED_OWNERSHIP":
            row["Max LTV"] = 95
            row["Lender's Reference"] = "RL1 Shared Ownership"

    # -----------------------
    # Foundation
    # -----------------------
    if lender.lower() == "foundation":
        ref_val_orig = row.get("Lender's Reference", "")
        ref_val_lower = ref_val_orig.lower()
        if any(x in ref_val_lower for x in ["jbsp", "professionals", "workers", "green", "epc"]):
            continue
        row["Purchase Scheme"] = "NONE"
        if "remortgage" in ref_val_lower:
            row["Customer Type"] = "REMORTGAGE"
        else:
            row["Customer Type"] = "HOMEMOVER,FTB"
        if "f1" in ref_val_lower:
            row["Lender's Reference"] = "F1"
        elif "f2" in ref_val_lower:
            row["Lender's Reference"] = "F2"
        elif "f3" in ref_val_lower:
            row["Lender's Reference"] = "F3"
        elif "f4" in ref_val_lower:
            row["Lender's Reference"] = "F4"
        row["Valuation Fee"] = "..."

    # -----------------------
    # United Trust Bank
    # -----------------------
    if lender.lower() == "united trust bank":
        ref_val = (row.get("Lender's Reference") or "").lower().strip()
        if ref_val.startswith("2nd charge"):
            continue
        if "product transfer" in ref_val:
            continue
        if "3mc" in ref_val:
            continue
        if "near prime" in ref_val:
            row["Lender's Reference"] = "Near Prime"
        elif "prime" in ref_val and "plus" in ref_val:
            row["Lender's Reference"] = "Prime Plus"
        elif "prime" in ref_val:
            row["Lender's Reference"] = "Prime"
        if row["Lender's Reference"] == "Near Prime":
            row["Customer Type"] = "HOMEMOVER"
        row["Valuation Fee"] = "£0.00"

    # -----------------------
    # End Lender Blocks
    # -----------------------
    product_data.append(row)

# Build initial DataFrame
df = pd.DataFrame(product_data)
if df.empty:
    print("No data found after filtering.")
    exit()

### POST-PROCESSING: Barclays ###
df_barclays = df[df["Lender"].str.lower() == "barclays"].copy()
df_barclays["Valuation Fee"] = "£0.00"
df_others = df[df["Lender"].str.lower() != "barclays"].copy()

drop_mask = (
    df_barclays["Lender's Reference"].str.lower().str.startswith("premier") |
    df_barclays["Lender's Reference"].str.lower().str.startswith("green")   |
    df_barclays["Lender's Reference"].str.lower().str.startswith("great")   |
    df_barclays["Lender's Reference"].str.lower().str.startswith("emc")
)
df_barclays = df_barclays[~drop_mask]
df_barclays = df_barclays.drop_duplicates(subset=["Product Code"], keep="first")

rows_expanded_barclays = []
combos_b = [
    ("ALL", "RIGHT_TO_BUY"),
    ("ALL", "SHARED_OWNERSHIP"),
    ("HOMEMOVER,FTB", "NONE"),
    ("REMORTGAGE", "NONE"),
]
for _, row_b in df_barclays.iterrows():
    for (ctype, scheme) in combos_b:
        new_row = row_b.copy()
        new_row["Customer Type"] = ctype
        new_row["Purchase Scheme"] = scheme
        rows_expanded_barclays.append(new_row)
df_barclays = pd.DataFrame(rows_expanded_barclays)
scheme_to_ref = {
    "NONE": "All",
    "RIGHT_TO_BUY": "All RTB",
    "SHARED_OWNERSHIP": "All Shared Ownership"
}
df_barclays["Lender's Reference"] = df_barclays["Purchase Scheme"].map(scheme_to_ref)
df = pd.concat([df_others, df_barclays], ignore_index=True)

### POST-PROCESSING: Coventry ###
df_coventry = df[df["Lender"].str.lower() == "coventry"].copy()
df_others = df[df["Lender"].str.lower() != "coventry"].copy()

bad_cov_mask = (
    df_coventry["Lender's Reference"].str.lower().str.startswith("interest-only") |
    df_coventry["Lender's Reference"].str.lower().str.startswith("offset")        |
    df_coventry["Lender's Reference"].str.lower().str.startswith("cv")
)
df_coventry = df_coventry[~bad_cov_mask]
df_coventry = df_coventry.drop_duplicates(subset=["Product Code"], keep="first")

df_coventry_for_homemover = df_coventry.copy()
hm_mask = df_coventry_for_homemover["Lender's Reference"].str.lower().str.startswith("ftb")
df_coventry_for_homemover = df_coventry_for_homemover[~hm_mask]

cov_ftb_rows = []
cov_hm_rows = []
for _, row_c in df_coventry.iterrows():
    row1 = row_c.copy()
    row1["Lender"] = "Coventry FTB"
    row1["Lender's Reference"] = "Main FTB"
    row1["Customer Type"] = "FTB"
    row1["Purchase Scheme"] = "NONE"
    cov_ftb_rows.append(row1)

    row2 = row_c.copy()
    row2["Lender"] = "Coventry FTB"
    row2["Lender's Reference"] = "Main FTB RTB"
    row2["Customer Type"] = "ALL"
    row2["Purchase Scheme"] = "RIGHT_TO_BUY"
    cov_ftb_rows.append(row2)

for _, row_h in df_coventry_for_homemover.iterrows():
    row3 = row_h.copy()
    row3["Lender"] = "Coventry Homemover"
    row3["Lender's Reference"] = "Main Homemover"
    row3["Customer Type"] = "Homemover"
    row3["Purchase Scheme"] = "NONE"
    cov_hm_rows.append(row3)

    row4 = row_h.copy()
    row4["Lender"] = "Coventry Homemover"
    row4["Lender's Reference"] = "Main Homemover RTB"
    row4["Customer Type"] = "ALL"
    row4["Purchase Scheme"] = "RIGHT_TO_BUY"
    cov_hm_rows.append(row4)

    row5 = row_h.copy()
    row5["Lender"] = "Coventry Homemover"
    row5["Lender's Reference"] = "Main Homemover"
    row5["Customer Type"] = "REMORTGAGE"
    row5["Purchase Scheme"] = "NONE"
    cov_hm_rows.append(row5)

df_cov_ftb = pd.DataFrame(cov_ftb_rows)
df_cov_homemover = pd.DataFrame(cov_hm_rows)
df_coventry_final = pd.concat([df_cov_ftb, df_cov_homemover], ignore_index=True)
df = pd.concat([df_others, df_coventry_final], ignore_index=True)

### Formatting (before Vida split) ###
def format_currency(value):
    try:
        val_s = str(value).replace("£", "").replace(",", "").strip()
        return f"£{float(val_s):,.2f}"
    except:
        return "£0.00"

def format_percentage(value):
    try:
        return f"{float(value):.2f}%" if pd.notna(value) else ""
    except:
        return ""

def map_cov_initial_period(months_str):
    if months_str == "29 Months":
        return "28 Months"
    elif months_str == "41 Months":
        return "40 Months"
    elif months_str == "65 Months":
        return "64 Months"
    return months_str

def format_initial_period(value):
    try:
        raw_int = int(value)
        result = f"{raw_int} Months"
        return map_cov_initial_period(result)
    except:
        val_str = str(value).strip()
        return map_cov_initial_period(val_str)

if "Rate" in df.columns:
    df["Rate"] = df["Rate"].apply(format_percentage)
if "Initial Period" in df.columns:
    df["Initial Period"] = df["Initial Period"].apply(format_initial_period)
if "Revert Rate" in df.columns:
    df["Revert Rate"] = df["Revert Rate"].apply(format_percentage)
if "Max LTV" in df.columns:
    df["Max LTV"] = df["Max LTV"].apply(format_percentage)
for col in ["Cashback", "Min Loan", "Max Loan", "Upfront Fee", "Arrangement Fee", "TT", "Exit Fee"]:
    if col in df.columns:
        df[col] = df[col].apply(format_currency)

dup_mask = (
    (df["Lender"].str.lower() == "bluestone") &
    (df["Purchase Scheme"] == "NONE") &
    df.duplicated(subset=["Product Code"], keep="first")
)
df = df[~dup_mask].reset_index(drop=True)

### POST-PROCESSING: UNITED TRUST BANK ###
df_utb = df[df["Lender"].str.lower() == "united trust bank"].copy()
df_others = df[df["Lender"].str.lower() != "united trust bank"].copy()

def parse_ltv(ltv_str):
    if isinstance(ltv_str, str):
        ltv_str = ltv_str.replace("%", "").strip()
    try:
        return float(ltv_str)
    except:
        return 0.0

df_utb["Parsed LTV"] = df_utb["Max LTV"].apply(parse_ltv)
valid_above = {90, 95}
valid_below = {85, 80, 75, 70, 65, 60}
df_utb_above = df_utb[df_utb["Parsed LTV"].isin(valid_above)].copy()
df_utb_below = df_utb[df_utb["Parsed LTV"].isin(valid_below)].copy()

df_utb_homemover = df_utb_below.copy()
df_utb_homemover.loc[df_utb_homemover["Customer Type"] == "HOMEMOVER,FTB", "Customer Type"] = "HOMEMOVER"

df_utb_ftb = df_utb_below.copy()
df_utb_ftb.loc[df_utb_ftb["Customer Type"] == "HOMEMOVER,FTB", "Customer Type"] = "FTB"
df_utb_ftb = df_utb_ftb[df_utb_ftb["Customer Type"].str.lower() != "remortgage"]
df_utb_ftb = df_utb_ftb[df_utb_ftb["Lender's Reference"] != "Near Prime"]

df = df_others.copy()

output_dir = config.get("today_folder")
if not output_dir:
    raise ValueError("today_folder not defined in config.json")

os.makedirs(output_dir, exist_ok=True)

if not df_utb_above.empty:
    file_above = os.path.join(output_dir, "UTB - Above 85%.csv")
    df_utb_above.drop(columns=["Parsed LTV"], errors="ignore").to_csv(file_above, index=False, encoding="utf-8-sig")
    print(f'CSV file "{file_above}" created successfully.')
if not df_utb_homemover.empty:
    file_hm = os.path.join(output_dir, "UTB - Homemover - Below 85%.csv")
    df_utb_homemover.drop(columns=["Parsed LTV"], errors="ignore").to_csv(file_hm, index=False, encoding="utf-8-sig")
    print(f'CSV file "{file_hm}" created successfully.')
if not df_utb_ftb.empty:
    file_ftb = os.path.join(output_dir, "UTB - FTB - Below 85%.csv")
    df_utb_ftb.drop(columns=["Parsed LTV"], errors="ignore").to_csv(file_ftb, index=False, encoding="utf-8-sig")
    print(f'CSV file "{file_ftb}" created successfully.')

### Separate Vida Above/Below 90% (but keep Lender column="Vida") ###
df_vida = df[df["Lender"].str.lower() == "vida"].copy()
df_others = df[df["Lender"].str.lower() != "vida"].copy()
vida_above_rows = []
vida_below_rows = []
for _, row_v in df_vida.iterrows():
    try:
        max_ltv_val = float(str(row_v.get("Max LTV", "0")).replace("%", "").strip())
    except:
        max_ltv_val = 0.0
    scheme = row_v.get("Purchase Scheme", "NONE")
    if scheme == "RIGHT_TO_BUY":
        vida_below_rows.append(row_v)
    else:
        if max_ltv_val > 90:
            vida_above_rows.append(row_v)
        else:
            vida_below_rows.append(row_v)
df_vida_above = pd.DataFrame(vida_above_rows)
df_vida_below = pd.DataFrame(vida_below_rows)
df = pd.concat([df_others, df_vida_above, df_vida_below], ignore_index=True)

### Final CSV output ###
df_vida = df[df["Lender"].str.lower() == "vida"].copy()
df_others = df[df["Lender"].str.lower() != "vida"].copy()
grouped_others = df_others.groupby("Lender")
for lender_name, group in grouped_others:
    output_file = os.path.join(output_dir, f"{lender_name}.csv")
    group.to_csv(output_file, index=False, encoding="utf-8-sig")
    print(f'CSV file "{output_file}" created successfully.')
if not df_vida_above.empty:
    output_file_above = os.path.join(output_dir, "Vida Above 90%.csv")
    df_vida_above.to_csv(output_file_above, index=False, encoding="utf-8-sig")
    print(f'CSV file "{output_file_above}" created successfully.')
if not df_vida_below.empty:
    output_file_below = os.path.join(output_dir, "Vida Below 90%.csv")
    df_vida_below.to_csv(output_file_below, index=False, encoding="utf-8-sig")
    print(f'CSV file "{output_file_below}" created successfully.')
