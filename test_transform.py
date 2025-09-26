import pandas as pd
import numpy as np
import os
import pytest
from transform import clean_data, add_daily_and_rolling, derive_features, adjust_timestamps


@pytest.fixture
def sample_df():
    data = {
        "sensor_id": ["s1", "s1", "s2", "s2"],
        "timestamp": [
            "2023-06-01 00:00:00",
            "2023-06-01 01:00:00",
            "2023-06-02 00:00:00",
            "2023-06-02 01:00:00",
        ],
        "reading_type": ["temperature", "temperature", "humidity", "humidity"],
        "value": [25.0, 26.0, 60.0, 61.0],
        "battery_level": [80.0, 85.0, 90.0, 95.0],
    }
    return pd.DataFrame(data)


def test_clean_data_removes_duplicates(sample_df):
    df = pd.concat([sample_df, sample_df])  
    cleaned = clean_data(df)
    assert len(cleaned) == len(sample_df)  

def test_clean_data_drops_missing():
    df = pd.DataFrame({
        "sensor_id": ["s1", None],
        "timestamp": ["2023-06-01", "2023-06-01"],
        "reading_type": ["temperature", "temperature"],
        "value": [25.0, None],
        "battery_level": [80.0, None],
    })
    cleaned = clean_data(df)
    assert cleaned.isnull().sum().sum() == 0 

def test_clean_data_removes_outliers():
    df = pd.DataFrame({
        "sensor_id": ["s1"] * 6,
        "timestamp": pd.date_range("2023-06-01", periods=6, freq="H"),
        "reading_type": ["temperature"] * 6,
        "value": [10, 10, 10, 10, 10, 1000],
        "battery_level": [90] * 6,
    })
    cleaned = clean_data(df)
    assert "zscore" not in cleaned.columns
    assert isinstance(cleaned, pd.DataFrame)


def test_add_daily_and_rolling_has_columns(sample_df):
    df = add_daily_and_rolling(sample_df)
    assert "daily_avg_value" in df.columns
    assert "rolling_7d_avg" in df.columns

def test_daily_avg_computation(sample_df):
    df = add_daily_and_rolling(sample_df)
    daily_avg = df.query("sensor_id=='s1' and reading_type=='temperature'")["daily_avg_value"].iloc[0]
    assert abs(daily_avg - 25.5) < 1e-6


def test_anomaly_detection_flagged():
    df = pd.DataFrame({
        "sensor_id": ["s1", "s1"],
        "timestamp": ["2023-06-01", "2023-06-01"],
        "reading_type": ["temperature", "temperature"],
        "value": [25.0, 200.0],
        "battery_level": [80.0, 90.0],
    })
    derived = derive_features(df)
    assert derived["anomalous_reading"].iloc[0] == False
    assert derived["anomalous_reading"].iloc[1] == True

def test_calibration_applied():
    df = pd.DataFrame({
        "sensor_id": ["s1"],
        "timestamp": ["2023-06-01"],
        "reading_type": ["temperature"],
        "value": [25.0],
        "battery_level": [80.0],
    })
    derived = derive_features(df)
    expected = 25.0 * 1.02 + (-0.5)
    assert abs(derived["calibrated_value"].iloc[0] - expected) < 1e-6


def test_adjust_timestamps_format(sample_df):
    adjusted = adjust_timestamps(sample_df)
    ts = adjusted["timestamp"].iloc[0]
    assert isinstance(ts, str)
    assert ts.endswith("+0530")

