from flask import Blueprint, request, jsonify, redirect
from app.services.terra_service import get_terra_widget_url, process_terra_webhook, verify_terra_signature
from app.models.athlete import Athlete

terra_bp = Blueprint('terra_bp', __name__)

@terra_bp.route('/api/terra/auth/<athlete_id>', methods=['GET'])
def terra_auth(athlete_id):
    """Generate Terra Widget and redirect"""
    athlete = Athlete.query.get(athlete_id)
    if not athlete:
        return jsonify({"error": "Athlete not found"}), 404
        
    url, error = get_terra_widget_url(athlete_id)
    if error:
        return jsonify({"error": error}), 400
        
    return redirect(url)

@terra_bp.route('/api/terra/webhook', methods=['POST'])
def terra_webhook():
    """Handle incoming webhooks from Terra"""
    signature = request.headers.get('terra-signature')
    
    if not signature:
        return jsonify({"status": "error", "message": "Missing signature"}), 401
        
    # Get raw payload for signature verification
    payload_str = request.get_data(as_text=True)
    
    # Verify
    if not verify_terra_signature(payload_str, signature):
        return jsonify({"status": "error", "message": "Invalid signature"}), 401
        
    try:
        payload = request.get_json()
        process_terra_webhook(payload)
        return jsonify({"status": "success"}), 200
    except Exception as e:
        print(f"Error processing terra webhook: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500
