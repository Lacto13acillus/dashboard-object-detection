from flask import Blueprint, request, jsonify, redirect
from app.services.strava_service import get_auth_url, exchange_token, sync_activities
from app.models.athlete import Athlete

strava_bp = Blueprint('strava_bp', __name__)

@strava_bp.route('/api/strava/auth/<athlete_id>', methods=['GET'])
def strava_auth(athlete_id):
    """Redirect user to Strava OAuth page"""
    athlete = Athlete.query.get(athlete_id)
    if not athlete:
        return jsonify({"error": "Athlete not found"}), 404
        
    auth_url = get_auth_url(athlete_id)
    return redirect(auth_url)

@strava_bp.route('/api/strava/callback', methods=['GET'])
def strava_callback():
    """Handle Strava OAuth callback"""
    error = request.args.get('error')
    if error:
        return jsonify({"error": f"Authorization failed: {error}"}), 400
        
    code = request.args.get('code')
    athlete_id = request.args.get('athlete_id')
    
    if not code or not athlete_id:
        return jsonify({"error": "Missing code or athlete_id"}), 400
        
    success, message = exchange_token(code, athlete_id)
    
    if success:
        html = f"""
        <html>
        <head>
            <title>Strava Connected</title>
            <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap" rel="stylesheet">
            <style>
                body {{ font-family: 'Inter', sans-serif; background: #0f172a; color: white; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }}
                .container {{ text-align: center; background: #1e293b; padding: 3rem; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); border-top: 4px solid #fc4c02; }}
                h2 {{ color: #4ade80; margin-bottom: 1rem; }}
                .btn {{ display: inline-block; margin-top: 1.5rem; padding: 0.75rem 1.5rem; background: #3b82f6; color: white; text-decoration: none; border-radius: 6px; font-weight: 600; transition: background 0.2s; }}
                .btn:hover {{ background: #2563eb; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>✅ Strava Connected Successfully!</h2>
                <p>Data akun Strava Anda telah berhasil dihubungkan.</p>
                <a href="/integrations" class="btn">Kembali ke Dashboard</a>
            </div>
        </body>
        </html>
        """
        return html, 200
    else:
        return jsonify({"error": message}), 500

@strava_bp.route('/api/strava/sync/<athlete_id>', methods=['POST'])
def strava_sync(athlete_id):
    """Manually trigger a sync of activities"""
    athlete = Athlete.query.get(athlete_id)
    if not athlete:
        return jsonify({"error": "Athlete not found"}), 404
        
    if not athlete.strava_access_token:
        return jsonify({"error": "Athlete is not connected to Strava"}), 400
        
    success, message = sync_activities(athlete)
    
    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 500
