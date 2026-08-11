from __future__ import annotations


import csv
import ctypes
import json
import re
import shutil
import subprocess
import threading
import time
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from intel_lpr import (
    DEFAULT_DETECTOR,
    DEFAULT_DICTIONARY,
    DEFAULT_OCR,
    IntelLicensePlateRecognizer,
)
from vehicle_plate_manager import VehiclePlateManager
from vehicle_tracker import (
    DEFAULT_CONTEXT_MODEL,
    DEFAULT_VEHICLE_MODEL,
    MultiFeatureTracker,
    VehicleDetector,
    VehicleTrack,
    clip_box,
    draw_tracks,
    mode_settings,
)


ROOT = Path(__file__).resolve().parent
Point = tuple[int, int]
Polygon = list[Point]

SIGNAL_RED = "RED"
SIGNAL_YELLOW = "YELLOW"
SIGNAL_GREEN = "GREEN"
SIGNAL_UNKNOWN = "UNKNOWN"

STATUS_APPROACHING = "APPROACHING"
STATUS_WAITING = "WAITING"
STATUS_CROSSING = "CHECKING_DIRECTION"
STATUS_LEGAL = "LEGAL"
STATUS_LEGAL_RIGHT = "LEGAL_RIGHT_ON_RED"
STATUS_LEGAL_LEFT = "LEGAL_LEFT_ON_RED"
STATUS_VIOLATION = "RED_LIGHT_VIOLATION"
STATUS_WRONG_WAY = "WRONG_WAY_VIOLATION"
STATUS_UNKNOWN = "INSUFFICIENT_DATA"

VIOLATION_STATUSES = {
    STATUS_VIOLATION,
    STATUS_WRONG_WAY,
}

LEGAL_STATUSES = {
    STATUS_LEGAL,
    STATUS_LEGAL_RIGHT,
    STATUS_LEGAL_LEFT,
}

FINAL_STATUSES = {
    *LEGAL_STATUSES,
    *VIOLATION_STATUSES,
}


def screen_work_area() -> tuple[int, int]:
    try:
        class Rect(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        rect = Rect()
        success = ctypes.windll.user32.SystemParametersInfoW(
            0x0030,
            0,
            ctypes.byref(rect),
            0,
        )
        if success:
            return (
                max(640, rect.right - rect.left),
                max(480, rect.bottom - rect.top),
            )
    except (AttributeError, OSError):
        pass
    return 1280, 800


def fit_display_size(
    width: int,
    height: int,
    margin_x: int = 40,
    margin_y: int = 90,
) -> tuple[int, int, float]:
    screen_width, screen_height = screen_work_area()
    available_width = max(320, screen_width - margin_x)
    available_height = max(240, screen_height - margin_y)
    scale = min(
        available_width / max(width, 1),
        available_height / max(height, 1),
        1.0,
    )
    return (
        max(1, round(width * scale)),
        max(1, round(height * scale)),
        scale,
    )


@dataclass
class RedLightConfig:
    red_roi: list[int]
    yellow_roi: list[int]
    green_roi: list[int]
    stop_line: Polygon
    approach_zone: Polygon
    intersection_zone: Polygon
    straight_exit_zone: Polygon
    left_exit_zone: Polygon
    right_exit_zone: Polygon
    right_turn_lane: Polygon = field(default_factory=list)
    left_turn_lane: Polygon = field(default_factory=list)
    right_arrow_roi: list[int] = field(default_factory=list)
    left_arrow_roi: list[int] = field(default_factory=list)
    allow_right_on_red: bool = False
    allow_left_on_red: bool = False
    red_grace_seconds: float = 0.30
    line_margin_pixels: float = 8.0
    crossing_confirm_frames: int = 3

    @classmethod
    def load(cls, path: Path) -> "RedLightConfig":
        return cls(**json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path) -> None:
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class CalibrationUI:
    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame
        height, width = frame.shape[:2]
        display_width, display_height, self.scale = fit_display_size(
            width,
            height,
        )
        self.display = cv2.resize(
            frame,
            (display_width, display_height),
            interpolation=cv2.INTER_AREA,
        )
        self.canvas = self.display.copy()
        self.window = "Red light configuration - one fixed frame"
        cv2.namedWindow(
            self.window,
            cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO,
        )
        cv2.resizeWindow(
            self.window,
            display_width,
            display_height,
        )

    def _to_original(self, point: Point) -> Point:
        return (
            round(point[0] / self.scale),
            round(point[1] / self.scale),
        )

    def close(self) -> None:
        cv2.destroyWindow(self.window)

    def select_roi(
        self,
        title: str,
        color: tuple[int, int, int],
        optional: bool = False,
    ) -> list[int]:
        start: Point | None = None
        end: Point | None = None
        dragging = False

        def on_mouse(
            event: int,
            x: int,
            y: int,
            _flags: int,
            _data: object,
        ) -> None:
            nonlocal start, end, dragging
            if event == cv2.EVENT_LBUTTONDOWN:
                start = (x, y)
                end = (x, y)
                dragging = True
            elif event == cv2.EVENT_MOUSEMOVE and dragging:
                end = (x, y)
            elif event == cv2.EVENT_LBUTTONUP and dragging:
                end = (x, y)
                dragging = False

        cv2.setMouseCallback(self.window, on_mouse)
        while True:
            preview = self.canvas.copy()
            if start is not None and end is not None:
                cv2.rectangle(preview, start, end, color, 2)
            instruction = f"{title} | Drag mouse | Enter: done"
            if optional:
                instruction += " | S: skip"
            cv2.putText(
                preview,
                instruction,
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.68,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.imshow(self.window, preview)
            key = cv2.waitKey(20) & 0xFF
            if optional and key in (ord("s"), ord("S")):
                return []
            if key in (13, 10) and start is not None and end is not None:
                x1, x2 = sorted((start[0], end[0]))
                y1, y2 = sorted((start[1], end[1]))
                if x2 - x1 >= 3 and y2 - y1 >= 3:
                    cv2.rectangle(
                        self.canvas,
                        (x1, y1),
                        (x2, y2),
                        color,
                        2,
                    )
                    cv2.putText(
                        self.canvas,
                        title,
                        (x1, max(18, y1 - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.48,
                        color,
                        1,
                        cv2.LINE_AA,
                    )
                    return [
                        round(x1 / self.scale),
                        round(y1 / self.scale),
                        round((x2 - x1) / self.scale),
                        round((y2 - y1) / self.scale),
                    ]
            if key == 27:
                raise RuntimeError("Da huy cau hinh.")

    def select_points(
        self,
        title: str,
        color: tuple[int, int, int],
        required: int | None = None,
        optional: bool = False,
    ) -> Polygon:
        points: list[Point] = []

        def on_mouse(
            event: int,
            x: int,
            y: int,
            _flags: int,
            _data: object,
        ) -> None:
            if event == cv2.EVENT_LBUTTONDOWN:
                points.append((x, y))

        cv2.setMouseCallback(self.window, on_mouse)
        while True:
            canvas = self.canvas.copy()
            for index, point in enumerate(points):
                cv2.circle(canvas, point, 5, (255, 255, 255), -1)
                if index:
                    cv2.line(
                        canvas,
                        points[index - 1],
                        point,
                        color,
                        2,
                    )
            if required is None and len(points) >= 3:
                cv2.line(canvas, points[-1], points[0], color, 2)
            instruction = (
                f"{title} | Left click: add | Backspace: undo | Enter: done"
            )
            if optional:
                instruction += " | S: skip"
            cv2.putText(
                canvas,
                instruction,
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.68,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.imshow(self.window, canvas)
            key = cv2.waitKey(20) & 0xFF
            if key in (8, 127) and points:
                points.pop()
            elif optional and key in (ord("s"), ord("S")):
                points = []
                break
            elif key in (13, 10):
                minimum = required if required is not None else 3
                if len(points) >= minimum:
                    if required is not None:
                        points = points[:required]
                    break
            elif key == 27:
                raise RuntimeError("Da huy cau hinh.")
        scaled_points = [self._to_original(point) for point in points]
        if points:
            closed = required is None
            cv2.polylines(
                self.canvas,
                [np.asarray(points, dtype=np.int32)],
                closed,
                color,
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                self.canvas,
                title,
                points[0],
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                color,
                1,
                cv2.LINE_AA,
            )
        return scaled_points

    def ask_yes_no(self, question: str) -> bool:
        height, width = self.canvas.shape[:2]
        panel_width = min(760, max(520, width - 80))
        panel_height = 190
        left = max(20, (width - panel_width) // 2)
        top = max(60, (height - panel_height) // 2)
        yes_box = (
            left + 70,
            top + 105,
            left + panel_width // 2 - 20,
            top + 160,
        )
        no_box = (
            left + panel_width // 2 + 20,
            top + 105,
            left + panel_width - 70,
            top + 160,
        )
        choice: bool | None = None

        def inside(x: int, y: int, box: tuple[int, int, int, int]) -> bool:
            return box[0] <= x <= box[2] and box[1] <= y <= box[3]

        def on_mouse(
            event: int,
            x: int,
            y: int,
            _flags: int,
            _data: object,
        ) -> None:
            nonlocal choice
            if event != cv2.EVENT_LBUTTONDOWN:
                return
            if inside(x, y, yes_box):
                choice = True
            elif inside(x, y, no_box):
                choice = False

        cv2.setMouseCallback(self.window, on_mouse)
        while choice is None:
            canvas = self.canvas.copy()
            overlay = canvas.copy()
            cv2.rectangle(
                overlay,
                (left, top),
                (left + panel_width, top + panel_height),
                (15, 15, 15),
                -1,
            )
            cv2.addWeighted(overlay, 0.88, canvas, 0.12, 0, canvas)
            cv2.rectangle(
                canvas,
                (left, top),
                (left + panel_width, top + panel_height),
                (235, 235, 235),
                2,
            )
            cv2.putText(
                canvas,
                question,
                (left + 28, top + 55),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.68,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                canvas,
                "Click or press Y / N. S also means NO.",
                (left + 28, top + 85),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.50,
                (190, 190, 190),
                1,
                cv2.LINE_AA,
            )
            cv2.rectangle(
                canvas,
                (yes_box[0], yes_box[1]),
                (yes_box[2], yes_box[3]),
                (40, 170, 40),
                -1,
            )
            cv2.rectangle(
                canvas,
                (no_box[0], no_box[1]),
                (no_box[2], no_box[3]),
                (70, 70, 210),
                -1,
            )
            cv2.putText(
                canvas,
                "YES (Y)",
                (yes_box[0] + 28, yes_box[1] + 37),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.72,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                canvas,
                "NO (N/S)",
                (no_box[0] + 24, no_box[1] + 37),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.72,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.imshow(self.window, canvas)
            key = cv2.waitKey(20) & 0xFF
            if key in (ord("y"), ord("Y")):
                choice = True
            elif key in (
                ord("n"),
                ord("N"),
                ord("s"),
                ord("S"),
            ):
                choice = False
            elif key == 27:
                raise RuntimeError("Da huy cau hinh.")
        return choice


def configure_video(frame: np.ndarray, path: Path) -> RedLightConfig:
    ui = CalibrationUI(frame)
    print("Tat ca 11 buoc duoc ve tren cung mot khung hinh co dinh.")
    print("1/11: Ve vung bong den DO, nhan S neu khong co.")
    red_roi = ui.select_roi("1 RED", (0, 0, 255), optional=True)
    print("2/11: Ve vung bong den VANG, nhan S neu khong co.")
    yellow_roi = ui.select_roi(
        "2 YELLOW",
        (0, 220, 255),
        optional=True,
    )
    print("3/11: Ve vung bong den XANH, nhan S neu khong co.")
    green_roi = ui.select_roi(
        "3 GREEN",
        (0, 220, 0),
        optional=True,
    )
    print("4/11: Ve vung den RE PHAI, nhan S neu khong co.")
    right_arrow = ui.select_roi(
        "4 RIGHT ARROW",
        (40, 255, 120),
        optional=True,
    )
    print("5/11: Ve vung den RE TRAI, nhan S neu khong co.")
    left_arrow = ui.select_roi(
        "5 LEFT ARROW",
        (255, 80, 180),
        optional=True,
    )
    print("6/11: Chon hai diem tren vach dung, nhan S neu bo qua.")
    stop_line = ui.select_points(
        "6 STOP LINE",
        (255, 255, 255),
        required=2,
        optional=True,
    )
    print("7/11: Ve da giac vung xe tien den vach, nhan S neu bo qua.")
    approach = ui.select_points(
        "7 APPROACH",
        (200, 160, 40),
        optional=True,
    )
    print("8/11: Ve da giac vung ben trong giao lo, nhan S neu bo qua.")
    intersection = ui.select_points(
        "8 INTERSECTION",
        (180, 80, 255),
        optional=True,
    )
    print(
        "9/11: Chon hai diem tao duong dich DI THANG, "
        "nhan S neu khong co."
    )
    straight = ui.select_points(
        "9 STRAIGHT DESTINATION",
        (255, 180, 40),
        required=2,
        optional=True,
    )
    print(
        "10/11: Chon hai diem tao duong dich RE TRAI, "
        "nhan S neu khong co."
    )
    left = ui.select_points(
        "10 LEFT DESTINATION",
        (255, 80, 180),
        required=2,
        optional=True,
    )
    print(
        "11/11: Chon hai diem tao duong dich RE PHAI, "
        "nhan S neu khong co."
    )
    right = ui.select_points(
        "11 RIGHT DESTINATION",
        (80, 220, 80),
        required=2,
        optional=True,
    )

    allow_right = ui.ask_yes_no(
        "Allow RIGHT turn while main light is RED?"
    )
    right_lane: Polygon = []
    if allow_right:
        print("Ve lan xuat phat duoc phep re phai khi den do.")
        right_lane = ui.select_points(
            "RIGHT-ON-RED LANE",
            (60, 160, 60),
            optional=True,
        )

    allow_left = ui.ask_yes_no(
        "Allow LEFT turn while main light is RED?"
    )
    left_lane: Polygon = []
    if allow_left:
        print("Ve lan xuat phat duoc phep re trai khi den do.")
        left_lane = ui.select_points(
            "LEFT-ON-RED LANE",
            (160, 60, 160),
            optional=True,
        )

    config = RedLightConfig(
        red_roi=red_roi,
        yellow_roi=yellow_roi,
        green_roi=green_roi,
        stop_line=stop_line,
        approach_zone=approach,
        intersection_zone=intersection,
        straight_exit_zone=straight,
        left_exit_zone=left,
        right_exit_zone=right,
        right_turn_lane=right_lane,
        left_turn_lane=left_lane,
        right_arrow_roi=right_arrow,
        left_arrow_roi=left_arrow,
        allow_right_on_red=allow_right,
        allow_left_on_red=allow_left,
    )
    ui.close()
    preview = frame.copy()
    preview_signal = TrafficSignalMonitor(config)
    preview_signal.update(frame, 0)
    draw_configuration(preview, config, preview_signal)
    review_window = "Review | Enter: save | R: redraw | Esc: cancel"
    preview_height, preview_width = preview.shape[:2]
    review_width, review_height, _review_scale = fit_display_size(
        preview_width,
        preview_height,
    )
    review_display = cv2.resize(
        preview,
        (review_width, review_height),
        interpolation=cv2.INTER_AREA,
    )
    cv2.namedWindow(
        review_window,
        cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO,
    )
    cv2.resizeWindow(review_window, review_width, review_height)
    cv2.imshow(review_window, review_display)
    while True:
        key = cv2.waitKey(0) & 0xFF
        if key in (13, 10):
            break
        if key in (ord("r"), ord("R")):
            cv2.destroyWindow(review_window)
            return configure_video(frame, path)
        if key == 27:
            cv2.destroyWindow(review_window)
            raise RuntimeError("Da huy cau hinh.")
    cv2.destroyWindow(review_window)
    config.save(path)
    print(f"Da luu cau hinh: {path.resolve()}")
    return config


def polygon_array(polygon: Polygon) -> np.ndarray:
    return np.asarray(polygon, dtype=np.int32).reshape((-1, 1, 2))


def point_in_polygon(point: Point, polygon: Polygon) -> bool:
    if len(polygon) < 3:
        return False
    return cv2.pointPolygonTest(
        polygon_array(polygon),
        (float(point[0]), float(point[1])),
        False,
    ) >= 0


def polygon_centroid(polygon: Polygon) -> np.ndarray:
    if not polygon:
        return np.zeros(2, dtype=np.float32)
    return np.mean(np.asarray(polygon, dtype=np.float32), axis=0)


def signed_line_distance(
    point: tuple[float, float] | np.ndarray,
    line: Polygon,
) -> float:
    if len(line) != 2:
        return 0.0
    first = np.asarray(line[0], dtype=np.float32)
    second = np.asarray(line[1], dtype=np.float32)
    target = np.asarray(point, dtype=np.float32)
    vector = second - first
    length = max(float(np.linalg.norm(vector)), 1.0)
    offset = target - first
    cross_2d = vector[0] * offset[1] - vector[1] * offset[0]
    return float(cross_2d / length)


def segments_intersect(
    first_start: Point,
    first_end: Point,
    second_start: Point,
    second_end: Point,
) -> bool:
    def orientation(a: Point, b: Point, c: Point) -> float:
        return float(
            (b[0] - a[0]) * (c[1] - a[1])
            - (b[1] - a[1]) * (c[0] - a[0])
        )

    def boxes_overlap(
        a: Point,
        b: Point,
        c: Point,
        d: Point,
    ) -> bool:
        return (
            max(min(a[0], b[0]), min(c[0], d[0]))
            <= min(max(a[0], b[0]), max(c[0], d[0]))
            and max(min(a[1], b[1]), min(c[1], d[1]))
            <= min(max(a[1], b[1]), max(c[1], d[1]))
        )

    if not boxes_overlap(first_start, first_end, second_start, second_end):
        return False
    first_a = orientation(first_start, first_end, second_start)
    first_b = orientation(first_start, first_end, second_end)
    second_a = orientation(second_start, second_end, first_start)
    second_b = orientation(second_start, second_end, first_end)
    return first_a * first_b <= 0 and second_a * second_b <= 0


def visual_bbox(track: VehicleTrack, frame_shape: tuple[int, ...]) -> np.ndarray:
    box = track.display_bbox if track.display_bbox is not None else track.bbox
    return clip_box(box, frame_shape)


def track_center(track: VehicleTrack, frame_shape: tuple[int, ...]) -> np.ndarray:
    x1, y1, x2, y2 = visual_bbox(track, frame_shape)
    return np.asarray([(x1 + x2) / 2, (y1 + y2) / 2], dtype=np.float32)


def track_overlaps_polygon(
    track: VehicleTrack,
    polygon: Polygon,
    frame_shape: tuple[int, ...],
) -> bool:
    if len(polygon) < 3:
        return False
    x1, y1, x2, y2 = visual_bbox(track, frame_shape)
    samples = (
        (x1, y1),
        (x2, y1),
        (x2, y2),
        (x1, y2),
        ((x1 + x2) / 2, (y1 + y2) / 2),
        ((x1 + x2) / 2, y2),
    )
    if any(
        point_in_polygon((round(x), round(y)), polygon)
        for x, y in samples
    ):
        return True
    return any(
        x1 <= point[0] <= x2 and y1 <= point[1] <= y2
        for point in polygon
    )


class VehicleActivationGate:
    def __init__(self, config: RedLightConfig) -> None:
        self.config = config
        self.activated_ids: set[int] = set()
        self.approach_ids: set[int] = set()
        self.first_seen_frame: dict[int, int] = {}
        self.approach_entry_frame: dict[int, int] = {}

    def update(
        self,
        tracks: list[VehicleTrack],
        frame_number: int,
        frame_shape: tuple[int, ...],
    ) -> list[VehicleTrack]:
        for track in tracks:
            vehicle_id = track.track_id
            self.first_seen_frame.setdefault(vehicle_id, frame_number)
            in_approach = track_overlaps_polygon(
                track,
                self.config.approach_zone,
                frame_shape,
            )
            in_intersection = track_overlaps_polygon(
                track,
                self.config.intersection_zone,
                frame_shape,
            )
            if in_approach:
                self.approach_ids.add(vehicle_id)
                self.approach_entry_frame.setdefault(
                    vehicle_id,
                    frame_number,
                )
            if in_approach or in_intersection:
                self.activated_ids.add(vehicle_id)
        return [
            track
            for track in tracks
            if track.track_id in self.activated_ids
        ]


@dataclass
class VehicleClipSnapshot:
    bbox: tuple[int, int, int, int]
    class_name: str
    confidence: float
    status: str
    plate_text: str


@dataclass
class PendingVehicleClip:
    vehicle_id: int
    start_frame: int
    activated_frame: int
    last_seen_frame: int
    last_status: str = STATUS_APPROACHING
    plate_text: str = ""
    disappearance_frame: int = -1
    timestamp: str = field(
        default_factory=lambda: datetime.now().strftime(
            "%Y-%m-%d_%H-%M-%S"
        )
    )
    snapshots: dict[int, VehicleClipSnapshot] = field(
        default_factory=dict
    )
    plate_preview: np.ndarray | None = None


class IncidentCsvLogger:
    FIELDNAMES = [
        "Thời gian",
        "ID",
        "Loại xe",
        "Biển số",
        "Tình trạng",
        "Video",
    ]
    VEHICLE_NAMES = {
        "motorcycle": "Xe máy",
        "car": "Ô tô",
        "bus": "Xe buýt",
        "truck": "Xe tải",
        "bicycle": "Xe đạp",
    }

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _vehicle_class(case: PendingVehicleClip) -> str:
        if not case.snapshots:
            return "Không xác định"
        latest_frame = max(case.snapshots)
        class_name = case.snapshots[latest_frame].class_name
        return IncidentCsvLogger.VEHICLE_NAMES.get(
            class_name,
            class_name or "Không xác định",
        )

    def append(
        self,
        case: PendingVehicleClip,
        condition: str,
        video_path: Path,
    ) -> None:
        is_new = not self.path.exists() or self.path.stat().st_size == 0
        with self.path.open(
            "a",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=self.FIELDNAMES,
            )
            if is_new:
                writer.writeheader()
            writer.writerow(
                {
                    "Thời gian": case.timestamp.replace("_", " "),
                    "ID": case.vehicle_id,
                    "Loại xe": self._vehicle_class(case),
                    "Biển số": case.plate_text or "UNKNOWN",
                    "Tình trạng": condition,
                    "Video": str(video_path.resolve()),
                }
            )


class PendingReviewRecorder:
    def __init__(
        self,
        folder: Path,
        fps: float,
        frame_size: tuple[int, int],
        wait_seconds: float = 4.0,
    ) -> None:
        self.folder = folder.resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.fps = max(float(fps), 1.0)
        self.frame_size = frame_size
        self.wait_frames = max(1, round(wait_seconds * self.fps))
        self.cases: dict[int, PendingVehicleClip] = {}
        self.closed_ids: set[int] = set()
        self.saved_files: list[Path] = []
        self.completed_cases: list[tuple[PendingVehicleClip, int]] = []
        self.saved_message = "Da luu video cho giam sat"
        self.csv_condition = "CHỜ XỬ LÝ"
        self.track_history: dict[
            int,
            dict[int, VehicleClipSnapshot],
        ] = defaultdict(dict)
        self.history_last_seen: dict[int, int] = {}

    @staticmethod
    def _safe_name(text: str) -> str:
        compact = re.sub(r"[^0-9A-Za-z.-]+", "_", text.strip())
        return compact.strip("._") or "UNKNOWN"

    def register(
        self,
        active_tracks: list[VehicleTrack],
        approach_ids: set[int],
        approach_entry_frames: dict[int, int],
        eligible_red_ids: set[int],
        statuses: dict[int, str],
        plate_labels: dict[int, str],
        frame_number: int,
        plate_previews: dict[int, np.ndarray] | None = None,
    ) -> None:
        visible_ids = {track.track_id for track in active_tracks}
        tracks_by_id = {track.track_id: track for track in active_tracks}
        for vehicle_id, track in tracks_by_id.items():
            if vehicle_id not in approach_ids:
                continue
            box = np.round(
                visual_bbox(track, self.frame_size[::-1] + (3,))
            ).astype(int)
            self.track_history[vehicle_id][frame_number] = (
                VehicleClipSnapshot(
                    bbox=tuple(box.tolist()),
                    class_name=track.class_name,
                    confidence=float(track.display_confidence),
                    status=statuses.get(
                        vehicle_id,
                        STATUS_APPROACHING,
                    ),
                    plate_text=plate_labels.get(vehicle_id, ""),
                )
            )
            self.history_last_seen[vehicle_id] = frame_number

        for vehicle_id in visible_ids:
            if (
                vehicle_id not in approach_ids
                or vehicle_id not in eligible_red_ids
                or vehicle_id in self.closed_ids
            ):
                continue
            if vehicle_id not in self.cases:
                self.cases[vehicle_id] = PendingVehicleClip(
                    vehicle_id=vehicle_id,
                    start_frame=approach_entry_frames.get(
                        vehicle_id,
                        frame_number,
                    ),
                    activated_frame=frame_number,
                    last_seen_frame=frame_number,
                    snapshots=dict(
                        self.track_history.get(vehicle_id, {})
                    ),
                )
            case = self.cases[vehicle_id]
            snapshot = self.track_history.get(vehicle_id, {}).get(
                frame_number
            )
            if snapshot is not None:
                case.snapshots[frame_number] = snapshot
            status = statuses.get(vehicle_id)
            if status:
                case.last_status = status
            plate = plate_labels.get(vehicle_id)
            if plate:
                case.plate_text = plate.removesuffix(" ?")
            preview = (plate_previews or {}).get(vehicle_id)
            if preview is not None and preview.size > 0:
                case.plate_preview = preview.copy()
            if vehicle_id in visible_ids:
                case.last_seen_frame = frame_number
                case.disappearance_frame = -1
        for vehicle_id, case in self.cases.items():
            if (
                vehicle_id not in visible_ids
                and case.disappearance_frame < 0
            ):
                case.disappearance_frame = frame_number
        stale_history_ids = [
            vehicle_id
            for vehicle_id, last_seen in self.history_last_seen.items()
            if (
                vehicle_id not in self.cases
                and vehicle_id not in visible_ids
                and frame_number - last_seen >= self.wait_frames
            )
        ]
        for vehicle_id in stale_history_ids:
            self.track_history.pop(vehicle_id, None)
            self.history_last_seen.pop(vehicle_id, None)

    def _output_path(self, case: PendingVehicleClip) -> Path:
        plate = self._safe_name(case.plate_text or "UNKNOWN")
        base = self.folder / (
            f"ID{case.vehicle_id}_{plate}_{case.timestamp}_{case.last_status}.mp4"
        )
        if not base.exists():
            return base
        return base.with_name(f"{base.stem}_{case.last_seen_frame}.mp4")

    @staticmethod
    def _draw_target(
        frame: np.ndarray,
        vehicle_id: int,
        snapshot: VehicleClipSnapshot,
    ) -> None:
        x1, y1, x2, y2 = snapshot.bbox
        color = (
            (0, 0, 255)
            if snapshot.status in VIOLATION_STATUSES
            else (0, 190, 255)
        )
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
        parts = [
            f"ID {vehicle_id}",
            snapshot.class_name,
            f"{snapshot.confidence:.2f}",
        ]
        if snapshot.plate_text:
            parts.append(snapshot.plate_text)
        if snapshot.status:
            parts.append(snapshot.status)
        label = " | ".join(parts)
        font_scale = max(0.55, min(0.9, frame.shape[1] / 2000))
        thickness = max(2, round(frame.shape[1] / 1200))
        (text_width, text_height), baseline = cv2.getTextSize(
            label,
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            thickness,
        )
        label_y = max(text_height + 8, y1)
        cv2.rectangle(
            frame,
            (x1, label_y - text_height - 8),
            (
                min(frame.shape[1] - 1, x1 + text_width + 10),
                label_y + baseline,
            ),
            color,
            -1,
        )
        cv2.putText(
            frame,
            label,
            (x1 + 5, label_y - 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (15, 15, 15),
            thickness,
            cv2.LINE_AA,
        )

    def _write_case(
        self,
        source_video: Path,
        case: PendingVehicleClip,
        end_frame: int,
    ) -> Path | None:
        capture = cv2.VideoCapture(str(source_video))
        if not capture.isOpened():
            return None
        capture.set(cv2.CAP_PROP_POS_FRAMES, max(0, case.start_frame))
        path = self._output_path(case)
        if case.disappearance_frame >= 0:
            end_frame = max(end_frame, case.disappearance_frame + self.wait_frames)
        writer = cv2.VideoWriter(
            str(path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            self.fps,
            self.frame_size,
        )
        if not writer.isOpened():
            capture.release()
            return None
        try:
            frame_number = max(0, case.start_frame)
            while frame_number <= end_frame:
                ok, image = capture.read()
                if not ok:
                    break
                snapshot = case.snapshots.get(frame_number)
                if snapshot is not None:
                    self._draw_target(
                        image,
                        case.vehicle_id,
                        snapshot,
                    )
                writer.write(image)
                frame_number += 1
        finally:
            capture.release()
            writer.release()
        self.saved_files.append(path)
        if case.plate_preview is not None and case.plate_preview.size > 0:
            plate_path = path.with_name(f"{path.stem}_plate.jpg")
            cv2.imwrite(str(plate_path), case.plate_preview)
        print(f"{self.saved_message}: {path}")
        self._make_browser_playable(path)
        return path

    def _make_browser_playable(self, path: Path) -> None:
        worker = threading.Thread(
            target=self._convert_browser_playable,
            args=(path,),
            daemon=True,
        )
        worker.start()

    def _convert_browser_playable(self, path: Path) -> None:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg or not path.exists() or path.stat().st_size == 0:
            return

        temp_path = path.with_name(f"{path.stem}.browser_tmp{path.suffix}")
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(temp_path),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0 and temp_path.exists() and temp_path.stat().st_size > 0:
                temp_path.replace(path)
                print(f">>> [EVIDENCE] browser-compatible H.264 video: {path}")
            else:
                if temp_path.exists():
                    temp_path.unlink()
                print(f">>> [EVIDENCE] ffmpeg conversion skipped: {result.stderr.strip()}")
        except Exception as exc:
            if temp_path.exists():
                temp_path.unlink()
            print(f">>> [EVIDENCE] ffmpeg conversion failed: {exc}")

    def finalize_ready(self, frame_number: int) -> list[Path]:
        completed: list[Path] = []
        remove_ids = []
        for vehicle_id, case in self.cases.items():
            if case.last_status in FINAL_STATUSES:
                self.closed_ids.add(vehicle_id)
                remove_ids.append(vehicle_id)
                self.track_history.pop(vehicle_id, None)
                self.history_last_seen.pop(vehicle_id, None)
                continue
            if (
                case.disappearance_frame >= 0
                and frame_number - case.disappearance_frame
                >= self.wait_frames
            ):
                self.completed_cases.append((case, frame_number))
                self.closed_ids.add(vehicle_id)
                remove_ids.append(vehicle_id)
                self.track_history.pop(vehicle_id, None)
                self.history_last_seen.pop(vehicle_id, None)
        for vehicle_id in remove_ids:
            self.cases.pop(vehicle_id, None)
        return completed

    def finalize_end_of_video(self, frame_number: int) -> list[Path]:
        completed: list[Path] = []
        for case in list(self.cases.values()):
            if case.last_status in FINAL_STATUSES:
                continue
            self.completed_cases.append((case, frame_number))
            self.track_history.pop(case.vehicle_id, None)
            self.history_last_seen.pop(case.vehicle_id, None)
        self.cases.clear()
        return completed

    def export_clips(
        self,
        source_video: Path,
        csv_logger: IncidentCsvLogger | None = None,
        write_video: bool = True,
    ) -> list[Path]:
        exported = []
        for case, end_frame in self.completed_cases:
            if write_video:
                saved = self._write_case(source_video, case, end_frame)
            else:
                saved = self._output_path(case)
            if saved is not None:
                exported.append(saved)
                if csv_logger is not None:
                    csv_logger.append(
                        case,
                        self.csv_condition,
                        saved,
                    )
        self.completed_cases.clear()
        return exported


class ViolationEvidenceRecorder(PendingReviewRecorder):
    def _cancel_evidence(self, vehicle_id: int) -> None:
        self.cases.pop(vehicle_id, None)
        self.completed_cases = [
            (case, end_frame)
            for case, end_frame in self.completed_cases
            if case.vehicle_id != vehicle_id
        ]
        self.track_history.pop(vehicle_id, None)
        self.history_last_seen.pop(vehicle_id, None)
        self.closed_ids.add(vehicle_id)

    def register(
        self,
        active_tracks: list[VehicleTrack],
        approach_ids: set[int],
        approach_entry_frames: dict[int, int],
        statuses: dict[int, str],
        plate_labels: dict[int, str],
        frame_number: int,
    ) -> None:
        visible_ids = {track.track_id for track in active_tracks}
        for track in active_tracks:
            vehicle_id = track.track_id
            if vehicle_id not in approach_ids:
                continue
            box = np.round(
                visual_bbox(track, self.frame_size[::-1] + (3,))
            ).astype(int)
            self.track_history[vehicle_id][frame_number] = (
                VehicleClipSnapshot(
                    bbox=tuple(box.tolist()),
                    class_name=track.class_name,
                    confidence=float(track.display_confidence),
                    status=statuses.get(
                        vehicle_id,
                        STATUS_APPROACHING,
                    ),
                    plate_text=plate_labels.get(vehicle_id, ""),
                )
            )
        for vehicle_id in visible_ids:
            if vehicle_id not in approach_ids:
                continue
            current_status = statuses.get(vehicle_id)
            if current_status in LEGAL_STATUSES:
                self._cancel_evidence(vehicle_id)
                continue
            if (
                current_status not in VIOLATION_STATUSES
                and vehicle_id not in self.cases
            ):
                continue
            if vehicle_id in self.closed_ids:
                continue
            if vehicle_id not in self.cases:
                self.cases[vehicle_id] = PendingVehicleClip(
                    vehicle_id=vehicle_id,
                    start_frame=approach_entry_frames.get(
                        vehicle_id,
                        frame_number,
                    ),
                    activated_frame=frame_number,
                    last_seen_frame=frame_number,
                    last_status=current_status,
                    snapshots=dict(
                        self.track_history.get(vehicle_id, {})
                    ),
                )
            case = self.cases[vehicle_id]
            snapshot = self.track_history.get(vehicle_id, {}).get(
                frame_number
            )
            if snapshot is not None:
                case.snapshots[frame_number] = snapshot
            case.last_seen_frame = frame_number
            if current_status in VIOLATION_STATUSES:
                case.last_status = current_status
            case.disappearance_frame = -1
            plate = plate_labels.get(vehicle_id)
            if plate:
                case.plate_text = plate.removesuffix(" ?")

        for vehicle_id, case in self.cases.items():
            if (
                vehicle_id not in visible_ids
                and case.disappearance_frame < 0
            ):
                case.disappearance_frame = frame_number

    def finalize_ready(self, frame_number: int) -> list[Path]:
        remove_ids = []
        for vehicle_id, case in self.cases.items():
            if case.last_status in LEGAL_STATUSES:
                remove_ids.append(vehicle_id)
                self.closed_ids.add(vehicle_id)
                self.track_history.pop(vehicle_id, None)
                self.history_last_seen.pop(vehicle_id, None)
                continue
            if (
                case.last_status in VIOLATION_STATUSES
                and
                case.disappearance_frame >= 0
                and frame_number - case.disappearance_frame
                >= self.wait_frames
            ):
                self.completed_cases.append((case, frame_number))
                self.closed_ids.add(vehicle_id)
                remove_ids.append(vehicle_id)
                self.track_history.pop(vehicle_id, None)
        for vehicle_id in remove_ids:
            self.cases.pop(vehicle_id, None)
        return []

    def finalize_end_of_video(self, frame_number: int) -> list[Path]:
        for case in self.cases.values():
            if case.last_status not in VIOLATION_STATUSES:
                continue
            self.completed_cases.append((case, frame_number))
            self.track_history.pop(case.vehicle_id, None)
        self.cases.clear()
        return []

def leading_point(
    track: VehicleTrack,
    previous_center: np.ndarray | None,
    frame_shape: tuple[int, ...],
) -> np.ndarray:
    box = visual_bbox(track, frame_shape)
    center = track_center(track, frame_shape)
    if previous_center is None:
        return np.asarray([center[0], box[3]], dtype=np.float32)
    movement = center - previous_center
    norm = float(np.linalg.norm(movement))
    if norm < 1.5:
        return np.asarray([center[0], box[3]], dtype=np.float32)
    direction = movement / norm
    half_width = max(1.0, float(box[2] - box[0]) / 2)
    half_height = max(1.0, float(box[3] - box[1]) / 2)
    x_limit = half_width / max(abs(float(direction[0])), 1e-4)
    y_limit = half_height / max(abs(float(direction[1])), 1e-4)
    return center + direction * min(x_limit, y_limit) * 0.82


def roi_crop(frame: np.ndarray, roi: list[int]) -> np.ndarray:
    if len(roi) != 4:
        return np.empty((0, 0, 3), dtype=frame.dtype)
    x, y, width, height = roi
    return frame[y : y + height, x : x + width]


class TrafficSignalMonitor:
    def __init__(
        self,
        config: RedLightConfig,
        history_size: int = 7,
        confirmation_frames: int = 5,
    ) -> None:
        self.config = config
        self.history: deque[str] = deque(maxlen=history_size)
        self.confirmation_frames = confirmation_frames
        self.state = SIGNAL_UNKNOWN
        self.stable_since = 0
        self.scores = {
            SIGNAL_RED: 0.0,
            SIGNAL_YELLOW: 0.0,
            SIGNAL_GREEN: 0.0,
        }
        self.right_arrow_on = False
        self.left_arrow_on = False
        self.right_arrow_score = 0.0
        self.left_arrow_score = 0.0
        self.right_arrow_history: deque[bool] = deque(maxlen=5)
        self.left_arrow_history: deque[bool] = deque(maxlen=5)

    @staticmethod
    def _lamp_score(crop: np.ndarray, color: str) -> float:
        if crop.size == 0:
            return 0.0
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hue, saturation, value = cv2.split(hsv)
        if color == SIGNAL_RED:
            color_mask = ((hue <= 12) | (hue >= 165))
        elif color == SIGNAL_YELLOW:
            color_mask = (hue >= 14) & (hue <= 40)
        else:
            color_mask = (hue >= 38) & (hue <= 100)
        active = color_mask & (saturation >= 75) & (value >= 105)
        bright = value >= 175
        active_ratio = float(np.mean(active))
        bright_ratio = float(np.mean(bright))
        if np.any(active):
            active_brightness = float(np.mean(value[active])) / 255.0
        else:
            active_brightness = 0.0
        return (
            0.58 * active_ratio
            + 0.24 * active_brightness
            + 0.18 * bright_ratio
        )

    def update(self, frame: np.ndarray, frame_number: int) -> str:
        self.scores = {
            SIGNAL_RED: self._lamp_score(
                roi_crop(frame, self.config.red_roi),
                SIGNAL_RED,
            ),
            SIGNAL_YELLOW: self._lamp_score(
                roi_crop(frame, self.config.yellow_roi),
                SIGNAL_YELLOW,
            ),
            SIGNAL_GREEN: self._lamp_score(
                roi_crop(frame, self.config.green_roi),
                SIGNAL_GREEN,
            ),
        }
        ranked = sorted(
            self.scores,
            key=self.scores.get,
            reverse=True,
        )
        best = ranked[0]
        best_score = self.scores[best]
        runner_up = self.scores[ranked[1]]
        raw = (
            best
            if best_score >= 0.11 and best_score - runner_up >= 0.025
            else SIGNAL_UNKNOWN
        )
        self.history.append(raw)
        self.right_arrow_score = (
            self._lamp_score(
                roi_crop(frame, self.config.right_arrow_roi),
                SIGNAL_GREEN,
            )
            if self.config.right_arrow_roi
            else 0.0
        )
        self.left_arrow_score = (
            self._lamp_score(
                roi_crop(frame, self.config.left_arrow_roi),
                SIGNAL_GREEN,
            )
            if self.config.left_arrow_roi
            else 0.0
        )
        self.right_arrow_history.append(self.right_arrow_score >= 0.04)
        self.left_arrow_history.append(self.left_arrow_score >= 0.04)
        self.right_arrow_on = (
            sum(self.right_arrow_history) >= 3
            if len(self.right_arrow_history) >= 3
            else False
        )
        self.left_arrow_on = (
            sum(self.left_arrow_history) >= 3
            if len(self.left_arrow_history) >= 3
            else False
        )
        counts = Counter(self.history)
        candidate, count = counts.most_common(1)[0]
        if candidate != SIGNAL_UNKNOWN and count >= self.confirmation_frames:
            if candidate != self.state:
                self.state = candidate
                self.stable_since = frame_number
        elif (
            len(self.history) == self.history.maxlen
            and counts[SIGNAL_UNKNOWN] >= self.confirmation_frames
        ):
            if self.state != SIGNAL_UNKNOWN:
                self.state = SIGNAL_UNKNOWN
                self.stable_since = frame_number
        return self.state


@dataclass
class VehicleRuleState:
    vehicle_id: int
    first_frame: int
    last_frame: int
    previous_center: np.ndarray | None = None
    smoothed_point: np.ndarray | None = None
    previous_relative_side: float | None = None
    origin_point: Point | None = None
    seen_before_line: bool = False
    seen_before_during_red: bool = False
    crossing_frame: int = -1
    crossing_signal: str = SIGNAL_UNKNOWN
    right_arrow_at_crossing: bool = False
    left_arrow_at_crossing: bool = False
    after_line_streak: int = 0
    entered_intersection: bool = False
    was_inside_intersection: bool = False
    direction: str = SIGNAL_UNKNOWN
    status: str = STATUS_APPROACHING
    path: deque[Point] = field(default_factory=lambda: deque(maxlen=90))


class RedLightViolationEngine:
    def __init__(
        self,
        config: RedLightConfig,
        fps: float,
    ) -> None:
        self.config = config
        self.fps = fps
        self.has_stop_line = len(config.stop_line) == 2
        approach_center = polygon_centroid(config.approach_zone)
        raw_sign = (
            signed_line_distance(approach_center, config.stop_line)
            if self.has_stop_line and len(config.approach_zone) >= 3
            else 1.0
        )
        self.approach_sign = 1.0 if raw_sign >= 0 else -1.0
        self.states: dict[int, VehicleRuleState] = {}

    def _relative_side(self, point: np.ndarray) -> float:
        if not self.has_stop_line:
            return 0.0
        return (
            signed_line_distance(point, self.config.stop_line)
            * self.approach_sign
        )

    def _direction(self, previous: Point, current: Point) -> str:
        if (
            len(self.config.right_exit_zone) == 2
            and segments_intersect(
                previous,
                current,
                self.config.right_exit_zone[0],
                self.config.right_exit_zone[1],
            )
        ):
            return "RIGHT"
        if (
            len(self.config.left_exit_zone) == 2
            and segments_intersect(
                previous,
                current,
                self.config.left_exit_zone[0],
                self.config.left_exit_zone[1],
            )
        ):
            return "LEFT"
        if (
            len(self.config.straight_exit_zone) == 2
            and segments_intersect(
                previous,
                current,
                self.config.straight_exit_zone[0],
                self.config.straight_exit_zone[1],
            )
        ):
            return "STRAIGHT"
        return SIGNAL_UNKNOWN

    def _turn_is_legal(self, state: VehicleRuleState) -> bool:
        if state.origin_point is None:
            return False
        if state.direction == "RIGHT" and state.right_arrow_at_crossing:
            return True
        if state.direction == "LEFT" and state.left_arrow_at_crossing:
            return True
        if (
            state.direction == "RIGHT"
            and self.config.allow_right_on_red
            and point_in_polygon(
                state.origin_point,
                self.config.right_turn_lane,
            )
        ):
            return True
        if (
            state.direction == "LEFT"
            and self.config.allow_left_on_red
            and point_in_polygon(
                state.origin_point,
                self.config.left_turn_lane,
            )
        ):
            return True
        return False

    def update(
        self,
        tracks: list[VehicleTrack],
        signal: TrafficSignalMonitor,
        frame_number: int,
        frame_shape: tuple[int, ...],
    ) -> dict[int, str]:
        active_ids = set()
        grace_frames = round(
            self.config.red_grace_seconds * self.fps
        )
        red_is_stable = (
            signal.state == SIGNAL_RED
            and frame_number - signal.stable_since >= grace_frames
        )

        for track in tracks:
            active_ids.add(track.track_id)
            state = self.states.get(track.track_id)
            if state is None:
                state = VehicleRuleState(
                    vehicle_id=track.track_id,
                    first_frame=frame_number,
                    last_frame=frame_number,
                )
                self.states[track.track_id] = state

            center = track_center(track, frame_shape)
            point = leading_point(
                track,
                state.previous_center,
                frame_shape,
            )
            state.previous_center = center
            state.smoothed_point = (
                point
                if state.smoothed_point is None
                else 0.70 * state.smoothed_point + 0.30 * point
            )
            current_point = tuple(
                np.round(state.smoothed_point).astype(int).tolist()
            )
            state.path.append(current_point)
            state.last_frame = frame_number

            relative_side = self._relative_side(state.smoothed_point)
            margin = self.config.line_margin_pixels
            before_line = (
                self.has_stop_line and relative_side > margin
            )
            after_line = (
                self.has_stop_line and relative_side < -margin
            )

            if state.origin_point is None and point_in_polygon(
                current_point,
                self.config.approach_zone,
            ):
                state.origin_point = current_point
            if before_line:
                state.seen_before_line = True
                if red_is_stable:
                    state.seen_before_during_red = True
                if state.crossing_frame < 0:
                    state.status = STATUS_WAITING

            crossed_now = (
                self.has_stop_line
                and
                state.previous_relative_side is not None
                and state.seen_before_line
                and state.previous_relative_side > 0
                and relative_side <= 0
            )
            crossed_wrong_way = (
                self.has_stop_line
                and state.previous_relative_side is not None
                and state.previous_relative_side < 0
                and relative_side >= 0
            )
            if crossed_wrong_way and state.status not in FINAL_STATUSES:
                state.status = STATUS_WRONG_WAY

            if crossed_now and state.crossing_frame < 0:
                state.crossing_frame = frame_number
                state.crossing_signal = signal.state
                state.right_arrow_at_crossing = signal.right_arrow_on
                state.left_arrow_at_crossing = signal.left_arrow_on
                state.status = STATUS_CROSSING

            if state.crossing_frame >= 0:
                if after_line:
                    state.after_line_streak += 1
                else:
                    state.after_line_streak = 0

            inside_intersection = point_in_polygon(
                current_point,
                self.config.intersection_zone,
            )
            if inside_intersection:
                state.entered_intersection = True

            if len(state.path) >= 2:
                direction = self._direction(state.path[-2], state.path[-1])
                if direction != SIGNAL_UNKNOWN:
                    state.direction = direction

            crossing_confirmed = (
                state.crossing_frame >= 0
                and state.after_line_streak
                >= self.config.crossing_confirm_frames
            )
            if crossing_confirmed and state.entered_intersection:
                crossed_on_red = (
                    state.crossing_signal == SIGNAL_RED
                    and state.seen_before_during_red
                )
                if not crossed_on_red:
                    state.status = STATUS_LEGAL
                elif state.direction == SIGNAL_UNKNOWN:
                    state.status = STATUS_CROSSING
                elif self._turn_is_legal(state):
                    state.status = (
                        STATUS_LEGAL_RIGHT
                        if state.direction == "RIGHT"
                        else STATUS_LEGAL_LEFT
                    )
                else:
                    if (state.right_arrow_at_crossing or state.left_arrow_at_crossing) and inside_intersection:
                        state.status = STATUS_CROSSING
                    else:
                        state.status = STATUS_VIOLATION

                left_intersection_without_destination = (
                    state.was_inside_intersection
                    and not inside_intersection
                    and state.direction == SIGNAL_UNKNOWN
                )
                if crossed_on_red and left_intersection_without_destination:
                    state.status = STATUS_VIOLATION

            state.previous_relative_side = relative_side
            state.was_inside_intersection = inside_intersection

        for vehicle_id, state in self.states.items():
            if (
                vehicle_id not in active_ids
                and frame_number - state.last_frame > round(self.fps * 2)
                and state.status == STATUS_CROSSING
            ):
                state.status = STATUS_UNKNOWN

        return {
            track.track_id: self.states[track.track_id].status
            for track in tracks
            if track.track_id in self.states
        }


def draw_polygon(
    frame: np.ndarray,
    polygon: Polygon,
    color: tuple[int, int, int],
    label: str,
) -> None:
    if len(polygon) < 3:
        return
    points = polygon_array(polygon)
    cv2.polylines(frame, [points], True, color, 2, cv2.LINE_AA)
    anchor = tuple(points[0, 0].tolist())
    cv2.putText(
        frame,
        label,
        anchor,
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        color,
        2,
        cv2.LINE_AA,
    )


def draw_line(
    frame: np.ndarray,
    line: Polygon,
    color: tuple[int, int, int],
    label: str,
    thickness: int = 3,
) -> None:
    if len(line) != 2:
        return
    cv2.line(
        frame,
        tuple(line[0]),
        tuple(line[1]),
        color,
        thickness,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        label,
        tuple(line[0]),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        color,
        2,
        cv2.LINE_AA,
    )


def draw_configuration(
    frame: np.ndarray,
    config: RedLightConfig,
    signal: TrafficSignalMonitor,
) -> None:
    roi_data = (
        (config.red_roi, (0, 0, 255), "RED"),
        (config.yellow_roi, (0, 220, 255), "YELLOW"),
        (config.green_roi, (0, 220, 0), "GREEN"),
        (config.right_arrow_roi, (40, 255, 120), "RIGHT ARROW"),
        (config.left_arrow_roi, (255, 80, 180), "LEFT ARROW"),
    )
    for roi, color, label in roi_data:
        if len(roi) != 4:
            continue
        x, y, width, height = roi
        cv2.rectangle(
            frame,
            (x, y),
            (x + width, y + height),
            color,
            2,
        )
        cv2.putText(
            frame,
            label,
            (x, max(18, y - 5)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
            cv2.LINE_AA,
        )
    draw_line(frame, config.stop_line, (255, 255, 255), "STOP")
    draw_polygon(frame, config.approach_zone, (200, 160, 40), "APPROACH")
    draw_polygon(
        frame,
        config.intersection_zone,
        (180, 80, 255),
        "INTERSECTION",
    )
    draw_line(
        frame,
        config.straight_exit_zone,
        (255, 180, 40),
        "STRAIGHT",
    )
    draw_line(frame, config.left_exit_zone, (255, 80, 180), "LEFT")
    draw_line(frame, config.right_exit_zone, (80, 220, 80), "RIGHT")
    draw_polygon(
        frame,
        config.right_turn_lane,
        (60, 160, 60),
        "RIGHT ON RED",
    )
    draw_polygon(
        frame,
        config.left_turn_lane,
        (160, 60, 160),
        "LEFT ON RED",
    )

    signal_color = {
        SIGNAL_RED: (0, 0, 255),
        SIGNAL_YELLOW: (0, 220, 255),
        SIGNAL_GREEN: (0, 220, 0),
        SIGNAL_UNKNOWN: (180, 180, 180),
    }[signal.state]
    text = (
        f"SIGNAL: {signal.state} | "
        f"R {signal.scores[SIGNAL_RED]:.2f} "
        f"Y {signal.scores[SIGNAL_YELLOW]:.2f} "
        f"G {signal.scores[SIGNAL_GREEN]:.2f} | "
        f"RIGHT {'ON' if signal.right_arrow_on else 'OFF'} "
        f"LEFT {'ON' if signal.left_arrow_on else 'OFF'}"
    )
    cv2.rectangle(frame, (12, 12), (910, 50), (20, 20, 20), -1)
    cv2.putText(
        frame,
        text,
        (22, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.72,
        signal_color,
        2,
        cv2.LINE_AA,
    )


def draw_rule_states(
    frame: np.ndarray,
    tracks: list[VehicleTrack],
    states: dict[int, VehicleRuleState],
    draw_box: bool = True,
) -> None:
    color_map = {
        STATUS_VIOLATION: (0, 0, 255),
        STATUS_CROSSING: (0, 165, 255),
        STATUS_LEGAL_RIGHT: (0, 220, 0),
        STATUS_LEGAL_LEFT: (0, 220, 0),
        STATUS_LEGAL: (0, 180, 0),
        STATUS_UNKNOWN: (160, 160, 160),
    }
    for track in tracks:
        state = states.get(track.track_id)
        if state is None:
            continue
        color = color_map.get(state.status, (255, 255, 255))
        box = visual_bbox(track, frame.shape)
        x1, y1, x2, y2 = np.round(box).astype(int)
        if draw_box:
            if state.status in color_map:
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
            if state.smoothed_point is not None:
                point = tuple(
                    np.round(state.smoothed_point).astype(int).tolist()
                )
                cv2.circle(frame, point, 5, color, -1)
            path = list(state.path)
            for index in range(1, len(path)):
                cv2.line(frame, path[index - 1], path[index], color, 2)


