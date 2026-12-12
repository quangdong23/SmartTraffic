# server.py - May chu chinh SmartTraffic
# =========================================
# db.py     <- Google Sheets, WebSocket, Camera
# ui.py     <- HTML/JS Dashboard
# ingest.py <- AI (RAG, Vector DB)
# API.py    <- Cau hinh chung
# =========================================
import io
import base64
import csv
import json
import os
import re
import tempfile
import asyncio
import datetime
import logging
import uuid
from pathlib import Path
from urllib.parse import quote
from typing import Optional
import config as API 
import ingest # Nhập bộ não AI đã xây dựng

# Third-party libraries
import PyPDF2
import docx
import gspread
import httpx
from gspread.utils import ValueRenderOption
from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from ultralytics import YOLO
from PIL import Image
from oauth2client.service_account import ServiceAccountCredentials


from db import (
    USERS_DB, NOTIFICATIONS_DB, KNOWLEDGE_DB, CHAT_HISTORY_DB,
    log_violation_to_sheet, save_users, load_users,
    load_notifications, save_notifications,
    ws_manager, push_violation_notification, push_congestion_alert,
    append_chat_message,
    PENDING_VIOLATIONS_DB, log_pending_violation, save_pending_violations,
    sync_pending_reviews_to_sheet, sync_monitoring_reviews_to_sheet,
    sync_registry_to_sheets, sync_violation_sheet_with_registry,
    request_pending_reviews_sync, request_monitoring_reviews_sync, request_registry_sync,
    get_monitoring_review_items, promote_monitoring_review_to_pending, ignore_monitoring_review,
    find_owner_by_plate, estimate_violation_fine, UNKNOWN_OWNER,
    get_user_profile, resolve_owner_by_plate, enrich_pending_review_record,
    find_notification_user_for_owner,
    _public_media_url,
    record_pending_review_history,
    enrich_record_with_camera,
    normalize_plate, get_camera_profile,
    VIOLATION_SHEET_HEADERS,
    CAMERAS_DB, CITIZENS_DB, VEHICLES_DB, save_cameras, save_citizens, save_vehicles,
)
from ui import get_html


# Tắt các log truy cập dư thừa để làm sạch Terminal
logging.getLogger("uvicorn.access").setLevel(logging.ERROR)

# 1. Khởi tạo trạm máy chủ và Tải model
print(">>> ĐANG KHỞI CHẠY HỆ THỐNG SMARTTRAFFIC...")
from contextlib import asynccontextmanager
import threading as _th
import cv2 as _cv2
import cv2 as _cv2_srv
import analytics
import tracker_engine
from red_light import RedLightConfig

model = YOLO(API.MODEL_VEHICLE)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- STARTUP ---
    import asyncio
    try:
        API.MAIN_LOOP = asyncio.get_running_loop()
    except RuntimeError:
        pass
    
    # Khoi dong camera watcher ngam
    
    # Khoi dong module phan tich giao thong
    analytics.set_congestion_callback(push_congestion_alert)
    tracker_engine.set_stats_callback(push_congestion_alert)
    os.makedirs(API.CAMERA_CONFIGS_DIR, exist_ok=True)
    os.makedirs(API.VIOLATION_EVIDENCE_DIR, exist_ok=True)
    os.makedirs(API.PENDING_REVIEW_DIR, exist_ok=True)
    _th.Thread(target=sync_pending_reviews_to_sheet, daemon=True).start()
    _th.Thread(target=sync_monitoring_reviews_to_sheet, daemon=True).start()
    _th.Thread(target=sync_registry_to_sheets, daemon=True).start()
    _th.Thread(target=sync_violation_sheet_with_registry, daemon=True).start()
    # Tạm tắt luồng chụp ảnh đếm xe (để chờ tích hợp detector_sandbox.py)
    # analytics.start_background_counter(model)
    print(">>> [STARTUP] SmartTraffic server ready.")
    print(">>> [STARTUP] No cameras started. Admin enables AI per camera.")
    
    yield
    tracker_engine.stop_all()
    print(">>> [SHUTDOWN] All camera trackers stopped.")
    # --- SHUTDOWN ---

app = FastAPI(lifespan=lifespan)

# Chỉ công khai thư mục media của camera và thư mục ảnh giao diện.
app.mount(
    "/static/Data/Camera_Inbox",
    StaticFiles(directory="Data/Camera_Inbox"),
    name="camera-static",
)
app.mount(
    "/static/images",
    StaticFiles(directory="static/images"),
    name="images-static",
)
os.makedirs(getattr(API, "CHAT_UPLOAD_DIR", "Data/Chat_Uploads"), exist_ok=True)
app.mount(
    "/static/chat-uploads",
    StaticFiles(directory=getattr(API, "CHAT_UPLOAD_DIR", "Data/Chat_Uploads")),
    name="chat-uploads",
)
os.makedirs(API.VIOLATION_EVIDENCE_DIR, exist_ok=True)
os.makedirs(API.PENDING_REVIEW_DIR, exist_ok=True)
app.mount(
    "/static/violation_evidence",
    StaticFiles(directory=API.VIOLATION_EVIDENCE_DIR),
    name="violation_evidence",
)
app.mount(
    "/static/pending_review",
    StaticFiles(directory=API.PENDING_REVIEW_DIR),
    name="pending_review",
)
os.makedirs(getattr(API, "RAW_KNOWLEDGE_DIR", "Data/Raw"), exist_ok=True)
app.mount(
    "/static/knowledge",
    StaticFiles(directory=getattr(API, "RAW_KNOWLEDGE_DIR", "Data/Raw")),
    name="knowledge-pdfs",
)


# --- CÁC API CHO CHATBOT AI ---
# Schema cho request đăng nhập và đăng ký
class LoginRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    password: str
    full_name: str
    phone: str
    email: str

class ForgotPasswordRequest(BaseModel):
    username: str
    full_name: str
    recovery_method: str = "phone"
    contact: str
    new_password: str

class ProfileUpdateRequest(BaseModel):
    username: str
    full_name: str
    phone: str
    email: str

class ChatRequest(BaseModel):
    username: str
    message: str

class KnowledgeRequest(BaseModel):
    question: str
    answer: str

class CameraAIRequest(BaseModel):
    camera_id: str

class CameraConfigRequest(BaseModel):
    camera_id: str
    red_roi: list
    yellow_roi: list
    green_roi: list
    stop_line: list
    approach_zone: list
    intersection_zone: list = []
    straight_exit_zone: list = []
    left_exit_zone: list = []
    right_exit_zone: list = []
    right_turn_lane: list = []
    left_turn_lane: list = []
    right_arrow_roi: list = []
    left_arrow_roi: list = []

class SettingsRequest(BaseModel):
    yolo_conf: float = Field(..., ge=0, le=100)

# WebSocket endpoint - kết nối thời gian thực
@app.websocket("/ws/{username}")
async def websocket_endpoint(websocket: WebSocket, username: str):
    await ws_manager.connect(websocket, username)
    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            continue
            await websocket.receive_text()  # Giữ kết nối sống
    except WebSocketDisconnect:
        ws_manager.disconnect(username)


@app.get("/", response_class=HTMLResponse)
async def test_ui():
    return get_html()



# ==========================================
# ENDPOINT KIỂM DUYỆT VI PHẠM (ADMIN ONLY)
# ==========================================

@app.get("/pending-violations")
async def get_pending_violations(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Chỉ Admin mới có quyền xem.")
    changed = False
    for violation in PENDING_VIOLATIONS_DB:
        if enrich_pending_review_record(violation, USERS_DB):
            changed = True
        if enrich_record_with_camera(violation):
            changed = True
        owner_info = resolve_owner_by_plate(violation.get("plate", ""), USERS_DB)
        notify_user = find_notification_user_for_owner(owner_info, violation.get("plate", ""), USERS_DB)
        if violation.get("owner") != owner_info["display_name"] or violation.get("owner_username", "") != notify_user:
            violation["owner"] = owner_info["display_name"]
            violation["owner_username"] = notify_user
            changed = True
    if changed:
        save_pending_violations(PENDING_VIOLATIONS_DB)
    request_pending_reviews_sync()
    request_monitoring_reviews_sync()
    return PENDING_VIOLATIONS_DB


@app.get("/monitoring-violations")
async def get_monitoring_violations(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")
    request_monitoring_reviews_sync()
    return get_monitoring_review_items()


class PromoteMonitoringRequest(BaseModel):
    media_path: str


@app.post("/promote-monitoring-violation")
async def promote_monitoring_violation(req: PromoteMonitoringRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")
    ok = promote_monitoring_review_to_pending(req.media_path)
    if ok:
        return {"status": "success", "message": "Đã chuyển sang Chờ Duyệt."}
    return {"status": "error", "message": "Không tìm thấy video theo dõi hoặc đã chuyển trước đó."}


@app.post("/ignore-monitoring-violation")
async def ignore_monitoring_violation(req: PromoteMonitoringRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")
    ok = ignore_monitoring_review(req.media_path)
    if ok:
        return {"status": "success", "message": "Đã đánh dấu không vi phạm."}
    return {"status": "error", "message": "Không tìm thấy video theo dõi."}

class ApproveRejectRequest(BaseModel):
    id: str

class UpdatePendingRequest(BaseModel):
    id: str
    new_plate: Optional[str] = None
    new_violation: Optional[str] = None

@app.post("/approve-violation")
async def approve_violation(req: ApproveRejectRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")

    violation = next((v for v in PENDING_VIOLATIONS_DB if v["id"] == req.id), None)
    if not violation:
        return {"status": "error", "message": "Không tìm thấy vi phạm."}

    reviewer = authorization.replace("Bearer", "").replace("token_for_", "").replace("_123", "").strip() or "admin"
    violation["plate"] = str(violation.get("plate", "")).upper().strip()
    enrich_pending_review_record(violation, USERS_DB)
    owner_info = resolve_owner_by_plate(violation["plate"], USERS_DB)
    violation["owner"] = owner_info["display_name"]
    violation["owner_username"] = find_notification_user_for_owner(owner_info, violation["plate"], USERS_DB)
    violation["fine"] = estimate_violation_fine(
        violation.get("violation", ""),
        violation.get("vehicle_class", ""),
    )
    enrich_record_with_camera(violation)

    approved_record = dict(violation)
    _th.Thread(
        target=log_violation_to_sheet,
        args=(
            approved_record.get("time", ""),
            approved_record["plate"],
            approved_record.get("violation", ""),
            approved_record["owner"],
            approved_record["fine"],
            approved_record.get("media", ""),
        ),
        kwargs={
            "full_image_ref": approved_record.get("full_image_ref", ""),
            "plate_image_ref": approved_record.get("plate_image_ref", ""),
            "camera_id": approved_record.get("camera_id", ""),
            "vehicle_class": approved_record.get("vehicle_class", ""),
            "camera_address": approved_record.get("camera_address", ""),
            "camera_gps": approved_record.get("camera_gps", ""),
            "camera_direction": approved_record.get("camera_direction", ""),
            "identity_status": approved_record.get("identity_status", ""),
            "reviewer": reviewer,
            "note": "Approved from review queue",
        },
        daemon=True,
    ).start()

    notify_username = violation.get("owner_username", "")
    if notify_username:
        approved_time = datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y")
        await push_violation_notification(
            notify_username,
            violation["plate"],
            violation.get("violation", ""),
            approved_time,
            fine=violation.get("fine", ""),
            detected_time=violation.get("time", ""),
            camera_location=violation.get("camera_address", ""),
            camera_direction=violation.get("camera_direction", ""),
        )

    record_pending_review_history(
        violation,
        "approved",
        reviewer=reviewer,
        note="Đã duyệt và ghi sang SmartTraffic_Vi Phạm",
    )
    PENDING_VIOLATIONS_DB.remove(violation)
    save_pending_violations(PENDING_VIOLATIONS_DB)
    request_pending_reviews_sync()
    return {"status": "success", "message": "Đã duyệt thành công."}


@app.post("/reject-violation")
async def reject_violation(req: ApproveRejectRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")

    violation = next((v for v in PENDING_VIOLATIONS_DB if v["id"] == req.id), None)
    if violation:
        reviewer = authorization.replace("Bearer", "").replace("token_for_", "").replace("_123", "").strip() or "admin"
        record_pending_review_history(
            violation,
            "rejected",
            reviewer=reviewer,
            note="Đã loại bỏ khỏi hàng chờ kiểm duyệt",
        )
        PENDING_VIOLATIONS_DB.remove(violation)
        save_pending_violations(PENDING_VIOLATIONS_DB)
        request_pending_reviews_sync()
        return {"status": "success", "message": "Da loai bo vi pham."}
    return {"status": "error", "message": "Không tìm thấy vi phạm."}


@app.post("/update-pending-violation")
async def update_pending_violation(req: UpdatePendingRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Admin access required.")

    violation = next((v for v in PENDING_VIOLATIONS_DB if v["id"] == req.id), None)
    if violation:
        changed = False
        if req.new_plate is not None:
            violation["plate"] = req.new_plate.upper().strip()
            changed = True
        if req.new_violation is not None:
            violation["violation"] = req.new_violation.strip()
            changed = True
            
        if changed:
            owner_info = resolve_owner_by_plate(violation["plate"], USERS_DB)
            violation["owner"] = owner_info["display_name"]
            violation["owner_username"] = find_notification_user_for_owner(owner_info, violation["plate"], USERS_DB)
            violation["fine"] = estimate_violation_fine(
                violation.get("violation", ""),
                violation.get("vehicle_class", ""),
            )
            enrich_record_with_camera(violation)

        save_pending_violations(PENDING_VIOLATIONS_DB)
        request_pending_reviews_sync()
        return {"status": "success", "message": "Đã cập nhật biển số thành công."}
    return {"status": "error", "message": "Không tìm thấy vi phạm."}
def _sheet_cell_value(row: dict, *names: str) -> str:
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return str(value)
    return ""


def _sheet_media_url(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""

    # Google Sheets formulas may use either ; or , depending on locale.
    match = re.match(r'^\s*=HYPERLINK\("([^"]+)"\s*[;,]\s*"[^"]*"\)\s*$', raw, re.I)
    if match:
        return match.group(1)

    if raw.startswith("http://") or raw.startswith("https://"):
        return raw

    if raw.lower() in {"xem video", "xem ảnh toàn cảnh", "xem anh toan canh", "xem ảnh biển số", "xem anh bien so"}:
        return ""

    return _public_media_url(raw) or raw


def _worksheet_records_with_formulas(sheet) -> list[dict]:
    try:
        values = sheet.get_all_values(value_render_option=ValueRenderOption.formula)
    except Exception:
        values = sheet.get_all_values()
    if not values:
        return []
    headers = values[0]
    records = []
    for row in values[1:]:
        if not any(str(cell).strip() for cell in row):
            continue
        records.append({headers[i]: row[i] for i in range(min(len(headers), len(row)))})
    return records


# ==========================================
# ENDPOINT TRA CỨU VI PHẠM THỰC TẾ
# ==========================================
@app.get("/violations")
def get_violations(plate: str):
    try:
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(API.CREDENTIALS_FILE, scope)
        client = gspread.authorize(creds)
        sheet = client.open(API.VIOLATIONS_SHEET_NAME).sheet1
        all_records = _worksheet_records_with_formulas(sheet)

        H = VIOLATION_SHEET_HEADERS
        target_plate = normalize_plate(plate)
        violations = []
        for row in all_records:
            sheet_plate = _sheet_cell_value(row, H[1])
            if normalize_plate(sheet_plate) != target_plate:
                continue

            owner_info = resolve_owner_by_plate(sheet_plate, USERS_DB)
            vehicle = owner_info.get("vehicle", {}) if isinstance(owner_info.get("vehicle"), dict) else {}
            camera_id = _sheet_cell_value(row, H[16])
            camera_profile = get_camera_profile(camera_id) if camera_id else {}
            owner_name = owner_info.get("display_name") or _sheet_cell_value(row, H[3])

            violations.append({
                "time": _sheet_cell_value(row, H[0]),
                "plate": sheet_plate,
                "violation": _sheet_cell_value(row, H[2]),
                "owner": owner_name,
                "owner_citizen_id": owner_info.get("citizen_id", ""),
                "owner_national_id": owner_info.get("national_id", ""),
                "owner_licenses": owner_info.get("driver_licenses", []),
                "owner_phone": owner_info.get("phone", ""),
                "owner_email": owner_info.get("email", ""),
                "owner_address": owner_info.get("address", ""),
                "identity_level": owner_info.get("identity_level", ""),
                "vehicle_class": _sheet_cell_value(row, H[8]) or vehicle.get("vehicle_type", ""),
                "vehicle_category": vehicle.get("vehicle_category", ""),
                "vehicle_brand": _sheet_cell_value(row, H[9]) or vehicle.get("brand", ""),
                "vehicle_model": _sheet_cell_value(row, H[10]) or vehicle.get("model", ""),
                "vehicle_color": _sheet_cell_value(row, H[11]) or vehicle.get("color", ""),
                "fine": _sheet_cell_value(row, H[12]),
                "media": _sheet_media_url(_sheet_cell_value(row, H[13])),
                "full_image": _sheet_media_url(_sheet_cell_value(row, H[14])),
                "plate_image": _sheet_media_url(_sheet_cell_value(row, H[15])),
                "camera": camera_id,
                "camera_location": _sheet_cell_value(row, H[17]) or camera_profile.get("address", ""),
                "camera_gps": _sheet_cell_value(row, H[18]),
                "camera_direction": _sheet_cell_value(row, H[19]) or camera_profile.get("direction", ""),
                "camera_area": camera_profile.get("area", ""),
                "identity_status": _sheet_cell_value(row, H[20]),
                "status": _sheet_cell_value(row, H[21]),
                "reviewer": _sheet_cell_value(row, H[22]),
                "reviewed_time": _sheet_cell_value(row, H[23]),
                "note": _sheet_cell_value(row, H[24]),
            })
        return {"violations": violations}
    except Exception as e:
        print(f">>> LỖI TRA CỨU VI PHẠM: {e}")
        return {"violations": [], "error": str(e)}

# Endpoint đăng nhập mới
@app.post("/login")
async def login(request: LoginRequest):
    print(f"DEBUG: Nhận yêu cầu đăng nhập cho user: {request.username}")
    fresh_users = load_users()
    USERS_DB.clear()
    USERS_DB.update(fresh_users)
    username = request.username.strip()
    user = USERS_DB.get(username)
    
    if user and user["password"] == request.password:
        print(f"DEBUG: Đăng nhập THÀNH CÔNG cho {username}")
        return {
            "status": "success",
            "username": username, # Trả về username để frontend lưu chính xác
            "message": f"Chào mừng {user['full_name']}!",
            "token": f"token_for_{username}_123",
            "role": user["role"],
            "full_name": user["full_name"],
            "phone": user.get("phone", ""),
            "email": user.get("email", ""),
            "account_status": user.get("status", "active"),
        }
    else:
        print(f"DEBUG: Đăng nhập THẤT BẠI cho {request.username}")
        return {
            "status": "error",
            "message": "Sai tài khoản hoặc mật khẩu"
        }

# Endpoint đăng ký mới
@app.post("/register")
async def register(request: RegisterRequest):
    if request.username in USERS_DB:
        return {
            "status": "error",
            "message": "Tên đăng nhập đã tồn tại!"
        }
    if not request.full_name.strip() or not request.phone.strip() or not request.email.strip():
        return {"status": "error", "message": "Vui lòng nhập đầy đủ họ tên, số điện thoại và email."}
    
    # Thêm user mới với role mặc định là 'user'
    USERS_DB[request.username] = {
        "password": request.password,
        "role": "user",
        "full_name": request.full_name,
        "phone": request.phone,
        "email": request.email,
        "status": "active",
        "created_at": datetime.datetime.now().strftime("%d/%m/%Y"),
        "note": "",
        "plates": []
    }
    save_users(USERS_DB) # Lưu lại vào file
    print(f"DEBUG: Đăng ký thành công user mới: {request.username}")
    return {
        "status": "success",
        "message": "Đăng ký thành công!"
    }

# Endpoint quên mật khẩu
@app.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest):
    user = USERS_DB.get(request.username)

    method = request.recovery_method.lower().strip()
    contact = request.contact.lower().strip()
    expected = str(user.get("email" if method == "email" else "phone", "")).lower().strip() if user else ""
    if user and user["full_name"].lower() == request.full_name.lower() and expected and expected == contact:
        user["password"] = request.new_password
        save_users(USERS_DB) # Lưu lại mật khẩu mới
        print(f"DEBUG: Đổi mật khẩu thành công cho {request.username}")
        return {
            "status": "success",
            "message": "Đổi mật khẩu thành công!"
        }
    else:
        return {
            "status": "error",
            "message": "Thông tin không chính xác!"
        }

@app.post("/profile")
async def update_profile(request: ProfileUpdateRequest, authorization: str = Header(None)):
    if not authorization or request.username not in authorization:
        raise HTTPException(status_code=403, detail="Không có quyền cập nhật hồ sơ.")
    user = USERS_DB.get(request.username)
    if not user:
        return {"status": "error", "message": "Không tìm thấy tài khoản."}
    if not request.full_name.strip() or not request.phone.strip() or not request.email.strip():
        return {"status": "error", "message": "Vui lòng nhập đầy đủ họ tên, số điện thoại và email."}
    user["full_name"] = request.full_name.strip()
    user["phone"] = request.phone.strip()
    user["email"] = request.email.strip()
    user["status"] = user.get("status", "active")
    save_users(USERS_DB)
    return {
        "status": "success",
        "message": "Đã cập nhật hồ sơ.",
        "user": {
            "username": request.username,
            "role": user.get("role", "user"),
            "full_name": user.get("full_name", ""),
            "phone": user.get("phone", ""),
            "email": user.get("email", ""),
            "status": user.get("status", "active"),
        },
    }

# ==========================================
# 2. HỆ THỐNG TRỢ LÝ AI (RAG)
# ==========================================

@app.post("/chat")
async def chat_api(request: Request):
    try:
        content_type = request.headers.get("content-type", "")
        username = ""
        message = ""
        image_file = None

        if "application/json" in content_type:
            payload = await request.json()
            username = str(payload.get("username", "")).strip()
            message = str(payload.get("message", "")).strip()
        else:
            form = await request.form()
            username = str(form.get("username", "")).strip()
            message = str(form.get("message", "")).strip()
            image_file = form.get("image")

        image_bytes = None
        image_filename = ""
        image_url = ""
        if image_file is not None and getattr(image_file, "filename", ""):
            allowed_types = {"image/jpeg", "image/png", "image/webp"}
            extension_by_type = {
                "image/jpeg": ".jpg",
                "image/png": ".png",
                "image/webp": ".webp",
            }
            image_type = str(getattr(image_file, "content_type", "")).lower()
            if image_type not in allowed_types:
                raise HTTPException(
                    status_code=400,
                    detail="Chi ho tro anh JPG, PNG hoac WEBP.",
                )

            max_bytes = int(getattr(API, "VISION_MAX_UPLOAD_MB", 8)) * 1024 * 1024
            image_bytes = await image_file.read(max_bytes + 1)
            if len(image_bytes) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Anh vuot qua {API.VISION_MAX_UPLOAD_MB} MB.",
                )

            try:
                with Image.open(io.BytesIO(image_bytes)) as check_image:
                    check_image.verify()
            except Exception as exc:
                raise HTTPException(
                    status_code=400,
                    detail="File anh khong hop le.",
                ) from exc
            image_filename = os.path.basename(str(image_file.filename))
            upload_dir = getattr(API, "CHAT_UPLOAD_DIR", "Data/Chat_Uploads")
            os.makedirs(upload_dir, exist_ok=True)
            saved_name = f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:12]}{extension_by_type[image_type]}"
            saved_path = os.path.join(upload_dir, saved_name)
            with open(saved_path, "wb") as handle:
                handle.write(image_bytes)
            image_url = f"/static/chat-uploads/{saved_name}"

        if not message and not image_bytes:
            raise HTTPException(
                status_code=400,
                detail="Vui long nhap cau hoi hoac dinh kem anh.",
            )

        history_text = message or "Hãy phân tích hình ảnh này."
        # Lấy lịch sử chat để truyền ngữ cảnh cho AI
        chat_history = CHAT_HISTORY_DB.get(username, []) if username else []

        if username:
            attachment = (
                {"type": "image", "name": image_filename, "url": image_url}
                if image_bytes
                else None
            )
            append_chat_message(username, "user", history_text, attachment)

        result = await ingest.get_ai_response(
            history_text,
            image_bytes=image_bytes,
            image_filename=image_filename,
            chat_history=chat_history,
        )
        answer = result.get("answer", "Không nhận được câu trả lời.")
        sources = result.get("sources", [])
        if username:
            append_chat_message(username, "bot", answer, sources=sources)
        return result
    except HTTPException:
        raise
    except Exception as e:
        return {"answer": f"Lỗi hệ thống: {str(e)}"}

import fastapi

@app.post("/api/chat")
async def chat_api_alias(
    request: Request,
    username: str = fastapi.Form(default=""),
    message: str = fastapi.Form(default=""),
    image: UploadFile = fastapi.File(default=None)
):
    """
    Giao tiếp với AI Trợ lý Giao thông. 
    Bạn có thể nhập username, câu hỏi (message) và đính kèm hình ảnh (image).
    """
    return await chat_api(request)


@app.post("/ask")
async def chat_ask_alias(
    request: Request,
    username: str = fastapi.Form(default=""),
    message: str = fastapi.Form(default=""),
    image: UploadFile = fastapi.File(default=None)
):
    return await chat_api(request)


@app.get("/chat-history")
async def get_chat_history(username: str, authorization: str = Header(None)):
    history = CHAT_HISTORY_DB.get(username, [])
    return {"status": "success", "history": history}

@app.get("/knowledge-files")
def get_knowledge_files():
    try:
        files = ingest._knowledge_completed_files()
        return {"status": "success", "files": files}
    except Exception:
        return {"status": "success", "files": []}


@app.get("/knowledge-index-status")
def knowledge_index_status():
    return {"status": "success", **ingest.get_knowledge_index_status()}


@app.post("/index-knowledge")
def index_knowledge(
    force: bool = False,
    authorization: str = Header(None),
):
    if not authorization or "admin" not in authorization:
        raise HTTPException(
            status_code=403,
            detail="Chi Admin moi co quyen cho he thong hoc tai lieu.",
        )
    started = ingest.start_knowledge_indexing(force=force)
    if not started:
        return {
            "status": "running",
            "message": "He thong dang hoc tai lieu. Vui long theo doi tien trinh.",
        }
    return {
        "status": "success",
        "message": "Da bat dau hoc van ban va hinh anh trong tai lieu.",
    }


@app.post("/upload-knowledge")
async def upload_knowledge(file: UploadFile = File(...), authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Chỉ Admin mới có quyền nạp tài liệu!")
    
    try:
        os.makedirs(API.RAW_KNOWLEDGE_DIR, exist_ok=True)
        file_path = os.path.join(API.RAW_KNOWLEDGE_DIR, file.filename)
        with open(file_path, "wb") as buffer:
            buffer.write(await file.read())
        ingest.mark_document_uploaded(file.filename)
        ingest.start_knowledge_indexing(force=False)
        return {
            "status": "success",
            "message": (
                f"Da tai len {file.filename}. "
                "He thong dang hoc van ban va hinh anh o che do nen."
            ),
        }
        return {"status": "success", "message": f"Đã nạp và học xong tài liệu: {file.filename}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/cancel-knowledge")
def cancel_knowledge_file(filename: str, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Chi Admin moi co quyen dung hoc tai lieu!")
    try:
        ingest.cancel_document_job(filename)
        print(f">>> [HỆ THỐNG] Đã tạm ngừng nạp tài liệu: {filename}")
        return {"status": "success", "message": f"Da dung hoc tai lieu: {filename}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/resume-knowledge")
def resume_knowledge_file(filename: str, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Chi Admin moi co quyen tiep tuc hoc tai lieu!")
    try:
        ingest.mark_document_uploaded(filename)
        ingest.start_knowledge_indexing(force=False)
        print(f">>> [HỆ THỐNG] Đã tiếp tục nạp tài liệu: {filename}")
        return {"status": "success", "message": f"Da tiep tuc hoc tai lieu: {filename}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.delete("/delete-knowledge")
def delete_knowledge_file(filename: str, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization:
        raise HTTPException(status_code=403, detail="Chỉ Admin mới có quyền xóa tài liệu!")
    
    try:
        # 1. Xóa file PDF khỏi thư mục Raw
        ingest.cancel_document_job(filename)
        file_path = os.path.join(API.RAW_KNOWLEDGE_DIR, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # 2. Xóa dữ liệu của file này khỏi Vector DB (RAM + Disk)
        ingest.delete_document(filename)
        
        return {"status": "success", "message": f"Đã xóa tài liệu '{filename}' khỏi hệ thống và bộ nhớ AI."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

class DeleteNotificationRequest(BaseModel):
    username: str
    key: str

# Endpoint lấy thông báo của user
@app.get("/notifications")
async def get_notifications(username: str, authorization: str = Header(None)):
    # Lấy thông báo từ database toàn cục
    result = []
    for item in NOTIFICATIONS_DB.get(username, []):
        enriched = dict(item)
        enriched["_key"] = _notification_key_for_server(item)
        result.append(enriched)
    return result


def _notification_key_for_server(item: dict) -> str:
    raw = "|".join([
        str(item.get("plate") or ""),
        str(item.get("approved_time") or item.get("time") or ""),
        str(item.get("detected_time") or ""),
        str(item.get("message") or ""),
    ])
    return quote(raw, safe="")


@app.post("/notifications/delete")
async def delete_notification(req: DeleteNotificationRequest, authorization: str = Header(None)):
    notifications = NOTIFICATIONS_DB.get(req.username, [])
    before = len(notifications)
    notifications = [item for item in notifications if _notification_key_for_server(item) != req.key]
    NOTIFICATIONS_DB[req.username] = notifications
    if len(notifications) != before:
        save_notifications(NOTIFICATIONS_DB)
    return {"status": "success", "deleted": before - len(notifications)}

# ==========================================
# ENDPOINT PHÂN TÍCH & DỰ ĐOÁN GIAO THÔNG
# ==========================================
@app.get("/api/settings")
async def get_settings(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    return {
        "status": "success",
        "settings": {
            "yolo_conf": round(float(API.YOLO_CONFIDENCE) * 100, 2),
        },
    }


@app.get("/api/registry/cameras")
async def registry_cameras(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    return {"status": "success", "cameras": list(CAMERAS_DB.values())}


@app.get("/api/registry/citizens")
async def registry_citizens(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    return {"status": "success", "citizens": list(CITIZENS_DB.values())}


@app.get("/api/registry/vehicles")
async def registry_vehicles(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    return {"status": "success", "vehicles": list(VEHICLES_DB.values())}


@app.post("/api/registry/cameras/{camera_id}")
async def update_registry_camera(camera_id: str, payload: dict, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    current = CAMERAS_DB.get(camera_id, {"camera_id": camera_id})
    allowed = {
        "name", "address", "area", "latitude", "longitude", "direction",
        "managed_lanes", "violation_types", "location_status", "video_path",
    }
    for key, value in payload.items():
        if key in allowed:
            current[key] = value
    current["camera_id"] = camera_id
    CAMERAS_DB[camera_id] = current
    save_cameras(CAMERAS_DB)
    request_registry_sync()
    return {"status": "success", "camera": current}


@app.post("/api/registry/citizens/{citizen_id}")
async def update_registry_citizen(citizen_id: str, payload: dict, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    current = CITIZENS_DB.get(citizen_id, {"citizen_id": citizen_id})
    blocked = {"citizen_id"}
    for key, value in payload.items():
        if key not in blocked:
            current[key] = value
    current["citizen_id"] = citizen_id
    CITIZENS_DB[citizen_id] = current
    save_citizens(CITIZENS_DB)
    request_registry_sync()
    return {"status": "success", "citizen": current}


@app.post("/api/registry/vehicles/{plate}")
async def update_registry_vehicle(plate: str, payload: dict, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    plate_text = payload.get("plate") or plate
    plate_key = "".join(ch for ch in str(plate_text or plate).upper() if ch.isalnum())
    current = VEHICLES_DB.get(plate_key, {"plate": plate_text})
    for key, value in payload.items():
        current[key] = value
    current["plate"] = current.get("plate") or plate_text
    VEHICLES_DB[plate_key] = current
    save_vehicles(VEHICLES_DB)
    request_registry_sync()
    return {"status": "success", "vehicle": current}


@app.post("/api/settings")
async def update_settings(req: SettingsRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")
    try:
        API.YOLO_CONFIDENCE = max(0.0, min(1.0, req.yolo_conf / 100.0))
        return {
            "status": "success",
            "message": "Settings updated",
            "settings": {"yolo_conf": round(API.YOLO_CONFIDENCE * 100, 2)},
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def _count_local_violations() -> dict:
    seen = set()
    csv_rows = 0
    pending_rows = 0

    csv_paths = list(Path(".").glob("incidents_*.csv"))
    legacy_csv = Path("vehicle_incidents.csv")
    if legacy_csv.exists():
        csv_paths.append(legacy_csv)

    for path in csv_paths:
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    media = (row.get("Video") or "").strip()
                    plate = (row.get("Biển số") or "").strip()
                    timestamp = (row.get("Thời gian") or "").strip()
                    vehicle_id = (row.get("ID") or "").strip()
                    key = media or f"{timestamp}|{vehicle_id}|{plate}"
                    if key and key not in seen:
                        seen.add(key)
                        csv_rows += 1
        except Exception as exc:
            print(f">>> [ADMIN METRICS] Cannot read {path}: {exc}")

    for item in PENDING_VIOLATIONS_DB:
        media = str(item.get("media") or "").strip()
        key = media or str(item.get("id") or "").strip()
        if key and key not in seen:
            seen.add(key)
        pending_rows += 1

    return {
        "total": len(seen),
        "pending": pending_rows,
        "local_csv": csv_rows,
    }


def _get_gpu_metrics() -> dict:
    try:
        import torch

        if torch.cuda.is_available():
            device = torch.cuda.current_device()
            free_bytes, total_bytes = torch.cuda.mem_get_info(device)
            used_bytes = total_bytes - free_bytes
            total_gb = total_bytes / (1024 ** 3)
            used_gb = used_bytes / (1024 ** 3)
            percent = (used_bytes / total_bytes * 100) if total_bytes else 0
            return {
                "available": True,
                "name": torch.cuda.get_device_name(device),
                "used_gb": round(used_gb, 1),
                "total_gb": round(total_gb, 1),
                "percent": round(percent, 1),
            }
    except Exception:
        pass

    return {
        "available": False,
        "name": "CUDA không khả dụng",
        "used_gb": None,
        "total_gb": None,
        "percent": None,
    }


@app.get("/api/admin/metrics")
async def get_admin_metrics(authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")

    try:
        import psutil

        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()
        ram_used_gb = memory.used / (1024 ** 3)
        ram_total_gb = memory.total / (1024 ** 3)
        ram_percent = memory.percent
    except Exception:
        cpu_percent = None
        ram_used_gb = None
        ram_total_gb = None
        ram_percent = None

    camera_total = len(API.CAMERA_VIDEO_MAP)
    camera_online = sum(
        1 for source in API.CAMERA_VIDEO_MAP.values()
        if source and Path(source).exists()
    )
    statuses = tracker_engine.get_all_statuses()
    ai_running = sum(1 for status in statuses.values() if status.get("is_running"))
    violation_counts = _count_local_violations()

    return {
        "status": "success",
        "metrics": {
            "violations": violation_counts,
            "cameras": {
                "online": camera_online,
                "total": camera_total,
                "offline": max(camera_total - camera_online, 0),
                "ai_running": ai_running,
            },
            "users": {
                "online": len(ws_manager.active),
                "total": len(USERS_DB),
            },
            "resources": {
                "cpu": {
                    "percent": round(cpu_percent, 1) if cpu_percent is not None else None,
                },
                "ram": {
                    "used_gb": round(ram_used_gb, 1) if ram_used_gb is not None else None,
                    "total_gb": round(ram_total_gb, 1) if ram_total_gb is not None else None,
                    "percent": round(ram_percent, 1) if ram_percent is not None else None,
                },
                "gpu": _get_gpu_metrics(),
            },
            "settings": {
                "yolo_conf": round(float(API.YOLO_CONFIDENCE) * 100, 2),
                "yolo_locked": True,
                "vehicle_model": Path(API.VEHICLE_TRACKER_MODEL).name,
                "vehicle_conf": round(float(API.YOLO_CONFIDENCE) * 100, 2),
                "plate_detector": Path(API.LP_DETECTOR_MODEL).name,
                "plate_conf": round(float(getattr(API, "LP_DETECTOR_CONFIDENCE", 0.35)) * 100, 2),
                "ocr_model": Path(API.LP_OCR_MODEL).name,
                "ocr_conf": round(float(getattr(API, "OCR_CONFIDENCE", 0.55)) * 100, 2),
                "tracker_device": API.TRACKER_DEVICE,
                "ocr_device": API.LPR_OCR_DEVICE,
            },
        },
    }

@app.get("/traffic-stats")
async def get_traffic_stats(hours: int = 24):
    """Trả về dữ liệu mật độ xe trong N giờ gần nhất để vẽ biểu đồ."""
    records = analytics.get_stats_last_N_hours(hours)
    return {"status": "success", "hours": hours, "records": records}


@app.get("/traffic-hourly-avg")
async def get_traffic_hourly_avg():
    """Trả về trung bình xe theo 24 giờ trong ngày (pattern)."""
    avg = analytics.get_hourly_average()
    return {"status": "success", "hourly_avg": avg}


@app.get("/traffic-predict")
async def get_traffic_predict():
    """Dự đoán mật độ xe cho giờ tiếp theo."""
    prediction = analytics.predict_next_hour()
    return {"status": "success", "prediction": prediction}


@app.get("/traffic-live")
async def get_traffic_live():
    """Lấy snapshot mật độ xe hiện tại (bản ghi mới nhất)."""
    live = analytics.get_current_live()
    return {"status": "success", "live": live}


@app.get("/traffic-class-dist")
async def get_traffic_class_distribution():
    """Trả về tổng số xe theo từng loại (cho biểu đồ Pie)."""
    distribution = analytics.get_class_distribution()
    return {"status": "success", "distribution": distribution}


# ==========================================
# KHỞI CHẠY SERVER
# ==========================================
# ===========================================================
# CAMERA AI MANAGEMENT ENDPOINTS
# ===========================================================

@app.post("/start-ai")
async def start_ai(req: CameraAIRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")

    cam_id = req.camera_id
    if cam_id not in API.CAMERA_VIDEO_MAP:
        raise HTTPException(status_code=404, detail=f"Unknown camera_id: {cam_id}")

    success, message = tracker_engine.start_camera(cam_id)
    if not success:
        raise HTTPException(status_code=400, detail=message)
    return {
        "status": "ok",
        "camera_id": cam_id,
        "camera_name": API.CAMERA_DISPLAY_NAMES.get(cam_id, cam_id),
        "message": message,
    }


@app.post("/stop-ai")
async def stop_ai(req: CameraAIRequest, authorization: str = Header(None)):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")

    cam_id = req.camera_id
    if cam_id not in API.CAMERA_VIDEO_MAP:
        raise HTTPException(status_code=404, detail=f"Unknown camera_id: {cam_id}")

    tracker_engine.stop_camera(cam_id)
    return {
        "status": "ok",
        "camera_id": cam_id,
        "camera_name": API.CAMERA_DISPLAY_NAMES.get(cam_id, cam_id),
        "message": f"AI analysis stopped for '{API.CAMERA_DISPLAY_NAMES.get(cam_id, cam_id)}'.",
    }


@app.get("/tracker-status")
async def tracker_status():
    return tracker_engine.get_all_statuses()


@app.post("/set-camera-config")
async def set_camera_config(
    req: CameraConfigRequest,
    authorization: str = Header(None),
):
    if not authorization or "admin" not in authorization.lower():
        raise HTTPException(status_code=403, detail="Admin access required.")

    cam_id = req.camera_id
    if cam_id not in API.CAMERA_VIDEO_MAP:
        raise HTTPException(status_code=404, detail=f"Unknown camera_id: {cam_id}")

    os.makedirs(API.CAMERA_CONFIGS_DIR, exist_ok=True)
    config_path = Path(API.CAMERA_CONFIGS_DIR) / f"{cam_id}.json"
    config_data = req.dict()
    config_data.pop("camera_id", None)

    with open(config_path, "w", encoding="utf-8") as handle:
        json.dump(config_data, handle, ensure_ascii=False, indent=2)

    was_running = tracker_engine.is_running(cam_id)
    if was_running:
        tracker_engine.stop_camera(cam_id)
        tracker_engine.start_camera(cam_id, config=RedLightConfig(**config_data))
        message = (
            "Config saved and tracker restarted for "
            f"'{API.CAMERA_DISPLAY_NAMES.get(cam_id, cam_id)}'."
        )
    else:
        message = "Config saved. Enable AI to activate analysis."
    return {"status": "ok", "camera_id": cam_id, "message": message}


@app.get("/get-camera-config")
async def get_camera_config(camera_id: str):
    if camera_id not in API.CAMERA_VIDEO_MAP:
        raise HTTPException(status_code=404, detail=f"Unknown camera_id: {camera_id}")

    config_path = Path(API.CAMERA_CONFIGS_DIR) / f"{camera_id}.json"
    if not config_path.exists():
        return {"configured": False, "camera_id": camera_id}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        return {"configured": True, "camera_id": camera_id, **data}
    except Exception as exc:
        return {"configured": False, "camera_id": camera_id, "error": str(exc)}


@app.get("/camera-preview-frame")
async def camera_preview_frame(camera_id: str):
    video_src = API.CAMERA_VIDEO_MAP.get(camera_id)
    if not video_src:
        raise HTTPException(status_code=404, detail=f"Unknown camera_id: {camera_id}")
    if not Path(video_src).exists():
        raise HTTPException(status_code=404, detail=f"Video file not found: {video_src}")

    cap = _cv2_srv.VideoCapture(video_src)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise HTTPException(status_code=500, detail=f"Cannot read frame from: {video_src}")

    _, buffer = _cv2_srv.imencode(".jpg", frame, [_cv2_srv.IMWRITE_JPEG_QUALITY, 85])
    b64 = base64.b64encode(buffer.tobytes()).decode("ascii")
    height, width = frame.shape[:2]
    return {
        "image": f"data:image/jpeg;base64,{b64}",
        "width": width,
        "height": height,
    }


async def frame_generator(camera_id: str):
    """Generator for MJPEG stream from tracker_engine."""
    while True:
        frame_bytes = tracker_engine.get_latest_frame(camera_id)
        if frame_bytes is None:
            if not tracker_engine.is_running(camera_id):
                break
            await asyncio.sleep(0.1)
            continue
        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")
        await asyncio.sleep(0.04)  # Limit to ~25fps


@app.get("/video-feed/{camera_id}")
async def video_feed(camera_id: str):
    """Stream live annotated frames via MJPEG for active cameras."""
    return StreamingResponse(
        frame_generator(camera_id),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/download-csv/{camera_id}")
async def download_csv(camera_id: str):
    """Download the per-camera incidents CSV file."""
    path = f"incidents_{camera_id}.csv"
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="CSV file not found")
    return FileResponse(path, filename=path)


class BboxToggleRequest(BaseModel):
    camera_id: str
    enabled: bool

@app.post("/toggle-bbox")
async def toggle_bbox(req: BboxToggleRequest, authorization: str = Header(None)):
    if not authorization:
        raise HTTPException(status_code=403)
    print(f">>> TOGGLE BBOX CALLED: {req.camera_id} -> {req.enabled}", flush=True)
    tracker_engine.set_draw_bbox(req.camera_id, req.enabled)
    return {"status": "ok"}

@app.post("/toggle-recording")
async def toggle_recording_api(req: dict):
    cam_id = req.get("camera_id")
    enabled = req.get("enabled", True)
    if not cam_id:
        return {"status": "error", "message": "Missing camera_id"}
    tracker_engine.set_recording_enabled(cam_id, enabled)
    return {"status": "success", "camera_id": cam_id, "is_recording": enabled}

if __name__ == "__main__":
    import uvicorn
    print(">>> SERVER ĐANG LẮNG NGHE TẠI: http://127.0.0.1:8000")
    print(">>> CHẾ ĐỘ PHÁT TRIỂN: Đã bật tự động tải lại.")
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
