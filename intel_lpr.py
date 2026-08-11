from __future__ import annotations


import importlib.machinery
import json
import re
import sys
import time
import types
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
import openvino as ov
import torch


ROOT = Path(__file__).resolve().parent
MODEL_ROOT = ROOT / "AI_Models" / "OCR"
DEFAULT_DETECTOR = MODEL_ROOT / "LP_detector.pt"
DEFAULT_OCR = MODEL_ROOT / "ch_PP-OCRv4_rec_infer.xml"
DEFAULT_DICTIONARY = MODEL_ROOT / "ppocr_keys_v1.txt"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass
class PlateResult:
    bbox: tuple[int, int, int, int]
    detection_confidence: float
    text: str
    ocr_confidence: float
    crop: np.ndarray | None = None
    enhanced_crop: np.ndarray | None = None
    track_id: int | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("crop", None)
        data.pop("enhanced_crop", None)
        return data


@dataclass
class PlateTrack:
    track_id: int
    bbox: np.ndarray
    last_frame: int
    hits: int = 0
    best_preview: np.ndarray | None = None
    best_preview_score: float = -1.0
    stable_text: str = ""
    stable_confidence: float = 0.0
    text_scores: dict[str, float] | None = None
    text_confidences: dict[str, list[float]] | None = None

    def __post_init__(self) -> None:
        self.text_scores = defaultdict(float)
        self.text_confidences = defaultdict(list)


def letterbox(image: np.ndarray, size: int = 640) -> tuple[np.ndarray, float, tuple[int, int]]:
    height, width = image.shape[:2]
    scale = min(size / width, size / height)
    resized_width = round(width * scale)
    resized_height = round(height * scale)
    resized = cv2.resize(image, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)
    pad_x = (size - resized_width) // 2
    pad_y = (size - resized_height) // 2
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[pad_y : pad_y + resized_height, pad_x : pad_x + resized_width] = resized
    return canvas, scale, (pad_x, pad_y)


def normalize_plate_text(text: str) -> str:
    return re.sub(r"[^A-Z0-9.-]", "", text.upper())


DIGIT_TO_LETTER = {
    "0": "D",
    "1": "I",
    "2": "Z",
    "5": "S",
    "6": "G",
    "8": "B",
}
LETTER_TO_DIGIT = {
    "A": "4",
    "B": "8",
    "D": "0",
    "G": "6",
    "I": "1",
    "L": "1",
    "O": "0",
    "Q": "0",
    "S": "5",
    "T": "1",
    "Z": "2",
}
FOREIGN_SERIES = {"NG", "QT", "CV", "NN"}
SPECIAL_SERIES = {"CD", "RM", "HC", "KT"}
PROHIBITED_DOMESTIC_LETTERS = frozenset("IOQJWR")


@dataclass(frozen=True)
class PlateFormat:
    text: str
    kind: str
    quality: float


def compact_plate_text(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper().replace("Đ", "D"))


def coerce_digits(text: str) -> str | None:
    output = []
    for character in text:
        if character.isdigit():
            output.append(character)
        elif character in LETTER_TO_DIGIT:
            output.append(LETTER_TO_DIGIT[character])
        else:
            return None
    return "".join(output)


def coerce_letter(character: str) -> str | None:
    letter = (
        character
        if character.isalpha()
        else DIGIT_TO_LETTER.get(character)
    )
    if not letter or letter in PROHIBITED_DOMESTIC_LETTERS:
        return None
    return letter


def coerce_series(text: str, minimum_letters: int = 1) -> str | None:
    output = list(text)
    letter_count = sum(character.isalpha() for character in output)
    for index, character in enumerate(output):
        if letter_count >= minimum_letters:
            break
        replacement = DIGIT_TO_LETTER.get(character)
        if replacement:
            output[index] = replacement
            letter_count += 1
    if letter_count < minimum_letters:
        return None
    series = "".join(output)
    if any(
        character in PROHIBITED_DOMESTIC_LETTERS
        for character in series
        if character.isalpha()
    ):
        return None
    return series


def coerce_motorcycle_series(text: str) -> str | None:
    if len(text) != 2:
        return coerce_series(text)
    if text in SPECIAL_SERIES:
        return text
    if text.isalpha():
        return (
            text
            if not any(
                character in PROHIBITED_DOMESTIC_LETTERS
                for character in text
            )
            else None
        )
    first = "H" if text[0] == "I" else coerce_letter(text[0])
    second = coerce_digits(text[1])
    # The domestic series does not use I; blurred H/F strokes are frequently
    # collapsed to I by OCR. Temporal fusion can still replace H with F.
    if first and second:
        return first + second
    return coerce_series(text)


def format_five_digits(digits: str) -> str:
    return f"{digits[:3]}.{digits[3:]}"


def vietnamese_plate_formats(text: str) -> list[PlateFormat]:
    compact = compact_plate_text(text)
    candidates: list[PlateFormat] = []

    def add(formatted: str, kind: str, quality: float) -> None:
        if formatted and all(item.text != formatted for item in candidates):
            candidates.append(PlateFormat(formatted, kind, quality))

    # Temporary registration: T + province code + five digits.
    if len(compact) == 8 and compact.startswith("T"):
        province = coerce_digits(compact[1:3])
        order = coerce_digits(compact[3:])
        if province and order:
            add(f"T{province}-{format_five_digits(order)}", "temporary", 0.52)

    # Foreign organization/person: province + country code + NG/QT/CV/NN + order.
    if len(compact) in (9, 10):
        province = coerce_digits(compact[:2])
        country = coerce_digits(compact[2:5])
        series = compact[5:7]
        order = coerce_digits(compact[7:])
        if province and country and series in FOREIGN_SERIES and order:
            kind = "foreign_car" if len(order) == 2 else "foreign_motorcycle"
            add(f"{province}-{country}-{series}-{order}", kind, 0.48)

    # Current domestic car: province + one-letter series + five digits.
    if len(compact) == 8:
        province = coerce_digits(compact[:2])
        raw_series = compact[2:4]
        confused_legacy_series = (
            raw_series[0] == "I"
            or (
                coerce_letter(raw_series[0])
                and raw_series[1].isalpha()
                and coerce_digits(raw_series[1])
            )
        )
        series = (
            (
                f"{coerce_letter(raw_series[0])}"
                f"{coerce_digits(raw_series[1])}"
            )
            if raw_series[1].isalpha() and confused_legacy_series
            else coerce_motorcycle_series(raw_series)
        )
        order = coerce_digits(compact[4:])
        if province and series and order and any(
            character.isdigit()
            for character in series
        ):
            add(
                f"{province}{series}-{order}",
                "legacy_motorcycle",
                0.49 if confused_legacy_series else 0.40,
            )

        province = coerce_digits(compact[:2])
        series = coerce_letter(compact[2])
        order = coerce_digits(compact[3:])
        if province and series and order:
            add(f"{province}{series}-{format_five_digits(order)}", "car", 0.43)

    # Current motorcycle/special plates: province + two-character series + five digits.
    if len(compact) == 9:
        province = coerce_digits(compact[:2])
        series = coerce_motorcycle_series(compact[2:4])
        order = coerce_digits(compact[4:])
        if province and series and order:
            quality = 0.47 if series in SPECIAL_SERIES else 0.45
            kind = "special" if series in SPECIAL_SERIES else "motorcycle"
            add(f"{province}{series}-{format_five_digits(order)}", kind, quality)

    # Legacy electric/motorcycle series such as MD1/MK1.
    if len(compact) == 10:
        province = coerce_digits(compact[:2])
        series = coerce_series(compact[2:5])
        order = coerce_digits(compact[5:])
        if province and series and order:
            add(
                f"{province}{series}-{format_five_digits(order)}",
                "legacy_motorcycle",
                0.37,
            )

    # Older 3/4-digit registrations still legally circulate.
    if len(compact) in (6, 7):
        province = coerce_digits(compact[:2])
        series = coerce_letter(compact[2])
        order = coerce_digits(compact[3:])
        if province and series and order:
            add(f"{province}{series}-{order}", "legacy_car", 0.25)
    if len(compact) == 8:
        province = coerce_digits(compact[:2])
        series = coerce_motorcycle_series(compact[2:4])
        order = coerce_digits(compact[4:])
        if province and series and order:
            add(f"{province}{series}-{order}", "legacy_motorcycle", 0.27)

    # Military plates are managed separately and normally start with two letters.
    if 6 <= len(compact) <= 9 and compact[:2].isalpha():
        order = coerce_digits(compact[2:])
        if order and 4 <= len(order) <= 7:
            add(f"{compact[:2]}-{order}", "military", 0.20)

    return candidates


def normalize_vietnamese_plate(text: str) -> PlateFormat | None:
    candidates = vietnamese_plate_formats(text)
    return max(candidates, key=lambda item: item.quality, default=None)


def normalize_vietnamese_plate_lines(
    top: str,
    bottom: str,
) -> PlateFormat | None:
    top_compact = compact_plate_text(top)
    bottom_digits = coerce_digits(compact_plate_text(bottom))
    if not top_compact or not bottom_digits:
        return normalize_vietnamese_plate(f"{top}{bottom}")

    if len(top_compact) == 3 and top_compact.startswith("T") and len(bottom_digits) == 5:
        province = coerce_digits(top_compact[1:])
        if province:
            return PlateFormat(
                f"T{province}-{format_five_digits(bottom_digits)}",
                "temporary",
                0.46,
            )

    province = coerce_digits(top_compact[:2])
    if province:
        if len(top_compact) == 3:
            series = coerce_letter(top_compact[2])
            if series and len(bottom_digits) == 5:
                return PlateFormat(
                    f"{province}{series}-{format_five_digits(bottom_digits)}",
                    "car",
                    0.47,
                )
            if series and len(bottom_digits) in (3, 4):
                return PlateFormat(
                    f"{province}{series}-{bottom_digits}",
                    "legacy_car",
                    0.29,
                )

        if len(top_compact) == 4:
            series = coerce_motorcycle_series(top_compact[2:])
            if series and len(bottom_digits) == 5:
                kind = "special" if series in SPECIAL_SERIES else "motorcycle"
                quality = 0.50 if kind == "special" else 0.48
                return PlateFormat(
                    f"{province}{series}-{format_five_digits(bottom_digits)}",
                    kind,
                    quality,
                )
            if series and len(bottom_digits) == 4:
                return PlateFormat(
                    f"{province}{series}-{bottom_digits}",
                    "legacy_motorcycle",
                    0.31,
                )

        if len(top_compact) == 5 and len(bottom_digits) == 5:
            series = coerce_series(top_compact[2:])
            if series:
                return PlateFormat(
                    f"{province}{series}-{format_five_digits(bottom_digits)}",
                    "legacy_motorcycle",
                    0.40,
                )

    if len(top_compact) == 2 and top_compact.isalpha() and 4 <= len(bottom_digits) <= 7:
        return PlateFormat(
            f"{top_compact}-{bottom_digits}",
            "military",
            0.24,
        )

    return normalize_vietnamese_plate(f"{top}{bottom}")


def format_vietnamese_plate(top: str, bottom: str) -> str:
    parsed = normalize_vietnamese_plate_lines(top, bottom)
    return parsed.text if parsed else ""


def plate_text_quality(text: str) -> float:
    parsed = normalize_vietnamese_plate(text)
    return parsed.quality if parsed else -1.0


def bbox_iou(first: np.ndarray, second: np.ndarray) -> float:
    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    first_area = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    second_area = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    return intersection / max(first_area + second_area - intersection, 1.0)


def preview_quality(image: np.ndarray | None, ocr_confidence: float) -> float:
    if image is None or image.size == 0:
        return -1.0
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    return sharpness + contrast * 2.0 + ocr_confidence * 10.0


class PlateStabilizer:
    def __init__(
        self,
        smoothing: float = 0.22,
        max_missing_frames: int = 8,
    ) -> None:
        self.smoothing = smoothing
        self.max_missing_frames = max_missing_frames
        self.tracks: dict[int, PlateTrack] = {}
        self.next_track_id = 1

    @staticmethod
    def _match_score(track_bbox: np.ndarray, result_bbox: np.ndarray) -> float:
        overlap = bbox_iou(track_bbox, result_bbox)
        track_center = np.array(
            [
                (track_bbox[0] + track_bbox[2]) / 2,
                (track_bbox[1] + track_bbox[3]) / 2,
            ]
        )
        result_center = np.array(
            [
                (result_bbox[0] + result_bbox[2]) / 2,
                (result_bbox[1] + result_bbox[3]) / 2,
            ]
        )
        scale = max(
            track_bbox[2] - track_bbox[0],
            track_bbox[3] - track_bbox[1],
            result_bbox[2] - result_bbox[0],
            result_bbox[3] - result_bbox[1],
            1.0,
        )
        normalized_distance = np.linalg.norm(track_center - result_center) / scale
        if overlap < 0.03 and normalized_distance > 1.4:
            return -1.0
        return overlap - normalized_distance * 0.08

    def _new_track(self, result: PlateResult, frame_number: int) -> PlateTrack:
        track = PlateTrack(
            track_id=self.next_track_id,
            bbox=np.array(result.bbox, dtype=np.float32),
            last_frame=frame_number,
        )
        self.tracks[track.track_id] = track
        self.next_track_id += 1
        return track

    def _update_track(
        self,
        track: PlateTrack,
        result: PlateResult,
        frame_number: int,
    ) -> PlateResult:
        measured_bbox = np.array(result.bbox, dtype=np.float32)
        track.bbox = (
            (1.0 - self.smoothing) * track.bbox
            + self.smoothing * measured_bbox
        )
        track.last_frame = frame_number
        track.hits += 1

        quality = preview_quality(result.enhanced_crop, result.ocr_confidence)
        if (
            track.best_preview is None
            or quality > track.best_preview_score * 1.20
        ):
            track.best_preview = result.enhanced_crop.copy()
            track.best_preview_score = quality

        if result.text:
            track.text_scores[result.text] += max(result.ocr_confidence, 0.1)
            track.text_confidences[result.text].append(result.ocr_confidence)
            candidate = max(track.text_scores, key=track.text_scores.get)
            current_score = track.text_scores.get(track.stable_text, 0.0)
            candidate_score = track.text_scores[candidate]
            if (
                not track.stable_text
                or candidate == track.stable_text
                or candidate_score >= current_score * 1.35 + 0.25
            ):
                track.stable_text = candidate
                track.stable_confidence = float(
                    np.mean(track.text_confidences[candidate][-8:])
                )

        result.bbox = tuple(int(round(value)) for value in track.bbox)
        result.enhanced_crop = track.best_preview
        result.track_id = track.track_id
        if track.stable_text:
            result.text = track.stable_text
            result.ocr_confidence = track.stable_confidence
        return result

    def update(
        self,
        results: list[PlateResult],
        frame_number: int,
    ) -> list[PlateResult]:
        available_tracks = set(self.tracks)
        stabilized = []
        for result in sorted(
            results,
            key=lambda item: item.detection_confidence,
            reverse=True,
        ):
            result_bbox = np.array(result.bbox, dtype=np.float32)
            best_track_id = None
            best_score = -1.0
            for track_id in available_tracks:
                score = self._match_score(
                    self.tracks[track_id].bbox,
                    result_bbox,
                )
                if score > best_score:
                    best_score = score
                    best_track_id = track_id

            if best_track_id is None or best_score < -0.05:
                track = self._new_track(result, frame_number)
            else:
                track = self.tracks[best_track_id]
                available_tracks.remove(best_track_id)
            stabilized.append(self._update_track(track, result, frame_number))

        expired = [
            track_id
            for track_id, track in self.tracks.items()
            if frame_number - track.last_frame > self.max_missing_frames
        ]
        for track_id in expired:
            del self.tracks[track_id]
        return stabilized


def expand_bbox(
    bbox: tuple[int, int, int, int],
    image_shape: tuple[int, ...],
    margin_x: float = 0.08,
    margin_y: float = 0.12,
) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = bbox
    height, width = image_shape[:2]
    pad_x = round((x2 - x1) * margin_x)
    pad_y = round((y2 - y1) * margin_y)
    return (
        max(0, x1 - pad_x),
        max(0, y1 - pad_y),
        min(width, x2 + pad_x),
        min(height, y2 + pad_y),
    )


def enhance_plate(crop: np.ndarray, scale: float = 1.8) -> np.ndarray:
    enlarged = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    lab = cv2.cvtColor(enlarged, cv2.COLOR_BGR2LAB)
    lightness, channel_a, channel_b = cv2.split(lab)
    lightness = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(lightness)
    enhanced = cv2.cvtColor(cv2.merge((lightness, channel_a, channel_b)), cv2.COLOR_LAB2BGR)
    blurred = cv2.GaussianBlur(enhanced, (0, 0), 1.0)
    return cv2.addWeighted(enhanced, 1.6, blurred, -0.6, 0)


def order_quad(points: np.ndarray) -> np.ndarray:
    points = points.astype(np.float32)
    ordered = np.zeros((4, 2), dtype=np.float32)
    coordinate_sum = points.sum(axis=1)
    coordinate_diff = np.diff(points, axis=1).reshape(-1)
    ordered[0] = points[np.argmin(coordinate_sum)]
    ordered[2] = points[np.argmax(coordinate_sum)]
    ordered[1] = points[np.argmin(coordinate_diff)]
    ordered[3] = points[np.argmax(coordinate_diff)]
    return ordered


def warp_plate(crop: np.ndarray, points: np.ndarray) -> np.ndarray | None:
    top_left, top_right, bottom_right, bottom_left = order_quad(points)
    width = round(
        max(
            np.linalg.norm(bottom_right - bottom_left),
            np.linalg.norm(top_right - top_left),
        )
    )
    height = round(
        max(
            np.linalg.norm(top_right - bottom_right),
            np.linalg.norm(top_left - bottom_left),
        )
    )
    if width < 20 or height < 12:
        return None
    aspect_ratio = width / height
    if not 0.8 <= aspect_ratio <= 6.0:
        return None

    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(
        np.array([top_left, top_right, bottom_right, bottom_left]),
        destination,
    )
    return cv2.warpPerspective(
        crop,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def rectify_plate(crop: np.ndarray) -> tuple[np.ndarray, bool]:
    if crop.size == 0:
        return crop, False

    height, width = crop.shape[:2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(gray)
    gray = cv2.bilateralFilter(gray, 5, 35, 35)
    edges = cv2.Canny(gray, 45, 140)
    edges = cv2.morphologyEx(
        edges,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3)),
        iterations=2,
    )
    otsu = cv2.threshold(
        gray,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )[1]
    otsu = cv2.morphologyEx(
        otsu,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5)),
        iterations=2,
    )
    adaptive = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        21,
        5,
    )
    adaptive = cv2.morphologyEx(
        adaptive,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5)),
        iterations=2,
    )

    crop_area = float(width * height)
    crop_center = np.array([width / 2, height / 2], dtype=np.float32)
    best_score = -1.0
    best_quad = None
    for mask_name, mask in (("edges", edges), ("otsu", otsu), ("adaptive", adaptive)):
        contours = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < crop_area * 0.18:
                continue
            perimeter = cv2.arcLength(contour, True)
            approximation = cv2.approxPolyDP(contour, 0.025 * perimeter, True)
            if len(approximation) != 4 or not cv2.isContourConvex(approximation):
                continue

            points = approximation.reshape(4, 2).astype(np.float32)
            rectangle = cv2.minAreaRect(points)
            rect_width, rect_height = rectangle[1]
            if min(rect_width, rect_height) < 10:
                continue
            aspect_ratio = max(rect_width, rect_height) / min(rect_width, rect_height)
            if not 1.0 <= aspect_ratio <= 6.0:
                continue

            center = points.mean(axis=0)
            center_distance = np.linalg.norm(center - crop_center) / max(width, height)
            rectangularity = area / max(rect_width * rect_height, 1.0)
            touches_all_edges = (
                points[:, 0].min() <= 1
                and points[:, 1].min() <= 1
                and points[:, 0].max() >= width - 2
                and points[:, 1].max() >= height - 2
            )
            source_bonus = 0.08 if mask_name == "otsu" else 0.0
            border_penalty = 0.5 if touches_all_edges else 0.0
            score = (
                area / crop_area
                + rectangularity * 0.35
                - center_distance * 0.25
                + source_bonus
                - border_penalty
            )
            if score > best_score:
                best_score = score
                best_quad = points

    if best_quad is None:
        return crop, False
    rectified = warp_plate(crop, best_quad)
    if rectified is None:
        return crop, False
    return rectified, True


def normalize_torch_device(device: str) -> torch.device:
    requested = str(device).strip().lower()
    if requested.isdigit():
        requested = f"cuda:{requested}"
    elif requested == "cuda":
        requested = "cuda:0"
    resolved = torch.device(requested)
    if resolved.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(
            "Da yeu cau GPU CUDA nhung PyTorch khong nhan duoc NVIDIA GPU."
        )
    return resolved


def resolve_openvino_device(
    core: ov.Core,
    requested: str,
) -> str:
    requested = str(requested).strip()
    if requested.upper() == "NVIDIA":
        for device in core.available_devices:
            full_name = str(
                core.get_property(device, "FULL_DEVICE_NAME")
            )
            if "NVIDIA" in full_name.upper():
                return device
        raise RuntimeError(
            "OpenVINO khong tim thay NVIDIA GPU. "
            f"Thiet bi hien co: {core.available_devices}"
        )
    return requested


def load_yolov5_model(
    model_path: Path,
    device: torch.device,
) -> torch.nn.Module:
    yolov5_root = Path(torch.hub.get_dir()) / "ultralytics_yolov5_master"
    if not yolov5_root.exists():
        raise FileNotFoundError(
            f"Khong tim thay ma nguon YOLOv5 da cache tai: {yolov5_root}"
        )
    sys.path.insert(0, str(yolov5_root))

    # YOLOv5 imports these optional reporting libraries while unpickling.
    for module_name in ("pandas", "seaborn"):
        try:
            __import__(module_name)
        except ImportError:
            module = types.ModuleType(module_name)
            module.__spec__ = importlib.machinery.ModuleSpec(module_name, loader=None)
            sys.modules[module_name] = module
    if not hasattr(sys.modules["pandas"], "options"):
        sys.modules["pandas"].options = types.SimpleNamespace(
            display=types.SimpleNamespace(max_columns=None)
        )

    checkpoint = torch.load(
        str(model_path),
        map_location="cpu",
        weights_only=False,
    )
    model = checkpoint["ema"] or checkpoint["model"]
    return model.float().eval().to(device)


class IntelLicensePlateRecognizer:
    def __init__(
        self,
        detector_path: Path = DEFAULT_DETECTOR,
        ocr_path: Path = DEFAULT_OCR,
        dictionary_path: Path = DEFAULT_DICTIONARY,
        device: str = "NVIDIA",
        detector_device: str = "cuda:0",
        detection_threshold: float = 0.35,
        nms_threshold: float = 0.45,
    ) -> None:
        for path in (detector_path, ocr_path, dictionary_path):
            if not path.exists():
                raise FileNotFoundError(f"Khong tim thay tep can thiet: {path}")

        self.detection_threshold = detection_threshold
        self.nms_threshold = nms_threshold
        self.detector_device = normalize_torch_device(detector_device)
        self.core = ov.Core()
        self.core.set_property(
            {"CACHE_DIR": str(ROOT / ".openvino_cache")}
        )
        self.detector = load_yolov5_model(
            detector_path,
            self.detector_device,
        )
        ocr_device = resolve_openvino_device(self.core, device)
        ocr_model = self.core.read_model(str(ocr_path))
        ocr_model.reshape({ocr_model.input(0): [1, 3, 48, 192]})
        self.ocr = self.core.compile_model(ocr_model, ocr_device)
        self.ocr_input = self.ocr.input(0)
        self.ocr_output = self.ocr.output(0)
        self.ocr_request = self.ocr.create_infer_request()

        characters = dictionary_path.read_text(encoding="utf-8").splitlines()
        # PaddleOCR reserves index 0 for CTC blank and appends a space.
        self.characters = ["blank", *characters, " "]

    def _detect(self, image: np.ndarray) -> list[tuple[tuple[int, int, int, int], float]]:
        return self.detect_batch([image])[0]

    def detect_batch(
        self,
        images: list[np.ndarray],
    ) -> list[list[tuple[tuple[int, int, int, int], float]]]:
        if not images:
            return []
        prepared = []
        metadata = []
        for image in images:
            padded, scale, (pad_x, pad_y) = letterbox(image)
            tensor = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
            tensor = tensor.transpose(2, 0, 1).astype(np.float32) / 255.0
            prepared.append(tensor)
            metadata.append((scale, pad_x, pad_y, image.shape))
        tensor = torch.from_numpy(
            np.ascontiguousarray(np.stack(prepared))
        ).to(self.detector_device, non_blocking=True)
        with torch.inference_mode():
            predictions = self.detector(tensor)[0].cpu().numpy()

        batch_results = []
        for prediction, meta in zip(predictions, metadata):
            scale, pad_x, pad_y, image_shape = meta
            scores = prediction[:, 4] * prediction[:, 5:].max(axis=1)
            selected = scores >= self.detection_threshold
            prediction = prediction[selected]
            scores = scores[selected]
            if prediction.size == 0:
                batch_results.append([])
                continue

            nms_boxes = []
            for center_x, center_y, width, height in prediction[:, :4]:
                nms_boxes.append(
                    [
                        float(center_x - width / 2),
                        float(center_y - height / 2),
                        float(width),
                        float(height),
                    ]
                )
            kept = cv2.dnn.NMSBoxes(
                nms_boxes,
                scores.tolist(),
                self.detection_threshold,
                self.nms_threshold,
            )
            image_height, image_width = image_shape[:2]
            detections = []
            for index in np.array(kept).reshape(-1):
                x, y, width, height = nms_boxes[int(index)]
                x1 = max(0, round((x - pad_x) / scale))
                y1 = max(0, round((y - pad_y) / scale))
                x2 = min(
                    image_width,
                    round((x + width - pad_x) / scale),
                )
                y2 = min(
                    image_height,
                    round((y + height - pad_y) / scale),
                )
                if x2 > x1 and y2 > y1:
                    detections.append(
                        (
                            (x1, y1, x2, y2),
                            float(scores[int(index)]),
                        )
                    )
            batch_results.append(detections)
        return batch_results

    def _prepare_ocr(self, crop: np.ndarray) -> np.ndarray:
        target_height, target_width = 48, 192
        height, width = crop.shape[:2]
        resized_width = min(target_width, max(1, round(target_height * width / max(height, 1))))
        resized = cv2.resize(crop, (resized_width, target_height), interpolation=cv2.INTER_LINEAR)
        resized = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        resized = (resized / 255.0 - 0.5) / 0.5
        tensor = np.zeros((3, target_height, target_width), dtype=np.float32)
        tensor[:, :, :resized_width] = resized.transpose(2, 0, 1)
        return tensor[None]

    def _read_text(self, crop: np.ndarray) -> tuple[str, float]:
        tensor = np.ascontiguousarray(self._prepare_ocr(crop))
        self.ocr_request.set_tensor(
            self.ocr_input,
            ov.Tensor(tensor),
        )
        self.ocr_request.infer()
        probabilities = self.ocr_request.get_tensor(
            self.ocr_output
        ).data[0]
        indices = probabilities.argmax(axis=1)
        confidence = probabilities.max(axis=1)
        decoded = []
        decoded_confidence = []
        previous = -1
        for index, score in zip(indices.tolist(), confidence.tolist()):
            if index != 0 and index != previous and index < len(self.characters):
                decoded.append(self.characters[index])
                decoded_confidence.append(score)
            previous = index
        text = normalize_plate_text("".join(decoded))
        score = float(np.mean(decoded_confidence)) if decoded_confidence else 0.0
        return text, score

    def _ocr_candidates(self, crop: np.ndarray) -> tuple[str, float, np.ndarray]:
        rectified, was_rectified = rectify_plate(crop)
        display_crop = enhance_plate(rectified)
        base_images = [("rectified", rectified)]
        if was_rectified:
            base_images.append(("original", crop))

        variants = []
        for base_name, base_image in base_images:
            enlarged = enhance_plate(base_image)
            gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
            denoised = cv2.bilateralFilter(gray, 5, 35, 35)
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(4, 4)).apply(denoised)
            otsu = cv2.threshold(
                clahe,
                0,
                255,
                cv2.THRESH_BINARY + cv2.THRESH_OTSU,
            )[1]
            adaptive = cv2.adaptiveThreshold(
                clahe,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                21,
                7,
            )
            variants.extend(
                [
                    (f"{base_name}_raw", base_image),
                    (f"{base_name}_enhanced", enlarged),
                    (f"{base_name}_gray", cv2.cvtColor(clahe, cv2.COLOR_GRAY2BGR)),
                    (f"{base_name}_otsu", cv2.cvtColor(otsu, cv2.COLOR_GRAY2BGR)),
                    (
                        f"{base_name}_adaptive",
                        cv2.cvtColor(adaptive, cv2.COLOR_GRAY2BGR),
                    ),
                ]
            )

        candidates = []
        for _, variant in variants:
            for angle in (-3.0, 0.0, 3.0):
                if angle:
                    height, width = variant.shape[:2]
                    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
                    tested = cv2.warpAffine(
                        variant,
                        matrix,
                        (width, height),
                        flags=cv2.INTER_CUBIC,
                        borderMode=cv2.BORDER_REPLICATE,
                    )
                else:
                    tested = variant
                text, confidence = self._read_text(tested)
                if text:
                    parsed = normalize_vietnamese_plate(text)
                    if parsed:
                        candidates.append(
                            (
                                confidence + parsed.quality,
                                confidence,
                                parsed.text,
                            )
                        )

                # Motorcycle plates are commonly arranged on two rows. Reading each
                # row separately avoids squeezing both lines into one OCR sequence.
                height, width = tested.shape[:2]
                if height / max(width, 1) >= 0.42:
                    split_y = height // 2
                    top = tested[: split_y + round(height * 0.05)]
                    bottom_full = tested[split_y - round(height * 0.05) :]
                    top_text, top_confidence = self._read_text(top)
                    # Plate borders and mounting bolts are often decoded as a
                    # leading "1". Test progressively tighter horizontal crops.
                    for horizontal_trim in (0.0, 0.08, 0.12, 0.16):
                        trim_pixels = round(width * horizontal_trim)
                        if trim_pixels:
                            bottom = bottom_full[:, trim_pixels:-trim_pixels]
                        else:
                            bottom = bottom_full
                        if bottom.size == 0:
                            continue
                        bottom_text, bottom_confidence = self._read_text(bottom)
                        parsed = normalize_vietnamese_plate_lines(
                            top_text,
                            bottom_text,
                        )
                        if parsed:
                            combined_confidence = (
                                top_confidence + bottom_confidence
                            ) / 2
                            candidates.append(
                                (
                                    combined_confidence + parsed.quality,
                                    combined_confidence,
                                    parsed.text,
                                )
                            )

        if not candidates:
            return "", 0.0, display_crop
        grouped_candidates: dict[str, list[tuple[float, float]]] = {}
        for candidate_score, candidate_confidence, candidate_text in candidates:
            grouped_candidates.setdefault(candidate_text, []).append(
                (candidate_score, candidate_confidence)
            )

        ranked = []
        for candidate_text, votes in grouped_candidates.items():
            confidence_sum = sum(confidence for _, confidence in votes)
            consensus_score = confidence_sum + len(votes) * 0.18
            best_confidence = max(confidence for _, confidence in votes)
            ranked.append(
                (consensus_score, best_confidence, candidate_text)
            )
        _, confidence, text = max(ranked, key=lambda item: item[0])
        return text, confidence, display_crop

    def _ocr_candidates_fast(
        self,
        crop: np.ndarray,
    ) -> tuple[str, float, np.ndarray]:
        rectified, _ = rectify_plate(crop)
        display_crop = enhance_plate(rectified)
        enlarged = enhance_plate(rectified)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        gray = cv2.createCLAHE(
            clipLimit=2.5,
            tileGridSize=(4, 4),
        ).apply(gray)
        variants = [
            rectified,
            enlarged,
            cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR),
        ]

        candidates = []
        for tested in variants:
            text, confidence = self._read_text(tested)
            parsed = normalize_vietnamese_plate(text) if text else None
            if parsed:
                candidates.append(
                    (
                        confidence + parsed.quality,
                        confidence,
                        parsed.text,
                    )
                )

            height, width = tested.shape[:2]
            if height / max(width, 1) < 0.42:
                continue
            split_y = height // 2
            top = tested[: split_y + round(height * 0.05)]
            bottom_full = tested[split_y - round(height * 0.05) :]
            top_text, top_confidence = self._read_text(top)
            for horizontal_trim in (0.08, 0.14):
                trim_pixels = round(width * horizontal_trim)
                bottom = bottom_full[:, trim_pixels:-trim_pixels]
                if bottom.size == 0:
                    continue
                bottom_text, bottom_confidence = self._read_text(bottom)
                parsed = normalize_vietnamese_plate_lines(
                    top_text,
                    bottom_text,
                )
                if parsed:
                    combined_confidence = (
                        top_confidence + bottom_confidence
                    ) / 2
                    candidates.append(
                        (
                            combined_confidence + parsed.quality,
                            combined_confidence,
                            parsed.text,
                        )
                    )

        if not candidates:
            return "", 0.0, display_crop
        grouped: dict[str, list[float]] = defaultdict(list)
        for _, confidence, text in candidates:
            grouped[text].append(confidence)
        ranked = [
            (
                sum(confidences) + len(confidences) * 0.14,
                max(confidences),
                text,
            )
            for text, confidences in grouped.items()
        ]
        _, confidence, text = max(ranked, key=lambda item: item[0])
        return text, confidence, display_crop

    def predict(
        self,
        image: np.ndarray,
        fast: bool = False,
    ) -> list[PlateResult]:
        results = []
        for bbox, detection_confidence in self._detect(image):
            crop_bbox = expand_bbox(bbox, image.shape)
            x1, y1, x2, y2 = crop_bbox
            crop = image[y1:y2, x1:x2]
            if fast:
                text, ocr_confidence, enhanced = self._ocr_candidates_fast(
                    crop
                )
            else:
                text, ocr_confidence, enhanced = self._ocr_candidates(crop)
            if ocr_confidence < 0.55 or plate_text_quality(text) < 0:
                text = ""
            results.append(
                PlateResult(
                    bbox,
                    detection_confidence,
                    text,
                    ocr_confidence,
                    crop,
                    enhanced,
                )
            )
        return results

    @staticmethod
    def annotate(image: np.ndarray, results: list[PlateResult]) -> np.ndarray:
        output = image.copy()
        for result in results:
            x1, y1, x2, y2 = result.bbox
            cv2.rectangle(output, (x1, y1), (x2, y2), (0, 220, 0), 2)
            preview = result.enhanced_crop
            if preview is None or preview.size == 0:
                continue

            image_height, image_width = output.shape[:2]
            max_preview_width = max(120, round(image_width * 0.24))
            max_preview_height = max(80, round(image_height * 0.18))
            scale = min(
                1.0,
                max_preview_width / preview.shape[1],
                max_preview_height / preview.shape[0],
            )
            shown = cv2.resize(
                preview,
                None,
                fx=scale,
                fy=scale,
                interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC,
            )

            text = result.text or "KHONG DU TIN CAY"
            color = (0, 220, 0) if result.text else (0, 180, 255)
            font_scale = max(0.45, min(0.8, image_width / 1600))
            thickness = 2
            text_size, baseline = cv2.getTextSize(
                text,
                cv2.FONT_HERSHEY_SIMPLEX,
                font_scale,
                thickness,
            )
            card_width = max(shown.shape[1], text_size[0] + 12)
            card_height = shown.shape[0] + text_size[1] + baseline + 18

            center_x = (x1 + x2) // 2
            card_x = max(2, min(image_width - card_width - 2, center_x - card_width // 2))
            card_y = y1 - card_height - 12
            if card_y < 2:
                card_y = min(image_height - card_height - 2, y2 + 12)

            preview_x = card_x + (card_width - shown.shape[1]) // 2
            preview_y = card_y + 2
            output[
                preview_y : preview_y + shown.shape[0],
                preview_x : preview_x + shown.shape[1],
            ] = shown
            label_top = preview_y + shown.shape[0] + 2
            cv2.rectangle(
                output,
                (card_x, label_top),
                (card_x + card_width, card_y + card_height),
                (255, 255, 255),
                -1,
            )
            cv2.putText(
                output,
                text,
                (
                    card_x + (card_width - text_size[0]) // 2,
                    preview_y + shown.shape[0] + text_size[1] + 8,
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                font_scale,
                (0, 0, 0),
                thickness,
            )

            connector_start = (card_x + card_width // 2, card_y + card_height)
            connector_end = (center_x, y1)
            if card_y > y1:
                connector_start = (card_x + card_width // 2, card_y - 2)
                connector_end = (center_x, y2)
            cv2.line(output, connector_start, connector_end, (255, 255, 255), 2)
        return output

    @staticmethod
    def create_result_board(
        image: np.ndarray,
        results: list[PlateResult],
        zoom: int = 4,
    ) -> np.ndarray:
        return IntelLicensePlateRecognizer.annotate(image, results)


