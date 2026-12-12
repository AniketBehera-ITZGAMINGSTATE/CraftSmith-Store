import os
import uuid
from functools import wraps
from flask import Flask, render_template_string, request, jsonify, session
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'craftsmith-super-secret-key-2026')

# Admin Credentials (override via environment variables in production)
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL', 'admin@craftsmith.com')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')

# Separate Upload Directories
BASE_UPLOAD_DIR = os.path.join(app.root_path, 'static', 'uploads')
ADMIN_UPLOAD_DIR = os.path.join(BASE_UPLOAD_DIR, 'admin')
CUSTOMER_UPLOAD_DIR = os.path.join(BASE_UPLOAD_DIR, 'customer')

os.makedirs(ADMIN_UPLOAD_DIR, exist_ok=True)
os.makedirs(CUSTOMER_UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

# Server-side tracking of admin product images (product_id -> filename)
admin_product_images = {}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('is_admin'):
            return jsonify({'error': 'Unauthorized: Admin privileges required.'}), 403
        return f(*args, **kwargs)
    return decorated_function

# --- AUTHENTICATION ENDPOINTS ---

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json() or {}
    email = data.get('email', '').strip()
    password = data.get('password', '')
    is_signup = data.get('is_signup', False)
    name = data.get('name', '').strip()

    if not email or not password:
        return jsonify({'error': 'Email and password are required.'}), 400

    # Admin Check
    if not is_signup and email.lower() == ADMIN_EMAIL.lower():
        if password == ADMIN_PASSWORD:
            session['is_admin'] = True
            session['user_name'] = 'Admin'
            return jsonify({'success': True, 'user': 'Admin', 'is_admin': True})
        else:
            return jsonify({'error': 'Invalid admin credentials.'}), 401

    # Standard Customer Login / Registration
    session['is_admin'] = False
    user_display = name if (is_signup and name) else email.split('@')[0]
    session['user_name'] = user_display
    return jsonify({'success': True, 'user': user_display, 'is_admin': False})

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'success': True})

# --- PRIVATE ADMIN IMAGE ENDPOINTS (PROTECTED) ---

@app.route('/api/admin/upload/<int:product_id>', methods=['POST'])
@admin_required
def admin_upload(product_id):
    if 'image' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['image']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid or missing image file'}), 400

    # Remove old admin image for this product if one exists
    old_filename = admin_product_images.get(product_id)
    if old_filename:
        old_path = os.path.join(ADMIN_UPLOAD_DIR, old_filename)
        if os.path.exists(old_path):
            os.remove(old_path)

    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"admin_prod_{product_id}_{uuid.uuid4().hex[:8]}.{ext}"
    file.save(os.path.join(ADMIN_UPLOAD_DIR, filename))
    admin_product_images[product_id] = filename

    return jsonify({
        'success': True,
        'image_url': f"/static/uploads/admin/{filename}"
    })

@app.route('/api/admin/delete/<int:product_id>', methods=['DELETE'])
@admin_required
def admin_delete(product_id):
    old_filename = admin_product_images.pop(product_id, None)
    if old_filename:
        old_path = os.path.join(ADMIN_UPLOAD_DIR, old_filename)
        if os.path.exists(old_path):
            os.remove(old_path)
    return jsonify({'success': True})

# --- CUSTOMER CUSTOMIZATION UPLOAD ENDPOINT (PUBLIC, ISOLATED) ---

@app.route('/api/customer/upload/<int:product_id>', methods=['POST'])
def customer_upload(product_id):
    if 'image' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['image']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid or missing image file'}), 400

    ext = file.filename.rsplit('.', 1)[1].lower()
    custom_ref = f"cust_{product_id}_{uuid.uuid4().hex[:10]}.{ext}"
    file.save(os.path.join(CUSTOMER_UPLOAD_DIR, custom_ref))

    # Returns only a reference ID for the order; does NOT touch main product catalog
    return jsonify({
        'success': True,
        'custom_file_ref': custom_ref,
        'original_name': secure_filename(file.filename)
    })

# --- MAIN PAGE ---

HTML_CONTENT = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Craft Smith</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', Roboto, sans-serif; }
        body { background-color: #f1f2f6; color: #212121; padding-bottom: 60px; }
        
        header { 
            background-color: #2874f0; 
            color: white; 
            padding: 12px 6%; 
            display: flex; 
            align-items: center; 
            justify-content: space-between; 
            gap: 15px;
            position: sticky; 
            top: 0; 
            z-index: 1000; 
            box-shadow: 0 3px 6px rgba(0,0,0,0.15); 
        }
        .logo { font-size: 22px; font-weight: bold; font-style: italic; white-space: nowrap; }
        
        .search-container { display: flex; flex: 1; max-width: 500px; }
        .search-container input { width: 100%; padding: 8px 12px; border: none; border-radius: 4px 0 0 4px; outline: none; font-size: 13px; }
        .search-container button { background: #ffe500; border: none; padding: 8px 16px; cursor: pointer; font-weight: bold; color: #2874f0; border-radius: 0 4px 4px 0; }

        .header-actions { display: flex; gap: 10px; align-items: center; white-space: nowrap; }
        .auth-btn { background: white; color: #2874f0; border: none; padding: 8px 14px; font-weight: bold; border-radius: 4px; cursor: pointer; font-size: 13px; }
        .logout-btn { background: #dc3545; color: white; border: none; padding: 6px 10px; font-weight: bold; border-radius: 4px; cursor: pointer; font-size: 12px; }
        .cart-icon-btn { background: #ffe500; color: #2874f0; border: none; padding: 8px 14px; font-weight: bold; border-radius: 4px; cursor: pointer; font-size: 13px; }
        
        .container { max-width: 1240px; margin: 25px auto; padding: 0 20px; }
        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 24px; align-items: start; }
        
        .card { 
            background: white; 
            border-radius: 8px; 
            padding: 16px; 
            text-align: center; 
            border: 1px solid #e0e0e0; 
            display: flex; 
            flex-direction: column; 
            justify-content: space-between; 
            box-shadow: 0 2px 8px rgba(0,0,0,0.06); 
            min-height: 540px;
        }
        .card:hover { transform: translateY(-3px); box-shadow: 0 6px 16px rgba(0,0,0,0.12); transition: all 0.2s ease-in-out; }
        
        .card-img-wrapper {
            width: 100%;
            height: 190px;
            background: #fafafa;
            border: 1px solid #eee;
            border-radius: 6px;
            margin-bottom: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 10px;
            overflow: hidden;
        }

        .card-img-wrapper img { 
            width: 100%; 
            height: 100%; 
            object-fit: contain; 
            border-radius: 4px; 
        }
        
        .card h4 { font-size: 16px; margin-bottom: 6px; color: #111; }
        .card .price { font-size: 18px; font-weight: bold; color: #28a745; margin-bottom: 8px; }
        
        .theme-select-box { display: flex; flex-direction: column; gap: 6px; margin: 8px 0; text-align: left; }
        .theme-select-box label { font-size: 11px; font-weight: bold; color: #555; text-transform: uppercase; }
        .theme-select-box select, .theme-select-box input { width: 100%; padding: 7px; border: 1px solid #ccc; border-radius: 4px; font-size: 12px; outline: none; }
        
        /* 1. CUSTOMER CUSTOMIZATION UPLOAD BOX (PUBLIC) */
        .customer-upload-box {
            border: 1px dashed #2874f0;
            background: #f0f7ff;
            border-radius: 6px;
            padding: 8px;
            margin-top: 6px;
            text-align: center;
        }
        .btn-customer-import {
            background: #2874f0;
            color: white;
            border: none;
            padding: 8px 10px;
            font-size: 12px;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            width: 100%;
        }
        .btn-customer-import:hover { background: #1a5bc4; }
        .customer-status-text { font-size: 11px; color: #155724; font-weight: bold; margin-top: 4px; display: none; }

        /* 2. PRIVATE ADMIN UPLOAD BOX (SERVER-RENDERED ONLY FOR ADMIN) */
        .admin-upload-box {
            border: 1px solid #7c3aed;
            background: #f5f3ff;
            border-radius: 6px;
            padding: 8px;
            margin-top: 8px;
            text-align: center;
        }
        .btn-admin-import {
            background: #7c3aed;
            color: white;
            border: none;
            padding: 7px 10px;
            font-size: 11px;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            width: 100%;
            margin-bottom: 4px;
        }
        .btn-admin-import:hover { background: #6d28d9; }
        .btn-admin-delete {
            background: #dc3545;
            color: white;
            border: none;
            padding: 5px 8px;
            font-size: 11px;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            width: 100%;
        }
        .btn-admin-delete:hover { background: #b02a37; }

        /* DRAWING CANVAS BOX */
        .canvas-container {
            border: 2px dashed #ff9f00;
            background: #ffffff;
            border-radius: 6px;
            margin-top: 8px;
            padding: 6px;
            text-align: center;
        }

        canvas {
            background: #ffffff;
            border: 1px solid #e0e0e0;
            border-radius: 4px;
            cursor: crosshair;
            touch-action: none;
        }

        .color-palette {
            display: flex;
            gap: 6px;
            align-items: center;
            justify-content: center;
            margin-top: 6px;
        }

        .color-swatch {
            width: 18px;
            height: 18px;
            border-radius: 50%;
            cursor: pointer;
            border: 2px solid #fff;
            box-shadow: 0 0 2px rgba(0,0,0,0.4);
        }
        .color-swatch.active { transform: scale(1.2); border-color: #333; }

        .btn-tool {
            color: white;
            border: none;
            padding: 6px 10px;
            font-size: 11px;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            margin-top: 6px;
            width: 100%;
        }
        .btn-clear { background: #dc3545; }
        .btn-lock { background: #10b981; }
        .btn-tool:disabled { background: #9ca3af !important; cursor: not-allowed; }
        
        .btn-group { display: flex; gap: 12px; margin-top: 14px; }
        .btn-add { background: #ff9f00; color: white; border: none; padding: 10px; border-radius: 4px; cursor: pointer; font-weight: bold; flex: 1; font-size: 13px; }
        .btn-buy { background: #fb641b; color: white; border: none; padding: 10px; border-radius: 4px; cursor: pointer; font-weight: bold; flex: 1; font-size: 13px; }
        .btn-add:hover { background: #e68f00; }
        .btn-buy:hover { background: #e0530f; }

        /* MODALS */
        .modal-overlay { position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.6); display: none; justify-content: center; align-items: center; z-index: 2000; }
        .modal-box { background: white; padding: 24px; border-radius: 8px; width: 90%; max-width: 480px; box-shadow: 0 5px 20px rgba(0,0,0,0.2); position: relative; }
        .modal-box h3 { margin-bottom: 15px; color: #111; font-size: 18px; border-bottom: 1px solid #eee; padding-bottom: 8px; }
        .modal-box .close-btn { position: absolute; top: 12px; right: 16px; font-size: 20px; cursor: pointer; color: #888; }
        .form-group { margin-bottom: 12px; text-align: left; }
        .form-group label { display: block; font-size: 12px; font-weight: bold; margin-bottom: 4px; color: #444; }
        .form-group input, .form-group select { width: 100%; padding: 8px; border: 1px solid #ccc; border-radius: 4px; font-size: 13px; }
        .summary-row { display: flex; justify-content: space-between; font-size: 14px; margin: 8px 0; }
        .total-row { font-size: 16px; font-weight: bold; border-top: 1px solid #ddd; padding-top: 8px; margin-top: 8px; color: #2874f0; }
        .btn-confirm { background: #2874f0; color: white; border: none; padding: 10px; width: 100%; border-radius: 4px; font-size: 15px; font-weight: bold; cursor: pointer; margin-top: 12px; }
        .auth-switch { font-size: 12px; margin-top: 10px; color: #2874f0; cursor: pointer; text-decoration: underline; }
    </style>
</head>
<body>

    <header>
        <div class="logo">Craft Smith</div>
        
        <div class="search-container">
            <input type="text" id="searchInput" placeholder="Search paper wallets, ddakji, glider..." onkeyup="filterProducts()">
            <button>Search</button>
        </div>

        <div class="header-actions">
            {% if is_admin %}
                <span id="userGreeting" style="font-size:13px; font-weight:bold; background:#7c3aed; padding:4px 8px; border-radius:4px;">👑 Admin Mode</span>
                <button class="logout-btn" onclick="logoutUser()">Logout</button>
            {% elif user_name %}
                <span id="userGreeting" style="font-size:13px; font-weight:bold;">Hi, {{ user_name }}</span>
                <button class="logout-btn" onclick="logoutUser()">Logout</button>
            {% else %}
                <button class="auth-btn" id="loginHeaderBtn" onclick="openModal('authModal')">Sign In / Register</button>
            {% endif %}
            <button class="cart-icon-btn" onclick="openCartModal()">🛒 Cart (<span id="cart-count">0</span>)</button>
        </div>
    </header>

    <div class="container">
        <h3 style="margin-bottom: 20px; color: #333; font-size: 20px;">Handcrafted Paper Collection</h3>
        <div class="grid" id="product-grid"></div>
    </div>

    <!-- AUTH MODAL -->
    <div class="modal-overlay" id="authModal">
        <div class="modal-box">
            <span class="close-btn" onclick="closeModal('authModal')">&times;</span>
            <h3 id="authTitle">Sign In</h3>
            
            <div class="form-group" id="nameGroup" style="display:none;">
                <label>Full Name</label>
                <input type="text" id="authName" placeholder="Enter full name">
            </div>
            <div class="form-group">
                <label>Email Address</label>
                <input type="email" id="authEmail" placeholder="name@example.com">
            </div>
            <div class="form-group">
                <label>Password</label>
                <input type="password" id="authPassword" placeholder="Enter password">
            </div>

            <button class="btn-confirm" id="authSubmitBtn" onclick="handleAuth()">Sign In</button>
            <div style="text-align:center;">
                <span class="auth-switch" id="authToggle" onclick="toggleAuthMode()">New to Craft Smith? Create an account</span>
            </div>
        </div>
    </div>

    <!-- BUY NOW MODAL -->
    <div class="modal-overlay" id="buyModal">
        <div class="modal-box">
            <span class="close-btn" onclick="closeModal('buyModal')">&times;</span>
            <h3>Checkout Order</h3>
            <div id="buyProductDetails" style="font-size:13px; margin-bottom:12px; color:#555; background:#f9f9f9; padding:8px; border-radius:4px;"></div>
            
            <div class="form-group">
                <label>Full Name</label>
                <input type="text" id="custName" value="{{ user_name or '' }}" placeholder="Enter your full name">
            </div>
            <div class="form-group">
                <label>Delivery Address</label>
                <input type="text" id="custAddress" placeholder="Street, Apartment / House No.">
            </div>
            <div class="form-group">
                <label>Delivery Location</label>
                <select id="custLocation" onchange="updateShipping()">
                    <option value="30">Local City / Metro (₹30 Delivery)</option>
                    <option value="50">Regional State (₹50 Delivery)</option>
                    <option value="90">National Outstation (₹90 Delivery)</option>
                    <option value="120">Express Air Delivery (₹120 Delivery)</option>
                </select>
            </div>

            <div class="summary-row">
                <span>Item Price:</span>
                <span id="summaryPrice">₹0</span>
            </div>
            <div class="summary-row">
                <span>Delivery Charge:</span>
                <span id="summaryShipping">₹30</span>
            </div>
            <div class="summary-row total-row">
                <span>Total Amount Payable:</span>
                <span id="summaryTotal">₹0</span>
            </div>

            <button class="btn-confirm" onclick="confirmOrder()">Confirm Order</button>
        </div>
    </div>

    <!-- CART MODAL -->
    <div class="modal-overlay" id="cartModal">
        <div class="modal-box">
            <span class="close-btn" onclick="closeModal('cartModal')">&times;</span>
            <h3>Your Shopping Cart</h3>
            <div id="cartList" style="max-height: 200px; overflow-y: auto; text-align: left; margin-bottom: 12px;"></div>
            <div class="summary-row total-row">
                <span>Cart Subtotal:</span>
                <span id="cartSubtotal">₹0</span>
            </div>
            <button class="btn-confirm" style="background:#fb641b;" onclick="checkoutCart()">Proceed to Buy All</button>
        </div>
    </div>

    <script>
        // Server-injected admin flag & admin-uploaded product image overrides
        const IS_ADMIN = {{ 'true' if is_admin else 'false' }};
        const ADMIN_IMAGES = {{ admin_images | tojson }};

        const footballTeams = ["Real Madrid", "Barcelona", "Liverpool", "Arsenal", "Al Nassr", "Bayern Munich", "Juventus", "Manchester United", "Manchester City", "Chelsea", "Santos FC"];
        const carModels = ["BMW", "Mercedes", "Lamborghini", "Ferrari", "Supra", "Bugatti"];
        const bikeModels = ["Kawasaki Ninja H2R", "Ducati Panigale V4 R", "Yamaha YZF-R1 [Black/Stealth Edition]", "Royal Enfield Meteor"];
        const marvelHeroes = ["1. Spider-Man", "2. Iron Man", "3. Thor", "4. Hulk", "5. Wolverine"];

        const walletThemes = [
            "1. Pokémon",
            "2. Football",
            "3. Limited Edition- 2026-27",
            "4. Space",
            "5. Custom Drawing Canvas",
            "6. Barbie",
            "7. Hello Kitty",
            "8. Cute Smiley",
            "9. Cinnamoroll",
            "10. Kuromi",
            "11. My Melody",
            "12. Cars",
            "13. Bikes"
        ];

        const availableColors = ["#2874f0", "#dc3545", "#28a745", "#111111", "#ff9f00", "#6f42c1"];

        const defaultImages = {
            1: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 -20 500 380' fill='%23ffffff' stroke='%23d0d0d0' stroke-width='2'%3E%3Crect x='10' y='10' width='480' height='320' rx='4' fill='%23fafafa'/%3E%3Crect x='30' y='10' width='440' height='60' fill='%23e6ecef' stroke='%23bcc4ca'/%3E%3Ctext x='150' y='48' font-size='20' fill='%231b7e46' font-weight='bold' stroke='none'%3E₹500 RESERVE BANK OF INDIA%3C/text%3E%3Crect x='30' y='90' width='440' height='220' fill='%23ffffff' stroke='%23cccccc'/%3E%3Crect x='50' y='140' width='190' height='100' fill='%230f4c81' rx='4'/%3E%3Ctext x='140' y='195' font-size='20' fill='%23ffffff' font-weight='bold' stroke='none'%3EVISA%3C/text%3E%3Crect x='260' y='140' width='190' height='100' fill='%231e1e1e' rx='4'/%3E%3Ctext x='340' y='195' font-size='20' fill='%23ea5b0c' font-weight='bold' stroke='none'%3ERuPay%3C/text%3E%3C/svg%3E",
            2: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 -20 500 380' fill='%23ffffff' stroke='%23d0d0d0' stroke-width='2'%3E%3Crect x='10' y='10' width='480' height='320' rx='4' fill='%23fafafa'/%3E%3Crect x='30' y='10' width='440' height='60' fill='%23e6ecef' stroke='%23bcc4ca'/%3E%3Ctext x='150' y='48' font-size='20' fill='%231b7e46' font-weight='bold' stroke='none'%3E₹500 RESERVE BANK OF INDIA%3C/text%3E%3Crect x='30' y='90' width='440' height='220' fill='%23ffffff' stroke='%23cccccc'/%3E%3Cpolygon points='50,200 145,110 240,200 145,290' fill='%230f4c81'/%3E%3Cpolygon points='260,200 355,110 450,200 355,290' fill='%231e1e1e'/%3E%3Ctext x='115' y='205' font-size='16' fill='%23ffffff' font-weight='bold' stroke='none'%3EVISA%3C/text%3E%3Ctext x='315' y='205' font-size='16' fill='%23ea5b0c' font-weight='bold' stroke='none'%3ERuPay%3C/text%3E%3C/svg%3E",
            3: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 -10 500 340' fill='none' stroke='%23cccccc' stroke-width='3'%3E%3Crect x='20' y='10' width='140' height='290' fill='%2300a8ff' rx='4'/%3E%3Cpolygon points='20,10 160,10 90,150' fill='%230088cc'/%3E%3Crect x='180' y='10' width='140' height='290' fill='%23e84118' rx='4'/%3E%3Cpolygon points='180,10 320,10 250,150' fill='%23c23616'/%3E%3Crect x='340' y='10' width='140' height='290' fill='%23ffffff' rx='4' stroke='%23b2bec3'/%3E%3Cpolygon points='340,10 480,10 410,150' fill='%23f5f6fa' stroke='%23b2bec3'/%3E%3C/svg%3E",
            4: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 -10 300 240' fill='none' stroke='%23333' stroke-width='2'%3E%3Crect x='30' y='10' width='110' height='110' fill='%234b7bec'/%3E%3Cpolygon points='30,10 140,120 30,120' fill='%233867d6'/%3E%3Crect x='160' y='10' width='110' height='110' fill='%23eb3b5a'/%3E%3Cpolygon points='160,10 270,120 160,120' fill='%23fc5c65'/%3E%3Ctext x='70' y='180' font-size='16' fill='%23555' stroke='none'%3EKorean Ddakji Battle Tile%3C/text%3E%3C/svg%3E",
            5: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 200' fill='none' stroke='%232874f0' stroke-width='2'%3E%3Crect x='20' y='20' width='160' height='160' fill='%23f0f7ff' rx='6' stroke-dasharray='4'/%3E%3Ctext x='35' y='105' font-size='14' fill='%232874f0' font-weight='bold' stroke='none'%3ESquare Ddakji Canvas%3C/text%3E%3C/svg%3E",
            6: "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 500 280' fill='none' stroke='%23555' stroke-width='3'%3E%3Cg transform='translate(20,20)'%3E%3Cpolygon points='100,10 10,230 100,200 190,230' fill='%23ffffff' stroke='%23888'/%3E%3Cline x1='100' y1='10' x2='100' y2='200' stroke='%23888'/%3E%3Ctext x='50' y='255' font-size='13' fill='%23666' stroke='none'%3ETop Fold View%3C/text%3E%3C/g%3E%3Cg transform='translate(240,20)'%3E%3Cpolygon points='10,40 220,130 10,190' fill='%23f5f5f5' stroke='%23888'/%3E%3Cpolygon points='10,40 220,130 30,90' fill='%23ffffff' stroke='%23888'/%3E%3Ctext x='70' y='255' font-size='13' fill='%23666' stroke='none'%3ESide Wing View%3C/text%3E%3C/g%3E%3C/svg%3E"
        };

        const products = [
            { id: 1, name: "Card Holder Paper Wallet", price: 10, isWallet: true },
            { id: 2, name: "Diamond Slot Paper Wallet", price: 10, isWallet: true },
            { id: 3, name: "Envelope Fold Paper Wallet", price: 10, isWallet: true },
            { id: 4, name: "Korean Ddakji (Classic Battle Tile)", price: 10, isWallet: false },
            { id: 5, name: "Custom Korean Ddakji (Square Tile)", price: 10, isCustomDdakji: true },
            { id: 6, name: "Glider Paper Plane (Top & Side Fold)", price: 10, isWallet: false }
        ];

        let cartItems = [];
        let currentCheckoutProduct = null;
        let isSignUpMode = false;
        const canvasStates = {};
        // Isolated customer uploads stored in memory for the current session's orders
        const customerCustomUploads = {};

        function getProductDisplayImage(productId) {
            return ADMIN_IMAGES[productId] || defaultImages[productId];
        }

        function renderProducts(list) {
            const grid = document.getElementById('product-grid');
            grid.innerHTML = list.map(p => {
                let customControls = '';
                
                // 1. CUSTOMER CUSTOMIZATION UPLOAD BUTTON (Visible to everyone, never changes main product image)
                const customerUploadHTML = `
                    <div class="customer-upload-box">
                        <label style="font-size:11px; font-weight:bold; color:#2874f0; display:block; margin-bottom:4px;">📷 Customise with Your Picture:</label>
                        <input type="file" id="cust-file-${p.id}" accept="image/*" onchange="uploadCustomerPicture(${p.id}, event)" style="display:none;">
                        <button class="btn-customer-import" onclick="document.getElementById('cust-file-${p.id}').click()">Upload Your Custom Picture</button>
                        <div class="customer-status-text" id="cust-status-${p.id}"></div>
                    </div>
                `;

                // 2. PRIVATE ADMIN UPLOAD CONTROLS (Rendered ONLY if server verified IS_ADMIN === true)
                let adminControlsHTML = '';
                if (IS_ADMIN) {
                    adminControlsHTML = `
                        <div class="admin-upload-box">
                            <label style="font-size:11px; font-weight:bold; color:#7c3aed; display:block; margin-bottom:4px;">🔒 Admin Product Photo Control:</label>
                            <input type="file" id="admin-file-${p.id}" accept="image/*" onchange="uploadAdminPicture(${p.id}, event)" style="display:none;">
                            <button class="btn-admin-import" onclick="document.getElementById('admin-file-${p.id}').click()">Replace Product Display Image</button>
                            <button class="btn-admin-delete" onclick="deleteAdminPicture(${p.id})">Reset to Default Image</button>
                        </div>
                    `;
                }

                if (p.isWallet) {
                    customControls = `
                        <div class="theme-select-box">
                            <label>Theme Option:</label>
                            <select id="theme-${p.id}" onchange="handleThemeChange(${p.id})">
                                ${walletThemes.map(t => `<option value="${t}">${t}</option>`).join('')}
                            </select>
                            
                            <div id="sub-team-container-${p.id}" style="display: none;">
                                <label>Choose Football Club:</label>
                                <select id="team-${p.id}">
                                    ${footballTeams.map(ft => `<option value="${ft}">${ft}</option>`).join('')}
                                </select>
                            </div>

                            <div id="sub-marvel-container-${p.id}" style="display: none;">
                                <label>Select Superhero:</label>
                                <select id="marvel-${p.id}">
                                    ${marvelHeroes.map(m => `<option value="${m}">${m}</option>`).join('')}
                                </select>
                            </div>

                            <div id="sub-car-container-${p.id}" style="display: none;">
                                <label>Select Car Model:</label>
                                <select id="car-${p.id}">
                                    ${carModels.map(c => `<option value="${c}">${c}</option>`).join('')}
                                </select>
                            </div>

                            <div id="sub-bike-container-${p.id}" style="display: none;">
                                <label>Select Bike Model:</label>
                                <select id="bike-${p.id}">
                                    ${bikeModels.map(b => `<option value="${b}">${b}</option>`).join('')}
                                </select>
                            </div>

                            ${customerUploadHTML}

                            <div id="custom-container-${p.id}" style="display: none;">
                                ${renderCanvasControls(p.id, 220, 110)}
                            </div>
                        </div>
                    `;
                } else if (p.isCustomDdakji) {
                    customControls = `
                        <div class="theme-select-box">
                            ${customerUploadHTML}

                            <div class="canvas-container" style="margin-top:8px;">
                                <label style="font-size:11px; font-weight:bold; color:#ff9f00; display:block; margin-bottom:4px;">🎨 Draw Square Ddakji Design:</label>
                                ${renderCanvasControls(p.id, 160, 160)}
                            </div>
                        </div>
                    `;
                } else {
                    customControls = `
                        <div class="theme-select-box">
                            ${customerUploadHTML}
                        </div>
                    `;
                }

                return `
                    <div class="card" id="card-${p.id}">
                        <div>
                            <div class="card-img-wrapper">
                                <img id="card-main-img-${p.id}" src="${getProductDisplayImage(p.id)}" alt="${p.name}">
                            </div>
                            <h4>${p.name}</h4>
                            <div class="price">₹${p.price}</div>
                            ${adminControlsHTML}
                            ${customControls}
                        </div>
                        <div class="btn-group">
                            <button class="btn-add" onclick="addToCart(${p.id})">Add to Cart</button>
                            <button class="btn-buy" onclick="buyNow(${p.id})">Buy Now</button>
                        </div>
                    </div>
                `;
            }).join('');

            list.forEach(p => {
                if (p.isCustomDdakji) initCanvas(p.id, 160, 160);
                // Restore customer upload status text if already uploaded this session
                if (customerCustomUploads[p.id]) {
                    const statusEl = document.getElementById(`cust-status-${p.id}`);
                    if (statusEl) {
                        statusEl.style.display = 'block';
                        statusEl.innerText = `✓ Attached: ${customerCustomUploads[p.id].original_name}`;
                    }
                }
            });
        }

        function renderCanvasControls(id, width, height) {
            return `
                <div class="canvas-container">
                    <canvas id="canvas-${id}" width="${width}" height="${height}"></canvas>
                    
                    <div class="color-palette">
                        <span style="font-size:10px; font-weight:bold;">Pen Color:</span>
                        ${availableColors.map((c, i) => `<div class="color-swatch ${i===0?'active':''}" style="background:${c};" onclick="setPenColor(${id}, '${c}', this)"></div>`).join('')}
                    </div>

                    <button class="btn-tool btn-clear" id="btn-clear-${id}" onclick="clearCanvas(${id})">Clear Canvas</button>
                    <button class="btn-tool btn-lock" id="btn-lock-${id}" onclick="lockCanvasDrawing(${id})">🔒 Save Drawing for Order</button>
                </div>
            `;
        }

        renderProducts(products);

        function filterProducts() {
            const query = document.getElementById('searchInput').value.toLowerCase();
            const filtered = products.filter(p => p.name.toLowerCase().includes(query));
            renderProducts(filtered);
        }

        // --- 1. CUSTOMER UPLOAD HANDLER (Does NOT change main product display) ---
        async function uploadCustomerPicture(id, event) {
            const file = event.target.files[0];
            if (!file) return;

            const formData = new FormData();
            formData.append('image', file);

            try {
                const res = await fetch(`/api/customer/upload/${id}`, {
                    method: 'POST',
                    body: formData
                });
                const data = await res.json();
                if (!res.ok) return alert(data.error || 'Upload failed.');

                customerCustomUploads[id] = {
                    ref: data.custom_file_ref,
                    original_name: data.original_name
                };

                const statusEl = document.getElementById(`cust-status-${id}`);
                if (statusEl) {
                    statusEl.style.display = 'block';
                    statusEl.innerText = `✓ Attached: ${data.original_name}`;
                }
                alert('Your custom picture has been saved for your order! (Product preview remains unchanged)');
            } catch (err) {
                alert('Error uploading custom picture.');
            }
        }

        // --- 2. PRIVATE ADMIN UPLOAD & DELETE HANDLERS ---
        async function uploadAdminPicture(id, event) {
            if (!IS_ADMIN) return;
            const file = event.target.files[0];
            if (!file) return;

            const formData = new FormData();
            formData.append('image', file);

            try {
                const res = await fetch(`/api/admin/upload/${id}`, {
                    method: 'POST',
                    body: formData
                });
                const data = await res.json();
                if (!res.ok) return alert(data.error || 'Admin upload failed.');

                ADMIN_IMAGES[id] = data.image_url;
                const mainImg = document.getElementById(`card-main-img-${id}`);
                if (mainImg) mainImg.src = data.image_url;
                alert('Admin: Main product display image updated!');
            } catch (err) {
                alert('Error updating product image.');
            }
        }

        async function deleteAdminPicture(id) {
            if (!IS_ADMIN) return;
            try {
                const res = await fetch(`/api/admin/delete/${id}`, { method: 'DELETE' });
                if (!res.ok) return alert('Failed to reset image.');

                delete ADMIN_IMAGES[id];
                const mainImg = document.getElementById(`card-main-img-${id}`);
                if (mainImg) mainImg.src = defaultImages[id];
                alert('Admin: Product display image reset to default.');
            } catch (err) {
                alert('Error resetting image.');
            }
        }

        // --- DRAWING CANVAS HANDLERS ---
        function initCanvas(id, width = 220, height = 110) {
            const canvas = document.getElementById(`canvas-${id}`);
            if (!canvas || canvasStates[id]) return;
            const ctx = canvas.getContext('2d');
            let drawing = false;

            canvasStates[id] = { canvas, ctx, color: availableColors[0], locked: false, w: width, h: height };

            function getPos(e) {
                const rect = canvas.getBoundingClientRect();
                const clientX = e.touches ? e.touches[0].clientX : e.clientX;
                const clientY = e.touches ? e.touches[0].clientY : e.clientY;
                return { x: clientX - rect.left, y: clientY - rect.top };
            }

            function startDraw(e) {
                if (canvasStates[id].locked) return;
                drawing = true;
                const pos = getPos(e);
                ctx.beginPath();
                ctx.moveTo(pos.x, pos.y);
            }

            function draw(e) {
                if (!drawing || canvasStates[id].locked) return;
                const pos = getPos(e);
                ctx.lineWidth = 3;
                ctx.lineCap = 'round';
                ctx.strokeStyle = canvasStates[id].color;
                ctx.lineTo(pos.x, pos.y);
                ctx.stroke();
            }

            function stopDraw() {
                drawing = false;
                ctx.beginPath();
            }

            canvas.addEventListener('mousedown', startDraw);
            canvas.addEventListener('mousemove', draw);
            canvas.addEventListener('mouseup', stopDraw);
            canvas.addEventListener('mouseleave', stopDraw);

            canvas.addEventListener('touchstart', startDraw);
            canvas.addEventListener('touchmove', draw);
            canvas.addEventListener('touchend', stopDraw);
        }

        function setPenColor(id, color, elem) {
            if (canvasStates[id]) {
                canvasStates[id].color = color;
                const parent = elem.parentElement;
                parent.querySelectorAll('.color-swatch').forEach(s => s.classList.remove('active'));
                elem.classList.add('active');
            }
        }

        function lockCanvasDrawing(id) {
            if (!canvasStates[id]) return;
            canvasStates[id].locked = true;
            const lockBtn = document.getElementById(`btn-lock-${id}`);
            const clearBtn = document.getElementById(`btn-clear-${id}`);
            if (lockBtn) {
                lockBtn.disabled = true;
                lockBtn.innerText = '🔒 Drawing Saved for Order';
            }
            if (clearBtn) clearBtn.disabled = true;
            alert('Drawing saved for your order!');
        }

        function clearCanvas(id) {
            if (canvasStates[id] && !canvasStates[id].locked) {
                const { ctx, w, h } = canvasStates[id];
                ctx.clearRect(0, 0, w, h);
            }
        }

        function handleThemeChange(productId) {
            const themeVal = document.getElementById(`theme-${productId}`).value;
            
            const teamBox = document.getElementById(`sub-team-container-${productId}`);
            const marvelBox = document.getElementById(`sub-marvel-container-${productId}`);
            const carBox = document.getElementById(`sub-car-container-${productId}`);
            const bikeBox = document.getElementById(`sub-bike-container-${productId}`);

            if (teamBox) teamBox.style.display = themeVal.includes("Football") ? "block" : "none";
            if (marvelBox) marvelBox.style.display = themeVal.includes("Limited Edition") ? "block" : "none";
            if (carBox) carBox.style.display = themeVal.includes("Cars") ? "block" : "none";
            if (bikeBox) bikeBox.style.display = themeVal.includes("Bikes") ? "block" : "none";

            const isCanvas = themeVal.includes("Canvas");
            const customBox = document.getElementById(`custom-container-${productId}`);
            if (customBox) {
                customBox.style.display = isCanvas ? "block" : "none";
                if (isCanvas) initCanvas(productId, 220, 110);
            }
        }

        function getSelectedProductDetails(productId) {
            const product = products.find(p => p.id === productId);
            let details = `${product.name}`;

            const themeSelect = document.getElementById(`theme-${productId}`);
            if (themeSelect) {
                const themeVal = themeSelect.value;
                details += ` (${themeVal}`;

                if (themeVal.includes("Football")) {
                    details += ` - ${document.getElementById(`team-${productId}`).value}`;
                } else if (themeVal.includes("Limited Edition")) {
                    details += ` - ${document.getElementById(`marvel-${productId}`).value}`;
                } else if (themeVal.includes("Cars")) {
                    details += ` - ${document.getElementById(`car-${productId}`).value}`;
                } else if (themeVal.includes("Bikes")) {
                    details += ` - ${document.getElementById(`bike-${productId}`).value}`;
                }
                details += `)`;
            }
            
            if (customerCustomUploads[productId]) {
                details += ` [Customer Picture: ${customerCustomUploads[productId].original_name} (${customerCustomUploads[productId].ref})]`;
            }
            if (canvasStates[productId] && canvasStates[productId].locked) {
                details += ` [Customer Custom Drawing Attached]`;
            }

            return { product, details };
        }

        /* AUTH MODAL HANDLERS (SERVER-SIDE SESSION) */
        function toggleAuthMode() {
            isSignUpMode = !isSignUpMode;
            document.getElementById('authTitle').innerText = isSignUpMode ? "Create Account" : "Sign In";
            document.getElementById('authSubmitBtn').innerText = isSignUpMode ? "Register" : "Sign In";
            document.getElementById('nameGroup').style.display = isSignUpMode ? "block" : "none";
            document.getElementById('authToggle').innerText = isSignUpMode ? "Already have an account? Sign In" : "New to Craft Smith? Create an account";
        }

        async function handleAuth() {
            const email = document.getElementById('authEmail').value;
            const password = document.getElementById('authPassword').value;
            const name = document.getElementById('authName').value;
            if (!email || !password) return alert('Please enter your email and password!');

            try {
                const res = await fetch('/api/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email, password, name, is_signup: isSignUpMode })
                });
                const data = await res.json();
                if (!res.ok) return alert(data.error || 'Authentication failed.');

                window.location.reload();
            } catch (err) {
                alert('Server error during login.');
            }
        }

        async function logoutUser() {
            await fetch('/api/logout', { method: 'POST' });
            window.location.reload();
        }

        /* CART & CHECKOUT */
        function addToCart(productId) {
            const { product, details } = getSelectedProductDetails(productId);
            cartItems.push({ ...product, details });
            document.getElementById('cart-count').innerText = cartItems.length;
            alert(`Added to Cart!\\n${details}`);
        }

        function buyNow(productId) {
            const { product, details } = getSelectedProductDetails(productId);
            currentCheckoutProduct = { ...product, details };
            
            document.getElementById('buyProductDetails').innerText = details + ` — ₹${product.price}`;
            document.getElementById('summaryPrice').innerText = `₹${product.price}`;
            updateShipping();
            openModal('buyModal');
        }

        function updateShipping() {
            const shipping = parseInt(document.getElementById('custLocation').value) || 30;
            const price = currentCheckoutProduct ? currentCheckoutProduct.price : 0;
            document.getElementById('summaryShipping').innerText = `₹${shipping}`;
            document.getElementById('summaryTotal').innerText = `₹${price + shipping}`;
        }

        function openCartModal() {
            const cartList = document.getElementById('cartList');
            if (cartItems.length === 0) {
                cartList.innerHTML = '<p style="color:#888;">Your cart is currently empty.</p>';
                document.getElementById('cartSubtotal').innerText = '₹0';
            } else {
                let subtotal = 0;
                cartList.innerHTML = cartItems.map((item, idx) => {
                    subtotal += item.price;
                    return `<div style="border-bottom:1px solid #eee; padding:6px 0;"><strong>${idx+1}. ${item.details}</strong><br><span style="color:#28a745; font-weight:bold;">₹${item.price}</span></div>`;
                }).join('');
                document.getElementById('cartSubtotal').innerText = `₹${subtotal}`;
            }
            openModal('cartModal');
        }

        function checkoutCart() {
            if (cartItems.length === 0) return alert('Your cart is empty!');
            const subtotal = cartItems.reduce((acc, i) => acc + i.price, 0);
            currentCheckoutProduct = { price: subtotal, details: `${cartItems.length} items from Cart` };
            closeModal('cartModal');
            document.getElementById('buyProductDetails').innerText = `${cartItems.length} Items Subtotal — ₹${subtotal}`;
            document.getElementById('summaryPrice').innerText = `₹${subtotal}`;
            updateShipping();
            openModal('buyModal');
        }

        function confirmOrder() {
            const name = document.getElementById('custName').value;
            const address = document.getElementById('custAddress').value;
            if (!name || !address) return alert('Please enter your Name and Address to complete order!');
            
            alert(`Order Placed Successfully!\\n\\nThank you ${name}. Your paper crafts will be delivered to:\\n${address}`);
            cartItems = [];
            document.getElementById('cart-count').innerText = 0;
            closeModal('buyModal');
        }

        function openModal(id) {
            document.getElementById(id).style.display = 'flex';
        }

        function closeModal(id) {
            document.getElementById(id).style.display = 'none';
        }
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    is_admin = bool(session.get('is_admin', False))
    user_name = session.get('user_name')
    admin_images_urls = {
        pid: f"/static/uploads/admin/{fname}"
        for pid, fname in admin_product_images.items()
    }
    return render_template_string(
        HTML_CONTENT,
        is_admin=is_admin,
        user_name=user_name,
        admin_images=admin_images_urls
    )

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
