"""Gemini vision helpers for SmartTraffic.

Gemini is used only to observe images. Legal names, meanings, and citations are
resolved later from the documents indexed by the RAG pipeline.
"""

from __future__ import annotations

import io
import json
import re
import unicodedata
from typing import Any

from PIL import Image, ImageOps

import config as API


def _make_gemini_client(api_key: str, timeout_seconds: float):
    from google import genai

    return genai.Client(
        api_key=api_key,
        http_options=genai.types.HttpOptions(timeout=int(timeout_seconds * 1000)),
    )


def _image_content(prompt: str, image_bytes: bytes):
    from google import genai

    return [
        genai.types.Part.from_text(text=prompt),
        genai.types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
    ]


class VisionServiceError(RuntimeError):
    """Raised when Gemini or the configured vision model is unavailable."""


def _normalize_image(image_bytes: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            max_dim = int(getattr(API, "VISION_MAX_IMAGE_DIMENSION", 1600))
            image.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except Exception as exc:
        raise VisionServiceError(f"Khong the doc anh: {exc}") from exc


def _extract_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)

    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise VisionServiceError("Model thi giac khong tra ve JSON hop le.")
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise VisionServiceError("Model thi giac tra ve JSON khong doc duoc.") from exc

    if not isinstance(value, dict):
        raise VisionServiceError("Ket qua thi giac khong dung cau truc.")
    return value


class GeminiVisionBaseClient:
    def __init__(self) -> None:
        self.primary_model = getattr(API, "VISION_MODEL", "gemini-2.5-flash")
        self.api_key = str(getattr(API, "GEMINI_API_KEY", "")).strip()
        self.timeout = float(getattr(API, "GEMINI_TIMEOUT_SECONDS", 45))
        self.confidence_threshold = float(
            getattr(API, "VISION_CONFIDENCE_THRESHOLD", 0.68)
        )

    def _chat(self, model: str, prompt: str, image_bytes: bytes) -> dict[str, Any]:
        if not self.api_key:
            raise VisionServiceError("Chua cau hinh GEMINI_API_KEY trong API.py.")

        normalized = _normalize_image(image_bytes)
        try:
            client = _make_gemini_client(self.api_key, self.timeout)
            response = client.models.generate_content(
                model=model,
                contents=_image_content(prompt, normalized),
            )
            text = getattr(response, "text", "") or ""
        except Exception as exc:
            raise VisionServiceError(f"Loi khi goi Gemini: {exc}") from exc

        result = _extract_json(str(text))
        result["vision_model"] = model
        return result

    @staticmethod
    def _confidence(result: dict[str, Any]) -> float:
        try:
            return float(result.get("confidence", 0))
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _looks_like_placeholder(result: dict[str, Any]) -> bool:
        raw = json.dumps(result, ensure_ascii=False).lower()
        markers = (
            "mo ta ngan gon toan anh",
            "cum tu tieng viet dung de tim",
            "hinh dang quan sat duoc",
            "ky hieu hoac hoa tiet",
            "ma bien du doan hoac",
            "ten du doan hoac",
            "traffic_sign|road_marking",
            "một giá trị được phép",
            "hình dạng thực tế",
            "truy vấn cụ thể dựa trên ảnh",
            "mô tả thực tế, cụ thể về ảnh",
        )
        return any(marker in raw for marker in markers)

    @staticmethod
    def _sanitize_sign_candidates(result: dict[str, Any]) -> bool:
        traffic_objects = []
        code_pattern = re.compile(
            r"^[A-ZĐ]{1,3}\.\d{2,3}[A-Z]?(?:\([A-Z,]+\))?$",
            re.IGNORECASE,
        )
        generic_names = {
            "biển báo giao thông",
            "biển báo chỉ dẫn",
            "biển báo chỉ dẫn hướng đi",
            "traffic sign",
        }
        for item in result.get("objects", []):
            if not isinstance(item, dict) or item.get("type") != "traffic_sign":
                continue
            traffic_objects.append(item)
            code = str(item.get("candidate_code", "")).strip().upper()
            if code and not code_pattern.match(code):
                item["candidate_code"] = ""
            name = str(item.get("candidate_name", "")).strip()
            if name.lower() in generic_names:
                item["candidate_name"] = ""
        return bool(traffic_objects) and all(
            not str(item.get("candidate_code", "")).strip()
            and not str(item.get("candidate_name", "")).strip()
            for item in traffic_objects
        )

    @staticmethod
    def _traffic_sign_missing_code(result: dict[str, Any]) -> bool:
        traffic_objects = [
            item
            for item in result.get("objects", [])
            if isinstance(item, dict) and item.get("type") == "traffic_sign"
        ]
        return bool(traffic_objects) and all(
            not str(item.get("candidate_code", "")).strip()
            for item in traffic_objects
        )

    @staticmethod
    def _apply_distinctive_sign_rules(result: dict[str, Any]) -> None:
        """Add search hints for visually unambiguous signs, never legal conclusions."""
        def fold(value: Any) -> str:
            text = unicodedata.normalize("NFD", str(value).casefold())
            text = "".join(
                char for char in text if unicodedata.category(char) != "Mn"
            )
            return text.replace("đ", "d")

        def looks_like_p102(observed: str) -> bool:
            is_round = "tron" in observed
            is_red = "do" in observed
            has_horizontal_white_bar = (
                "vach trang" in observed
                or "vach ngang trang" in observed
                or "duong ke ngang trang" in observed
                or "duong ngang trang" in observed
                or "duong thang trang" in observed
                or "thanh ngang trang" in observed
                or "thanh trang" in observed
                or "chu nhat trang" in observed
                or "ngang mau trang" in observed
                or "ngang trang" in observed
            )
            return is_round and is_red and has_horizontal_white_bar

        def apply_p102(item: dict[str, Any] | None = None) -> None:
            if item is not None:
                item["candidate_code"] = "P.102"
                item["candidate_name"] = "Cấm đi ngược chiều"
                item["confidence"] = max(
                    float(item.get("confidence", 0) or 0),
                    0.92,
                )
            result["search_query"] = (
                "P.102 Cấm đi ngược chiều, biển tròn nền đỏ "
                "có vạch trắng ngang ở giữa"
            )
            result["confidence"] = max(
                float(result.get("confidence", 0) or 0),
                0.92,
            )

        whole_observation = fold(
            " ".join(
                [
                    str(result.get("summary", "")),
                    str(result.get("search_query", "")),
                    json.dumps(result.get("objects", []), ensure_ascii=False),
                ]
            )
        )
        if looks_like_p102(whole_observation):
            traffic_objects = [
                item
                for item in result.get("objects", [])
                if isinstance(item, dict) and item.get("type") == "traffic_sign"
            ]
            if traffic_objects:
                for item in traffic_objects:
                    apply_p102(item)
            else:
                result["objects"] = [
                    {
                        "type": "traffic_sign",
                        "shape": "tròn",
                        "colors": ["đỏ", "trắng"],
                        "symbols": "vạch trắng ngang",
                        "visible_text": "",
                        "candidate_code": "P.102",
                        "candidate_name": "Cấm đi ngược chiều",
                        "confidence": 0.92,
                    }
                ]
                apply_p102(result["objects"][0])
            return

        for item in result.get("objects", []):
            if not isinstance(item, dict) or item.get("type") != "traffic_sign":
                continue
            observed = fold(
                " ".join(
                    [
                        str(result.get("summary", "")),
                        str(result.get("search_query", "")),
                        str(item.get("shape", "")),
                        " ".join(str(color) for color in item.get("colors", [])),
                        str(item.get("symbols", "")),
                        str(item.get("visible_text", "")),
                    ]
                )
            )
            if looks_like_p102(observed):
                apply_p102(item)

    def analyze_user_image(
        self, image_bytes: bytes, user_question: str = ""
    ) -> dict[str, Any]:
        prompt = f"""
Bạn là chuyên gia QUAN SÁT HÌNH ẢNH của hệ thống an toàn giao thông Việt Nam.
Mô tả chính xác, khách quan những gì thực sự nhìn thấy trong ảnh. 

ĐẶC BIỆT LƯU Ý KHI ĐÁNH GIÁ LỖI VƯỢT ĐÈN ĐỎ / ĐÈ VẠCH:
- Hãy quan sát cực kỳ cẩn thận vị trí bánh xe (trước/sau) hoặc khung chữ nhật (bounding box) bao quanh xe so với "vạch dừng xe" (vạch sơn trắng nét liền vắt ngang đường trước ngã tư).
- Nếu bánh xe trước hoặc bất kỳ phần nào của xe đã lấn lên, đè qua, hoặc vượt qua khỏi vạch sơn trắng nét liền trong khi đèn tín hiệu đang màu đỏ, BẮT BUỘC phải ghi nhận rõ: "Xe đã đè/vượt qua vạch dừng xe". Tuyệt đối không được đoán là xe đang dừng an toàn phía sau vạch nếu hình ảnh thực tế cho thấy xe đã chạm/vượt vạch.

Câu hỏi người dùng: {user_question or "Hãy phân tích đối tượng giao thông trong ảnh."}

YÊU CẦU QUAN TRỌNG:
- Mọi giá trị trong JSON phải là kết quả quan sát thật từ ảnh.
- Trường type chỉ được chọn MỘT giá trị trong: traffic_sign, road_marking, vehicle, license_plate, other.
- search_query phải chứa mô tả chi tiết: vị trí xe so với vạch kẻ đường, trạng thái đèn tín hiệu (màu gì).

Chỉ trả về JSON theo cấu trúc:
{{
  "summary": "mô tả thực tế, cụ thể về ảnh",
  "objects": [
    {{
      "type": "một giá trị được phép",
      "shape": "hình dạng thực tế",
      "colors": ["màu thực tế"],
      "symbols": "ký hiệu thực tế",
      "visible_text": "chữ thực tế hoặc chuỗi rỗng",
      "candidate_code": "mã dự đoán hoặc chuỗi rỗng",
      "candidate_name": "tên dự đoán hoặc chuỗi rỗng",
      "confidence": 0.0
    }}
  ],
  "search_query": "truy vấn cụ thể dựa trên ảnh",
  "confidence": 0.0,
  "needs_review": false
}}
"""
        result = self._chat(self.primary_model, prompt, image_bytes)
        self._sanitize_sign_candidates(result)
        self._apply_distinctive_sign_rules(result)
        missing_sign_identity = self._sanitize_sign_candidates(result)
        missing_sign_code = self._traffic_sign_missing_code(result)
        needs_review = (
            self._confidence(result) < self.confidence_threshold
            or bool(result.get("needs_review"))
            or not str(result.get("search_query", "")).strip()
            or self._looks_like_placeholder(result)
            or missing_sign_identity
            or missing_sign_code
        )
        if needs_review:
            result["needs_review"] = True
        if self._looks_like_placeholder(result):
            raise VisionServiceError(
                "Model thi giac khong tao duoc ket qua quan sat hop le."
            )
        return result

    def analyze_document_page(
        self,
        image_bytes: bytes,
        extracted_text: str,
        source: str,
        page_label: str,
    ) -> dict[str, Any]:
        prompt = f"""
Bạn đang lập chỉ mục HÌNH ẢNH cho tài liệu giao thông Việt Nam.
Ảnh là một trang hoặc nửa trang PDF. Văn bản bên dưới được trích trực tiếp
từ cùng vùng PDF. Hãy liên kết đúng hình, mã hiệu và tên; không bổ sung
kiến thức bên ngoài.

Tài liệu: {source}
Trang: {page_label}
VĂN BẢN CÙNG TRANG:
{extracted_text[:7000]}

Mọi giá trị phải là dữ liệu thật, không chép lại hướng dẫn. Chỉ trả về JSON:
{{
  "signs": [
    {{
      "code": "mã hiệu đọc được",
      "name": "tên nằm trong văn bản",
      "visual_description": "hình dạng, màu sắc và biểu tượng thực tế",
      "visible_text": "chữ thực tế trong hình",
      "document_context": "câu hoặc đoạn liên quan trực tiếp",
      "confidence": 0.0
    }}
  ],
  "page_summary": "tóm tắt thực tế các hình giao thông trên trang",
  "confidence": 0.0,
  "needs_review": false
}}
Nếu văn bản có cụm "Biển số" kèm mã hiệu thì phải tạo phần tử tương ứng
cho từng mã hiệu nhìn thấy. Chỉ để signs rỗng khi không có hình giao thông.
"""
        result = self._chat(self.primary_model, prompt, image_bytes)
        signs = result.get("signs")
        needs_review = (
            not isinstance(signs, list)
            or bool(result.get("needs_review"))
        )
        if needs_review:
            result["needs_review"] = True
        if not isinstance(result.get("signs"), list):
            result["signs"] = []
        return result


class GeminiVisionClient(GeminiVisionBaseClient):
    """Gemini Vision implementation."""

    def __init__(self) -> None:
        self.primary_model = getattr(API, "GEMINI_MODEL", "gemini-2.5-flash")
        self.api_key = str(getattr(API, "GEMINI_API_KEY", "")).strip()
        self.timeout = float(getattr(API, "GEMINI_TIMEOUT_SECONDS", 45))
        self.confidence_threshold = float(
            getattr(API, "VISION_CONFIDENCE_THRESHOLD", 0.68)
        )
        if not self.api_key:
            raise VisionServiceError("Chua cau hinh GEMINI_API_KEY trong API.py.")
        self.client = _make_gemini_client(self.api_key, self.timeout)

    def _chat(self, model: str, prompt: str, image_bytes: bytes) -> dict[str, Any]:
        normalized = _normalize_image(image_bytes)
        try:
            response = self.client.models.generate_content(
                model=model,
                contents=_image_content(prompt, normalized),
            )
            text = getattr(response, "text", "") or ""
        except Exception as exc:
            raise VisionServiceError(f"Lỗi khi gọi Gemini: {exc}") from exc
            
        result = _extract_json(text)
        result["vision_model"] = self.primary_model
        return result


vision_client = GeminiVisionClient()
