import pandas as pd
import os
import json
import pandas as pd
import duckdb
import uuid

RAW_DATA_DIR = "./data/raw/"
CHECKPOINT_FILE = "./data/checkpoint.json"

def get_last_checkpoint():
    if not os.path.exists(CHECKPOINT_FILE):
        return None
    try:
        with open(CHECKPOINT_FILE, "r") as f:
            data = json.load(f)
        return data.get("last_processed_date")
    except (json.JSONDecodeError, FileNotFoundError):
        return None

def update_checkpoint(date_str):
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump({"last_processed_date": date_str}, f)

def log_ingestion_summary(df, file):
    con = duckdb.connect()
    con.register("df", df)

    missing_cols = set(["sensor_id", "timestamp", "reading_type", "value", "battery_level"]) - set(df.columns)
    if missing_cols:
        print(f"Skipping {file}: Missing columns: {missing_cols}")
        con.close()
        return False

    summary = con.execute("""
        SELECT
            COUNT(*) AS total_records,
            SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS missing_values,
            MIN(timestamp) AS min_time,
            MAX(timestamp) AS max_time
        FROM df
    """).fetchdf()

    print(f"\nFile: {file}")
    print(summary.to_string(index=False))
    con.close()
    return True

def incremental_load():
    files = []
    for root, dirs, filenames in os.walk(RAW_DATA_DIR):
        for f in filenames:
            if f.endswith(".parquet"):
                rel_path = os.path.relpath(os.path.join(root, f), RAW_DATA_DIR)
                files.append(rel_path)

    files = sorted(files, key=lambda x: x.split("/")[0].replace("date=", ""))
    last_date = get_last_checkpoint()

    new_files = [f for f in files if not last_date or f.split(".")[0] > last_date]

    if last_date is None:
        print("No checkpoint found, Reading all files.")
        new_files = files
    else:
        new_files = [f for f in files if f.split(".")[0] > last_date]

    total_files = len(new_files)
    processed_files, skipped_files = 0, 0
    dfs = []

    for file in new_files:
        file_path = os.path.join(RAW_DATA_DIR, file)
        try:
            df = pd.read_parquet(file_path)
        except Exception as e:
            print(f"Failed to read {file}: {e}")
            skipped_files += 1
            continue

        valid = log_ingestion_summary(df, file)
        if not valid:
            skipped_files += 1
            continue

        dfs.append(df)
        processed_files += 1

        update_checkpoint(file.split(".")[0])

    print("\nIngestion Summary:")
    print(f"Total files found: {total_files}")
    print(f"Files processed : {processed_files}")
    print(f"Files skipped   : {skipped_files}")

    if dfs:
        return pd.concat(dfs, ignore_index=True)
    else:
        return pd.DataFrame()

def ingest_data():
    print("-------------------------------Data Ingestion Started-------------------------------")
    df = incremental_load()
    if not df.empty:
        os.makedirs("data/staging", exist_ok=True)
        df.to_parquet(f"data/staging/sensor_data_{uuid.uuid4()}.parquet", index=False, engine="pyarrow")
        print(df)

