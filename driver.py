from ingestion import ingest_data
from transform import transform_data
from validation import validate_data
import pandas as pd

if __name__ == "__main__":
    try:
        ingest_data()
        df = transform_data()
        validate_data(df)
    except Exception as e:
        print(f"Pipeline failed: {e}")
        raise e
