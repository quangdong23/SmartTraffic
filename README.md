# SmartTraffic - Hệ Thống Trí Tuệ Nhân Tạo Giám Sát Giao Thông
<img width="1917" height="907" alt="image" src="https://github.com/user-attachments/assets/767c4fe7-a6e7-432a-a88d-25b5147ee37f" />

SmartTraffic là một hệ thống ứng dụng Trí tuệ nhân tạo (AI) toàn diện để phân tích, giám sát và phát hiện vi phạm giao thông theo thời gian thực (real-time). Hệ thống sử dụng các mô hình học sâu hiện đại như YOLO để nhận diện phương tiện, RAG (Retrieval-Augmented Generation) kết hợp với Google Gemini AI để làm trợ lý ảo thông minh, và FastAPI để xử lý luồng dữ liệu.

Đây là Đồ án tốt nghiệp được phát triển bởi **Đoàn Quang Đông**.

## 🚀 Các tính năng chính

<img width="1812" height="1012" alt="image" src="https://github.com/user-attachments/assets/a8ddd9fa-7632-4445-a7f4-25337272f053" />
<img width="1271" height="911" alt="image" src="https://github.com/user-attachments/assets/8d7b5f64-e0b3-4d9b-85a4-97ccdeddcc98" />
<img width="1255" height="907" alt="image" src="https://github.com/user-attachments/assets/4ee01db5-ea70-4d41-a4f2-d0cb52719965" />

- **Phân tích giao thông thời gian thực:** Đếm lưu lượng, theo dõi quỹ đạo phương tiện thông qua nhiều camera cùng lúc.
- **Phát hiện vi phạm tự động:** Tự động bắt lỗi vượt đèn đỏ, đi ngược chiều... và trích xuất biển số xe (ALPR/LPR) một cách tự động.
- **Trợ lý ảo AI thông minh (Vision RAG):** Tích hợp Google Gemini AI kết hợp công nghệ RAG để trả lời câu hỏi về luật giao thông từ tài liệu, đồng thời có khả năng "nhìn" và phân tích hình ảnh/video vi phạm.
- **Dashboard quản trị hiện đại:** Giao diện trực quan, kết nối thời gian thực với máy chủ thông qua WebSockets.
- **Lưu trữ dữ liệu đám mây:** Tích hợp trực tiếp với Google Sheets để đồng bộ người dùng và ghi nhận các ca vi phạm.

## 📁 Cấu trúc dự án

- `server.py`: Máy chủ chính của hệ thống sử dụng FastAPI (Xử lý HTTP, WebSockets, REST API).
- `tracker_engine.py` & `vehicle_tracker.py`: Quản lý luồng video, theo dõi quỹ đạo và đếm phương tiện.
- `intel_lpr.py` & `vehicle_plate_manager.py`: Module xử lý hình ảnh, nhận diện và trích xuất thông tin biển số xe.
- `red_light.py`: Động cơ AI phân tích và bắt lỗi vi phạm giao thông dựa trên luật và vạch kẻ đường.
- `analytics.py`: Module phân tích, thống kê và dự đoán mật độ giao thông.
- `vision_rag.py` & `ingest.py`: Hệ thống Multimodal RAG hỗ trợ trợ lý ảo AI tìm kiếm văn bản luật và phân tích vật thể trực quan.
- `db.py`: Khối xử lý dữ liệu, kết nối với Google Sheets và quản lý bộ nhớ đệm (cache).
- `ui.py`: Backend xử lý và render giao diện Dashboard.

## 🛠 Cài đặt và Sử dụng

### 1. Yêu cầu hệ thống
- Python 3.9 trở lên
- Khuyến nghị sử dụng môi trường ảo (virtual environment).

### 2. Cài đặt thư viện
Tải các thư viện phụ thuộc bằng lệnh:
```bash
pip install -r requirements.txt
```

### 3. Thiết lập API Keys
Hệ thống sử dụng Google Gemini AI, do đó bạn cần cung cấp API Key. Hãy tạo một file `.env` ở thư mục gốc của dự án và thêm dòng sau:
```env
GEMINI_API_KEY="your_api_key_here"
```

### 4. Cấu hình Database (Google Sheets)
Đảm bảo bạn có file `credentials.json` (từ tài khoản Google Cloud Service Account) trong thư mục gốc và đã cấp quyền truy cập chỉnh sửa cho tài khoản service đó vào các Sheet CSDL của bạn.

### 5. Khởi chạy Server
Để khởi động hệ thống, chạy lệnh sau ở Terminal:
```bash
uvicorn server:app --host 127.0.0.1 --port 8000
```
Sau đó mở trình duyệt và truy cập vào: **[http://127.0.0.1:8000](http://127.0.0.1:8000)**

## 👨‍💻 Tác giả
- **Đoàn Quang Đông**
