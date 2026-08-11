# db.py - Lop du lieu: Google Sheets, Thong bao, WebSocket, Camera Inbox
# ====================================================================
import os, io, json, asyncio, datetime, threading, shutil, time, re
import config as API
import gspread
from PIL import Image
from fastapi import WebSocket, WebSocketDisconnect
from oauth2client.service_account import ServiceAccountCredentials
from pathlib import Path
from urllib.parse import quote

USER_SHEET_HEADERS = [
    "Tên đăng nhập",
    "Mật khẩu",
    "Quyền",
    "Họ và tên",
    "Biển số xe",
    "Số điện thoại",
    "Email",
    "Trạng thái",
    "Ngày tạo",
    "Ghi chú",
]

CAMERA_REGISTRY_HEADERS = [
    "Mã camera",
    "Tên camera",
    "Địa chỉ",
    "Khu vực",
    "Vĩ độ",
    "Kinh độ",
    "Hướng quan sát",
    "Làn giám sát",
    "Loại vi phạm giám sát",
    "Trạng thái xác minh vị trí",
    "Nguồn video",
]

VEHICLE_REGISTRY_HEADERS = [
    "Biển số xe",
    "Biển số chuẩn hóa",
    "Mã chủ sở hữu",
    "Loại phương tiện",
    "Nhóm phương tiện",
    "Nhãn hiệu",
    "Dòng xe",
    "Năm sản xuất",
    "Màu sơn",
    "Số khung",
    "Số máy",
    "Số đăng ký xe",
    "Ngày cấp đăng ký",
    "Nơi cấp đăng ký",
    "Nơi đăng ký",
    "Trạng thái đăng ký",
    "Ngày đăng ký",
    "Hình thức sở hữu",
    "Trạng thái biển số định danh",
    "Có yêu cầu đăng kiểm",
    "Số đăng kiểm",
    "Hạn đăng kiểm",
    "Trạng thái đăng kiểm",
    "Số bảo hiểm",
    "Đơn vị bảo hiểm",
    "Bảo hiểm từ ngày",
    "Bảo hiểm đến ngày",
    "Trạng thái bảo hiểm",
    "Tài khoản VNeID liên kết",
    "Trạng thái",
]

CITIZEN_REGISTRY_HEADERS = [
    "Mã chủ sở hữu",
    "Số CCCD",
    "Mã định danh cá nhân",
    "Họ và tên",
    "Ngày sinh",
    "Giới tính",
    "Quốc tịch",
    "Dân tộc",
    "Số điện thoại",
    "Email",
    "Thường trú",
    "Nơi ở hiện tại",
    "Ngày cấp CCCD",
    "Ngày hết hạn CCCD",
    "Nơi cấp CCCD",
    "Quê quán",
    "Nơi cư trú CCCD",
    "Trạng thái CCCD",
    "Mức định danh",
    "Tài khoản VNeID",
    "Trạng thái VNeID",
    "Giấy tờ liên kết VNeID",
    "Biển số đứng tên",
    "Kênh thông báo",
    "Trạng thái",
]

DRIVER_LICENSE_REGISTRY_HEADERS = [
    "Mã chủ sở hữu",
    "Số CCCD",
    "Họ và tên",
    "Số GPLX",
    "Hạng GPLX",
    "Phạm vi điều khiển",
    "Ngày cấp",
    "Ngày hết hạn",
    "Nơi cấp",
    "Trạng thái GPLX",
    "Điểm GPLX",
    "Số lần vi phạm",
]

VIOLATION_SHEET_HEADERS = [
    "Thời gian",
    "Biển số xe",
    "Loại vi phạm",
    "Chủ sở hữu",
    "CCCD",
    "Số điện thoại",
    "Email",
    "Địa chỉ chủ xe",
    "Loại phương tiện",
    "Nhãn hiệu",
    "Dòng xe",
    "Màu xe",
    "Mức phạt",
    "Video/Ảnh",
    "Ảnh toàn cảnh",
    "Ảnh biển số",
    "Camera",
    "Địa điểm camera",
    "Tọa độ GPS",
    "Hướng camera",
    "Trạng thái định danh",
    "Trạng thái",
    "Người duyệt",
    "Thời gian duyệt",
    "Ghi chú",
]

# --- KẾT NỐI GOOGLE SHEETS ---
def get_sheet():
    try:
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(API.CREDENTIALS_FILE, scope)
        client = gspread.authorize(creds)
        sheet = client.open(API.USERS_SHEET_NAME).sheet1
        return sheet
    except Exception as e:
        print(f">>> LỖI KẾT NỐI GOOGLE SHEETS: {e}")
        return None

# Hàm tải người dùng từ Google Sheets
def _default_users():
    return {
        "admin": {
            "password": "123456",
            "role": "admin",
            "full_name": "Quản trị viên",
            "plates": [],
        }
    }


def _load_users_cache():
    path = getattr(API, "USERS_CACHE_FILE", "users_cache.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        print(f">>> LỖI ĐỌC CACHE TÀI KHOẢN: {exc}")
        return {}


def _save_users_cache(users):
    path = getattr(API, "USERS_CACHE_FILE", "users_cache.json")
    # Windows may deny os.replace while antivirus or another reader briefly
    # holds the destination file. A direct write is reliable in the current
    # single-process server mode.
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(users, handle, ensure_ascii=False, indent=2)


def _read_json_file(path: str, fallback):
    if not os.path.exists(path):
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if data is not None else fallback
    except Exception as exc:
        print(f">>> LỖI ĐỌC JSON {path}: {exc}")
        return fallback


def _write_json_file(path: str, data) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


VEHICLE_CLASS_LABELS = {
    "motorcycle": "Xe máy",
    "motorbike": "Xe máy",
    "bike": "Xe máy",
    "car": "Ô tô",
    "truck": "Xe tải",
    "bus": "Xe buýt",
    "bicycle": "Xe đạp",
    "electric_bicycle": "Xe đạp điện",
    "electric_motorcycle": "Xe máy điện",
    "unknown": "Không xác định",
    "": "",
}

VIOLATION_LABELS = {
    "red_light": "Vượt đèn đỏ",
    "red light": "Vượt đèn đỏ",
    "Xe biến mất khỏi khung hình": "Xe biến mất khỏi khung hình",
}

STATUS_LABELS = {
    "active": "Đang hoạt động",
    "inactive": "Ngừng hoạt động",
    "pending": "Chờ duyệt",
    "approved": "Đã duyệt",
    "rejected": "Đã loại bỏ",
    "ignored": "Không vi phạm",
    "promoted": "Đã chuyển sang Chờ Duyệt",
    "not_required": "Không bắt buộc",
    "needs_verification": "Cần xác minh",
    "simulated": "Đã xác minh",
    "simulated_verified": "Đã xác minh",
    "simulated_national_registry": "Cơ sở dữ liệu quốc gia về dân cư",
    "simulated_vehicle_registry": "Cơ sở dữ liệu đăng ký xe",
    "vehicle_registry": "Cơ sở dữ liệu phương tiện",
    "unknown": "Không xác định",
    "": "",
}

DOCUMENT_LABELS = {
    "citizen_identity": "Căn cước công dân",
    "driver_license": "Giấy phép lái xe",
    "vehicle_registration": "Đăng ký phương tiện",
}

CHANNEL_LABELS = {
    "dashboard": "Bảng điều khiển",
    "email": "Email",
    "sms": "SMS",
    "vneid": "VNeID",
}


def vietnamese_vehicle_label(value: str) -> str:
    text = str(value or "").strip()
    if text in VEHICLE_CLASS_LABELS:
        return VEHICLE_CLASS_LABELS[text]
    lower = text.lower()
    if lower in VEHICLE_CLASS_LABELS:
        return VEHICLE_CLASS_LABELS[lower]
    return text


def vietnamese_violation_label(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    for key, label in VIOLATION_LABELS.items():
        if key.lower() in text.lower():
            if "(" in text and ")" in text:
                suffix = text[text.find("("):]
                return f"{label} {suffix}"
            return label
    return text


def vietnamese_status_label(value) -> str:
    if isinstance(value, bool):
        return "Có" if value else "Không"
    text = str(value or "").strip()
    return STATUS_LABELS.get(text, STATUS_LABELS.get(text.lower(), text))


def vietnamese_join_values(value) -> str:
    if isinstance(value, dict):
        return ", ".join(
            f"{CHANNEL_LABELS.get(str(key).lower(), vietnamese_status_label(key))}: {vietnamese_status_label(item)}"
            for key, item in value.items()
        )
    if isinstance(value, list):
        return ", ".join(DOCUMENT_LABELS.get(str(item), vietnamese_status_label(item)) for item in value)
    return vietnamese_status_label(value)


def _default_cameras() -> dict:
    result = {}
    names = getattr(API, "CAMERA_DISPLAY_NAMES", {})
    for camera_id, video_path in getattr(API, "CAMERA_VIDEO_MAP", {}).items():
        result[camera_id] = {
            "camera_id": camera_id,
            "name": names.get(camera_id, camera_id),
            "address": "Chưa cấu hình địa chỉ chính xác",
            "area": "Chưa cấu hình",
            "latitude": "",
            "longitude": "",
            "direction": "Chưa cấu hình hướng quan sát",
            "managed_lanes": "Chưa cấu hình làn giám sát",
            "violation_types": ["red_light"],
            "location_status": "needs_verification",
            "video_path": video_path,
        }
    if "van_quan" in result:
        result["van_quan"].update({
            "name": "Văn Quán",
            "address": "Khu vực nút giao Văn Quán trên trục đường Tố Hữu, Hà Đông, Hà Nội",
            "area": "Hà Đông, Hà Nội",
            "direction": "Đường Tố Hữu, chiều Hà Đông đi Thanh Xuân",
            "managed_lanes": "Làn qua vạch dừng trong vùng ROI đã cấu hình",
            "location_status": "active",
        })
    return result


def _default_citizens() -> dict:
    return {
        "CTZ_SIM_001": {
            "citizen_id": "CTZ_SIM_001",
            "national_id": "001203000001",
            "personal_identification_number": "001203000001",
            "full_name": "Hoe",
            "date_of_birth": "01/01/2003",
            "gender": "Nam",
            "nationality": "Việt Nam",
            "ethnicity": "Kinh",
            "phone": "0337981286",
            "email": "hoe.smarttraffic@example.com",
            "permanent_address": "Hà Đông, Hà Nội",
            "current_address": "Hà Đông, Hà Nội",
            "address": "Hà Đông, Hà Nội",
            "identity_card": {
                "card_no": "001203000001",
                "old_id_no": "",
                "issued_date": "01/01/2021",
                "expiry_date": "01/01/2043",
                "issued_by": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
                "place_of_origin": "Hà Nội",
                "place_of_residence": "Hà Đông, Hà Nội",
                "status": "active",
                "verification_status": "simulated_verified"
            },
            "vneid": {
                "account_id": "VNEID_SIM_001203000001",
                "level": "Mức 2",
                "linked_phone": "0337981286",
                "linked_email": "hoe.smarttraffic@example.com",
                "activated_at": "01/01/2024",
                "status": "active",
                "linked_documents": [
                    "citizen_identity",
                    "driver_license",
                    "vehicle_registration"
                ]
            },
            "driver_licenses": [
                {
                    "license_no": "GPLX-A1-001203000001",
                    "class": "A1",
                    "vehicle_scope": "Xe mô tô hai bánh có dung tích xi-lanh từ 50 cm3 đến dưới 175 cm3",
                    "issued_date": "01/01/2022",
                    "expiry_date": "Không thời hạn",
                    "issued_by": "Sở Giao thông vận tải Hà Nội",
                    "status": "active",
                    "points": 12,
                    "violations_count": 0,
                    "note": "Hồ sơ giấy phép lái xe"
                }
            ],
            "registered_vehicle_plates": ["75S1-3800"],
            "notification_channels": {
                "dashboard": True,
                "email": True,
                "sms": False,
                "vneid": True
            },
            "identity_level": "Mức 2",
            "status": "active",
            "data_source": "simulated_national_registry",
            "consent_status": "simulated",
            "note": "Hồ sơ công dân đã xác thực",
        }
    }


def _default_vehicles() -> dict:
    return {
        "75S13800": {
            "plate": "75S1-3800",
            "owner_citizen_id": "CTZ_SIM_001",
            "vehicle_type": "motorcycle",
            "vehicle_category": "Xe mô tô",
            "brand": "Honda",
            "model": "Wave Alpha",
            "manufacture_year": "2020",
            "color": "Đen",
            "chassis_no": "SIMCHASSIS75S13800",
            "engine_no": "SIMENGINE75S13800",
            "registration_certificate": {
                "certificate_no": "DKX-SIM-75S13800",
                "issued_date": "01/01/2021",
                "issued_by": "Phòng CSGT Công an TP Hà Nội",
                "registration_place": "Hà Nội",
                "status": "active"
            },
            "registration_date": "01/01/2021",
            "ownership_type": "Cá nhân",
            "identity_plate_status": "Biển số định danh",
            "technical_inspection": {
                "required": False,
                "inspection_no": "",
                "expiry_date": "",
                "status": "not_required"
            },
            "insurance": {
                "policy_no": "BHBB-SIM-75S13800",
                "provider": "Tổng công ty Bảo hiểm Bảo Việt",
                "valid_from": "01/01/2026",
                "valid_to": "01/01/2027",
                "status": "active"
            },
            "linked_vneid_account": "VNEID_SIM_001203000001",
            "data_source": "simulated_vehicle_registry",
            "status": "active",
        }
    }


def _merge_missing(default_value, current_value):
    if isinstance(default_value, dict):
        result = current_value if isinstance(current_value, dict) else {}
        changed = False
        for key, value in default_value.items():
            if key not in result or result[key] in (None, ""):
                result[key] = value
                changed = True
            else:
                merged, nested_changed = _merge_missing(value, result[key])
                result[key] = merged
                changed = changed or nested_changed
        return result, changed
    if isinstance(default_value, list):
        if not isinstance(current_value, list) or not current_value:
            return default_value, True
        return current_value, False
    if current_value in (None, "") and default_value not in (None, ""):
        return default_value, True
    return current_value, False


def _enrich_citizen_registry(data: dict) -> tuple[dict, bool]:
    defaults = _default_citizens()
    changed = False
    for citizen_id, default_record in defaults.items():
        current = data.get(citizen_id, {})
        merged, item_changed = _merge_missing(default_record, current)
        data[citizen_id] = merged
        changed = changed or item_changed
    return data, changed


def _enrich_vehicle_registry(data: dict) -> tuple[dict, bool]:
    defaults = _default_vehicles()
    changed = False
    for plate_key, default_record in defaults.items():
        current = data.get(plate_key, {})
        merged, item_changed = _merge_missing(default_record, current)
        data[plate_key] = merged
        changed = changed or item_changed
    return data, changed


def load_cameras() -> dict:
    path = getattr(API, "CAMERAS_FILE", "Data/cameras.json")
    data = _read_json_file(path, {})
    if not isinstance(data, dict) or not data:
        data = _default_cameras()
        _write_json_file(path, data)
    return data


def save_cameras(data: dict) -> None:
    _write_json_file(getattr(API, "CAMERAS_FILE", "Data/cameras.json"), data)


def load_citizens() -> dict:
    path = getattr(API, "CITIZENS_FILE", "Data/citizens.json")
    data = _read_json_file(path, {})
    if not isinstance(data, dict) or not data:
        data = _default_citizens()
        _write_json_file(path, data)
    else:
        data, changed = _enrich_citizen_registry(data)
        if changed:
            _write_json_file(path, data)
    return data


def save_citizens(data: dict) -> None:
    _write_json_file(getattr(API, "CITIZENS_FILE", "Data/citizens.json"), data)


def load_vehicles() -> dict:
    path = getattr(API, "VEHICLES_FILE", "Data/vehicles.json")
    data = _read_json_file(path, {})
    if not isinstance(data, dict) or not data:
        data = _default_vehicles()
        _write_json_file(path, data)
    else:
        data, changed = _enrich_vehicle_registry(data)
        if changed:
            _write_json_file(path, data)
    return data


def save_vehicles(data: dict) -> None:
    _write_json_file(getattr(API, "VEHICLES_FILE", "Data/vehicles.json"), data)


CAMERAS_DB = load_cameras()
CITIZENS_DB = load_citizens()
VEHICLES_DB = load_vehicles()


def _safe_registry_token(value: str) -> str:
    token = re.sub(r"[^A-Za-z0-9]+", "_", str(value or "").strip().upper()).strip("_")
    return token or "UNKNOWN"


def _restore_vietnam_phone(value: str) -> str:
    digits = re.sub(r"\D+", "", str(value or ""))
    if len(digits) == 9 and digits[:1] in {"3", "5", "7", "8", "9"}:
        return "0" + digits
    return str(value or "")


def _row_get(row: dict, *names: str, default: str = "") -> str:
    for name in names:
        value = row.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return default


def _ensure_header(sheet, headers: list[str]) -> None:
    values = sheet.get_all_values()
    if not values:
        sheet.update("A1", [headers])
        return
    current = values[0]
    if current[: len(headers)] != headers:
        sheet.update("A1", [headers])


def _ensure_user_sheet(sheet) -> None:
    values = sheet.get_all_values()
    if not values:
        sheet.update("A1", [USER_SHEET_HEADERS])
        return
    current = values[0]
    if current[: len(USER_SHEET_HEADERS)] == USER_SHEET_HEADERS:
        return
    migrated = [USER_SHEET_HEADERS]
    for row in values[1:]:
        old = {current[i]: row[i] for i in range(min(len(current), len(row)))}
        migrated.append([
            old.get("Tên đăng nhập") or old.get("TÃªn Ä‘Äƒng nháº­p", ""),
            old.get("Mật khẩu") or old.get("Máº­t kháº©u", ""),
            old.get("Quyền") or old.get("Quyá»n", ""),
            old.get("Họ và tên") or old.get("Há» vÃ  tÃªn", ""),
            old.get("Biển số xe") or old.get("Biá»ƒn sá»‘ xe", ""),
            old.get("Số điện thoại", ""),
            old.get("Email", ""),
            old.get("Trạng thái", "active"),
            old.get("Ngày tạo", ""),
            old.get("Ghi chú", ""),
        ])
    sheet.clear()
    sheet.update("A1", migrated, value_input_option="RAW")


def _ensure_violation_sheet(sheet) -> None:
    values = sheet.get_all_values()
    if not values:
        sheet.update("A1", [VIOLATION_SHEET_HEADERS])
        return
    current = values[0]
    if current[: len(VIOLATION_SHEET_HEADERS)] == VIOLATION_SHEET_HEADERS:
        return

    old_header = current
    migrated = [VIOLATION_SHEET_HEADERS]
    for index, row in enumerate(values[1:], start=2):
        old = {old_header[i]: row[i] for i in range(min(len(old_header), len(row)))}
        time_str = old.get("Thời gian") or old.get("Thá»i gian", "")
        plate = old.get("Biển số xe") or old.get("Biá»ƒn sá»‘ xe", "")
        violation = old.get("Loại vi phạm") or old.get("Loáº¡i vi pháº¡m", "")
        owner = old.get("Họ và tên chủ xe") or old.get("Chủ sở hữu") or old.get("Chá»§ sá»Ÿ há»¯u", "")
        fine = old.get("Mức phạt") or old.get("Má»©c pháº¡t", "")
        media = old.get("Video/Ảnh") or old.get("Video/áº¢nh", "")
        vehicle_class = old.get("Loại phương tiện") or old.get("Loáº¡i phÆ°Æ¡ng tiá»‡n", "")
        full_image = old.get("Ảnh toàn cảnh") or old.get("áº¢nh toÃ n cáº£nh", "")
        plate_image = old.get("Ảnh biển số") or old.get("áº¢nh biá»ƒn sá»‘", "")
        camera_id = old.get("Camera", "")
        status = old.get("Trạng thái") or old.get("Tráº¡ng thÃ¡i", "Đã duyệt")
        reviewer = old.get("Người duyệt") or old.get("NgÆ°á»i duyá»‡t", "")
        reviewed_time = old.get("Thời gian duyệt") or old.get("Thá»i gian duyá»‡t", "")
        note = old.get("Ghi chú") or old.get("Ghi chÃº", "Dữ liệu cũ được chuyển schema")
        registry = _registry_context_for_plate(plate)
        vehicle_class = vehicle_class or registry.get("vehicle_type", "")
        migrated.append([
            time_str,
            plate,
            vietnamese_violation_label(violation),
            registry.get("owner") or owner,
            registry.get("national_id", ""),
            registry.get("phone", ""),
            registry.get("email", ""),
            registry.get("address", ""),
            vietnamese_vehicle_label(vehicle_class),
            registry.get("brand", ""),
            registry.get("model", ""),
            registry.get("color", ""),
            fine,
            _sheet_hyperlink(media, "Xem video") or media,
            _sheet_hyperlink(full_image, "Xem ảnh toàn cảnh") or full_image,
            _sheet_hyperlink(plate_image, "Xem ảnh biển số") or plate_image,
            camera_id,
            camera_location_text(camera_id) if camera_id else "",
            camera_gps_text(camera_id) if camera_id else "",
            get_camera_profile(camera_id).get("direction", "") if camera_id else "",
            plate_identity_status(plate),
            status or "Đã duyệt",
            reviewer,
            reviewed_time,
            note,
        ])
    sheet.clear()
    sheet.update("A1", migrated, value_input_option="USER_ENTERED")


def get_user_profile(username: str, users: dict | None = None) -> dict:
    source = users if users is not None else USERS_DB
    data = source.get(username, {}) if username else {}
    return {
        "username": username or "",
        "full_name": data.get("full_name", ""),
        "phone": data.get("phone", ""),
        "email": data.get("email", ""),
        "role": data.get("role", ""),
    }


def load_users():
    cached_users = _load_users_cache()
    sheet = get_sheet()
    if not sheet:
        users = cached_users or _default_users()
        _save_users_cache(users)
        print(f">>> DANG DUNG CACHE TAI KHOAN CUC BO: {len(users)} tai khoan.")
        return users

    try:
        _ensure_user_sheet(sheet)
        data = sheet.get_all_records()
        users = {}
        for row in data:
            username = _row_get(row, "Tên đăng nhập", "TÃªn Ä‘Äƒng nháº­p")
            if not username:
                continue
            users[username] = {
                "password": _row_get(row, "Mật khẩu", "Máº­t kháº©u"),
                "role": _row_get(row, "Quyền", "Quyá»n", default="user"),
                "full_name": _row_get(row, "Họ và tên", "Há» vÃ  tÃªn"),
                "plates": [p.strip() for p in _row_get(row, "Biển số xe", "Biá»ƒn sá»‘ xe").split(",") if p.strip()],
                "phone": _row_get(row, "Số điện thoại"),
                "email": _row_get(row, "Email"),
                "status": _row_get(row, "Trạng thái", default="active"),
                "created_at": _row_get(row, "Ngày tạo"),
                "note": _row_get(row, "Ghi chú"),
            }
        if "admin" not in users:
            users.update(_default_users())
        _save_users_cache(users)
        return users
    except Exception as e:
        print(f">>> LOI DOC DU LIEU SHEETS: {e}")
        users = cached_users or _default_users()
        _save_users_cache(users)
        return users


def save_users(users):
    for info in users.values():
        fixed_phone = _restore_vietnam_phone(info.get("phone", ""))
        if fixed_phone:
            info["phone"] = fixed_phone
    _save_users_cache(users)
    sheet = get_sheet()
    if not sheet:
        return

    try:
        rows = [USER_SHEET_HEADERS]
        today = datetime.datetime.now().strftime("%d/%m/%Y")
        for username, info in users.items():
            rows.append([
                username,
                info.get("password", ""),
                info.get("role", "user"),
                info.get("full_name", ""),
                ",".join(info.get("plates", [])),
                info.get("phone", ""),
                info.get("email", ""),
                vietnamese_status_label(info.get("status", "active")),
                info.get("created_at", today),
                info.get("note", ""),
            ])
        sheet.clear()
        sheet.update("A1", rows, value_input_option="RAW")
        print(">>> DA CAP NHAT DU LIEU USERS LEN GOOGLE SHEETS")
    except Exception as e:
        print(f">>> LOI GHI DU LIEU USERS SHEETS: {e}")


def log_violation_to_sheet(
    time_str,
    plate,
    violation,
    owner="Không xác định",
    fine="Đang xác định",
    media_ref="",
    full_image_ref="",
    plate_image_ref="",
    camera_id="",
    vehicle_class="",
    camera_address="",
    camera_gps="",
    camera_direction="",
    identity_status="",
    reviewer="",
    note="",
):
    try:
        sheet = _open_or_create_sheet(API.VIOLATIONS_SHEET_NAME)
        _ensure_violation_sheet(sheet)
        reviewed_time = datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y")
        registry = _registry_context_for_plate(plate)
        vehicle_class = vehicle_class or registry.get("vehicle_type", "")
        row = [
            time_str,
            plate,
            vietnamese_violation_label(violation),
            registry.get("owner") or owner,
            registry.get("national_id", ""),
            registry.get("phone", ""),
            registry.get("email", ""),
            registry.get("address", ""),
            vietnamese_vehicle_label(vehicle_class),
            registry.get("brand", ""),
            registry.get("model", ""),
            registry.get("color", ""),
            fine,
            _sheet_hyperlink(media_ref, "Xem video"),
            _sheet_hyperlink(full_image_ref, "Xem ảnh toàn cảnh"),
            _sheet_hyperlink(plate_image_ref, "Xem ảnh biển số"),
            camera_id,
            camera_address or camera_location_text(camera_id),
            camera_gps or camera_gps_text(camera_id),
            camera_direction or get_camera_profile(camera_id).get("direction", ""),
            identity_status or plate_identity_status(plate),
            "Đã duyệt",
            reviewer,
            reviewed_time,
            note,
        ]
        sheet.append_row(row, value_input_option="USER_ENTERED")
        print(f">>> DA GHI VI PHAM {plate} LEN GOOGLE SHEETS")
        return True
    except Exception as e:
        print(f">>> LOI GHI LOG VI PHAM: {e}")
        return False


def _history_match_for_violation(time_str: str, plate: str) -> dict:
    target_plate = normalize_plate(plate)
    target_time = str(time_str or "").strip()
    for item in reversed(load_review_history()):
        if item.get("kind") != "pending_violation":
            continue
        if normalize_plate(item.get("plate", "")) != target_plate:
            continue
        if str(item.get("time", "")).strip() == target_time:
            return item
    return {}


def _clean_camera_direction(value: str, camera_id: str) -> str:
    text = str(value or "").strip()
    lower = text.lower()
    if (
        not text
        or "?" in text
        or "chưa cấu hình" in lower
        or "chua cau hinh" in lower
        or "theo cấu hình camera" in lower
        or "theo cau hinh camera" in lower
    ):
        return get_camera_profile(camera_id).get("direction", "") if camera_id else text
    return text


def sync_violation_sheet_with_registry() -> None:
    try:
        sheet = _open_or_create_sheet(API.VIOLATIONS_SHEET_NAME)
        _ensure_violation_sheet(sheet)
        values = sheet.get_all_values()
        if not values:
            return
        header = values[0]
        rows = [VIOLATION_SHEET_HEADERS]
        for row in values[1:]:
            old = {header[i]: row[i] for i in range(min(len(header), len(row)))}
            time_str = old.get("Thời gian", "")
            plate = old.get("Biển số xe", "")
            history = _history_match_for_violation(time_str, plate)
            camera_id = old.get("Camera") or history.get("camera_id", "")
            vehicle_class = old.get("Loại phương tiện") or history.get("vehicle_class", "")
            owner_info = resolve_owner_by_plate(plate, _load_users_cache() or USERS_DB)
            owner = owner_info.get("display_name") or old.get("Chủ sở hữu") or UNKNOWN_OWNER
            vehicle = owner_info.get("vehicle", {}) if isinstance(owner_info.get("vehicle"), dict) else {}
            if not vehicle_class:
                vehicle_class = vehicle.get("vehicle_type", "")
            registry = _registry_context_for_plate(plate)
            vehicle_class = vehicle_class or registry.get("vehicle_type", "")
            violation = old.get("Loại vi phạm") or history.get("violation", "")
            fine = old.get("Mức phạt") or history.get("fine") or estimate_violation_fine(violation, vehicle_class)
            media = history.get("media_path") or old.get("Video/Ảnh", "")
            full_image = history.get("full_image_ref") or old.get("Ảnh toàn cảnh", "")
            plate_image = history.get("plate_image_ref") or old.get("Ảnh biển số", "")
            rows.append([
                time_str,
                plate,
                vietnamese_violation_label(violation),
                registry.get("owner") or owner,
                registry.get("national_id", ""),
                registry.get("phone", ""),
                registry.get("email", ""),
                registry.get("address", ""),
                vietnamese_vehicle_label(vehicle_class),
                registry.get("brand", ""),
                registry.get("model", ""),
                registry.get("color", ""),
                fine,
                _sheet_hyperlink(media, "Xem video") or media,
                _sheet_hyperlink(full_image, "Xem ảnh toàn cảnh") or full_image,
                _sheet_hyperlink(plate_image, "Xem ảnh biển số") or plate_image,
                camera_id,
                camera_location_text(camera_id) if camera_id else old.get("Địa điểm camera"),
                camera_gps_text(camera_id) if camera_id else old.get("Tọa độ GPS"),
                _clean_camera_direction(old.get("Hướng camera"), camera_id),
                old.get("Trạng thái định danh") or plate_identity_status(plate),
                old.get("Trạng thái") or "Đã duyệt",
                old.get("Người duyệt") or history.get("reviewer", ""),
                old.get("Thời gian duyệt") or history.get("updated_at", ""),
                old.get("Ghi chú") or history.get("note", ""),
            ])
        sheet.clear()
        sheet.update("A1", rows, value_input_option="USER_ENTERED")
        print(f">>> [VIOLATION SHEET] synced {len(rows) - 1} rows with registry.")
    except Exception as exc:
        print(f">>> [VIOLATION SHEET] registry sync failed: {exc}")
# --- QUẢN LÝ VI PHẠM CHỜ DUYỆT (PENDING VIOLATIONS) ---
PENDING_FILE = "pending_violations.json"

def load_pending_violations():
    if not os.path.exists(PENDING_FILE):
        return []
    try:
        with open(PENDING_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []

def save_pending_violations(pv):
    with open(PENDING_FILE, 'w', encoding='utf-8') as f:
        json.dump(pv, f, ensure_ascii=False, indent=4)

PENDING_VIOLATIONS_DB = load_pending_violations()

def log_pending_violation(time_str, plate, violation, owner="Không xác định", fine="Đang xác định", media_ref=""):
    import uuid
    v_id = str(uuid.uuid4())
    record = {
        "id": v_id,
        "time": time_str,
        "plate": plate,
        "violation": violation,
        "owner": owner,
        "fine": fine,
        "media": media_ref
    }
    PENDING_VIOLATIONS_DB.append(record)
    save_pending_violations(PENDING_VIOLATIONS_DB)
    print(f">>> [PENDING] Đã thêm vi phạm chờ duyệt cho xe {plate}")



# Khởi tạo danh sách người dùng
USERS_DB = load_users()

# Khởi tạo kho kiến thức tạm thời (sẽ lưu trong RAM, chuẩn bị cho Vector DB sau này)
KNOWLEDGE_DB = []

# Hàm tải và lưu thông báo
def load_notifications():
    if not os.path.exists(API.NOTIFICATIONS_FILE):
        return {}
    with open(API.NOTIFICATIONS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_notifications(n):
    with open(API.NOTIFICATIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(n, f, ensure_ascii=False, indent=4)

NOTIFICATIONS_DB = load_notifications()

# Hàm tải và lưu lịch sử chat
def load_chat_history():
    if not os.path.exists(API.CHAT_HISTORY_FILE):
        return {}
    try:
        with open(API.CHAT_HISTORY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def save_chat_history(h):
    with open(API.CHAT_HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(h, f, ensure_ascii=False, indent=4)

CHAT_HISTORY_DB = load_chat_history()


def append_chat_message(
    username: str,
    role: str,
    text: str,
    attachment: dict | None = None,
):
    if username not in CHAT_HISTORY_DB:
        CHAT_HISTORY_DB[username] = []
    
    # Store message
    message = {
        "role": role,
        "text": text,
        "time": datetime.datetime.now().strftime("%H:%M %d/%m")
    }
    if attachment:
        message["attachment"] = attachment
    CHAT_HISTORY_DB[username].append(message)
    
    # Keep only the last 50 messages to prevent file from growing indefinitely
    if len(CHAT_HISTORY_DB[username]) > 50:
        CHAT_HISTORY_DB[username] = CHAT_HISTORY_DB[username][-50:]
        
    save_chat_history(CHAT_HISTORY_DB)

# ==========================================
# WEBSOCKET - THÔNG BÁO THỚI GIAN THỰC
# ==========================================
class ConnectionManager:
    def __init__(self):
        # Lưu: {username: websocket}
        self.active: dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, username: str):
        await websocket.accept()
        self.active[username] = websocket
        print(f">>> [WS] {username} đã kết nối")

    def disconnect(self, username: str):
        self.active.pop(username, None)
        print(f">>> [WS] {username} ngắt kết nối")

    async def send_to_user(self, username: str, data: dict):
        ws = self.active.get(username)
        if ws:
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(username)

    async def broadcast(self, data: dict):
        disconnected = []
        for uname, ws in list(self.active.items()):
            try:
                await ws.send_json(data)
            except Exception:
                disconnected.append(uname)
        for uname in disconnected:
            self.disconnect(uname)

ws_manager = ConnectionManager()

# Hàm gửi thông báo vi phạm đến user qua Dashboard
async def push_violation_notification(
    username: str,
    plate: str,
    violation: str,
    now: str,
    full_image_b64: str = "",
    plate_image_b64: str = "",
    fine: str = "",
    detected_time: str = "",
    camera_location: str = "",
    camera_direction: str = "",
):
    msg = {
        "message": f"Biển số xe {plate} đã được duyệt và xác nhận vi phạm giao thông ({violation})",
        "plate": plate,
        "violation": violation,
        "fine": fine,
        "time": now,
        "approved_time": now,
        "detected_time": detected_time,
        "camera_location": camera_location,
        "camera_direction": camera_direction,
        "full_image": full_image_b64,
        "plate_image": plate_image_b64
    }
    if username not in NOTIFICATIONS_DB:
        NOTIFICATIONS_DB[username] = []
    NOTIFICATIONS_DB[username].append(msg)
    save_notifications(NOTIFICATIONS_DB)
    # Chỉ gửi tới đúng tài khoản đã đăng ký biển số xe.
    await ws_manager.send_to_user(username, {"type": "violation", **msg})


async def push_pending_violation_alert(record: dict, full_image_b64: str = "", plate_image_b64: str = ""):
    """Show AI-detected violations in the live camera panel for all viewers."""
    payload = {
        "type": "detected_violation",
        "id": record.get("id", ""),
        "plate": record.get("plate", ""),
        "violation": record.get("violation", ""),
        "time": record.get("time", ""),
        "camera_id": record.get("camera_id", ""),
        "camera_address": record.get("camera_address", ""),
        "camera_gps": record.get("camera_gps", ""),
        "camera_direction": record.get("camera_direction", ""),
        "identity_status": record.get("identity_status", plate_identity_status(record.get("plate", ""))),
        "vehicle_class": record.get("vehicle_class", ""),
        "owner": record.get("owner", ""),
        "fine": record.get("fine", ""),
        "full_image": full_image_b64,
        "plate_image": plate_image_b64,
    }
    await ws_manager.broadcast(payload)


async def push_congestion_alert(vehicle_count: int, timestamp: str):
    """
    Broadcast cảnh báo ùn tắc đến TẤT CẢ người dùng đang online.
    Payload: {"type": "congestion", "count": 23, "timestamp": ..., "message": ...}
    """
    if vehicle_count < 5:
        status = "Thông thoáng"
    elif vehicle_count < 15:
        status = "Đông vừa"
    else:
        status = "Tắc đường"

    payload = {
        "type": "congestion",
        "count": vehicle_count,
        "status": status,
        "timestamp": timestamp,
        "message": f"⚠️ Mật độ giao thông CAO: phát hiện {vehicle_count} phương tiện ({status})"
    }
    # Broadcast đến tất cả kết nối đang mở
    await ws_manager.broadcast(payload)


# Tracker integration override: keeps old callers compatible while adding
# camera_id/source fields for AI-generated pending violations.
def log_pending_violation(
    time_str,
    plate,
    violation,
    owner="Không xác định",
    fine="Đang xác định",
    media_ref="",
    full_image_ref="",
    plate_image_ref="",
    camera_id="",
    vehicle_class="",
    owner_username="",
):
    import uuid

    record = {
        "id": str(uuid.uuid4()),
        "time": time_str,
        "plate": plate,
        "violation": violation,
        "owner": owner,
        "owner_username": owner_username,
        "fine": fine,
        "media": media_ref,
        "full_image_ref": full_image_ref,
        "plate_image_ref": plate_image_ref,
        "source": "auto",
        "camera_id": camera_id,
        "vehicle_class": vehicle_class,
    }
    enrich_record_with_camera(record)
    PENDING_VIOLATIONS_DB.append(record)
    save_pending_violations(PENDING_VIOLATIONS_DB)
    request_pending_reviews_sync()
    print(f">>> [PENDING] queued violation for {plate} | cam={camera_id}")
    return record


REVIEW_SHEET_HEADERS = [
    "Thời gian phát hiện",
    "Biển số xe",
    "Loại vi phạm nghi ngờ",
    "Camera",
    "Địa điểm camera",
    "Tọa độ GPS",
    "Hướng camera",
    "Loại phương tiện",
    "Nhãn hiệu",
    "Dòng xe",
    "Màu xe",
    "Chủ sở hữu",
    "CCCD",
    "Số điện thoại",
    "Email",
    "Địa chỉ chủ xe",
    "Trạng thái định danh",
    "Mức phạt",
    "Video/Ảnh",
    "Ảnh toàn cảnh",
    "Ảnh biển số",
    "Trạng thái",
    "Người kiểm duyệt",
    "Thời gian kiểm duyệt",
]

MONITORING_SHEET_HEADERS = [
    "Thời gian ghi nhận",
    "Camera",
    "Địa điểm camera",
    "Tọa độ GPS",
    "Hướng camera",
    "Mã xe",
    "Biển số xe",
    "Chủ sở hữu",
    "CCCD",
    "Số điện thoại",
    "Email",
    "Địa chỉ chủ xe",
    "Loại phương tiện",
    "Nhãn hiệu",
    "Dòng xe",
    "Màu xe",
    "Mức phạt dự kiến",
    "Loại dữ liệu",
    "Video",
    "Link trực tiếp",
    "Trạng thái",
    "Hướng xử lý",
    "Ghi chú",
    "Đường dẫn nội bộ",
]

UNKNOWN_OWNER = "Không xác định"
UNKNOWN_FINE = "Đang xác định"
REVIEW_SHEET_UNAVAILABLE = False
MONITORING_DECISIONS_FILE = "monitoring_decisions.json"
REVIEW_HISTORY_FILE = "review_history.json"
_sheet_sync_timers: dict[str, threading.Timer] = {}
_sheet_sync_lock = threading.Lock()


def load_monitoring_decisions() -> dict:
    if not os.path.exists(MONITORING_DECISIONS_FILE):
        return {}
    try:
        with open(MONITORING_DECISIONS_FILE, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return {}


def save_monitoring_decisions(data: dict) -> None:
    with open(MONITORING_DECISIONS_FILE, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=4)


def load_review_history() -> list[dict]:
    if not os.path.exists(REVIEW_HISTORY_FILE):
        return []
    try:
        with open(REVIEW_HISTORY_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_review_history(data: list[dict]) -> None:
    with open(REVIEW_HISTORY_FILE, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=4)


def append_review_history(entry: dict) -> None:
    history = load_review_history()
    identity = str(entry.get("id") or entry.get("media_path") or entry.get("path") or "")
    action = str(entry.get("status") or entry.get("action") or "")
    kind = str(entry.get("kind") or "")
    for old in history:
        old_identity = str(old.get("id") or old.get("media_path") or old.get("path") or "")
        old_action = str(old.get("status") or old.get("action") or "")
        old_kind = str(old.get("kind") or "")
        if old_identity == identity and old_action == action and old_kind == kind:
            return
    entry.setdefault("updated_at", datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y"))
    history.append(entry)
    save_review_history(history)


def _monitoring_processed_paths() -> set[str]:
    processed = set()
    for item in load_review_history():
        if item.get("kind") != "monitoring":
            continue
        if item.get("status") in {"ignored", "promoted"}:
            path = _local_media_path(item.get("media_path") or item.get("path", ""))
            if path:
                processed.add(path)
    return processed


def cleanup_monitoring_decisions() -> None:
    decisions = load_monitoring_decisions()
    if not decisions:
        return
    changed = False
    for path, decision in list(decisions.items()):
        status = str(decision.get("status") or "")
        if status in {"ignored", "promoted"}:
            append_review_history({
                "kind": "monitoring",
                "media_path": _local_media_path(path),
                "status": status,
                "note": decision.get("note", ""),
                "updated_at": decision.get("updated_at") or datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y"),
            })
            decisions.pop(path, None)
            changed = True
    if changed:
        save_monitoring_decisions(decisions)


def _schedule_sheet_task(name: str, callback, delay_seconds: float = 2.0) -> None:
    def run_task():
        with _sheet_sync_lock:
            _sheet_sync_timers.pop(name, None)
        try:
            callback()
        except Exception as exc:
            print(f">>> [SHEET BG] {name} failed: {exc}")

    with _sheet_sync_lock:
        current = _sheet_sync_timers.get(name)
        if current:
            current.cancel()
        timer = threading.Timer(delay_seconds, run_task)
        timer.daemon = True
        _sheet_sync_timers[name] = timer
        timer.start()


def request_pending_reviews_sync(delay_seconds: float = 2.0) -> None:
    _schedule_sheet_task("pending_reviews", sync_pending_reviews_to_sheet, delay_seconds)


def request_monitoring_reviews_sync(delay_seconds: float = 2.0) -> None:
    _schedule_sheet_task("monitoring_reviews", sync_monitoring_reviews_to_sheet, delay_seconds)


def request_registry_sync(delay_seconds: float = 2.0) -> None:
    _schedule_sheet_task("registry", sync_registry_to_sheets, delay_seconds)


def _join_values(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(item) for item in value if str(item).strip())
    if isinstance(value, dict):
        return "; ".join(f"{key}: {val}" for key, val in value.items())
    return str(value)


def _registry_camera_rows() -> list[list[str]]:
    rows = []
    for camera_id in sorted(CAMERAS_DB):
        camera = CAMERAS_DB.get(camera_id, {})
        rows.append([
            camera.get("camera_id", camera_id),
            camera.get("name", ""),
            camera.get("address", ""),
            camera.get("area", ""),
            camera.get("latitude", ""),
            camera.get("longitude", ""),
            camera.get("direction", ""),
            camera.get("managed_lanes", ""),
            vietnamese_join_values(camera.get("violation_types", [])),
            vietnamese_status_label(camera.get("location_status", "")),
            camera.get("video_path", ""),
        ])
    return rows


def _registry_citizen_rows() -> list[list[str]]:
    rows = []
    for citizen_id in sorted(CITIZENS_DB):
        citizen = CITIZENS_DB.get(citizen_id, {})
        identity = citizen.get("identity_card", {}) if isinstance(citizen.get("identity_card"), dict) else {}
        vneid = citizen.get("vneid", {}) if isinstance(citizen.get("vneid"), dict) else {}
        rows.append([
            citizen.get("citizen_id", citizen_id),
            citizen.get("national_id", ""),
            citizen.get("personal_identification_number", ""),
            citizen.get("full_name", ""),
            citizen.get("date_of_birth", ""),
            citizen.get("gender", ""),
            citizen.get("nationality", ""),
            citizen.get("ethnicity", ""),
            citizen.get("phone", ""),
            citizen.get("email", ""),
            citizen.get("permanent_address", ""),
            citizen.get("current_address", "") or citizen.get("address", ""),
            identity.get("issued_date", ""),
            identity.get("expiry_date", ""),
            identity.get("issued_by", ""),
            identity.get("place_of_origin", ""),
            identity.get("place_of_residence", ""),
            vietnamese_status_label(identity.get("status", "")),
            citizen.get("identity_level", "") or vneid.get("level", ""),
            vneid.get("account_id", ""),
            vietnamese_status_label(vneid.get("status", "")),
            vietnamese_join_values(vneid.get("linked_documents", [])),
            _join_values(citizen.get("registered_vehicle_plates", [])),
            vietnamese_join_values(citizen.get("notification_channels", {})),
            vietnamese_status_label(citizen.get("status", "")),
        ])
    return rows


def _registry_driver_license_rows() -> list[list[str]]:
    rows = []
    for citizen_id in sorted(CITIZENS_DB):
        citizen = CITIZENS_DB.get(citizen_id, {})
        licenses = citizen.get("driver_licenses", [])
        if not isinstance(licenses, list):
            continue
        for license_item in licenses:
            if not isinstance(license_item, dict):
                continue
            rows.append([
                citizen.get("citizen_id", citizen_id),
                citizen.get("national_id", ""),
                citizen.get("full_name", ""),
                license_item.get("license_no", ""),
                license_item.get("class", ""),
                license_item.get("vehicle_scope", ""),
                license_item.get("issued_date", ""),
                license_item.get("expiry_date", ""),
                license_item.get("issued_by", ""),
                vietnamese_status_label(license_item.get("status", "")),
                license_item.get("points", ""),
                license_item.get("violations_count", ""),
            ])
    return rows


def _registry_vehicle_rows() -> list[list[str]]:
    rows = []
    for plate_key in sorted(VEHICLES_DB):
        vehicle = VEHICLES_DB.get(plate_key, {})
        registration = vehicle.get("registration_certificate", {}) if isinstance(vehicle.get("registration_certificate"), dict) else {}
        inspection = vehicle.get("technical_inspection", {}) if isinstance(vehicle.get("technical_inspection"), dict) else {}
        insurance = vehicle.get("insurance", {}) if isinstance(vehicle.get("insurance"), dict) else {}
        plate = vehicle.get("plate", plate_key)
        rows.append([
            plate,
            normalize_plate(plate),
            vehicle.get("owner_citizen_id", ""),
            vietnamese_vehicle_label(vehicle.get("vehicle_type", "")),
            vehicle.get("vehicle_category", ""),
            vehicle.get("brand", ""),
            vehicle.get("model", ""),
            vehicle.get("manufacture_year", ""),
            vehicle.get("color", ""),
            vehicle.get("chassis_no", ""),
            vehicle.get("engine_no", ""),
            registration.get("certificate_no", ""),
            registration.get("issued_date", ""),
            registration.get("issued_by", ""),
            registration.get("registration_place", ""),
            vietnamese_status_label(registration.get("status", "")),
            vehicle.get("registration_date", ""),
            vehicle.get("ownership_type", ""),
            vehicle.get("identity_plate_status", ""),
            vietnamese_status_label(inspection.get("required", "")),
            inspection.get("inspection_no", ""),
            inspection.get("expiry_date", ""),
            vietnamese_status_label(inspection.get("status", "")),
            insurance.get("policy_no", ""),
            insurance.get("provider", ""),
            insurance.get("valid_from", ""),
            insurance.get("valid_to", ""),
            vietnamese_status_label(insurance.get("status", "")),
            vehicle.get("linked_vneid_account", ""),
            vietnamese_status_label(vehicle.get("status", "")),
        ])
    return rows


def sync_registry_to_sheets() -> None:
    sheet_name = getattr(API, "REGISTRY_SHEET_NAME", "SmartTraffic_Dữ Liệu Mô Phỏng")
    try:
        spreadsheet = _open_or_create_spreadsheet(sheet_name)
        worksheet_specs = [
            ("Camera", CAMERA_REGISTRY_HEADERS, _registry_camera_rows()),
            ("Công Dân", CITIZEN_REGISTRY_HEADERS, _registry_citizen_rows()),
            ("Giấy Phép Lái Xe", DRIVER_LICENSE_REGISTRY_HEADERS, _registry_driver_license_rows()),
            ("Phương Tiện", VEHICLE_REGISTRY_HEADERS, _registry_vehicle_rows()),
        ]
        for title, headers, rows in worksheet_specs:
            sheet = _get_or_create_worksheet(
                spreadsheet,
                title,
                headers,
                rows=max(1000, len(rows) + 10),
                cols=max(20, len(headers) + 2),
            )
            payload = [headers] + rows
            sheet.clear()
            sheet.update("A1", payload, value_input_option="RAW")
        print(f">>> [REGISTRY SHEET] synced {sheet_name}.")
    except Exception as exc:
        print(f">>> [REGISTRY SHEET] sync failed: {exc}")


def _google_client():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name(API.CREDENTIALS_FILE, scope)
    return gspread.authorize(creds)


def _open_or_create_sheet(spreadsheet_name: str):
    client = _google_client()
    try:
        return client.open(spreadsheet_name).sheet1
    except gspread.SpreadsheetNotFound:
        spreadsheet = client.create(spreadsheet_name)
        return spreadsheet.sheet1


def _open_or_create_spreadsheet(spreadsheet_name: str):
    client = _google_client()
    try:
        return client.open(spreadsheet_name)
    except gspread.SpreadsheetNotFound:
        return client.create(spreadsheet_name)


def _get_or_create_worksheet(spreadsheet, title: str, headers: list[str], rows: int = 1000, cols: int = 20):
    cols = max(cols, len(headers))
    try:
        sheet = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        worksheets = spreadsheet.worksheets()
        if title == "Chờ Duyệt" and worksheets:
            sheet = worksheets[0]
            if sheet.title != title:
                sheet.update_title(title)
        else:
            sheet = spreadsheet.add_worksheet(title=title, rows=str(rows), cols=str(cols))

    values = sheet.get_all_values()
    if not values:
        sheet.update("A1", [headers])
    return sheet


def _ensure_review_sheet():
    global REVIEW_SHEET_UNAVAILABLE
    if REVIEW_SHEET_UNAVAILABLE:
        return None
    sheet_name = getattr(API, "PENDING_VIOLATIONS_SHEET_NAME", "SmartTraffic_Kiểm Duyệt Vi Phạm")
    try:
        spreadsheet = _open_or_create_spreadsheet(sheet_name)
        sheet = _get_or_create_worksheet(spreadsheet, "Chờ Duyệt", REVIEW_SHEET_HEADERS)
        values = sheet.get_all_values()
        if not values:
            sheet.update("A1", [REVIEW_SHEET_HEADERS])
            return sheet
        if values[0] == REVIEW_SHEET_HEADERS:
            return sheet

        old_header = values[0]
        migrated = [REVIEW_SHEET_HEADERS]
        for row in values[1:]:
            old = {old_header[i]: row[i] for i in range(min(len(old_header), len(row)))}
            record = {
                "time": old.get("Thời gian phát hiện", ""),
                "plate": old.get("Biển số xe", ""),
                "violation": old.get("Loại vi phạm nghi ngờ", ""),
                "camera_id": old.get("Camera", ""),
                "camera_address": old.get("Địa điểm camera", ""),
                "camera_gps": old.get("Tọa độ GPS", ""),
                "camera_direction": old.get("Hướng camera", ""),
                "vehicle_class": old.get("Loại phương tiện", ""),
                "owner": old.get("Chủ sở hữu", ""),
                "identity_status": old.get("Trạng thái định danh", plate_identity_status(old.get("Biển số xe", ""))),
                "fine": old.get("Mức phạt", ""),
                "media": old.get("Video/Ảnh", ""),
                "full_image_ref": old.get("Ảnh toàn cảnh", ""),
                "plate_image_ref": old.get("Ảnh biển số", ""),
            }
            migrated.append(_review_row(
                record,
                status=old.get("Trạng thái", ""),
                reviewer=old.get("Người kiểm duyệt", ""),
                reviewed_time=old.get("Thời gian kiểm duyệt", ""),
                note=old.get("Ghi chú", ""),
            ))
        sheet.clear()
        sheet.update("A1", migrated, value_input_option="USER_ENTERED")
        return sheet
    except Exception as exc:
        message = str(exc)
        if "quota" in message.lower() or "403" in message:
            REVIEW_SHEET_UNAVAILABLE = True
            print(
                ">>> [REVIEW SHEET] disabled for this run: Google Drive quota/permission error. "
                "Pending reviews will remain in pending_violations.json."
            )
        else:
            print(f">>> [REVIEW SHEET] unavailable: {exc}")
        return None


def _review_status_label(status: str) -> str:
    return {
        "pending": "Chờ duyệt",
        "approved": "Đã duyệt",
        "rejected": "Đã loại bỏ",
    }.get(str(status or "").lower(), status)


def _local_media_path(path_value: str) -> str:
    raw = str(path_value or "").strip().replace("\\", "/")
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return ""

    normalized = raw
    workspace = os.getcwd().replace("\\", "/").rstrip("/")
    norm_lower = normalized.lower()
    workspace_lower = workspace.lower() + "/"

    if norm_lower.startswith(workspace_lower):
        normalized = normalized[len(workspace_lower):]
    elif norm_lower.startswith("d:/datt/"):
        normalized = normalized[len("d:/datt/"):]
    return normalized.lstrip("/")


def _public_media_url(path_value: str) -> str:
    raw = str(path_value or "").strip().replace("\\", "/")
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw

    normalized = _local_media_path(raw)

    if normalized.startswith("violation_evidence/"):
        static_path = "/static/" + normalized
    elif normalized.startswith("pending_review/"):
        static_path = "/static/" + normalized
    elif normalized.startswith("Data/Camera_Inbox/"):
        static_path = "/static/" + normalized
    else:
        return raw

    base_url = getattr(API, "PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    return base_url + quote(static_path, safe="/:-_.~")


def _sheet_hyperlink(path_value: str, label: str) -> str:
    local_path = _local_media_path(path_value)
    if local_path and not os.path.exists(local_path):
        return ""
    url = _public_media_url(path_value)
    if not url:
        return ""
    if not url.startswith("http://") and not url.startswith("https://"):
        return path_value
    safe_url = url.replace('"', '""')
    safe_label = label.replace('"', '""')
    return f'=HYPERLINK("{safe_url}";"{safe_label}")'


def _sheet_column_letter(index: int) -> str:
    result = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        result = chr(65 + remainder) + result
    return result or "A"


def _registry_context_for_plate(plate: str, users: dict | None = None) -> dict:
    owner_info = resolve_owner_by_plate(plate, users)
    vehicle = owner_info.get("vehicle", {}) if isinstance(owner_info.get("vehicle"), dict) else {}
    vehicle_type = (
        vehicle.get("vehicle_type")
        or vehicle.get("vehicle_category")
        or ""
    )
    return {
        "owner": owner_info.get("display_name") or UNKNOWN_OWNER,
        "national_id": owner_info.get("national_id", ""),
        "phone": owner_info.get("phone", ""),
        "email": owner_info.get("email", ""),
        "address": owner_info.get("address", ""),
        "vehicle_type": vietnamese_vehicle_label(vehicle_type),
        "vehicle_category": vehicle.get("vehicle_category", ""),
        "brand": vehicle.get("brand", ""),
        "model": vehicle.get("model", ""),
        "color": vehicle.get("color", ""),
        "source": owner_info.get("source", ""),
    }


def _review_row(record: dict, status: str = "pending", reviewer: str = "", reviewed_time: str = "", note: str = "") -> list:
    enrich_record_with_camera(record)
    enrich_pending_review_record(record)
    registry = _registry_context_for_plate(record.get("plate", ""))
    vehicle_class = record.get("vehicle_class", "") or registry.get("vehicle_type", "")
    owner = registry.get("owner") or record.get("owner", UNKNOWN_OWNER)
    return [
        record.get("time", ""),
        record.get("plate", ""),
        vietnamese_violation_label(record.get("violation", "")),
        record.get("camera_id", ""),
        record.get("camera_address", ""),
        record.get("camera_gps", ""),
        record.get("camera_direction", ""),
        vietnamese_vehicle_label(vehicle_class),
        registry.get("brand", ""),
        registry.get("model", ""),
        registry.get("color", ""),
        owner,
        registry.get("national_id", ""),
        registry.get("phone", ""),
        registry.get("email", ""),
        registry.get("address", ""),
        record.get("identity_status", plate_identity_status(record.get("plate", ""))),
        record.get("fine", UNKNOWN_FINE),
        _sheet_hyperlink(record.get("media", ""), "Xem video"),
        _sheet_hyperlink(record.get("full_image_ref", ""), "Xem ảnh toàn cảnh"),
        _sheet_hyperlink(record.get("plate_image_ref", ""), "Xem ảnh biển số"),
        _review_status_label(status),
        reviewer,
        reviewed_time,
        note,
    ]


def _review_key(record: dict) -> str:
    return "|".join([
        str(record.get("time", "")).strip(),
        str(record.get("plate", "")).strip().upper(),
        str(record.get("violation", "")).strip(),
    ])


def append_pending_review_to_sheet(record: dict) -> bool:
    try:
        sheet = _ensure_review_sheet()
        if sheet is None:
            return False
        key = _review_key(record)
        if key == "||":
            return False
        values = sheet.get_all_values()
        row_index = None
        for idx, row in enumerate(values[1:], start=2):
            row_key = "|".join([
                row[0].strip() if len(row) > 0 else "",
                row[1].strip().upper() if len(row) > 1 else "",
                row[2].strip() if len(row) > 2 else "",
            ])
            if row_key == key:
                row_index = idx
                break
        if row_index:
            end_col = _sheet_column_letter(len(REVIEW_SHEET_HEADERS))
            sheet.update(
                f"A{row_index}:{end_col}{row_index}",
                [_review_row(record, status=record.get("status", "pending"))],
                value_input_option="USER_ENTERED",
            )
            return True
        sheet.append_row(
            _review_row(record, status=record.get("status", "pending")),
            value_input_option="USER_ENTERED",
        )
        print(f">>> [REVIEW SHEET] appended pending review {record.get('plate', '')} @ {record.get('time', '')}")
        return True
    except Exception as exc:
        print(f">>> [REVIEW SHEET] append failed once: {exc}")
        return False


def update_pending_review_sheet(record: dict, status: str, reviewer: str = "", note: str = "") -> bool:
    try:
        sheet = _ensure_review_sheet()
        if sheet is None:
            return False
        key = _review_key(record)
        if key == "||":
            return False
        reviewed_time = datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y")
        row = _review_row(record, status=status, reviewer=reviewer, reviewed_time=reviewed_time, note=note)
        values = sheet.get_all_values()
        row_index = None
        for idx, sheet_row in enumerate(values[1:], start=2):
            row_key = "|".join([
                sheet_row[0].strip() if len(sheet_row) > 0 else "",
                sheet_row[1].strip().upper() if len(sheet_row) > 1 else "",
                sheet_row[2].strip() if len(sheet_row) > 2 else "",
            ])
            if row_key == key:
                row_index = idx
                break
        if row_index:
            end_col = _sheet_column_letter(len(REVIEW_SHEET_HEADERS))
            sheet.update(f"A{row_index}:{end_col}{row_index}", [row], value_input_option="USER_ENTERED")
        else:
            sheet.append_row(row, value_input_option="USER_ENTERED")
        print(f">>> [REVIEW SHEET] {record.get('plate', '')} @ {record.get('time', '')} -> {status}")
        return True
    except Exception as exc:
        print(f">>> [REVIEW SHEET] update failed once: {exc}")
        return False


def sync_pending_reviews_to_sheet() -> None:
    try:
        sheet = _ensure_review_sheet()
        if sheet is None:
            return
        current_records = list(PENDING_VIOLATIONS_DB)
        changed = False
        users = _load_users_cache() or USERS_DB
        for record in current_records:
            changed = enrich_pending_review_record(record, users) or changed
        if changed:
            save_pending_violations(PENDING_VIOLATIONS_DB)
        rows = [REVIEW_SHEET_HEADERS]
        for record in current_records:
            rows.append(_review_row(record, status=record.get("status", "pending")))
        sheet.clear()
        sheet.update("A1", rows, value_input_option="USER_ENTERED")
        print(f">>> [REVIEW SHEET] synced {len(current_records)} pending reviews.")
    except Exception as exc:
        print(f">>> [REVIEW SHEET] sync failed: {exc}")


def _ensure_monitoring_sheet():
    global REVIEW_SHEET_UNAVAILABLE
    if REVIEW_SHEET_UNAVAILABLE:
        return None
    sheet_name = getattr(API, "PENDING_VIOLATIONS_SHEET_NAME", "SmartTraffic_Kiểm Duyệt Vi Phạm")
    try:
        spreadsheet = _open_or_create_spreadsheet(sheet_name)
        return _get_or_create_worksheet(spreadsheet, "Theo Dõi", MONITORING_SHEET_HEADERS)
    except Exception as exc:
        message = str(exc)
        if "quota" in message.lower() or "403" in message:
            REVIEW_SHEET_UNAVAILABLE = True
            print(
                ">>> [MONITOR SHEET] disabled for this run: Google Drive quota/permission error. "
                "Pending review clips will remain in pending_review."
            )
        else:
            print(f">>> [MONITOR SHEET] unavailable: {exc}")
        return None


def _pending_review_file_info(path: Path) -> dict:
    stem = path.stem
    match = re.match(
        r"^ID(?P<vehicle_id>\d+)_(?P<plate>.+)_(?P<date>\d{4}-\d{2}-\d{2})_(?P<time>\d{2}-\d{2}-\d{2})(?:_(?P<type>[A-Z_]+))?",
        stem,
    )
    vehicle_id = ""
    plate = "UNKNOWN"
    violation_type = "Vượt đèn đỏ"
    time_text = datetime.datetime.fromtimestamp(path.stat().st_mtime).strftime("%H:%M:%S %d/%m/%Y")
    if match:
        vehicle_id = match.group("vehicle_id")
        plate = match.group("plate") or "UNKNOWN"
        date_part = match.group("date")
        time_part = match.group("time").replace("-", ":")
        raw_type = match.group("type")
        if raw_type == "WRONG_WAY_VIOLATION":
            violation_type = "Đi ngược chiều"
        try:
            parsed = datetime.datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S")
            time_text = parsed.strftime("%H:%M:%S %d/%m/%Y")
        except ValueError:
            pass
    plate_image_path = path.with_name(f"{path.stem}_plate.jpg")
    return {
        "time": time_text,
        "camera_id": path.parent.name,
        "vehicle_id": vehicle_id,
        "plate": plate,
        "violation_type": violation_type,
        "path": path.as_posix(),
        "plate_image_path": plate_image_path.as_posix() if plate_image_path.exists() else "",
    }


def _monitoring_decision(value: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {
        "vi phạm",
        "vi pham",
        "chuyển chờ duyệt",
        "chuyen cho duyet",
        "đã chuyển chờ duyệt",
        "da chuyen cho duyet",
        "chuyển sang chờ duyệt",
        "chuyen sang cho duyet",
        "approve",
        "pending",
    }:
        return "promote"
    if normalized in {"không vi phạm", "khong vi pham", "loại bỏ", "loai bo", "reject", "bỏ qua", "bo qua"}:
        return "ignore"
    return ""


def _pending_record_exists(media_path: str) -> bool:
    target = _local_media_path(media_path)
    for record in PENDING_VIOLATIONS_DB:
        if _local_media_path(record.get("media", "")) == target:
            return True
    return False


def _safe_file_token(value: str) -> str:
    token = normalize_plate(value) or "UNKNOWN"
    return re.sub(r"[^A-Za-z0-9_-]+", "_", token)[:48] or "UNKNOWN"


def _infer_vehicle_class_from_plate(plate: str) -> str:
    compact = str(plate or "").upper().replace(" ", "")
    compact = compact.replace(".", "").replace("_", "")
    if re.match(r"^\d{2}[A-Z]\d", compact):
        return "Xe máy"
    if re.match(r"^\d{2}[A-Z]", compact):
        return "Ô tô"
    return ""


def _ensure_monitoring_evidence_images(info: dict) -> tuple[str, str]:
    media_path = _local_media_path(info.get("path", ""))
    if not media_path or not os.path.exists(media_path):
        return "", ""

    try:
        import cv2
    except Exception as exc:
        print(f">>> [MONITOR] cannot create evidence images: cv2 unavailable: {exc}")
        return "", ""

    out_dir = Path("Data/Camera_Inbox") / "monitoring_evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    time_token = re.sub(r"[^0-9]+", "", info.get("time", ""))[:14] or str(int(time.time()))
    base = f"MON_ID{info.get('vehicle_id', '')}_{_safe_file_token(info.get('plate', ''))}_{time_token}"
    full_path = out_dir / f"{base}_full.jpg"

    if full_path.exists():
        return full_path.as_posix(), ""

    cap = cv2.VideoCapture(media_path)
    try:
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if frame_count > 2:
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(1, frame_count // 2))
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok or frame is None:
            return "", ""

        cv2.imwrite(full_path.as_posix(), frame)
        return full_path.as_posix(), ""
    except Exception as exc:
        print(f">>> [MONITOR] evidence image export failed: {exc}")
        return "", ""
    finally:
        cap.release()


def enrich_pending_review_record(record: dict, users: dict | None = None) -> bool:
    changed = False
    media_path = _local_media_path(record.get("media", ""))

    source_users = users or (_load_users_cache() or USERS_DB)
    owner_info = resolve_owner_by_plate(record.get("plate", ""), source_users)
    notify_user = find_notification_user_for_owner(owner_info, record.get("plate", ""), source_users)
    if record.get("owner") != owner_info["display_name"] or record.get("owner_username", "") != notify_user:
        record["owner"] = owner_info["display_name"]
        record["owner_username"] = notify_user
        changed = True
    vehicle = owner_info.get("vehicle", {}) if isinstance(owner_info.get("vehicle"), dict) else {}
    registry_vehicle_class = vehicle.get("vehicle_type") or vehicle.get("vehicle_category") or ""
    if registry_vehicle_class and record.get("vehicle_class", "") != registry_vehicle_class:
        record["vehicle_class"] = registry_vehicle_class
        changed = True

    if media_path.startswith("pending_review/"):
        info = {
            "path": media_path,
            "time": record.get("time", ""),
            "plate": record.get("plate", ""),
            "camera_id": record.get("camera_id", ""),
            "vehicle_id": "",
            "plate_image_path": "",
        }
        local_file = Path(media_path)
        if local_file.exists():
            parsed = _pending_review_file_info(local_file)
            info.update({
                "path": parsed.get("path", media_path),
                "time": record.get("time") or parsed.get("time", ""),
                "plate": record.get("plate") or parsed.get("plate", ""),
                "camera_id": record.get("camera_id") or parsed.get("camera_id", ""),
                "vehicle_id": parsed.get("vehicle_id", ""),
                "plate_image_path": parsed.get("plate_image_path", ""),
            })

        if not record.get("vehicle_class"):
            record["vehicle_class"] = _infer_vehicle_class_from_plate(info.get("plate", ""))
            changed = True

        expected_fine = estimate_violation_fine(record.get("violation", "Vượt đèn đỏ"), record.get("vehicle_class", ""))
        if record.get("fine") in {"", "Pending", "Đang chờ", UNKNOWN_FINE} or str(record.get("fine", "")).startswith("Cần xác minh"):
            record["fine"] = expected_fine
            changed = True

        plate_ref = _local_media_path(record.get("plate_image_ref", ""))
        if plate_ref.startswith("Data/Camera_Inbox/monitoring_evidence/") and plate_ref.endswith("_plate.jpg"):
            record["plate_image_ref"] = ""
            changed = True
        if info.get("plate_image_path") and record.get("plate_image_ref") != info["plate_image_path"]:
            record["plate_image_ref"] = info["plate_image_path"]
            changed = True

        if not record.get("full_image_ref"):
            full_image_ref, plate_image_ref = _ensure_monitoring_evidence_images(info)
            if full_image_ref and not record.get("full_image_ref"):
                record["full_image_ref"] = full_image_ref
                changed = True
    else:
        expected_fine = estimate_violation_fine(record.get("violation", "Vượt đèn đỏ"), record.get("vehicle_class", ""))
        if record.get("fine") in {"", "Pending", "Đang chờ", UNKNOWN_FINE} and expected_fine != UNKNOWN_FINE:
            record["fine"] = expected_fine
            changed = True

    return changed


def _set_monitoring_decision(media_path: str, status: str, note: str) -> None:
    local_path = _local_media_path(media_path)
    if not local_path:
        return
    decisions = load_monitoring_decisions()
    decisions.pop(local_path, None)
    save_monitoring_decisions(decisions)
    append_review_history({
        "kind": "monitoring",
        "media_path": local_path,
        "status": status,
        "note": note,
        "updated_at": datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y"),
    })


def record_pending_review_history(record: dict, status: str, reviewer: str = "", note: str = "") -> None:
    registry = _registry_context_for_plate(record.get("plate", ""))
    append_review_history({
        "kind": "pending_violation",
        "id": record.get("id", ""),
        "time": record.get("time", ""),
        "plate": record.get("plate", ""),
        "violation": record.get("violation", ""),
        "owner": registry.get("owner") or record.get("owner", UNKNOWN_OWNER),
        "national_id": registry.get("national_id", ""),
        "phone": registry.get("phone", ""),
        "email": registry.get("email", ""),
        "address": registry.get("address", ""),
        "owner_username": record.get("owner_username", ""),
        "fine": record.get("fine", UNKNOWN_FINE),
        "media_path": _local_media_path(record.get("media", "")),
        "full_image_ref": record.get("full_image_ref", ""),
        "plate_image_ref": record.get("plate_image_ref", ""),
        "camera_id": record.get("camera_id", ""),
        "vehicle_class": record.get("vehicle_class", ""),
        "vehicle_brand": registry.get("brand", ""),
        "vehicle_model": registry.get("model", ""),
        "vehicle_color": registry.get("color", ""),
        "source": record.get("source", ""),
        "status": status,
        "reviewer": reviewer,
        "note": note,
        "updated_at": datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y"),
    })


def _promote_monitoring_clip_to_pending(info: dict) -> bool:
    media_path = info.get("path", "")
    if not media_path or _pending_record_exists(media_path):
        return False
    latest_users = _load_users_cache() or USERS_DB
    owner_info = resolve_owner_by_plate(info.get("plate", ""), latest_users)
    notify_user = find_notification_user_for_owner(owner_info, info.get("plate", ""), latest_users)
    camera_id = info.get("camera_id", "")
    camera_name = getattr(API, "CAMERA_DISPLAY_NAMES", {}).get(camera_id, camera_id)
    vehicle_class = info.get("vehicle_class") or _infer_vehicle_class_from_plate(info.get("plate", ""))
    full_image_ref, plate_image_ref = _ensure_monitoring_evidence_images(info)
    plate_image_ref = info.get("plate_image_path") or plate_image_ref
    base_violation = info.get("violation_type", "Vượt đèn đỏ")
    record = {
        "id": __import__("uuid").uuid4().hex,
        "time": info.get("time", ""),
        "plate": info.get("plate", ""),
        "violation": "",
        "owner": owner_info["display_name"],
        "owner_username": notify_user,
        "fine": estimate_violation_fine(base_violation, vehicle_class),
        "media": media_path,
        "full_image_ref": full_image_ref,
        "plate_image_ref": plate_image_ref,
        "source": "monitoring",
        "camera_id": camera_id,
        "vehicle_class": vehicle_class,
        "status": "pending",
    }
    enrich_record_with_camera(record)
    PENDING_VIOLATIONS_DB.append(record)
    save_pending_violations(PENDING_VIOLATIONS_DB)
    request_pending_reviews_sync()
    print(f">>> [MONITOR SHEET] promoted monitoring clip to pending: {info.get('plate', '')} @ {info.get('time', '')}")
    return True


def get_monitoring_review_items() -> list[dict]:
    cleanup_monitoring_decisions()
    root = Path(getattr(API, "PENDING_REVIEW_DIR", "pending_review"))
    if not root.exists():
        return []
    items = []
    users = _load_users_cache() or USERS_DB
    decisions = load_monitoring_decisions()
    processed_paths = _monitoring_processed_paths()
    for path in sorted(root.rglob("*.mp4"), key=lambda item: item.stat().st_mtime, reverse=True):
        info = _pending_review_file_info(path)
        if _local_media_path(info["path"]) in processed_paths:
            continue
        decision = decisions.get(info["path"], {})
        if decision.get("status") in {"ignored", "promoted"}:
            continue
        owner_info = resolve_owner_by_plate(info["plate"], users)
        registry = _registry_context_for_plate(info["plate"], users)
        notify_user = find_notification_user_for_owner(owner_info, info.get("plate", ""), users)
        vehicle_class = registry.get("vehicle_type") or _infer_vehicle_class_from_plate(info["plate"])
        camera_profile = get_camera_profile(info.get("camera_id", ""))
        items.append({
            **info,
            "id": quote(info["path"], safe=""),
            "owner": registry.get("owner") or owner_info["display_name"],
            "owner_national_id": registry.get("national_id", ""),
            "owner_phone": registry.get("phone", ""),
            "owner_email": registry.get("email", ""),
            "owner_address": registry.get("address", ""),
            "owner_username": notify_user,
            "fine": estimate_violation_fine("Vượt đèn đỏ", vehicle_class),
            "violation": "Xe biến mất khỏi khung hình",
            "media": info["path"],
            "media_url": _public_media_url(info["path"]),
            "vehicle_class": vehicle_class,
            "vehicle_brand": registry.get("brand", ""),
            "vehicle_model": registry.get("model", ""),
            "vehicle_color": registry.get("color", ""),
            "identity_status": plate_identity_status(info.get("plate", "")),
            "camera_name": camera_profile.get("name", info.get("camera_id", "")),
            "camera_address": camera_location_text(info.get("camera_id", "")),
            "camera_gps": camera_gps_text(info.get("camera_id", "")),
            "camera_direction": camera_profile.get("direction", ""),
        })
    return items


def promote_monitoring_review_to_pending(media_path: str) -> bool:
    target = _local_media_path(media_path)
    for item in get_monitoring_review_items():
        if _local_media_path(item.get("path", "")) == target:
            promoted = _promote_monitoring_clip_to_pending(item)
            if promoted or _pending_record_exists(media_path):
                _set_monitoring_decision(item["path"], "promoted", "Đã chuyển sang Chờ Duyệt")
                request_pending_reviews_sync()
                request_monitoring_reviews_sync()
                return True
            request_monitoring_reviews_sync()
            return False
    return False


def ignore_monitoring_review(media_path: str) -> bool:
    target = _local_media_path(media_path)
    for item in get_monitoring_review_items():
        if _local_media_path(item.get("path", "")) == target:
            _set_monitoring_decision(item["path"], "ignored", "Không vi phạm")
            request_monitoring_reviews_sync()
            return True
    return False


def sync_monitoring_reviews_to_sheet() -> None:
    try:
        cleanup_monitoring_decisions()
        sheet = _ensure_monitoring_sheet()
        if sheet is None:
            return
        root = Path(getattr(API, "PENDING_REVIEW_DIR", "pending_review"))
        files = sorted(root.rglob("*.mp4"), key=lambda item: item.stat().st_mtime)
        existing = {}
        decisions = load_monitoring_decisions()
        processed_paths = _monitoring_processed_paths()
        values = sheet.get_all_values()
        header = values[0] if values else MONITORING_SHEET_HEADERS
        header_index = {name: idx for idx, name in enumerate(header)}
        for row in values[1:]:
            path_idx = header_index.get("Đường dẫn nội bộ", 8)
            if len(row) > path_idx and row[path_idx].strip():
                status_idx = header_index.get("Trạng thái", 6)
                action_idx = header_index.get("Hướng xử lý", -1)
                note_idx = header_index.get("Ghi chú", 7)
                existing[row[path_idx].strip()] = {
                    "status": row[status_idx].strip() if 0 <= status_idx < len(row) else "",
                    "action": row[action_idx].strip() if 0 <= action_idx < len(row) else "",
                    "note": row[note_idx].strip() if 0 <= note_idx < len(row) else "",
                }

        rows = [MONITORING_SHEET_HEADERS]
        for path in files:
            info = _pending_review_file_info(path)
            if _local_media_path(info["path"]) in processed_paths:
                continue
            old = existing.get(info["path"], {})
            local_decision = decisions.get(info["path"], {})
            if local_decision.get("status") in {"ignored", "promoted"}:
                continue
            decision_text = old.get("status") or old.get("action") or ""
            decision = _monitoring_decision(decision_text)
            if decision == "promote":
                _promote_monitoring_clip_to_pending(info)
                _set_monitoring_decision(info["path"], "promoted", "Đã chuyển sang Chờ Duyệt")
                continue
            elif decision == "ignore":
                _set_monitoring_decision(info["path"], "ignored", "Không vi phạm")
                continue
            else:
                status = old.get("status") or "Cần kiểm tra"
                action = old.get("action") or "Nếu vi phạm: nhập 'Chuyển chờ duyệt'; nếu không: nhập 'Không vi phạm'"
            latest_users = _load_users_cache() or USERS_DB
            owner_info = resolve_owner_by_plate(info["plate"], latest_users)
            registry = _registry_context_for_plate(info["plate"], latest_users)
            vehicle_class = registry.get("vehicle_type") or _infer_vehicle_class_from_plate(info["plate"])
            direct_url = _public_media_url(info["path"])
            rows.append([
                info["time"],
                info["camera_id"],
                camera_location_text(info["camera_id"]),
                camera_gps_text(info["camera_id"]),
                get_camera_profile(info["camera_id"]).get("direction", ""),
                info["vehicle_id"],
                info["plate"],
                registry.get("owner") or owner_info["display_name"],
                registry.get("national_id", ""),
                registry.get("phone", ""),
                registry.get("email", ""),
                registry.get("address", ""),
                vehicle_class,
                registry.get("brand", ""),
                registry.get("model", ""),
                registry.get("color", ""),
                estimate_violation_fine("Vượt đèn đỏ", vehicle_class),
                "Xe biến mất khỏi khung hình",
                _sheet_hyperlink(info["path"], "Xem video"),
                direct_url,
                status,
                action,
                old.get("note") or "Clip từ pending_review, cần kiểm duyệt thủ công",
                info["path"],
            ])

        sheet.clear()
        sheet.update("A1", rows, value_input_option="USER_ENTERED")
        print(f">>> [MONITOR SHEET] synced {len(rows) - 1} active pending_review clips.")
    except Exception as exc:
        print(f">>> [MONITOR SHEET] sync failed: {exc}")


def normalize_plate(plate: str) -> str:
    return "".join(ch for ch in str(plate or "").upper() if ch.isalnum())


def plate_identity_status(plate: str) -> str:
    raw = str(plate or "").strip().upper()
    normalized = normalize_plate(raw)
    if not normalized or raw in {"UNKNOWN", "NONE", "NULL"}:
        return "Không có biển số"
    if "?" in raw or len(normalized) < 6:
        return "Biển số chưa chắc chắn"
    return "Đã nhận diện biển số"


def get_camera_profile(camera_id: str) -> dict:
    camera_id = str(camera_id or "").strip()
    profile = CAMERAS_DB.get(camera_id, {})
    if not profile:
        profile = _default_cameras().get(camera_id, {
            "camera_id": camera_id,
            "name": camera_id,
            "address": "Chưa cấu hình địa chỉ chính xác",
            "area": "Chưa cấu hình",
            "latitude": "",
            "longitude": "",
            "direction": "Chưa cấu hình hướng quan sát",
            "managed_lanes": "Chưa cấu hình làn giám sát",
            "violation_types": [],
            "location_status": "needs_verification",
        })
    return profile


def camera_location_text(camera_id: str) -> str:
    profile = get_camera_profile(camera_id)
    address = profile.get("address") or "Chưa cấu hình địa chỉ chính xác"
    area = profile.get("area") or ""
    return f"{address} ({area})" if area and area not in address else address


def camera_gps_text(camera_id: str) -> str:
    profile = get_camera_profile(camera_id)
    lat = str(profile.get("latitude") or "").strip()
    lng = str(profile.get("longitude") or "").strip()
    return f"{lat}, {lng}" if lat and lng else "Chưa cấu hình GPS"


def enrich_record_with_camera(record: dict) -> bool:
    camera_id = record.get("camera_id", "")
    if not camera_id:
        return False
    profile = get_camera_profile(camera_id)
    updates = {
        "camera_name": profile.get("name") or camera_id,
        "camera_address": camera_location_text(camera_id),
        "camera_gps": camera_gps_text(camera_id),
        "camera_direction": profile.get("direction") or "",
        "camera_location_status": profile.get("location_status") or "needs_verification",
    }
    changed = False
    for key, value in updates.items():
        if record.get(key, "") != value:
            record[key] = value
            changed = True
    status = plate_identity_status(record.get("plate", ""))
    if record.get("identity_status", "") != status:
        record["identity_status"] = status
        changed = True
    return changed


def find_owner_by_plate(plate: str, users: dict | None = None) -> str:
    owner_info = resolve_owner_by_plate(plate, users)
    return owner_info.get("owner") or UNKNOWN_OWNER


def resolve_owner_by_plate(plate: str, users: dict | None = None) -> dict:
    target = normalize_plate(plate)
    vehicle = VEHICLES_DB.get(target)
    if vehicle:
        citizen = CITIZENS_DB.get(vehicle.get("owner_citizen_id", ""), {})
        if citizen:
            return {
                "username": "",
                "citizen_id": citizen.get("citizen_id", vehicle.get("owner_citizen_id", "")),
                "national_id": citizen.get("national_id", ""),
                "display_name": citizen.get("full_name", UNKNOWN_OWNER),
                "full_name": citizen.get("full_name", ""),
                "phone": citizen.get("phone", ""),
                "email": citizen.get("email", ""),
                "address": citizen.get("current_address") or citizen.get("address", ""),
                "identity_level": citizen.get("identity_level", ""),
                "vneid": citizen.get("vneid", {}),
                "driver_licenses": citizen.get("driver_licenses", []),
                "identity_card": citizen.get("identity_card", {}),
                "vehicle": vehicle,
                "source": "vehicle_registry",
            }

    return {
        "username": "",
        "citizen_id": "",
        "national_id": "",
        "display_name": UNKNOWN_OWNER,
        "full_name": "",
        "phone": "",
        "email": "",
        "address": "",
        "identity_level": "",
        "vneid": {},
        "driver_licenses": [],
        "identity_card": {},
        "vehicle": vehicle or {},
        "source": "unknown",
    }


def find_notification_user_for_owner(owner_info: dict, plate: str = "", users: dict | None = None) -> str:
    source = users if users is not None else USERS_DB
    owner_phone = re.sub(r"\D+", "", str(owner_info.get("phone", "")))
    owner_email = str(owner_info.get("email", "")).strip().lower()
    for username, data in source.items():
        user_phone = re.sub(r"\D+", "", str(data.get("phone", "")))
        user_email = str(data.get("email", "")).strip().lower()
        if owner_phone and user_phone and owner_phone == user_phone:
            return username
        if owner_email and user_email and owner_email == user_email:
            return username
    return ""


def estimate_violation_fine(violation: str, vehicle_class: str = "") -> str:
    value = str(violation or "").lower()
    cls = str(vehicle_class or "").lower()
    if "red light" in value or "đèn đỏ" in value or "den do" in value or "vuot den do" in value or "vượt đèn đỏ" in value:
        if "motor" in cls or "bike" in cls or "xe máy" in cls or "mô tô" in cls:
            return "4-6 triệu VND"
        if "car" in cls or "truck" in cls or "bus" in cls or "ô tô" in cls or "xe tải" in cls or "xe buýt" in cls:
            return "18-20 triệu VND"
        return "Cần xác minh loại xe: xe máy 4-6 triệu VND, ô tô 18-20 triệu VND"
    return UNKNOWN_FINE
