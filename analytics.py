# analytics.py - Module Phan tich & Du doan Mat do Giao thong
# =============================================================
# Chuc nang chinh:
#   1. Background counter: cu moi TRAFFIC_COUNT_INTERVAL giay, chup 1 frame
#      tu camera va dem xe bang YOLO, luu ket qua vao traffic_stats.json
#   2. Thong ke: cung cap du lieu de ve bieu do (24h gan nhat, trung binh theo gio)
#   3. Du doan: du doan mat do gio tiep theo dua tren lich su
#   4. Canh bao: push WebSocket khi vuot nguong CONGESTION_THRESHOLD
# =============================================================

import os
import json
import time
import datetime
import threading

import cv2
import numpy as np
import config as API

# Bien toan cuc cho congestion alert callback (duoc gan tu db.py sau khi import)
_congestion_alert_callback = None

VEHICLE_CLASS_LABELS = {
    "car": "Ô tô",
    "motorcycle": "Xe máy",
    "motorbike": "Xe máy",
    "truck": "Xe tải",
    "bus": "Xe buýt",
    "bicycle": "Xe đạp",
    "Xe bus": "Xe buýt",
}


def vietnamese_vehicle_class(value: str) -> str:
    return VEHICLE_CLASS_LABELS.get(value, value or "Không xác định")

def set_congestion_callback(callback):
    """Duoc goi tu server.py de gan ham push_congestion_alert."""
    global _congestion_alert_callback
    _congestion_alert_callback = callback


# ==========================================
# 1. LUU TRU DU LIEU
# ==========================================

def load_stats() -> dict:
    """Doc file traffic_stats.json, tra ve dict {'records': [...]}."""
    if not os.path.exists(API.TRAFFIC_STATS_FILE):
        return {"records": []}
    try:
        with open(API.TRAFFIC_STATS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {"records": []}
    if not isinstance(data, dict):
        return {"records": []}
    records = data.get("records", [])
    if not isinstance(records, list):
        records = []
    data["records"] = records
    return data


def save_stats(data: dict):
    """Ghi dict vao traffic_stats.json. Giu toi da 2880 ban ghi (~1 thang neu dem 30s/lan)."""
    os.makedirs(os.path.dirname(API.TRAFFIC_STATS_FILE), exist_ok=True)
    # Gioi han 2880 ban ghi de file khong qua lon
    records = data.get("records", [])
    if len(records) > 2880:
        data["records"] = records[-2880:]
    with open(API.TRAFFIC_STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ==========================================
# 2. THU THAP DU LIEU TU CAMERA
# ==========================================

def get_stats_last_N_hours(n: int = 24) -> list[dict]:
    """
    Lay danh sach ban ghi trong N gio gan nhat.
    Moi phan tu: {timestamp, total, by_class}
    """
    cutoff = datetime.datetime.now() - datetime.timedelta(hours=n)
    data = load_stats()
    result = []
    for rec in data.get("records", []):
        try:
            ts = datetime.datetime.strptime(rec["timestamp"], "%Y-%m-%dT%H:%M:%S")
            if ts >= cutoff:
                result.append(rec)
        except Exception:
            continue
    return result


def get_hourly_average() -> list[dict]:
    """
    Tinh trung binh so xe theo tung gio trong ngay (0-23h).
    Tra ve list 24 phan tu: [{hour, avg_total, sample_count}, ...]
    """
    data = load_stats()
    hour_buckets: dict[int, list[int]] = {h: [] for h in range(24)}

    for rec in data.get("records", []):
        h = rec.get("hour")
        t = rec.get("total", 0)
        if h is not None and 0 <= h <= 23:
            hour_buckets[h].append(t)

    result = []
    for h in range(24):
        samples = hour_buckets[h]
        avg = round(sum(samples) / len(samples), 1) if samples else 0
        result.append({
            "hour": h,
            "avg_total": avg,
            "sample_count": len(samples)
        })
    return result


def get_current_live() -> dict:
    """Lay ban ghi moi nhat (xe dang co mat)."""
    data = load_stats()
    records = data.get("records", [])
    if not records:
        return {"total": 0, "by_class": {}, "timestamp": None, "status": "no_data"}
    
    last = records[-1]
    total = last.get("total", 0)
    
    # Gan nhan trang thai
    if total < 15:
        status = "Thông thoáng"
    elif total < API.CONGESTION_THRESHOLD:
        status = "Đông vừa"
    else:
        status = "Tắc đường"

    return {
        "total": total,
        "by_class": last.get("by_class", {}),
        "timestamp": last.get("timestamp"),
        "status": status
    }


# ==========================================
# 4. DU DOAN
# ==========================================

def predict_next_hour() -> dict:
    """
    Du doan mat do xe cho gio tiep theo dua tren lich su trung binh.
    Can it nhat 5 diem du lieu trong gio do trong qua khu.
    """
    next_hour = (datetime.datetime.now().hour + 1) % 24
    hourly_avg = get_hourly_average()
    slot = hourly_avg[next_hour]

    if slot["sample_count"] < 5:
        return {
            "next_hour": next_hour,
            "predicted_total": None,
            "status": "Chưa đủ dữ liệu",
            "confidence": "low",
            "sample_count": slot["sample_count"]
        }

    predicted_interval = slot["avg_total"]
    intervals_per_hour = 3600 // API.TRAFFIC_COUNT_INTERVAL
    predicted_hour = int(predicted_interval * intervals_per_hour)

    if predicted_interval < 15:
        status = "Thông thoáng"
        color = "green"
    elif predicted_interval < API.CONGESTION_THRESHOLD:
        status = "Đông vừa"
        color = "orange"
    else:
        status = "Tắc đường"
        color = "red"

    return {
        "next_hour": next_hour,
        "predicted_total": predicted_hour,
        "status": status,
        "color": color,
        "confidence": "high" if slot["sample_count"] >= 20 else "medium",
        "sample_count": slot["sample_count"]
    }


def get_class_distribution() -> dict[str, int]:
    """Tinh tong so xe theo tung loai trong toan bo lich su."""
    data = load_stats()
    distribution: dict[str, int] = {}
    for rec in data.get("records", []):
        for cls, count in rec.get("by_class", {}).items():
            label = vietnamese_vehicle_class(cls)
            distribution[label] = distribution.get(label, 0) + count
    return distribution
