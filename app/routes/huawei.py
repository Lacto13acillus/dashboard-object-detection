from flask import Blueprint, redirect, request, jsonify
from app.services.huawei_service import get_huawei_auth_url, exchange_huawei_token, sync_huawei_data

huawei_bp = Blueprint('huawei', __name__)

@huawei_bp.route('/api/huawei/auth/<athlete_id>')
def huawei_auth(athlete_id):
    """Redirect user to Huawei OAuth page"""
    auth_url = get_huawei_auth_url(athlete_id)
    return redirect(auth_url)

@huawei_bp.route('/api/huawei/callback')
def huawei_callback():
    """Handle OAuth callback from Huawei"""
    code = request.args.get('authorization_code') or request.args.get('code')
    athlete_id = request.args.get('state')
    
    if not code or not athlete_id:
        return "Missing code or state parameter", 400
        
    success, message = exchange_huawei_token(code, athlete_id)
    
    return redirect('/integrations')

@huawei_bp.route('/api/huawei/sync/<athlete_id>', methods=['POST'])
def huawei_sync(athlete_id):
    """Trigger manual sync for Huawei data"""
    success, message = sync_huawei_data(athlete_id)
    
    if success:
        return jsonify({"message": message})
    else:
        return jsonify({"error": message}), 400
