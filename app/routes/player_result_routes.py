# app/routes/player_result_routes.py
# Blueprint untuk CRUD player_result — save & edit per-player analysis results
from flask import Blueprint, request, jsonify
import logging
from app.utils.extensions import db
from app.models.player_result import PlayerResult

logger = logging.getLogger(__name__)

player_result_bp = Blueprint('player_result', __name__, url_prefix='/api/player-result')

print("[PLAYER_RESULT] ✅ player_result_bp blueprint loaded successfully")


@player_result_bp.route('/', methods=['GET'])
def list_results():
    """List semua player results, newest first."""
    results = PlayerResult.query.all()
    return jsonify([r.to_dict() for r in results])


@player_result_bp.route('/by-total/<total_result_id>', methods=['GET'])
def get_by_total_result(total_result_id):
    """Get semua player results berdasarkan total_result_id."""
    results = PlayerResult.query.filter_by(total_result_id=total_result_id).all()
    return jsonify([r.to_dict() for r in results])


@player_result_bp.route('/<result_id>', methods=['GET'])
def get_result(result_id):
    """Get single player result by ID."""
    result = PlayerResult.query.get(result_id)
    if not result:
        return jsonify({'error': 'Player result tidak ditemukan'}), 404
    return jsonify(result.to_dict())


@player_result_bp.route('/<result_id>/edit', methods=['PUT'])
def edit_result(result_id):
    """
    Edit single player result — membuat record BARU dengan parent_id.
    
    Body JSON:
    {
        "total_result_id": "uuid" (opsional, default = same as original),
        "total_passing": int,
        "passing_sukses": int,
        "passing_gagal": int
    }
    
    akurasi_passing otomatis dihitung.
    parent_id otomatis mengacu ke record generated awal.
    """
    original = PlayerResult.query.get(result_id)
    if not original:
        return jsonify({'error': 'Player result tidak ditemukan'}), 404

    data = request.get_json()
    if not data:
        return jsonify({'error': 'Request body harus JSON'}), 400

    # Validasi input
    total_passing = data.get('total_passing')
    passing_sukses = data.get('passing_sukses')
    passing_gagal = data.get('passing_gagal')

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

    # Tentukan parent_id — selalu mengacu ke record generated awal
    if original.status == 'edited' and original.parent_id:
        parent_id = original.parent_id
    else:
        parent_id = original.id

    # Hitung akurasi otomatis
    akurasi = PlayerResult.calculate_accuracy(total_passing, passing_sukses)

    # total_result_id baru (jika dikirim) atau sama dengan original
    new_total_result_id = data.get('total_result_id', str(original.total_result_id))

    # Buat record baru (edited)
    new_result = PlayerResult(
        total_result_id=new_total_result_id,
        player=original.player,
        total_passing=total_passing,
        passing_sukses=passing_sukses,
        passing_gagal=passing_gagal,
        akurasi_passing=akurasi,
        status='edited',
        parent_id=parent_id,
        footprint=original.footprint  # inherit footprint dari original
    )

    try:
        db.session.add(new_result)
        db.session.commit()
        logger.info(f"[PLAYER_RESULT] Edited player result created: {new_result.id} (parent: {parent_id})")
        print(f"[PLAYER_RESULT] ✅ Edited player result saved: {new_result.id}")

        return jsonify({
            'message': 'Player result berhasil diedit',
            'original_id': str(result_id),
            'new_result': new_result.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        logger.error(f"[PLAYER_RESULT] Error saving edited result: {e}")
        return jsonify({'error': f'Gagal menyimpan: {str(e)}'}), 500


@player_result_bp.route('/batch-edit', methods=['PUT'])
def batch_edit():
    """
    Batch edit multiple player results sekaligus.
    
    Body JSON:
    {
        "players": [
            { "id": "uuid", "total_passing": int, "passing_sukses": int, "passing_gagal": int },
            ...
        ]
    }
    """
    data = request.get_json()
    if not data or 'players' not in data:
        return jsonify({'error': 'Request body harus JSON dengan field "players"'}), 400

    players_data = data['players']
    if not isinstance(players_data, list) or len(players_data) == 0:
        return jsonify({'error': '"players" harus berupa array dan tidak boleh kosong'}), 400

    updated = []
    try:
        for p in players_data:
            pid = p.get('id')
            if not pid:
                continue

            result = PlayerResult.query.get(pid)
            if not result:
                continue

            total_passing = int(p.get('total_passing', result.total_passing))
            passing_sukses = int(p.get('passing_sukses', result.passing_sukses))
            passing_gagal = int(p.get('passing_gagal', result.passing_gagal))

            if total_passing < 0 or passing_sukses < 0 or passing_gagal < 0:
                continue

            akurasi = PlayerResult.calculate_accuracy(total_passing, passing_sukses)

            result.total_passing = total_passing
            result.passing_sukses = passing_sukses
            result.passing_gagal = passing_gagal
            result.akurasi_passing = akurasi
            result.status = 'edited'
            updated.append(result.to_dict())

        db.session.commit()
        logger.info(f"[PLAYER_RESULT] Batch edited {len(updated)} player results")
        print(f"[PLAYER_RESULT] ✅ Batch edited {len(updated)} player results")

        return jsonify({
            'message': f'{len(updated)} player result berhasil diedit',
            'results': updated
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f"[PLAYER_RESULT] Error batch editing: {e}")
        return jsonify({'error': f'Gagal menyimpan: {str(e)}'}), 500


@player_result_bp.route('/batch-save', methods=['POST'])
def batch_save():
    """
    Batch create player results untuk total_result_id baru (setelah edit total).

    Body JSON:
    {
        "total_result_id": "uuid",
        "players": [
            { "player": "name", "total_passing": int, "passing_sukses": int, "passing_gagal": int },
            ...
        ]
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Request body harus JSON'}), 400

    total_result_id = data.get('total_result_id')
    players_data = data.get('players', [])

    if not total_result_id:
        return jsonify({'error': 'total_result_id wajib diisi'}), 400
    if not isinstance(players_data, list) or len(players_data) == 0:
        return jsonify({'error': '"players" harus berupa array dan tidak boleh kosong'}), 400

    created = []
    try:
        # Ambil footprint dari total_result sebagai fallback
        from app.models.total_result import TotalResult
        total_rec = TotalResult.query.get(total_result_id)
        fallback_footprint = total_rec.footprint if total_rec else None

        for p in players_data:
            player_name = p.get('player', '').strip()
            if not player_name:
                continue

            total_passing = int(p.get('total_passing', 0))
            passing_sukses = int(p.get('passing_sukses', 0))
            passing_gagal = int(p.get('passing_gagal', 0))
            akurasi = PlayerResult.calculate_accuracy(total_passing, passing_sukses)

            record = PlayerResult(
                total_result_id=total_result_id,
                player=player_name,
                total_passing=total_passing,
                passing_sukses=passing_sukses,
                passing_gagal=passing_gagal,
                akurasi_passing=akurasi,
                status='edited',
                parent_id=p.get('parent_id'),  # FK ke record generated awal
                footprint=p.get('footprint') or fallback_footprint  # FK ke footprint_footprint
            )
            db.session.add(record)
            created.append(record)

        db.session.commit()
        logger.info(f"[PLAYER_RESULT] Batch saved {len(created)} player results for total_result: {total_result_id}")
        print(f"[PLAYER_RESULT] ✅ Batch saved {len(created)} player results")

        return jsonify({
            'message': f'{len(created)} player result berhasil disimpan',
            'results': [r.to_dict() for r in created]
        }), 201

    except Exception as e:
        db.session.rollback()
        logger.error(f"[PLAYER_RESULT] Error batch saving: {e}")
        return jsonify({'error': f'Gagal menyimpan: {str(e)}'}), 500
