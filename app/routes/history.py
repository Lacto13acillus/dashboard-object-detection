# app/routes/history.py
# Blueprint untuk History Dashboard — API endpoints untuk menampilkan riwayat counting
import os
import logging
import requests as http_requests
from flask import Blueprint, jsonify, request
from app.utils.extensions import db
from app.models.total_result import TotalResult
from app.models.player_result import PlayerResult
from app.models.footprint import Footprint

logger = logging.getLogger(__name__)

history_bp = Blueprint('history', __name__, url_prefix='/api/history')

CHAMPION_API_URL = os.getenv(
    'CHAMPION_API_URL',
    'https://api.champion.realdataid.live/app/v2/activity/footprint'
)
CHAMPION_API_TOKEN = os.getenv('CHAMPION_API_TOKEN', '')
CHAMPION_BASE = 'https://api.champion.realdataid.live'

# === Champion API DISABLED ===
# Disabled because the API host (api.champion.realdataid.live) is unreachable.
CHAMPION_API_ENABLED = False

print("[HISTORY] ✅ history_bp blueprint loaded successfully")


@history_bp.route('/results', methods=['GET'])
def get_results_by_footprint():
    """Get counting results for a specific footprint_id.
    
    Query params:
        footprint_id: ID footprint yang dicari
    
    Returns total_result + player_results + footprint info.
    """
    footprint_id = request.args.get('footprint_id', '').strip()
    
    if not footprint_id:
        return jsonify({'error': 'footprint_id wajib diisi'}), 400
    
    try:
        # Get footprint info
        fp = Footprint.query.filter_by(footprint=footprint_id).first()
        footprint_info = fp.to_dict() if fp else None
        
        # Get all total_results for this footprint (generated + latest edits)
        total_results = TotalResult.query.filter_by(
            footprint=footprint_id
        ).order_by(TotalResult.created_at.desc()).all()
        
        results = []
        for tr in total_results:
            tr_dict = tr.to_dict()
            
            # Get player results for this total_result
            player_results = PlayerResult.query.filter_by(
                total_result_id=tr.id
            ).all()
            tr_dict['player_results'] = [pr.to_dict() for pr in player_results]
            
            results.append(tr_dict)
        
        return jsonify({
            'footprint': footprint_info,
            'results': results,
            'total_count': len(results)
        })
    
    except Exception as e:
        logger.error(f"[HISTORY] Error fetching results: {e}")
        return jsonify({'error': str(e)}), 500


@history_bp.route('/summary', methods=['GET'])
def get_summary():
    """Get summary of all counted footprints with their latest results.
    
    Returns list of footprints that have counting results,
    grouped with their latest total_result.
    """
    try:
        # Subquery: footprint IDs yang punya total_result
        counted_fps = db.session.query(
            TotalResult.footprint
        ).filter(
            TotalResult.footprint.isnot(None)
        ).distinct().all()
        
        counted_ids = [row[0] for row in counted_fps]
        
        summaries = []
        for fp_id in counted_ids:
            fp = Footprint.query.filter_by(footprint=fp_id).first()
            # Get latest (most recent) result — prefer 'generated', fallback to any
            latest = TotalResult.query.filter_by(
                footprint=fp_id
            ).order_by(TotalResult.created_at.desc()).first()
            
            if latest:
                summaries.append({
                    'footprint': fp.to_dict() if fp else {'footprint': fp_id},
                    'latest_result': latest.to_dict()
                })
        
        return jsonify({
            'summaries': summaries,
            'total': len(summaries)
        })
    
    except Exception as e:
        logger.error(f"[HISTORY] Error fetching summary: {e}")
        return jsonify({'error': str(e)}), 500


@history_bp.route('/table', methods=['GET'])
def get_table_data():
    """Get flat table data: semua footprint yang sudah dianalisis,
    digabungkan dengan info club/training dari Champion API.

    Returns list of rows yang bisa langsung dirender ke tabel HTML,
    beserta opsi filter (clubs, trainings, categories).
    """
    try:
        # 1. Ambil semua footprint yang punya hasil dari DB lokal
        counted_fps = db.session.query(TotalResult.footprint).filter(
            TotalResult.footprint.isnot(None)
        ).distinct().all()
        counted_ids = set(row[0] for row in counted_fps)

        if not counted_ids:
            return jsonify({'rows': [], 'filters': {'clubs': [], 'trainings': [], 'categories': []}})

        # 2. Fetch data Champion API untuk mendapatkan nama team & training
        champion_map = {}  # footprint_id -> full champion data

        if not CHAMPION_API_ENABLED:
            logger.info("[HISTORY/TABLE] Champion API disabled — skipping external fetch")
        else:
            headers = {'User-Agent': 'Football-Analysis-API/1.0', 'Accept': 'application/json'}
            token = CHAMPION_API_TOKEN
            if token:
                headers['Authorization'] = f'Bearer {token}'

            try:
                resp = http_requests.get(CHAMPION_API_URL, headers=headers, timeout=15)
                if resp.ok:
                    api_data = resp.json().get('data', [])
                    for item in api_data:
                        fid = item.get('footprint')
                        if fid:
                            champion_map[str(fid)] = item
            except Exception as api_err:
                logger.warning(f"[HISTORY/TABLE] Champion API error (continuing): {api_err}")

        # 3. Bangun rows tabel
        rows = []
        clubs_set = set()
        trainings_set = set()
        categories_set = set()

        for fp_id in counted_ids:
            # Data dari DB lokal
            fp = Footprint.query.filter_by(footprint=fp_id).first()
            # Latest result (prefer edited, then generated)
            latest = TotalResult.query.filter_by(
                footprint=fp_id
            ).order_by(TotalResult.created_at.desc()).first()

            if not latest:
                continue

            # Player results
            player_results = PlayerResult.query.filter_by(
                total_result_id=latest.id
            ).all()

            # Data Champion API (mungkin tidak ada)
            champ = champion_map.get(fp_id, {})
            training_obj = champ.get('training') or {}
            team_obj = training_obj.get('team') or {}

            club_name = team_obj.get('nama_team', '')
            club_category = team_obj.get('kategori_team', '')
            club_logo = team_obj.get('logo_team', '')
            if club_logo:
                club_logo = f"{CHAMPION_BASE}{club_logo}"

            training_name = training_obj.get('nama_latihan', '')
            training_date = (training_obj.get('schedule') or {}).get('tanggal', '')

            category = champ.get('category') or (fp.category_id if fp else '') or ''

            # Normalize media_after
            media_after = None
            if fp and fp.media_after:
                ma = fp.media_after
                # Jika sudah berupa URL (S3), langsung gunakan
                if ma.startswith(('http://', 'https://')):
                    media_after = ma
                else:
                    # Local path — normalize
                    ma = ma.replace('\\', '/')
                    idx = ma.find('static/')
                    if idx != -1:
                        ma = ma[idx:]
                    media_after = '/' + ma

            # Normalize media (video original sebelum counting)
            media_before = None
            if fp and fp.media:
                mb = fp.media
                if mb.startswith(('http://', 'https://')):
                    media_before = mb
                else:
                    mb = mb.replace('\\', '/')
                    idx = mb.find('static/')
                    if idx != -1:
                        mb = mb[idx:]
                    media_before = '/' + mb

            row = {
                'footprint_id': fp_id,
                'club_name': club_name,
                'club_category': club_category,
                'club_logo': club_logo,
                'training_name': training_name,
                'training_date': training_date,
                'category': category,
                'total_passing': latest.total_passing or 0,
                'passing_sukses': latest.passing_sukses or 0,
                'passing_gagal': latest.passing_gagal or 0,
                'akurasi_passing': latest.akurasi_passing or '0%',
                'status': latest.status or 'generated',
                'analyzed_at': latest.created_at.isoformat() if latest.created_at else None,
                'media': media_before,        # video original (sebelum counting)
                'media_after': media_after,   # video hasil counting (AI annotated)
                'player_results': [pr.to_dict() for pr in player_results],
                'type': fp.type if fp else None,  # 'by admin', 'auto', 'manual', or None
            }
            rows.append(row)

            # Kumpulkan nilai unik untuk filter
            if club_name:
                clubs_set.add(club_name)
            if training_name:
                trainings_set.add(training_name)
            if category:
                categories_set.add(category)

        # Sort rows by analyzed_at descending
        rows.sort(key=lambda r: r['analyzed_at'] or '', reverse=True)

        return jsonify({
            'rows': rows,
            'total': len(rows),
            'filters': {
                'clubs': sorted(clubs_set),
                'trainings': sorted(trainings_set),
                'categories': sorted(categories_set),
            }
        })

    except Exception as e:
        logger.error(f"[HISTORY] Error fetching table data: {e}")
        return jsonify({'error': str(e)}), 500
