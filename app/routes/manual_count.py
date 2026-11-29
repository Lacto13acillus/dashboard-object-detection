# app/routes/manual_count.py
# Blueprint untuk Manual Counting — user upload video lalu input hasil counting sendiri.
# footprint.type diset menjadi 'by admin'.
from flask import Blueprint, request, jsonify, Response
import os
import uuid as uuid_lib
import logging
import requests as http_requests
from app.models.job import JobStore
from app.models.total_result import TotalResult
from app.models.player_result import PlayerResult
from app.models.footprint import Footprint
from app.utils.extensions import db
from app.services.s3_service import upload_video_to_s3, generate_s3_key

logger = logging.getLogger(__name__)

MAX_VIDEO_SIZE_MB = int(os.getenv('MAX_VIDEO_SIZE_MB', '500'))

manual_count_bp = Blueprint('manual_count', __name__, url_prefix='/api/manual-count')

print("[MANUAL_COUNT] ✅ manual_count_bp blueprint loaded successfully")


@manual_count_bp.route('/test', methods=['GET'])
def test():
    """Endpoint test sederhana untuk verifikasi blueprint terdaftar."""
    print("[MANUAL_COUNT] /api/manual-count/test dipanggil")
    return jsonify({'status': 'ok', 'message': 'Manual Count blueprint aktif!'})


@manual_count_bp.route('/upload', methods=['POST'])
def upload():
    """Upload video file untuk manual counting."""
    print("[MANUAL_COUNT] === /api/manual-count/upload dipanggil ===")
    print(f"[MANUAL_COUNT] request.files keys: {list(request.files.keys())}")

    if 'video' not in request.files:
        print("[MANUAL_COUNT] ERROR: 'video' tidak ada di request.files")
        return jsonify({'error': 'No video file'}), 400
    file = request.files['video']
    if not file.filename:
        print("[MANUAL_COUNT] ERROR: filename kosong")
        return jsonify({'error': 'No selected file'}), 400

    os.makedirs('static/uploads', exist_ok=True)
    input_path = os.path.join('static/uploads', file.filename)
    file.save(input_path)
    print(f"[MANUAL_COUNT] File saved: {input_path}")

    job_id = JobStore.create_job('manual', input_path, file.filename)
    print(f"[MANUAL_COUNT] Job created: {job_id}")

    return jsonify({'job_id': job_id, 'message': 'Upload berhasil'})


@manual_count_bp.route('/upload-url', methods=['POST'])
def upload_url():
    """Download video dari URL lalu buat job untuk manual counting."""
    print("[MANUAL_COUNT] === /api/manual-count/upload-url dipanggil ===")

    data = request.json or {}
    video_url = data.get('video_url', '').strip()

    if not video_url:
        return jsonify({'error': 'video_url wajib diisi'}), 400
    if not video_url.startswith(('http://', 'https://')):
        return jsonify({'error': 'URL harus dimulai dengan http:// atau https://'}), 400

    # Tentukan filename dari URL atau generate UUID
    try:
        from urllib.parse import urlparse, unquote
        parsed = urlparse(video_url)
        url_filename = os.path.basename(unquote(parsed.path))
        valid_exts = ('.mp4', '.avi', '.mov', '.mkv', '.webm')
        if not any(url_filename.lower().endswith(ext) for ext in valid_exts):
            url_filename = f"{uuid_lib.uuid4().hex[:12]}.mp4"
    except Exception:
        url_filename = f"{uuid_lib.uuid4().hex[:12]}.mp4"

    print(f"[MANUAL_COUNT] URL: {video_url}")
    print(f"[MANUAL_COUNT] Target filename: {url_filename}")

    # Download video dengan streaming
    try:
        resp = http_requests.get(video_url, stream=True, timeout=30,
                                  headers={'User-Agent': 'Mozilla/5.0'})
        resp.raise_for_status()

        content_length = resp.headers.get('Content-Length')
        if content_length and int(content_length) > MAX_VIDEO_SIZE_MB * 1024 * 1024:
            return jsonify({
                'error': f'Video terlalu besar. Maksimal {MAX_VIDEO_SIZE_MB}MB'
            }), 400

        os.makedirs('static/uploads', exist_ok=True)
        input_path = os.path.join('static/uploads', url_filename)

        downloaded = 0
        max_bytes = MAX_VIDEO_SIZE_MB * 1024 * 1024
        with open(input_path, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        f.close()
                        os.remove(input_path)
                        return jsonify({
                            'error': f'Video terlalu besar. Maksimal {MAX_VIDEO_SIZE_MB}MB'
                        }), 400
                    f.write(chunk)

        print(f"[MANUAL_COUNT] Video downloaded: {input_path} ({downloaded / 1024 / 1024:.1f}MB)")

    except http_requests.exceptions.Timeout:
        return jsonify({'error': 'Timeout: server tidak merespon dalam 30 detik'}), 408
    except http_requests.exceptions.ConnectionError:
        return jsonify({'error': 'Gagal terhubung ke URL. Periksa URL dan coba lagi.'}), 400
    except http_requests.exceptions.HTTPError as e:
        return jsonify({'error': f'Server mengembalikan error: {e.response.status_code}'}), 400
    except Exception as e:
        return jsonify({'error': f'Gagal download video: {str(e)}'}), 500

    job_id = JobStore.create_job('manual', input_path, url_filename)
    print(f"[MANUAL_COUNT] Job created from URL: {job_id}")

    return jsonify({
        'job_id': job_id,
        'message': f'Video dari URL berhasil didownload ({downloaded / 1024 / 1024:.1f}MB)'
    })


@manual_count_bp.route('/submit', methods=['POST'])
def submit_manual_count():
    """Submit hasil manual counting dari admin.

    Menyimpan total_result + player_result ke database,
    dan set footprint.type = 'by admin'.

    Body JSON:
    {
        "job_id": "xxx",
        "footprint_id": "yyy",
        "total_passing": 10,
        "passing_sukses": 8,
        "passing_gagal": 2,
        "player_results": [
            {"player": "Player 1", "total_passing": 5, "passing_sukses": 4, "passing_gagal": 1},
            ...
        ]
    }
    """
    print("[MANUAL_COUNT] === /api/manual-count/submit dipanggil ===")

    data = request.get_json()
    if not data:
        return jsonify({'error': 'Request body harus JSON'}), 400

    job_id = data.get('job_id')
    footprint_id = data.get('footprint_id')
    total_passing = data.get('total_passing')
    passing_sukses = data.get('passing_sukses')
    passing_gagal = data.get('passing_gagal')
    player_results_data = data.get('player_results', [])

    print(f"[MANUAL_COUNT] job_id={job_id}, footprint_id={footprint_id}")
    print(f"[MANUAL_COUNT] total={total_passing}, sukses={passing_sukses}, gagal={passing_gagal}")
    print(f"[MANUAL_COUNT] players: {len(player_results_data)}")

    # Validasi
    if total_passing is None or passing_sukses is None or passing_gagal is None:
        return jsonify({'error': 'Field total_passing, passing_sukses, passing_gagal wajib diisi'}), 400

    try:
        total_passing = int(total_passing)
        passing_sukses = int(passing_sukses)
        passing_gagal = int(passing_gagal)
    except (ValueError, TypeError):
        return jsonify({'error': 'Semua field harus berupa angka integer'}), 400

    if total_passing < 0 or passing_sukses < 0 or passing_gagal < 0:
        return jsonify({'error': 'Nilai tidak boleh negatif'}), 400

    # Duplicate guard: cek apakah footprint ini sudah pernah di-count
    if footprint_id:
        existing_result = TotalResult.query.filter_by(
            footprint=footprint_id, status='generated'
        ).first()
        if existing_result:
            print(f"[MANUAL_COUNT] ⛔ Duplicate guard: footprint {footprint_id} sudah di-count")
            return jsonify({
                'error': f'Training category ini sudah pernah dianalisis (result: {existing_result.id}). Tidak bisa diproses ulang.',
                'existing_result_id': str(existing_result.id)
            }), 409

    # Hitung akurasi
    akurasi = TotalResult.calculate_accuracy(total_passing, passing_sukses)

    result_id = None
    try:
        # 1. Save total_result
        new_record = TotalResult(
            total_passing=total_passing,
            passing_sukses=passing_sukses,
            passing_gagal=passing_gagal,
            akurasi_passing=akurasi,
            status='generated',
            parent_id=None,
            footprint=footprint_id
        )
        db.session.add(new_record)
        db.session.commit()
        result_id = new_record.id
        print(f"[MANUAL_COUNT] ✅ Total result saved: {result_id}")

        # 2. Save player_results
        saved_players = []
        for pr in player_results_data:
            p_name = pr.get('player', '').strip()
            if not p_name:
                continue
            p_total = int(pr.get('total_passing', 0))
            p_sukses = int(pr.get('passing_sukses', 0))
            p_gagal = int(pr.get('passing_gagal', 0))
            p_akurasi = PlayerResult.calculate_accuracy(p_total, p_sukses)

            player_record = PlayerResult(
                total_result_id=result_id,
                player=p_name,
                total_passing=p_total,
                passing_sukses=p_sukses,
                passing_gagal=p_gagal,
                akurasi_passing=p_akurasi,
                status='generated',
                footprint=footprint_id
            )
            db.session.add(player_record)
            saved_players.append({
                'player': p_name,
                'total_passing': p_total,
                'passing_sukses': p_sukses,
                'passing_gagal': p_gagal,
                'akurasi_passing': p_akurasi,
            })

        if saved_players:
            db.session.commit()
            print(f"[MANUAL_COUNT] ✅ {len(saved_players)} player results saved")

        # 3. Upload video ke S3 & update footprint
        if footprint_id:
            try:
                fp_record = Footprint.query.filter_by(footprint=footprint_id).first()
                if not fp_record:
                    print(f"[MANUAL_COUNT] Footprint {footprint_id} not found in DB.")
                    from app.routes.footprint import CHAMPION_API_URL, CHAMPION_API_TOKEN, CHAMPION_API_ENABLED, _safe_upsert_footprints
                    if CHAMPION_API_ENABLED:
                        headers = {
                            'User-Agent': 'Football-Analysis-API/1.0',
                            'Accept': 'application/json',
                        }
                        if CHAMPION_API_TOKEN:
                            headers['Authorization'] = f'Bearer {CHAMPION_API_TOKEN}'
                        try:
                            resp = http_requests.get(CHAMPION_API_URL, headers=headers, timeout=15)
                            if resp.ok:
                                footprints_list = resp.json().get('data', [])
                                _safe_upsert_footprints(footprints_list)
                                fp_record = Footprint.query.filter_by(footprint=footprint_id).first()
                        except Exception as fetch_err:
                            print(f"[MANUAL_COUNT] Gagal fetch footprint dari Champion API: {fetch_err}")
                    else:
                        print(f"[MANUAL_COUNT] Champion API disabled — skipping external sync for {footprint_id}")

                if fp_record:
                    fp_record.type = 'by admin'

                    # Upload video ke S3 dan set media_after
                    s3_url = None
                    if job_id:
                        job = JobStore.get_job(job_id)
                        if job and job.get('input_path') and os.path.exists(job['input_path']):
                            try:
                                s3_key = generate_s3_key('manual', job_id, os.path.basename(job['input_path']))
                                s3_url = upload_video_to_s3(job['input_path'], s3_key)
                                if s3_url:
                                    print(f"[MANUAL_COUNT] ✅ Video uploaded to S3: {s3_url}")
                            except Exception as s3_err:
                                print(f"[MANUAL_COUNT] ⚠️ S3 upload error: {s3_err}")
                                logger.error(f"S3 upload failed for manual_count job {job_id}: {s3_err}")

                            # Gunakan S3 URL jika tersedia, fallback ke local path
                            fp_record.media_after = s3_url if s3_url else os.path.abspath(job['input_path'])

                    db.session.commit()
                    print(f"[MANUAL_COUNT] ✅ Footprint {footprint_id} type='by admin', media_after updated")
                else:
                    print(f"[MANUAL_COUNT] ⚠️ Footprint {footprint_id} not found in DB")
            except Exception as fp_err:
                db.session.rollback()
                print(f"[MANUAL_COUNT] ⚠️ Gagal update footprint: {fp_err}")
                logger.error(f"Failed to update footprint {footprint_id}: {fp_err}")

        return jsonify({
            'status': 'success',
            'message': 'Hasil manual counting berhasil disimpan',
            'result_id': str(result_id),
            'total_result': {
                'id': str(result_id),
                'total_passing': total_passing,
                'passing_sukses': passing_sukses,
                'passing_gagal': passing_gagal,
                'akurasi_passing': akurasi,
            },
            'player_results': saved_players,
        })

    except Exception as db_err:
        db.session.rollback()
        print(f"[MANUAL_COUNT] ⚠️ Gagal save ke DB: {db_err}")
        logger.error(f"Failed to save manual count: {db_err}")
        return jsonify({'error': f'Gagal menyimpan: {str(db_err)}'}), 500


@manual_count_bp.route('/preview/<job_id>', methods=['GET'])
def preview(job_id):
    """Stream video original (tanpa annotation) dengan Range Request support."""
    job = JobStore.get_job(job_id)
    if not job or not job.get('input_path') or not os.path.exists(job['input_path']):
        return jsonify({'error': 'Video tidak ditemukan'}), 404

    path = job['input_path']
    file_size = os.path.getsize(path)
    range_header = request.headers.get('Range')

    if range_header:
        try:
            byte_range = range_header.replace('bytes=', '').split('-')
            start = int(byte_range[0]) if byte_range[0] else 0
            end = int(byte_range[1]) if len(byte_range) > 1 and byte_range[1] else file_size - 1
        except (ValueError, IndexError):
            start, end = 0, file_size - 1
        end = min(end, file_size - 1)
        chunk_size = end - start + 1

        def generate_partial():
            with open(path, 'rb') as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = f.read(min(remaining, 65536))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return Response(generate_partial(), status=206, mimetype='video/mp4',
                        headers={'Content-Range': f'bytes {start}-{end}/{file_size}',
                                 'Accept-Ranges': 'bytes', 'Content-Length': str(chunk_size),
                                 'Cache-Control': 'no-cache'})

    def generate_full():
        with open(path, 'rb') as f:
            while True:
                data = f.read(65536)
                if not data:
                    break
                yield data

    return Response(generate_full(), status=200, mimetype='video/mp4',
                    headers={'Content-Length': str(file_size), 'Accept-Ranges': 'bytes',
                             'Cache-Control': 'no-cache'})
