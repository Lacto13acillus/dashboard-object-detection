from flask import Blueprint, redirect, request, jsonify
from app.services.whoop_service import get_whoop_auth_url, exchange_whoop_token, sync_whoop_data

whoop_bp = Blueprint('whoop', __name__)

@whoop_bp.route('/api/whoop/auth/<athlete_id>')
def whoop_auth(athlete_id):
    """Redirect user to WHOOP OAuth page"""
    auth_url = get_whoop_auth_url(athlete_id)
    return redirect(auth_url)

@whoop_bp.route('/api/whoop/callback')
def whoop_callback():
    """Handle OAuth callback from WHOOP"""
    code = request.args.get('code')
    athlete_id = request.args.get('state') # We passed athlete_id in state
    
    if not code or not athlete_id:
        return "Missing code or state parameter", 400
        
    success, message = exchange_whoop_token(code, athlete_id)
    
    # Redirect back to integrations page (we can pass a flash message, but for now simple redirect)
    return redirect('/integrations')

@whoop_bp.route('/api/whoop/sync/<athlete_id>', methods=['POST'])
def whoop_sync(athlete_id):
    """Trigger manual sync for WHOOP data"""
    success, message = sync_whoop_data(athlete_id)
    
    if success:
        return jsonify({"message": message})
    else:
        return jsonify({"error": message}), 400
