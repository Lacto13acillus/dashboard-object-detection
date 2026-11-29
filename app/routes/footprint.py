# app/routes/footprint.py
# Proxy endpoint to fetch footprint data from external Champion API
# and auto-save/upsert to local footprint_footprint table.
import os
import sys
import logging
import traceback
from datetime import datetime, timezone
import requests as http_requests
from flask import Blueprint, jsonify, request
from app.utils.extensions import db
from app.models.footprint import Footprint
from app.models.total_result import TotalResult

logger = logging.getLogger(__name__)

footprint_bp = Blueprint('footprint', __name__, url_prefix='/api/footprint')

CHAMPION_API_URL = os.getenv(
    'CHAMPION_API_URL',
    'https://api.champion.realdataid.live/app/v2/activity/footprint'
)
CHAMPION_API_TOKEN = os.getenv('CHAMPION_API_TOKEN', '')

# === Champion API DISABLED ===
# Set to True to re-enable fetching from external Champion API.
# Disabled because the API host (api.champion.realdataid.live) is unreachable.
CHAMPION_API_ENABLED = False

print("[FOOTPRINT] ✅ footprint_bp blueprint loaded successfully")
if not CHAMPION_API_ENABLED:
    print("[FOOTPRINT] ⚠️ Champion API integration is DISABLED — using local DB only")


def _safe_upsert_footprints(footprints_data, category_filter=None, training_filter=None):
    """Upsert footprint data ke tabel footprint_footprint.
    
    Args:
        footprints_data: list of footprint dicts from Champion API
        category_filter: jika diisi, hanya simpan footprint dengan category yang cocok
                         (case-insensitive, partial match). Contoh: 'passing'
        training_filter: jika diisi, hanya simpan footprint dengan training_id yang cocok
                         (exact match). Ini mencegah footprint dari tim lain ikut tersimpan.
    
    Completely safe — NEVER raises, NEVER blocks the response.
    """
    saved = 0
    errors = 0

    for fp in footprints_data:
        fp_id = fp.get('footprint')
        if not fp_id:
            continue

        # Filter by category if specified
        if category_filter:
            fp_category = (fp.get('category') or fp.get('category_id') or '').lower()
            if category_filter.lower() not in fp_category:
                continue

        # Filter by training_id if specified (prevents cross-team data leaking)
        if training_filter:
            training_obj = fp.get('training')
            fp_training_id = ''
            if isinstance(training_obj, dict):
                fp_training_id = training_obj.get('training', '')
            elif isinstance(fp.get('training_id'), str):
                fp_training_id = fp.get('training_id', '')
            if fp_training_id != training_filter:
                continue

        # Ambil training_id
        training_id = ''
        training_obj = fp.get('training')
        if isinstance(training_obj, dict):
            training_id = training_obj.get('training', '')
        elif isinstance(fp.get('training_id'), str):
            training_id = fp.get('training_id', '')

        if not training_id:
            print(f"[FOOTPRINT] skip {fp_id}: no training_id")
            continue

        # Truncate fields to fit DB column sizes
        fp_id = str(fp_id)[:60]
        training_id = str(training_id)[:60]
        media_val = fp.get('media') or None
        if media_val:
            media_val = str(media_val)[:500]
        category_val = fp.get('category') or fp.get('category_id') or None
        if category_val:
            category_val = str(category_val)[:50]

        now = datetime.now(timezone.utc)

        # Parse timestamps
        created_at = now
        updated_at = now
        for ts_key in ['created_at', 'updated_at']:
            raw = fp.get(ts_key)
            if raw:
                try:
                    parsed = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
                    if ts_key == 'created_at':
                        created_at = parsed
                    else:
                        updated_at = parsed
                except (ValueError, TypeError):
                    pass

        try:
            # Check existing — use filter_by for max compatibility
            existing = Footprint.query.filter_by(footprint=fp_id).first()

            if existing:
                existing.media = media_val
                existing.training_id = training_id
                existing.updated_at = updated_at
                existing.category_id = category_val
                # Preserve: media_after, type
            else:
                record = Footprint(
                    footprint=fp_id,
                    media=media_val,
                    training_id=training_id,
                    created_at=created_at,
                    updated_at=updated_at,
                    category_id=category_val,
                    media_after=None,
                )
                db.session.add(record)

            saved += 1
        except Exception as row_err:
            errors += 1
            print(f"[FOOTPRINT] ⚠️ Row error {fp_id}: {row_err}")
            sys.stdout.flush()

    # Commit all at once
    if saved > 0:
        try:
            db.session.commit()
            print(f"[FOOTPRINT] ✅ DB commit OK: {saved} records (errors: {errors})")
            sys.stdout.flush()
        except Exception as commit_err:
            db.session.rollback()
            print(f"[FOOTPRINT] ⚠️ DB commit FAILED: {commit_err}")
            traceback.print_exc()
            sys.stdout.flush()
            saved = 0

    return saved


@footprint_bp.route('/', methods=['GET'])
def get_footprints():
    """Fetch footprint data. When Champion API is disabled, returns data from local DB."""
    print(f"[FOOTPRINT] === /api/footprint/ dipanggil ===")
    sys.stdout.flush()

    # --- Champion API DISABLED: return local DB data ---
    if not CHAMPION_API_ENABLED:
        print(f"[FOOTPRINT] Champion API disabled — returning local DB data")
        sys.stdout.flush()
        try:
            local_footprints = Footprint.query.all()
            data_list = [fp.to_dict() for fp in local_footprints]
            return jsonify({'data': data_list, 'source': 'local_db'})
        except Exception as e:
            logger.error(f"Error fetching local footprints: {e}")
            return jsonify({'error': str(e)}), 500

    # --- Champion API ENABLED (original behavior) ---
    headers = {
        'User-Agent': 'Football-Analysis-API/1.0',
        'Accept': 'application/json',
    }

    token = request.headers.get('Authorization') or ''
    if not token and CHAMPION_API_TOKEN:
        token = f'Bearer {CHAMPION_API_TOKEN}'
    if token:
        headers['Authorization'] = token

    # Optional category filter — only save footprints matching this category
    category_filter = request.args.get('category', '').strip() or None
    # Optional training filter — only save footprints matching this training
    training_filter = request.args.get('training', '').strip() or None
    if category_filter:
        print(f"[FOOTPRINT] Category filter: {category_filter}")
    if training_filter:
        print(f"[FOOTPRINT] Training filter: {training_filter}")

    try:
        resp = http_requests.get(CHAMPION_API_URL, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        footprints_list = data.get('data', [])
        print(f"[FOOTPRINT] ✅ Fetched {len(footprints_list)} footprints from API")
        sys.stdout.flush()

        # Auto-save — only runs when category filter is specified
        # Initial load (no filter) only returns data for cascade selector, no DB save
        if category_filter:
            try:
                n = _safe_upsert_footprints(footprints_list, category_filter=category_filter, training_filter=training_filter)
                print(f"[FOOTPRINT] ✅ Auto-save done: {n} records (filter={category_filter})")
                sys.stdout.flush()
            except Exception as e:
                db.session.rollback()
                print(f"[FOOTPRINT] ⚠️ Auto-save exception: {e}")
                traceback.print_exc()
                sys.stdout.flush()
        else:
            print(f"[FOOTPRINT] ℹ️ No category filter — skipping auto-save")

        return jsonify(data)

    except http_requests.exceptions.Timeout:
        logger.error("Timeout fetching footprint data")
        return jsonify({'error': 'Timeout connecting to Champion API'}), 504
    except http_requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response else 500
        logger.error(f"HTTP error from Champion API: {status}")
        return jsonify({'error': f'Champion API error: {status}'}), status
    except Exception as e:
        logger.error(f"Error fetching footprint: {e}")
        return jsonify({'error': str(e)}), 500


@footprint_bp.route('/counted', methods=['GET'])
def get_counted_footprints():
    """Return list of footprint IDs yang sudah punya total_result (generated).
    
    Digunakan oleh frontend untuk menandai training category yang sudah dianalisis.
    """
    try:
        # Query distinct footprint IDs yang sudah punya record generated
        counted = db.session.query(TotalResult.footprint).filter(
            TotalResult.footprint.isnot(None),
            TotalResult.status == 'generated'
        ).distinct().all()
        counted_ids = [row[0] for row in counted]
        print(f"[FOOTPRINT] Counted footprints: {len(counted_ids)}")
        return jsonify({'counted': counted_ids})
    except Exception as e:
        logger.error(f"Error fetching counted footprints: {e}")
        return jsonify({'error': str(e)}), 500
