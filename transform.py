import pandas as pd
import numpy as np
import os
import duckdb
import pandas as pd

def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    # drop duplicates
    df = df.drop_duplicates()

    print("Dropping duplicates",df.shape)

    # handle missing values
    df = df.dropna(subset=["sensor_id", "timestamp", "reading_type", "value", "battery_level"])

    # detect outliers (z-score > 3)
    df["zscore"] = (
        df.groupby("reading_type")["value"]
          .transform(lambda x: (x - x.mean()) / x.std(ddof=0))
    )
    df.loc[df["zscore"].abs() > 3, "value"] = np.nan  # replace outliers with NaN
    df = df.dropna(subset=["value"]) 

    df = df.drop(columns=["zscore"], errors="ignore")
    return df


def add_daily_and_rolling(df: pd.DataFrame) -> pd.DataFrame:
    con = duckdb.connect()
    con.register("df", df)

    print("Calculating daily and rolling averages using DuckDB")

    query = """
    WITH daily AS (
    SELECT
    sensor_id,
    reading_type,
    CAST(timestamp AS DATE) AS date,
    AVG(value) AS daily_avg_value
    FROM df
    GROUP BY sensor_id, reading_type, CAST(timestamp AS DATE)
    ),
    rolling AS (
    SELECT
    sensor_id,
    reading_type,
    date,
    daily_avg_value,
    AVG(daily_avg_value) OVER (
    PARTITION BY sensor_id, reading_type
    ORDER BY date
    RANGE BETWEEN INTERVAL 6 DAY PRECEDING AND CURRENT ROW
    ) AS rolling_7d_avg
    FROM daily
    )
    SELECT 
    d.*,
    r.daily_avg_value,
    r.rolling_7d_avg
    FROM df d
    LEFT JOIN rolling r
    ON d.sensor_id = r.sensor_id
    AND d.reading_type = r.reading_type
    AND CAST(d.timestamp AS DATE) = r.date
    ORDER BY d.sensor_id, d.reading_type, d.timestamp
    """

    result = con.execute(query).fetchdf()
    con.close()
    return result



def derive_features(df: pd.DataFrame) -> pd.DataFrame:
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["date"] = df["timestamp"].dt.date

    print("Deriving anomaly and clibration")

    # anomalies
    expected_ranges = {
        "temperature": (0, 50),
        "humidity": (0, 100)
    }

    def is_anomalous(row):
        low, high = expected_ranges.get(row["reading_type"], (-np.inf, np.inf))
        return not (low <= row["value"] <= high)

    df["anomalous_reading"] = df.apply(is_anomalous, axis=1)

    # calibration
    calibration_params = {
        "temperature": (1.02, -0.5),
        "humidity": (0.98, +1.0)
    }

    def calibrate(row):
        mult, offset = calibration_params.get(row["reading_type"], (1.0, 0.0))
        return row["value"] * mult + offset

    df["calibrated_value"] = df.apply(calibrate, axis=1)

    return df


def adjust_timestamps(df: pd.DataFrame) -> pd.DataFrame:
    print("Formatting timestamp.")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata") 
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%S%z") 
    return df


def transform_data():
    print("-------------------------------Data Transformation Started-------------------------------")
    df = pd.read_parquet("data/staging/", engine="pyarrow")
    df = clean_data(df)
    df = add_daily_and_rolling(df)
    df = derive_features(df)
    df = adjust_timestamps(df)

    df.to_parquet(
        "data/processed",
        engine="pyarrow", 
        partition_cols=["date"],
        index=False
    )
    print(df.columns)
    print('Data saved in data/processed path.')
    return df

