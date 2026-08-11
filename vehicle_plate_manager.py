from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from intel_lpr import (
    DEFAULT_DETECTOR,
    DEFAULT_DICTIONARY,
    DEFAULT_OCR,
    IntelLicensePlateRecognizer,
    PlateResult,
    compact_plate_text,
    expand_bbox,
    plate_text_quality,
    preview_quality,
)
from vehicle_tracker import (
    DEFAULT_CONTEXT_MODEL,
    DEFAULT_VEHICLE_MODEL,
    MultiFeatureTracker,
    VehicleDetector,
    VehicleTrack,
    box_area,
    box_iou,
    clip_box,
    draw_tracks,
    mode_settings,
)


ROOT = Path(__file__).resolve().parent

PLATE_VEHICLE_CLASSES = {"car", "motorcycle", "bus", "truck"}


def is_legacy_motorcycle_text(text: str) -> bool:
    prefix = text.split("-", 1)[0]
    return len(prefix) == 4 and len(compact_plate_text(text)) == 8


@dataclass
class PlateObservation:
    vehicle_id: int
    vehicle_class: str
    vehicle_bbox: np.ndarray
    global_bbox: np.ndarray
    relative_bbox: np.ndarray
    result: PlateResult
    score: float


@dataclass
class VehiclePlateState:
    vehicle_id: int
    vehicle_class: str
    last_vehicle_frame: int
    last_plate_frame: int = -1
    relative_bbox: np.ndarray | None = None
    best_preview: np.ndarray | None = None
    best_preview_score: float = -1.0
    stable_text: str = ""
    stable_confidence: float = 0.0
    stable_observations: int = 0
    verified: bool = False
    temporal_scores: dict[str, float] = field(
        default_factory=lambda: defaultdict(float)
    )
    temporal_counts: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    last_fusion_observations: int = 0
    detection_confidence: float = 0.0
    text_scores: dict[str, float] = field(
        default_factory=lambda: defaultdict(float)
    )
    text_confidences: dict[str, list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    format_length_counts: dict[int, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    legacy_format_observations: int = 0
    province_counts: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    legacy_prefix_counts: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    recent_crops: deque[np.ndarray] = field(
        default_factory=lambda: deque(maxlen=13)
    )
    crop_observations: int = 0
    burst_mode: bool = False

    def _same_plate_family(self, text: str) -> bool:
        if not self.stable_text or not text:
            return not self.stable_text
        stable = compact_plate_text(self.stable_text)
        candidate = compact_plate_text(text)
        if len(stable) != len(candidate):
            return False
        differences = sum(
            first != second
            for first, second in zip(stable, candidate)
        )
        return differences <= 3

    def update(
        self,
        observation: PlateObservation,
        frame_number: int,
    ) -> bool:
        result = observation.result
        self.vehicle_class = observation.vehicle_class
        self.last_vehicle_frame = frame_number
        self.last_plate_frame = frame_number
        self.detection_confidence = (
            0.75 * self.detection_confidence
            + 0.25 * result.detection_confidence
            if self.detection_confidence > 0
            else result.detection_confidence
        )

        text_conflict = bool(
            self.stable_text
            and result.text
            and result.text != self.stable_text
            and self.stable_observations >= 2
        )
        position_consistent = (
            self.relative_bbox is None
            or box_iou(
                self.relative_bbox,
                observation.relative_bbox,
            )
            >= 0.12
        )
        update_visual_identity = not text_conflict and position_consistent

        if update_visual_identity:
            if self.relative_bbox is None:
                self.relative_bbox = observation.relative_bbox.copy()
            else:
                self.relative_bbox = (
                    0.68 * self.relative_bbox
                    + 0.32 * observation.relative_bbox
                )

        quality = preview_quality(
            result.enhanced_crop,
            result.ocr_confidence,
        )
        if (
            update_visual_identity
            and
            result.enhanced_crop is not None
            and result.enhanced_crop.size > 0
            and (
                self.best_preview is None
                or quality > self.best_preview_score * 1.20
            )
        ):
            self.best_preview = result.enhanced_crop.copy()
            self.best_preview_score = quality
        if (
            result.crop is not None
            and result.crop.size > 0
        ):
            self.recent_crops.append(result.crop.copy())
            self.crop_observations += 1

        previous_text = self.stable_text
        if result.text and not self.verified:
            self.format_length_counts[
                len(compact_plate_text(result.text))
            ] += 1
            if is_legacy_motorcycle_text(result.text):
                self.legacy_format_observations += 1
                self.legacy_prefix_counts[
                    result.text.split("-", 1)[0]
                ] += 1
            compact_result = compact_plate_text(result.text)
            if len(compact_result) >= 2 and compact_result[:2].isdigit():
                self.province_counts[compact_result[:2]] += 1
            format_quality = max(plate_text_quality(result.text), 0.0)
            vote = (
                max(result.ocr_confidence, 0.10)
                + 0.30 * result.detection_confidence
                + format_quality
            )
            self.text_scores[result.text] += vote
            self.text_confidences[result.text].append(
                result.ocr_confidence
            )
            candidate = max(self.text_scores, key=self.text_scores.get)
            candidate_score = self.text_scores[candidate]
            current_score = self.text_scores.get(self.stable_text, 0.0)
            replacement_ratio = (
                2.25 if self.stable_observations >= 2 else 1.12
            )
            if (
                not self.stable_text
                or candidate == self.stable_text
                or candidate_score >= current_score * replacement_ratio
            ):
                changed_candidate = candidate != self.stable_text
                self.stable_text = candidate
                self.stable_confidence = float(
                    np.mean(self.text_confidences[candidate][-10:])
                )
                if changed_candidate:
                    self.stable_observations = len(
                        self.text_confidences[candidate]
                    )
                elif result.text == candidate:
                    self.stable_observations += 1
        return bool(self.stable_text and self.stable_text != previous_text)

    def apply_temporal_consensus(
        self,
        text: str,
        confidence: float,
        preview: np.ndarray,
        require_repeated: bool = False,
    ) -> bool:
        if not text:
            return False
        if is_legacy_motorcycle_text(text):
            self.legacy_prefix_counts[
                text.split("-", 1)[0]
            ] += 1
        if self.legacy_prefix_counts:
            dominant_prefix = max(
                self.legacy_prefix_counts,
                key=self.legacy_prefix_counts.get,
            )

            def canonicalize(candidate_text: str) -> str:
                parts = candidate_text.split("-", 1)
                if (
                    len(parts) == 2
                    and len(parts[0]) == 3
                    and len(parts[1]) == 4
                    and dominant_prefix[:3] == parts[0]
                ):
                    return f"{dominant_prefix}-{parts[1]}"
                return candidate_text

            for old_text in list(self.temporal_scores):
                canonical = canonicalize(old_text)
                if canonical == old_text:
                    continue
                self.temporal_scores[canonical] += self.temporal_scores.pop(
                    old_text
                )
                self.temporal_counts[canonical] += self.temporal_counts.pop(
                    old_text
                )
            text = canonicalize(text)
        if (
            require_repeated
            and is_legacy_motorcycle_text(self.stable_text)
            and len(self.text_confidences.get(self.stable_text, [])) >= 2
        ):
            stable_compact = compact_plate_text(self.stable_text)
            temporal_compact = compact_plate_text(text)
            differences = [
                (stable_character, temporal_character)
                for stable_character, temporal_character in zip(
                    stable_compact,
                    temporal_compact,
                )
                if stable_character != temporal_character
            ]
            if (
                len(stable_compact) == len(temporal_compact)
                and len(differences) == 1
                and set(differences[0]) in (
                    {"0", "8"},
                    {"1", "7"},
                )
            ):
                text = self.stable_text
        previous_text = self.stable_text
        was_verified = self.verified
        self.temporal_scores[text] += max(confidence, 0.50)
        self.temporal_counts[text] += 1
        ranked = sorted(
            self.temporal_scores,
            key=self.temporal_scores.get,
            reverse=True,
        )
        candidate = ranked[0]
        candidate_score = self.temporal_scores[candidate]
        runner_up_score = (
            self.temporal_scores[ranked[1]]
            if len(ranked) > 1
            else 0.0
        )
        if require_repeated:
            enough_evidence = (
                self.temporal_counts[candidate] >= 2
                and candidate_score >= runner_up_score * 1.05
            )
        else:
            enough_evidence = (
                (
                    self.temporal_counts[candidate] >= 2
                    or len(self.text_confidences.get(candidate, [])) >= 3
                    or (
                        self.stable_observations >= 2
                        and self._same_plate_family(candidate)
                        and confidence >= 0.85
                    )
                )
                and candidate_score >= runner_up_score * 1.05
            )
        if not enough_evidence:
            if (
                confidence >= 0.85
                and candidate_score >= runner_up_score * 1.05
                and plate_text_quality(candidate) >= 0
            ):
                self.stable_text = candidate
                self.stable_confidence = confidence
                self.stable_observations = max(
                    self.stable_observations,
                    2,
                )
            return False

        self.stable_text = candidate
        candidate_confidences = self.text_confidences.get(candidate, [])
        self.stable_confidence = (
            float(np.mean(candidate_confidences[-10:]))
            if candidate_confidences
            else confidence
        )
        self.stable_observations = max(self.stable_observations, 3)
        self.verified = True
        if (
            candidate == text
            and preview is not None
            and preview.size > 0
        ):
            self.best_preview = preview.copy()
            self.best_preview_score = max(
                self.best_preview_score,
                preview_quality(preview, confidence),
            )
        return (
            not was_verified
            or self.stable_text != previous_text
        )

    def apply_direct_consensus(self) -> bool:
        if self.verified or not self.stable_text:
            return False
        if self.vehicle_class not in {"car", "bus", "truck"}:
            return False
        if is_legacy_motorcycle_text(self.stable_text):
            return False

        confidences = self.text_confidences.get(self.stable_text, [])
        required = 3
        if len(confidences) < required:
            return False
        recent = confidences[-required:]
        if float(np.mean(recent)) < 0.88 or min(recent) < 0.78:
            return False

        ranked = sorted(self.text_scores.values(), reverse=True)
        runner_up = ranked[1] if len(ranked) > 1 else 0.0
        candidate_score = self.text_scores[self.stable_text]
        if runner_up > 0 and candidate_score < runner_up * 1.35:
            return False

        self.stable_confidence = float(np.mean(recent))
        self.stable_observations = max(
            self.stable_observations,
            len(confidences),
        )
        self.verified = True
        return True

    def project_bbox(
        self,
        vehicle_bbox: np.ndarray,
        frame_shape: tuple[int, ...],
    ) -> np.ndarray | None:
        if self.relative_bbox is None:
            return None
        x1, y1, x2, y2 = vehicle_bbox
        width = max(1.0, float(x2 - x1))
        height = max(1.0, float(y2 - y1))
        relative = self.relative_bbox
        projected = np.array(
            [
                x1 + relative[0] * width,
                y1 + relative[1] * height,
                x1 + relative[2] * width,
                y1 + relative[3] * height,
            ],
            dtype=np.float32,
        )
        return clip_box(projected, frame_shape)


class VehiclePlateManager:
    def __init__(
        self,
        recognizer: IntelLicensePlateRecognizer,
        recognition_interval: int = 4,
        max_recognitions_per_frame: int = 4,
        global_scan_interval: int = 3,
        display_hold_frames: int = 45,
        state_max_age: int = 180,
    ) -> None:
        self.recognizer = recognizer
        self.recognition_interval = max(1, recognition_interval)
        self.max_recognitions_per_frame = max(
            1,
            max_recognitions_per_frame,
        )
        self.global_scan_interval = max(1, global_scan_interval)
        self.display_hold_frames = max(1, display_hold_frames)
        self.state_max_age = max(
            self.display_hold_frames,
            state_max_age,
        )
        self.states: dict[int, VehiclePlateState] = {}
        self.last_attempt_frame: dict[int, int] = {}
        self.attempt_counts: dict[int, int] = defaultdict(int)

    @staticmethod
    def _aligned_crops(
        crops: deque[np.ndarray],
        minimum: int = 5,
    ) -> list[np.ndarray]:
        if len(crops) < minimum:
            return []
        target_width = 192
        target_height = 128
        images = list(crops)
        reference = cv2.resize(
            images[len(images) // 2],
            (target_width, target_height),
            interpolation=cv2.INTER_CUBIC,
        )
        reference_gray = (
            cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY).astype(np.float32)
            / 255.0
        )
        aligned = []
        for crop in images:
            resized = cv2.resize(
                crop,
                (target_width, target_height),
                interpolation=cv2.INTER_CUBIC,
            )
            moving_gray = (
                cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32)
                / 255.0
            )
            transform = np.eye(2, 3, dtype=np.float32)
            try:
                cv2.findTransformECC(
                    reference_gray,
                    moving_gray,
                    transform,
                    cv2.MOTION_AFFINE,
                    (
                        cv2.TERM_CRITERIA_EPS
                        | cv2.TERM_CRITERIA_COUNT,
                        50,
                        1e-4,
                    ),
                    None,
                    3,
                )
                resized = cv2.warpAffine(
                    resized,
                    transform,
                    (target_width, target_height),
                    flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                    borderMode=cv2.BORDER_REPLICATE,
                )
            except cv2.error:
                pass
            aligned.append(resized)
        return aligned

    @classmethod
    def _temporal_fusion(
        cls,
        crops: deque[np.ndarray],
        minimum: int = 13,
        percentile: int = 35,
    ) -> np.ndarray | None:
        aligned = cls._aligned_crops(crops, minimum)
        if not aligned:
            return None
        # A lower percentile preserves dark character strokes while rejecting
        # bright compression noise and glare across adjacent video frames.
        return np.percentile(
            np.stack(aligned).astype(np.float32),
            percentile,
            axis=0,
        ).astype(np.uint8)

    def _update_temporal_ocr(
        self,
        state: VehiclePlateState,
    ) -> bool:
        if (
            len(state.recent_crops) < 10
            or (
                state.last_fusion_observations > 0
                and state.crop_observations
                - state.last_fusion_observations
                < 1
            )
        ):
            return False
        state.last_fusion_observations = state.crop_observations
        legacy_history = (
            state.legacy_format_observations >= 2
            or (
                state.stable_observations >= 2
                and is_legacy_motorcycle_text(state.stable_text)
            )
        )
        if legacy_history and len(state.recent_crops) >= 13:
            verified_provinces = defaultdict(int)
            for other_state in self.states.values():
                if not other_state.verified:
                    continue
                compact_verified = compact_plate_text(
                    other_state.stable_text
                )
                if (
                    len(compact_verified) >= 2
                    and compact_verified[:2].isdigit()
                ):
                    verified_provinces[compact_verified[:2]] += 1
            dominant_province = (
                max(verified_provinces, key=verified_provinces.get)
                if verified_provinces
                else (
                    max(state.province_counts, key=state.province_counts.get)
                    if state.province_counts
                    else ""
                )
            )
            dominant_legacy_prefix = (
                max(
                    state.legacy_prefix_counts,
                    key=state.legacy_prefix_counts.get,
                )
                if state.legacy_prefix_counts
                else ""
            )
            fusion_candidates = []
            for percentile in (20, 25, 30, 35):
                fused = self._temporal_fusion(
                    state.recent_crops,
                    minimum=10,
                    percentile=percentile,
                )
                if fused is None:
                    continue
                candidate = self.recognizer._ocr_candidates(fused)
                text, confidence, preview = candidate
                if not text or plate_text_quality(text) < 0:
                    continue
                compact = compact_plate_text(text)
                if (
                    dominant_province
                    and len(verified_provinces) > 0
                    and not compact.startswith(dominant_province)
                ):
                    continue
                parts = text.split("-", 1)
                if (
                    dominant_legacy_prefix
                    and len(parts) == 2
                    and len(parts[0]) == 3
                    and len(parts[1]) == 4
                    and dominant_legacy_prefix[:3] == parts[0]
                ):
                    text = f"{dominant_legacy_prefix}-{parts[1]}"
                    candidate = (text, confidence, preview)
                    compact = compact_plate_text(text)
                province_bonus = (
                    0.75
                    if dominant_province
                    and compact.startswith(dominant_province)
                    else 0.0
                )
                legacy_bonus = 0.20 if is_legacy_motorcycle_text(text) else 0.0
                fusion_candidates.append(
                    (
                        confidence
                        + plate_text_quality(text)
                        + province_bonus
                        + legacy_bonus,
                        candidate,
                    )
                )
            if not fusion_candidates:
                return False
            _, (text, confidence, preview) = max(
                fusion_candidates,
                key=lambda item: item[0],
            )
        else:
            fused = self._temporal_fusion(
                state.recent_crops,
                minimum=10,
            )
            if fused is None:
                return False
            text, confidence, preview = self.recognizer._ocr_candidates(fused)
        if confidence < 0.70 or plate_text_quality(text) < 0:
            return False
        is_legacy_motorcycle = (
            is_legacy_motorcycle_text(text)
            or legacy_history
            or (
                state.stable_observations >= 2
                and is_legacy_motorcycle_text(state.stable_text)
            )
        )
        if is_legacy_motorcycle and len(state.recent_crops) < 13:
            if (
                confidence >= 0.85
                and is_legacy_motorcycle_text(text)
            ):
                state.stable_text = text
                state.stable_confidence = confidence
                state.stable_observations = max(
                    state.stable_observations,
                    2,
                )
            return False
        return state.apply_temporal_consensus(
            text,
            confidence,
            preview,
            require_repeated=is_legacy_motorcycle,
        )

    @staticmethod
    def _visual_bbox(track: VehicleTrack) -> np.ndarray:
        return (
            track.display_bbox.copy()
            if track.display_bbox is not None
            else track.bbox.copy()
        )

    @staticmethod
    def _recognition_bbox(
        track: VehicleTrack,
        frame_shape: tuple[int, ...],
    ) -> np.ndarray:
        box = track.bbox.astype(np.float32).copy()
        width = max(1.0, float(box[2] - box[0]))
        height = max(1.0, float(box[3] - box[1]))
        horizontal_pad = width * 0.12
        top_pad = height * 0.08
        bottom_pad = height * 0.16
        box += np.array(
            [
                -horizontal_pad,
                -top_pad,
                horizontal_pad,
                bottom_pad,
            ],
            dtype=np.float32,
        )
        return clip_box(box, frame_shape)

    def _should_recognize(
        self,
        track: VehicleTrack,
        frame_number: int,
    ) -> bool:
        if track.class_name not in PLATE_VEHICLE_CLASSES:
            return False
        if track.missed > 2:
            return False
        width = float(track.bbox[2] - track.bbox[0])
        height = float(track.bbox[3] - track.bbox[1])
        if width < 50 or height < 40 or box_area(track.bbox) < 4000:
            return False
        state = self.states.get(track.track_id)
        if state is not None and state.verified:
            return False
        interval = (
            min(
                self.recognition_interval,
                self.global_scan_interval,
            )
        )
        last_attempt = self.last_attempt_frame.get(
            track.track_id,
            -interval - track.track_id % interval,
        )
        return frame_number - last_attempt >= interval

    @staticmethod
    def _relative_bbox(
        plate_bbox: np.ndarray,
        vehicle_bbox: np.ndarray,
    ) -> np.ndarray:
        x1, y1, x2, y2 = vehicle_bbox
        width = max(1.0, float(x2 - x1))
        height = max(1.0, float(y2 - y1))
        return np.array(
            [
                (plate_bbox[0] - x1) / width,
                (plate_bbox[1] - y1) / height,
                (plate_bbox[2] - x1) / width,
                (plate_bbox[3] - y1) / height,
            ],
            dtype=np.float32,
        )

    @staticmethod
    def _candidate_score(
        result: PlateResult,
        global_bbox: np.ndarray,
        vehicle_bbox: np.ndarray,
    ) -> float:
        vehicle_width = max(
            1.0,
            float(vehicle_bbox[2] - vehicle_bbox[0]),
        )
        vehicle_height = max(
            1.0,
            float(vehicle_bbox[3] - vehicle_bbox[1]),
        )
        center_x = (global_bbox[0] + global_bbox[2]) / 2
        center_y = (global_bbox[1] + global_bbox[3]) / 2
        relative_x = (center_x - vehicle_bbox[0]) / vehicle_width
        relative_y = (center_y - vehicle_bbox[1]) / vehicle_height
        center_score = max(0.0, 1.0 - abs(relative_x - 0.5) * 1.5)
        lower_score = float(np.clip((relative_y - 0.20) / 0.65, 0.0, 1.0))
        text_bonus = 0.90 if result.text else 0.0
        return (
            1.25 * result.detection_confidence
            + 0.70 * result.ocr_confidence
            + text_bonus
            + 0.22 * center_score
            + 0.18 * lower_score
        )

    def _recognize_track(
        self,
        frame: np.ndarray,
        track: VehicleTrack,
    ) -> PlateObservation | None:
        vehicle_bbox = clip_box(track.bbox, frame.shape)
        crop_bbox = self._recognition_bbox(track, frame.shape)
        crop_x1, crop_y1, crop_x2, crop_y2 = np.round(
            crop_bbox
        ).astype(int)
        vehicle_crop = frame[crop_y1:crop_y2, crop_x1:crop_x2]
        if vehicle_crop.size == 0:
            return None

        candidates = []
        for result in self.recognizer.predict(vehicle_crop, fast=True):
            local_bbox = np.asarray(result.bbox, dtype=np.float32)
            global_bbox = local_bbox + np.array(
                [crop_x1, crop_y1, crop_x1, crop_y1],
                dtype=np.float32,
            )
            plate_center = np.array(
                [
                    (global_bbox[0] + global_bbox[2]) / 2,
                    (global_bbox[1] + global_bbox[3]) / 2,
                ],
                dtype=np.float32,
            )
            margin_x = (vehicle_bbox[2] - vehicle_bbox[0]) * 0.08
            margin_y = (vehicle_bbox[3] - vehicle_bbox[1]) * 0.10
            if not (
                vehicle_bbox[0] - margin_x
                <= plate_center[0]
                <= vehicle_bbox[2] + margin_x
                and vehicle_bbox[1] - margin_y
                <= plate_center[1]
                <= vehicle_bbox[3] + margin_y
            ):
                continue
            plate_area_ratio = box_area(global_bbox) / max(
                box_area(vehicle_bbox),
                1.0,
            )
            if not 0.0008 <= plate_area_ratio <= 0.48:
                continue
            candidates.append(
                PlateObservation(
                    vehicle_id=track.track_id,
                    vehicle_class=track.class_name,
                    vehicle_bbox=vehicle_bbox,
                    global_bbox=global_bbox,
                    relative_bbox=self._relative_bbox(
                        global_bbox,
                        vehicle_bbox,
                    ),
                    result=result,
                    score=self._candidate_score(
                        result,
                        global_bbox,
                        vehicle_bbox,
                    ),
                )
            )
        return max(candidates, key=lambda item: item.score) if candidates else None

    def _recognize_tracks(
        self,
        frame: np.ndarray,
        tracks: list[VehicleTrack],
    ) -> list[PlateObservation]:
        crops = []
        crop_metadata = []
        observations = []
        for track in tracks:
            vehicle_bbox = clip_box(track.bbox, frame.shape)
            crop_bbox = self._recognition_bbox(track, frame.shape)
            crop_x1, crop_y1, crop_x2, crop_y2 = np.round(
                crop_bbox
            ).astype(int)
            vehicle_crop = frame[crop_y1:crop_y2, crop_x1:crop_x2]
            if vehicle_crop.size == 0:
                continue
            crops.append(vehicle_crop)
            crop_metadata.append(
                (
                    track,
                    vehicle_bbox,
                    crop_x1,
                    crop_y1,
                )
            )
        if not crops:
            return observations

        batch_detections = self.recognizer.detect_batch(crops)
        for vehicle_crop, raw_detections, metadata in zip(
            crops,
            batch_detections,
            crop_metadata,
        ):
            track, vehicle_bbox, crop_x1, crop_y1 = metadata
            candidates = []
            for bbox, detection_confidence in raw_detections:
                x1, y1, x2, y2 = expand_bbox(
                    bbox,
                    vehicle_crop.shape,
                )
                plate_crop = vehicle_crop[y1:y2, x1:x2]
                text, ocr_confidence, enhanced = (
                    self.recognizer._ocr_candidates_fast(plate_crop)
                )
                if (
                    ocr_confidence < 0.55
                    or plate_text_quality(text) < 0
                ):
                    text = ""
                result = PlateResult(
                    bbox=bbox,
                    detection_confidence=detection_confidence,
                    text=text,
                    ocr_confidence=ocr_confidence,
                    crop=plate_crop,
                    enhanced_crop=enhanced,
                )
                local_bbox = np.asarray(bbox, dtype=np.float32)
                global_bbox = local_bbox + np.array(
                    [crop_x1, crop_y1, crop_x1, crop_y1],
                    dtype=np.float32,
                )
                plate_center = np.array(
                    [
                        (global_bbox[0] + global_bbox[2]) / 2,
                        (global_bbox[1] + global_bbox[3]) / 2,
                    ],
                    dtype=np.float32,
                )
                margin_x = (
                    vehicle_bbox[2] - vehicle_bbox[0]
                ) * 0.08
                margin_y = (
                    vehicle_bbox[3] - vehicle_bbox[1]
                ) * 0.10
                if not (
                    vehicle_bbox[0] - margin_x
                    <= plate_center[0]
                    <= vehicle_bbox[2] + margin_x
                    and vehicle_bbox[1] - margin_y
                    <= plate_center[1]
                    <= vehicle_bbox[3] + margin_y
                ):
                    continue
                plate_area_ratio = box_area(global_bbox) / max(
                    box_area(vehicle_bbox),
                    1.0,
                )
                if not 0.0008 <= plate_area_ratio <= 0.48:
                    continue
                candidates.append(
                    PlateObservation(
                        vehicle_id=track.track_id,
                        vehicle_class=track.class_name,
                        vehicle_bbox=vehicle_bbox,
                        global_bbox=global_bbox,
                        relative_bbox=self._relative_bbox(
                            global_bbox,
                            vehicle_bbox,
                        ),
                        result=result,
                        score=self._candidate_score(
                            result,
                            global_bbox,
                            vehicle_bbox,
                        ),
                    )
                )
            if candidates:
                observations.append(
                    max(candidates, key=lambda item: item.score)
                )
        return observations

    def _deduplicate(
        self,
        observations: list[PlateObservation],
        frame_number: int,
    ) -> list[PlateObservation]:
        selected = []
        for candidate in sorted(
            observations,
            key=lambda item: self._ownership_score(item, frame_number),
            reverse=True,
        ):
            if self._plate_owned_by_other_vehicle(
                candidate,
                frame_number,
            ):
                continue
            if any(
                box_iou(candidate.global_bbox, existing.global_bbox) > 0.55
                for existing in selected
            ):
                continue
            selected.append(candidate)
        return selected

    def _plate_owned_by_other_vehicle(
        self,
        observation: PlateObservation,
        frame_number: int,
    ) -> bool:
        text = observation.result.text
        if not text:
            return False
        for vehicle_id, state in self.states.items():
            if vehicle_id == observation.vehicle_id:
                continue
            if frame_number - state.last_vehicle_frame > self.display_hold_frames:
                continue
            if (
                state.stable_text == text
                and state.verified
            ):
                return True
        return False

    def _ownership_score(
        self,
        observation: PlateObservation,
        frame_number: int,
    ) -> float:
        score = observation.score
        state = self.states.get(observation.vehicle_id)
        if state is not None:
            if (
                observation.result.text
                and observation.result.text == state.stable_text
            ):
                score += 2.0
            elif (
                observation.result.text
                and state.stable_text
                and state.stable_observations >= 2
            ):
                score -= 1.5
            projected = state.project_bbox(
                observation.vehicle_bbox,
                (
                    max(1, int(observation.vehicle_bbox[3] + 1)),
                    max(1, int(observation.vehicle_bbox[2] + 1)),
                    3,
                ),
            )
            if projected is not None:
                score += 1.25 * box_iou(
                    projected,
                    observation.global_bbox,
                )
        if self._plate_owned_by_other_vehicle(observation, frame_number):
            score -= 5.0
        return score

    def update(
        self,
        frame: np.ndarray,
        tracks: list[VehicleTrack],
        frame_number: int,
    ) -> list[tuple[int, str, float]]:
        for track in tracks:
            state = self.states.get(track.track_id)
            if state is not None:
                state.last_vehicle_frame = frame_number
                state.vehicle_class = track.class_name

        global_scan = frame_number % self.global_scan_interval == 0
        if global_scan:
            eligible_tracks = [
                track
                for track in tracks
                if self._should_recognize(track, frame_number)
            ]
            fair_tracks = sorted(
                eligible_tracks,
                key=lambda track: (
                    self.attempt_counts.get(track.track_id, 0),
                    self.last_attempt_frame.get(track.track_id, -10_000),
                    -box_area(track.bbox),
                ),
            )
            frame_limit = self.max_recognitions_per_frame
            if len(eligible_tracks) >= 12:
                frame_limit += 2
            urgent_count = min(
                len(eligible_tracks),
                max(1, frame_limit // 2),
            )
            urgent_tracks = sorted(
                eligible_tracks,
                key=lambda track: (
                    -float(track.bbox[3]),
                    -box_area(track.bbox),
                ),
            )[:urgent_count]
            selected_tracks = list(urgent_tracks)
            selected_ids = {track.track_id for track in selected_tracks}
            for track in fair_tracks:
                if len(selected_tracks) >= frame_limit:
                    break
                if track.track_id not in selected_ids:
                    selected_tracks.append(track)
                    selected_ids.add(track.track_id)
        else:
            burst_tracks = []
            for track in tracks:
                state = self.states.get(track.track_id)
                if (
                    state is not None
                    and state.stable_text
                    and "." not in state.stable_text
                    and not is_legacy_motorcycle_text(state.stable_text)
                ):
                    state.burst_mode = True
                if (
                    state is not None
                    and not state.verified
                    and state.crop_observations >= 1
                    and state.crop_observations < 16
                    and state.burst_mode
                    and track.missed <= 2
                ):
                    burst_tracks.append(track)
            selected_tracks = sorted(
                burst_tracks,
                key=lambda track: (
                    -self.states[track.track_id].crop_observations,
                    -box_area(track.bbox),
                ),
            )[:1]
            if not selected_tracks:
                return []
        for track in selected_tracks:
            self.last_attempt_frame[track.track_id] = frame_number
            self.attempt_counts[track.track_id] += 1
        observations = self._recognize_tracks(frame, selected_tracks)

        events = []
        for observation in self._deduplicate(
            observations,
            frame_number,
        ):
            state = self.states.get(observation.vehicle_id)
            if state is None:
                state = VehiclePlateState(
                    vehicle_id=observation.vehicle_id,
                    vehicle_class=observation.vehicle_class,
                    last_vehicle_frame=frame_number,
                )
                self.states[observation.vehicle_id] = state
            state.update(observation, frame_number)
            consensus_changed = state.apply_direct_consensus()
            if not consensus_changed:
                consensus_changed = self._update_temporal_ocr(state)
            if consensus_changed and state.verified:
                events.append(
                    (
                        observation.vehicle_id,
                        state.stable_text,
                        state.stable_confidence,
                    )
                )

        return events

    def display_results(
        self,
        tracks: list[VehicleTrack],
        frame_number: int,
        frame_shape: tuple[int, ...],
    ) -> list[PlateResult]:
        results = []
        for track in tracks:
            state = self.states.get(track.track_id)
            if state is None or state.best_preview is None:
                continue
            if not state.verified:
                continue
            if (
                frame_number - state.last_plate_frame
                > self.display_hold_frames
            ):
                continue
            plate_bbox = state.project_bbox(
                self._visual_bbox(track),
                frame_shape,
            )
            if plate_bbox is None:
                continue
            results.append(
                PlateResult(
                    bbox=tuple(
                        np.round(plate_bbox).astype(int).tolist()
                    ),
                    detection_confidence=state.detection_confidence,
                    text=state.stable_text,
                    ocr_confidence=state.stable_confidence,
                    enhanced_crop=state.best_preview,
                    track_id=track.track_id,
                )
            )
        return results

    def plate_labels(
        self,
        tracks: list[VehicleTrack],
    ) -> dict[int, str]:
        labels = {}
        for track in tracks:
            state = self.states.get(track.track_id)
            if state is None or not state.stable_text:
                continue
            if state.verified:
                labels[track.track_id] = state.stable_text
                continue
            if (
                state.stable_observations >= 2
                and state.stable_confidence >= 0.55
                and plate_text_quality(state.stable_text) >= 0
            ):
                labels[track.track_id] = f"{state.stable_text} ?"
        return labels

