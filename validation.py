import duckdb
import pandas as pd
import os

def validate_data(df: pd.DataFrame, output_file="data/report/data_quality_report.csv"):
    print("-------------------------------Data Validation Started-------------------------------")
    con = duckdb.connect()

    # register df to duckDB
    con.register("df", df)


    # validation data type
    type_check = con.execute("""
        SELECT
        SUM(CASE WHEN typeof(value) != 'DOUBLE' THEN 1 ELSE 0 END) AS non_float_values,
        SUM(CASE WHEN try_cast(timestamp AS TIMESTAMP) IS NULL THEN 1 ELSE 0 END) AS invalid_timestamps
        FROM df
    """).fetchdf()

    # check ranges
    expected_ranges = {
        "temperature": (0, 50),
        "humidity": (0, 100),
    }

    range_checks = []
    for reading_type, (low, high) in expected_ranges.items():
        q = f"""
            SELECT
            '{reading_type}' AS reading_type,
            SUM(CASE WHEN value < {low} OR value > {high} THEN 1 ELSE 0 END) AS out_of_range,
            COUNT(*) AS total
            FROM df
            WHERE reading_type = '{reading_type}'
        """
        range_checks.append(con.execute(q).fetchdf())
    range_check_df = pd.concat(range_checks, ignore_index=True)

    # hourly gap in data
    gap_check = con.execute("""
    WITH bounds AS (
    SELECT sensor_id,
    MIN(CAST(timestamp AS TIMESTAMP)) AS min_ts,
    MAX(CAST(timestamp AS TIMESTAMP)) AS max_ts
    FROM df
    GROUP BY sensor_id
    ),
    expected AS (
    SELECT b.sensor_id, gs.ts
    FROM bounds b,
    UNNEST(generate_series(b.min_ts, b.max_ts, INTERVAL 1 HOUR)) AS gs(ts)
    )
    SELECT e.sensor_id,
    COUNT(*) AS expected_hours,
    COUNT(d.timestamp) AS actual_hours,
    COUNT(*) - COUNT(d.timestamp) AS missing_hours
    FROM expected e
    LEFT JOIN (
    SELECT sensor_id, CAST(timestamp AS TIMESTAMP) AS timestamp
    FROM df
    ) d
    ON e.sensor_id = d.sensor_id
    AND e.ts = d.timestamp
    GROUP BY e.sensor_id;

    """).fetchdf()

    # stats
    profile = con.execute("""
        SELECT
        reading_type,
        COUNT(*) AS total_records,
        SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS pct_missing_values,
        SUM(CASE WHEN anomalous_reading = TRUE THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS pct_anomalous
        FROM df
        GROUP BY reading_type
    """).fetchdf()


    report = {
        "type_check": type_check,
        "range_check": range_check_df,
        "gap_check": gap_check,
        "profile": profile,
    }

    # saving report
    os.makedirs("data/report", exist_ok=True)
    with open(output_file, "w") as f:
        f.write("=== TYPE CHECK ===\n")
        type_check.to_csv(f, index=False)
        f.write("\n\n=== RANGE CHECK ===\n")
        range_check_df.to_csv(f, index=False)
        f.write("\n\n=== GAP CHECK ===\n")
        gap_check.to_csv(f, index=False)
        f.write("\n\n=== PROFILE ===\n")
        profile.to_csv(f, index=False)

    print(f"Data quality report saved to {output_file}")
    con.close()

    return report
