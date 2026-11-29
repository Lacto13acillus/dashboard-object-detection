from flask import Blueprint, request, jsonify, redirect, render_template_string
from app.services.polar_service import get_polar_auth_url, exchange_polar_token, sync_polar_activities
from app.models.athlete import Athlete

polar_bp = Blueprint('polar_bp', __name__)

@polar_bp.route('/api/polar/auth/<athlete_id>', methods=['GET'])
def polar_auth(athlete_id):
    """Redirect user to Polar OAuth page"""
    athlete = Athlete.query.get(athlete_id)
    if not athlete:
        return jsonify({"error": "Athlete not found"}), 404
        
    auth_url = get_polar_auth_url(athlete_id)
    return redirect(auth_url)

@polar_bp.route('/api/polar/callback', methods=['GET'])
def polar_callback():
    """Handle Polar OAuth callback"""
    error = request.args.get('error')
    if error:
        return jsonify({"error": f"Authorization failed: {error}"}), 400
        
    code = request.args.get('code')
    athlete_id = request.args.get('state') # We passed athlete_id in state
    
    if not code or not athlete_id:
        return jsonify({"error": "Missing code or athlete_id (state)"}), 400
        
    success, message = exchange_polar_token(code, athlete_id)
    
    if success:
        html = f"""
        <html>
        <head>
            <title>Polar Connected</title>
            <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
            <style>
                body {{
                    font-family: 'Inter', sans-serif;
                    background-color: #0f172a;
                    color: white;
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    justify-content: center;
                    height: 100vh;
                    margin: 0;
                }}
                .success-box {{
                    background-color: #1e293b;
                    padding: 3rem;
                    border-radius: 12px;
                    text-align: center;
                    box-shadow: 0 10px 25px rgba(0,0,0,0.5);
                    border: 1px solid rgba(255,255,255,0.1);
                }}
                h1 {{ color: #4ade80; margin-bottom: 1rem; }}
                p {{ color: #94a3b8; margin-bottom: 2rem; line-height: 1.5; }}
                .btn {{
                    background-color: #3b82f6;
                    color: white;
                    padding: 0.75rem 1.5rem;
                    text-decoration: none;
                    border-radius: 6px;
                    font-weight: 600;
                    transition: background-color 0.2s;
                }}
                .btn:hover {{ background-color: #2563eb; }}
            </style>
        </head>
        <body>
            <div class="success-box">
                <h1>✅ Polar AccessLink Connected!</h1>
                <p>Your Polar account has been successfully linked to your profile.<br>We have also registered your account to start collecting data.</p>
                <a href="/integrations" class="btn">Kembali ke Dashboard</a>
            </div>
        </body>
        </html>
        """
        return render_template_string(html)
    else:
        return jsonify({"error": message}), 400

@polar_bp.route('/api/polar/sync/<athlete_id>', methods=['POST'])
def polar_sync(athlete_id):
    """Trigger Polar activities sync"""
    success, message = sync_polar_activities(athlete_id)
    if success:
        return jsonify({"message": message})
    else:
        return jsonify({"error": message}), 400
