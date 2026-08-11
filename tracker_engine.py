"""
On-demand multi-camera AI analysis manager for SmartTraffic.

Each active camera runs in one background thread. The server starts with no
camera enabled; Admin users start and stop camera AI through the web UI.
"""

from __future__ import annotations

import asyncio
import datetime
import threading
from collections import defaultdict
from pathlib import Path
import base64
import os
import cv2

import config as API
import analytics
from intel_lpr import IntelLicensePlateRecognizer
from vehicle_plate_manager import VehiclePlateManager
from red_light import (
    IncidentCsvLogger,

    PendingReviewRecorder,
    RedLightConfig,
    RedLightViolationEngine,
    TrafficSignalMonitor,
    VehicleActivationGate,
    ViolationEvidenceRecorder,
    STATUS_VIOLATION,
    STATUS_WRONG_WAY,
    draw_rule_states,
    visual_bbox,
)
from vehicle_tracker import MultiFeatureTracker, VehicleDetector, mode_settings, draw_tracks


_threads: dict[str, threading.Thread] = {}
_stop_events: dict[str, threading.Event] = {}
_live_statuses: dict[str, dict] = {}
_latest_frames: dict[str, bytes] = {}
_recording_enabled: dict[str, bool] = {}
_draw_bboxes: dict[str, bool] = {}
_notified_violations: dict[str, set[int]] = {}
_pending_violation_ids: dict[str, str] = {}
_session_counts: dict[str, dict[str, int]] = {}
_interval_counts: dict[str, dict[str, int]] = {}
_counted_vehicles: dict[str, set[int]] = {}

def set_draw_bbox(camera_id: str, state: bool) -> None:
    _draw_bboxes[camera_id] = state
_locks: dict[str, threading.Lock] = {}
_global_lock = threading.Lock()

_on_violation_callback = None
_on_stats_callback = None


def set_violation_callback(callback) -> None:
    global _on_violation_callback
    _on_violation_callback = callback


def set_stats_callback(callback) -> None:
    global _on_stats_callback
    _on_stats_callback = callback


def is_running(camera_id: str) -> bool:
    thread = _threads.get(camera_id)
    return thread is not None and thread.is_alive()


def get_status(camera_id: str) -> dict:
    base = {
        "type": "tracking_update",
        "camera_id": camera_id,
        "camera_name": API.CAMERA_DISPLAY_NAMES.get(camera_id, camera_id),
        "is_running": is_running(camera_id),
        "total_in_frame": 0,
        "by_class": {},
        "status": "AI Not Active",
        "signal": "UNKNOWN",
        "plates_visible": 0,
        "violations_in_frame": 0,
        "timestamp": None,
    }
    lock = _locks.get(camera_id)
    if lock:
        with lock:
            base.update(_live_statuses.get(camera_id, {}))
    base["is_running"] = is_running(camera_id)
    return base


def get_all_statuses() -> dict:
    return {camera_id: get_status(camera_id) for camera_id in API.CAMERA_VIDEO_MAP}


def start_camera(camera_id: str, config: RedLightConfig | None = None) -> tuple[bool, str]:
    if is_running(camera_id):
        return False, f"Camera '{camera_id}' is already running."

    video_src = API.CAMERA_VIDEO_MAP.get(camera_id)
    if not video_src or not Path(video_src).exists():
        return False, f"Video file not found: {video_src}"

    if config is None:
        config_path = Path(API.CAMERA_CONFIGS_DIR) / f"{camera_id}.json"
        if not config_path.exists():
            return False, (
                f"No config at {config_path}. "
                "Please draw detection zones first."
            )
        try:
            config = RedLightConfig.load(config_path)
        except Exception as exc:
            return False, f"Failed to load config: {exc}"

    with _global_lock:
        _stop_events[camera_id] = threading.Event()
        _locks[camera_id] = threading.Lock()
        _live_statuses[camera_id] = {}

    thread = threading.Thread(
        target=_run_loop,
        args=(camera_id, video_src, config),
        daemon=True,
        name=f"Tracker-{camera_id}",
    )
    _threads[camera_id] = thread
    thread.start()

    name = API.CAMERA_DISPLAY_NAMES.get(camera_id, camera_id)
    print(f">>> [TRACKER:{camera_id}] Started. Source: {video_src}")
    return True, f"AI analysis started for '{name}'."


def stop_camera(camera_id: str) -> None:
    event = _stop_events.get(camera_id)
    if event:
        event.set()
    thread = _threads.get(camera_id)
    if thread and thread.is_alive():
        thread.join(timeout=6)
    with _global_lock:
        _threads.pop(camera_id, None)
        _stop_events.pop(camera_id, None)
        _live_statuses.pop(camera_id, None)
        _latest_frames.pop(camera_id, None)
    print(f">>> [TRACKER:{camera_id}] Stopped.")


def get_latest_frame(camera_id: str) -> bytes | None:
    return _latest_frames.get(camera_id)


def set_recording_enabled(camera_id: str, enabled: bool) -> None:
    _recording_enabled[camera_id] = enabled


def is_recording_enabled(camera_id: str) -> bool:
    return _recording_enabled.get(camera_id, True)


def stop_all() -> None:
    for camera_id in list(_threads):
        stop_camera(camera_id)
    print(">>> [TRACKER] All cameras stopped.")


def _run_loop(camera_id: str, video_src: str, config: RedLightConfig) -> None:
    stop_event = _stop_events.get(camera_id)
    if stop_event is None:
        return

    cap = cv2.VideoCapture(video_src)
    if not cap.isOpened():
        print(f">>> [TRACKER:{camera_id}] Cannot open video: {video_src}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    settings = mode_settings(API.TRACKER_MODE)

    detector = VehicleDetector(
        vehicle_model=Path(API.VEHICLE_TRACKER_MODEL),
        context_model=Path(API.CONTEXT_MODEL),
        device=API.TRACKER_DEVICE,
        imgsz=settings["imgsz"],
        confidence=API.YOLO_CONFIDENCE,
        tile_every=settings["tile_every"],
        person_every=settings["person_every"],
    )
    tracker = MultiFeatureTracker(low_threshold=API.YOLO_CONFIDENCE)

    recognizer = IntelLicensePlateRecognizer(
        detector_path=Path(API.LP_DETECTOR_MODEL),
        ocr_path=Path(API.LP_OCR_MODEL),
        dictionary_path=Path(API.LP_DICTIONARY),
        device=API.LPR_OCR_DEVICE,
        detector_device=API.TRACKER_DEVICE,
    )
    plate_manager = VehiclePlateManager(recognizer=recognizer)

    activation_gate = VehicleActivationGate(config)
    signal_monitor = TrafficSignalMonitor(config)
    violation_engine = RedLightViolationEngine(config, fps)

    evidence_dir = Path(API.VIOLATION_EVIDENCE_DIR) / camera_id
    review_dir = Path(API.PENDING_REVIEW_DIR) / camera_id
    evidence_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    frame_size = (width, height)
    evidence_recorder = ViolationEvidenceRecorder(
        folder=evidence_dir,
        fps=fps,
        frame_size=frame_size,
        wait_seconds=4.0,
    )
    review_recorder = PendingReviewRecorder(
        folder=review_dir,
        fps=fps,
        frame_size=frame_size,
        wait_seconds=4.0,
    )
    csv_logger = IncidentCsvLogger(Path(f"incidents_{camera_id}.csv"))

    count_interval = 30
    previous_gray = None
    frame_number = 0
    
    if camera_id not in _notified_violations:
        _notified_violations[camera_id] = set()
    if camera_id not in _session_counts:
        from collections import defaultdict
        _session_counts[camera_id] = defaultdict(int)
        _interval_counts[camera_id] = defaultdict(int)
        _counted_vehicles[camera_id] = set()

    last_cleanup_frame = 0
    # Store the full frame captured at the exact moment each vehicle crosses the stop line
    _crossing_frame_cache: dict[int, bytes] = {}

    print(
        f">>> [TRACKER:{camera_id}] Pipeline ready. "
        f"{fps:.1f} FPS | {width}x{height} | mode={API.TRACKER_MODE}"
    )

    try:
        while not stop_event.is_set():
            ok, frame = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                frame_number = 0
                previous_gray = None
                print(f">>> [TRACKER:{camera_id}] Video looped.")
                continue

            current_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            detector.confidence = API.YOLO_CONFIDENCE
            tracker.low_threshold = API.YOLO_CONFIDENCE
            detections = (
                detector.detect(frame, frame_number)
                if frame_number % settings["detect_every"] == 0
                else []
            )
            all_tracks = tracker.update(
                detections,
                frame_number,
                frame.shape,
                previous_gray,
                current_gray,
            )
            tracks = activation_gate.update(all_tracks, frame_number, frame.shape)
            plate_manager.update(frame, tracks, frame_number)
            labels = plate_manager.plate_labels(tracks)

            signal_monitor.update(frame, frame_number)
            statuses = violation_engine.update(
                tracks,
                signal_monitor,
                frame_number,
                frame.shape,
            )

            for track in tracks:
                vehicle_id = track.track_id
                if vehicle_id in violation_engine.states:
                    state = violation_engine.states[vehicle_id]
                    if state.crossing_frame != -1 and vehicle_id not in _counted_vehicles[camera_id]:
                        _counted_vehicles[camera_id].add(vehicle_id)
                        _session_counts[camera_id][track.class_name] += 1
                        _interval_counts[camera_id][track.class_name] += 1


            # Capture frame at the EXACT moment a vehicle crosses the stop line
            for track in tracks:
                vehicle_id = track.track_id
                if vehicle_id in violation_engine.states:
                    state = violation_engine.states[vehicle_id]
                    if (
                        state.crossing_frame == frame_number
                        and vehicle_id not in _crossing_frame_cache
                    ):
                        import numpy as np
                        # Store raw frame (no label yet — plate may not be recognized at this exact frame)
                        # Label will be drawn later when violation is confirmed and plate text is finalized
                        crossing_raw = frame.copy()
                        box = np.round(visual_bbox(track, frame.shape)).astype(int)
                        # Store: (raw_frame, bbox, class_name, confidence)
                        _crossing_frame_cache[vehicle_id] = (
                            crossing_raw,
                            tuple(box.tolist()),
                            getattr(track, "class_name", ""),
                            float(getattr(track, "display_confidence", getattr(track, "confidence", 0.0))),
                        )


            for track in tracks:
                vehicle_id = track.track_id
                v_status = statuses.get(vehicle_id)
                if v_status in (STATUS_VIOLATION, STATUS_WRONG_WAY) and vehicle_id not in _notified_violations[camera_id]:
                    _notified_violations[camera_id].add(vehicle_id)
                    p_state = plate_manager.states.get(vehicle_id)
                    p_crop = p_state.best_preview if p_state else None
                    # Only use stable_text if this vehicle has an active plate label this session.
                    # This prevents stale states from previous vehicles with the same ID
                    # from contaminating the plate text for the current vehicle.
                    has_active_label = vehicle_id in labels
                    if has_active_label and p_state and getattr(p_state, "stable_text", ""):
                        plate_text = p_state.stable_text.strip()
                    elif has_active_label:
                        raw_label = labels.get(vehicle_id, "")
                        plate_text = raw_label.removesuffix(" ?").strip() or "UNKNOWN"
                    else:
                        plate_text = "UNKNOWN"
                        p_crop = None  # Don't show a plate image if plate wasn't recognized

                    # Use the raw crossing frame; draw full label (with finalized plate) then encode
                    crossing_data = _crossing_frame_cache.pop(vehicle_id, None)
                    # Capture frame copy NOW (before next iteration overwrites it)
                    frame_for_thread = frame.copy()
                    threading.Thread(
                        target=_trigger_immediate_violation,
                        args=(camera_id, track, frame_for_thread, plate_text, p_crop, v_status),
                        kwargs={"crossing_raw_data": crossing_data},
                        daemon=True,
                    ).start()

            if frame_number - last_cleanup_frame > 300:
                active_ids = {t.track_id for t in tracks}
                _notified_violations[camera_id] = {vid for vid in _notified_violations[camera_id] if vid in active_ids}
                last_cleanup_frame = frame_number

            evidence_recorder.register(
                active_tracks=tracks,
                approach_ids=activation_gate.approach_ids,
                approach_entry_frames=activation_gate.approach_entry_frame,
                statuses=statuses,
                plate_labels=labels,
                frame_number=frame_number,
            )
            evidence_recorder.finalize_ready(frame_number)
            # Drain completed cases synchronously (fast), then write clips in background
            evidence_completed = list(evidence_recorder.completed_cases)
            evidence_recorder.completed_cases.clear()
            if evidence_completed:
                threading.Thread(
                    target=_export_evidence_clips_async,
                    args=(evidence_completed, video_src, csv_logger, camera_id,
                          is_recording_enabled(camera_id)),
                    daemon=True,
                ).start()

            eligible_red_ids = {
                vehicle_id
                for vehicle_id, state in violation_engine.states.items()
                if state.crossing_signal == "RED" and state.seen_before_during_red
            }
            review_recorder.register(
                active_tracks=tracks,
                approach_ids=activation_gate.approach_ids,
                approach_entry_frames=activation_gate.approach_entry_frame,
                eligible_red_ids=eligible_red_ids,
                statuses=statuses,
                plate_labels=labels,
                frame_number=frame_number,
                plate_previews={
                    vehicle_id: state.best_preview
                    for vehicle_id, state in plate_manager.states.items()
                    if state.best_preview is not None
                },
            )
            review_recorder.finalize_ready(frame_number)
            # Drain completed review cases synchronously (fast), then write in background
            review_completed = list(review_recorder.completed_cases)
            review_recorder.completed_cases.clear()
            if review_completed:
                threading.Thread(
                    target=_export_review_clips_async,
                    args=(review_completed, video_src, camera_id,
                          is_recording_enabled(camera_id)),
                    daemon=True,
                ).start()

            _update_live_status(camera_id, tracks, signal_monitor, labels, statuses)
            if frame_number > 0 and frame_number % count_interval == 0:
                _save_and_push_stats(camera_id, tracks)

            # Generate MJPEG frame
            try:
                vis_frame = frame.copy()
                draw_bboxes = _draw_bboxes.get(camera_id, True)
                if draw_bboxes:
                    vis_frame = draw_tracks(vis_frame, tracks, labels)
                draw_rule_states(
                    vis_frame, tracks, violation_engine.states, draw_box=draw_bboxes
                )
                
                ok, buf = cv2.imencode('.jpg', vis_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if ok:
                    _latest_frames[camera_id] = buf.tobytes()
            except Exception as e:
                import traceback
                traceback.print_exc()

            previous_gray = current_gray
            frame_number += 1
    except Exception as exc:
        import traceback

        print(f">>> [TRACKER:{camera_id}] ERROR: {exc}")
        traceback.print_exc()
    finally:
        cap.release()
        evidence_recorder.finalize_end_of_video(frame_number)
        review_recorder.finalize_end_of_video(frame_number)
        for clip_path in evidence_recorder.export_clips(Path(video_src), csv_logger):
            _handle_new_violation(camera_id, clip_path)
        review_paths = review_recorder.export_clips(Path(video_src))
        if review_paths:
            import db
            db.request_monitoring_reviews_sync()
        print(f">>> [TRACKER:{camera_id}] Thread exited, resources released.")


def _update_live_status(
    camera_id: str,
    tracks: list,
    signal_monitor,
    labels: dict,
    statuses: dict,
) -> None:
    session = _session_counts.get(camera_id, {})
    by_class = dict(session)
    cumulative_total = sum(by_class.values())
    total_in_frame = len(tracks)

    total = total_in_frame
    if total < 5:
        traffic_status = "Clear"
    elif total < API.CONGESTION_THRESHOLD:
        traffic_status = "Moderate"
    else:
        traffic_status = "Congested"

    vehicles = []
    for track in tracks:
        status = statuses.get(track.track_id, "")
        plate = labels.get(track.track_id, "") or "UNKNOWN"
        is_violation = status == STATUS_VIOLATION
        vehicles.append({
            "track_id": track.track_id,
            "plate": plate,
            "vehicle_class": getattr(track, "class_name", ""),
            "status": status,
            "result": "violation" if is_violation else "ok",
            "label": "Vi phạm đèn đỏ" if is_violation else "Không vi phạm",
        })

    payload = {
        "type": "tracking_update",
        "camera_id": camera_id,
        "camera_name": API.CAMERA_DISPLAY_NAMES.get(camera_id, camera_id),
        "total_in_frame": total_in_frame,
        "by_class": by_class,
        "cumulative_total": cumulative_total,
        "status": traffic_status,
        "signal": signal_monitor.state,
        "right_arrow_on": signal_monitor.right_arrow_on,
        "left_arrow_on": signal_monitor.left_arrow_on,
        "violations_in_frame": sum(
            1 for status in statuses.values() if status == STATUS_VIOLATION
        ),
        "plates_visible": sum(1 for value in labels.values() if value),
        "vehicles": vehicles,
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    lock = _locks.get(camera_id)
    if lock:
        with lock:
            _live_statuses[camera_id] = payload

    if API.MAIN_LOOP:
        asyncio.run_coroutine_threadsafe(
            _broadcast_to_all_clients(camera_id),
            API.MAIN_LOOP,
        )


async def _broadcast_to_all_clients(camera_id: str) -> None:
    import db

    payload = get_status(camera_id)
    disconnected = []
    for username, websocket in list(db.ws_manager.active.items()):
        try:
            await websocket.send_json(payload)
        except Exception:
            disconnected.append(username)
    for username in disconnected:
        db.ws_manager.disconnect(username)


def _save_and_push_stats(camera_id: str, tracks: list) -> None:
    now = datetime.datetime.now()
    interval_data = _interval_counts.get(camera_id, {})
    by_class = dict(interval_data)
    total_interval = sum(by_class.values())
    
    # Reset interval counter
    if camera_id in _interval_counts:
        _interval_counts[camera_id].clear()

    record = {
        "timestamp": now.strftime("%Y-%m-%dT%H:%M:%S"),
        "hour": now.hour,
        "weekday": now.weekday(),
        "total": total_interval,
        "by_class": by_class,
        "camera_id": camera_id,
    }
    data = analytics.load_stats()
    data.setdefault("records", []).append(record)
    analytics.save_stats(data)

    if _on_stats_callback and API.MAIN_LOOP:
        asyncio.run_coroutine_threadsafe(
            _on_stats_callback(total_interval, record["timestamp"]),
            API.MAIN_LOOP,
        )


def _export_evidence_clips_async(
    completed_cases: list,
    source_video: str,
    csv_logger,
    camera_id: str,
    write_video: bool,
) -> None:
    """Run evidence clip writing in a background thread to avoid blocking the main loop."""
    from red_light import PendingReviewRecorder, ViolationEvidenceRecorder
    try:
        for case, end_frame in completed_cases:
            # Use the recorder's static write method via a temporary instance reference
            # We only need _write_case logic — build a minimal shim
            _write_and_notify_evidence(case, end_frame, Path(source_video), csv_logger, camera_id, write_video)
    except Exception as exc:
        import traceback
        print(f">>> [EXPORT-BG:{camera_id}] Evidence export error: {exc}")
        traceback.print_exc()


def _write_and_notify_evidence(case, end_frame, source_video, csv_logger, camera_id, write_video):
    """Write a single evidence clip and update pending violation record."""
    import cv2 as _cv2
    import re as _re
    try:
        out_stem = f"ID{case.vehicle_id}_{_re.sub(r'[^0-9A-Za-z.-]+', '_', (case.plate_text or 'UNKNOWN').strip()).strip('._') or 'UNKNOWN'}_{case.timestamp}_{case.last_status}"
        from red_light import visual_bbox, VehicleClipSnapshot
        # Determine output path
        evidence_dir = Path(API.VIOLATION_EVIDENCE_DIR) / camera_id
        evidence_dir.mkdir(parents=True, exist_ok=True)
        out_path = evidence_dir / f"{out_stem}.mp4"
        if out_path.exists():
            out_path = out_path.with_name(f"{out_stem}_{case.last_seen_frame}.mp4")

        if write_video:
            cap = _cv2.VideoCapture(str(source_video))
            if cap.isOpened():
                fps = cap.get(_cv2.CAP_PROP_FPS) or 25.0
                w = int(cap.get(_cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(_cv2.CAP_PROP_FRAME_HEIGHT))
                eff_end = end_frame
                if case.disappearance_frame >= 0:
                    wait_frames = round(fps * 4.0)
                    eff_end = max(end_frame, case.disappearance_frame + wait_frames)
                cap.set(_cv2.CAP_PROP_POS_FRAMES, max(0, case.start_frame))
                writer = _cv2.VideoWriter(
                    str(out_path),
                    _cv2.VideoWriter_fourcc(*"mp4v"),
                    fps,
                    (w, h),
                )
                try:
                    fn = max(0, case.start_frame)
                    while fn <= eff_end:
                        ok, img = cap.read()
                        if not ok:
                            break
                        snap = case.snapshots.get(fn)
                        if snap is not None:
                            bx1, by1, bx2, by2 = snap.bbox
                            color = (0, 0, 255) if snap.status in {"VIOLATION", "WRONG_WAY"} else (0, 190, 255)
                            _cv2.rectangle(img, (bx1, by1), (bx2, by2), color, 3)
                        writer.write(img)
                        fn += 1
                finally:
                    cap.release()
                    writer.release()
                # Convert for browser playback (ffmpeg, non-blocking already in thread)
                import shutil
                ffmpeg = shutil.which("ffmpeg")
                if ffmpeg and out_path.exists() and out_path.stat().st_size > 0:
                    import subprocess
                    tmp = out_path.with_name(f"{out_path.stem}.browser_tmp{out_path.suffix}")
                    subprocess.run(
                        [ffmpeg, "-y", "-loglevel", "error", "-i", str(out_path),
                         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)],
                        timeout=60,
                    )
                    if tmp.exists() and tmp.stat().st_size > 0:
                        out_path.unlink(missing_ok=True)
                        tmp.rename(out_path)

        if out_path.exists() or not write_video:
            if csv_logger is not None:
                try:
                    csv_logger.append(case, "VIOLATION", out_path)
                except Exception:
                    pass
            _handle_new_violation(camera_id, out_path)
    except Exception as exc:
        import traceback
        print(f">>> [EXPORT-BG:{camera_id}] _write_and_notify_evidence error: {exc}")
        traceback.print_exc()


def _export_review_clips_async(
    completed_cases: list,
    source_video: str,
    camera_id: str,
    write_video: bool,
) -> None:
    """Run review clip writing in a background thread."""
    import cv2 as _cv2
    import re as _re
    try:
        review_dir = Path(API.PENDING_REVIEW_DIR) / camera_id
        review_dir.mkdir(parents=True, exist_ok=True)
        for case, end_frame in completed_cases:
            plate = _re.sub(r"[^0-9A-Za-z.-]+", "_", (case.plate_text or "UNKNOWN").strip()).strip("._") or "UNKNOWN"
            out_stem = f"ID{case.vehicle_id}_{plate}_{case.timestamp}_{case.last_status}"
            out_path = review_dir / f"{out_stem}.mp4"
            if out_path.exists():
                out_path = out_path.with_name(f"{out_stem}_{case.last_seen_frame}.mp4")

            if write_video:
                cap = _cv2.VideoCapture(str(source_video))
                if cap.isOpened():
                    fps = cap.get(_cv2.CAP_PROP_FPS) or 25.0
                    w = int(cap.get(_cv2.CAP_PROP_FRAME_WIDTH))
                    h = int(cap.get(_cv2.CAP_PROP_FRAME_HEIGHT))
                    eff_end = end_frame
                    if case.disappearance_frame >= 0:
                        wait_frames = round(fps * 4.0)
                        eff_end = max(end_frame, case.disappearance_frame + wait_frames)
                    cap.set(_cv2.CAP_PROP_POS_FRAMES, max(0, case.start_frame))
                    writer = _cv2.VideoWriter(
                        str(out_path),
                        _cv2.VideoWriter_fourcc(*"mp4v"),
                        fps,
                        (w, h),
                    )
                    try:
                        fn = max(0, case.start_frame)
                        while fn <= eff_end:
                            ok, img = cap.read()
                            if not ok:
                                break
                            snap = case.snapshots.get(fn)
                            if snap is not None:
                                bx1, by1, bx2, by2 = snap.bbox
                                _cv2.rectangle(img, (bx1, by1), (bx2, by2), (0, 190, 255), 3)
                            writer.write(img)
                            fn += 1
                    finally:
                        cap.release()
                        writer.release()
                    import shutil, subprocess
                    ffmpeg = shutil.which("ffmpeg")
                    if ffmpeg and out_path.exists() and out_path.stat().st_size > 0:
                        tmp = out_path.with_name(f"{out_path.stem}.browser_tmp{out_path.suffix}")
                        subprocess.run(
                            [ffmpeg, "-y", "-loglevel", "error", "-i", str(out_path),
                             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)],
                            timeout=60,
                        )
                        if tmp.exists() and tmp.stat().st_size > 0:
                            out_path.unlink(missing_ok=True)
                            tmp.rename(out_path)

        # Notify db after all review clips done
        try:
            import db
            db.request_monitoring_reviews_sync()
        except Exception:
            pass
    except Exception as exc:
        import traceback
        print(f">>> [REVIEW-BG:{camera_id}] Review clip export error: {exc}")
        traceback.print_exc()


def _trigger_immediate_violation(camera_id: str, track, frame, plate_text: str, plate_crop=None, v_status=None, crossing_raw_data=None):
    import db
    try:
        with open("trigger_log.txt", "a", encoding="utf-8") as flog:
            flog.write(f"[TRIGGER] Called for {track.track_id} | {plate_text}\n")
        vehicle_id = track.track_id
        camera_name = API.CAMERA_DISPLAY_NAMES.get(camera_id, camera_id)
        
        vis_full = frame.copy()
        import numpy as np
        box = np.round(visual_bbox(track, frame.shape)).astype(int)
        x1, y1, x2, y2 = box
        cv2.rectangle(vis_full, (x1, y1), (x2, y2), (0, 0, 255), 2)
        cv2.putText(vis_full, f"ID {vehicle_id} | {plate_text}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        # Prefer the crossing-moment frame; draw full label with confirmed plate text now
        if crossing_raw_data is not None:
            raw_frame, bbox, class_name, confidence = crossing_raw_data
            cx1, cy1, cx2, cy2 = bbox
            # Build full label with confirmed plate text
            conf_str = f"{confidence:.2f}" if confidence else ""
            parts = [f"ID {vehicle_id}"]
            if class_name:
                parts.append(class_name)
            if conf_str:
                parts.append(conf_str)
            if plate_text and plate_text != "UNKNOWN":
                parts.append(plate_text)
            label = " | ".join(parts)
            # Draw bounding box
            cv2.rectangle(raw_frame, (cx1, cy1), (cx2, cy2), (0, 0, 255), 2)
            # Draw filled label background + text
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.55
            font_thickness = 1
            (tw, th), baseline = cv2.getTextSize(label, font, font_scale, font_thickness)
            lx, ly = cx1, max(cy1 - th - baseline - 6, 0)
            cv2.rectangle(raw_frame, (lx, ly), (lx + tw + 8, ly + th + baseline + 6), (0, 180, 255), cv2.FILLED)
            cv2.putText(raw_frame, label, (lx + 4, ly + th + 2), font, font_scale, (0, 0, 0), font_thickness, cv2.LINE_AA)
            ok_c, buf_c = cv2.imencode('.jpg', raw_frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            buf_full = buf_c.tobytes() if ok_c else None
        else:
            ok, buf_full_arr = cv2.imencode('.jpg', vis_full, [cv2.IMWRITE_JPEG_QUALITY, 85])
            buf_full = buf_full_arr.tobytes() if ok else None

        if buf_full is None:
            return

        full_b64 = base64.b64encode(buf_full).decode()
        
        plate_b64 = ""
        if plate_crop is not None:
            ok_p, buf_p = cv2.imencode('.jpg', plate_crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if ok_p:
                plate_b64 = base64.b64encode(buf_p).decode()
        
        now_dt = datetime.datetime.now()
        now_str = now_dt.strftime("%H:%M:%S %d/%m/%Y")
        timestamp = now_dt.strftime("%Y%m%d_%H%M%S")
        
        out_dir = Path("Data/Camera_Inbox") / f"{camera_id}_violations"
        out_dir.mkdir(parents=True, exist_ok=True)
        
        clean_plate = plate_text.replace(" ", "").replace("?", "").replace("/", "-").replace("\\", "-") if plate_text else "UNKNOWN"
        safe_plate = clean_plate.strip()
        if not safe_plate: safe_plate = "UNKNOWN"
        
        violation_suffix = ""
        if v_status == STATUS_WRONG_WAY:
            violation_suffix = "_WRONG_WAY_VIOLATION"
            
        base_name = f"ID{vehicle_id}_{safe_plate}_{timestamp}{violation_suffix}"
        
        full_img_path = out_dir / f"{base_name}_full.jpg"
        plate_img_path = out_dir / f"{base_name}_plate.jpg"
        
        with open(full_img_path, "wb") as f:
            f.write(buf_full if isinstance(buf_full, bytes) else bytes(buf_full))
        if plate_b64:
            with open(plate_img_path, "wb") as f:
                f.write(buf_p)
        print(
            f">>> [EVIDENCE] saved images | full={full_img_path.as_posix()} "
            f"| plate={(plate_img_path.as_posix() if plate_b64 else 'none')}"
        )

        owner_info = db.resolve_owner_by_plate(safe_plate, db.USERS_DB)
        owner = owner_info["display_name"]
        owner_username = owner_info["username"]
        violation_text = "Đi ngược chiều" if v_status == STATUS_WRONG_WAY else "Vượt đèn đỏ"
        
        record = db.log_pending_violation(
            time_str=now_str,
            plate=safe_plate,
            violation=violation_text,
            owner=owner,
            owner_username=owner_username,
            fine="Pending",
            media_ref="",
            full_image_ref=str(full_img_path.as_posix()),
            plate_image_ref=str(plate_img_path.as_posix()) if plate_b64 else "",
            camera_id=camera_id,
            vehicle_class=getattr(track, "class_name", ""),
        )
        _pending_violation_ids[f"{camera_id}_{vehicle_id}"] = record["id"]

        if API.MAIN_LOOP:
            asyncio.run_coroutine_threadsafe(
                db.push_pending_violation_alert(record, full_b64, plate_b64),
                API.MAIN_LOOP,
            )

        # Official user notifications are sent only after admin approval.
    except Exception as e:
        import traceback
        traceback.print_exc()


def _handle_new_violation(camera_id: str, clip_path: Path) -> None:
    try:
        import db
        
        parts = clip_path.stem.split("_", 2)
        vehicle_str = parts[0]
        vehicle_id = int(vehicle_str[2:]) if vehicle_str.startswith("ID") else -1
        
        record_id = _pending_violation_ids.get(f"{camera_id}_{vehicle_id}")
        if record_id:
            for rec in db.PENDING_VIOLATIONS_DB:
                if rec.get("id") == record_id:
                    rec["media"] = str(clip_path.as_posix())
                    db.save_pending_violations(db.PENDING_VIOLATIONS_DB)
                    db.request_pending_reviews_sync()
                    print(f">>> [PENDING] Updated media for violation {record_id}: {clip_path.name}")
                    break
            else:
                print(f">>> [PENDING] No pending record found for exported video: {clip_path.as_posix()}")
        else:
            print(f">>> [PENDING] No pending id mapped for exported video: {clip_path.as_posix()}")
    except Exception as e:
        print(f"Lỗi khi xử lý vi phạm mới: {e}")
