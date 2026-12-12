import os
from dotenv import load_dotenv
load_dotenv()

# THÔNG TIN CẤU HÌNH HỆ THỐNG SMARTTRAFFIC

# 1. API Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# 2. Cấu hình Google Sheets
CREDENTIALS_FILE = "credentials.json"
USERS_SHEET_NAME = "SmartTraffic_Người Dùng"
VIOLATIONS_SHEET_NAME = "SmartTraffic_Vi Phạm"
PENDING_VIOLATIONS_SHEET_NAME = "SmartTraffic_Kiểm Duyệt Vi Phạm"
REGISTRY_SHEET_NAME = "SmartTraffic_Cơ Sở Dữ Liệu"
PUBLIC_BASE_URL = "http://127.0.0.1:8000"

# 3. Đường dẫn file và thư mục dữ liệu
NOTIFICATIONS_FILE = "notifications.json"
CHAT_HISTORY_FILE = "chat_history.json"
CHAT_UPLOAD_DIR = "Data/Chat_Uploads"
USERS_CACHE_FILE = "users_cache.json"
CITIZENS_FILE = "Data/citizens.json"
VEHICLES_FILE = "Data/vehicles.json"
CAMERAS_FILE = "Data/cameras.json"
RAW_KNOWLEDGE_DIR = "Data/Raw"
VECTOR_DB_DIR = "Data/Vector_DB"
EXTRACTED_IMAGES_DIR = "Data/Extracted_Images"
KNOWLEDGE_JOBS_FILE = "Data/Vector_DB/knowledge_jobs.json"

VISION_CONFIDENCE_THRESHOLD = 0.68
VISION_MAX_IMAGE_DIMENSION = 1200
VISION_DOCUMENT_MAX_DIMENSION = 900
VISION_MAX_UPLOAD_MB = 8
VISION_RENDER_DPI = 120

# 4. Cấu hình Model AI (YOLO)
MODEL_VEHICLE = "AI_Models/Vehicle/best_v2.pt"
YOLO_CONFIDENCE = 0.12
LP_DETECTOR_CONFIDENCE = 0.35
OCR_CONFIDENCE = 0.55
EMBEDDING_MODEL = "BAAI/bge-large-en-v1.5"
RERANKER_MODEL = "BAAI/bge-reranker-large"
# Uu tien GPU cho embedding/RAG neu CUDA san sang.
RAG_DEVICE = "cuda"
RAG_MIN_FREE_RAM_MB = 2000
EMBEDDING_BATCH_SIZE = 4
# Hybrid FAISS + BM25 du nhe cho che do van hanh. Chi bat reranker "large"
# tren may co nhieu RAM vi model nay ton them bo nho dang ke.
RERANKER_ENABLED = False
GEMINI_MODEL = "gemini-3.6-flash"
VISION_MODEL = "gemini-3.6-flash"
GEMINI_TIMEOUT_SECONDS = 45

# 5. Cấu hình Phân tích Giao thông (Analytics)
TRAFFIC_STATS_FILE = "Data/traffic_stats.json"   # File lưu lịch sử mật độ xe
TRAFFIC_COUNT_INTERVAL = 30                       # Chu kỳ đếm xe (giây)
CONGESTION_THRESHOLD = 35                         # Ngưỡng xe để kích hoạt cảnh báo ùn tắc

# 6. Global Event Loop cho các Thread chạy ngầm
MAIN_LOOP = None

# ================================================================
# TRACKER ENGINE CONSTANTS - APPENDED BLOCK
# ================================================================

# License Plate Recognition model paths.
LP_DETECTOR_MODEL = "AI_Models/OCR/LP_detector.pt"
LP_OCR_MODEL = (
    "AI_Models/OCR/ch_PP-OCRv4_rec_infer.xml"
)
LP_DICTIONARY = (
    "AI_Models/OCR/ppocr_keys_v1.txt"
)

# Vehicle tracking model paths.
VEHICLE_TRACKER_MODEL = "AI_Models/Vehicle/vehicle_yolov8s_640.pt"
CONTEXT_MODEL = "AI_Models/Vehicle/best_v2.pt"

# Per-camera config and evidence folders.
CAMERA_CONFIGS_DIR = "Data/CameraConfigs"
VIOLATION_EVIDENCE_DIR = "violation_evidence"
PENDING_REVIEW_DIR = "pending_review"

# Tracker runtime settings. Change these to CPU values on non-GPU machines.
TRACKER_MODE = "balanced"
TRACKER_DEVICE = "0"
LPR_OCR_DEVICE = "NVIDIA"

# Camera ID -> video file path.
CAMERA_VIDEO_MAP = {
    "van_quan": "Data/Camera_Inbox/5.mp4",
    "tan_phong": "Data/Camera_Inbox/3.mp4",
    "la_khe": "Data/Camera_Inbox/2.mp4",
    "trung_van": "Data/Camera_Inbox/1.mp4",
    "thanh_xuan_trung": "Data/Camera_Inbox/0.mp4",
    "van_phuc": "Data/Camera_Inbox/output_simulated_web.mp4",
    "my_dinh": "Data/Camera_Inbox/xe6_with_light_web.mp4",
    "thanh_xuan_bac": "Data/Camera_Inbox/videoplayback.webm",
    "me_tri": "Data/Camera_Inbox/CITY TRAFFIC 4K VIDEO_1080p.mp4",
    "trung_hoa": "Data/Camera_Inbox/6.mp4",
}

# Camera ID -> human-readable display name.
CAMERA_DISPLAY_NAMES = {
    "van_quan": "Văn Quán",
    "tan_phong": "Tân Phong",
    "la_khe": "Lê Trọng Tấn",
    "trung_van": "Trung Văn",
    "thanh_xuan_trung": "Nguyễn Trãi",
    "van_phuc": "Vạn Phúc",
    "my_dinh": "Phạm Hùng",
    "thanh_xuan_bac": "Khuất Duy Tiến",
    "me_tri": "Mễ Trì",
    "trung_hoa": "Trần Duy Hưng",
}
