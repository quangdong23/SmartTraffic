from __future__ import annotations


import json
import math
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
from ultralytics import YOLO


ROOT = Path(__file__).resolve().parent
DEFAULT_VEHICLE_MODEL = ROOT / "AI_Models" / "Vehicle" / "vehicle_yolov8s_640.pt"
DEFAULT_CONTEXT_MODEL = ROOT / "AI_Models" / "Vehicle" / "best_v2.pt"


VEHICLE_CLASSES = {"car", "motorcycle", "bicycle", "bus", "truck"}
CLASS_GROUPS = {
    "car": "four_wheel",
    "bus": "four_wheel",
    "truck": "four_wheel",
    "motorcycle": "two_wheel",
    "bicycle": "two_wheel",
}


def clip_box(box: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    height, width = shape[:2]
    clipped = box.astype(np.float32).copy()
    clipped[[0, 2]] = np.clip(clipped[[0, 2]], 0, width - 1)
    clipped[[1, 3]] = np.clip(clipped[[1, 3]], 0, height - 1)
    if clipped[2] <= clipped[0]:
        clipped[2] = min(width - 1, clipped[0] + 1)
    if clipped[3] <= clipped[1]:
        clipped[3] = min(height - 1, clipped[1] + 1)
    return clipped


def box_area(box: np.ndarray) -> float:
    return max(0.0, float(box[2] - box[0])) * max(0.0, float(box[3] - box[1]))


def box_center(box: np.ndarray) -> np.ndarray:
    return np.array(
        [(box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0],
        dtype=np.float32,
    )


def intersection_area(first: np.ndarray, second: np.ndarray) -> float:
    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    return max(0.0, float(x2 - x1)) * max(0.0, float(y2 - y1))


def box_iou(first: np.ndarray, second: np.ndarray) -> float:
    intersection = intersection_area(first, second)
    return intersection / max(
        box_area(first) + box_area(second) - intersection,
        1.0,
    )


def containment_overlap(first: np.ndarray, second: np.ndarray) -> float:
    return intersection_area(first, second) / max(
        min(box_area(first), box_area(second)),
        1.0,
    )


def is_corner_sliver(
    box: np.ndarray,
    confidence: float,
    frame_shape: tuple[int, ...],
) -> bool:
    height, width = frame_shape[:2]
    x1, y1, x2, y2 = box
    margin_x = width * 0.025
    margin_y = height * 0.025
    touches_vertical_border = x1 <= margin_x or x2 >= width - margin_x
    touches_horizontal_border = y1 <= margin_y or y2 >= height - margin_y
    if not (touches_vertical_border and touches_horizontal_border):
        return False

    box_width = max(1.0, float(x2 - x1))
    box_height = max(1.0, float(y2 - y1))
    area_ratio = box_area(box) / max(width * height, 1)
    return (
        confidence < 0.55
        and area_ratio < 0.0035
        and box_width < width * 0.09
        and box_height < height * 0.06
    )


def cosine_distance(first: np.ndarray | None, second: np.ndarray | None) -> float:
    if first is None or second is None:
        return 0.5
    denominator = float(np.linalg.norm(first) * np.linalg.norm(second))
    if denominator <= 1e-8:
        return 0.5
    return float(np.clip(1.0 - np.dot(first, second) / denominator, 0.0, 1.0))


def histogram_distance(first: np.ndarray | None, second: np.ndarray | None) -> float:
    if first is None or second is None:
        return 0.5
    return float(
        np.clip(
            cv2.compareHist(
                first.astype(np.float32),
                second.astype(np.float32),
                cv2.HISTCMP_BHATTACHARYYA,
            ),
            0.0,
            1.0,
        )
    )


def ema_vector(
    current: np.ndarray | None,
    new: np.ndarray | None,
    alpha: float,
) -> np.ndarray | None:
    if new is None:
        return current
    if current is None:
        return new.copy()
    combined = (1.0 - alpha) * current + alpha * new
    norm = np.linalg.norm(combined)
    return combined / norm if norm > 1e-8 else combined


def safe_crop(frame: np.ndarray, box: np.ndarray) -> np.ndarray | None:
    x1, y1, x2, y2 = np.round(clip_box(box, frame.shape)).astype(int)
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    return frame[y1:y2, x1:x2]


def appearance_region(crop: np.ndarray, class_name: str) -> np.ndarray:
    height, width = crop.shape[:2]
    if class_name in {"motorcycle", "bicycle"}:
        # Reduce rider influence; rider appearance is measured separately.
        return crop[max(0, round(height * 0.35)) :, :]
    pad_x = round(width * 0.08)
    pad_y = round(height * 0.08)
    return crop[pad_y : height - pad_y or height, pad_x : width - pad_x or width]


def hsv_histogram(crop: np.ndarray | None) -> np.ndarray | None:
    if crop is None or crop.size == 0:
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    saturation_mask = cv2.inRange(hsv, (0, 20, 20), (179, 255, 255))
    histogram = cv2.calcHist(
        [hsv],
        [0, 1],
        saturation_mask,
        [24, 16],
        [0, 180, 0, 256],
    )
    histogram = cv2.normalize(histogram, histogram).flatten().astype(np.float32)
    return histogram


def spatial_color_descriptor(crop: np.ndarray | None) -> np.ndarray | None:
    if crop is None or crop.size == 0:
        return None
    hsv = cv2.cvtColor(cv2.resize(crop, (72, 72)), cv2.COLOR_BGR2HSV)
    features = []
    for row in range(3):
        for column in range(3):
            cell = hsv[row * 24 : (row + 1) * 24, column * 24 : (column + 1) * 24]
            features.extend(cell.mean(axis=(0, 1)) / np.array([180, 256, 256]))
            features.extend(cell.std(axis=(0, 1)) / np.array([180, 256, 256]))
    descriptor = np.asarray(features, dtype=np.float32)
    norm = np.linalg.norm(descriptor)
    return descriptor / norm if norm > 1e-8 else descriptor


def gradient_descriptor(crop: np.ndarray | None) -> np.ndarray | None:
    if crop is None or crop.size == 0:
        return None
    gray = cv2.cvtColor(cv2.resize(crop, (64, 64)), cv2.COLOR_BGR2GRAY)
    gradient_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gradient_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    magnitude, angle = cv2.cartToPolar(gradient_x, gradient_y, angleInDegrees=True)
    bins = np.floor(angle / 20.0).astype(np.int32) % 9
    features = []
    for row in range(4):
        for column in range(4):
            cell_bins = bins[row * 16 : (row + 1) * 16, column * 16 : (column + 1) * 16]
            cell_magnitude = magnitude[
                row * 16 : (row + 1) * 16,
                column * 16 : (column + 1) * 16,
            ]
            histogram = np.bincount(
                cell_bins.reshape(-1),
                weights=cell_magnitude.reshape(-1),
                minlength=9,
            )
            features.extend(histogram)
    descriptor = np.asarray(features, dtype=np.float32)
    norm = np.linalg.norm(descriptor)
    return descriptor / norm if norm > 1e-8 else descriptor


def dominant_color_name(crop: np.ndarray | None) -> str:
    if crop is None or crop.size == 0:
        return "unknown"
    hsv = cv2.cvtColor(cv2.resize(crop, (40, 40)), cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0].reshape(-1)
    saturation = hsv[:, :, 1].reshape(-1)
    value = hsv[:, :, 2].reshape(-1)
    valid = value > 35
    if not np.any(valid):
        return "black"

    mean_value = float(np.median(value[valid]))
    if mean_value < 65:
        return "black"
    colorful = valid & (saturation > 65) & (value > 50)
    if np.count_nonzero(colorful) < max(20, round(len(hue) * 0.05)):
        if mean_value > 190:
            return "white"
        return "gray"
    weights = (
        saturation[colorful].astype(np.float32)
        * np.sqrt(value[colorful].astype(np.float32))
    )
    histogram, edges = np.histogram(
        hue[colorful],
        bins=36,
        range=(0, 180),
        weights=weights,
    )
    dominant_hue = float((edges[np.argmax(histogram)] + 2.5) % 180)
    if dominant_hue < 10 or dominant_hue >= 170:
        return "red"
    if dominant_hue < 25:
        return "orange"
    if dominant_hue < 38:
        return "yellow"
    if dominant_hue < 85:
        return "green"
    if dominant_hue < 135:
        return "blue"
    if dominant_hue < 160:
        return "purple"
    return "red"


@dataclass
class RawBox:
    bbox: np.ndarray
    confidence: float
    class_name: str
    source: str


@dataclass
class Detection:
    bbox: np.ndarray
    confidence: float
    class_name: str
    hsv_hist: np.ndarray | None
    spatial_color: np.ndarray | None
    texture: np.ndarray | None
    rider_hist: np.ndarray | None = None
    rider_texture: np.ndarray | None = None
    rider_count: int = 0
    color_name: str = "unknown"


def normalize_class_name(name: str) -> str | None:
    name = name.lower()
    mapping = {
        "xbicycle": "bicycle",
        "heavy_vehicle": "truck",
        "auto": "car",
        "lcv": "truck",
        "multiaxle": "truck",
        "tractor": "truck",
    }
    name = mapping.get(name, name)
    return name if name in VEHICLE_CLASSES else None


class VehicleDetector:
    def __init__(
        self,
        vehicle_model: Path,
        context_model: Path,
        device: str,
        imgsz: int,
        confidence: float,
        tile_every: int,
        person_every: int,
    ) -> None:
        self.vehicle_model = YOLO(str(vehicle_model))
        self.context_model = YOLO(str(context_model))
        self.device = device
        self.imgsz = imgsz
        self.confidence = confidence
        self.tile_every = tile_every
        self.person_every = max(1, person_every)
        self.last_people: list[np.ndarray] = []
        self.call_count = 0

    def _infer_model(
        self,
        model: YOLO,
        frame: np.ndarray,
        source: str,
        confidence_scale: float = 1.0,
        offset: tuple[int, int] = (0, 0),
        imgsz: int | None = None,
    ) -> tuple[list[RawBox], list[np.ndarray]]:
        result = model.predict(
            frame,
            imgsz=imgsz or self.imgsz,
            conf=self.confidence,
            iou=0.55,
            device=self.device,
            verbose=False,
        )[0]
        vehicles = []
        people = []
        offset_x, offset_y = offset
        for box in result.boxes:
            confidence = float(box.conf[0]) * confidence_scale
            class_id = int(box.cls[0])
            original_name = result.names[class_id].lower()
            coordinates = box.xyxy[0].cpu().numpy().astype(np.float32)
            coordinates[[0, 2]] += offset_x
            coordinates[[1, 3]] += offset_y
            if original_name == "person":
                people.append(coordinates)
                continue
            class_name = normalize_class_name(original_name)
            if class_name:
                vehicles.append(
                    RawBox(coordinates, confidence, class_name, source)
                )
        return vehicles, people

    @staticmethod
    def _tiles(frame: np.ndarray) -> list[tuple[int, int, int, int]]:
        height, width = frame.shape[:2]
        overlap_x = round(width * 0.08)
        overlap_y = round(height * 0.08)
        center_x = width // 2
        center_y = height // 2
        return [
            (0, 0, center_x + overlap_x, center_y + overlap_y),
            (center_x - overlap_x, 0, width, center_y + overlap_y),
            (0, center_y - overlap_y, center_x + overlap_x, height),
            (center_x - overlap_x, center_y - overlap_y, width, height),
        ]

    @staticmethod
    def _merge_boxes(boxes: list[RawBox], shape: tuple[int, ...]) -> list[RawBox]:
        if not boxes:
            return []
        for box in boxes:
            box.bbox = clip_box(box.bbox, shape)
        boxes.sort(key=lambda item: item.confidence, reverse=True)
        kept: list[RawBox] = []
        for candidate in boxes:
            duplicate = False
            for existing in kept:
                overlap = box_iou(candidate.bbox, existing.bbox)
                containment = containment_overlap(candidate.bbox, existing.bbox)
                if overlap > 0.52 or containment > 0.82:
                    duplicate = True
                    # Primary vehicle model has better class labels than context model.
                    if (
                        candidate.source.startswith("primary")
                        and not existing.source.startswith("primary")
                    ):
                        existing.class_name = candidate.class_name
                    break
            if not duplicate:
                kept.append(candidate)
        return kept

    @staticmethod
    def _riders_for_vehicle(
        vehicle_box: np.ndarray,
        people: list[np.ndarray],
        frame_shape: tuple[int, ...],
    ) -> list[np.ndarray]:
        width = vehicle_box[2] - vehicle_box[0]
        height = vehicle_box[3] - vehicle_box[1]
        search = vehicle_box.copy()
        search[0] -= width * 0.30
        search[2] += width * 0.30
        search[1] -= height * 1.25
        search[3] += height * 0.12
        search = clip_box(search, frame_shape)
        associated = []
        for person in people:
            person_area = box_area(person)
            overlap = intersection_area(search, person) / max(person_area, 1.0)
            feet = np.array([(person[0] + person[2]) / 2, person[3]])
            feet_inside = (
                search[0] <= feet[0] <= search[2]
                and search[1] <= feet[1] <= search[3]
            )
            if overlap >= 0.28 or feet_inside:
                associated.append(person)
        return associated[:3]

    def detect(self, frame: np.ndarray, frame_number: int) -> list[Detection]:
        self.call_count += 1
        raw_boxes, _ = self._infer_model(
            self.vehicle_model,
            frame,
            "primary_full",
        )

        run_context = (
            (self.call_count - 1) % self.person_every == 0
            or not self.last_people
        )
        if run_context:
            context_boxes, people = self._infer_model(
                self.context_model,
                frame,
                "context",
                confidence_scale=0.88,
            )
            self.last_people = people
            raw_boxes.extend(context_boxes)
        people = self.last_people

        if self.tile_every > 0 and frame_number % self.tile_every == 0:
            for x1, y1, x2, y2 in self._tiles(frame):
                tile = frame[y1:y2, x1:x2]
                tile_boxes, _ = self._infer_model(
                    self.vehicle_model,
                    tile,
                    "primary_tile",
                    confidence_scale=0.95,
                    offset=(x1, y1),
                    imgsz=min(768, self.imgsz),
                )
                raw_boxes.extend(tile_boxes)

        merged = self._merge_boxes(raw_boxes, frame.shape)
        detections = []
        for raw in merged:
            if is_corner_sliver(
                raw.bbox,
                raw.confidence,
                frame.shape,
            ):
                continue
            crop = safe_crop(frame, raw.bbox)
            if crop is None:
                continue
            appearance_crop = appearance_region(crop, raw.class_name)
            riders = (
                self._riders_for_vehicle(raw.bbox, people, frame.shape)
                if raw.class_name in {"motorcycle", "bicycle"}
                else []
            )
            rider_crops = [
                safe_crop(frame, rider_box)
                for rider_box in riders
            ]
            rider_crops = [item for item in rider_crops if item is not None]
            rider_union = (
                cv2.resize(rider_crops[0], (64, 96))
                if rider_crops
                else None
            )
            detections.append(
                Detection(
                    bbox=raw.bbox,
                    confidence=raw.confidence,
                    class_name=raw.class_name,
                    hsv_hist=hsv_histogram(appearance_crop),
                    spatial_color=spatial_color_descriptor(appearance_crop),
                    texture=gradient_descriptor(appearance_crop),
                    rider_hist=hsv_histogram(rider_union),
                    rider_texture=gradient_descriptor(rider_union),
                    rider_count=len(riders),
                    color_name="unknown",
                )
            )
        return detections


@dataclass
class VehicleTrack:
    track_id: int
    bbox: np.ndarray
    class_name: str
    confidence: float
    frame_number: int
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4, dtype=np.float32))
    age: int = 1
    hits: int = 1
    missed: int = 0
    confirmed: bool = False
    hsv_hist: np.ndarray | None = None
    spatial_color: np.ndarray | None = None
    texture: np.ndarray | None = None
    rider_hist: np.ndarray | None = None
    rider_texture: np.ndarray | None = None
    rider_count: float = 0.0
    color_name: str = "unknown"
    class_votes: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    color_votes: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    trail: deque = field(default_factory=lambda: deque(maxlen=45))
    display_bbox: np.ndarray | None = None
    display_confidence: float = 0.0
    initial_observed_center: np.ndarray | None = None
    max_observed_displacement: float = 0.0
    max_rider_evidence: float = 0.0

    def __post_init__(self) -> None:
        self.display_bbox = self.bbox.copy()
        self.display_confidence = self.confidence
        self.initial_observed_center = box_center(self.bbox)
        self.max_rider_evidence = self.rider_count
        self.class_votes[self.class_name] += self.confidence
        self.trail.append(tuple(box_center(self.bbox).astype(int)))

    def predict(
        self,
        frame_shape: tuple[int, ...],
        optical_displacement: np.ndarray | None,
        freeze_motion: bool = False,
    ) -> None:
        previous_box = self.bbox.copy()
        motion = (
            np.zeros(4, dtype=np.float32)
            if freeze_motion
            else self.velocity.copy()
        )

        if optical_displacement is not None and not freeze_motion:
            motion[[0, 2]] = (
                0.35 * motion[[0, 2]] + 0.65 * optical_displacement[0]
            )
            motion[[1, 3]] = (
                0.35 * motion[[1, 3]] + 0.65 * optical_displacement[1]
            )

        self.bbox = clip_box(previous_box + motion, frame_shape)
        displacement = self.bbox - previous_box
        if self.display_bbox is None:
            self.display_bbox = self.bbox.copy()
        else:
            self.display_bbox = clip_box(
                self.display_bbox + displacement,
                frame_shape,
            )
        self.velocity = 0.75 * self.velocity + 0.25 * motion
        self.age += 1
        self.missed += 1
        self.trail.append(tuple(box_center(self.bbox).astype(int)))

    def update(self, detection: Detection, frame_number: int) -> None:
        predicted = self.bbox.copy()
        measured = detection.bbox
        measured_center = box_center(measured)
        if self.initial_observed_center is None:
            self.initial_observed_center = measured_center.copy()
        self.max_observed_displacement = max(
            self.max_observed_displacement,
            float(np.linalg.norm(measured_center - self.initial_observed_center)),
        )
        self.max_rider_evidence = max(
            self.max_rider_evidence,
            float(detection.rider_count),
        )
        delta = measured - predicted
        self.velocity = 0.65 * self.velocity + 0.35 * delta
        self.bbox = 0.20 * predicted + 0.80 * measured
        self.confidence = detection.confidence
        self.display_confidence = (
            0.88 * self.display_confidence + 0.12 * detection.confidence
        )
        if self.display_bbox is None:
            self.display_bbox = self.bbox.copy()
        else:
            visual_iou = box_iou(self.display_bbox, self.bbox)
            correction = 0.62 if visual_iou < 0.20 else 0.34
            self.display_bbox = (
                (1.0 - correction) * self.display_bbox
                + correction * self.bbox
            )
        self.frame_number = frame_number
        self.hits += 1
        self.missed = 0
        self.confirmed = self.confirmed or self.hits >= 3
        self.class_votes[detection.class_name] += detection.confidence
        self.class_name = max(self.class_votes, key=self.class_votes.get)
        self.hsv_hist = ema_vector(self.hsv_hist, detection.hsv_hist, 0.16)
        self.spatial_color = ema_vector(
            self.spatial_color,
            detection.spatial_color,
            0.14,
        )
        self.texture = ema_vector(self.texture, detection.texture, 0.12)
        self.rider_hist = ema_vector(self.rider_hist, detection.rider_hist, 0.12)
        self.rider_texture = ema_vector(
            self.rider_texture,
            detection.rider_texture,
            0.10,
        )
        self.rider_count = 0.80 * self.rider_count + 0.20 * detection.rider_count
        self.trail[-1] = tuple(box_center(self.bbox).astype(int))


class MultiFeatureTracker:
    def __init__(
        self,
        high_threshold: float = 0.34,
        low_threshold: float = 0.12,
        max_age: int = 90,
    ) -> None:
        self.high_threshold = high_threshold
        self.low_threshold = low_threshold
        self.max_age = max_age
        self.next_id = 1
        self.tracks: dict[int, VehicleTrack] = {}

    def _optical_displacements(
        self,
        previous_gray: np.ndarray | None,
        current_gray: np.ndarray,
    ) -> dict[int, np.ndarray]:
        if previous_gray is None or not self.tracks:
            return {}

        all_points = []
        owners = []
        for track_id, track in self.tracks.items():
            if track.missed > 8:
                continue
            x1, y1, x2, y2 = np.round(
                clip_box(track.bbox, previous_gray.shape)
            ).astype(int)
            if x2 - x1 < 12 or y2 - y1 < 12:
                continue
            roi = previous_gray[y1:y2, x1:x2]
            points = cv2.goodFeaturesToTrack(
                roi,
                maxCorners=24,
                qualityLevel=0.025,
                minDistance=5,
                blockSize=5,
            )
            if points is None or len(points) < 4:
                continue
            points[:, 0, 0] += x1
            points[:, 0, 1] += y1
            all_points.append(points)
            owners.extend([track_id] * len(points))

        if not all_points:
            return {}
        previous_points = np.concatenate(all_points, axis=0).astype(np.float32)
        moved_points, status, _ = cv2.calcOpticalFlowPyrLK(
            previous_gray,
            current_gray,
            previous_points,
            None,
            winSize=(21, 21),
            maxLevel=3,
            criteria=(
                cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
                20,
                0.03,
            ),
        )
        if moved_points is None:
            return {}

        grouped: dict[int, list[np.ndarray]] = defaultdict(list)
        valid = status.reshape(-1) == 1
        displacements = (
            moved_points.reshape(-1, 2)
            - previous_points.reshape(-1, 2)
        )
        for owner, displacement, is_valid in zip(owners, displacements, valid):
            if is_valid:
                grouped[owner].append(displacement)

        output = {}
        for track_id, values in grouped.items():
            if len(values) < 4:
                continue
            displacement = np.median(np.asarray(values), axis=0)
            track = self.tracks[track_id]
            max_motion = max(
                track.bbox[2] - track.bbox[0],
                track.bbox[3] - track.bbox[1],
            )
            if np.linalg.norm(displacement) < max_motion:
                output[track_id] = displacement.astype(np.float32)
        return output

    @staticmethod
    def _class_penalty(track: VehicleTrack, detection: Detection) -> float:
        if track.class_name == detection.class_name:
            return 0.0
        if CLASS_GROUPS.get(track.class_name) == CLASS_GROUPS.get(detection.class_name):
            return 0.12
        return 0.55

    def _matching_cost(
        self,
        track: VehicleTrack,
        detection: Detection,
        low_confidence_stage: bool,
    ) -> float:
        iou = box_iou(track.bbox, detection.bbox)
        containment = containment_overlap(track.bbox, detection.bbox)
        geometry_overlap = max(iou, containment * 0.82)
        track_center = box_center(track.bbox)
        detection_center = box_center(detection.bbox)
        scale = max(
            math.sqrt(box_area(track.bbox)),
            math.sqrt(box_area(detection.bbox)),
            1.0,
        )
        center_distance = float(
            np.linalg.norm(track_center - detection_center) / scale
        )
        area_ratio = max(
            box_area(track.bbox),
            box_area(detection.bbox),
        ) / max(min(box_area(track.bbox), box_area(detection.bbox)), 1.0)
        size_distance = min(abs(math.log(area_ratio)), 2.0) / 2.0
        track_aspect = max(
            (track.bbox[2] - track.bbox[0])
            / max(track.bbox[3] - track.bbox[1], 1.0),
            0.05,
        )
        detection_aspect = max(
            (detection.bbox[2] - detection.bbox[0])
            / max(detection.bbox[3] - detection.bbox[1], 1.0),
            0.05,
        )
        aspect_change = max(
            track_aspect / detection_aspect,
            detection_aspect / track_aspect,
        )

        color_distance = histogram_distance(track.hsv_hist, detection.hsv_hist)
        spatial_distance = cosine_distance(
            track.spatial_color,
            detection.spatial_color,
        )
        texture_distance = cosine_distance(track.texture, detection.texture)
        appearance_distance = (
            0.50 * color_distance
            + 0.28 * spatial_distance
            + 0.22 * texture_distance
        )

        rider_distance = 0.5
        if track.class_name in {"motorcycle", "bicycle"}:
            rider_distance = (
                0.55 * histogram_distance(track.rider_hist, detection.rider_hist)
                + 0.35
                * cosine_distance(track.rider_texture, detection.rider_texture)
                + 0.10
                * min(abs(track.rider_count - detection.rider_count), 2.0)
                / 2.0
            )

        same_group = CLASS_GROUPS.get(track.class_name) == CLASS_GROUPS.get(
            detection.class_name
        )
        if (
            track.confirmed
            and track.missed <= 20
            and geometry_overlap < 0.12
            and center_distance > 0.65
        ):
            return 1e6
        if (
            track.confirmed
            and track.missed <= 20
            and aspect_change > 2.20
            and geometry_overlap < 0.48
        ):
            return 1e6
        if not same_group:
            # A severely cropped border vehicle is occasionally assigned a
            # two-wheel label. Accept that label only when the measured box is
            # essentially the same object; otherwise never let a passing
            # motorcycle hijack an established car track.
            same_physical_box = (
                geometry_overlap >= 0.58
                and center_distance <= 0.42
            )
            if same_physical_box:
                class_penalty = 0.08
            elif track.confirmed and track.hits >= 3:
                return 1e6
            else:
                class_penalty = 0.55
        else:
            class_penalty = self._class_penalty(track, detection)

        # Gating still permits a small fragment when it is inside the prediction.
        if (
            geometry_overlap < 0.04
            and center_distance > 1.65 + min(track.missed * 0.08, 0.7)
        ):
            return 1e6
        if appearance_distance > 0.78 and geometry_overlap < 0.18:
            return 1e6

        if low_confidence_stage:
            return (
                0.60 * (1.0 - geometry_overlap)
                + 0.24 * min(center_distance, 2.0) / 2.0
                + 0.10 * size_distance
                + 0.06 * appearance_distance
                + class_penalty
            )
        return (
            0.30 * (1.0 - geometry_overlap)
            + 0.16 * min(center_distance, 2.0) / 2.0
            + 0.08 * size_distance
            + 0.28 * appearance_distance
            + 0.10 * rider_distance
            + 0.08 * min(track.missed / max(self.max_age, 1), 1.0)
            + class_penalty
        )

    def _assign(
        self,
        track_ids: list[int],
        detections: list[Detection],
        low_confidence_stage: bool,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not track_ids or not detections:
            return [], list(range(len(track_ids))), list(range(len(detections)))
        costs = np.full((len(track_ids), len(detections)), 1e6, dtype=np.float32)
        for row, track_id in enumerate(track_ids):
            for column, detection in enumerate(detections):
                costs[row, column] = self._matching_cost(
                    self.tracks[track_id],
                    detection,
                    low_confidence_stage,
                )
        rows, columns = linear_sum_assignment(costs)
        threshold = 0.90 if low_confidence_stage else 0.82
        matches = []
        matched_rows = set()
        matched_columns = set()
        for row, column in zip(rows, columns):
            if costs[row, column] <= threshold:
                matches.append((row, column))
                matched_rows.add(row)
                matched_columns.add(column)
        unmatched_tracks = [
            index for index in range(len(track_ids)) if index not in matched_rows
        ]
        unmatched_detections = [
            index
            for index in range(len(detections))
            if index not in matched_columns
        ]
        return matches, unmatched_tracks, unmatched_detections

    @staticmethod
    def _is_stationary_border_anchor(
        track: VehicleTrack,
        frame_shape: tuple[int, ...],
    ) -> bool:
        if not track.confirmed or track.hits < 12 or track.missed > 20:
            return False
        height, width = frame_shape[:2]
        margin_x = width * 0.025
        margin_y = height * 0.025
        x1, y1, x2, y2 = track.bbox
        touches_border = (
            x1 <= margin_x
            or y1 <= margin_y
            or x2 >= width - margin_x
            or y2 >= height - margin_y
        )
        center_velocity = np.array(
            [
                (track.velocity[0] + track.velocity[2]) / 2.0,
                (track.velocity[1] + track.velocity[3]) / 2.0,
            ],
            dtype=np.float32,
        )
        size_velocity = np.array(
            [
                track.velocity[2] - track.velocity[0],
                track.velocity[3] - track.velocity[1],
            ],
            dtype=np.float32,
        )
        recent_trail = np.asarray(list(track.trail)[-12:], dtype=np.float32)
        stable_history = False
        if len(recent_trail) >= 8:
            scale = max(math.sqrt(box_area(track.bbox)), 1.0)
            net_motion = float(
                np.linalg.norm(recent_trail[-1] - recent_trail[0])
            )
            step_motion = np.linalg.norm(
                np.diff(recent_trail, axis=0),
                axis=1,
            )
            stable_history = (
                net_motion <= max(8.0, scale * 0.12)
                and float(np.median(step_motion))
                <= max(2.5, scale * 0.035)
            )
        return (
            touches_border
            and (
                stable_history
                or (
                    np.linalg.norm(center_velocity) <= 2.8
                    and np.linalg.norm(size_velocity) <= 3.5
                )
            )
        )

    def _assign_border_anchors(
        self,
        track_ids: list[int],
        detections: list[Detection],
        frame_shape: tuple[int, ...],
    ) -> list[tuple[int, int]]:
        anchor_ids = [
            track_id
            for track_id in track_ids
            if self._is_stationary_border_anchor(
                self.tracks[track_id],
                frame_shape,
            )
        ]
        if not anchor_ids or not detections:
            return []

        height, width = frame_shape[:2]
        costs = np.full(
            (len(anchor_ids), len(detections)),
            1e6,
            dtype=np.float32,
        )
        for row, track_id in enumerate(anchor_ids):
            track = self.tracks[track_id]
            x1, y1, x2, y2 = track.bbox
            for column, detection in enumerate(detections):
                iou = box_iou(track.bbox, detection.bbox)
                containment = containment_overlap(
                    track.bbox,
                    detection.bbox,
                )
                geometry = max(iou, containment * 0.90)
                scale = max(
                    math.sqrt(box_area(track.bbox)),
                    math.sqrt(box_area(detection.bbox)),
                    1.0,
                )
                center_distance = float(
                    np.linalg.norm(
                        box_center(track.bbox)
                        - box_center(detection.bbox)
                    )
                    / scale
                )
                if geometry < 0.34 or center_distance > 0.68:
                    continue
                same_group = (
                    CLASS_GROUPS.get(track.class_name)
                    == CLASS_GROUPS.get(detection.class_name)
                )
                if not same_group:
                    track_width = max(1.0, float(x2 - x1))
                    track_height = max(1.0, float(y2 - y1))
                    detection_box = detection.bbox
                    touches_vertical = (
                        x1 <= width * 0.025
                        or x2 >= width - width * 0.025
                    )
                    touches_horizontal = (
                        y1 <= height * 0.025
                        or y2 >= height - height * 0.025
                    )
                    vertical_shape_stable = (
                        abs(detection_box[1] - y1) / track_height <= 0.13
                        and abs(detection_box[3] - y2) / track_height <= 0.16
                    )
                    horizontal_shape_stable = (
                        abs(detection_box[0] - x1) / track_width <= 0.13
                        and abs(detection_box[2] - x2) / track_width <= 0.16
                    )
                    if (
                        touches_vertical
                        and not vertical_shape_stable
                    ) or (
                        touches_horizontal
                        and not horizontal_shape_stable
                    ):
                        continue
                    if geometry < 0.68 or center_distance > 0.30:
                        continue
                appearance = (
                    0.58
                    * histogram_distance(
                        track.hsv_hist,
                        detection.hsv_hist,
                    )
                    + 0.24
                    * cosine_distance(
                        track.spatial_color,
                        detection.spatial_color,
                    )
                    + 0.18
                    * cosine_distance(track.texture, detection.texture)
                )
                group_penalty = (
                    0.0
                    if same_group
                    else 0.06
                )
                costs[row, column] = (
                    0.72 * (1.0 - geometry)
                    + 0.18 * min(center_distance, 1.0)
                    + 0.10 * appearance
                    + group_penalty
                )

        rows, columns = linear_sum_assignment(costs)
        return [
            (anchor_ids[row], column)
            for row, column in zip(rows, columns)
            if costs[row, column] <= 0.64
        ]

    def _reid_cost(
        self,
        track: VehicleTrack,
        detection: Detection,
    ) -> float:
        if CLASS_GROUPS.get(track.class_name) != CLASS_GROUPS.get(
            detection.class_name
        ):
            return 1e6

        color_distance = histogram_distance(track.hsv_hist, detection.hsv_hist)
        spatial_distance = cosine_distance(
            track.spatial_color,
            detection.spatial_color,
        )
        texture_distance = cosine_distance(track.texture, detection.texture)
        appearance_distance = (
            0.52 * color_distance
            + 0.26 * spatial_distance
            + 0.22 * texture_distance
        )
        rider_distance = 0.5
        if track.class_name in {"motorcycle", "bicycle"}:
            rider_distance = (
                0.60 * histogram_distance(track.rider_hist, detection.rider_hist)
                + 0.40
                * cosine_distance(track.rider_texture, detection.rider_texture)
            )

        maximum_appearance = 0.56
        if appearance_distance > maximum_appearance:
            return 1e6

        scale = max(
            math.sqrt(box_area(track.bbox)),
            math.sqrt(box_area(detection.bbox)),
            1.0,
        )
        center_distance = float(
            np.linalg.norm(box_center(track.bbox) - box_center(detection.bbox))
            / scale
        )
        # A lost track may move farther as time passes, but it cannot teleport
        # across most of the frame. The old fixed limit of 8.0 allowed an
        # off-screen motorcycle to take over another vehicle after 20 frames.
        maximum_center_distance = min(
            4.0,
            1.35 + 0.075 * track.missed,
        )
        if center_distance > maximum_center_distance:
            return 1e6
        class_penalty = self._class_penalty(track, detection)
        return (
            0.68 * appearance_distance
            + 0.14 * rider_distance
            + 0.08 * min(center_distance / 8.0, 1.0)
            + 0.10 * min(track.missed / self.max_age, 1.0)
            + class_penalty
        )

    def _assign_reid(
        self,
        track_ids: list[int],
        detections: list[Detection],
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not track_ids or not detections:
            return [], list(range(len(track_ids))), list(range(len(detections)))
        costs = np.full((len(track_ids), len(detections)), 1e6, dtype=np.float32)
        for row, track_id in enumerate(track_ids):
            for column, detection in enumerate(detections):
                costs[row, column] = self._reid_cost(
                    self.tracks[track_id],
                    detection,
                )
        rows, columns = linear_sum_assignment(costs)
        matches = []
        matched_rows = set()
        matched_columns = set()
        for row, column in zip(rows, columns):
            if costs[row, column] <= 0.58:
                matches.append((row, column))
                matched_rows.add(row)
                matched_columns.add(column)
        return (
            matches,
            [index for index in range(len(track_ids)) if index not in matched_rows],
            [
                index
                for index in range(len(detections))
                if index not in matched_columns
            ],
        )

    @staticmethod
    def _is_corner_sliver(
        detection: Detection,
        frame_shape: tuple[int, ...],
    ) -> bool:
        return is_corner_sliver(
            detection.bbox,
            detection.confidence,
            frame_shape,
        )

    @classmethod
    def _can_start_track(
        cls,
        detection: Detection,
        frame_shape: tuple[int, ...],
        low_confidence: bool,
    ) -> bool:
        if cls._is_corner_sliver(detection, frame_shape):
            return False
        if not low_confidence:
            return True
        if detection.confidence < 0.20:
            return False

        height, width = frame_shape[:2]
        x1, y1, x2, y2 = detection.bbox
        margin_x = width * 0.025
        margin_y = height * 0.025
        touches_border = (
            x1 <= margin_x
            or y1 <= margin_y
            or x2 >= width - margin_x
            or y2 >= height - margin_y
        )
        sufficiently_large = box_area(detection.bbox) >= width * height * 0.002
        return touches_border or sufficiently_large

    def _create_track(self, detection: Detection, frame_number: int) -> None:
        track = VehicleTrack(
            track_id=self.next_id,
            bbox=detection.bbox.copy(),
            class_name=detection.class_name,
            confidence=detection.confidence,
            frame_number=frame_number,
            hsv_hist=detection.hsv_hist,
            spatial_color=detection.spatial_color,
            texture=detection.texture,
            rider_hist=detection.rider_hist,
            rider_texture=detection.rider_texture,
            rider_count=float(detection.rider_count),
            color_name=detection.color_name,
        )
        self.tracks[self.next_id] = track
        self.next_id += 1

    @staticmethod
    def _track_appearance_distance(
        first: VehicleTrack,
        second: VehicleTrack,
    ) -> float:
        distance = (
            0.52 * histogram_distance(first.hsv_hist, second.hsv_hist)
            + 0.27
            * cosine_distance(first.spatial_color, second.spatial_color)
            + 0.21 * cosine_distance(first.texture, second.texture)
        )
        if first.class_name in {"motorcycle", "bicycle"}:
            rider_distance = (
                0.60
                * histogram_distance(first.rider_hist, second.rider_hist)
                + 0.40
                * cosine_distance(
                    first.rider_texture,
                    second.rider_texture,
                )
            )
            distance = 0.78 * distance + 0.22 * rider_distance
        return distance

    @staticmethod
    def _merge_track_state(
        survivor: VehicleTrack,
        duplicate: VehicleTrack,
    ) -> None:
        if duplicate.missed < survivor.missed:
            survivor.bbox = duplicate.bbox.copy()
            survivor.velocity = duplicate.velocity.copy()
            survivor.confidence = duplicate.confidence
            survivor.display_bbox = (
                duplicate.display_bbox.copy()
                if duplicate.display_bbox is not None
                else duplicate.bbox.copy()
            )
            survivor.display_confidence = duplicate.display_confidence
            survivor.frame_number = duplicate.frame_number
            survivor.missed = duplicate.missed

        survivor.age = max(survivor.age, duplicate.age)
        survivor.hits = max(survivor.hits, duplicate.hits)
        survivor.confirmed = survivor.confirmed or duplicate.confirmed
        for class_name, weight in duplicate.class_votes.items():
            survivor.class_votes[class_name] += weight
        survivor.class_name = max(survivor.class_votes, key=survivor.class_votes.get)


        survivor.hsv_hist = ema_vector(
            survivor.hsv_hist,
            duplicate.hsv_hist,
            0.20,
        )
        survivor.spatial_color = ema_vector(
            survivor.spatial_color,
            duplicate.spatial_color,
            0.18,
        )
        survivor.texture = ema_vector(
            survivor.texture,
            duplicate.texture,
            0.16,
        )
        survivor.rider_hist = ema_vector(
            survivor.rider_hist,
            duplicate.rider_hist,
            0.16,
        )
        survivor.rider_texture = ema_vector(
            survivor.rider_texture,
            duplicate.rider_texture,
            0.14,
        )
        survivor.rider_count = max(
            survivor.rider_count,
            duplicate.rider_count,
        )
        if survivor.initial_observed_center is None:
            survivor.initial_observed_center = (
                duplicate.initial_observed_center.copy()
                if duplicate.initial_observed_center is not None
                else box_center(duplicate.bbox)
            )
        origin_distance = 0.0
        if duplicate.initial_observed_center is not None:
            origin_distance = float(
                np.linalg.norm(
                    duplicate.initial_observed_center
                    - survivor.initial_observed_center
                )
            )
        survivor.max_observed_displacement = max(
            survivor.max_observed_displacement,
            duplicate.max_observed_displacement,
            origin_distance,
        )
        survivor.max_rider_evidence = max(
            survivor.max_rider_evidence,
            duplicate.max_rider_evidence,
        )
        survivor.trail[-1] = tuple(box_center(survivor.bbox).astype(int))

    def _merge_duplicate_tracks(self) -> None:
        track_ids = sorted(self.tracks)
        removed: set[int] = set()
        for index, first_id in enumerate(track_ids):
            if first_id in removed:
                continue
            for second_id in track_ids[index + 1 :]:
                if second_id in removed:
                    continue
                first = self.tracks[first_id]
                second = self.tracks[second_id]
                if CLASS_GROUPS.get(first.class_name) != CLASS_GROUPS.get(
                    second.class_name
                ):
                    continue

                iou = box_iou(first.bbox, second.bbox)
                containment = containment_overlap(first.bbox, second.bbox)
                if iou < 0.56 and containment < 0.82:
                    continue

                larger_scale = max(
                    math.sqrt(max(box_area(first.bbox), box_area(second.bbox))),
                    1.0,
                )
                center_distance = float(
                    np.linalg.norm(
                        box_center(first.bbox) - box_center(second.bbox)
                    )
                    / larger_scale
                )
                if center_distance > 0.48:
                    continue

                appearance_distance = self._track_appearance_distance(
                    first,
                    second,
                )
                if appearance_distance > 0.48 and iou < 0.76:
                    continue

                # Two established tracks that started far apart are different
                # vehicles even if their boxes overlap during an occlusion.
                if (
                    first.confirmed
                    and second.confirmed
                    and first.hits >= 8
                    and second.hits >= 8
                    and first.initial_observed_center is not None
                    and second.initial_observed_center is not None
                ):
                    origin_scale = max(
                        math.sqrt(box_area(first.bbox)),
                        math.sqrt(box_area(second.bbox)),
                        1.0,
                    )
                    origin_distance = float(
                        np.linalg.norm(
                            first.initial_observed_center
                            - second.initial_observed_center
                        )
                        / origin_scale
                    )
                    if origin_distance > 1.25:
                        continue

                survivor, duplicate = max(
                    (first, second),
                    key=lambda track: (
                        track.confirmed,
                        track.hits,
                        track.age,
                        -track.track_id,
                    ),
                ), min(
                    (first, second),
                    key=lambda track: (
                        track.confirmed,
                        track.hits,
                        track.age,
                        -track.track_id,
                    ),
                )
                self._merge_track_state(survivor, duplicate)
                removed.add(duplicate.track_id)
                if duplicate.track_id == first_id:
                    first_id = survivor.track_id
                    first = survivor

        for track_id in removed:
            self.tracks.pop(track_id, None)

    @staticmethod
    def _is_unverified_static_bicycle(track: VehicleTrack) -> bool:
        if track.class_name != "bicycle":
            return False
        if track.max_rider_evidence >= 1.0:
            return False

        width = max(1.0, float(track.bbox[2] - track.bbox[0]))
        height = max(1.0, float(track.bbox[3] - track.bbox[1]))
        diagonal = math.hypot(width, height)
        required_motion = float(np.clip(diagonal * 0.14, 10.0, 24.0))
        return track.max_observed_displacement < required_motion

    def update(
        self,
        detections: list[Detection],
        frame_number: int,
        frame_shape: tuple[int, ...],
        previous_gray: np.ndarray | None,
        current_gray: np.ndarray,
    ) -> list[VehicleTrack]:
        optical_displacements = self._optical_displacements(
            previous_gray,
            current_gray,
        )
        for track_id, track in self.tracks.items():
            stationary_anchor = self._is_stationary_border_anchor(
                track,
                frame_shape,
            )
            track.predict(
                frame_shape,
                (
                    None
                    if stationary_anchor
                    else optical_displacements.get(track_id)
                ),
                freeze_motion=stationary_anchor,
            )

        high = [
            detection
            for detection in detections
            if detection.confidence >= self.high_threshold
        ]
        low = [
            detection
            for detection in detections
            if self.low_threshold <= detection.confidence < self.high_threshold
        ]
        active_ids = list(self.tracks)
        anchor_matches = self._assign_border_anchors(
            active_ids,
            high,
            frame_shape,
        )
        matched_track_ids = set()
        matched_high_indices = set()
        for track_id, detection_index in anchor_matches:
            self.tracks[track_id].update(
                high[detection_index],
                frame_number,
            )
            matched_track_ids.add(track_id)
            matched_high_indices.add(detection_index)

        normal_track_ids = [
            track_id
            for track_id in active_ids
            if track_id not in matched_track_ids
        ]
        normal_high_indices = [
            index
            for index in range(len(high))
            if index not in matched_high_indices
        ]
        normal_high = [high[index] for index in normal_high_indices]
        matches, unmatched_track_rows, unmatched_high_rows = self._assign(
            normal_track_ids,
            normal_high,
            low_confidence_stage=False,
        )
        for track_row, detection_index in matches:
            track_id = normal_track_ids[track_row]
            original_detection_index = normal_high_indices[detection_index]
            self.tracks[track_id].update(
                high[original_detection_index],
                frame_number,
            )
            matched_track_ids.add(track_id)

        remaining_track_ids = [
            normal_track_ids[index]
            for index in unmatched_track_rows
        ]
        unmatched_high = [
            normal_high_indices[index]
            for index in unmatched_high_rows
        ]
        unmatched_high_detections = [
            high[index]
            for index in unmatched_high
        ]
        reid_track_ids = [
            track_id
            for track_id in remaining_track_ids
            if self.tracks[track_id].missed >= 3
        ]
        reid_matches, _, unmatched_reid_detections = self._assign_reid(
            reid_track_ids,
            unmatched_high_detections,
        )
        reidentified_track_ids = set()
        for track_row, detection_index in reid_matches:
            track_id = reid_track_ids[track_row]
            self.tracks[track_id].update(
                unmatched_high_detections[detection_index],
                frame_number,
            )
            matched_track_ids.add(track_id)
            reidentified_track_ids.add(track_id)

        remaining_track_ids = [
            track_id
            for track_id in remaining_track_ids
            if track_id not in reidentified_track_ids
        ]
        unmatched_high = [
            unmatched_high[index]
            for index in unmatched_reid_detections
        ]
        low_matches, _, unmatched_low = self._assign(
            remaining_track_ids,
            low,
            low_confidence_stage=True,
        )
        for track_row, detection_index in low_matches:
            track_id = remaining_track_ids[track_row]
            self.tracks[track_id].update(low[detection_index], frame_number)
            matched_track_ids.add(track_id)

        for detection_index in unmatched_high:
            detection = high[detection_index]
            if self._can_start_track(
                detection,
                frame_shape,
                low_confidence=False,
            ):
                self._create_track(detection, frame_number)
        for detection_index in unmatched_low:
            detection = low[detection_index]
            if self._can_start_track(
                detection,
                frame_shape,
                low_confidence=True,
            ):
                self._create_track(detection, frame_number)

        self._merge_duplicate_tracks()
        expired = [
            track_id
            for track_id, track in self.tracks.items()
            if track.missed > self.max_age
            or box_area(track.bbox) < 20
        ]
        for track_id in expired:
            del self.tracks[track_id]

        return [
            track
            for track in self.tracks.values()
            if (
                track.confirmed
                and track.missed <= 12
                and not self._is_unverified_static_bicycle(track)
            )
        ]


# Mỗi loại phương tiện sẽ có một màu cố định để dễ phân biệt
CLASS_COLORS = {
    "car": (70, 220, 70),        # Xanh lá
    "motorcycle": (0, 210, 255), # Vàng cam
    "bicycle": (255, 190, 40),   # Xanh dương nhạt
    "bus": (255, 80, 180),       # Hồng tím
    "truck": (80, 120, 255),     # Đỏ cam
}
DEFAULT_COLOR = (200, 200, 200)  # Xám cho loại không xác định


def class_color(class_name: str) -> tuple[int, int, int]:
    return CLASS_COLORS.get(class_name, DEFAULT_COLOR)


def draw_tracks(
    frame: np.ndarray,
    tracks: list[VehicleTrack],
    plate_texts: dict[int, str] | None = None,
) -> np.ndarray:
    output = frame.copy()
    plate_texts = plate_texts or {}
    font_scale = max(0.5, min(0.9, frame.shape[1] / 2000))
    thickness = max(2, round(frame.shape[1] / 1200))
    for track in tracks:
        visual_box = (
            track.display_bbox
            if track.display_bbox is not None
            else track.bbox
        )
        x1, y1, x2, y2 = np.round(
            clip_box(visual_box, frame.shape)
        ).astype(int)
        color = class_color(track.class_name)
        cv2.rectangle(output, (x1, y1), (x2, y2), color, thickness)

        label = (
            f"ID {track.track_id} | {track.class_name} | "
            f"{track.display_confidence:.2f}"
        )
        plate_text = plate_texts.get(track.track_id)
        if plate_text:
            label += f" | {plate_text}"
        (text_width, text_height), baseline = cv2.getTextSize(
            label,
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            thickness,
        )
        label_y = max(text_height + 6, y1)
        cv2.rectangle(
            output,
            (x1, label_y - text_height - 6),
            (min(frame.shape[1] - 1, x1 + text_width + 8), label_y + baseline),
            color,
            -1,
        )
        cv2.putText(
            output,
            label,
            (x1 + 4, label_y - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (15, 15, 15),
            thickness,
            cv2.LINE_AA,
        )
        trail = list(track.trail)
        for index in range(1, len(trail)):
            alpha = index / len(trail)
            trail_color = tuple(int(channel * alpha) for channel in color)
            cv2.line(
                output,
                trail[index - 1],
                trail[index],
                trail_color,
                max(1, thickness - 1),
            )
    return output


def mode_settings(mode: str) -> dict:
    if mode == "accurate":
        return {
            "imgsz": 960,
            "tile_every": 5,
            "person_every": 1,
            "detect_every": 1,
        }
    if mode == "fast":
        return {
            "imgsz": 640,
            "tile_every": 0,
            "person_every": 2,
            "detect_every": 3,
        }
    return {
        "imgsz": 768,
        "tile_every": 0,
        "person_every": 2,
        "detect_every": 2,
    }

