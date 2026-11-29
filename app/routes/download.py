from flask import Blueprint, send_file, jsonify, Response, request
import os
from app.models.job import JobStore

bp = Blueprint('download', __name__)

@bp.route('/<job_id>/video', methods=['GET'])
def download_video(job_id):
    job = JobStore().get(job_id)
    if not job or job['status'] != 'completed':
        return jsonify({'error': 'Video not ready'}), 404
    
    output_path = job.get('output_video')
    if not output_path or not os.path.exists(output_path):
        return jsonify({'error': 'Video file not found'}), 404
    
    analysis_type = job.get('analysis_type', 'heading')
    prefix = 'passing_analysis' if analysis_type == 'passing' else 'heading_analysis'
    
    return send_file(
        output_path,
        mimetype='video/mp4',
        as_attachment=True,
        download_name=f"{prefix}_{job_id}.mp4",
        conditional=True
    )

@bp.route('/<job_id>/stream', methods=['GET'])
def stream_video(job_id):
    job = JobStore().get(job_id)
    if not job or job['status'] != 'completed':
        return jsonify({'error': 'Video not ready'}), 404
    
    output_path = job.get('output_video')
    if not output_path or not os.path.exists(output_path):
        return jsonify({'error': 'Video file not found'}), 404
    
    file_size = os.path.getsize(output_path)
    range_header = request.headers.get('Range')
    
    if range_header:
        byte_range = range_header.replace('bytes=', '').split('-')
        start = int(byte_range[0]) if byte_range[0] else 0
        end = int(byte_range[1]) if len(byte_range) > 1 and byte_range[1] else file_size - 1
        end = min(end, file_size - 1)
        chunk_size = end - start + 1
        
        def generate_partial():
            with open(output_path, 'rb') as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = f.read(min(remaining, 8192))
                    if not data: break
                    remaining -= len(data)
                    yield data
        
        return Response(
            generate_partial(),
            status=206,
            mimetype='video/mp4',
            headers={
                'Content-Range': f'bytes {start}-{end}/{file_size}',
                'Accept-Ranges': 'bytes',
                'Content-Length': str(chunk_size),
                'Cache-Control': 'no-cache'
            }
        )
    
    def generate_full():
        with open(output_path, 'rb') as f:
            while True:
                data = f.read(8192)
                if not data: break
                yield data
                
    return Response(
        generate_full(),
        mimetype='video/mp4',
        headers={
            'Content-Length': str(file_size),
            'Accept-Ranges': 'bytes',
            'Cache-Control': 'no-cache'
        }
    )

@bp.route('/<job_id>/info', methods=['GET'])
def get_video_info(job_id):
    job = JobStore().get(job_id)
    if not job: return jsonify({'error': 'Job not found'}), 404
    output_path = job.get('output_video')
    if not output_path or not os.path.exists(output_path): return jsonify({'error': 'File not found'}), 404
    
    return jsonify({
        'size_mb': round(os.path.getsize(output_path) / (1024*1024), 2),
        'format': 'mp4',
        'stream_url': f'/api/download/{job_id}/stream'
    }), 200