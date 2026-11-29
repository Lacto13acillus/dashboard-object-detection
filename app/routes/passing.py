# app/routes/passing.py
# Blueprint untuk Passing Analytics — mengikuti pola heading.py
from flask import Blueprint, request, jsonify, send_file, Response
import os
import uuid as uuid_lib
import logging
import requests as http_requests
from app.models.job import JobStore
from app.models.total_result import TotalResult
from app.models.player_result import PlayerResult
from app.models.footprint import Footprint
from app.utils.extensions import db
from app.services.passing_processor import run_passing_pipeline
from app.services.s3_service import upload_video_to_s3, generate_s3_key

logger = logging.getLogger(__name__)

MAX_VIDEO_SIZE_MB = int(os.getenv('MAX_VIDEO_SIZE_MB', '500'))

passing_bp = Blueprint('passing', __name__, url_prefix='/api/passing')

print("[PASSING] ✅ passing_bp blueprint loaded successfully")


@passing_bp.route('/test', methods=['GET'])
def test():
    """Endpoint test sederhana untuk verifikasi blueprint terdaftar."""
    print("[PASSING] /api/passing/test dipanggil")
    return jsonify({'status': 'ok', 'message': 'Passing blueprint aktif!'})


@passing_bp.route('/upload', methods=['POST'])
def upload():
    print("[PASSING] === /api/passing/upload dipanggil ===")
    print(f"[PASSING] request.files keys: {list(request.files.keys())}")

    if 'video' not in request.files:
        print("[PASSING] ERROR: 'video' tidak ada di request.files")
        return jsonify({'error': 'No video file'}), 400
    file = request.files['video']
    if not file.filename:
        print("[PASSING] ERROR: filename kosong")
        return jsonify({'error': 'No selected file'}), 400

    os.makedirs('static/uploads', exist_ok=True)
    input_path = os.path.join('static/uploads', file.filename)
    file.save(input_path)
    print(f"[PASSING] File saved: {input_path}")

    job_id = JobStore.create_job('passing', input_path, file.filename)
    print(f"[PASSING] Job created: {job_id}")
    print(f"[PASSING] Job data: {JobStore.get_job(job_id)}")

    return jsonify({'job_id': job_id, 'message': 'Upload berhasil'})


@passing_bp.route('/upload-url', methods=['POST'])
def upload_url():
    """Download video dari URL lalu buat job — flow selanjutnya sama dengan upload biasa."""
    print("[PASSING] === /api/passing/upload-url dipanggil ===")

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
        # Pastikan ada extension video
        valid_exts = ('.mp4', '.avi', '.mov', '.mkv', '.webm')
        if not any(url_filename.lower().endswith(ext) for ext in valid_exts):
            url_filename = f"{uuid_lib.uuid4().hex[:12]}.mp4"
    except Exception:
        url_filename = f"{uuid_lib.uuid4().hex[:12]}.mp4"

    print(f"[PASSING] URL: {video_url}")
    print(f"[PASSING] Target filename: {url_filename}")

    # Download video dengan streaming
    try:
        resp = http_requests.get(video_url, stream=True, timeout=30,
                                  headers={'User-Agent': 'Mozilla/5.0'})
        resp.raise_for_status()

        # Cek content-length jika tersedia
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

        print(f"[PASSING] Video downloaded: {input_path} ({downloaded / 1024 / 1024:.1f}MB)")

    except http_requests.exceptions.Timeout:
        return jsonify({'error': 'Timeout: server tidak merespon dalam 30 detik'}), 408
    except http_requests.exceptions.ConnectionError:
        return jsonify({'error': 'Gagal terhubung ke URL. Periksa URL dan coba lagi.'}), 400
    except http_requests.exceptions.HTTPError as e:
        return jsonify({'error': f'Server mengembalikan error: {e.response.status_code}'}), 400
    except Exception as e:
        return jsonify({'error': f'Gagal download video: {str(e)}'}), 500

    job_id = JobStore.create_job('passing', input_path, url_filename)
    print(f"[PASSING] Job created from URL: {job_id}")
    print(f"[PASSING] Job data: {JobStore.get_job(job_id)}")

    return jsonify({'job_id': job_id, 'message': f'Video dari URL berhasil didownload ({downloaded / 1024 / 1024:.1f}MB)'})


@passing_bp.route('/process/<job_id>', methods=['POST'])
def process(job_id):
    print(f"\n[PASSING] === /api/passing/process/{job_id} dipanggil ===")

    job = JobStore.get_job(job_id)
    print(f"[PASSING] Job lookup: {job}")

    if not job:
        print(f"[PASSING] ERROR: Job {job_id} tidak ditemukan!")
        print(f"[PASSING] Semua jobs: {list(JobStore.jobs.keys())}")
        return jsonify({'error': 'Job tidak ditemukan'}), 400

    if job.get('mode') != 'passing':
        print(f"[PASSING] ERROR: mode={job.get('mode')}, expected 'passing'")
        return jsonify({'error': f"Mode salah: {job.get('mode')}"}), 400

    payload = request.json or {}
    detection_mode = payload.get('detection_mode', 'manual')
    player_names = payload.get('player_names', [])
    ocr_engine = payload.get('ocr_engine', 'easyocr')
    footprint_id = payload.get('footprint_id')  # FK ke footprint_footprint
    print(f"[PASSING] Footprint ID: {footprint_id}")

    # === Duplicate Guard: cek apakah footprint ini sudah pernah di-count ===
    if footprint_id:
        existing_result = TotalResult.query.filter_by(
            footprint=footprint_id, status='generated'
        ).first()
        if existing_result:
            print(f"[PASSING] ⛔ Duplicate guard: footprint {footprint_id} sudah di-count (result_id={existing_result.id})")
            return jsonify({
                'error': f'Training category ini sudah pernah dianalisis (result: {existing_result.id}). Tidak bisa diproses ulang.',
                'existing_result_id': str(existing_result.id)
            }), 409
    print(f"[PASSING] Detection mode: {detection_mode}")
    print(f"[PASSING] OCR engine: {ocr_engine}")
    print(f"[PASSING] Player names: {player_names}")

    model_path = os.getenv('PASSING_MODEL_PATH', 'static/models/passing.pt')
    print(f"[PASSING] Model path: {model_path}")
    print(f"[PASSING] Model exists: {os.path.exists(model_path)}")

    if not os.path.exists(model_path):
        print(f"[PASSING] ERROR: Model tidak ditemukan: {model_path}")
        return jsonify({'error': f'Model tidak ditemukan: {model_path}'}), 500

    output_path = os.path.abspath(f"static/outputs/passing/{job_id}_passing_output.mp4")
    stub_path = os.path.abspath(f"static/stubs/passing/{job_id}_tracks.pkl")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    os.makedirs(os.path.dirname(stub_path), exist_ok=True)

    input_path = job.get('input_path')
    print(f"[PASSING] Input path: {input_path}")
    print(f"[PASSING] Input exists: {os.path.exists(input_path) if input_path else False}")

    if not input_path or not os.path.exists(input_path):
        print(f"[PASSING] ERROR: Input video tidak ditemukan!")
        return jsonify({'error': 'Input video tidak ditemukan'}), 404

    print(f"[PASSING] Output path: {output_path}")
    print(f"[PASSING] Stub path: {stub_path}")
    print(f"[PASSING] Memulai run_passing_pipeline...")

    try:
        result = run_passing_pipeline(
            input_path=input_path,
            output_path=output_path,
            job_id=job_id,
            model_path=model_path,
            player_names=player_names,
            detection_mode=detection_mode,
            ocr_engine=ocr_engine,
            fps=30,
            use_stub=False,
            stub_path=stub_path
        )

        print(f"[PASSING] Pipeline selesai. Status: {result.get('status')}")
        print(f"[PASSING] Stats: {result.get('stats')}")
        if result.get('error'):
            print(f"[PASSING] ERROR dari pipeline: {result['error']}")

        result['output_video'] = output_path
        JobStore.update_job(job_id, result)

        # === Upload video ke S3 ===
        s3_url = None
        s3_url_before = None  # S3 URL untuk video original (before counting)
        if result.get('status') != 'failed' and os.path.exists(output_path):
            try:
                s3_key = generate_s3_key('passing', job_id, os.path.basename(output_path))
                s3_url = upload_video_to_s3(output_path, s3_key)
                if s3_url:
                    result['s3_url'] = s3_url
                    print(f"[PASSING] ✅ Video (after) uploaded to S3: {s3_url}")
                else:
                    print(f"[PASSING] ⚠️ S3 upload (after) failed, using local path")
            except Exception as s3_err:
                print(f"[PASSING] ⚠️ S3 upload (after) error: {s3_err}")
                logger.error(f"S3 upload failed for job {job_id}: {s3_err}")

            # Upload video original (before counting) ke S3
            try:
                if os.path.exists(input_path):
                    before_key = generate_s3_key('passing', job_id, f'before_{os.path.basename(input_path)}')
                    s3_url_before = upload_video_to_s3(input_path, before_key)
                    if s3_url_before:
                        result['s3_url_before'] = s3_url_before
                        print(f"[PASSING] ✅ Video (before) uploaded to S3: {s3_url_before}")
                    else:
                        print(f"[PASSING] ⚠️ S3 upload (before) failed")
            except Exception as s3_err:
                print(f"[PASSING] ⚠️ S3 upload (before) error: {s3_err}")
                logger.error(f"S3 upload (before) failed for job {job_id}: {s3_err}")

        # === Auto-save ke database total_result ===
        result_id = None
        stats = result.get('stats')
        if stats and result.get('status') != 'failed':
            try:
                # Safety net: pastikan footprint ada di DB sebelum INSERT total_result (FK constraint)
                if footprint_id:
                    fp_exists = Footprint.query.filter_by(footprint=footprint_id).first()
                    if not fp_exists:
                        print(f"[PASSING] ⚠️ Footprint {footprint_id} tidak ada di DB, membuat record minimal...")
                        try:
                            from datetime import datetime, timezone as tz
                            fp_new = Footprint(
                                footprint=footprint_id,
                                media=None,
                                training_id=footprint_id[:60],  # placeholder
                                category_id='passing',
                                created_at=datetime.now(tz.utc),
                                updated_at=datetime.now(tz.utc),
                            )
                            db.session.add(fp_new)
                            db.session.commit()
                            print(f"[PASSING] ✅ Footprint record minimal berhasil dibuat: {footprint_id}")
                        except Exception as fp_create_err:
                            db.session.rollback()
                            print(f"[PASSING] ⚠️ Gagal buat footprint minimal: {fp_create_err}")
                            logger.error(f"Failed to create minimal footprint {footprint_id}: {fp_create_err}")

                total_p = stats.get('total_passes', 0)
                sukses = stats.get('successful_passes', 0)
                gagal = stats.get('failed_passes', 0)
                akurasi = TotalResult.calculate_accuracy(total_p, sukses)

                new_record = TotalResult(
                    total_passing=total_p,
                    passing_sukses=sukses,
                    passing_gagal=gagal,
                    akurasi_passing=akurasi,
                    status='generated',
                    parent_id=None,
                    footprint=footprint_id  # FK ke footprint_footprint
                )
                db.session.add(new_record)
                db.session.commit()
                result_id = new_record.id
                print(f"[PASSING] ✅ Result saved to DB: {result_id}")
                logger.info(f"Result saved to total_result: {result_id}")

                # === Auto-save per-player stats ke player_result ===
                per_player = stats.get('per_player', {})
                if per_player and result_id:
                    for player_name, ps in per_player.items():
                        p_total = ps.get('total', 0)
                        p_sukses = ps.get('success', 0)
                        p_gagal = ps.get('failed', 0)
                        p_akurasi = PlayerResult.calculate_accuracy(p_total, p_sukses)

                        player_record = PlayerResult(
                            total_result_id=result_id,
                            player=str(player_name),
                            total_passing=p_total,
                            passing_sukses=p_sukses,
                            passing_gagal=p_gagal,
                            akurasi_passing=p_akurasi,
                            status='generated',
                            footprint=footprint_id  # FK ke footprint_footprint
                        )
                        db.session.add(player_record)
                    db.session.commit()
                    print(f"[PASSING] ✅ {len(per_player)} player results saved to DB")
                    logger.info(f"{len(per_player)} player results saved for total_result: {result_id}")

                # === Update footprint media_after, media (before), & type ===
                if footprint_id:
                    try:
                        fp_record = Footprint.query.filter_by(footprint=footprint_id).first()
                        if fp_record:
                            # Gunakan S3 URL jika tersedia, fallback ke local path
                            fp_record.media_after = s3_url if s3_url else output_path
                            # Update media (before) dengan S3 URL atau local path
                            if s3_url_before:
                                fp_record.media = s3_url_before
                            elif os.path.exists(input_path):
                                fp_record.media = os.path.abspath(input_path)
                            fp_record.type = detection_mode  # "manual" atau "auto"
                            db.session.commit()
                            print(f"[PASSING] ✅ Footprint {footprint_id} media, media_after & type updated")
                        else:
                            print(f"[PASSING] ⚠️ Footprint {footprint_id} not found in DB")
                    except Exception as fp_err:
                        db.session.rollback()
                        print(f"[PASSING] ⚠️ Gagal update footprint: {fp_err}")
                        logger.error(f"Failed to update footprint {footprint_id}: {fp_err}")

            except Exception as db_err:
                db.session.rollback()
                print(f"[PASSING] ⚠️ Gagal save ke DB: {db_err}")
                logger.error(f"Failed to save result to DB: {db_err}")

        response = dict(result)
        if result_id:
            response['result_id'] = str(result_id)

        return jsonify(response)

    except Exception as e:
        import traceback
        print(f"[PASSING] EXCEPTION: {str(e)}")
        traceback.print_exc()
        return jsonify({'error': str(e), 'status': 'failed'}), 500


@passing_bp.route('/results/<job_id>', methods=['GET'])
def results(job_id):
    print(f"[PASSING] /api/passing/results/{job_id} dipanggil")
    job = JobStore.get_job(job_id)
    return jsonify(job) if job else (jsonify({'error': 'Job not found'}), 404)


@passing_bp.route('/download/<job_id>', methods=['GET'])
def download(job_id):
    job = JobStore.get_job(job_id)
    if not job or not job.get('output_video') or not os.path.exists(job['output_video']):
        return jsonify({'error': 'Video belum siap'}), 404
    return send_file(job['output_video'], as_attachment=True,
                     download_name=f"passing_{job_id}.mp4", mimetype='video/mp4')


@passing_bp.route('/preview/<job_id>', methods=['GET'])
def preview(job_id):
    """Stream video dengan Range Request support."""
    job = JobStore.get_job(job_id)
    if not job or not job.get('output_video') or not os.path.exists(job['output_video']):
        return jsonify({'error': 'Video belum siap'}), 404

    path = job['output_video']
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
                    if not data: break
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
                if not data: break
                yield data

    return Response(generate_full(), status=200, mimetype='video/mp4',
                    headers={'Content-Length': str(file_size), 'Accept-Ranges': 'bytes',
                             'Cache-Control': 'no-cache'})
