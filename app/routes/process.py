from flask import Blueprint, request, jsonify, current_app
import os
import cv2
import threading
import logging
from datetime import datetime
from app.services.heading_processor import run_heading_pipeline
from app.services.passing_processor import run_passing_pipeline
from app.models.job import JobStore

logger = logging.getLogger(__name__)
bp = Blueprint('process', __name__)
job_store = JobStore()

def get_video_fps(video_path: str) -> int:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened(): return 30
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return int(round(fps)) if 0 < fps <= 120 else 30

@bp.route('/<job_id>', methods=['POST'])
def start_processing(job_id):
    payload = request.json or {}
    input_path = payload.get('input_path')
    if not input_path:
        return jsonify({'error': 'input_path required'}), 400

    input_path_abs = os.path.abspath(os.path.join(current_app.root_path, '..', input_path)) if not os.path.isabs(input_path) else input_path
    if not os.path.exists(input_path_abs):
        return jsonify({'error': 'File not found'}), 404

    actual_fps = get_video_fps(input_path_abs)

    # Determine analysis type and model
    analysis_type = payload.get('analysis_type', 'heading')
    player_names = payload.get('player_names', [])
    detection_mode = payload.get('detection_mode', 'manual')

    if analysis_type == 'passing':
        model_path = current_app.config.get('MODEL_PATH_PASSING')
    else:
        model_path = current_app.config.get('MODEL_PATH')

    if not model_path or not os.path.exists(os.path.abspath(model_path)):
        return jsonify({'error': f'Model path invalid: {model_path}'}), 500

    output_folder = os.path.abspath(os.path.join(current_app.root_path, '..', current_app.config.get('OUTPUT_FOLDER', 'static/outputs')))
    os.makedirs(output_folder, exist_ok=True)
    output_path = os.path.join(output_folder, f"{job_id}_output.mp4")

    job_store.create(job_id, {
        'status': 'queued',
        'analysis_type': analysis_type,
        'input_path': input_path_abs,
        'output_path': output_path,
        'model_path': os.path.abspath(model_path),
        'fps': actual_fps,
        'player_names': player_names,
        'created_at': datetime.utcnow().isoformat()
    })

    def background_task():
        try:
            job_store.update(job_id, {'status': 'processing', 'progress': 0})

            if analysis_type == 'passing':
                result = run_passing_pipeline(
                    input_path=input_path_abs,
                    output_path=output_path,
                    job_id=job_id,
                    model_path=os.path.abspath(model_path),
                    player_names=player_names,
                    detection_mode=detection_mode,
                    fps=actual_fps,
                    use_stub=True,
                    config_overrides={
                        "debug_trajectory": False,
                        "show_stats_panel": True,
                        "output_format": "mp4"
                    }
                )
            else:
                result = run_heading_pipeline(
                    input_path=input_path_abs,
                    output_path=output_path,
                    job_id=job_id,
                    model_path=os.path.abspath(model_path),
                    fps=actual_fps,
                    use_stub=True,
                    config_overrides={
                        "head_bbox_margin": 20.0, "max_head_ball_center_distance": 80.0,
                        "max_approach_distance": 200.0, "min_approach_frames": 2,
                        "cooldown_frames": 25, "max_approach_duration_sec": 4.0,
                        "min_away_frames": 5, "debug_trajectory": False,
                        "show_stats_panel": True, "output_format": "mp4"
                    }
                )
            job_store.update(job_id, result)
        except Exception as e:
            logger.error(f"[{job_id}] Error: {str(e)}", exc_info=True)
            job_store.update(job_id, {'status': 'failed', 'error': str(e)})

    threading.Thread(target=background_task, daemon=True).start()
    return jsonify({'job_id': job_id, 'status': 'queued', 'message': 'Processing started'}), 202

@bp.route('/<job_id>/status', methods=['GET'])
def get_status(job_id):
    job = job_store.get(job_id)
    if not job: return jsonify({'error': 'Job not found'}), 404
    return jsonify(job), 200