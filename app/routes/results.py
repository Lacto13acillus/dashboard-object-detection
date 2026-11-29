# app/routes/results.py
from flask import Blueprint, jsonify
from app.models.job import JobStore

bp = Blueprint('results', __name__)
job_store = JobStore()

@bp.route('/<job_id>', methods=['GET'])
def get_results(job_id):
    """Ambil hasil statistics dan events."""
    job = job_store.get(job_id)
    if not job:
        return jsonify({'error': 'Job not found'}), 404
    
    if job['status'] != 'completed':
        return jsonify({
            'job_id': job_id,
            'status': job['status'],
            'progress': job.get('progress', 0),
            'message': 'Processing not yet completed'
        }), 200
    
    analysis_type = job.get('analysis_type', 'heading')
    
    if analysis_type == 'passing':
        return jsonify({
            'job_id': job_id,
            'status': 'completed',
            'analysis_type': 'passing',
            'stats': job.get('stats'),
            'pass_events': job.get('pass_events', []),
            'output_video_url': f"/api/download/{job_id}/video"
        }), 200
    else:
        return jsonify({
            'job_id': job_id,
            'status': 'completed',
            'analysis_type': 'heading',
            'stats': job.get('stats'),
            'heading_events': job.get('heading_events', []),
            'output_video_url': f"/api/download/{job_id}/video"
        }), 200