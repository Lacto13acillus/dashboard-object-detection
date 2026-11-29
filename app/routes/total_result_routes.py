# app/routes/total_result_routes.py
# Blueprint untuk CRUD total_result — save & edit analysis results
from flask import Blueprint, request, jsonify
import logging
from app.utils.extensions import db
from app.models.total_result import TotalResult

logger = logging.getLogger(__name__)

total_result_bp = Blueprint('total_result', __name__, url_prefix='/api/total-result')

print("[TOTAL_RESULT] ✅ total_result_bp blueprint loaded successfully")


@total_result_bp.route('/', methods=['GET'])
def list_results():
    """List semua results, newest first."""
    results = TotalResult.query.order_by(TotalResult.created_at.desc()).all()
    return jsonify([r.to_dict() for r in results])


@total_result_bp.route('/<result_id>', methods=['GET'])
def get_result(result_id):
    """Get single result by ID."""
    result = TotalResult.query.get(result_id)
    if not result:
        return jsonify({'error': 'Result tidak ditemukan'}), 404
    return jsonify(result.to_dict())


@total_result_bp.route('/<result_id>/history', methods=['GET'])
def get_history(result_id):
    """Get edit history: record original + semua edits yang merujuk ke record tersebut."""
    original = TotalResult.query.get(result_id)
    if not original:
        return jsonify({'error': 'Result tidak ditemukan'}), 404

    # Tentukan parent_id untuk query history
    # Jika record ini adalah "edited", cari parent aslinya
    if original.status == 'edited' and original.parent_id:
        root_id = original.parent_id
    else:
        root_id = original.id

    # Ambil record awal (generated) + semua edits
    root = TotalResult.query.get(root_id)
    edits = TotalResult.query.filter_by(parent_id=root_id)\
        .order_by(TotalResult.created_at.desc()).all()

    history = {
        'original': root.to_dict() if root else None,
        'edits': [e.to_dict() for e in edits],
        'total_versions': 1 + len(edits)
    }
    return jsonify(history)


@total_result_bp.route('/<result_id>/edit', methods=['PUT'])
def edit_result(result_id):
    """
    Edit result — membuat record BARU dengan status 'edited'.
    
    Body JSON:
    {
        "total_passing": int,
        "passing_sukses": int,
        "passing_gagal": int
    }
    
    akurasi_passing otomatis dihitung.
    parent_id otomatis mengacu ke record generate awal.
    """
    original = TotalResult.query.get(result_id)
    if not original:
        return jsonify({'error': 'Result tidak ditemukan'}), 404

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

    # Tentukan parent_id — selalu mengacu ke record generate awal
    if original.status == 'edited' and original.parent_id:
        parent_id = original.parent_id
    else:
        parent_id = original.id

    # Hitung akurasi otomatis
    akurasi = TotalResult.calculate_accuracy(total_passing, passing_sukses)

    # Buat record baru (edited)
    new_result = TotalResult(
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
        logger.info(f"[TOTAL_RESULT] Edited result created: {new_result.id} (parent: {parent_id})")
        print(f"[TOTAL_RESULT] ✅ Edited result saved: {new_result.id}")

        return jsonify({
            'message': 'Result berhasil diedit',
            'original_id': result_id,
            'new_result': new_result.to_dict()
        }), 201

    except Exception as e:
        db.session.rollback()
        logger.error(f"[TOTAL_RESULT] Error saving edited result: {e}")
        return jsonify({'error': f'Gagal menyimpan: {str(e)}'}), 500
