# app/routes/youtube.py
# Blueprint untuk YouTube upload — endpoints untuk OAuth login dan upload video ke YouTube.

import os
import logging
from flask import Blueprint, jsonify, request, redirect, url_for

from app.utils.extensions import db
from app.models.footprint import Footprint
from app.models.total_result import TotalResult
from app.models.player_result import PlayerResult

logger = logging.getLogger(__name__)

youtube_bp = Blueprint('youtube', __name__, url_prefix='/api/youtube')

print("[YOUTUBE] ✅ youtube_bp blueprint loaded successfully")


@youtube_bp.route('/auth-status', methods=['GET'])
def auth_status():
    """Check if YouTube OAuth2 is authenticated."""
    try:
        from app.services.youtube_service import get_auth_status
        status = get_auth_status()
        response = jsonify(status)
        # Prevent caching — auth status must always be fresh
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        return response
    except Exception as e:
        logger.error(f"[YOUTUBE] Error checking auth status: {e}")
        return jsonify({
            'authenticated': False,
            'message': f'Error: {str(e)}'
        }), 500


@youtube_bp.route('/auth', methods=['GET', 'POST'])
def trigger_auth():
    """Redirect user ke Google OAuth2 login page.
    
    GET:  Langsung redirect ke Google (dipakai dari browser/frontend).
    POST: Return JSON berisi auth_url (dipakai dari API client).
    """
    try:
        from app.services.youtube_service import create_auth_url
        result = create_auth_url()

        # GET request → langsung redirect ke Google
        if request.method == 'GET':
            return redirect(result['auth_url'])
        
        # POST request → return JSON
        return jsonify({
            'success': True,
            'auth_url': result['auth_url'],
            'message': 'Redirect ke auth_url untuk login Google.'
        })
    except FileNotFoundError as e:
        if request.method == 'GET':
            return f"<h2>Error</h2><p>{str(e)}</p>", 400
        return jsonify({
            'success': False,
            'message': str(e)
        }), 400
    except Exception as e:
        logger.error(f"[YOUTUBE] Auth error: {e}")
        if request.method == 'GET':
            return f"<h2>Error</h2><p>Error saat generate auth URL: {str(e)}</p>", 500
        return jsonify({
            'success': False,
            'message': f'Error saat generate auth URL: {str(e)}'
        }), 500


@youtube_bp.route('/oauth2callback', methods=['GET'])
def oauth2_callback():
    """Handle Google OAuth2 redirect callback.
    
    Setelah user login di Google, Google redirect ke URL ini
    dengan parameter ?code=XXXX. Server otomatis tukar code jadi token.
    
    Setelah sukses, redirect user ke halaman /history.
    """
    code = request.args.get('code')
    state = request.args.get('state')
    error = request.args.get('error')

    if error:
        logger.error(f"[YOUTUBE] OAuth2 callback error: {error}")
        return f"""
        <html>
        <head><title>YouTube Login Gagal</title></head>
        <body style="font-family:sans-serif;text-align:center;padding:3rem;background:#0e1319;color:#e2e8f0">
            <h2 style="color:#ff5252">❌ Login YouTube Gagal</h2>
            <p>Error: {error}</p>
            <a href="/history" style="color:#00e676">← Kembali ke History</a>
        </body>
        </html>
        """, 400

    if not code:
        return """
        <html>
        <head><title>YouTube Login Gagal</title></head>
        <body style="font-family:sans-serif;text-align:center;padding:3rem;background:#0e1319;color:#e2e8f0">
            <h2 style="color:#ff5252">❌ Authorization code tidak ditemukan</h2>
            <p>Google tidak mengirim authorization code.</p>
            <a href="/history" style="color:#00e676">← Kembali ke History</a>
        </body>
        </html>
        """, 400

    try:
        from app.services.youtube_service import exchange_auth_code
        creds = exchange_auth_code(code, state=state)
        
        if creds and creds.valid:
            logger.info("[YOUTUBE] ✅ OAuth2 callback success — token saved")
            # Redirect ke history dengan pesan sukses
            return """
            <html>
            <head>
                <title>YouTube Login Berhasil</title>
                <meta http-equiv="refresh" content="2;url=/history">
            </head>
            <body style="font-family:sans-serif;text-align:center;padding:3rem;background:#0e1319;color:#e2e8f0">
                <h2 style="color:#00e676">✅ Berhasil Login ke YouTube!</h2>
                <p>Token tersimpan. Redirect ke History dalam 2 detik...</p>
                <a href="/history" style="color:#00e676">← Kembali ke History</a>
            </body>
            </html>
            """
        else:
            return """
            <html>
            <head><title>YouTube Login Gagal</title></head>
            <body style="font-family:sans-serif;text-align:center;padding:3rem;background:#0e1319;color:#e2e8f0">
                <h2 style="color:#ff5252">❌ Gagal mendapatkan token yang valid</h2>
                <a href="/history" style="color:#00e676">← Kembali ke History</a>
            </body>
            </html>
            """, 400
    except Exception as e:
        logger.error(f"[YOUTUBE] OAuth2 callback error: {e}", exc_info=True)
        return f"""
        <html>
        <head><title>YouTube Login Gagal</title></head>
        <body style="font-family:sans-serif;text-align:center;padding:3rem;background:#0e1319;color:#e2e8f0">
            <h2 style="color:#ff5252">❌ Error saat exchange auth code</h2>
            <p>{str(e)}</p>
            <a href="/history" style="color:#00e676">← Kembali ke History</a>
        </body>
        </html>
        """, 500


@youtube_bp.route('/auth/callback', methods=['POST'])
def auth_callback_manual():
    """Manual auth code exchange (fallback untuk API client/Postman).
    
    Request JSON body:
        code: Authorization code dari Google OAuth redirect (required)
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Request body harus JSON'}), 400

    code = data.get('code', '').strip()
    if not code:
        return jsonify({
            'success': False,
            'message': 'Parameter "code" wajib diisi.'
        }), 400

    try:
        from app.services.youtube_service import exchange_auth_code
        creds = exchange_auth_code(code)
        if creds and creds.valid:
            return jsonify({
                'success': True,
                'message': 'Berhasil login ke YouTube! Token tersimpan.'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Gagal mendapatkan token yang valid.'
            }), 400
    except Exception as e:
        logger.error(f"[YOUTUBE] Auth callback error: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'message': f'Error saat exchange auth code: {str(e)}'
        }), 500
import uuid
import threading

# In-memory store for upload jobs
# Key: job_id, Value: dict with status, progress, result, error
_upload_jobs = {}


def _resolve_video_path(job_id, media_url, label='video'):
    """Download S3/HTTP video or resolve local path. Returns (video_path, temp_file_or_None)."""
    temp_file = None
    video_path = None

    is_http = media_url.startswith(('http://', 'https://'))

    if is_http:
        import tempfile
        from app.services.s3_service import get_s3_client, S3_BUCKET_NAME, S3_ENDPOINT_URL

        # Cek apakah URL mengarah ke S3 bucket kita
        prefix = f"{S3_ENDPOINT_URL}/{S3_BUCKET_NAME}/"
        is_our_s3 = media_url.startswith(prefix)

        if is_our_s3:
            # Download via S3 client (lebih reliable untuk file besar)
            s3_key = media_url[len(prefix):]
            logger.info(f"[YOUTUBE] Job {job_id}: Downloading {label} from S3: {s3_key}")
            s3_client = get_s3_client()
            temp_file = tempfile.NamedTemporaryFile(
                suffix='.mp4', prefix=f'yt_{label}_', delete=False
            )
            s3_client.download_fileobj(S3_BUCKET_NAME, s3_key, temp_file)
            temp_file.close()
            video_path = temp_file.name
        else:
            # Download via HTTP (untuk URL non-S3, misal Champion CDN)
            import requests as http_requests
            logger.info(f"[YOUTUBE] Job {job_id}: Downloading {label} via HTTP: {media_url}")
            try:
                resp = http_requests.get(media_url, stream=True, timeout=60,
                                         headers={'User-Agent': 'Mozilla/5.0'})
                resp.raise_for_status()
                temp_file = tempfile.NamedTemporaryFile(
                    suffix='.mp4', prefix=f'yt_{label}_', delete=False
                )
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        temp_file.write(chunk)
                temp_file.close()
                video_path = temp_file.name
            except Exception as http_err:
                logger.error(f"[YOUTUBE] Job {job_id}: HTTP download failed for {label}: {http_err}")
                if temp_file:
                    try:
                        temp_file.close()
                        os.unlink(temp_file.name)
                    except Exception:
                        pass
                    temp_file = None
                return None, None

        if video_path:
            file_size_mb = os.path.getsize(video_path) / (1024 * 1024)
            logger.info(f"[YOUTUBE] Job {job_id}: {label} downloaded {file_size_mb:.1f} MB → {video_path}")
    else:
        media_path = media_url.replace('\\', '/')
        if not os.path.isabs(media_path):
            idx = media_path.find('static/')
            if idx != -1:
                media_path = media_path[idx:]
            video_path = os.path.abspath(media_path)
        else:
            video_path = media_path
        logger.info(f"[YOUTUBE] Job {job_id}: {label} local path resolved to: {video_path}")

    return video_path, temp_file


def _do_upload_job(job_id, app, footprint_id, media_after, title, description, privacy,
                   media_before=None, title_before=None):
    """Background worker for YouTube upload.
    
    Jika media_before diberikan (AI type), upload 2 video:
      - video before (original) → youtube_url_before
      - video after  (counted)  → youtube_url_after
    Jika hanya media_after (by admin), upload 1 video → youtube_url
    """
    temp_after = None
    temp_before = None
    try:
        with app.app_context():
            from app.services.youtube_service import upload_to_youtube

            # ─── Upload video AFTER (hasil counting) ───────────────────────────
            _upload_jobs[job_id]['status'] = 'downloading'
            _upload_jobs[job_id]['message'] = 'Menyiapkan video hasil counting...'

            video_after_path, temp_after = _resolve_video_path(job_id, media_after, label='after')

            if not video_after_path or not os.path.exists(video_after_path):
                _upload_jobs[job_id]['status'] = 'error'
                _upload_jobs[job_id]['error'] = (
                    f'File video after tidak ditemukan: {video_after_path}'
                )
                logger.error(f"[YOUTUBE] Job {job_id}: After-video not found: {video_after_path}")
                return

            _upload_jobs[job_id]['status'] = 'uploading'
            _upload_jobs[job_id]['message'] = 'Mengupload video hasil counting ke YouTube...'
            logger.info(f"[YOUTUBE] Job {job_id}: Uploading after-video: {title}")

            result_after = upload_to_youtube(
                video_path=video_after_path,
                title=title,
                description=description,
                privacy=privacy,
            )
            logger.info(f"[YOUTUBE] Job {job_id}: ✅ After-video uploaded: {result_after['youtube_url']}")

            # ─── Upload video BEFORE (original, hanya untuk AI type) ──────────
            result_before = None
            if media_before:
                _upload_jobs[job_id]['status'] = 'uploading_before'
                _upload_jobs[job_id]['message'] = 'Mengupload video original (before counting) ke YouTube...'

                video_before_path, temp_before = _resolve_video_path(
                    job_id, media_before, label='before'
                )

                if video_before_path and os.path.exists(video_before_path):
                    logger.info(f"[YOUTUBE] Job {job_id}: Uploading before-video: {title_before}")
                    result_before = upload_to_youtube(
                        video_path=video_before_path,
                        title=title_before or (title + ' — Before Counting'),
                        description=description,
                        privacy=privacy,
                    )
                    logger.info(
                        f"[YOUTUBE] Job {job_id}: ✅ Before-video uploaded: {result_before['youtube_url']}"
                    )
                else:
                    logger.warning(
                        f"[YOUTUBE] Job {job_id}: Before-video not found ({video_before_path}), skipping"
                    )

            # ─── Build final result ───────────────────────────────────────────
            final_result = {
                # Backward-compat: youtube_url selalu mengarah ke video after
                'youtube_url': result_after['youtube_url'],
                'video_id': result_after['video_id'],
                'title': result_after['title'],
                'privacy': result_after['privacy'],
                # Extended fields
                'youtube_url_after': result_after['youtube_url'],
                'youtube_url_before': result_before['youtube_url'] if result_before else None,
                'has_before': result_before is not None,
            }

            _upload_jobs[job_id]['status'] = 'done'
            _upload_jobs[job_id]['result'] = final_result
            _upload_jobs[job_id]['message'] = 'Upload selesai!'
            logger.info(f"[YOUTUBE] Job {job_id}: ✅ All uploads complete")

    except Exception as e:
        logger.error(f"[YOUTUBE] Job {job_id}: Upload error: {e}", exc_info=True)
        _upload_jobs[job_id]['status'] = 'error'
        _upload_jobs[job_id]['error'] = str(e)
    finally:
        for tf in [temp_after, temp_before]:
            if tf:
                try:
                    os.unlink(tf.name)
                    logger.info(f"[YOUTUBE] Job {job_id}: Temp file cleaned up: {tf.name}")
                except Exception:
                    pass


@youtube_bp.route('/upload', methods=['POST'])
def upload_video():
    """Start async YouTube upload.

    Request JSON body:
        footprint_id: ID footprint (required)
        title: Custom title (optional)
        description: Custom description (optional)
        privacy: 'unlisted', 'private', atau 'public' (optional, default: unlisted)

    Logika upload berdasarkan footprint.type:
        - 'by admin' → upload 1 video (media_after saja)
        - AI/Auto (type != 'by admin') → upload 2 video:
            * video before (media original) dengan judul "... — Before Counting"
            * video after  (media_after)   dengan hasil counting di deskripsi

    Returns immediately with job_id. Poll /upload-status/<job_id> untuk progress.
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Request body harus JSON'}), 400

    footprint_id = data.get('footprint_id', '').strip()
    if not footprint_id:
        return jsonify({'error': 'footprint_id wajib diisi'}), 400

    try:
        # Validate footprint exists
        fp = Footprint.query.filter_by(footprint=footprint_id).first()
        if not fp:
            return jsonify({'error': f'Footprint {footprint_id} tidak ditemukan'}), 404

        if not fp.media_after:
            return jsonify({'error': 'Video hasil analisis belum tersedia untuk footprint ini'}), 404

        # Get counting data for title/description
        latest = TotalResult.query.filter_by(
            footprint=footprint_id
        ).order_by(TotalResult.created_at.desc()).first()

        player_results = []
        if latest:
            player_results = PlayerResult.query.filter_by(
                total_result_id=latest.id
            ).all()

        custom_title = data.get('title', '').strip()
        custom_desc = data.get('description', '').strip()
        # Default privacy = unlisted
        privacy = data.get('privacy', '').strip() or 'unlisted'

        title = custom_title or _build_title(fp, latest)
        description = custom_desc or _build_description(fp, latest, player_results)

        # ── Tentukan apakah perlu upload 2 video (AI) atau 1 video (by admin) ──
        is_by_admin = (fp.type or '').strip().lower() == 'by admin'

        logger.info(
            f"[YOUTUBE] Footprint {footprint_id}: type='{fp.type}', "
            f"is_by_admin={is_by_admin}, "
            f"media='{fp.media or '(empty)'}', "
            f"media_after='{fp.media_after or '(empty)'}'"
        )

        media_before = None
        title_before = None
        if not is_by_admin:
            # AI/Auto type — sertakan video original jika tersedia
            if fp.media and fp.media.strip():
                media_before = fp.media.strip()
                title_before = (title + ' — Before Counting')[:100]
                logger.info(f"[YOUTUBE] Will upload before-video: {media_before}")
            else:
                logger.warning(
                    f"[YOUTUBE] Footprint {footprint_id} is AI type but fp.media is empty — "
                    f"only after-video will be uploaded"
                )

        # Create job
        job_id = str(uuid.uuid4())[:8]
        _upload_jobs[job_id] = {
            'status': 'queued',
            'message': 'Memulai upload...',
            'result': None,
            'error': None,
            'footprint_id': footprint_id,
            'title': title,
            'is_by_admin': is_by_admin,
        }

        # Start background thread
        from flask import current_app
        app = current_app._get_current_object()
        thread = threading.Thread(
            target=_do_upload_job,
            args=(job_id, app, footprint_id, fp.media_after, title, description, privacy),
            kwargs={
                'media_before': media_before,
                'title_before': title_before,
            },
            daemon=True
        )
        thread.start()

        logger.info(
            f"[YOUTUBE] Upload job {job_id} started for footprint {footprint_id} "
            f"(type={'by_admin' if is_by_admin else 'ai'}, "
            f"has_before={media_before is not None})"
        )

        return jsonify({
            'success': True,
            'job_id': job_id,
            'is_by_admin': is_by_admin,
            'has_before': media_before is not None,
            'message': 'Upload dimulai di background. Poll /api/youtube/upload-status/<job_id> untuk status.'
        })

    except Exception as e:
        logger.error(f"[YOUTUBE] Upload start error: {e}", exc_info=True)
        return jsonify({'error': f'Gagal memulai upload: {str(e)}'}), 500


@youtube_bp.route('/upload-status/<job_id>', methods=['GET'])
def upload_status(job_id):
    """Poll upload job status.

    Returns:
        status: 'queued' | 'downloading' | 'uploading' | 'done' | 'error'
        message: Human-readable status
        result: Upload result (when done)
        error: Error message (when error)
    """
    job = _upload_jobs.get(job_id)
    if not job:
        return jsonify({'error': f'Job {job_id} tidak ditemukan'}), 404

    response_data = {
        'job_id': job_id,
        'status': job['status'],
        'message': job.get('message', ''),
    }

    if job['status'] == 'done' and job['result']:
        response_data['result'] = job['result']
        # Cleanup old job after delivering result
        # (keep for a while so client can re-poll)

    if job['status'] == 'error':
        response_data['error'] = job.get('error', 'Unknown error')

    response = jsonify(response_data)
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response


def _build_title(fp, latest):
    """Auto-generate YouTube video title from footprint data."""
    parts = []

    category = fp.category_id or ''
    if category:
        parts.append(category.capitalize())

    parts.append('Training Analysis')

    # Add date
    if latest and latest.created_at:
        date_str = latest.created_at.strftime('%d %b %Y')
        parts.append(f'— {date_str}')

    title = ' '.join(parts)
    return title if len(title) <= 100 else title[:97] + '...'


def _build_description(fp, latest, player_results):
    """Auto-generate YouTube video description with counting stats."""
    lines = [
        '⚽ Football Training Analysis — Video Hasil Counting',
        '',
        '📊 Statistik Analisis:',
    ]

    if latest:
        lines.extend([
            f'  • Total Passing: {latest.total_passing or 0}',
            f'  • Passing Sukses: {latest.passing_sukses or 0}',
            f'  • Passing Gagal: {latest.passing_gagal or 0}',
            f'  • Akurasi: {latest.akurasi_passing or "0%"}',
            '',
        ])

    if player_results:
        lines.append('👥 Statistik Per Pemain:')
        for pr in player_results:
            lines.append(
                f'  • {pr.player or "Unknown"}: '
                f'{pr.passing_sukses or 0}/{pr.total_passing or 0} '
                f'({pr.akurasi_passing or "0%"})'
            )
        lines.append('')

    lines.extend([
        f'📌 Kategori: {fp.category_id or "-"}',
        f'🆔 Footprint: {fp.footprint}',
        '',
        '—',
        'Powered by Football Training Analytics | YOLOv8 & Flask',
    ])

    return '\n'.join(lines)
