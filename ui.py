# ui.py - Giao dien HTML/JS Dashboard SmartTraffic
# ===================================================
from fastapi.responses import HTMLResponse


_HTML = '''
    <!DOCTYPE html>
    <html lang="vi">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>SmartTraffic — Hệ thống Giao thông Thông minh</title>
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet">
        <link href="https://cdn.jsdelivr.net/npm/remixicon@3.5.0/fonts/remixicon.css" rel="stylesheet">
        <!-- Leaflet CSS cho Bản đồ số -->
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="" />
        <style>
            /* ===== DESIGN TOKENS ===== */
            :root {
                --bg:          #f8f9fc;
                --bg2:         #f0f2f8;
                --surface:     #ffffff;
                --surface2:    #f4f5f9;
                --border:      rgba(0,0,0,0.07);
                --border2:     rgba(0,0,0,0.12);
                --text:        #0f0f1a;
                --text2:       #4a4a6a;
                --text3:       #9292a8;
                --primary:     #5b5ef4;
                --primary-glow:rgba(91,94,244,0.2);
                --accent:      #0891b2;
                --accent-glow: rgba(8,145,178,0.2);
                --success:     #059669;
                --danger:      #dc2626;
                --danger-glow: rgba(220,38,38,0.2);
                --warning:     #d97706;
                --sidebar-w:   240px;
                --header-h:    60px;
                --header-bg:   rgba(255,255,255,0.85);
                --radius:      14px;
                --radius-sm:   8px;
                --shadow:      0 2px 12px rgba(0,0,0,0.08);
                --shadow-lg:   0 8px 32px rgba(0,0,0,0.12);
                --glow-primary: 0 0 20px rgba(91,94,244,0.15);
            }
            body.dark-mode {
                --bg:          #0b0b12;
                --bg2:         #13131f;
                --surface:     #181824;
                --surface2:    #222230;
                --border:      rgba(255,255,255,0.08);
                --border2:     rgba(255,255,255,0.15);
                --text:        #f1f5f9;
                --text2:       #cbd5e1;
                --text3:       #94a3b8;
                --header-bg:   rgba(24,24,36,0.85);
                --shadow:      0 4px 20px rgba(0,0,0,0.4);
                --shadow-lg:   0 12px 40px rgba(0,0,0,0.6);
            }

            /* ===== RESET ===== */
            * { margin:0; padding:0; box-sizing:border-box; }
            html { scroll-behavior: smooth; }
            body {
                font-family: 'Inter', system-ui, sans-serif;
                background: var(--bg);
                color: var(--text);
                overflow: hidden;
                -webkit-font-smoothing: antialiased;
            }
            ::-webkit-scrollbar { width: 4px; height: 4px; }
            ::-webkit-scrollbar-track { background: transparent; }
            ::-webkit-scrollbar-thumb { background: rgba(0,0,0,0.15); border-radius: 10px; }
            ::-webkit-scrollbar-thumb:hover { background: rgba(0,0,0,0.25); }

            /* ===== ANIMATIONS ===== */
            @keyframes fadeUp   { from { opacity:0; transform:translateY(16px); } to { opacity:1; transform:translateY(0); } }
            @keyframes fadeIn   { from { opacity:0; } to { opacity:1; } }
            @keyframes pulse    { 0%,100% { opacity:1; } 50% { opacity:.4; } }
            @keyframes spin     { to { transform: rotate(360deg); } }
            @keyframes shimmer  { 0% { background-position: -200% 0; } 100% { background-position: 200% 0; } }
            @keyframes glow-pulse { 0%,100% { box-shadow: 0 0 10px var(--primary-glow); } 50% { box-shadow: 0 0 25px var(--primary-glow), 0 0 50px var(--primary-glow); } }

            /* ===== APP LAYOUT ===== */
            .app-container {
                display: flex; height: 100vh; width: 100vw; overflow: hidden;
                background: radial-gradient(ellipse at 10% 50%, rgba(91,94,244,0.04) 0%, transparent 60%),
                            radial-gradient(ellipse at 90% 20%, rgba(8,145,178,0.03) 0%, transparent 60%),
                            var(--bg);
            }

            /* ===== SIDEBAR ===== */
            .sidebar {
                width: 76px;
                background: var(--surface);
                border-right: 1px solid var(--border);
                display: flex;
                flex-direction: column;
                flex-shrink: 0;
                position: relative;
                z-index: 10;
                transition: width 0.3s cubic-bezier(0.4, 0, 0.2, 1);
                overflow-x: hidden;
            }
            .sidebar:hover {
                width: var(--sidebar-w);
            }
            /* Hide text when collapsed */
            .sidebar .sidebar-logo-text, 
            .sidebar .sidebar-logo-sub, 
            .sidebar .nav-item span, 
            .sidebar .nav-section-label {
                opacity: 0;
                visibility: hidden;
                white-space: nowrap;
                transition: opacity 0.2s ease, visibility 0.2s;
            }
            .sidebar:hover .sidebar-logo-text, 
            .sidebar:hover .sidebar-logo-sub, 
            .sidebar:hover .nav-item span, 
            .sidebar:hover .nav-section-label {
                opacity: 1;
                visibility: visible;
                transition-delay: 0.1s;
            }
            .sidebar::after {
                content: '';
                position: absolute;
                top: 0; right: -1px;
                width: 1px; height: 100%;
                background: linear-gradient(to bottom, transparent, var(--primary-glow), transparent);
                pointer-events: none;
            }
            .sidebar-logo {
                padding: 20px 20px 16px;
                display: flex;
                align-items: center;
                gap: 12px;
                border-bottom: 1px solid var(--border);
                min-width: var(--sidebar-w);
            }
            .sidebar-logo-icon {
                width: 36px; height: 36px;
                background: linear-gradient(135deg, var(--primary), var(--accent));
                border-radius: 10px;
                display: flex; align-items: center; justify-content: center;
                font-size: 1.1rem;
                box-shadow: 0 4px 15px var(--primary-glow);
                flex-shrink: 0;
            }
            .sidebar-logo-text {
                font-size: 0.95rem;
                font-weight: 800;
                letter-spacing: -0.02em;
                color: var(--text);
            }
            .sidebar-logo-sub {
                font-size: 0.65rem;
                color: var(--text3);
                font-weight: 500;
                margin-top: 1px;
                letter-spacing: 0.05em;
                text-transform: uppercase;
            }

            .nav-section-label {
                padding: 14px 16px 6px;
                font-size: 0.6rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.12em;
                color: var(--text3);
            }
            .nav-menu { flex: 1; padding: 8px 10px; overflow-y: auto; }
            .nav-item {
                display: flex;
                align-items: center;
                gap: 12px;
                padding: 10px 18px;
                margin-bottom: 2px;
                border-radius: 10px;
                cursor: pointer;
                color: var(--text2);
                font-size: 0.83rem;
                font-weight: 500;
                transition: all 0.2s ease;
                position: relative;
                overflow: hidden;
                user-select: none;
                min-width: 220px;
            }
            .nav-item i { font-size: 1.2rem; flex-shrink: 0; width: 24px; text-align: center; }
            .nav-item:hover {
                background: rgba(255,255,255,0.05);
                color: var(--text);
            }
            .nav-item.active {
                background: linear-gradient(135deg, rgba(99,102,241,0.2), rgba(6,182,212,0.1));
                color: #a5b4fc;
                border: 1px solid rgba(99,102,241,0.2);
            }
            .nav-item.active i { color: var(--primary); }
            .nav-item.active::before {
                content: '';
                position: absolute;
                left: 0; top: 25%; height: 50%;
                width: 3px;
                background: linear-gradient(to bottom, var(--primary), var(--accent));
                border-radius: 0 3px 3px 0;
            }

            .sidebar-footer {
                padding: 10px;
                border-top: 1px solid var(--border);
            }

            /* ===== MAIN CONTENT ===== */
            .main-content {
                flex: 1;
                display: flex;
                flex-direction: column;
                overflow: hidden;
                min-width: 0;
            }

            /* ===== HEADER ===== */
            header {
                height: var(--header-h);
                background: var(--header-bg);
                backdrop-filter: blur(20px);
                -webkit-backdrop-filter: blur(20px);
                border-bottom: 1px solid var(--border);
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 0 24px;
                flex-shrink: 0;
                position: relative;
                z-index: 5;
            }
            .header-title {
                font-size: 0.95rem;
                font-weight: 700;
                color: var(--text);
                display: flex;
                align-items: center;
                gap: 8px;
            }
            .header-breadcrumb {
                font-size: 0.75rem;
                color: var(--text3);
                margin-top: 2px;
                font-weight: 400;
            }
            .header-right {
                display: flex;
                align-items: center;
                gap: 16px;
            }
            .header-user {
                display: flex;
                align-items: center;
                gap: 10px;
            }
            .user-avatar {
                width: 34px; height: 34px;
                border-radius: 50%;
                background: linear-gradient(135deg, var(--primary), var(--accent));
                display: flex; align-items: center; justify-content: center;
                font-size: 0.85rem;
                font-weight: 700;
                color: white;
                box-shadow: 0 0 10px var(--primary-glow);
                flex-shrink: 0;
            }
            .user-info-text { text-align: right; }
            .user-name { font-size: 0.8rem; font-weight: 700; color: var(--text); }
            .user-role {
                font-size: 0.62rem;
                font-weight: 700;
                color: var(--primary);
                background: rgba(99,102,241,0.12);
                padding: 2px 6px;
                border-radius: 4px;
                text-transform: uppercase;
                letter-spacing: 0.05em;
            }

            /* Noti bell */
            .noti-btn {
                position: relative;
                cursor: pointer;
                width: 34px; height: 34px;
                border-radius: 50%;
                background: var(--surface2);
                border: 1px solid var(--border2);
                display: flex; align-items: center; justify-content: center;
                transition: 0.2s;
                color: var(--text2);
            }
            .noti-btn:hover { background: var(--surface); color: var(--text); }
            .noti-btn i { font-size: 1.1rem; }

            /* ===== TAB CONTENT ===== */
            .tab-content { display: none; padding: 20px 24px; overflow-y: auto; height: calc(100vh - var(--header-h)); animation: fadeUp 0.25s ease; }
            .tab-content.active { display: block; }

            /* ===== CARD ===== */
            .card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 20px;
                margin-bottom: 16px;
                transition: border-color 0.2s;
            }
            .card:hover { border-color: var(--border2); }
            .card-title {
                font-size: 0.88rem;
                font-weight: 700;
                color: var(--text);
                margin-bottom: 16px;
                display: flex;
                align-items: center;
                gap: 8px;
            }
            .card-title i { color: var(--primary); }

            /* ===== UTILS ===== */
            .hidden { display: none !important; }

            .btn {
                display: inline-flex;
                align-items: center;
                gap: 6px;
                background: linear-gradient(135deg, var(--primary), #818cf8);
                color: white;
                border: none;
                padding: 9px 18px;
                border-radius: var(--radius-sm);
                cursor: pointer;
                font-weight: 600;
                font-size: 0.82rem;
                font-family: 'Inter', sans-serif;
                transition: all 0.2s ease;
                text-decoration: none;
                white-space: nowrap;
            }
            .btn:hover {
                transform: translateY(-1px);
                box-shadow: 0 4px 20px var(--primary-glow);
                filter: brightness(1.1);
            }
            .btn:active { transform: translateY(0); }
            .btn-danger { background: linear-gradient(135deg, var(--danger), #f87171); }
            .btn-danger:hover { box-shadow: 0 4px 20px var(--danger-glow); }
            .btn-success { background: linear-gradient(135deg, var(--success), #34d399); }
            .btn-ghost {
                background: var(--surface2);
                color: var(--text2);
                border: 1px solid var(--border2);
                box-shadow: none;
            }
            .btn-ghost:hover { background: rgba(0,0,0,0.06); color: var(--text); box-shadow: none; }
            .btn-sm { padding: 6px 12px; font-size: 0.75rem; }

            .input-field {
                width: 100%;
                padding: 10px 14px;
                margin-bottom: 12px;
                background: var(--surface2);
                border: 1px solid var(--border2);
                border-radius: var(--radius-sm);
                color: var(--text);
                font-size: 0.85rem;
                font-family: 'Inter', sans-serif;
                transition: all 0.2s;
                outline: none;
            }
            .input-field:focus {
                border-color: var(--primary);
                box-shadow: 0 0 0 3px var(--primary-glow);
                background: rgba(91,94,244,0.05);
            }
            .input-field::placeholder { color: var(--text3); }

            .error-msg { color: var(--danger); font-size: 0.8rem; margin-top: 8px; min-height: 20px; }

            /* ===== BADGE / STATUS ===== */
            .badge {
                display: inline-flex; align-items: center; gap: 5px;
                padding: 3px 9px;
                border-radius: 20px;
                font-size: 0.7rem;
                font-weight: 700;
            }
            .badge-green  { background: rgba(5,150,105,0.1);  color: #059669; border: 1px solid rgba(5,150,105,0.2); }
            .badge-red    { background: rgba(220,38,38,0.1);   color: #dc2626; border: 1px solid rgba(220,38,38,0.2); }
            .badge-blue   { background: rgba(8,145,178,0.1);   color: #0891b2; border: 1px solid rgba(8,145,178,0.2); }
            .badge-yellow { background: rgba(217,119,6,0.1);   color: #d97706; border: 1px solid rgba(217,119,6,0.2); }
            .badge-purple { background: rgba(91,94,244,0.1);   color: #5b5ef4; border: 1px solid rgba(91,94,244,0.2); }
            .badge-gray   { background: rgba(0,0,0,0.05); color: var(--text2); border: 1px solid var(--border2); }

            /* ===== LIVE BADGE ===== */
            .live-badge {
                position: absolute;
                top: 10px; left: 10px;
                background: var(--danger);
                color: white;
                padding: 3px 8px;
                border-radius: 20px;
                font-size: 0.65rem;
                font-weight: 800;
                letter-spacing: 0.08em;
                animation: pulse 2s infinite;
                display: flex; align-items: center; gap: 4px;
                box-shadow: 0 0 10px var(--danger-glow);
            }
            .live-badge::before {
                content: '';
                width: 5px; height: 5px;
                border-radius: 50%;
                background: white;
            }

            /* ===== HOME DASHBOARD ===== */
            .home-grid {
                display: grid;
                grid-template-columns: 1fr 340px;
                gap: 16px;
                align-items: start;
            }
            .map-panel {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                overflow: hidden;
                box-shadow: var(--shadow);
                margin-bottom: 16px;
                transition: all 0.3s ease;
            }
            .map-panel.is-fullscreen {
                position: fixed !important;
                top: 50%; left: 50%;
                transform: translate(-50%, -50%);
                width: 94vw; max-width: 1300px; height: 88vh;
                z-index: 9999;
                border-radius: 18px;
                margin: 0;
                display: flex;
                flex-direction: column;
                box-shadow: 0 30px 80px rgba(0,0,0,0.7), 0 0 0 100vmax rgba(15, 23, 42, 0.55);
                transition: none !important;
                animation: mapFullscreenIn 0.28s cubic-bezier(.34,1.46,.64,1);
            }
            @keyframes mapFullscreenIn {
                from { transform: translate(-50%, -50%) scale(0.88) translateY(20px); opacity:0; }
                to { transform: translate(-50%, -50%) scale(1) translateY(0); opacity:1; }
            }
            body.map-fs-active .sidebar,
            body.map-fs-active header {
                z-index: 0 !important;
            }
            body.map-fs-active .weather-col {
                z-index: 99999 !important;
            }
            body.map-fs-active .tab-content {
                animation: none !important;
                transform: none !important;
            }
            .map-panel.is-fullscreen #trafficMapWrapper {
                flex: 1;
                display: flex;
                flex-direction: column;
            }
            .map-panel.is-fullscreen #trafficMap {
                flex: 1;
                height: 100% !important;
            }
            .map-panel-header {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 10px 14px;
                border-bottom: 1px solid var(--border);
            }
            .map-panel-title {
                font-size: 0.82rem;
                font-weight: 700;
                color: var(--text);
                display: flex;
                align-items: center;
                gap: 7px;
            }
            .map-panel-title i { color: var(--accent); }
            .map-toggle-btn {
                background: var(--surface2);
                border: 1px solid var(--border2);
                border-radius: 6px;
                color: var(--text3);
                cursor: pointer;
                padding: 3px 8px;
                font-size: 0.7rem;
                transition: all 0.2s;
                display: flex;
                align-items: center;
                gap: 4px;
            }
            .map-toggle-btn:hover { background: var(--surface3); color: var(--text); }
            #trafficMap {
                width: 100%;
                height: 380px;
                transition: height 0.35s cubic-bezier(0.4,0,0.2,1);
                z-index: 1;
            }
            #trafficMap.collapsed { height: 0; }
            .map-legend {
                display: flex;
                align-items: center;
                gap: 14px;
                padding: 8px 14px;
                border-top: 1px solid var(--border);
                flex-wrap: wrap;
            }
            .legend-item {
                display: flex;
                align-items: center;
                gap: 5px;
                font-size: 0.72rem;
                color: var(--text2);
                font-weight: 500;
            }
            .legend-dot {
                width: 10px; height: 10px;
                border-radius: 50%;
                border: 2px solid rgba(255,255,255,0.3);
                flex-shrink: 0;
            }
            /* ===== MAP SEARCH (GOOGLE MAPS STYLE) ===== */
            .map-search-container {
                position: absolute;
                top: 12px;
                left: 12px;
                right: 12px;
                z-index: 1000;
                pointer-events: none;
            }
            .map-search-box {
                background: var(--surface);
                border-radius: 8px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.2);
                display: flex;
                align-items: center;
                padding: 0 12px;
                pointer-events: auto;
                border: 1px solid var(--border);
                transition: box-shadow 0.2s;
            }
            .map-search-box:focus-within {
                box-shadow: 0 4px 14px rgba(0,0,0,0.3);
                border-color: var(--primary);
            }
            .map-search-icon { color: var(--text3); font-size: 1.1rem; flex-shrink: 0; }
            #mapSearchInput {
                flex: 1;
                border: none;
                background: transparent;
                padding: 12px 10px;
                font-size: 0.85rem;
                color: var(--text);
                outline: none;
                min-width: 0;
            }
            .map-search-clear {
                background: none;
                border: none;
                color: var(--text3);
                cursor: pointer;
                font-size: 1.1rem;
                padding: 4px;
                display: flex; align-items: center; justify-content: center;
            }
            .map-search-clear:hover { color: var(--text); }
            
            .map-search-suggestions {
                background: var(--surface);
                border-radius: 8px;
                box-shadow: 0 4px 16px rgba(0,0,0,0.25);
                margin-top: 6px;
                pointer-events: auto;
                border: 1px solid var(--border);
                max-height: 250px;
                overflow-y: auto;
            }
            .map-search-suggestions.hidden { display: none; }
            .map-suggestion-item {
                padding: 10px 14px;
                border-bottom: 1px solid var(--border2);
                cursor: pointer;
                display: flex;
                align-items: center;
                gap: 12px;
                transition: background 0.15s;
            }
            .map-suggestion-item:last-child { border-bottom: none; }
            .map-suggestion-item:hover { background: var(--surface2); }
            .map-suggestion-icon {
                width: 28px; height: 28px;
                background: var(--surface3);
                border-radius: 50%;
                display: flex; align-items: center; justify-content: center;
                color: var(--text2); flex-shrink: 0;
            }
            .map-suggestion-text { font-size: 0.85rem; color: var(--text); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .map-suggestion-sub { font-size: 0.72rem; color: var(--text3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top:3px; }
            /* Camera marker ripple animation */
            @keyframes cam-pulse {
                0%   { box-shadow: 0 0 0 0 rgba(239,68,68,0.6); }
                70%  { box-shadow: 0 0 0 10px rgba(239,68,68,0); }
                100% { box-shadow: 0 0 0 0 rgba(239,68,68,0); }
            }
            .cam-map-icon {
                width: 28px; height: 28px;
                border-radius: 50%;
                display: flex; align-items: center; justify-content: center;
                font-size: 0.85rem;
                border: 2px solid rgba(255,255,255,0.8);
                box-shadow: 0 2px 8px rgba(0,0,0,0.35);
                cursor: pointer;
                transition: transform 0.2s;
            }
            .cam-map-icon:hover { transform: scale(1.2); }
            .cam-map-icon.alert-pulse { animation: cam-pulse 1.5s infinite; }
            /* ===== AUDIO TOGGLE BUTTON ===== */
            #alertSoundToggle {
                display: flex;
                align-items: center;
                gap: 6px;
                padding: 6px 12px;
                background: var(--surface2);
                border: 1px solid var(--border2);
                border-radius: 8px;
                color: var(--text2);
                cursor: pointer;
                font-size: 0.78rem;
                font-weight: 600;
                transition: all 0.2s;
                font-family: 'Inter', sans-serif;
            }
            #alertSoundToggle:hover { background: var(--surface3); color: var(--text); }
            #alertSoundToggle.sound-on { border-color: rgba(16,185,129,0.5); color: #10b981; }
            #alertSoundToggle.sound-off { border-color: var(--border2); color: var(--text3); }
            /* ===== TOAST VARIANTS ===== */
            .toast-popup {
                position: fixed;
                top: 80px;
                right: 20px;
                z-index: 9999;
                display: flex;
                align-items: flex-start;
                gap: 12px;
                padding: 14px 18px;
                border-radius: 12px;
                border-left: 4px solid;
                box-shadow: 0 8px 32px rgba(0,0,0,0.35);
                max-width: 360px;
                min-width: 280px;
                animation: toastSlideIn 0.35s cubic-bezier(0.4,0,0.2,1);
                backdrop-filter: blur(12px);
                -webkit-backdrop-filter: blur(12px);
                cursor: pointer;
                font-family: 'Inter', sans-serif;
            }
            @keyframes toastSlideIn {
                from { transform: translateX(120%); opacity: 0; }
                to   { transform: translateX(0); opacity: 1; }
            }
            @keyframes toastSlideOut {
                from { transform: translateX(0); opacity: 1; }
                to   { transform: translateX(120%); opacity: 0; }
            }
            .toast-popup.red-light {
                background: rgba(15,23,42,0.92);
                border-left-color: #ef4444;
            }
            .toast-popup.wrong-way {
                background: rgba(15,23,42,0.92);
                border-left-color: #f97316;
            }
            .toast-popup.congestion {
                background: rgba(15,23,42,0.92);
                border-left-color: #f59e0b;
            }
            .toast-popup.info {
                background: rgba(15,23,42,0.92);
                border-left-color: #6366f1;
            }
            .toast-icon { font-size: 1.6rem; flex-shrink: 0; }
            .toast-body { flex: 1; min-width: 0; }
            .toast-label { font-size: 0.7rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.07em; margin-bottom: 3px; }
            .toast-message { font-size: 0.82rem; color: #cbd5e1; line-height: 1.45; }
            .toast-time { font-size: 0.7rem; color: #64748b; margin-top: 5px; }
            .toast-close { background: none; border: none; cursor: pointer; color: #64748b; font-size: 1.1rem; padding: 0; flex-shrink: 0; }
            .toast-close:hover { color: #cbd5e1; }
            .cam-section-header {
                display: flex;
                align-items: center;
                justify-content: space-between;
                margin-bottom: 14px;
            }
            .cam-section-title {
                font-size: 0.88rem;
                font-weight: 700;
                color: var(--text);
                display: flex;
                align-items: center;
                gap: 8px;
            }
            .cam-section-title i { color: var(--accent); }

            .camera-grid {
                display: grid;
                grid-template-columns: repeat(2, 1fr);
                gap: 12px;
            }
            .camera-scroll-wrapper {
                padding-right: 6px;
                padding-bottom: 24px;
            }
            .camera-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: 12px;
                overflow: hidden;
                cursor: pointer;
                transition: all 0.25s ease;
                position: relative;
            }
            .camera-card:hover {
                border-color: rgba(99,102,241,0.4);
                transform: translateY(-2px);
                box-shadow: 0 8px 32px rgba(0,0,0,0.4), 0 0 0 1px rgba(99,102,241,0.15);
            }
            .camera-view {
                width: 100%;
                aspect-ratio: 16/9;
                background: #000;
                position: relative;
                overflow: hidden;
            }
            .camera-view video { width:100%; height:100%; object-fit:contain; pointer-events:none; }
            .camera-view::after {
                content: '';
                position: absolute;
                inset: 0;
                background: linear-gradient(to bottom, transparent 60%, rgba(0,0,0,0.6));
                pointer-events: none;
            }
            .cam-overlay {
                position: absolute;
                top: 10px; left: 10px;
                background: rgba(0,0,0,0.65);
                backdrop-filter: blur(8px);
                padding: 3px 8px;
                border-radius: 5px;
                font-size: 0.7rem;
                font-weight: 600;
                color: rgba(255,255,255,0.9);
                z-index: 2;
            }
            .cam-fps {
                position: absolute;
                top: 10px; right: 10px;
                background: var(--success);
                color: white;
                padding: 2px 7px;
                border-radius: 5px;
                font-size: 0.62rem;
                font-weight: 800;
                z-index: 2;
                box-shadow: 0 0 8px rgba(16,185,129,0.4);
            }
            .camera-info {
                padding: 10px 12px;
                display: flex;
                justify-content: space-between;
                align-items: center;
                font-size: 0.78rem;
                background: var(--surface);
            }
            .camera-status { display: flex; align-items: center; gap: 6px; }
            .status-badge { padding: 3px 8px; border-radius: 20px; font-size: 0.68rem; font-weight: 700; }
            .status-badge.normal  { background: rgba(5,150,105,0.1);  color: #059669; }
            .status-badge.crowded { background: rgba(220,38,38,0.1); color: #dc2626; }

            /* ===== WEATHER WIDGET ===== */
            .weather-col {
                position: sticky;
                top: 0;
                align-self: start;
            }
            .weather-card {
                background: linear-gradient(135deg, #4f46e5 0%, #0891b2 100%);
                border: 1px solid rgba(91,94,244,0.15);
                border-radius: var(--radius);
                padding: 18px;
                margin-bottom: 12px;
                position: relative;
                overflow: hidden;
            }
            .weather-card::before {
                content: '';
                position: absolute;
                top: -30px; right: -30px;
                width: 120px; height: 120px;
                background: radial-gradient(circle, rgba(255,255,255,0.15), transparent 70%);
                border-radius: 50%;
                pointer-events: none;
            }
            .weather-header {
                display: flex;
                justify-content: space-between;
                align-items: center;
                margin-bottom: 12px;
            }
            .weather-title {
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.1em;
                color: rgba(255,255,255,0.85);
                display: flex;
                align-items: center;
                gap: 6px;
            }
            .weather-title i { color: #fde047; }
            .weather-refresh {
                width: 28px; height: 28px;
                border-radius: 50%;
                background: rgba(255,255,255,0.15);
                border: 1px solid rgba(255,255,255,0.25);
                cursor: pointer;
                display: flex; align-items: center; justify-content: center;
                font-size: 0.9rem;
                color: rgba(255,255,255,0.8);
                transition: 0.2s;
            }
            .weather-refresh:hover { background: rgba(255,255,255,0.25); color: white; }
            .weather-main {
                display: flex;
                align-items: flex-start;
                gap: 12px;
                margin-bottom: 8px;
            }
            .weather-temp {
                font-size: 2.8rem;
                font-weight: 900;
                line-height: 1;
                color: white;
            }
            .weather-city {
                font-size: 0.85rem;
                font-weight: 700;
                color: rgba(255,255,255,0.95);
                margin-bottom: 3px;
            }
            .weather-time {
                font-size: 0.65rem;
                color: rgba(255,255,255,0.6);
                font-weight: 500;
            }
            .weather-desc {
                font-size: 0.75rem;
                color: rgba(255,255,255,0.75);
                margin-bottom: 14px;
                display: flex;
                align-items: center;
                gap: 6px;
            }
            .weather-stats {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 8px;
            }
            .stat-box {
                background: rgba(255,255,255,0.12);
                border: 1px solid rgba(255,255,255,0.18);
                border-radius: 10px;
                padding: 10px;
                text-align: center;
                transition: 0.2s;
            }
            .stat-box:hover { background: rgba(255,255,255,0.2); }
            .stat-box i { font-size: 1.1rem; display: block; margin-bottom: 5px; color: rgba(255,255,255,0.9); }
            .stat-box .val { font-size: 0.9rem; font-weight: 800; color: white; }
            .stat-box .lbl { font-size: 0.6rem; color: rgba(255,255,255,0.6); font-weight: 600; text-transform: uppercase; margin-top: 2px; }

            .forecast-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 14px;
                margin-bottom: 12px;
            }
            .forecast-title {
                font-size: 0.72rem;
                font-weight: 700;
                color: var(--text2);
                margin-bottom: 12px;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                display: flex;
                align-items: center;
                gap: 6px;
            }
            .forecast-title i { color: var(--primary); }
            .forecast-list { display: flex; justify-content: space-between; gap: 4px; }
            .forecast-item {
                background: var(--surface2);
                border: 1px solid var(--border);
                border-radius: 10px;
                padding: 8px 4px;
                text-align: center;
                flex: 1;
                transition: 0.2s;
            }
            .forecast-item:hover { background: var(--bg2); border-color: var(--border2); }
            .forecast-item .f-day { font-size: 0.62rem; color: var(--text3); margin-bottom: 5px; font-weight: 600; }
            .forecast-item i { font-size: 1.1rem; display: block; margin-bottom: 5px; }
            .forecast-item .f-temp { font-size: 0.7rem; font-weight: 800; color: var(--text); }

            .alert-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-left: 3px solid var(--danger);
                border-radius: var(--radius);
                padding: 14px;
            }
            .alert-title {
                font-size: 0.72rem;
                font-weight: 700;
                color: var(--danger);
                margin-bottom: 12px;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                display: flex;
                align-items: center;
                gap: 6px;
            }
            .alert-item {
                display: flex;
                align-items: center;
                gap: 10px;
                padding: 9px 0;
                border-bottom: 1px solid var(--border);
            }
            .alert-item:last-child { border-bottom: none; padding-bottom: 0; }
            .alert-icon {
                width: 32px; height: 32px;
                border-radius: 8px;
                display: flex; align-items: center; justify-content: center;
                font-size: 1rem;
                flex-shrink: 0;
            }
            .alert-item-text .at { font-size: 0.78rem; font-weight: 600; color: var(--text); }
            .alert-item-text .as { font-size: 0.67rem; color: var(--text3); margin-top: 2px; }

            /* ===== VIOLATION LIST ===== */
            .violation-item {
                display: flex; align-items: center; gap: 12px;
                padding: 10px 0; border-bottom: 1px solid var(--border);
                font-size: 0.85rem; transition: 0.15s;
            }
            .violation-item:hover { background: rgba(0,0,0,0.02); }
            .plate-badge {
                background: #000;
                color: #fde047;
                border: 2px solid #fde047;
                padding: 4px 10px;
                border-radius: 4px;
                font-family: monospace;
                font-weight: 900;
                font-size: 0.82rem;
                letter-spacing: 0.05em;
                text-shadow: 0 0 8px rgba(253,224,71,0.5);
                box-shadow: 0 0 12px rgba(253,224,71,0.15);
            }

            /* ===== LOGIN OVERLAY ===== */
            #loginOverlay {
                --text: #0f0f1a;
                --text2: #4a4a6a;
                --text3: #9292a8;
                --border: rgba(0,0,0,0.1);
                position: fixed; inset: 0;
                background: url('/static/images/login_bg.png') center/cover no-repeat;
                z-index: 9999;
                display: flex;
                align-items: center;
                justify-content: center;
                overflow-y: auto;
                padding: 20px;
            }
            #loginOverlay::before {
                content: ''; position: absolute; inset: 0;
                background: rgba(15, 23, 42, 0.4);
                backdrop-filter: blur(4px);
                -webkit-backdrop-filter: blur(4px);
                pointer-events: none;
                z-index: -1;
            }
            .split-login-wrapper {
                display: flex;
                width: 100%;
                max-width: 900px;
                background: rgba(255, 255, 255, 0.95);
                backdrop-filter: blur(20px);
                border-radius: 16px;
                overflow: hidden;
                box-shadow: 0 25px 80px rgba(0,0,0,0.3);
                transition: transform 0.6s cubic-bezier(0.4, 0, 0.2, 1), opacity 0.6s ease;
                min-height: 520px;
            }
            .split-left {
                flex: 1.2;
                background: #eef1f6; /* Nền xám nhạt tinh tế */
                padding: 40px;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: flex-start;
                color: #0f172a;
                position: relative;
                overflow: hidden;
            }
            .robot-card {
                width: 100%;
                max-width: 480px;
                aspect-ratio: auto;
                margin: 20px auto 0;
                border-radius: 0;
                overflow: visible;
                box-shadow: none;
                border: none;
                animation: floatUp 5s ease-in-out infinite;
                position: relative;
                z-index: 2;
                -webkit-mask-image: radial-gradient(ellipse at center, black 75%, transparent 100%);
                mask-image: radial-gradient(ellipse at center, black 75%, transparent 100%);
            }
            .robot-card img {
                width: 100%;
                height: auto;
                object-fit: contain;
                display: block;
            }
            @keyframes floatUp { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-12px); } }
            .platform-badge {
                background: white;
                border: 1px solid #cbd5e1;
                color: #475569;
                padding: 6px 14px;
                border-radius: 20px;
                font-size: 0.72rem;
                font-weight: 700;
                letter-spacing: 0.08em;
                margin-bottom: 16px;
                display: inline-block;
                box-shadow: 0 4px 10px rgba(0,0,0,0.05);
            }
            .split-left h2 {
                font-size: 1.6rem;
                font-weight: 800;
                text-align: center;
                line-height: 1.4;
                margin: 0;
                color: #1e293b;
                text-shadow: none;
            }
            .split-right {
                flex: 1;
                background: white;
                padding: 40px 32px;
                position: relative;
                display: flex;
                align-items: center;
                justify-content: center;
            }
            .login-card {
                width: 100%;
                max-width: 320px;
                text-align: center;
            }
            .fade-out-overlay {
                opacity: 0 !important;
                visibility: hidden !important;
                pointer-events: none !important;
                transition: all 0.6s cubic-bezier(0.4, 0, 0.2, 1) !important;
            }
            .fade-out-overlay .split-login-wrapper {
                transform: scale(1.05) translateY(-20px);
                opacity: 0;
            }
            .login-logo {
                width: 64px; height: 64px;
                background: linear-gradient(135deg, var(--primary), var(--accent));
                border-radius: 18px;
                display: flex; align-items: center; justify-content: center;
                font-size: 1.8rem;
                color: white;
                margin: 0 auto 24px;
                box-shadow: 0 10px 30px var(--primary-glow);
                border: 2px solid rgba(255,255,255,0.4);
            }
            .login-title {
                font-size: 1.4rem;
                font-weight: 800;
                color: var(--text);
                margin-bottom: 6px;
                letter-spacing: -0.02em;
            }
            .login-sub {
                font-size: 0.8rem;
                color: var(--text3);
                margin-bottom: 32px;
            }
            .login-label {
                display: block;
                text-align: left;
                font-size: 0.75rem;
                font-weight: 600;
                color: var(--text2);
                margin-bottom: 6px;
                margin-top: 4px;
                text-transform: uppercase;
                letter-spacing: 0.06em;
            }
            .login-input-wrap { position: relative; margin-bottom: 16px; }
            .login-input-wrap i:not(.toggle-eye) {
                position: absolute;
                left: 14px; top: 50%;
                transform: translateY(-50%);
                color: var(--text3);
                font-size: 1.1rem;
            }
            .login-input-wrap input {
                width: 100%;
                padding: 13px 16px;
                background: #f4f6f8;
                border: 1px solid #e2e8f0;
                border-radius: 6px;
                color: var(--text);
                font-size: 0.95rem;
                font-weight: 500;
                font-family: 'Inter', sans-serif;
                transition: all 0.2s;
                outline: none;
            }
            .login-input-wrap.with-icon input {
                padding-left: 42px;
            }
            .login-input-wrap input:focus {
                border-color: #0263f7;
                background: white;
                box-shadow: 0 0 0 3px rgba(2,99,247,0.15);
            }
            .login-input-wrap input::placeholder { color: var(--text3); }
            .login-remember {
                display: flex; align-items: center; gap: 8px;
                margin-bottom: 20px; text-align: left;
            }
            .login-remember input { width: 15px; height: 15px; accent-color: var(--primary); cursor: pointer; }
            .login-remember label { font-size: 0.78rem; color: var(--text2); cursor: pointer; }
            .login-btn {
                width: 100%;
                padding: 13px;
                background: #0263f7;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 0.88rem;
                font-weight: 700;
                cursor: pointer;
                font-family: 'Inter', sans-serif;
                transition: all 0.2s;
                box-shadow: 0 4px 14px rgba(2,99,247,0.25);
            }
            .login-btn:hover { transform: translateY(-1px); background: #004dc2; box-shadow: 0 6px 20px rgba(2,99,247,0.35); }
            .login-btn:active { transform: translateY(0); }
            .login-switch {
                font-size: 0.78rem;
                color: var(--text3);
                margin-top: 18px;
            }
            .login-switch a { color: var(--primary); font-weight: 700; text-decoration: none; cursor: pointer; }
            .login-switch a:hover { text-decoration: underline; }
            .login-switch a:hover { text-decoration: underline; }
            .login-input-wrap i.toggle-eye {
                position: absolute;
                left: auto;
                right: 14px; top: 50%;
                transform: translateY(-50%);
                cursor: pointer;
                color: var(--text3);
                font-size: 1.1rem;
                padding: 4px;
            }
            .toggle-eye:hover { color: var(--primary); }
            .split-login-wrapper { max-height: 92vh; }
            .split-right { padding: 24px 28px; overflow-y: auto; align-items: flex-start; }
            .split-right .login-card { max-width: 340px; padding: 4px 0; }
            .split-right .login-logo { width: 56px; height: 56px; margin-bottom: 14px; border-radius: 14px; }
            .split-right .login-title { font-size: 1.25rem; margin-bottom: 4px; }
            .split-right .login-sub { margin-bottom: 18px; }
            .split-right .login-label { margin-bottom: 4px; margin-top: 2px; font-size: 0.72rem; }
            .split-right .login-input-wrap { margin-bottom: 10px; }
            .split-right .login-input-wrap input { padding-top: 11px; padding-bottom: 11px; }
            .auth-segment {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 8px;
                margin-bottom: 12px;
            }
            .auth-segment button {
                border: 1px solid #dbe3ef;
                background: #f8fafc;
                color: var(--text2);
                border-radius: 8px;
                height: 36px;
                font-weight: 800;
                cursor: pointer;
            }
            .auth-segment button.active {
                border-color: var(--primary);
                background: rgba(2,99,247,0.08);
                color: var(--primary);
            }

            /* ===== TOAST ===== */
            .toast-container {
                position: fixed; top: 20px; right: 20px;
                z-index: 99999; display: flex; flex-direction: column; gap: 8px;
            }
            .toast {
                background: var(--surface);
                border: 1px solid var(--border2);
                border-left: 3px solid var(--danger);
                border-radius: var(--radius);
                padding: 14px 16px;
                box-shadow: var(--shadow-lg);
                min-width: 300px; max-width: 380px;
                display: flex; align-items: flex-start; gap: 12px;
                animation: slideIn 0.3s ease;
            }
            @keyframes slideIn { from { transform: translateX(110%); opacity:0; } to { transform: translateX(0); opacity:1; } }
            @keyframes slideOut { from { transform: translateX(0); opacity:1; } to { transform: translateX(110%); opacity:0; } }

            /* ===== NOTIFICATION DROPDOWN ===== */
            #notiDropdown {
                position: absolute;
                top: 42px; right: 0;
                width: 300px;
                background: var(--surface);
                border: 1px solid var(--border2);
                border-radius: var(--radius);
                box-shadow: var(--shadow-lg);
                z-index: 1000;
                overflow: hidden;
            }
            .noti-header {
                padding: 12px 16px 8px;
                border-bottom: 1px solid var(--border);
                font-size: 0.78rem;
                font-weight: 700;
                color: var(--text2);
                text-transform: uppercase;
                letter-spacing: 0.08em;
            }
            .noti-tabs {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 6px;
                padding: 8px 10px;
                border-bottom: 1px solid var(--border);
                background: var(--surface);
            }
            .noti-tab {
                border: 1px solid var(--border2);
                background: var(--surface2);
                color: var(--text2);
                border-radius: 8px;
                padding: 7px 8px;
                font-size: 0.72rem;
                font-weight: 800;
                cursor: pointer;
            }
            .noti-tab.active {
                background: rgba(91,94,244,0.12);
                border-color: rgba(91,94,244,0.35);
                color: var(--primary);
            }
            .noti-actions {
                display: flex;
                gap: 8px;
                margin-top: 10px;
            }
            .noti-actions button {
                flex: 1;
                border: 1px solid var(--border2);
                background: var(--surface2);
                color: var(--text2);
                border-radius: 8px;
                padding: 7px 8px;
                font-size: 0.72rem;
                font-weight: 800;
                cursor: pointer;
            }
            .noti-actions button.primary {
                background: var(--primary);
                border-color: var(--primary);
                color: white;
            }
            .noti-item {
                position: relative;
                padding: 10px 34px 10px 10px;
                border-bottom: 1px solid var(--border);
                background: rgba(239,68,68,0.05);
                margin-bottom: 4px;
                border-radius: var(--radius-sm);
            }
            .noti-delete-btn {
                position: absolute;
                top: 8px;
                right: 8px;
                width: 22px;
                height: 22px;
                border: 1px solid rgba(239,68,68,0.2);
                border-radius: 999px;
                background: rgba(239,68,68,0.08);
                color: var(--danger);
                display: inline-flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                font-size: 0.85rem;
            }
            .noti-delete-btn:hover {
                background: rgba(239,68,68,0.16);
            }
            #notiList {
                max-height: 300px;
                overflow-y: auto;
                padding: 6px;
                font-size: 0.82rem;
            }
            
            /* ===== USER PROFILE DROPDOWN ===== */
            .user-profile-btn {
                display: flex;
                align-items: center;
                gap: 10px;
                padding: 6px 10px 6px 14px;
                background: rgba(91,94,244,0.05);
                border: 1px solid rgba(91,94,244,0.15);
                border-radius: 30px;
                cursor: pointer;
                transition: 0.2s;
                position: relative;
            }
            .user-profile-btn:hover {
                background: rgba(91,94,244,0.1);
            }
            #userDropdown {
                position: absolute;
                top: 54px; right: 24px;
                width: 200px;
                background: var(--surface);
                border: 1px solid var(--border2);
                border-radius: var(--radius);
                box-shadow: var(--shadow-lg);
                z-index: 1000;
                overflow: hidden;
                padding: 6px;
                animation: fadeUp 0.2s ease;
            }
            .user-dropdown-item {
                display: flex; align-items: center; gap: 10px;
                padding: 10px 14px;
                border-radius: var(--radius-sm);
                cursor: pointer;
                font-size: 0.82rem;
                font-weight: 600;
                color: var(--text2);
                transition: 0.2s;
            }
            .user-dropdown-item:hover {
                background: var(--surface2);
                color: var(--text);
            }
            .user-dropdown-item i { font-size: 1.1rem; }
            .user-dropdown-item.danger { color: var(--danger); }
            .user-dropdown-item.danger:hover { background: rgba(220,38,38,0.1); }

            /* ===== CHATBOT ===== */
            .chat-container { height: 400px; display: flex; flex-direction: column; }
            .chat-container.fullscreen { height: calc(100vh - 220px); }
            .chat-messages {
                flex: 1; overflow-y: auto; padding: 12px;
                display: flex; flex-direction: column; gap: 10px;
            }
            .msg {
                max-width: 80%;
                padding: 10px 14px;
                border-radius: 14px;
                font-size: 0.85rem;
                line-height: 1.5;
                white-space: pre-wrap;
                word-wrap: break-word;
                animation: fadeUp 0.2s ease;
            }
            .msg.bot {
                align-self: flex-start;
                background: var(--surface2);
                border: 1px solid var(--border2);
                border-bottom-left-radius: 4px;
                color: var(--text);
            }
            .msg.user {
                align-self: flex-end;
                background: var(--surface2);
                border: 1px solid var(--border2);
                color: var(--text);
                border-bottom-right-radius: 4px;
            }
            .chat-input {
                display: flex; gap: 8px; margin-top: 10px; align-items: center;
            }
            .chat-input input {
                flex: 1;
                padding: 10px 14px;
                background: var(--surface2);
                border: 1px solid var(--border2);
                border-radius: var(--radius-sm);
                color: var(--text);
                font-size: 0.85rem;
                font-family: 'Inter', sans-serif;
                outline: none;
                transition: 0.2s;
            }
            .chat-input input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px var(--primary-glow); }
            .chat-input input::placeholder { color: var(--text3); }
            .chat-attach-btn {
                width: 40px; height: 40px; padding: 0; flex-shrink: 0;
                display: inline-flex; align-items: center; justify-content: center;
                background: var(--surface2); color: var(--primary);
                border: 1px solid var(--border2);
                border-radius: var(--radius-sm);
                cursor: pointer;
                transition: 0.2s;
                font-size: 1rem;
            }
            .chat-attach-btn:hover { background: rgba(99,102,241,0.12); border-color: var(--primary); }
            .chat-attach-wrap { position: relative; flex-shrink: 0; }
            .chat-media-menu {
                position: absolute;
                left: 0;
                bottom: calc(100% + 8px);
                width: 180px;
                padding: 6px;
                border: 1px solid var(--border);
                border-radius: var(--radius-sm);
                background: var(--surface);
                box-shadow: var(--shadow);
                z-index: 30;
            }
            .chat-media-menu button {
                width: 100%;
                display: flex;
                align-items: center;
                gap: 9px;
                padding: 10px 11px;
                border: none;
                border-radius: 8px;
                background: transparent;
                color: var(--text2);
                font-size: 0.82rem;
                font-weight: 700;
                cursor: pointer;
                text-align: left;
            }
            .chat-media-menu button:hover { background: rgba(99,102,241,0.10); color: var(--primary); }
            .chat-image-preview {
                display: flex; align-items: center; gap: 10px;
                margin-top: 8px; padding: 8px 10px;
                border: 1px solid rgba(99,102,241,0.3);
                border-radius: var(--radius-sm);
                background: rgba(99,102,241,0.07);
            }
            .chat-image-preview img { width: 50px; height: 50px; object-fit: cover; border-radius: 6px; }
            .preview-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.78rem; font-weight: 600; color: var(--text2); }
            .preview-remove { border: none; background: transparent; color: var(--danger); cursor: pointer; font-size: 1.1rem; }
            .msg.image-msg {
                width: auto;
                max-width: none;
                padding: 5px;
                background: transparent;
                border: none;
                box-shadow: none;
            }
            .msg-image {
                display: block;
                width: 88px;
                height: 88px;
                object-fit: cover;
                border-radius: 8px;
                border: 1px solid var(--border2);
                cursor: pointer;
                background: var(--surface2);
                transition: 0.2s;
            }
            .msg-image:hover { transform: translateY(-1px); border-color: var(--primary); box-shadow: var(--shadow); }
            .chat-image-large {
                display: block;
                max-width: 84vw;
                max-height: 76vh;
                object-fit: contain;
                border-radius: 10px;
                margin: 0 auto;
                background: var(--surface2);
            }
            .knowledge-summary-btn {
                font-size: 0.75rem;
                padding: 10px 8px;
                background: var(--surface2);
                color: var(--text2);
                border: 1px solid var(--border2);
                box-shadow: none;
            }
            .knowledge-summary-btn:hover { border-color: var(--primary); color: var(--primary); background: rgba(99,102,241,0.08); }
            .knowledge-summary-btn.active {
                background: linear-gradient(135deg, var(--primary), var(--primary2));
                color: white;
                border-color: transparent;
            }
            .spin-icon { display: inline-block; }
            .spin-icon.spinning { animation: stSpin 0.9s linear infinite; }
            @keyframes stSpin { to { transform: rotate(360deg); } }

            /* ===== ANALYTICS ===== */
            .analytics-kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }
            .kpi-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 18px;
                transition: all 0.2s;
                position: relative;
                overflow: hidden;
            }
            .kpi-card::before {
                content: '';
                position: absolute;
                top: 0; left: 0; right: 0;
                height: 2px;
                background: linear-gradient(90deg, var(--primary), var(--accent));
            }
            .kpi-card.green::before { background: linear-gradient(90deg, var(--success), #34d399); }
            .kpi-card.orange::before { background: linear-gradient(90deg, var(--warning), #fbbf24); }
            .kpi-card.red::before { background: linear-gradient(90deg, var(--danger), #f87171); }
            .kpi-card:hover { border-color: var(--border2); transform: translateY(-2px); box-shadow: var(--shadow); }
            .kpi-label { font-size: 0.68rem; font-weight: 700; color: var(--text3); text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 8px; display: flex; align-items: center; gap: 5px; }
            .kpi-value { font-size: 1.8rem; font-weight: 900; color: var(--text); line-height: 1; margin-bottom: 4px; }
            .kpi-sub { font-size: 0.72rem; color: var(--text3); }
            .kpi-badge { display: inline-block; padding: 3px 8px; border-radius: 20px; font-size: 0.68rem; font-weight: 700; margin-top: 6px; }
            .badge-green-kpi { background: rgba(16,185,129,0.15); color: #34d399; }
            .badge-orange-kpi { background: rgba(245,158,11,0.15); color: #fbbf24; }
            .badge-red-kpi { background: rgba(239,68,68,0.15); color: #f87171; }
            .badge-gray-kpi { background: rgba(255,255,255,0.07); color: var(--text3); }

            .analytics-chart-grid { display: grid; grid-template-columns: 2fr 1fr; gap: 16px; margin-bottom: 16px; }
            .analytics-bottom-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
            .chart-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 18px;
            }
            .chart-card canvas { max-height: 240px; }
            .chart-title { font-size: 0.82rem; font-weight: 700; color: var(--text); margin-bottom: 14px; display: flex; align-items: center; gap: 7px; justify-content: space-between; }
            .chart-title i { color: var(--primary); }

            .records-table { width: 100%; border-collapse: collapse; font-size: 0.78rem; }
            .records-table th { background: rgba(255,255,255,0.03); padding: 9px 10px; text-align: left; font-weight: 700; color: var(--text3); text-transform: uppercase; font-size: 0.65rem; letter-spacing: 0.08em; border-bottom: 1px solid var(--border2); }
            .records-table td { padding: 9px 10px; border-bottom: 1px solid var(--border); color: var(--text2); }
            .records-table tr:hover td { background: rgba(255,255,255,0.02); color: var(--text); }

            .congestion-banner {
                display: none;
                background: linear-gradient(135deg, rgba(239,68,68,0.15), rgba(239,68,68,0.05));
                border: 1px solid rgba(239,68,68,0.3);
                border-left: 3px solid var(--danger);
                color: #f87171;
                border-radius: var(--radius);
                padding: 12px 16px;
                margin-bottom: 16px;
                font-weight: 700;
                font-size: 0.85rem;
                align-items: center;
                gap: 10px;
                animation: pulse 2s infinite;
            }
            .refresh-btn {
                background: var(--surface2);
                color: var(--text2);
                border: 1px solid var(--border2);
                padding: 6px 12px;
                border-radius: var(--radius-sm);
                cursor: pointer;
                font-size: 0.75rem;
                font-weight: 600;
                font-family: 'Inter', sans-serif;
                display: flex; align-items: center; gap: 5px;
                transition: 0.2s;
            }
            .refresh-btn:hover { background: rgba(255,255,255,0.08); color: var(--text); border-color: var(--border2); }

            /* ===== ADMIN PANEL ===== */
            .admin-stat-card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 18px;
                position: relative;
                overflow: hidden;
                transition: 0.2s;
            }
            .admin-stat-card:hover { border-color: var(--border2); }
            .stat-icon-ring {
                width: 44px; height: 44px;
                border-radius: 12px;
                display: flex; align-items: center; justify-content: center;
                font-size: 1.3rem;
                flex-shrink: 0;
            }
            .progress-bar-wrap {
                width: 100%; height: 6px;
                background: rgba(255,255,255,0.07);
                border-radius: 6px;
                overflow: hidden;
                margin-top: 4px;
            }
            .progress-bar-fill { height: 100%; border-radius: 6px; transition: width 0.8s ease; }
            .ai-config-list {
                display: flex;
                flex-direction: column;
                gap: 10px;
                margin-top: 12px;
            }
            .ai-config-item {
                display: grid;
                grid-template-columns: 34px 1fr auto;
                gap: 10px;
                align-items: center;
                padding: 11px 12px;
                border: 1px solid var(--border);
                border-radius: 8px;
                background: linear-gradient(135deg, rgba(99,102,241,0.08), rgba(16,185,129,0.05));
            }
            .ai-config-icon {
                width: 34px;
                height: 34px;
                border-radius: 8px;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 1.05rem;
            }
            .ai-config-name {
                color: var(--text);
                font-size: 0.82rem;
                font-weight: 900;
                margin-bottom: 2px;
            }
            .ai-config-model {
                color: var(--text3);
                font-size: 0.72rem;
                font-weight: 700;
                line-height: 1.35;
                overflow-wrap: anywhere;
            }
            .ai-config-score {
                min-width: 54px;
                text-align: center;
                padding: 6px 8px;
                border-radius: 999px;
                font-size: 0.78rem;
                font-weight: 900;
                color: var(--primary);
                background: rgba(99,102,241,0.12);
                border: 1px solid rgba(99,102,241,0.20);
            }

            /* ===== CAMERA MODAL ===== */
            .cam-modal-overlay {
                display: none; position: fixed; inset: 0;
                background: rgba(15, 23, 42, 0.4);
                z-index: 5000;
                align-items: center; justify-content: center;
                backdrop-filter: blur(8px);
            }
            .cam-modal-overlay.active { display: flex; }
            .cam-modal-box {
                background: var(--surface);
                border: 1px solid var(--border2);
                border-radius: 18px; overflow: hidden;
                width: 94vw; max-width: 1300px; height: 88vh;
                box-shadow: 0 30px 80px rgba(0,0,0,0.7), 0 0 0 1px rgba(99,102,241,0.1);
                display: flex; flex-direction: column;
                animation: camModalIn 0.28s cubic-bezier(.34,1.46,.64,1);
            }
            @keyframes camModalIn { from { transform: scale(0.88) translateY(20px); opacity:0; } to { transform: scale(1) translateY(0); opacity:1; } }
            .cam-modal-header {
                display: flex; justify-content: space-between; align-items: center;
                padding: 12px 16px;
                background: var(--surface);
                border-bottom: 1px solid var(--border);
                flex-shrink: 0;
            }
            .cam-modal-header .cam-title { font-weight: 700; font-size: 0.9rem; color: var(--text); display:flex; align-items:center; gap:8px; }
            .cam-modal-header .cam-actions { display:flex; gap:6px; }
            .cam-btn {
                border: 1px solid var(--border2);
                border-radius: var(--radius-sm);
                padding: 7px 12px;
                font-size: 0.75rem;
                font-weight: 600;
                cursor: pointer;
                display:flex; align-items:center; gap:5px;
                transition: 0.18s;
                font-family: 'Inter', sans-serif;
                background: var(--surface2);
                color: var(--text2);
            }
            .cam-btn:hover { transform: translateY(-1px); filter: brightness(1.2); color: var(--text); }
            .cam-btn-settings { }
            .cam-btn-snap    { background: rgba(37,99,235,0.2); color: #60a5fa; border-color: rgba(37,99,235,0.3); }
            .cam-btn-fullscr { background: rgba(5,150,105,0.2); color: #34d399; border-color: rgba(5,150,105,0.3); }
            .cam-btn-close   { background: rgba(220,38,38,0.2); color: #f87171; border-color: rgba(220,38,38,0.3); }
            .cam-modal-body {
                display: grid; grid-template-columns: 1fr 300px;
                flex: 1; overflow: hidden; min-height: 0; gap: 0;
            }
            .cam-left-col { display: flex; flex-direction: column; background: #000; overflow: hidden; }
            .cam-modal-video-wrap { position: relative; flex: 1; background: #000; min-height: 0; }
            .cam-modal-video-wrap video { width:100%; height:100%; object-fit:contain; display:block; }
            .cam-hud { position: absolute; inset: 0; pointer-events: none; display: flex; flex-direction: column; justify-content: space-between; padding: 10px 12px; }
            .cam-hud-top { display:flex; justify-content:space-between; align-items:flex-start; }
            .cam-hud-bottom { display:flex; justify-content:flex-end; }
            .cam-hud-clock { background: rgba(0,0,0,0.65); backdrop-filter: blur(6px); color: rgba(255,255,255,0.9); font-size: 0.7rem; font-family: monospace; padding: 3px 8px; border-radius: 5px; font-weight: 700; letter-spacing: 0.05em; border: 1px solid rgba(255,255,255,0.1); }
            .cam-hud-fps { background: rgba(16,185,129,0.25); color: #34d399; font-size: 0.65rem; font-family: monospace; font-weight: 700; padding: 3px 8px; border-radius: 5px; border: 1px solid rgba(16,185,129,0.3); }
            .cam-hud-rec { background: rgba(220,38,38,0.85); color: white; font-size: 0.65rem; font-weight: 800; padding: 3px 9px; border-radius: 5px; display: flex; align-items:center; gap:5px; letter-spacing:0.08em; animation: pulse 1.5s infinite; }

            .cam-stats-bar {
                background: var(--surface);
                border-top: 1px solid var(--border);
                display: flex; align-items: center; gap: 0; flex-shrink: 0;
            }
            .cam-traffic-light-zone { padding: 10px 16px; display:flex; flex-direction:column; align-items:center; gap:6px; border-right: 1px solid var(--border); min-width: 140px; }
            .cam-traffic-lights { display:flex; gap:8px; align-items:center; }
            .tl-dot { width: 22px; height: 22px; border-radius: 50%; transition: 0.3s; box-shadow: 0 0 8px transparent; }
            .tl-dot.red   { background: rgba(239,68,68,0.15); }
            .tl-dot.red.on   { background: #ef4444; box-shadow: 0 0 14px #ef444488; }
            .tl-dot.yellow { background: rgba(245,158,11,0.15); }
            .tl-dot.yellow.on { background: #f59e0b; box-shadow: 0 0 14px #f59e0b88; }
            .tl-dot.green { background: rgba(16,185,129,0.15); }
            .tl-dot.green.on  { background: #10b981; box-shadow: 0 0 14px #10b98188; }
            .tl-dot.arrow { position: relative; background: rgba(16,185,129,0.15); }
            .tl-dot.arrow::after { content: "←"; position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); color: var(--text3); font-size: 14px; font-weight: bold; opacity: 0.5; }
            .tl-dot.right-arrow::after { content: "→"; }
            .tl-dot.arrow.on { background: #10b981; box-shadow: 0 0 14px #10b98188; }
            .tl-dot.arrow.on::after { color: #fff; text-shadow: 0 0 5px #fff; opacity: 1; }
            .cam-tl-label { font-size: 0.65rem; color: var(--text3); font-weight: 600; text-align:center; }
            .cam-vehicle-counts { flex: 1; padding: 8px 14px; display:flex; gap:0; align-items:center; }
            .cam-veh-label { font-size: 0.62rem; font-weight: 700; color: var(--text3); text-transform: uppercase; letter-spacing: 0.06em; padding-right: 14px; white-space:nowrap; }
            .cam-veh-grid { display:flex; gap:8px; flex-wrap:wrap; }
            .cam-veh-item { background: var(--surface2); border-radius: 8px; padding: 6px 10px; display:flex; flex-direction:column; align-items:center; gap:2px; min-width: 50px; border: 1px solid var(--border); }
            .cam-veh-icon { font-size: 1rem; }
            .cam-veh-count { font-size: 0.95rem; font-weight: 900; color: var(--text); line-height:1; }
            .cam-veh-name { font-size: 0.55rem; color: var(--text3); font-weight: 600; }
            .cam-settings-panel { position: absolute; top: 50px; right: 316px; width: 0; overflow: hidden; background: var(--surface); border: none; border-radius: 12px; transition: width 0.3s ease; z-index: 10; box-shadow: var(--shadow-lg); }
            .cam-settings-panel.open { width: 240px; border: 1px solid var(--border2); }
            .cam-settings-inner { padding: 16px; min-width: 240px; }
            .cam-settings-inner h4 { color: var(--text3); font-size: 0.65rem; text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 12px; }
            .cam-setting-item { display:flex; justify-content:space-between; align-items:center; padding: 9px 0; border-bottom: 1px solid var(--border); color: var(--text2); font-size: 0.82rem; }
            .toggle-sw { position:relative; width:38px; height:21px; }
            .toggle-sw input { opacity:0; width:0; height:0; }
            .toggle-sw .slider { position:absolute; cursor:pointer; inset:0; background: var(--surface2); border-radius:22px; transition:.3s; border: 1px solid var(--border2); }
            .toggle-sw .slider::before { content:''; position:absolute; width:15px; height:15px; left:3px; bottom:3px; background: var(--text2); border-radius:50%; transition:.3s; }
            .toggle-sw input:checked + .slider { background: rgba(16,185,129,0.3); border-color: var(--success); }
            .toggle-sw input:checked + .slider::before { transform: translateX(17px); background: var(--success); }
            .cam-draw-btn { width:100%; margin-top:8px; padding:8px; background: rgba(59,130,246,0.15); color: #60a5fa; border: 1px solid rgba(59,130,246,0.3); border-radius: var(--radius-sm); font-weight:600; font-size:0.8rem; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:5px; transition:0.2s; font-family: 'Inter', sans-serif; }
            .cam-draw-btn:hover { background: rgba(59,130,246,0.25); }
            .cam-draw-btn.active { background: rgba(245,158,11,0.2); color: #fbbf24; border-color: rgba(245,158,11,0.3); }
            .cam-draw-info { font-size:0.67rem; color: var(--text3); margin-top:6px; text-align:center; }
            .cam-violation-col { background: var(--surface); border-left: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
            .cam-violation-header { padding: 10px 14px; background: var(--surface); border-bottom: 1px solid var(--border); display:flex; align-items:center; justify-content:space-between; flex-shrink:0; }
            .cam-violation-title { font-size: 0.68rem; font-weight: 800; color: var(--text3); text-transform: uppercase; letter-spacing: 0.1em; display:flex; align-items:center; gap:6px; }
            .cam-violation-count { background: var(--danger); color: white; font-size: 0.62rem; font-weight: 800; padding: 2px 7px; border-radius: 10px; box-shadow: 0 0 8px var(--danger-glow); }
            .cam-violation-list { flex: 1; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 8px; }
            .cam-violation-list::-webkit-scrollbar { width: 3px; }
            .cam-violation-list::-webkit-scrollbar-thumb { background: var(--border2); }
            .cam-viol-card { background: var(--surface2); border-radius: 10px; overflow: hidden; border: 1px solid var(--border); box-shadow: 0 2px 10px rgba(0,0,0,0.3); animation: violCardIn 0.35s ease; flex-shrink: 0; }
            @keyframes violCardIn { from { opacity:0; transform: translateY(-10px); } to { opacity:1; transform: translateY(0); } }
            .cam-viol-photo { width: 100%; height: 100px; background: rgba(0,0,0,0.4); display:flex; align-items:center; justify-content:center; overflow: hidden; }
            .cam-viol-photo img { width:100%; height:100%; object-fit:cover; display:block; }
            .cam-viol-photo-icon { font-size:2rem; color: var(--text3); }
            .cam-viol-body { display: grid; grid-template-columns: 1fr 1fr; border-top: 1px solid var(--border); }
            .cam-viol-left, .cam-viol-right { display: flex; flex-direction: column; align-items: center; padding-bottom: 10px; }
            .cam-viol-left { border-right: 1px solid var(--border); }
            .cam-viol-col-header { width: 100%; background: #1e40af; color: white; text-align: center; padding: 5px 0; font-size: 0.62rem; font-weight: 700; text-transform: uppercase; margin-bottom: 8px; }
            .cam-viol-plate-box { width: 80%; height: 34px; background: #000; border: 2px solid #fde047; border-radius: 3px; display:flex; align-items:center; justify-content:center; color: var(--text3); font-size: 1.2rem; margin-bottom: 7px; overflow: hidden; }
            .cam-viol-plate-box img { width:100%; height:100%; object-fit:contain; }
            .cam-viol-plate-text { width: 90%; background: #000; border: 1px solid rgba(253,224,71,0.3); text-align: center; padding: 4px 0; font-size: 0.85rem; font-weight: 900; color: #fde047; font-family: monospace; letter-spacing: 0.05em; border-radius: 3px; }
            .cam-viol-badge-box { width: 85%; background: rgba(239,68,68,0.1); border: 1px solid rgba(239,68,68,0.3); color: #f87171; text-align: center; padding: 5px 4px; font-size: 0.62rem; font-weight: 700; margin-bottom: 9px; border-radius: 4px; }
            .cam-viol-badge-box.ok { background: rgba(16,185,129,0.1); border-color: rgba(16,185,129,0.3); color: #34d399; }
            .cam-viol-time-box { width: 85%; background: rgba(255,255,255,0.03); border: 1px solid var(--border); color: var(--text3); text-align: center; padding: 3px 0; font-size: 0.62rem; font-family: monospace; border-radius: 4px; }
            .cam-violation-empty { flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; color: var(--text3); gap:8px; font-size:0.8rem; }
            .camera-card { cursor: pointer; }
            .camera-card:hover { box-shadow: 0 0 0 2px rgba(99,102,241,0.5); }

            /* ===== SMARTTRAFFIC PRO UI LAYER ===== */
            :root {
                --primary2: #7c3aed;
                --cyan: #06b6d4;
                --glass: rgba(255,255,255,0.72);
                --glass-border: rgba(255,255,255,0.45);
                --soft-blue: rgba(37,99,235,0.10);
                --soft-cyan: rgba(6,182,212,0.12);
                --soft-purple: rgba(124,58,237,0.12);
            }
            body.dark-mode {
                --glass: rgba(15,23,42,0.66);
                --glass-border: rgba(148,163,184,0.16);
            }
            .app-container {
                background:
                    radial-gradient(circle at 16% 18%, rgba(99,102,241,0.16), transparent 34%),
                    radial-gradient(circle at 90% 8%, rgba(6,182,212,0.14), transparent 28%),
                    linear-gradient(135deg, var(--bg), var(--bg2));
            }
            .sidebar {
                background: linear-gradient(180deg, rgba(255,255,255,0.94), rgba(248,250,252,0.82));
                backdrop-filter: blur(22px);
                box-shadow: 12px 0 38px rgba(15,23,42,0.06);
            }
            body.dark-mode .sidebar {
                background: linear-gradient(180deg, rgba(15,23,42,0.94), rgba(15,23,42,0.78));
            }
            header {
                margin: 14px 18px 0;
                width: calc(100% - 36px);
                border: 1px solid var(--glass-border);
                border-radius: 22px;
                background: var(--glass);
                box-shadow: 0 20px 60px rgba(15,23,42,0.08);
            }
            .tab-content {
                padding: 22px 24px 28px;
                height: calc(100vh - var(--header-h) - 14px);
            }
            .card, .kpi-card, .chart-card, .admin-stat-card {
                background: linear-gradient(180deg, rgba(255,255,255,0.88), rgba(255,255,255,0.72));
                border: 1px solid var(--glass-border);
                box-shadow: 0 18px 44px rgba(15,23,42,0.07);
                backdrop-filter: blur(18px);
            }
            body.dark-mode .card,
            body.dark-mode .kpi-card,
            body.dark-mode .chart-card,
            body.dark-mode .admin-stat-card {
                background: linear-gradient(180deg, rgba(30,41,59,0.82), rgba(15,23,42,0.66));
            }
            .card:hover, .kpi-card:hover, .chart-card:hover, .admin-stat-card:hover {
                transform: translateY(-2px);
                border-color: rgba(99,102,241,0.34);
                box-shadow: 0 22px 70px rgba(37,99,235,0.12);
            }
            .metric-card {
                min-height: 150px;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
                border-radius: 16px;
                padding: 18px;
            }
            .metric-top {
                display: flex;
                justify-content: space-between;
                gap: 12px;
                align-items: flex-start;
            }
            .metric-icon {
                width: 38px;
                height: 38px;
                border-radius: 10px;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 1.05rem;
                flex-shrink: 0;
            }
            .metric-card.blue .metric-icon { background: rgba(37,99,235,0.12); color: var(--primary); }
            .metric-card.green .metric-icon { background: rgba(16,185,129,0.12); color: var(--success); }
            .metric-card.orange .metric-icon { background: rgba(245,158,11,0.14); color: var(--warning); }
            .metric-card.red .metric-icon { background: rgba(239,68,68,0.12); color: var(--danger); }
            .metric-card.blue::before { background: linear-gradient(90deg, var(--primary), var(--cyan)); }
            .metric-body { margin-top: 12px; }
            .metric-card .kpi-value { font-size: 2rem; letter-spacing: 0; }
            .metric-card .kpi-label { margin: 0; }
            .metric-card .kpi-sub { margin-top: 6px; }
            .metric-card .kpi-badge { margin-top: 0; }
            .chart-card.modern-chart {
                border-radius: 16px;
                padding: 20px;
                overflow: hidden;
            }
            .chart-card.modern-chart .chart-title {
                padding-bottom: 12px;
                margin-bottom: 14px;
                border-bottom: 1px solid var(--border);
            }
            .chart-card.modern-chart canvas { max-height: 270px; }
            .analytics-chart-grid .modern-chart:first-child canvas { max-height: 292px; }
            .traffic-line-shell {
                position: relative;
                height: 310px;
                padding: 8px 4px 0;
            }
            .traffic-line-shell canvas {
                width: 100% !important;
                height: 100% !important;
                max-height: none !important;
            }
            .vehicle-donut-shell {
                position: relative;
                height: 310px;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 8px 0 0;
            }
            .vehicle-donut-shell canvas {
                width: 100% !important;
                height: 100% !important;
                max-height: none !important;
            }
            .donut-center {
                position: absolute;
                inset: 0;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                pointer-events: none;
                transform: translateY(2px);
            }
            .donut-center strong {
                color: var(--text);
                font-size: 1.75rem;
                line-height: 1;
                font-weight: 950;
            }
            .donut-center span {
                margin-top: 6px;
                color: var(--text3);
                font-size: 0.68rem;
                font-weight: 800;
                text-transform: uppercase;
                letter-spacing: 0.08em;
            }
            .vehicle-legend {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 8px;
                margin-top: 12px;
            }
            .vehicle-legend-item {
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 8px;
                padding: 8px 10px;
                border-radius: 10px;
                background: rgba(99,102,241,0.06);
                border: 1px solid var(--border);
                color: var(--text2);
                font-size: 0.74rem;
                font-weight: 800;
            }
            .vehicle-legend-left {
                display: inline-flex;
                align-items: center;
                gap: 7px;
                min-width: 0;
            }
            .vehicle-dot {
                width: 9px;
                height: 9px;
                border-radius: 999px;
                flex-shrink: 0;
            }
            .vehicle-legend-name {
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
            }
            .vehicle-legend-value {
                color: var(--text);
                font-weight: 950;
                flex-shrink: 0;
            }
            .records-table.modern-table {
                border-collapse: separate;
                border-spacing: 0 8px;
            }
            .records-table.modern-table th {
                background: transparent;
                border-bottom: 0;
                padding: 6px 10px;
            }
            .records-table.modern-table td {
                background: rgba(99,102,241,0.055);
                border-bottom: 0;
                padding: 10px 12px;
            }
            .records-table.modern-table tr td:first-child { border-radius: 9px 0 0 9px; }
            .records-table.modern-table tr td:last-child { border-radius: 0 9px 9px 0; }
            .moderation-panel {
                border-radius: 18px;
                padding: 0;
                overflow: hidden;
            }
            .moderation-panel-head {
                display: flex;
                justify-content: space-between;
                gap: 16px;
                align-items: flex-start;
                padding: 22px 24px 16px;
                border-bottom: 1px solid var(--border);
            }
            .moderation-heading {
                display: flex;
                gap: 12px;
                align-items: flex-start;
            }
            .moderation-heading-icon {
                width: 42px;
                height: 42px;
                border-radius: 12px;
                display: flex;
                align-items: center;
                justify-content: center;
                background: linear-gradient(135deg, rgba(99,102,241,0.16), rgba(6,182,212,0.12));
                color: var(--primary);
                font-size: 1.25rem;
            }
            .moderation-heading h3 {
                margin: 0 0 6px;
                color: var(--text);
                font-size: 1rem;
            }
            .moderation-heading p {
                margin: 0;
                color: var(--text3);
                font-size: 0.82rem;
                line-height: 1.5;
            }
            .moderation-tools {
                display: flex;
                gap: 10px;
                align-items: center;
                flex-shrink: 0;
            }
            .moderation-date {
                height: 38px;
                border-radius: 10px;
                border: 1px solid var(--border2);
                background: var(--surface2);
                color: var(--text);
                padding: 0 12px;
                font-family: 'Inter', sans-serif;
                font-weight: 700;
            }
            .moderation-summary {
                display: grid;
                grid-template-columns: repeat(3, minmax(120px, 1fr));
                gap: 10px;
                padding: 16px 24px 4px;
            }
            .moderation-mini {
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 12px;
                background: rgba(99,102,241,0.045);
            }
            .moderation-mini span {
                display: block;
                color: var(--text3);
                font-size: 0.68rem;
                font-weight: 800;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                margin-bottom: 4px;
            }
            .moderation-mini strong {
                color: var(--text);
                font-size: 1.15rem;
                font-weight: 900;
            }
            .moderation-list {
                padding: 12px 24px 24px;
                overflow-x: auto;
            }
            .moderation-table {
                width: 100%;
                border-collapse: separate;
                border-spacing: 0 8px;
                font-size: 0.82rem;
            }
            .moderation-table th {
                padding: 8px 12px;
                text-align: left;
                color: var(--text3);
                font-size: 0.65rem;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                font-weight: 800;
            }
            .moderation-table th:last-child { text-align: center; }
            .moderation-table td {
                padding: 11px 12px;
                color: var(--text2);
                background: rgba(255,255,255,0.42);
                border-top: 1px solid var(--border);
                border-bottom: 1px solid var(--border);
                vertical-align: middle;
            }
            .moderation-table td:first-child {
                border-left: 1px solid var(--border);
                border-radius: 12px 0 0 12px;
            }
            .moderation-table td:last-child {
                border-right: 1px solid var(--border);
                border-radius: 0 12px 12px 0;
            }
            .moderation-table tr:hover td {
                background: rgba(99,102,241,0.075);
                border-color: rgba(99,102,241,0.18);
            }
            .evidence-thumb {
                width: 64px;
                height: 38px;
                border-radius: 8px;
                object-fit: cover;
                cursor: zoom-in;
                background: var(--surface2);
                border: 1px solid var(--border2);
            }
            .plate-edit-wrap {
                display: inline-flex;
                align-items: center;
                gap: 6px;
                padding: 4px 6px;
                border-radius: 10px;
                background: var(--surface2);
                border: 1px solid var(--border2);
            }
            .plate-edit-input {
                width: 128px;
                border: 0;
                background: transparent;
                color: var(--text);
                font: 900 0.86rem 'Inter', sans-serif;
                outline: none;
            }
            .icon-save-btn {
                width: 26px;
                height: 26px;
                border: 0;
                border-radius: 7px;
                color: var(--primary);
                background: rgba(99,102,241,0.12);
                cursor: pointer;
            }
            .owner-status {
                display: inline-flex;
                align-items: center;
                gap: 6px;
                font-weight: 800;
            }
            .owner-status.unknown { color: var(--danger); }
            .owner-status.known { color: var(--success); }
            .moderation-actions {
                display: flex;
                justify-content: center;
                gap: 8px;
                white-space: nowrap;
            }
            .header-action-btn {
                height: 36px;
                padding: 0 13px;
                border: 1px solid var(--border2);
                border-radius: 999px;
                background: var(--surface);
                color: var(--text2);
                display: inline-flex;
                align-items: center;
                gap: 7px;
                cursor: pointer;
                font-size: 0.78rem;
                font-weight: 800;
                font-family: 'Inter', sans-serif;
                transition: 0.18s;
                white-space: nowrap;
            }
            .header-action-btn:hover {
                color: white;
                border-color: transparent;
                background: linear-gradient(135deg, var(--primary), var(--cyan));
                box-shadow: 0 10px 24px var(--primary-glow);
                transform: translateY(-1px);
            }
            .pro-chip {
                display: inline-flex;
                align-items: center;
                gap: 6px;
                padding: 7px 10px;
                border-radius: 999px;
                background: linear-gradient(135deg, var(--soft-blue), var(--soft-cyan));
                border: 1px solid rgba(99,102,241,0.18);
                color: var(--primary);
                font-size: 0.72rem;
                font-weight: 900;
                letter-spacing: 0.02em;
            }
            .ai-hero-panel {
                border-radius: 18px;
                padding: 22px 24px 18px;
                margin-bottom: 14px;
                color: white;
                background:
                    linear-gradient(135deg, rgba(37,99,235,0.94), rgba(124,58,237,0.90)),
                    radial-gradient(circle at 80% 20%, rgba(6,182,212,0.6), transparent 32%);
                box-shadow: 0 16px 40px rgba(37,99,235,0.18);
                position: relative;
                overflow: hidden;
            }
            .ai-hero-panel::after {
                content: '';
                position: absolute;
                right: -80px; top: -80px;
                width: 240px; height: 240px;
                border-radius: 50%;
                background: rgba(255,255,255,0.13);
            }
            .ai-hero-panel h2 { font-size: 1.25rem; margin-bottom: 4px; letter-spacing: -0.04em; }
            .ai-hero-panel p { opacity: 0.86; font-size: 0.82rem; line-height: 1.5; max-width: 780px; }
            .ai-hero-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; position: relative; z-index: 1; }
            .ai-hero-actions button {
                border: 1px solid rgba(255,255,255,0.28);
                background: rgba(255,255,255,0.14);
                color: white;
                border-radius: 999px;
                padding: 8px 12px;
                font-size: 0.76rem;
                font-weight: 800;
                cursor: pointer;
                backdrop-filter: blur(12px);
            }
            .ai-hero-actions button:hover { transform: translateY(-2px); background: rgba(255,255,255,0.24); }
            .ops-overview-grid {
                display: grid;
                grid-template-columns: repeat(4, 1fr);
                gap: 12px;
                margin: 12px 0 14px;
            }
            .ops-mini-card {
                position: relative;
                overflow: hidden;
                background: rgba(255,255,255,0.82);
                border: 1px solid rgba(148,163,184,0.22);
                border-radius: 16px;
                padding: 14px 16px;
                box-shadow: 0 8px 24px rgba(15,23,42,0.06);
                transition: 0.25s ease;
                cursor: pointer;
            }
            body.dark-mode .ops-mini-card { background: rgba(15,23,42,0.82); border-color: rgba(148,163,184,0.14); }
            .ops-mini-card::after {
                content: '';
                position: absolute;
                width: 100px;
                height: 100px;
                border-radius: 999px;
                right: -34px;
                top: -36px;
                background: linear-gradient(135deg, rgba(79,70,229,0.16), rgba(6,182,212,0.18));
            }
            .ops-mini-card:hover {
                transform: translateY(-4px);
                border-color: rgba(79,70,229,0.28);
                box-shadow: 0 24px 60px rgba(79,70,229,0.14);
            }
            .ops-mini-card .ops-icon {
                width: 36px;
                height: 36px;
                border-radius: 12px;
                display: flex;
                align-items: center;
                justify-content: center;
                color: white;
                font-size: 1.1rem;
                background: linear-gradient(135deg, var(--primary), var(--cyan));
                box-shadow: 0 8px 18px rgba(79,70,229,0.22);
                margin-bottom: 10px;
            }
            .ops-mini-card h3 { font-size: 0.88rem; margin-bottom: 4px; color: var(--text); letter-spacing: -0.02em; }
            .ops-mini-card p { font-size: 0.73rem; color: var(--text3); line-height: 1.4; margin-bottom: 0; }
            .ops-mini-card strong { display: block; font-size: 1.2rem; margin-top: 8px; color: var(--text); letter-spacing: -0.05em; }
            .ops-mini-card span { font-size: 0.7rem; color: var(--text3); font-weight: 700; }
            @media (max-width: 1100px) { .ops-overview-grid { grid-template-columns: repeat(2, minmax(160px, 1fr)); } }
            @media (max-width: 720px) {
                .ops-overview-grid { grid-template-columns: 1fr; }
                .header-action-btn span.kbd { display: none; }
            }
            .command-overlay {
                position: fixed;
                inset: 0;
                background: rgba(15,23,42,0.46);
                backdrop-filter: blur(10px);
                z-index: 7000;
                display: none;
                align-items: flex-start;
                justify-content: center;
                padding-top: 9vh;
            }
            .command-overlay.active { display: flex; }
            .command-box {
                width: min(720px, calc(100vw - 32px));
                background: var(--surface);
                border: 1px solid var(--border2);
                border-radius: 24px;
                box-shadow: 0 34px 110px rgba(15,23,42,0.38);
                overflow: hidden;
            }
            .command-head {
                display: flex;
                align-items: center;
                gap: 12px;
                padding: 16px 18px;
                border-bottom: 1px solid var(--border);
            }
            .command-head input {
                flex: 1;
                border: none;
                outline: none;
                background: transparent;
                color: var(--text);
                font-size: 1rem;
                font-family: 'Inter', sans-serif;
                font-weight: 700;
            }
            .command-list { padding: 10px; max-height: 440px; overflow-y: auto; }
            .command-item {
                display: flex;
                align-items: center;
                gap: 12px;
                padding: 12px;
                border-radius: 16px;
                cursor: pointer;
                color: var(--text2);
                transition: 0.16s;
            }
            .command-item:hover, .command-item.active {
                background: linear-gradient(135deg, var(--soft-blue), var(--soft-purple));
                color: var(--text);
            }
            .command-icon {
                width: 38px; height: 38px;
                border-radius: 13px;
                background: linear-gradient(135deg, var(--primary), var(--cyan));
                color: white;
                display: flex; align-items: center; justify-content: center;
                flex-shrink: 0;
            }
            .command-title { font-size: 0.86rem; font-weight: 900; color: var(--text); }
            .command-desc { font-size: 0.72rem; color: var(--text3); margin-top: 2px; }
            .kbd {
                padding: 3px 7px;
                border-radius: 7px;
                border: 1px solid var(--border2);
                background: var(--surface2);
                color: var(--text3);
                font-size: 0.68rem;
                font-weight: 900;
            }
        </style>
    </head>
    <body>
        <!-- Toast Container -->
        <div class="toast-container" id="toastContainer"></div>

        <!-- Generic Modal for Profile/Settings -->
        <div id="genericModal" class="cam-modal-overlay" onclick="if(event.target===this) closeGenericModal()">
            <div class="cam-modal-box" style="width: 500px; max-width: 92vw; height: auto; min-height: 200px;">
                <div class="cam-modal-header">
                    <div class="cam-title" id="genericModalTitle">Tiêu đề</div>
                    <button class="cam-btn cam-btn-close" style="padding: 4px 8px;" onclick="closeGenericModal()"><i class="ri-close-line"></i></button>
                </div>
                <div style="padding: 24px; color: var(--text2); font-size: 0.9rem; line-height: 1.5; text-align: center; max-height: 78vh; overflow-y: auto;" id="genericModalBody">
                    Nội dung
                </div>
            </div>
        </div>

        <!-- SmartTraffic Command Center -->
        <div id="commandPalette" class="command-overlay" onclick="if(event.target===this) closeCommandPalette()">
            <div class="command-box">
                <div class="command-head">
                    <i class="ri-search-2-line" style="color:var(--primary); font-size:1.25rem;"></i>
                    <input id="commandInput" type="text" placeholder="Tìm chức năng, mở tab, thao tác nhanh..." oninput="renderCommandPalette()" onkeydown="handleCommandKey(event)">
                    <span class="kbd">Esc</span>
                </div>
                <div id="commandList" class="command-list"></div>
            </div>
        </div>

        <!-- Login/Register Overlay -->
        <div id="loginOverlay" class="overlay">
            <div class="split-login-wrapper">
                <div class="split-left">
                    <div style="text-align: center; width: 100%; position: relative; z-index: 2; padding-top: 10px;">
                        <span class="platform-badge">Nền Tảng SMART TRAFFIC</span>
                        <h2>Hệ Thống Giám Sát Giao Thông Thông Minh<br></h2>
                        <div class="robot-card">
                            <img src="/static/images/utt_ai_robot.png" alt="SmartTraffic AI">
                        </div>
                    </div>
                </div>
                <div class="split-right">
                    <!-- Form Đăng nhập -->
                    <div id="loginForm" class="login-card">
                        <div style="display: flex; align-items: center; justify-content: center; gap: 8px; margin-bottom: 24px;">
                            <div style="width: 40px; height: 40px; border-radius: 12px; background: linear-gradient(135deg, #0263f7, #004dc2); display: flex; align-items: center; justify-content: center; box-shadow: 0 6px 16px rgba(2,99,247,0.3);">
                                <i class="ri-route-line" style="color: white; font-size: 1.6rem;"></i>
                            </div>
                            <div style="font-size: 1.9rem; font-weight: 900; letter-spacing: -0.05em; color: #1e293b; font-family: 'Inter', sans-serif;">
                                SMART<span style="color: #0263f7;">TRAFFIC</span>
                            </div>
                        </div>
                        <div class="login-title" style="margin-bottom: 20px; font-size: 1.3rem; color: #1e293b; font-weight: 700;">Đăng nhập</div>
                        
                        <!-- Tabs MISA style -->
                        <div style="display: flex; border-bottom: 1px solid #e2e8f0; margin-bottom: 24px;">
                            <div id="tabMethodPassword" onclick="toggleLoginMethod('password')" style="flex: 1; text-align: center; padding-bottom: 12px; color: #0263f7; font-weight: 600; border-bottom: 2px solid #0263f7; cursor: pointer; font-size: 0.95rem; transition: 0.2s;">Với mật khẩu</div>
                            <div id="tabMethodQr" onclick="toggleLoginMethod('qr')" style="flex: 1; text-align: center; padding-bottom: 12px; color: #64748b; font-weight: 500; border-bottom: 2px solid transparent; cursor: pointer; font-size: 0.95rem; transition: 0.2s;">Với mã QR</div>
                        </div>

                        <!-- ================= PHƯƠNG THỨC MẬT KHẨU ================= -->
                        <div id="loginMethodPassword">
                            <div class="login-input-wrap">
                                <input type="text" id="username" placeholder="demo.inbot@gmail.com">
                            </div>

                            <div class="login-input-wrap">
                                <input type="password" id="password" placeholder="••••••••" onkeypress="if(event.key==='Enter') handleLogin()">
                                <i id="togglePassword" class="ri-eye-off-line toggle-eye" style="position: absolute; right: 16px; top: 50%; transform: translateY(-50%); color: var(--text3); cursor: pointer; font-size: 1.1rem;"></i>
                            </div>

                            <div class="login-remember" style="margin-bottom: 20px; margin-top: -6px;">
                                <input type="checkbox" id="rememberMe">
                                <label for="rememberMe">Ghi nhớ đăng nhập</label>
                            </div>

                            <button class="login-btn" onclick="handleLogin()" style="border-radius: 6px;">Đăng nhập</button>
                            <p id="loginError" class="error-msg"></p>
                            
                            <div style="display:flex; justify-content:space-between; align-items:center; margin-top: 16px;">
                                <a href="#" onclick="toggleAuth('forgot')" style="font-size:0.85rem; color:#0263f7; text-decoration:none; font-weight:500;">Quên mật khẩu?</a>
                                <a href="#" onclick="toggleAuth('register')" style="font-size:0.85rem; color:#0263f7; text-decoration:none; font-weight:500;">Đăng ký</a>
                            </div>
                            
                            <div style="position: relative; text-align: center; margin: 30px 0 20px;">
                                <hr style="border: none; border-top: 1px solid #e2e8f0;">
                                <span style="position: absolute; top: -10px; left: 50%; transform: translateX(-50%); background: white; padding: 0 10px; font-size: 0.8rem; color: #94a3b8;">Hoặc đăng nhập với</span>
                            </div>
                            
                            <div style="display: flex; justify-content: center; gap: 16px;">
                                <button style="width: 44px; height: 44px; border-radius: 50%; border: 1px solid #e2e8f0; background: #f8fafc; display: flex; align-items: center; justify-content: center; cursor: pointer; transition: 0.2s;"><svg width="20" height="20" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/><path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/><path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/><path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/></svg></button>
                                <button style="width: 44px; height: 44px; border-radius: 50%; border: 1px solid #e2e8f0; background: #f8fafc; display: flex; align-items: center; justify-content: center; cursor: pointer; transition: 0.2s;"><svg width="20" height="20" viewBox="0 0 384 512" xmlns="http://www.w3.org/2000/svg"><path d="M318.7 268.7c-.2-36.7 16.4-64.4 50-84.8-18.8-26.9-47.2-41.7-84.7-44.6-35.5-2.8-74.3 20.7-88.5 20.7-15 0-49.4-19.7-76.4-19.7C63.3 141.2 4 184.8 4 273.5q0 39.3 14.4 81.2c12.8 36.7 59 126.7 107.2 125.2 25.2-.6 43-17.9 75.8-17.9 31.8 0 48.3 17.9 76.4 17.9 48.6-.7 90.4-82.5 102.6-119.3-65.2-30.7-61.7-90-61.7-91.9zm-56.6-164.2c27.3-32.4 24.8-61.9 24-72.5-24.1 1.4-52 16.4-67.9 34.9-17.5 19.8-27.8 44.3-25.6 71.9 26.1 2 49.9-11.4 69.5-34.3z"/></svg></button>
                                <button style="width: 44px; height: 44px; border-radius: 50%; border: 1px solid #e2e8f0; background: #f8fafc; display: flex; align-items: center; justify-content: center; cursor: pointer; transition: 0.2s;"><svg width="20" height="20" viewBox="0 0 21 21" xmlns="http://www.w3.org/2000/svg"><path d="M10 10H0V0h10v10z" fill="#f25022"/><path d="M21 10H11V0h10v10z" fill="#7fba00"/><path d="M10 21H0V11h10v10z" fill="#00a4ef"/><path d="M21 21H11V11h10v10z" fill="#ffb900"/></svg></button>
                            </div>
                        </div>

                        <!-- ================= PHƯƠNG THỨC MÃ QR ================= -->
                        <div id="loginMethodQr" class="hidden" style="text-align: center; padding: 10px 0 30px;">
                            <div style="font-size: 0.95rem; color: #475569; margin-bottom: 24px; line-height: 1.5;">
                                Sử dụng ứng dụng <strong>SmartTraffic Mobile</strong><br>để quét mã QR này
                            </div>
                            <div style="display: inline-block; padding: 16px; background: white; border-radius: 16px; box-shadow: 0 8px 30px rgba(0,0,0,0.08); border: 1px solid #e2e8f0; margin-bottom: 24px; position: relative;">
                                <img src="https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=SmartTraffic_Login_Demo_Token" alt="QR Code" style="width: 200px; height: 200px; display: block; border-radius: 8px;">
                                <!-- Icon logo ở giữa QR code -->
                                <div style="position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); width: 44px; height: 44px; background: white; border-radius: 10px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">
                                    <div style="width: 32px; height: 32px; border-radius: 6px; background: linear-gradient(135deg, #0263f7, #004dc2); display: flex; align-items: center; justify-content: center;">
                                        <i class="ri-route-line" style="color: white; font-size: 1.1rem;"></i>
                                    </div>
                                </div>
                            </div>
                            <div style="font-size: 0.85rem; color: #64748b; font-weight: 500;">
                                Mã sẽ hết hạn sau <span id="qrTimer" style="color: #0263f7; font-weight: 700;">02:59</span>
                            </div>
                        </div>
                    </div>

            <!-- Form Đăng ký -->
            <div id="registerForm" class="login-card hidden">
                <div class="login-logo" style="background: linear-gradient(135deg, var(--success), #34d399);"><i class="ri-user-add-line"></i></div>
                <div class="login-title">Tạo tài khoản</div>
                <div class="login-sub">Đăng ký để theo dõi phương tiện của bạn</div>

                <label class="login-label">Họ và tên</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-user-smile-line"></i>
                    <input type="text" id="regFullName" placeholder="Nguyễn Văn A">
                </div>
                <label class="login-label">Số điện thoại</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-phone-line"></i>
                    <input type="tel" id="regPhone" placeholder="0912345678">
                </div>
                <label class="login-label">Email</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-mail-line"></i>
                    <input type="email" id="regEmail" placeholder="email@example.com">
                </div>
                <label class="login-label">Tên đăng nhập</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-user-3-line"></i>
                    <input type="text" id="regUsername" placeholder="username">
                </div>
                <label class="login-label">Mật khẩu</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-lock-line"></i>
                    <input type="password" id="regPassword" placeholder="Mật khẩu">
                </div>

                <button class="login-btn" style="background: linear-gradient(135deg, var(--success), #34d399); box-shadow: 0 4px 20px rgba(16,185,129,0.3); border-radius: 6px;" onclick="handleRegister()"><i class="ri-user-add-line"></i> Đăng ký</button>
                <p id="regError" class="error-msg"></p>
                <div class="login-switch">Đã có tài khoản? <a onclick="toggleAuth('login')">Đăng nhập</a></div>
            </div>

            <!-- Form Quên mật khẩu -->
            <div id="forgotForm" class="login-card hidden">
                <div class="login-logo" style="background: linear-gradient(135deg, var(--warning), #fbbf24);"><i class="ri-lock-password-line"></i></div>
                <div class="login-title">Khôi phục mật khẩu</div>
                <div class="login-sub">Nhập đúng thông tin đã đăng ký</div>

                <label class="login-label">Tên đăng nhập</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-user-3-line"></i>
                    <input type="text" id="forgotUsername" placeholder="username">
                </div>
                <label class="login-label">Họ và tên </label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-user-smile-line"></i>
                    <input type="text" id="forgotFullName" placeholder="Nguyễn Văn A">
                </div>
                <div class="auth-segment">
                    <button type="button" id="forgotPhoneBtn" class="active" onclick="setForgotMethod('phone')"><i class="ri-phone-line"></i> SĐT</button>
                    <button type="button" id="forgotEmailBtn" onclick="setForgotMethod('email')"><i class="ri-mail-line"></i> Email</button>
                </div>
                <label class="login-label" id="forgotContactLabel">Số điện thoại</label>
                <div class="login-input-wrap with-icon">
                    <i id="forgotContactIcon" class="ri-phone-line"></i>
                    <input type="text" id="forgotContact" placeholder="0912345678">
                </div>
                <label class="login-label">Mật khẩu mới</label>
                <div class="login-input-wrap with-icon">
                    <i class="ri-lock-line"></i>
                    <input type="password" id="forgotNewPassword" placeholder="Mật khẩu mới">
                </div>

                <button class="login-btn" style="background: #fbbf24; box-shadow: 0 4px 14px rgba(245,158,11,0.3); border-radius: 6px;" onclick="handleForgotPassword()"><i class="ri-save-line"></i> Đặt lại mật khẩu</button>
                <p id="forgotError" class="error-msg"></p>
                <div class="login-switch">Nhớ ra rồi? <a onclick="toggleAuth('login')" style="color:#0263f7;">Đăng nhập ngay</a></div>
            </div>
                </div> <!-- End split-right -->
            </div> <!-- End split-login-wrapper -->
        </div>

        <div class="app-container">
            <!-- Sidebar -->
            <aside class="sidebar">
                <div class="sidebar-logo">
                    <div style="width: 34px; height: 34px; border-radius: 8px; background: linear-gradient(135deg, #0263f7, #004dc2); display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(2,99,247,0.3); flex-shrink: 0;">
                        <i class="ri-route-line" style="color: white; font-size: 1.2rem;"></i>
                    </div>
                    <div>
                        <div class="sidebar-logo-text" style="font-size: 1.2rem; font-weight: 900; letter-spacing: -0.05em; color: #1e293b; font-family: 'Inter', sans-serif;">
                            SMART<span style="color: #0263f7;">TRAFFIC</span>
                        </div>
                        <div class="sidebar-logo-sub" style="font-size: 0.6rem; color: #64748b; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase;">AI Traffic System</div>
                    </div>
                </div>
                <nav class="nav-menu">
                    <div class="nav-section-label">Chính</div>
                    <div class="nav-item active" onclick="switchTab('home', this)">
                        <i class="ri-dashboard-3-line"></i> <span>Trang chủ</span>
                    </div>
                    <div class="nav-item" onclick="switchTab('search', this)">
                        <i class="ri-alert-line"></i> <span>Tra cứu vi phạm</span>
                    </div>
                    <div class="nav-section-label">AI & Phân tích</div>
                    <div class="nav-item" onclick="switchTab('chat', this)">
                        <i class="ri-robot-2-line"></i> <span>Hỗ trợ Chatbot AI</span>
                    </div>
                    <div class="nav-item" onclick="switchTab('analytics', this)">
                        <i class="ri-bar-chart-box-line"></i> <span>Phân tích Giao thông</span>
                    </div>
                    <div class="nav-section-label">Quản trị</div>
                    <div id="moderationNav" class="nav-item hidden" onclick="switchTab('moderation', this)">
                        <i class="ri-shield-check-line"></i> <span>Kiểm duyệt vi phạm</span>
                    </div>
                    <div id="adminTab" class="nav-item hidden" onclick="switchTab('admin', this)">
                        <i class="ri-settings-4-line"></i> <span>Quản trị hệ thống</span>
                    </div>
                </nav>
                <div class="sidebar-footer">
                    <div class="nav-item" style="justify-content: center; padding: 10px 0;">
                        <i class="ri-settings-4-line"></i> <span style="display:none;"></span>
                    </div>
                </div>
            </aside>

            <!-- Content Area -->
            <main class="main-content">
                <header>
                    <div>
                        <div class="header-title">
                            <i class="ri-radar-line" style="color:var(--primary);"></i>
                            <span id="pageTitle">Bảng điều khiển</span>
                        </div>
                        <div class="header-breadcrumb">SmartTraffic / <span id="pageTitle2">Dashboard</span></div>
                    </div>
                    <div class="header-right">
                        <!-- Audio Alert Toggle removed (moved to settings) -->
                        <button class="header-action-btn" onclick="openCommandPalette()" title="Command Center (Ctrl+K)">
                            <i class="ri-command-line"></i> Command <span class="kbd">Ctrl K</span>
                        </button>
                        <button class="header-action-btn" onclick="switchTab('chat')" title="Mo tro ly AI">
                            <i class="ri-sparkling-2-line"></i> AI
                        </button>
                        <button class="header-action-btn" onclick="switchTab('analytics')" title="Mở phân tích giao thông">
                            <i class="ri-pulse-line"></i> Live Ops
                        </button>
                        <!-- Chuông thông báo -->
                        <div style="position: relative;" onclick="toggleNotiDropdown()">
                            <div class="noti-btn">
                                <i class="ri-notification-3-line"></i>
                                <span id="notiBadge" class="hidden" style="position:absolute; top:-4px; right:-4px; background:var(--danger); color:white; border-radius:50%; width:16px; height:16px; font-size:0.6rem; display:flex; align-items:center; justify-content:center; font-weight:800; box-shadow:0 0 6px var(--danger-glow);">0</span>
                            </div>
                            <div id="notiDropdown" class="hidden" onclick="event.stopPropagation()">
                                <div class="noti-header">Thông báo</div>
                                <div class="noti-tabs" onclick="event.stopPropagation()">
                                    <button id="notiInboxTab" class="noti-tab active" onclick="switchNotificationBox('inbox', event)"><i class="ri-inbox-line"></i> Hộp thư</button>
                                    <button id="notiReadTab" class="noti-tab" onclick="switchNotificationBox('read', event)"><i class="ri-check-double-line"></i> Đã đọc</button>
                                </div>
                                <div id="notiList">
                                    <p style="color:var(--text3); text-align:center; padding:20px; font-size:0.8rem;">Không có thông báo mới</p>
                                </div>
                            </div>
                        </div>

                        <div style="position: relative;">
                            <div class="user-profile-btn" onclick="toggleUserDropdown(event)">
                                <div class="user-avatar"><i class="ri-user-3-line"></i></div>
                                <div class="user-info-text">
                                    <div id="userFullName" class="user-name" style="text-align: left;">Guest</div>
                                    <div id="userRole" class="user-role" style="text-align: left; display: inline-block;">N/A</div>
                                </div>
                                <i class="ri-arrow-down-s-line" style="color:var(--text3); font-size:1.2rem;"></i>
                            </div>
                            <div id="userDropdown" class="hidden">
                                <div class="user-dropdown-item" onclick="showProfileModal()"><i class="ri-profile-line"></i> Hồ sơ của tôi</div>
                                <div class="user-dropdown-item" onclick="showSettingsModal()"><i class="ri-settings-4-line"></i> Cài đặt</div>
                                <div style="height: 1px; background: var(--border2); margin: 4px 0;"></div>
                                <div class="user-dropdown-item danger" onclick="handleLogout()"><i class="ri-logout-box-line"></i> Đăng xuất</div>
                            </div>
                        </div>
                    </div>
                </header>

                <!-- ===== TAB: TRANG CHỦ ===== -->
                <div id="tab-home" class="tab-content active">
                    <section class="ai-hero-panel">
                        <span class="pro-chip" style="background:rgba(255,255,255,0.16); color:white; border-color:rgba(255,255,255,0.22);">
                            <i class="ri-radar-line"></i> SmartTraffic Command Center
                        </span>
                        <h2>Trung tâm điều hành giao thông thông minh</h2>
                        <p>Theo dõi camera, cảnh báo vi phạm, quản lý phương tiện, tra cứu luật và học tài liệu bằng AI trong một giao diện điều hành hiện đại.</p>
                        <div class="ai-hero-actions">
                            <button onclick="switchTab('chat')"><i class="ri-robot-2-line"></i> Hỏi trợ lý AI</button>
                            <button onclick="switchTab('analytics')"><i class="ri-line-chart-line"></i> Xem phân tích</button>
                            <button onclick="switchTab('search')"><i class="ri-search-eye-line"></i> Tra cứu vi phạm</button>
                            <button onclick="openCommandPalette()"><i class="ri-command-line"></i> Mở Command Center</button>
                        </div>
                    </section>
                    <section class="ops-overview-grid">
                        <div class="ops-mini-card" onclick="switchTab('analytics')">
                            <div class="ops-icon"><i class="ri-pulse-line"></i></div>
                            <h3>Live Operations</h3>
                            <p>Theo dõi lưu lượng, mật độ và cảnh báo bất thường theo thời gian thực.</p>
                            <strong>24/7</strong><span>giám sát chủ động</span>
                        </div>
                        <div class="ops-mini-card" onclick="switchTab('chat')">
                            <div class="ops-icon"><i class="ri-sparkling-2-line"></i></div>
                            <h3>AI Legal Assistant</h3>
                            <p>Tra cứu văn bản luật, hỏi biển báo và đối chiếu nguồn từ tài liệu đã nạp.</p>
                            <strong>RAG</strong><span>trả lời có nguồn</span>
                        </div>
                        <div class="ops-mini-card" onclick="switchTab('search')">
                            <div class="ops-icon"><i class="ri-search-eye-line"></i></div>
                            <h3>Tra cứu vi phạm</h3>
                            <p>Tra cứu biển số, lịch sử vi phạm và thông tin xe nhanh cho người dùng.</p>
                            <strong>Fast</strong><span>tìm kiếm tập trung</span>
                        </div>
                        <div class="ops-mini-card" onclick="openAdminArea()">
                            <div class="ops-icon"><i class="ri-admin-line"></i></div>
                            <h3>Admin Control</h3>
                            <p>Quản trị người dùng, kiểm duyệt vi phạm, theo dõi tài nguyên và tác vụ hệ thống.</p>
                            <strong>Pro</strong><span>dành cho quản trị viên</span>
                        </div>
                    </section>
                    <div class="home-grid">
                        <!-- Cột trái: Lưới Camera -->
                        <div>
                            <!-- Camera Grid -->
                            <div class="cam-section-header">
                                <div class="cam-section-title">
                                    <i class="ri-camera-lens-line"></i> Camera Giao Thông
                                    <span id="camOnlineCount" class="badge badge-green" style="margin-left:4px;">● 10 Online</span>
                
                                </div>
                                <div style="display:flex; gap:8px; margin-left:auto; margin-right:12px;">
                                    <select id="filterProvince" onchange="updateLocationFilters('province')" style="background:var(--surface2); border:1px solid var(--border2); color:var(--text); border-radius:4px; padding:2px 6px; font-size:0.75rem; outline:none;">
                                        <option value="">-- Tỉnh/Thành --</option>
                                    </select>
                                    <select id="filterDistrict" onchange="updateLocationFilters('district')" style="background:var(--surface2); border:1px solid var(--border2); color:var(--text); border-radius:4px; padding:2px 6px; font-size:0.75rem; outline:none;">
                                        <option value="">-- Quận/Huyện --</option>
                                    </select>
                                    <select id="filterWard" onchange="updateLocationFilters('ward')" style="background:var(--surface2); border:1px solid var(--border2); color:var(--text); border-radius:4px; padding:2px 6px; font-size:0.75rem; outline:none;">
                                        <option value="">-- Phường/Xã --</option>
                                    </select>
                                </div>
                                <div class="badge badge-gray" style="font-size:0.68rem; padding:4px 10px;">
                                    <i class="ri-wifi-line"></i> Đang phát trực tiếp
                                </div>
                            </div>
                            <div class="camera-scroll-wrapper">
                                <div class="camera-grid">
                                    <!-- Cam 1 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Hà Đông" data-ward="Văn Quán" data-cam-id="van_quan" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/5.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Văn Quán</div>
                                            <div class="cam-fps">FPS: 24</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge crowded"><i class="ri-alarm-warning-line"></i> Đông đúc</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 9</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 6</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 2 -->
                                    <div class="camera-card" data-province="Hồ Chí Minh" data-district="Quận 7" data-ward="Tân Phong" data-cam-id="tan_phong" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/3.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">IPC</div>
                                            <div class="cam-fps">FPS: 25</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge crowded"><i class="ri-alarm-warning-line"></i> Tắc nghẽn</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 28</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 1</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 3 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Hà Đông" data-ward="La Khê" data-cam-id="la_khe" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/2.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Lê Trọng Tấn</div>
                                            <div class="cam-fps">FPS: 30</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge crowded"><i class="ri-alarm-warning-line"></i> Đông đúc</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 10</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 3</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 4 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Nam Từ Liêm" data-ward="Trung Văn" data-cam-id="trung_van" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/1.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Trung Văn</div>
                                            <div class="cam-fps">FPS: 24</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge normal"><i class="ri-checkbox-circle-line"></i> Thông thoáng</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 4</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 12</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 5 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Thanh Xuân" data-ward="Thanh Xuân Trung" data-cam-id="thanh_xuan_trung" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/0.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Nguyễn Trãi</div>
                                            <div class="cam-fps">FPS: 24</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge normal"><i class="ri-checkbox-circle-line"></i> Thông thoáng</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 5</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 10</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 6 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Hà Đông" data-ward="Vạn Phúc" data-cam-id="van_phuc" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/output_simulated_web.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Tố Hữu</div>
                                            <div class="cam-fps">FPS: 24</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge crowded"><i class="ri-alarm-warning-line"></i> Đông đúc</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 15</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 8</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 7 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Nam Từ Liêm" data-ward="Mỹ Đình" data-cam-id="my_dinh" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/xe6_with_light_web.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Phạm Hùng</div>
                                            <div class="cam-fps">FPS: 30</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge normal"><i class="ri-checkbox-circle-line"></i> Thông thoáng</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 8</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 12</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 8 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Thanh Xuân" data-ward="Thanh Xuân Bắc" data-cam-id="thanh_xuan_bac" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/videoplayback.webm" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Khuất Duy Tiến</div>
                                            <div class="cam-fps">FPS: 28</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge crowded"><i class="ri-alarm-warning-line"></i> Đông đúc</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 22</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 18</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 9 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Nam Từ Liêm" data-ward="Mễ Trì" data-cam-id="me_tri" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/CITY TRAFFIC 4K VIDEO_1080p.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Đại lộ Thăng Long</div>
                                            <div class="cam-fps">FPS: 25</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge normal"><i class="ri-checkbox-circle-line"></i> Thông thoáng</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 11</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 4</span>
                                            </div>
                                        </div>
                                    </div>
                                    <!-- Cam 10 -->
                                    <div class="camera-card" data-province="Hà Nội" data-district="Cầu Giấy" data-ward="Trung Hòa" data-cam-id="trung_hoa" onclick="openCameraModal(this)">
                                        <div class="camera-view">
                                            <video src="/static/Data/Camera_Inbox/6.mp4" autoplay loop muted playsinline style="position:absolute; top:0;left:0;width:100%;height:100%;object-fit:contain; pointer-events:none;"></video>
                                            <div class="cam-overlay">Trần Duy Hưng</div>
                                            <div class="cam-fps">FPS: 29</div>
                                            <div class="live-badge">LIVE</div>
                                        </div>
                                        <div class="camera-info">
                                            <div class="camera-status"><div class="status-badge normal"><i class="ri-checkbox-circle-line"></i> Thông thoáng</div></div>
                                            <div style="display:flex; gap:10px; font-size:0.75rem;">
                                                <span style="color:#60a5fa;"><i class="ri-car-line"></i> 14</span>
                                                <span style="color:#34d399;"><i class="ri-motorbike-line"></i> 16</span>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <!-- Cột phải: Map + Weather & Alerts -->
                        <div class="weather-col">
                            <!-- Bản đồ Giao thông (Cột phải) -->
                            <div class="map-panel">
                                <div class="map-panel-header">
                                    <div class="map-panel-title">
                                        <i class="ri-map-2-line"></i>
                                        Bản đồ Camera
                                        <span id="mapAlertBadge" style="display:none;" class="badge badge-red" style="font-size:0.65rem;">● ALERT</span>
                                    </div>
                                    <div style="display:flex; gap:6px;">
                                        <button class="map-toggle-btn" id="mapFullscreenBtn" onclick="fullscreenMapPanel()" title="Toàn màn hình">
                                            <i class="ri-fullscreen-fill" id="mapFullscreenIcon"></i>
                                            <span>Phóng to</span>
                                        </button>
                                    </div>
                                </div>
                                <div id="trafficMapWrapper" style="position: relative;">
                                    <div id="trafficMap"></div>
                                    <!-- Floating Search Box (Google Maps Style) -->
                                    <div class="map-search-container">
                                        <div class="map-search-box">
                                            <i class="ri-search-line map-search-icon"></i>
                                            <input type="text" id="mapSearchInput" placeholder="Tìm kiếm địa điểm, khu vực..." autocomplete="off">
                                            <button class="map-search-clear hidden" id="mapSearchClear" onclick="clearMapSearch()"><i class="ri-close-line"></i></button>
                                        </div>
                                        <div id="mapSearchSuggestions" class="map-search-suggestions hidden"></div>
                                    </div>
                                </div>
                                <div class="map-legend">
                                    <div class="legend-item">
                                        <div class="legend-dot" style="background:#10b981;"></div>
                                        Thông thoáng
                                    </div>
                                    <div class="legend-item">
                                        <div class="legend-dot" style="background:#f59e0b;"></div>
                                        Đông đúc
                                    </div>
                                    <div class="legend-item">
                                        <div class="legend-dot" style="background:#ef4444;"></div>
                                        Tắc nghẽn
                                    </div>
                                </div>
                            </div>

                            <!-- Weather -->
                            <div class="weather-card">
                                <div class="weather-header">
                                    <div class="weather-title"><i class="ri-sun-cloudy-line"></i> Thời Tiết Hà Nội</div>
                                    <div class="weather-refresh" onclick="refreshWeather(this)"><i class="ri-refresh-line"></i></div>
                                </div>
                                <div class="weather-main">
                                    <div id="weather-temp" class="weather-temp">--°</div>
                                    <div>
                                        <div class="weather-city">Hà Nội</div>
                                        <div id="weather-time" class="weather-time">--:--</div>
                                    </div>
                                </div>
                                <div id="weather-desc" class="weather-desc">Đang tải...</div>
                                <div class="weather-stats">
                                    <div class="stat-box">
                                        <i class="ri-windy-line"></i>
                                        <div id="weather-wind" class="val">--</div>
                                        <div class="lbl">km/h</div>
                                    </div>
                                    <div class="stat-box">
                                        <i class="ri-drop-line" style="color:#60a5fa;"></i>
                                        <div id="weather-humidity" class="val">--%</div>
                                        <div class="lbl">Độ ẩm</div>
                                    </div>
                                    <div class="stat-box">
                                        <i class="ri-eye-line" style="color:#a5b4fc;"></i>
                                        <div id="weather-vis" class="val">--</div>
                                        <div class="lbl">Tầm nhìn</div>
                                    </div>
                                    <div class="stat-box">
                                        <i class="ri-dashboard-3-line" style="color:#fbbf24;"></i>
                                        <div id="weather-pressure" class="val">--</div>
                                        <div class="lbl">hPa</div>
                                    </div>
                                </div>
                            </div>

                            <!-- Forecast -->
                            <div class="forecast-card">
                                <div class="forecast-title"><i class="ri-calendar-event-line"></i> Dự Báo 5 Ngày</div>
                                <div class="forecast-list" id="forecast-list">
                                    <div style="font-size:0.75rem; text-align:center; padding:10px; color:var(--text3);">Đang tải...</div>
                                </div>
                            </div>

                            <!-- Alerts -->
                            <div class="alert-card">
                                <div class="alert-title"><i class="ri-error-warning-fill"></i> Cảnh Báo Giao Thông</div>
                                <div class="alert-item">
                                    <div class="alert-icon" style="background:rgba(239,68,68,0.1);"><i class="ri-car-washing-line" style="color:var(--danger);"></i></div>
                                    <div class="alert-item-text">
                                        <div class="at">Tai nạn liên hoàn</div>
                                        <div class="as">Ngã tư Nguyễn Trãi • Vừa xong</div>
                                    </div>
                                </div>
                                <div class="alert-item">
                                    <div class="alert-icon" style="background:rgba(6,182,212,0.1);"><i class="ri-water-flash-line" style="color:var(--accent);"></i></div>
                                    <div class="alert-item-text">
                                        <div class="at">Đường ngập úng cục bộ</div>
                                        <div class="as">Đường Trần Phú • 15p trước</div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- TAB: KIỂM DUYỆT VI PHẠM (ADMIN ONLY) -->
                <div id="tab-moderation" class="tab-content">
                    <div class="card moderation-panel">
                        <div class="moderation-panel-head">
                            <div class="moderation-heading">
                                <div class="moderation-heading-icon"><i class="ri-shield-check-fill"></i></div>
                                <div>
                                    <h3>Kiểm duyệt vi phạm</h3>
                                    <p>Duyệt các biển số do AI nhận diện để gửi thông báo chính thức và lưu vào hệ thống.</p>
                                </div>
                            </div>
                            <div class="moderation-tools">
                                <div class="moderation-mode-toggle" style="display:flex; gap:6px;">
                                    <button id="moderationPendingBtn" class="btn btn-sm" onclick="setModerationMode('pending')"><i class="ri-shield-check-line"></i> Chờ Duyệt</button>
                                    <button id="moderationMonitorBtn" class="btn btn-ghost btn-sm" onclick="setModerationMode('monitoring')"><i class="ri-radar-line"></i> Theo Dõi</button>
                                </div>
                                <input type="date" id="moderationDatePicker" class="moderation-date" onchange="loadPendingViolations()">
                                <button class="btn btn-ghost btn-sm" onclick="loadPendingViolations()"><i class="ri-refresh-line"></i> Tải lại</button>
                            </div>
                        </div>
                        <div class="moderation-summary">
                            <div class="moderation-mini"><span>Đang chờ</span><strong id="moderationTotalCount">--</strong></div>
                            <div class="moderation-mini"><span>Đã khớp chủ xe</span><strong id="moderationKnownCount">--</strong></div>
                            <div class="moderation-mini"><span>Cần xác minh</span><strong id="moderationUnknownCount">--</strong></div>
                        </div>
                        <div id="pendingViolationsList" class="moderation-list">
                            <p style="text-align:center; color:var(--text3); padding:30px; font-size:0.85rem;">Đang tải dữ liệu...</p>
                        </div>
                    </div>
                </div>

                <!-- TAB: TRA CỨU VI PHẠM -->
                <div id="tab-search" class="tab-content">
                    <div class="card">
                        <div class="card-title"><i class="ri-alert-line" style="color:var(--danger);"></i> Tra cứu vi phạm giao thông</div>
                        <div style="display:flex; gap:10px; margin-bottom:24px;">
                            <div style="flex:1; position:relative;">
                                <i class="ri-search-line" style="position:absolute; left:12px; top:50%; transform:translateY(-50%); color:var(--text3); font-size:1rem;"></i>
                                <input type="text" id="searchPlate" class="input-field" style="margin:0; padding-left:38px; font-size:0.9rem;" placeholder="Nhập biển số xe (VD: 29A-12345)" onkeypress="if(event.key==='Enter') lookupPlate()">
                            </div>
                            <button class="btn" onclick="lookupPlate()"><i class="ri-search-line"></i> Tra cứu</button>
                        </div>
                        <div id="searchResult">
                            <div style="text-align:center; padding:40px; color:var(--text3);">
                                <i class="ri-car-line" style="font-size:2.5rem; display:block; margin-bottom:10px;"></i>
                                Nhập biển số để tra cứu lịch sử vi phạm
                            </div>
                        </div>
                    </div>
                </div>

                <!-- TAB: CHATBOT -->
                <div id="tab-chat" class="tab-content" style="height:calc(100vh - var(--header-h)); overflow:hidden; padding-bottom:0;">
                    <div id="chatGrid" style="display:grid; grid-template-columns:1fr; gap:16px; height:100%;">
                        <div class="card" style="display:flex; flex-direction:column; height:calc(100vh - 100px); margin-bottom:0; min-width:0;">
                            <div class="card-title" style="flex-shrink:0;"><i class="ri-robot-2-line"></i> Trợ lý SmartTraffic AI</div>
                            <div class="chat-container fullscreen" id="chatContainer" style="flex:1; min-height:0;">
                                <div id="chatMessages" class="chat-messages" style="flex:1; overflow-y:auto;">
                                    <div class="msg bot">
                                        <div style="display:flex; align-items:flex-start; justify-content:space-between;">
                                            <div style="flex:1;">Xin chào! Tôi có thể giúp gì cho bạn về thông tin giao thông không?</div>
                                            <button class="btn-ghost" onclick="speakText('Xin chào! Tôi có thể giúp gì cho bạn về thông tin giao thông không?')" title="Đọc tin nhắn" style="padding:2px 6px; margin-left:8px; border-radius:4px; font-size:0.8rem; cursor:pointer; border:none; background:transparent; color:inherit;"><i class="ri-volume-up-line"></i></button>
                                        </div>
                                    </div>
                                </div>
                                <div id="chatImagePreview" class="chat-image-preview hidden">
                                    <img id="chatImagePreviewImg" alt="Anh dinh kem">
                                    <div id="chatImagePreviewName" class="preview-name"></div>
                                    <button type="button" class="preview-remove" onclick="clearChatImage()"><i class="ri-close-line"></i></button>
                                </div>
                                <div class="chat-input" style="flex-shrink:0;">
                                    <div class="chat-attach-wrap">
                                        <input type="file" id="chatImageInput" class="hidden" accept="image/jpeg,image/png,image/webp" onchange="handleChatImageSelect(event)">
                                        <input type="file" id="chatCameraInput" class="hidden" accept="image/*" capture="environment" onchange="handleChatImageSelect(event)">
                                        <button type="button" class="chat-attach-btn" onclick="toggleChatMediaMenu(event)" title="Thêm ảnh"><i class="ri-add-line"></i></button>
                                        <div id="chatMediaMenu" class="chat-media-menu hidden">
                                            <button type="button" onclick="openChatImageSource('album')"><i class="ri-image-line"></i> Chọn từ album</button>
                                            <button type="button" onclick="openChatImageSource('camera')"><i class="ri-camera-line"></i> Mở camera</button>
                                        </div>
                                    </div>
                                    <input type="text" id="chatInput" placeholder="Hỏi tôi về luật giao thông..." onkeypress="if(event.key==='Enter') sendMessage()">
                                    <button type="button" class="btn btn-ghost" id="chatMicBtn" onclick="toggleDictation()" title="Nhập bằng giọng nói" style="padding: 9px; margin-right: 4px; border:none; background:transparent;"><i class="ri-mic-line"></i></button>
                                    <button class="btn" onclick="sendMessage()"><i class="ri-send-plane-fill"></i></button>
                                </div>
                            </div>
                        </div>

                        <!-- Quản lý Tài liệu (Chỉ Admin) -->
                        <div id="knowledgeManager" class="card hidden" style="display:flex; flex-direction:column; height:calc(100vh - 100px); margin-bottom:0; min-width:0;">
                            <div class="card-title" style="flex-shrink:0;"><i class="ri-folder-info-line"></i> Nạp tài liệu kiến thức</div>
                            <div style="border:2px dashed rgba(99,102,241,0.4); padding:22px; border-radius:12px; text-align:center; cursor:pointer; background:rgba(99,102,241,0.05); flex-shrink:0; transition:0.2s;" onclick="document.getElementById('kFileInput').click()" onmouseover="this.style.background='rgba(99,102,241,0.1)'" onmouseout="this.style.background='rgba(99,102,241,0.05)'">
                                <i class="ri-file-upload-line" style="font-size:2.2rem; color:var(--primary); display:block; margin-bottom:8px;"></i>
                                <p style="font-weight:600; color:var(--text2); font-size:0.85rem;">Tải lên tài liệu luật (PDF)</p>
                                <input type="file" id="kFileInput" class="hidden" accept=".pdf" multiple onchange="uploadKnowledgeFiles()">
                            </div>
                            <div id="uploadStatus" style="display:none;"></div>
                            <div id="knowledgeSummaryButtons" style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:14px; flex-shrink:0;">
                                <button class="btn knowledge-summary-btn" data-knowledge-tab="queue" onclick="openKnowledgeModal('queue')">
                                    <i class="ri-loader-4-line spin-icon"></i> &#272;ang n&#7841;p <span id="knowledgeQueueBadge" style="margin-left:4px;">0</span>
                                </button>
                                <button class="btn knowledge-summary-btn" data-knowledge-tab="completed" onclick="openKnowledgeModal('completed')">
                                    <i class="ri-folder-check-line"></i> &#272;&#227; n&#7841;p <span id="knowledgeCompletedBadge" style="margin-left:4px;">0</span>
                                </button>
                            </div>
                            <div id="knowledgeQueueList" style="display:none;"></div>
                            <div id="knowledgeList" style="display:none;"></div>
                        </div>
                    </div>
                </div>

                <!-- TAB: ADMIN -->
                <div id="tab-admin" class="tab-content">
                    <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin-bottom:20px;">
                        <!-- Stat 1 -->
                        <div class="admin-stat-card">
                            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px;">
                                <div class="stat-icon-ring" style="background:rgba(239,68,68,0.12); color:var(--danger);"><i class="ri-file-warning-line"></i></div>
                                <span class="badge badge-red" id="adminViolationBadge">Đang tải</span>
                            </div>
                            <div id="adminTotalViolations" style="font-size:2rem; font-weight:900; color:var(--text); margin-bottom:4px;">--</div>
                            <div style="font-size:0.75rem; color:var(--text3); font-weight:600; text-transform:uppercase; letter-spacing:0.06em;">Tổng số vi phạm</div>
                        </div>
                        <!-- Stat 2 -->
                        <div class="admin-stat-card">
                            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px;">
                                <div class="stat-icon-ring" style="background:rgba(99,102,241,0.12); color:var(--primary);"><i class="ri-camera-lens-line"></i></div>
                                <span class="badge badge-yellow" id="adminCameraBadge">Đang tải</span>
                            </div>
                            <div style="font-size:2rem; font-weight:900; color:var(--text); margin-bottom:4px;"><span id="adminCameraOnline">--</span><span id="adminCameraTotal" style="font-size:1rem; color:var(--text3); font-weight:500;"> / --</span></div>
                            <div style="font-size:0.75rem; color:var(--text3); font-weight:600; text-transform:uppercase; letter-spacing:0.06em;">Camera Online</div>
                        </div>
                        <!-- Stat 3 -->
                        <div class="admin-stat-card">
                            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px;">
                                <div class="stat-icon-ring" style="background:rgba(16,185,129,0.12); color:var(--success);"><i class="ri-user-follow-line"></i></div>
                                <span class="badge badge-green" id="adminUserBadge">Realtime</span>
                            </div>
                            <div id="adminUsersOnline" style="font-size:2rem; font-weight:900; color:var(--text); margin-bottom:4px;">--</div>
                            <div style="font-size:0.75rem; color:var(--text3); font-weight:600; text-transform:uppercase; letter-spacing:0.06em;">Người dùng Online</div>
                        </div>
                    </div>

                    <div style="display:grid; grid-template-columns:2fr 1fr; gap:14px;">
                        <div class="card">
                            <div class="card-title"><i class="ri-server-line"></i> Tài nguyên Máy chủ</div>
                            <div style="display:flex; flex-direction:column; gap:18px;">
                                <div>
                                    <div style="display:flex; justify-content:space-between; margin-bottom:6px; font-size:0.78rem; font-weight:600; color:var(--text2);"><span>CPU Usage</span> <span id="adminCpuLabel" style="color:var(--danger);">--</span></div>
                                    <div class="progress-bar-wrap"><div id="adminCpuBar" class="progress-bar-fill" style="width:0%; background:linear-gradient(90deg, var(--danger), #f87171);"></div></div>
                                </div>
                                <div>
                                    <div style="display:flex; justify-content:space-between; margin-bottom:6px; font-size:0.78rem; font-weight:600; color:var(--text2);"><span>GPU Memory (CUDA)</span> <span id="adminGpuLabel" style="color:var(--primary);">--</span></div>
                                    <div class="progress-bar-wrap"><div id="adminGpuBar" class="progress-bar-fill" style="width:0%; background:linear-gradient(90deg, var(--primary), #818cf8);"></div></div>
                                </div>
                                <div>
                                    <div style="display:flex; justify-content:space-between; margin-bottom:6px; font-size:0.78rem; font-weight:600; color:var(--text2);"><span>RAM Usage</span> <span id="adminRamLabel" style="color:var(--success);">--</span></div>
                                    <div class="progress-bar-wrap"><div id="adminRamBar" class="progress-bar-fill" style="width:0%; background:linear-gradient(90deg, var(--success), #34d399);"></div></div>
                                </div>
                            </div>
                        </div>

                        <div class="card">
                            <div class="card-title"><i class="ri-lock-line"></i> Cấu hình AI nhận diện</div>
                            <p style="color:var(--text3); font-size:0.78rem; line-height:1.5;">Pipeline phương tiện, biển số xe và OCR được cố định để giữ độ ổn định khi vận hành.</p>
                            <div class="ai-config-list">
                                <div class="ai-config-item">
                                    <div class="ai-config-icon" style="background:rgba(99,102,241,0.12); color:var(--primary);"><i class="ri-car-line"></i></div>
                                    <div>
                                        <div class="ai-config-name">Phương tiện</div>
                                        <div class="ai-config-model" id="vehicleModelValue">--</div>
                                    </div>
                                    <div class="ai-config-score" id="yoloConfValue">--</div>
                                </div>
                                <div class="ai-config-item">
                                    <div class="ai-config-icon" style="background:rgba(245,158,11,0.12); color:var(--warning);"><i class="ri-id-card-line"></i></div>
                                    <div>
                                        <div class="ai-config-name">Biển số xe</div>
                                        <div class="ai-config-model" id="plateDetectorValue">--</div>
                                    </div>
                                    <div class="ai-config-score" id="plateDetectorConf">--</div>
                                </div>
                                <div class="ai-config-item">
                                    <div class="ai-config-icon" style="background:rgba(16,185,129,0.12); color:var(--success);"><i class="ri-text"></i></div>
                                    <div>
                                        <div class="ai-config-name">OCR</div>
                                        <div class="ai-config-model" id="ocrModelValue">--</div>
                                    </div>
                                    <div class="ai-config-score" id="ocrConfValue">--</div>
                                </div>
                            </div>
                            <div style="text-align:center; color:var(--text3); font-size:0.75rem; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; margin-top:14px;">Chỉ đọc</div>
                            <div class="badge badge-green" style="display:flex; justify-content:center; margin-top:18px; width:100%;">Đã khóa tinh chỉnh</div>
                        </div>
                    </div>
                </div>

                <!-- ===== TAB: PHÂN TÍCH GIAO THÔNG ===== -->
                <div id="tab-analytics" class="tab-content">
                    <!-- Cảnh báo ùn tắc -->
                    <div id="congestionBanner" class="congestion-banner">
                        <i class="ri-alarm-warning-fill" style="font-size:1.3rem;"></i>
                        <span id="congestionMsg">⚠️ Phát hiện mật độ giao thông cao!</span>
                        <button onclick="document.getElementById('congestionBanner').style.display='none'" style="margin-left:auto; background:rgba(239,68,68,0.2); border:1px solid rgba(239,68,68,0.3); color:#f87171; padding:4px 10px; border-radius:6px; cursor:pointer; font-size:0.75rem; font-family:'Inter',sans-serif;">Bỏ qua</button>
                    </div>

                    <!-- KPI Cards -->
                    <div class="analytics-kpi-grid">
                        <div class="kpi-card metric-card blue">
                            <div class="metric-top">
                                <div class="metric-icon"><i class="ri-roadster-line"></i></div>
                                <span class="kpi-badge badge-gray-kpi" id="kpiLiveStatus">--</span>
                            </div>
                            <div class="metric-body">
                                <div class="kpi-label">Xe qua vạch (30s)</div>
                                <div class="kpi-value" id="kpiLiveCount">--</div>
                                <div class="kpi-sub" id="kpiLiveTime">Chưa có dữ liệu</div>
                            </div>
                        </div>
                        <div class="kpi-card metric-card green">
                            <div class="metric-top">
                                <div class="metric-icon"><i class="ri-bar-chart-2-line"></i></div>
                                <span class="kpi-badge badge-green-kpi">TB</span>
                            </div>
                            <div class="metric-body">
                                <div class="kpi-label">TB xe qua vạch</div>
                                <div class="kpi-value" id="kpiDayAvg">--</div>
                                <div class="kpi-sub">xe / chu kỳ 30s</div>
                            </div>
                        </div>
                        <div class="kpi-card metric-card orange">
                            <div class="metric-top">
                                <div class="metric-icon"><i class="ri-time-line"></i></div>
                                <span class="kpi-badge badge-gray-kpi" id="kpiPredictStatus">--</span>
                            </div>
                            <div class="metric-body">
                                <div class="kpi-label">Dự đoán giờ tới</div>
                                <div class="kpi-value" id="kpiPredict">--</div>
                                <div class="kpi-sub" id="kpiPredictHour">Giờ tiếp theo</div>
                            </div>
                        </div>
                        <div class="kpi-card metric-card red">
                            <div class="metric-top">
                                <div class="metric-icon"><i class="ri-database-2-line"></i></div>
                                <span class="kpi-badge badge-red-kpi">Log</span>
                            </div>
                            <div class="metric-body">
                                <div class="kpi-label">Tổng bản ghi</div>
                                <div class="kpi-value" id="kpiTotalRecords">--</div>
                                <div class="kpi-sub">điểm dữ liệu đã thu</div>
                            </div>
                        </div>
                    </div>

                    <!-- Charts -->
                    <div class="analytics-chart-grid">
                        <div class="chart-card modern-chart">
                            <div class="chart-title">
                                <span><i class="ri-line-chart-line" style="color:var(--primary);"></i> Lưu lượng qua vạch – 24h gần nhất</span>
                                <button class="refresh-btn" onclick="loadAnalyticsData()"><i class="ri-refresh-line"></i> Làm mới</button>
                            </div>
                            <div class="traffic-line-shell">
                                <canvas id="lineChart"></canvas>
                            </div>
                        </div>
                        <div class="chart-card modern-chart">
                            <div class="chart-title"><span><i class="ri-pie-chart-line" style="color:var(--warning);"></i> Phân loại phương tiện</span></div>
                            <div class="vehicle-donut-shell">
                                <canvas id="pieChart"></canvas>
                                <div class="donut-center">
                                    <strong id="vehicleDonutTotal">--</strong>
                                    <span>phương tiện</span>
                                </div>
                            </div>
                            <div id="vehicleLegend" class="vehicle-legend"></div>
                            <div id="pieNoData" style="text-align:center; color:var(--text3); padding:30px 0; font-size:0.85rem; display:none;">Chưa có đủ dữ liệu</div>
                        </div>
                    </div>

                    <!-- Bottom charts -->
                    <div class="analytics-bottom-grid">
                        <div class="chart-card modern-chart">
                            <div class="chart-title"><span><i class="ri-bar-chart-box-line" style="color:var(--success);"></i> Pattern lưu lượng theo giờ</span></div>
                            <canvas id="barChart"></canvas>
                        </div>
                        <div class="chart-card modern-chart">
                            <div class="chart-title"><span><i class="ri-table-line" style="color:#8b5cf6;"></i> 10 bản ghi gần nhất</span></div>
                            <div style="overflow-x:auto;">
                                <table class="records-table modern-table">
                                    <thead>
                                        <tr>
                                            <th>Thời gian</th>
                                            <th>Xe qua vạch</th>
                                            <th>Trạng thái lưu lượng</th>
                                        </tr>
                                    </thead>
                                    <tbody id="recordsTableBody">
                                        <tr><td colspan="3" style="text-align:center; color:var(--text3); padding:20px;">Chưa có dữ liệu</td></tr>
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                </div>
                <!-- ===== END TAB ANALYTICS ===== -->

            </main>
        </div>

        <!-- Camera Modal -->
        <div id="cameraModal" class="cam-modal-overlay" onclick="closeCameraModalOnBg(event)">
            <div class="cam-modal-box">
                <div class="cam-modal-header">
                    <div class="cam-title">
                        <i class="ri-live-line" style="color:var(--danger);"></i>
                        <span id="modalCamName">Camera</span>
                        <span id="modalCamClock" style="font-size:0.72rem; color:var(--text3); font-weight:400;"></span>
                    </div>
                    <div class="cam-actions">
                        <button class="cam-btn cam-btn-settings" onclick="toggleSettings()"><i class="ri-settings-4-line"></i> Cài đặt</button>
                        <button class="cam-btn cam-btn-snap"    onclick="snapshotCamera()"><i class="ri-camera-line"></i> Snapshot</button>
                        <button class="cam-btn" onclick="openGoogleMapForCamera()"><i class="ri-map-pin-line"></i> Xem trên Bản đồ</button>
                        <button class="cam-btn cam-btn-fullscr" onclick="fullscreenCamera()"><i class="ri-fullscreen-line"></i> Toàn màn hình</button>
                        <button class="cam-btn cam-btn-close"   onclick="closeCameraModal()"><i class="ri-close-line"></i> Đóng</button>
                    </div>
                </div>
                <div class="cam-modal-body">
                    <div class="cam-left-col">
                        <div class="cam-modal-video-wrap" id="camVideoWrap">
                            <video id="modalVideo" autoplay loop muted playsinline></video>
                            <img id="modalStream" style="display:none; width:100%; height:100%; object-fit:contain; border-radius:12px;" />
                            <canvas id="overlayCanvas" style="position:absolute; top:0; left:0; width:100%; height:100%; object-fit:contain; pointer-events:none; z-index:10;"></canvas>
                            <div class="cam-hud">
                                <div class="cam-hud-top">
                                    <div class="cam-hud-rec"><span>●</span> REC</div>
                                    <div class="cam-hud-fps">AI DETECT: ON</div>
                                </div>
                                <div class="cam-hud-bottom">
                                    <div class="cam-hud-clock" id="camHudClock">--:--:--</div>
                                </div>
                            </div>

                            <!-- Settings panel -->
                            <div class="cam-settings-panel" id="settingsPanel">
                                <div class="cam-settings-inner">
                                    <h4>Cài Đặt Camera</h4>
                                    <button onclick="downloadCSV()" class="btn btn-ghost btn-sm" style="width:100%; margin-bottom:12px; border:1px solid rgba(255,255,255,0.1);"><i class="ri-file-download-line"></i> Tải CSV Sự Cố</button>

                                    <div class="cam-setting-item">
                                        <span>Nhận diện AI</span>
                                        <label class="toggle-sw"><input type="checkbox" checked onchange="toggleDetection(this)"><span class="slider"></span></label>
                                    </div>
                                    <div class="cam-setting-item">
                                        <span>Hiển thị HUD</span>
                                        <label class="toggle-sw"><input type="checkbox" checked onchange="toggleHUD(this)"><span class="slider"></span></label>
                                    </div>
                                    <div class="cam-setting-item">
                                        <span>Ghi lại vi phạm</span>
                                        <label class="toggle-sw"><input type="checkbox" checked onchange="toggleRecording(this)"><span class="slider"></span></label>
                                    </div>
                                    <div class="cam-setting-item">
                                        <span>Bounding Box</span>
                                        <label class="toggle-sw"><input type="checkbox" checked onchange="toggleBoundingBox(this)"><span class="slider"></span></label>
                                    </div>
                                    <div class="cam-setting-item">
                                        <span>Hiển thị đường line</span>
                                        <label class="toggle-sw"><input type="checkbox" checked onchange="toggleShowLines(this)"><span class="slider"></span></label>
                                    </div>
                                    <button class="cam-draw-btn" id="drawLineBtn" onclick="toggleDrawMode()">
                                        <i class="ri-layout-line"></i> Vẽ Line
                                    </button>

                                </div>
                            </div>
                        </div>
                        <div class="cam-stats-bar">
                            <div class="cam-traffic-light-zone">
                                <div class="cam-traffic-lights">
                                    <div class="tl-dot left-arrow arrow" id="tlLeft"></div>
                                    <div class="tl-dot red"    id="tlRed"></div>
                                    <div class="tl-dot yellow" id="tlYellow"></div>
                                    <div class="tl-dot green on" id="tlGreen"></div>
                                    <div class="tl-dot right-arrow arrow" id="tlRight"></div>
                                </div>
                                <div class="cam-tl-label" id="tlLabel">Đèn Xanh – Đi thẳng</div>
                            </div>
                            <div class="cam-vehicle-counts">
                                <div class="cam-veh-label">Phương tiện</div>
                                <div class="cam-veh-grid">
                                    <div class="cam-veh-item"><div class="cam-veh-icon">🚗</div><div class="cam-veh-count" id="vehCar">0</div><div class="cam-veh-name">Ô tô</div></div>
                                    <div class="cam-veh-item"><div class="cam-veh-icon">🏍</div><div class="cam-veh-count" id="vehMoto">0</div><div class="cam-veh-name">Xe máy</div></div>
                                    <div class="cam-veh-item"><div class="cam-veh-icon">🚛</div><div class="cam-veh-count" id="vehTruck">0</div><div class="cam-veh-name">Xe tải</div></div>
                                    <div class="cam-veh-item"><div class="cam-veh-icon">🚌</div><div class="cam-veh-count" id="vehBus">0</div><div class="cam-veh-name">Xe buýt</div></div>
                                    <div class="cam-veh-item"><div class="cam-veh-icon">🚲</div><div class="cam-veh-count" id="vehBike">0</div><div class="cam-veh-name">Xe đạp</div></div>
                                </div>
                            </div>
                        </div>
                    </div>
                    <!-- Cột phải vi phạm -->
                    <div class="cam-violation-col">
                        <div class="cam-violation-header">
                            <div class="cam-violation-title"><i class="ri-alert-fill" style="color:var(--danger);"></i> Vi phạm phát hiện</div>
                            <div class="cam-violation-count" id="violCount">0</div>
                        </div>
                        <div class="cam-violation-list" id="violationList">
                            <div class="cam-violation-empty" id="violEmpty">
                                <i class="ri-shield-check-line" style="font-size:2.5rem; color:var(--text3);"></i>
                                <span>Chưa phát hiện vi phạm</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <script>
            let currentUser = null;
            let authToken = "";
            let currentCameraId = null;
            let _lastVehiclePanelRender = 0;
            let _lastVehiclePanelSignature = "";
            let _displayedViolationKeys = new Set();
            const _cameraViolationCache = {};
            const _cameraViolationCacheLimit = 30;

            // --- Xử lý Ghi nhớ đăng nhập và Bật/Tắt mật khẩu ---
            window.addEventListener('DOMContentLoaded', () => {
                // Tải cài đặt Dark Mode
                if (localStorage.getItem('smart_traffic_darkmode') === 'true') {
                    document.body.classList.add('dark-mode');
                }

                // Tải lại phiên đăng nhập từ sessionStorage (nếu có)
                const savedSession = sessionStorage.getItem('smart_traffic_session');
                if (savedSession) {
                    const sessionData = JSON.parse(savedSession);
                    currentUser = sessionData.user;
                    authToken = sessionData.token;
                    
                    // Hiển thị Dashboard ngay
                    document.getElementById('loginOverlay').classList.add('hidden');
                    document.getElementById('userFullName').innerText = currentUser.full_name;
                    document.getElementById('userRole').innerText = currentUser.role.toUpperCase();
                    if (currentUser.role === 'admin') {
                        document.getElementById('adminTab').classList.remove('hidden');
                        document.getElementById('moderationNav').classList.remove('hidden');
                        document.getElementById('knowledgeManager').classList.remove('hidden');
                        document.getElementById('chatGrid').style.gridTemplateColumns = '7fr 3fr';
                        refreshKnowledgeList();
                    } else {
                        document.getElementById('chatGrid').style.gridTemplateColumns = '1fr';
                        document.getElementById('chatContainer').classList.add('fullscreen');
                    }
                    initWebSocket(currentUser.username); // Kết nối WebSocket
                    loadChatHistory(); // Load chat history
                }

                // Tải lại thông tin từ localStorage nếu đã chọn "Ghi nhớ đăng nhập" trước đó
                const savedUser = localStorage.getItem('remembered_user');
                const savedPass = localStorage.getItem('remembered_pass');
                if (savedUser && savedPass) {
                    document.getElementById('username').value = savedUser;
                    document.getElementById('password').value = savedPass;
                    document.getElementById('rememberMe').checked = true;
                }
                
                const toggleBtn = document.getElementById('togglePassword');
                const passInput = document.getElementById('password');
                toggleBtn.addEventListener('click', () => {
                    const type = passInput.getAttribute('type') === 'password' ? 'text' : 'password';
                    passInput.setAttribute('type', type);
                    toggleBtn.classList.toggle('ri-eye-line');
                    toggleBtn.classList.toggle('ri-eye-off-line');
                });
            });

            // --- Cập nhật thời tiết ---
            function refreshWeather(btn) {
                const icon = btn.querySelector('i');
                icon.style.transition = 'transform 0.5s ease';
                icon.style.transform = 'rotate(360deg)';
                setTimeout(() => {
                    icon.style.transition = 'none';
                    icon.style.transform = 'rotate(0deg)';
                    alert('Đã cập nhật dữ liệu thời tiết mới nhất!'); 
                }, 500);
            }

            // --- Chuyển đổi giữa Đăng nhập / Đăng ký / Quên mật khẩu ---
            function toggleAuth(type) {
                const loginForm = document.getElementById('loginForm');
                const regForm = document.getElementById('registerForm');
                const forgotForm = document.getElementById('forgotForm');

                if (!loginForm || !regForm || !forgotForm) return;

                loginForm.classList.add('hidden');
                regForm.classList.add('hidden');
                forgotForm.classList.add('hidden');

                if (type === 'register') {
                    regForm.classList.remove('hidden');
                } else if (type === 'forgot') {
                    forgotForm.classList.remove('hidden');
                } else {
                    loginForm.classList.remove('hidden');
                }
            }

            // --- Chuyển đổi Phương thức đăng nhập: Mật khẩu / QR ---
            let qrInterval = null;
            let qrTimeLeft = 179; // 02:59

            function toggleLoginMethod(method) {
                const tabPass = document.getElementById('tabMethodPassword');
                const tabQr = document.getElementById('tabMethodQr');
                const contentPass = document.getElementById('loginMethodPassword');
                const contentQr = document.getElementById('loginMethodQr');

                if(method === 'qr') {
                    // Cập nhật giao diện tab
                    tabPass.style.color = '#64748b';
                    tabPass.style.fontWeight = '500';
                    tabPass.style.borderBottom = '2px solid transparent';
                    
                    tabQr.style.color = '#0263f7';
                    tabQr.style.fontWeight = '600';
                    tabQr.style.borderBottom = '2px solid #0263f7';

                    // Chuyển đổi nội dung
                    contentPass.classList.add('hidden');
                    contentQr.classList.remove('hidden');

                    // Khởi động đếm ngược
                    if (!qrInterval) {
                        qrTimeLeft = 179;
                        const qrTimerEl = document.getElementById('qrTimer');
                        if (qrTimerEl) qrTimerEl.innerText = '02:59';
                        
                        qrInterval = setInterval(() => {
                            qrTimeLeft--;
                            if (qrTimeLeft < 0) {
                                clearInterval(qrInterval);
                                qrInterval = null;
                                if (qrTimerEl) qrTimerEl.innerText = '00:00';
                            } else {
                                const m = Math.floor(qrTimeLeft / 60).toString().padStart(2, '0');
                                const s = (qrTimeLeft % 60).toString().padStart(2, '0');
                                if (qrTimerEl) qrTimerEl.innerText = `${m}:${s}`;
                            }
                        }, 1000);
                    }
                } else {
                    // Cập nhật giao diện tab
                    tabQr.style.color = '#64748b';
                    tabQr.style.fontWeight = '500';
                    tabQr.style.borderBottom = '2px solid transparent';
                    
                    tabPass.style.color = '#0263f7';
                    tabPass.style.fontWeight = '600';
                    tabPass.style.borderBottom = '2px solid #0263f7';

                    // Chuyển đổi nội dung
                    contentQr.classList.add('hidden');
                    contentPass.classList.remove('hidden');

                    // Dừng đếm ngược
                    if (qrInterval) {
                        clearInterval(qrInterval);
                        qrInterval = null;
                    }
                }
            }

            // ==========================================
            // WEBSOCKET - THÔNG BÁO THỜI GIAN THỰC
            // ==========================================
            let ws = null;
            function initWebSocket(username) {
                if (ws) ws.close();
                const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
                ws = new WebSocket(`${protocol}//${location.host}/ws/${username}`);

                ws.onmessage = (event) => {
                    _handleWSMessage(event);
                    return;
                    const data = JSON.parse(event.data);
                    if (data.type === 'tracking_update') {
                        updateLiveCounter(data);
                    } else if (data.type === 'violation') {
                        // Hiển thị Toast
                        showToast(data.plate, data.message, data.time);
                        // Cập nhật cượng chuông thông báo
                        checkNotifications();
                    }
                };
                ws.onclose = () => {
                    // Tự động kết nối lại sau 5 giây
                    setTimeout(() => { if (currentUser) initWebSocket(currentUser.username); }, 5000);
                };
            }

            
let _audioCtx = null;
let _alertSoundEnabled = true;

function playAlertBeep(type) {
    if (!_alertSoundEnabled) return;
    try {
        if (!_audioCtx) _audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (_audioCtx.state === 'suspended') _audioCtx.resume();
        
        function beep(freq, startTime, duration, vol) {
            const osc = _audioCtx.createOscillator();
            const gain = _audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(freq, startTime);
            gain.gain.setValueAtTime(vol || 0.3, startTime);
            gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration);
            osc.connect(gain); gain.connect(_audioCtx.destination);
            osc.start(startTime); osc.stop(startTime + duration);
        }

        const t = _audioCtx.currentTime;
        if (type === 'wrong_way') {
            // 3 nhịp mạnh, tăng dần — ngược chiều
            beep(660, t,       0.12, 0.35);
            beep(880, t + 0.18, 0.12, 0.35);
            beep(1100, t + 0.36, 0.25, 0.4);
        } else if (type === 'congestion') {
            // 1 nhịp dài vàng — ùn tắc
            beep(520, t, 0.4, 0.2);
        } else {
            // Mặc định: vượt đèn đỏ — 2 nhịp nhanh
            beep(880,  t,       0.14, 0.3);
            beep(1100, t + 0.2, 0.28, 0.35);
        }
    } catch (e) {
        console.warn("Audio autoplay prevented", e);
    }
}

function _handleWSMessage(event) {
    let data;
    try { data = JSON.parse(event.data); } catch (err) { return; }
    if (data.type === 'tracking_update') {
        updateLiveCounter(data);
        _updateGridCardCounters(data.camera_id, data);
        if (currentCameraId && data.camera_id === currentCameraId) {
            _updateModalCounters(data);
            _updateTrafficLightDisplay(data);
        }
    } else if (data.type === 'detected_violation') {
        const isWrongWay = (data.violation || '').toLowerCase().includes('ngược chiều');
        playAlertBeep(isWrongWay ? 'wrong_way' : 'red_light');
        _addViolationToModal(data);
    } else if (data.type === 'violation') {
        const isWrongWay = (data.violation || data.message || '').toLowerCase().includes('ngược chiều');
        playAlertBeep(isWrongWay ? 'wrong_way' : 'red_light');
        checkNotifications();
    } else if (data.type === 'congestion') {
        // Không hiện thông báo hay âm thanh cho ùn tắc nữa
    }
}

function _updateGridCardCounters(camId, data) {
    const card = document.querySelector(`[data-cam-id="${camId}"]`);
    if (!card) return;
    const carEl = card.querySelector('[class*="ri-car-line"]')?.parentElement;
    const motoEl = card.querySelector('[class*="ri-motorbike-line"]')?.parentElement;
    if (carEl) carEl.innerHTML = `<i class="ri-car-line"></i> ${_vehicleClassCount(data.by_class, ['Ô tô', 'car'])}`;
    if (motoEl) motoEl.innerHTML = `<i class="ri-motorbike-line"></i> ${_vehicleClassCount(data.by_class, ['Xe máy', 'Xe mô tô', 'motorcycle', 'motorbike'])}`;
}

function _updateModalCounters(data) {
    const el = id => document.getElementById(id);
    if (el('vehCar')) el('vehCar').textContent = _vehicleClassCount(data.by_class, ['Ô tô', 'car']);
    if (el('vehMoto')) el('vehMoto').textContent = _vehicleClassCount(data.by_class, ['Xe máy', 'Xe mô tô', 'motorcycle', 'motorbike']);
    if (el('vehTruck')) el('vehTruck').textContent = _vehicleClassCount(data.by_class, ['Xe tải', 'truck']);
    if (el('vehBus')) el('vehBus').textContent = _vehicleClassCount(data.by_class, ['Xe buýt', 'Xe bus', 'bus']);
    if (el('vehBike')) el('vehBike').textContent = _vehicleClassCount(data.by_class, ['Xe đạp', 'bicycle']);
}

function _updateTrafficLightDisplay(data) {
    const signal = data.signal;
    ['Red', 'Yellow', 'Green'].forEach(name => {
        const dot = document.getElementById('tl' + name);
        if (dot) dot.classList.remove('on');
    });
    const normalized = String(signal || '').toUpperCase();
    if (normalized === 'RED') document.getElementById('tlRed')?.classList.add('on');
    if (normalized === 'YELLOW') document.getElementById('tlYellow')?.classList.add('on');
    if (normalized === 'GREEN') document.getElementById('tlGreen')?.classList.add('on');
    
    const tlLeft = document.getElementById('tlLeft');
    const tlRight = document.getElementById('tlRight');
    if (tlLeft) data.left_arrow_on ? tlLeft.classList.add('on') : tlLeft.classList.remove('on');
    if (tlRight) data.right_arrow_on ? tlRight.classList.add('on') : tlRight.classList.remove('on');

    const labels = { RED: 'Đèn đỏ - Dừng', YELLOW: 'Đèn vàng - Chú ý', GREEN: 'Đèn xanh - Đi thẳng' };
    const label = document.getElementById('tlLabel');
    if (label) label.textContent = labels[normalized] || 'Chưa xác định tín hiệu';
}

function _addViolationToModal(data) {
    const camId = data.camera_id || currentCameraId || 'unknown';
    const key = data.id || `${camId}:${data.plate || 'UNKNOWN'}:${data.time || data.timestamp || ''}`;
    const item = {
        key,
        plate: data.plate || 'UNKNOWN',
        violation: data.violation || data.message || 'Vượt đèn đỏ',
        time: data.time || data.timestamp || '',
        fullImage: data.full_image || '',
        plateImage: data.plate_image || '',
    };
    _rememberViolationCard(camId, item);
    if (!currentCameraId || camId !== currentCameraId) return;
    addViolationCard(item.plate, item.violation, item.time, item.fullImage, item.plateImage, item.key, false);
}

function _getViolationCache(camId) {
    return _cameraViolationCache[camId || 'unknown'] || [];
}

function _rememberViolationCard(camId, item) {
    const key = camId || 'unknown';
    if (!_cameraViolationCache[key]) _cameraViolationCache[key] = [];
    const list = _cameraViolationCache[key];
    if (list.some(existing => existing.key === item.key)) return;
    list.unshift(item);
    if (list.length > _cameraViolationCacheLimit) list.length = _cameraViolationCacheLimit;
}

function _renderViolationCache(camId) {
    const listEl = document.getElementById('violationList');
    const countEl = document.getElementById('violCount');
    if (!listEl || !countEl) return;
    _displayedViolationKeys.clear();
    _violationCount = 0;
    countEl.textContent = '0';
    listEl.innerHTML = '<div class="cam-violation-empty" id="violEmpty"><i class="ri-shield-check-line" style="font-size:2rem;"></i><span>Chưa phát hiện vi phạm</span></div>';
    const cached = _getViolationCache(camId).slice().reverse();
    cached.forEach(item => {
        addViolationCard(item.plate, item.violation, item.time, item.fullImage, item.plateImage, item.key, false);
    });
}

function _vehicleClassLabel(value) {
    const labels = {
        car: 'Ô tô',
        motorcycle: 'Xe máy',
        motorbike: 'Xe máy',
        truck: 'Xe tải',
        bus: 'Xe buýt',
        bicycle: 'Xe đạp',
        'Xe bus': 'Xe buýt'
    };
    return labels[value] || value || 'Phương tiện';
}

function _vehicleClassCount(byClass, names) {
    const source = byClass || {};
    return names.reduce((total, name) => total + Number(source[name] || 0), 0);
}

function _escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function _formatTrackingTime(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function _updateVehicleStatusPanel(data) {
    const now = Date.now();
    const list = document.getElementById('violationList');
    const countEl = document.getElementById('violCount');
    if (!list || !countEl) return;
    if (currentCameraId && _getViolationCache(currentCameraId).length) {
        if (!list.querySelector('.cam-viol-card')) _renderViolationCache(currentCameraId);
        return;
    }

    const vehicles = (Array.isArray(data.vehicles) ? data.vehicles : [])
        .slice()
        .sort((a, b) => {
            const av = a.result === 'violation' ? 0 : 1;
            const bv = b.result === 'violation' ? 0 : 1;
            if (av !== bv) return av - bv;
            return Number(a.track_id || 0) - Number(b.track_id || 0);
        });
    const violationCount = vehicles.filter(vehicle => vehicle.result === 'violation').length;
    countEl.textContent = String(violationCount);
    const visibleVehicles = vehicles.filter(vehicle => vehicle.result === 'violation');

    const signature = visibleVehicles
        .map(vehicle => `${vehicle.track_id}:${vehicle.plate || ''}:${vehicle.vehicle_class || ''}:${vehicle.result || ''}`)
        .join('|');
    if (signature === _lastVehiclePanelSignature && now - _lastVehiclePanelRender < 2000) return;
    _lastVehiclePanelSignature = signature;
    _lastVehiclePanelRender = now;

    if (!visibleVehicles.length) {
        list.innerHTML = '<div class="cam-violation-empty" id="violEmpty"><i class="ri-shield-check-line" style="font-size:2rem;"></i><span>Chưa phát hiện vi phạm</span></div>';
        return;
    }

    const timeText = _formatTrackingTime(data.timestamp);
    list.innerHTML = visibleVehicles.map(vehicle => {
        const isViol = vehicle.result === 'violation';
        const plate = _escapeHtml(vehicle.plate || 'UNKNOWN');
        const label = _escapeHtml(vehicle.label || (isViol ? 'Vi phạm' : 'Không vi phạm'));
        const classLabel = _escapeHtml(_vehicleClassLabel(vehicle.vehicle_class));
        const icon = isViol ? 'ri-error-warning-line' : 'ri-shield-check-line';
        return `
            <div class="cam-viol-card">
                <div class="cam-viol-body">
                    <div class="cam-viol-left">
                        <div class="cam-viol-col-header">Biển số</div>
                        <div class="cam-viol-plate-box"><i class="ri-licence-plate-line"></i></div>
                        <div class="cam-viol-plate-text">${plate}</div>
                    </div>
                    <div class="cam-viol-right">
                        <div class="cam-viol-col-header">${classLabel}</div>
                        <div class="cam-viol-badge-box ${isViol ? '' : 'ok'}"><i class="${icon}"></i> ${label}</div>
                        <div class="cam-viol-time-box">${timeText}</div>
                    </div>
                </div>
            </div>
        `;
    }).join('');
}

function updateLiveCounter(data) {
    const el = (id) => document.getElementById(id);
    if (el('kpiLiveCount')) el('kpiLiveCount').textContent = data.total_in_frame || 0;
    if (el('kpiLiveStatus')) el('kpiLiveStatus').textContent = data.status || '--';
    if (el('kpiLiveTime')) el('kpiLiveTime').textContent = data.timestamp || '';
    
    // Nút cấu hình camera chỉ hiển thị cho Admin
    if (currentUser && currentUser.role === 'admin' && el('btnCameraConfig')) {
        el('btnCameraConfig').style.display = 'inline-block';
    }
}



function showToast(plate, message, time) {
    showSmartToast(plate, message, time, 'info');
}

function showSmartToast(plate, message, time, type) {
    const TOAST_CONFIG = {
        'red_light':  { cls: 'red-light',  icon: '🚨', label: 'VI PHẠM ĐÈN ĐỎ',   color: '#ef4444' },
        'wrong_way':  { cls: 'wrong-way',  icon: '⬅️',  label: 'ĐI NGƯỢC CHIỀU',  color: '#f97316' },
        'congestion': { cls: 'congestion', icon: '🚦', label: 'ÙN TẮC GIAO THÔNG', color: '#f59e0b' },
        'info':       { cls: 'info',       icon: 'ℹ️',  label: 'THÔNG BÁO',        color: '#6366f1' },
    };
    const cfg = TOAST_CONFIG[type] || TOAST_CONFIG['info'];

    // Remove old toasts of same type if > 3
    const existing = document.querySelectorAll(`.toast-popup.${cfg.cls}`);
    if (existing.length >= 2) existing[0].remove();

    const toast = document.createElement('div');
    toast.className = `toast-popup ${cfg.cls}`;
    toast.innerHTML = `
        <div class="toast-icon">${cfg.icon}</div>
        <div class="toast-body">
            <div class="toast-label" style="color:${cfg.color};">${cfg.label}</div>
            <div class="toast-message">${message || 'Phát hiện vi phạm'}</div>
            ${time ? `<div class="toast-time">${time}</div>` : ''}
        </div>
        <button class="toast-close" onclick="this.closest('.toast-popup').remove()">×</button>
    `;
    // Stack below previous toasts
    const existing2 = document.querySelectorAll('.toast-popup');
    let topOffset = 80;
    existing2.forEach(t => { topOffset += t.offsetHeight + 10; });
    toast.style.top = topOffset + 'px';
    document.body.appendChild(toast);

    // Auto-dismiss
    setTimeout(() => {
        toast.style.animation = 'toastSlideOut 0.35s ease forwards';
        setTimeout(() => toast.remove(), 350);
    }, 9000);

    // Click to dismiss
    toast.addEventListener('click', () => {
        toast.style.animation = 'toastSlideOut 0.35s ease forwards';
        setTimeout(() => toast.remove(), 350);
    });
}

function toggleMapPanel() {
    const mapEl = document.getElementById('trafficMap');
    const icon = document.getElementById('mapToggleIcon');
    const text = document.getElementById('mapToggleText');
    if (!mapEl) return;
    const collapsed = mapEl.classList.toggle('collapsed');
    icon.className = collapsed ? 'ri-add-line' : 'ri-subtract-line';
    text.textContent = collapsed ? 'Mở rộng' : 'Thu nhỏ';
    if (!collapsed && window.trafficMap) {
        setTimeout(() => window.trafficMap.invalidateSize(), 370);
    }
}

let _mapOriginalParent = null;
let _mapOriginalNextSibling = null;

function fullscreenMapPanel() {
    const panel = document.querySelector('.map-panel');
    const icon = document.getElementById('mapFullscreenIcon');
    const btnSpan = document.querySelector('#mapFullscreenBtn span');
    if (!panel) return;
    
    const isFs = panel.classList.toggle('is-fullscreen');
    icon.className = isFs ? 'ri-fullscreen-exit-fill' : 'ri-fullscreen-fill';
    if(btnSpan) btnSpan.textContent = isFs ? 'Thu lại' : 'Phóng to';
    
    if (isFs) {
        document.body.classList.add('map-fs-active');
        document.body.style.overflow = 'hidden';
    } else {
        document.body.classList.remove('map-fs-active');
        document.body.style.overflow = '';
    }
    
    if (window.trafficMap) {
        setTimeout(() => window.trafficMap.invalidateSize(), 300);
    }
}

            // --- Quản lý Tab ---
            const commandActions = [
                { id: 'home', icon: 'ri-dashboard-3-line', title: 'Trang chủ điều hành', desc: 'Mở bảng điều khiển camera và tổng quan', run: () => switchTab('home') },
                { id: 'chat', icon: 'ri-robot-2-line', title: 'Trợ lý AI', desc: 'Hỏi luật giao thông, gửi ảnh biển báo, tra cứu tài liệu', run: () => switchTab('chat') },
                { id: 'analytics', icon: 'ri-line-chart-line', title: 'Phân tích giao thông', desc: 'KPI, mật độ, xu hướng và cảnh báo ùn tắc', run: () => switchTab('analytics') },
                { id: 'search', icon: 'ri-search-eye-line', title: 'Tra cứu vi phạm', desc: 'Kiểm tra biển số và lịch sử vi phạm', run: () => switchTab('search') },
                { id: 'moderation', icon: 'ri-shield-check-line', title: 'Kiểm duyệt vi phạm', desc: 'Dành cho admin xử lý vi phạm đang chờ', adminOnly: true, run: () => switchTab('moderation') },
                { id: 'admin', icon: 'ri-settings-4-line', title: 'Quản trị hệ thống', desc: 'Tài nguyên máy chủ, cấu hình và tác vụ admin', adminOnly: true, run: () => switchTab('admin') },
                { id: 'profile', icon: 'ri-user-3-line', title: 'Hồ sơ của tôi', desc: 'Xem thông tin tài khoản đăng nhập', run: () => showProfileModal() },
                { id: 'settings', icon: 'ri-equalizer-line', title: 'Cài đặt giao diện', desc: 'Dark mode và tùy chọn thông báo', run: () => showSettingsModal() },
            ];
            let commandSelectedIndex = 0;
            let commandVisibleItems = [];

            function isAdminUser() {
                return currentUser && currentUser.role === 'admin';
            }

            function openAdminArea() {
                if (!isAdminUser()) {
                    alert('Khu vực này chỉ dành cho quản trị viên.');
                    return;
                }
                switchTab('admin');
            }

            function openCommandPalette() {
                const palette = document.getElementById('commandPalette');
                const input = document.getElementById('commandInput');
                if (!palette || !input) return;
                palette.classList.add('active');
                input.value = '';
                commandSelectedIndex = 0;
                renderCommandPalette();
                setTimeout(() => input.focus(), 30);
            }

            function closeCommandPalette() {
                const palette = document.getElementById('commandPalette');
                if (palette) palette.classList.remove('active');
            }

            function renderCommandPalette() {
                const input = document.getElementById('commandInput');
                const list = document.getElementById('commandList');
                if (!input || !list) return;
                const keyword = input.value.trim().toLowerCase();
                commandVisibleItems = commandActions.filter(item => {
                    if (item.adminOnly && !isAdminUser()) return false;
                    const haystack = `${item.title} ${item.desc} ${item.id}`.toLowerCase();
                    return !keyword || haystack.includes(keyword);
                });
                if (commandSelectedIndex >= commandVisibleItems.length) commandSelectedIndex = 0;
                list.innerHTML = commandVisibleItems.length ? commandVisibleItems.map((item, index) => `
                    <div class="command-item ${index === commandSelectedIndex ? 'active' : ''}" onclick="runCommandAction(${index})">
                        <div class="command-icon"><i class="${item.icon}"></i></div>
                        <div style="flex:1; min-width:0;">
                            <div class="command-title">${item.title}</div>
                            <div class="command-desc">${item.desc}</div>
                        </div>
                        <span class="kbd">Enter</span>
                    </div>
                `).join('') : `
                    <div style="padding:28px; text-align:center; color:var(--text3);">
                        <i class="ri-search-eye-line" style="font-size:2rem; display:block; margin-bottom:8px;"></i>
                        Không tìm thấy chức năng phù hợp.
                    </div>
                `;
            }

            function runCommandAction(index) {
                const item = commandVisibleItems[index];
                if (!item) return;
                closeCommandPalette();
                item.run();
            }

            function handleCommandKey(event) {
                if (event.key === 'Escape') {
                    closeCommandPalette();
                    return;
                }
                if (event.key === 'ArrowDown') {
                    event.preventDefault();
                    commandSelectedIndex = Math.min(commandSelectedIndex + 1, Math.max(commandVisibleItems.length - 1, 0));
                    renderCommandPalette();
                    return;
                }
                if (event.key === 'ArrowUp') {
                    event.preventDefault();
                    commandSelectedIndex = Math.max(commandSelectedIndex - 1, 0);
                    renderCommandPalette();
                    return;
                }
                if (event.key === 'Enter') {
                    event.preventDefault();
                    runCommandAction(commandSelectedIndex);
                }
            }

            document.addEventListener('keydown', (event) => {
                if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
                    event.preventDefault();
                    openCommandPalette();
                }
                if (event.key === 'Escape') closeCommandPalette();
            });

            function switchTab(tabId, el) {
                if ((tabId === 'admin' || tabId === 'moderation') && !isAdminUser()) {
                    alert('Bạn không có quyền truy cập khu vực quản trị.');
                    return;
                }
                document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
                
                const targetTab = document.getElementById('tab-' + tabId);
                if (targetTab) targetTab.classList.add('active');
                
                // Active menu item
                if (el) {
                    el.classList.add('active');
                } else {
                    const navMatch = Array.from(document.querySelectorAll('.nav-item')).find(item => {
                        const action = item.getAttribute('onclick') || '';
                        return action.includes(`switchTab('${tabId}'`) || action.includes(`switchTab("${tabId}"`);
                    });
                    if (navMatch) navMatch.classList.add('active');
                }
                
                const titles = { 
                    'home': 'Bảng điều khiển', 
                    'search': 'Tra cứu vi phạm', 
                    'chat': 'Trợ lý AI', 
                    'analytics': 'Phân tích giao thông',
                    'admin': 'Cài đặt hệ thống',
                    'moderation': 'Kiểm duyệt vi phạm'
                };
                document.getElementById('pageTitle').innerText = titles[tabId] || 'Hệ thống';
                if (document.getElementById('pageTitle2')) document.getElementById('pageTitle2').innerText = titles[tabId] || tabId;
                
                if (tabId === 'admin') loadSystemSettings();
                if (tabId === 'moderation') loadPendingViolations();
            }

            // --- Đăng nhập ---
            async function handleLogin() {
                const u = document.getElementById('username').value;
                const p = document.getElementById('password').value;
                const remember = document.getElementById('rememberMe').checked;
                const err = document.getElementById('loginError');
                
                // Hiệu ứng Loading nút Đăng nhập
                const loginBtn = document.querySelector('.login-btn');
                const origBtnText = loginBtn ? loginBtn.innerHTML : 'Đăng nhập';
                if (loginBtn) {
                    loginBtn.innerHTML = '<i class="ri-loader-4-line ri-spin"></i> Đang xử lý...';
                    loginBtn.style.pointerEvents = 'none';
                    loginBtn.style.opacity = '0.8';
                }

                console.log("Đang thử đăng nhập với:", u);

                try {
                    const res = await fetch("/login", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ username: u, password: p })
                    });
                    const data = await res.json();

                    if (data.status === "success") {
                        currentUser = { 
                            username: data.username, 
                            role: data.role, 
                            full_name: data.full_name,
                            phone: data.phone || '',
                            email: data.email || '',
                            status: data.account_status || 'active'
                        };
                        authToken = data.token;
                        
                        // Lưu vào sessionStorage
                        sessionStorage.setItem('smart_traffic_session', JSON.stringify({
                            user: currentUser,
                            token: authToken
                        }));

                        // Lưu thông tin nếu tích chọn Remember Me
                        if (remember) {
                            localStorage.setItem('remembered_user', u);
                            localStorage.setItem('remembered_pass', p);
                        } else {
                            localStorage.removeItem('remembered_user');
                            localStorage.removeItem('remembered_pass');
                        }

                        // Hiệu ứng Fade out chuyển cảnh mượt mà
                        setTimeout(() => {
                            document.getElementById('loginOverlay').classList.add('fade-out-overlay');
                            setTimeout(() => {
                                document.getElementById('loginOverlay').classList.add('hidden');
                            }, 600); // Đợi CSS transition kết thúc
                        }, 400); // Dừng một chút để xem nút "Thành công"

                        document.getElementById('userFullName').innerText = data.full_name;
                        document.getElementById('userRole').innerText = data.role.toUpperCase();
                        initWebSocket(data.username); // Kết nối WebSocket thời gian thực
                        checkNotifications();
                        loadChatHistory(); // Load chat history
                        
                        if (data.role === 'admin') {
                            document.getElementById('adminTab')?.classList.remove('hidden');
                            document.getElementById('moderationNav')?.classList.remove('hidden');
                            document.getElementById('knowledgeManager')?.classList.remove('hidden');
                            // Admin: 2 cot (chatbot + quan ly tai lieu)
                            document.getElementById('chatGrid').style.gridTemplateColumns = '7fr 3fr';
                            refreshKnowledgeList();
                        } else {
                            document.getElementById('manualTestCard')?.classList.add('hidden');
                            document.getElementById('knowledgeManager')?.classList.add('hidden');
                            // User thuong: full width
                            document.getElementById('chatGrid').style.gridTemplateColumns = '1fr';
                            document.getElementById('chatContainer')?.classList.add('fullscreen');
                        }
                    } else {
                        err.innerText = data.message;
                        if (loginBtn) {
                            loginBtn.innerHTML = origBtnText;
                            loginBtn.style.pointerEvents = 'auto';
                            loginBtn.style.opacity = '1';
                        }
                    }
                } catch (e) {
                    console.error("Lỗi đăng nhập:", e);
                    err.innerText = "Lỗi kết nối máy chủ!";
                    if (loginBtn) {
                        loginBtn.innerHTML = origBtnText;
                        loginBtn.style.pointerEvents = 'auto';
                        loginBtn.style.opacity = '1';
                    }
                }
            }

            // --- Đăng ký ---
            async function handleRegister() {
                const fn = document.getElementById('regFullName').value.trim();
                const phone = document.getElementById('regPhone').value.trim();
                const email = document.getElementById('regEmail').value.trim();
                const u = document.getElementById('regUsername').value.trim();
                const p = document.getElementById('regPassword').value;
                const err = document.getElementById('regError');

                if (!fn || !phone || !email || !u || !p) {
                    err.innerText = "Vui lòng điền đầy đủ họ tên, số điện thoại, email, tài khoản và mật khẩu!";
                    return;
                }

                try {
                    const res = await fetch("/register", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ username: u, password: p, full_name: fn, phone: phone, email: email })
                    });
                    const data = await res.json();

                    if (data.status === "success") {
                        alert("Đăng ký thành công! Bạn có thể đăng nhập ngay.");
                        toggleAuth('login');
                        document.getElementById('username').value = u;
                        document.getElementById('password').value = p;
                    } else {
                        err.innerText = data.message;
                    }
                } catch (e) {
                    err.innerText = "Lỗi kết nối máy chủ!";
                }
            }
            // --- Quên mật khẩu ---
            let forgotMethod = 'phone';
            function setForgotMethod(method) {
                forgotMethod = method;
                const phoneBtn = document.getElementById('forgotPhoneBtn');
                const emailBtn = document.getElementById('forgotEmailBtn');
                const label = document.getElementById('forgotContactLabel');
                const icon = document.getElementById('forgotContactIcon');
                const input = document.getElementById('forgotContact');
                if (phoneBtn) phoneBtn.classList.toggle('active', method === 'phone');
                if (emailBtn) emailBtn.classList.toggle('active', method === 'email');
                if (label) label.textContent = method === 'phone' ? 'Số điện thoại' : 'Email';
                if (icon) icon.className = method === 'phone' ? 'ri-phone-line' : 'ri-mail-line';
                if (input) {
                    input.placeholder = method === 'phone' ? '0912345678' : 'email@example.com';
                    input.value = '';
                }
            }

            async function handleForgotPassword() {
                const u = document.getElementById('forgotUsername').value;
                const fn = document.getElementById('forgotFullName').value;
                const contact = document.getElementById('forgotContact').value;
                const np = document.getElementById('forgotNewPassword').value;
                const err = document.getElementById('forgotError');

                if (!u || !fn || !contact || !np) return err.innerText = "Vui lòng nhập đầy đủ thông tin!";

                try {
                    const res = await fetch("/forgot-password", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ username: u, full_name: fn, recovery_method: forgotMethod, contact: contact, new_password: np })
                    });
                    const data = await res.json();

                    if (data.status === "success") {
                        alert("Mật khẩu đã được đổi thành công!");
                        toggleAuth('login');
                    } else {
                        err.innerText = data.message;
                    }
                } catch (e) {
                    err.innerText = "Lỗi kết nối máy chủ!";
                }
            }

            function handleLogout() {
                // 1. Xóa phiên đăng nhập khỏi bộ nhớ trình duyệt
                sessionStorage.removeItem('smart_traffic_session');
                
                // 2. Tải lại trang để về trạng thái đăng nhập ban đầu
                location.reload();
            }

            function _extractSourcesFromText(text) {
                const markers = [
                    'Nguồn tham khảo:',
                    'Nguồn:',
                    'Nguon:',
                    'NGUON:'
                ];
                for (const marker of markers) {
                    const idx = text.lastIndexOf(marker);
                    if (idx >= 0) {
                        const mainText = text.substring(0, idx).trim();
                        const rawSources = text.substring(idx + marker.length).trim();
                        const sources = rawSources.split('\\n').map(function(s) {
                            return s.replace(/^[-\u2022]\s*/, '').replace(/^\d+\.\s*/, '').trim();
                        }).filter(Boolean);
                        return { mainText: mainText, sources: sources };
                    }
                }
                return { mainText: text, sources: [] };
            }

            function _buildSourceUrl(sourceLabel) {
                var pageMatch = sourceLabel.match(/trang(?:\s+PDF)?\s+(\d+)/i);
                
                var sourceLower = sourceLabel.toLowerCase();
                var pdfName = null;
                
                if (sourceLower.includes("168-2024")) {
                    pdfName = "Nghị định số 168-2024-NĐ-CP Quy định xử phạt vi phạm hành chính về trật tự, an toàn giao thông trong lĩnh vực giao thông đường bộ; trừ điểm, phục hồi điểm giấy phép lái xe.pdf";
                } else if (sourceLower.includes("36-2024")) {
                    pdfName = "Luật Trật tự, an toàn giao thông đường bộ số 36-2024-QH15.pdf";
                } else if (sourceLower.includes("35-2024")) {
                    pdfName = "Luật Đường bộ số 35-2024-QH15.pdf";
                } else if (sourceLower.includes("qcvn 41") || sourceLower.includes("qcvn")) {
                    pdfName = "QCVN 41-2019-BGTVT QUY CHUẨN KỸ THUẬT QUỐC GIA VỀ BÁO HIỆU ĐƯỜNG BỘ.pdf";
                } else {
                    var pdfMatch = sourceLabel.match(/^(.+?\.pdf)/i);
                    if (pdfMatch) {
                        pdfName = pdfMatch[1].trim();
                    }
                }
                
                if (pdfName) {
                    var encoded = encodeURIComponent(pdfName);
                    var url = '/static/knowledge/' + encoded;
                    if (pageMatch) url += '#page=' + pageMatch[1];
                    return url;
                }
                return null;
            }

            function renderBotContent(container, text, sourcesArray) {
                var parsed = _extractSourcesFromText(text);
                var mainText = parsed.mainText;
                var sources = (sourcesArray && sourcesArray.length > 0) ? sourcesArray : parsed.sources;

                var wrapper = document.createElement("div");
                wrapper.style.display = "flex";
                wrapper.style.alignItems = "flex-start";
                wrapper.style.justifyContent = "space-between";

                var contentDiv = document.createElement("div");
                contentDiv.style.flex = "1";
                contentDiv.textContent = mainText;
                wrapper.appendChild(contentDiv);

                var speakerBtn = document.createElement("button");
                speakerBtn.innerHTML = '<i class="ri-volume-up-line"></i>';
                speakerBtn.className = "btn-ghost";
                speakerBtn.style.cssText = "padding:2px 6px; margin-left:8px; border-radius:4px; font-size:0.8rem; cursor:pointer; border:none; background:transparent; color:inherit; flex-shrink:0;";
                speakerBtn.title = "\u0110\u1ecdc tin nh\u1eafn";
                speakerBtn.onclick = function() { speakText(mainText); };
                wrapper.appendChild(speakerBtn);

                container.appendChild(wrapper);

                if (sources.length > 0) {
                    var hr = document.createElement("hr");
                    hr.style.cssText = "border:0; border-top:1px solid var(--border); margin:12px 0 8px 0;";
                    container.appendChild(hr);

                    var label = document.createElement("strong");
                    label.style.cssText = "font-size:0.85em; display:block; margin-bottom:6px; color:var(--text);";
                    label.textContent = "Ngu\u1ed3n tham kh\u1ea3o:";
                    container.appendChild(label);

                    var ul = document.createElement("ul");
                    ul.style.cssText = "margin:0; padding-left:20px; font-size:0.82em; line-height:1.6;";
                    sources.forEach(function(src) {
                        var li = document.createElement("li");
                        li.style.marginBottom = "4px";
                        var url = _buildSourceUrl(src);
                        if (url) {
                            var a = document.createElement("a");
                            a.href = url;
                            a.target = "_blank";
                            a.rel = "noopener";
                            a.style.cssText = "color:var(--primary); text-decoration:none; border-bottom:1px dashed var(--primary);";
                            a.textContent = src;
                            a.onmouseenter = function() { this.style.opacity = '0.75'; };
                            a.onmouseleave = function() { this.style.opacity = '1'; };
                            li.appendChild(a);
                        } else {
                            li.textContent = src;
                            li.style.color = "var(--text2)";
                        }
                        ul.appendChild(li);
                    });
                    container.appendChild(ul);
                }
            }

            async function loadChatHistory() {
                if (!currentUser || !currentUser.username) return;
                try {
                    const res = await fetch(`/chat-history?username=${encodeURIComponent(currentUser.username)}`);
                    const data = await res.json();
                    if (data.status === 'success' && data.history.length > 0) {
                        const box = document.getElementById('chatMessages');
                        box.innerHTML = '<div class="msg bot">Xin chào! Tôi có thể giúp gì cho bạn về thông tin giao thông không?</div>';
                        data.history.forEach(msg => {
                            const messageText = msg.role === "bot"
                                ? normalizeChatAnswer(msg.text)
                                : msg.text;
                            if (msg.attachment && msg.attachment.url) {
                                appendChatBubble(msg.role, messageText, msg.attachment);
                            } else {
                                let div = document.createElement('div');
                                div.className = `msg ${msg.role}`;
                                if (msg.role === 'bot') {
                                    renderBotContent(div, messageText, msg.sources || []);
                                } else {
                                    div.innerText = msg.attachment
                                        ? `[Anh: ${msg.attachment.name || "dinh kem"}]\n${messageText}`
                                        : messageText;
                                }
                                box.appendChild(div);
                            }
                        });
                        box.scrollTop = box.scrollHeight;
                    }
                } catch (e) {
                    console.error("Lỗi nạp lịch sử chat:", e);
                }
            }

            // --- Chatbot SmartTraffic AI ---
            async function sendMessageLegacy() {
                const input = document.getElementById('chatInput');
                const box = document.getElementById('chatMessages');
                const text = input.value.trim();
                if (!text) return;

                // Hiển thị tin nhắn người dùng
                box.innerHTML += `<div class="msg user">${text}</div>`;
                input.value = "";
                box.scrollTop = box.scrollHeight;

                // Hiển thị trạng thái đang tra cứu
                const thinkingId = "thinking_" + Date.now();
                box.innerHTML += `<div id="${thinkingId}" class="msg bot">⌛ Đang tra cứu luật, vui lòng đợi...</div>`;
                box.scrollTop = box.scrollHeight;

                try {
                    const res = await fetch("/chat", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ 
                            username: currentUser ? currentUser.username : "",
                            message: text 
                        })
                    });
                    const data = await res.json();
                    document.getElementById(thinkingId).innerText =
                        normalizeChatAnswer(data.answer);
                } catch (e) {
                    document.getElementById(thinkingId).innerText = "❌ Lỗi kết nối máy chủ AI!";
                }
                box.scrollTop = box.scrollHeight;
            }

            // --- Quản lý Kiến thức (Admin) ---
            let selectedChatImage = null;
            let selectedChatImagePreviewUrl = "";
            let knowledgeIndexPoller = null;
            let lastKnowledgeJobs = [];
            let lastKnowledgeFiles = [];

            function normalizeChatAnswer(text) {
                return String(text || "")
                    .replace(/\\r\\n/g, "\\n")
                    .replace(/^\\s*#{1,6}\\s*/gm, "")
                    .replace(/^(\\s*)[*+]\\s+/gm, "$1- ")
                    .replace(/\\*\\*(.*?)\\*\\*/g, "$1")
                    .replace(/__(.*?)__/g, "$1")
                    .replace(/(^|[^*])\\*([^*\\n]+)\\*(?!\\*)/g, "$1$2")
                    .replace(/(^|[^_])_([^_\\n]+)_(?!_)/g, "$1$2")
                    .replace(/`([^`\\n]+)`/g, "$1")
                    .replace(/\\n{3,}/g, "\\n\\n")
                    .trim();
            }

            function closeChatMediaMenu() {
                const menu = document.getElementById("chatMediaMenu");
                if (menu) menu.classList.add("hidden");
            }

            function toggleChatMediaMenu(event) {
                event.stopPropagation();
                const menu = document.getElementById("chatMediaMenu");
                if (menu) menu.classList.toggle("hidden");
            }

            function openChatImageSource(source) {
                closeChatMediaMenu();
                const inputId = source === "camera" ? "chatCameraInput" : "chatImageInput";
                const input = document.getElementById(inputId);
                if (input) input.click();
            }

            function handleChatImageSelect(event) {
                const [file] = event.target.files;
                if (!file) return;
                const allowed = ["image/jpeg", "image/png", "image/webp"];
                if (!allowed.includes(file.type)) {
                    alert("Chi ho tro anh JPG, PNG hoac WEBP.");
                    event.target.value = "";
                    return;
                }
                if (file.size > 8 * 1024 * 1024) {
                    alert("Ảnh không được vượt quá 8 MB.");
                    event.target.value = "";
                    return;
                }

                clearChatImage();
                selectedChatImage = file;
                selectedChatImagePreviewUrl = URL.createObjectURL(file);
                document.getElementById("chatImagePreviewImg").src = selectedChatImagePreviewUrl;
                document.getElementById("chatImagePreviewName").textContent = file.name;
                document.getElementById("chatImagePreview").classList.remove("hidden");
            }

            function clearChatImage() {
                if (selectedChatImagePreviewUrl) {
                    URL.revokeObjectURL(selectedChatImagePreviewUrl);
                }
                selectedChatImage = null;
                selectedChatImagePreviewUrl = "";
                const input = document.getElementById("chatImageInput");
                const cameraInput = document.getElementById("chatCameraInput");
                const preview = document.getElementById("chatImagePreview");
                if (input) input.value = "";
                if (cameraInput) cameraInput.value = "";
                if (preview) preview.classList.add("hidden");
            }

            function resolveChatImageSource(imageSource) {
                if (!imageSource) return null;
                if (imageSource instanceof File) {
                    return {
                        name: imageSource.name || "Anh dinh kem",
                        src: URL.createObjectURL(imageSource),
                        revoke: false
                    };
                }
                return {
                    name: imageSource.name || "Anh dinh kem",
                    src: imageSource.url || imageSource.src || "",
                    revoke: false
                };
            }

            function openChatImageViewer(src, name = "Anh dinh kem") {
                const modal = document.getElementById("genericModal");
                const title = document.getElementById("genericModalTitle");
                const body = document.getElementById("genericModalBody");
                const box = modal ? modal.querySelector(".cam-modal-box") : null;
                if (!modal || !title || !body || !src) return;
                if (box) {
                    box.style.width = "auto";
                    box.style.maxWidth = "92vw";
                    box.style.height = "auto";
                    box.style.maxHeight = "92vh";
                }
                body.style.textAlign = "center";
                body.style.maxHeight = "82vh";
                body.style.overflow = "auto";
                title.innerHTML = `<i class="ri-image-line"></i> `;
                title.appendChild(document.createTextNode(name));
                body.innerHTML = "";
                const image = document.createElement("img");
                image.className = "chat-image-large";
                image.src = src;
                image.alt = name;
                body.appendChild(image);
                modal.classList.add("active");
            }

            function appendChatBubble(role, text, imageSource = null) {
                const box = document.getElementById("chatMessages");

                if (imageSource) {
                    const imageInfo = resolveChatImageSource(imageSource);
                    const imageBubble = document.createElement("div");
                    imageBubble.className = `msg ${role} image-msg`;
                    const image = document.createElement("img");
                    image.className = "msg-image";
                    image.alt = imageInfo.name;
                    image.src = imageInfo.src;
                    image.onclick = () => openChatImageViewer(imageInfo.src, imageInfo.name);
                    imageBubble.appendChild(image);
                    box.appendChild(imageBubble);
                }

                let bubble = null;
                if (text) {
                    bubble = document.createElement("div");
                    bubble.className = `msg ${role}`;
                    const content = document.createElement("div");
                    
                    if (role === 'bot') {
                        const sourceRegex = /\\n*(?:Nguồn:|Nguồn tham khảo:|Nguon:|Nguồn)\\s*([\\s\\S]*)/i;
                        const match = text.match(sourceRegex);
                        if (match) {
                            const mainText = text.substring(0, match.index).trim();
                            const sourceText = match[1].trim();
                            
                            const mainDiv = document.createElement("div");
                            mainDiv.textContent = mainText;
                            content.appendChild(mainDiv);
                            
                            const hr = document.createElement("hr");
                            hr.style.cssText = "border:0; border-top:1px solid var(--border); margin: 12px 0;";
                            content.appendChild(hr);
                            
                            const strong = document.createElement("strong");
                            strong.style.cssText = "font-size: 0.9em; display:block; margin-bottom:6px;";
                            strong.textContent = "Nguồn tham khảo:";
                            content.appendChild(strong);
                            
                            const ul = document.createElement("ul");
                            ul.style.cssText = "margin: 0; padding-left: 20px; font-size: 0.85em; color: var(--text2); line-height: 1.5;";
                            
                            const sources = sourceText.split(/\\n+/);
                            sources.forEach(src => {
                                let cleanSrc = src.replace(/^- /, '').replace(/^\\d+\\.\\s*/, '').trim();
                                if (cleanSrc) {
                                    const li = document.createElement("li");
                                    const a = document.createElement("a");
                                    a.href = "#";
                                    a.style.cssText = "color: var(--primary); text-decoration: none;";
                                    a.onclick = (e) => { 
                                        e.preventDefault(); 
                                        if (typeof window.openKnowledgeModal === 'function') {
                                            window.openKnowledgeModal('completed'); 
                                        } else {
                                            alert("Mở nguồn: " + cleanSrc);
                                        }
                                    };
                                    a.textContent = cleanSrc;
                                    li.appendChild(a);
                                    ul.appendChild(li);
                                }
                            });
                            content.appendChild(ul);
                        } else {
                            content.textContent = text;
                        }
                    } else {
                        content.textContent = text;
                    }

                    bubble.appendChild(content);
                    box.appendChild(bubble);
                }
                box.scrollTop = box.scrollHeight;
                return bubble;
            }

            async function sendMessage() {
                const input = document.getElementById("chatInput");
                const text = input.value.trim();
                const image = selectedChatImage;
                if (!text && !image) return;

                if (typeof speechRecognitionObj !== 'undefined' && speechRecognitionObj) {
                    const micBtn = document.getElementById('chatMicBtn');
                    if (micBtn && micBtn.classList.contains('recording')) {
                        window.ignoreSpeechResult = true; // Bỏ qua kết quả trả về muộn
                        speechRecognitionObj.stop();
                        setTimeout(() => { window.ignoreSpeechResult = false; }, 1000);
                    }
                }

                appendChatBubble(
                    "user",
                    text || "Hay phan tich hinh anh nay.",
                    image
                );
                input.value = "";
                setTimeout(() => { input.value = ""; }, 100); // Xóa lần 2 đề phòng

                const formData = new FormData();
                formData.append("username", currentUser ? currentUser.username : "");
                formData.append("message", text);
                if (image) formData.append("image", image, image.name);
                clearChatImage();

                const thinking = appendChatBubble(
                    "bot",
                    image
                        ? "Đang phân tích ảnh và đối chiếu tài liệu..."
                        : "Đang tra cứu tài liệu..."
                );

                try {
                    const response = await fetch("/chat", {
                        method: "POST",
                        body: formData
                    });
                    const data = await response.json();
                    if (!response.ok) {
                        throw new Error(data.detail || "Yêu cầu không thành công.");
                    }
                    const finalText = normalizeChatAnswer(data.answer || "Không nhận được câu trả lời.");
                    thinking.innerHTML = "";
                    renderBotContent(thinking, finalText, data.sources || []);
                } catch (error) {
                    thinking.textContent = `Lỗi kết nối máy chủ AI: ${error.message}`;
                }
                const box = document.getElementById("chatMessages");
                box.scrollTop = box.scrollHeight;
            }

            // --- STT & TTS Functions ---
            let speechRecognitionObj = null;
            if ('webkitSpeechRecognition' in window) {
                speechRecognitionObj = new webkitSpeechRecognition();
                speechRecognitionObj.continuous = true;
                speechRecognitionObj.interimResults = true;
                speechRecognitionObj.lang = 'vi-VN';
                
                speechRecognitionObj.onresult = function(e) {
                    if (window.ignoreSpeechResult) return;
                    let transcript = '';
                    for (let i = 0; i < e.results.length; ++i) {
                        transcript += e.results[i][0].transcript;
                    }
                    document.getElementById('chatInput').value = transcript;
                };
                
                speechRecognitionObj.onstart = function() {
                    const micBtn = document.getElementById('chatMicBtn');
                    if (micBtn) {
                        micBtn.innerHTML = '<i class="ri-mic-fill" style="color:var(--danger);"></i>';
                        micBtn.classList.add('recording');
                    }
                };
                
                speechRecognitionObj.onend = function() {
                    const micBtn = document.getElementById('chatMicBtn');
                    if (micBtn) {
                        micBtn.innerHTML = '<i class="ri-mic-line"></i>';
                        micBtn.classList.remove('recording');
                    }
                };
                
                speechRecognitionObj.onerror = function(e) {
                    console.error("Speech recognition error", e);
                    const micBtn = document.getElementById('chatMicBtn');
                    if (micBtn) {
                        micBtn.innerHTML = '<i class="ri-mic-line"></i>';
                        micBtn.classList.remove('recording');
                    }
                }
            }
            
            function toggleDictation() {
                if (!speechRecognitionObj) {
                    alert("Trình duyệt của bạn không hỗ trợ nhận diện giọng nói (Web Speech API). Vui lòng sử dụng Google Chrome.");
                    return;
                }
                const micBtn = document.getElementById('chatMicBtn');
                if (micBtn && micBtn.classList.contains('recording')) {
                    speechRecognitionObj.stop();
                } else {
                    document.getElementById('chatInput').value = "";
                    speechRecognitionObj.start();
                }
            }

            var currentSpeakingText = "";
            function speakText(text) {
                if (!('speechSynthesis' in window)) {
                    alert("Trình duyệt không hỗ trợ phát âm thanh.");
                    return;
                }
                
                if (window.speechSynthesis.speaking && currentSpeakingText === text) {
                    window.speechSynthesis.cancel();
                    currentSpeakingText = "";
                    return;
                }

                window.speechSynthesis.cancel();
                currentSpeakingText = text;
                
                const msg = new SpeechSynthesisUtterance();
                msg.text = text;
                msg.lang = 'vi-VN';
                msg.volume = 1;
                msg.rate = 0.9; 
                msg.pitch = 1;
                
                const voices = window.speechSynthesis.getVoices();
                const viVoice = voices.find(v => v.lang.includes('vi') && v.name.includes('Google')) || voices.find(v => v.lang.includes('vi'));
                if (viVoice) {
                    msg.voice = viVoice;
                }

                msg.onend = function() {
                    currentSpeakingText = "";
                };

                window.speechSynthesis.speak(msg);
            }

            function renderKnowledgeIndexStatus(data) {
                const target = document.getElementById("knowledgeIndexStatus");
                if (!target) return;
                target.innerHTML = "";
                updateKnowledgeSummaryButtons(
                    Number(data.queued_documents || 0),
                    Number(data.completed_documents || 0)
                );
            }

            function updateKnowledgeSummaryButtons(queueCount, completedCount = null) {
                const queueButton = document.querySelector("#knowledgeSummaryButtons [data-knowledge-tab='queue']");
                const queueBadge = document.querySelector("#knowledgeSummaryButtons #knowledgeQueueBadge");
                const completedBadge = document.querySelector("#knowledgeSummaryButtons #knowledgeCompletedBadge");
                const queueIcon = queueButton ? queueButton.querySelector(".spin-icon") : null;
                if (queueButton) queueButton.style.display = "";
                if (queueBadge) queueBadge.textContent = queueCount;
                if (completedCount !== null && completedBadge) completedBadge.textContent = completedCount;
                if (queueIcon) queueIcon.classList.toggle("spinning", queueCount > 0);
            }

            function renderKnowledgeQueue(jobs) {
                const target = document.getElementById("knowledgeQueueList");
                if (!target) return;

                const activeJobs = Array.isArray(jobs)
                    ? jobs.filter(job => job && job.state !== "complete")
                    : [];
                lastKnowledgeJobs = activeJobs;
                updateKnowledgeSummaryButtons(activeJobs.length);
                if (!activeJobs.length) {
                    target.innerHTML = "";
                    return;
                }

                const stateLabel = {
                    running: "Đang học",
                    queued: "Đang chờ",
                    cancelled: "Đã dừng",
                    error: "Lỗi",
                };

                target.innerHTML = "";

                activeJobs.forEach((job) => {
                    const percent = Math.max(
                        0,
                        Math.min(100, Number(job.percent || 0))
                    );
                    const current = Number(job.current || 0);
                    const total = Number(job.total || 0);
                    const canStop = job.state === "running" || job.state === "queued";
                    const isStopped = job.state === "cancelled";
                    const safeName = encodeURIComponent(job.filename || "");
                    target.innerHTML += `
                        <div style="padding:10px 12px; background:var(--surface2); border-radius:12px; border:1px solid var(--border); border-left:3px solid var(--primary); margin-bottom:8px;">
                            <div style="display:flex; gap:10px; align-items:flex-start;">
                                <i class="ri-file-pdf-fill" style="color:var(--danger); font-size:1.1rem; flex-shrink:0; margin-top:2px;"></i>
                                <div style="flex:1; min-width:0;">
                                    <div style="font-size:0.78rem; font-weight:700; color:var(--text2); word-break:break-word;">${job.filename || ""}</div>
                                    <div style="font-size:0.72rem; color:var(--text3); margin-top:4px;">
                                        ${stateLabel[job.state] || "Đang nạp"} | ${current}/${total || "?"} | ${percent}%
                                    </div>
                                    <div style="height:6px; background:rgba(99,102,241,0.12); border-radius:999px; overflow:hidden; margin-top:8px;">
                                        <div style="height:100%; width:${percent}%; background:linear-gradient(90deg, var(--primary), var(--accent));"></div>
                                    </div>
                                    ${job.message ? `<div style="font-size:0.7rem; color:var(--text3); margin-top:6px;">${job.message}</div>` : ""}
                                </div>
                                <div style="display:flex; flex-direction:column; gap:6px; flex-shrink:0;">
                                    ${canStop ? `<button onclick="cancelKnowledgeFile('${safeName}')" title="Dừng" style="background:none; border:none; cursor:pointer; color:var(--warning); font-size:1rem; padding:4px; border-radius:4px;"><i class="ri-stop-circle-line"></i></button>` : ""}
                                    ${isStopped ? `<button onclick="resumeKnowledgeFile('${safeName}')" title="Tiếp tục" style="background:none; border:none; cursor:pointer; color:var(--success); font-size:1rem; padding:4px; border-radius:4px;"><i class="ri-play-circle-line"></i></button>` : ""}
                                    <button onclick="deleteKnowledgeFile('${safeName}')" title="Xóa" style="background:none; border:none; cursor:pointer; color:var(--danger); font-size:1rem; padding:4px; border-radius:4px;"><i class="ri-delete-bin-line"></i></button>
                                </div>
                            </div>
                        </div>
                    `;
                });

                const modal = document.getElementById("genericModal");
                const modalTitle = document.getElementById("genericModalTitle");
                const modalBody = document.getElementById("genericModalBody");
                if (modal && modal.classList.contains("active") && modalTitle && modalTitle.innerHTML.includes("ri-loader-4-line")) {
                    modalTitle.innerHTML = `<i class="ri-loader-4-line spin-icon ${lastKnowledgeJobs.length ? "spinning" : ""}"></i> Tài liệu đang nạp (${lastKnowledgeJobs.length})`;
                    modalBody.innerHTML = lastKnowledgeJobs.length
                        ? lastKnowledgeJobs.map(knowledgeJobHtml).join("")
                        : `<div style="color:var(--text3); text-align:center; padding:26px;">Không có tài liệu đang nạp.</div>`;
                }
            }

            async function pollKnowledgeIndexStatus() {
                try {
                    const response = await fetch("/knowledge-index-status");
                    const data = await response.json();
                    renderKnowledgeIndexStatus(data);
                    renderKnowledgeQueue(data.jobs || []);
                    const shouldPoll =
                        data.state === "running" || (data.queued_documents || 0) > 0;
                    if (shouldPoll && !knowledgeIndexPoller) {
                        knowledgeIndexPoller = setInterval(pollKnowledgeIndexStatus, 2500);
                    }
                    if (!shouldPoll && knowledgeIndexPoller) {
                        clearInterval(knowledgeIndexPoller);
                        knowledgeIndexPoller = null;
                    }
                } catch (error) {
                    console.error("Không đọc được trạng thái lập chỉ mục:", error);
                }
            }

            async function startKnowledgeIndexing(force) {
                const target = document.getElementById("knowledgeIndexStatus");
                if (target) target.textContent = "Đang gửi yêu cầu học tài liệu...";
                try {
                    const response = await fetch(
                        `/index-knowledge?force=${force ? "true" : "false"}`,
                        {
                            method: "POST",
                            headers: { "Authorization": authToken }
                        }
                    );
                    const data = await response.json();
                    if (!response.ok) {
                        throw new Error(data.detail || "Không thể bắt đầu.");
                    }
                    await pollKnowledgeIndexStatus();
                } catch (error) {
                    if (target) target.textContent = `Loi: ${error.message}`;
                }
            }

            async function refreshKnowledgeList() {
                pollKnowledgeIndexStatus();
                try {
                    const res = await fetch("/knowledge-files");
                    const data = await res.json();
                    const list = document.getElementById('knowledgeList');
                    list.innerHTML = `<div style="font-weight:700; margin-bottom:10px; font-size:0.75rem; color:var(--text3); text-transform:uppercase; letter-spacing:0.08em;">Tài liệu đã nạp (${data.files.length})</div>`;
                    
                    data.files.forEach(f => {
                        const safeName = encodeURIComponent(f);
                        list.innerHTML += `
                            <div style="display:flex; align-items:center; gap:10px; padding:10px 12px; background:var(--surface2); border-radius:var(--radius-sm); margin-bottom:5px; border:1px solid var(--border); border-left:3px solid var(--primary);">
                                <i class="ri-file-pdf-fill" style="color:var(--danger); font-size:1.2rem; flex-shrink:0;"></i>
                                <div style="flex:1; font-size:0.78rem; font-weight:600; word-break:break-word; line-height:1.4; color:var(--text2);">${f}</div>
                                <button onclick="deleteKnowledgeFile('${safeName}')" title="Xóa tài liệu" 
                                    style="background:none; border:none; cursor:pointer; color:var(--danger); font-size:1.1rem; flex-shrink:0; padding:4px; border-radius:4px; transition:0.2s;"
                                    onmouseover="this.style.background='rgba(239,68,68,0.1)'" onmouseout="this.style.background='none'">
                                    <i class="ri-delete-bin-line"></i>
                                </button>
                            </div>
                        `;
                    });
                } catch (e) { console.error("Lỗi nạp danh sách tài liệu"); }
            }

            async function deleteKnowledgeFile(encodedName) {
                const filename = decodeURIComponent(encodedName);

                const status = document.getElementById('uploadStatus');
                status.innerHTML = `<span style="color:var(--text2);">&#128293; Đang xóa tài liệu...</span>`;

                try {
                    const res = await fetch(`/delete-knowledge?filename=${encodedName}`, {
                        method: 'DELETE',
                        headers: { 'Authorization': authToken }
                    });
                    const data = await res.json();
                    if (data.status === 'success') {
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                        refreshKnowledgeList();
                    } else {
                        status.innerHTML = `<span style="color:var(--danger);">❌ ${data.message}</span>`;
                    }
                } catch (e) {
                    status.innerHTML = `<span style="color:var(--danger);">❌ Lỗi kết nối!</span>`;
                }
            }

            async function uploadKnowledgeFile() {
                const input = document.getElementById('kFileInput');
                const [file] = input.files;
                if (!file) return;

                const status = document.getElementById('uploadStatus');
                status.innerHTML = `<span style="color:var(--primary);">⏳ Đang tải lên và nạp kiến thức mới...</span>`;
                
                const formData = new FormData();
                formData.append("file", file);

                try {
                    const res = await fetch("/upload-knowledge", {
                        method: "POST",
                        headers: { "Authorization": authToken },
                        body: formData
                    });
                    const data = await res.json();
                    if (data.status === "success") {
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                        refreshKnowledgeList();
                    } else {
                        status.innerHTML = `<span style="color:var(--danger);">${data.message}</span>`;
                    }
                } catch (e) {
                    status.innerHTML = "❌ Lỗi kết nối máy chủ!";
                }
                input.value = "";
            }

            async function deleteKnowledge(id) {
                await fetch(`/knowledge/${id}`, {
                    method: "DELETE",
                    headers: { "Authorization": authToken }
                });
                refreshKnowledgeList();
            }

            // --- Quản lý Thông báo ---
            async function refreshKnowledgeList() {
                try {
                    const [statusRes, filesRes] = await Promise.all([
                        fetch("/knowledge-index-status"),
                        fetch("/knowledge-files")
                    ]);
                    const statusData = await statusRes.json();
                    renderKnowledgeIndexStatus(statusData);
                    renderKnowledgeQueue(statusData.jobs || []);

                    const data = await filesRes.json();
                    const list = document.getElementById("knowledgeList");
                    const files = Array.isArray(data.files) ? data.files : [];
                    lastKnowledgeFiles = files;
                    updateKnowledgeSummaryButtons(lastKnowledgeJobs.length, files.length);
                    list.innerHTML = `
                        <div style="font-weight:700; margin-bottom:10px; font-size:0.75rem; color:var(--text3); text-transform:uppercase; letter-spacing:0.08em;">
                            Tài liệu đã nạp (${files.length})
                        </div>
                    `;

                    if (!files.length) {
                        list.innerHTML += `
                            <div style="font-size:0.75rem; color:var(--text3);">
                                Chưa có tài liệu nào được học xong.
                            </div>
                        `;
                    } else {
                        files.forEach((fileName) => {
                            const safeName = encodeURIComponent(fileName);
                            list.innerHTML += `
                                <div style="display:flex; align-items:center; gap:10px; padding:10px 12px; background:var(--surface2); border-radius:var(--radius-sm); margin-bottom:5px; border:1px solid var(--border); border-left:3px solid var(--primary);">
                                    <i class="ri-file-pdf-fill" style="color:var(--danger); font-size:1.2rem; flex-shrink:0;"></i>
                                    <div style="flex:1; font-size:0.78rem; font-weight:600; word-break:break-word; line-height:1.4; color:var(--text2);">${fileName}</div>
                                    <button onclick="deleteKnowledgeFile('${safeName}')" title="Xóa tài liệu"
                                        style="background:none; border:none; cursor:pointer; color:var(--danger); font-size:1.1rem; flex-shrink:0; padding:4px; border-radius:4px; transition:0.2s;"
                                        onmouseover="this.style.background='rgba(239,68,68,0.1)'" onmouseout="this.style.background='none'">
                                        <i class="ri-delete-bin-line"></i>
                                    </button>
                                </div>
                            `;
                        });
                    }

                    const shouldPoll =
                        statusData.state === "running" || (statusData.queued_documents || 0) > 0;
                    if (shouldPoll && !knowledgeIndexPoller) {
                        knowledgeIndexPoller = setInterval(pollKnowledgeIndexStatus, 2500);
                    }
                    if (!shouldPoll && knowledgeIndexPoller) {
                        clearInterval(knowledgeIndexPoller);
                        knowledgeIndexPoller = null;
                    }
                } catch (e) {
                    console.error("Lỗi nạp danh sách tài liệu");
                }
            }

            function knowledgeJobHtml(job) {
                const stateLabel = {
                    running: "Đang học",
                    queued: "Đang chờ",
                    cancelled: "Đã dừng",
                    error: "Lỗi",
                };
                const percent = Math.max(0, Math.min(100, Number(job.percent || 0)));
                const current = Number(job.current || 0);
                const total = Number(job.total || 0);
                const canStop = job.state === "running" || job.state === "queued";
                const isStopped = job.state === "cancelled";
                const safeName = encodeURIComponent(job.filename || "");
                return `
                    <div style="padding:14px 16px; background:var(--surface2); border-radius:14px; border:1px solid var(--border); border-left:4px solid var(--primary); margin-bottom:10px;">
                        <div style="display:flex; gap:12px; align-items:flex-start;">
                            <i class="ri-file-pdf-fill" style="color:var(--danger); font-size:1.25rem; flex-shrink:0; margin-top:2px;"></i>
                            <div style="flex:1; min-width:0;">
                                <div style="font-size:0.9rem; font-weight:800; color:var(--text); word-break:break-word; line-height:1.35;">${job.filename || ""}</div>
                                <div style="font-size:0.78rem; color:var(--text3); margin-top:5px;">
                                    ${stateLabel[job.state] || "Đang nạp"} | ${current}/${total || "?"} | ${percent}%
                                </div>
                                <div style="height:7px; background:rgba(99,102,241,0.12); border-radius:999px; overflow:hidden; margin-top:9px;">
                                    <div style="height:100%; width:${percent}%; background:linear-gradient(90deg, var(--primary), var(--accent));"></div>
                                </div>
                            </div>
                            <div style="display:flex; gap:6px; flex-shrink:0;">
                                ${canStop ? `<button onclick="cancelKnowledgeFile('${safeName}')" title="Dừng" style="background:none; border:1px solid rgba(245,158,11,0.28); cursor:pointer; color:var(--warning); font-size:1rem; padding:7px 9px; border-radius:9px;"><i class="ri-stop-circle-line"></i></button>` : ""}
                                ${isStopped ? `<button onclick="resumeKnowledgeFile('${safeName}')" title="Tiếp tục" style="background:none; border:1px solid rgba(16,185,129,0.28); cursor:pointer; color:var(--success); font-size:1rem; padding:7px 9px; border-radius:9px;"><i class="ri-play-circle-line"></i></button>` : ""}
                                <button onclick="deleteKnowledgeFile('${safeName}')" title="Xóa" style="background:none; border:1px solid rgba(239,68,68,0.28); cursor:pointer; color:var(--danger); font-size:1rem; padding:7px 9px; border-radius:9px;"><i class="ri-delete-bin-line"></i></button>
                            </div>
                        </div>
                    </div>
                `;
            }

            function completedFileHtml(fileName) {
                const safeName = encodeURIComponent(fileName || "");
                return `
                    <div style="display:flex; align-items:center; gap:12px; padding:14px 16px; background:var(--surface2); border-radius:14px; border:1px solid var(--border); border-left:4px solid var(--primary); margin-bottom:10px;">
                        <i class="ri-file-pdf-fill" style="color:var(--danger); font-size:1.25rem; flex-shrink:0;"></i>
                        <div style="flex:1; min-width:0; font-size:0.9rem; font-weight:800; color:var(--text); word-break:break-word; line-height:1.35;">${fileName || ""}</div>
                        <button onclick="deleteKnowledgeFile('${safeName}')" title="Xóa" style="background:none; border:1px solid rgba(239,68,68,0.28); cursor:pointer; color:var(--danger); font-size:1rem; padding:7px 9px; border-radius:9px; flex-shrink:0;"><i class="ri-delete-bin-line"></i></button>
                    </div>
                `;
            }

            function setKnowledgeSummaryActive(type) {
                document.querySelectorAll("#knowledgeSummaryButtons .knowledge-summary-btn").forEach((button) => {
                    button.classList.toggle("active", button.dataset.knowledgeTab === type);
                });
            }

            function closeGenericModal() {
                const modal = document.getElementById("genericModal");
                if (modal) modal.classList.remove("active");
                setKnowledgeSummaryActive("");
                updateKnowledgeSummaryButtons(lastKnowledgeJobs.length, lastKnowledgeFiles.length);
            }

            function openKnowledgeModal(type) {
                setKnowledgeSummaryActive(type);
                const modal = document.getElementById("genericModal");
                const title = document.getElementById("genericModalTitle");
                const body = document.getElementById("genericModalBody");
                const box = modal ? modal.querySelector(".cam-modal-box") : null;
                if (!modal || !title || !body) return;

                if (box) {
                    box.style.width = "720px";
                    box.style.maxWidth = "92vw";
                    box.style.maxHeight = "82vh";
                }
                body.style.textAlign = "left";
                body.style.maxHeight = "68vh";
                body.style.overflowY = "auto";

                if (type === "queue") {
                    title.innerHTML = `<i class="ri-loader-4-line spin-icon ${lastKnowledgeJobs.length ? "spinning" : ""}"></i> Tài liệu đang nạp (${lastKnowledgeJobs.length})`;
                    body.innerHTML = lastKnowledgeJobs.length
                        ? lastKnowledgeJobs.map(knowledgeJobHtml).join("")
                        : `<div style="color:var(--text3); text-align:center; padding:26px;">Không có tài liệu đang nạp.</div>`;
                } else {
                    title.innerHTML = `<i class="ri-folder-check-line"></i> Tài liệu đã nạp (${lastKnowledgeFiles.length})`;
                    body.innerHTML = lastKnowledgeFiles.length
                        ? lastKnowledgeFiles.map(completedFileHtml).join("")
                        : `<div style="color:var(--text3); text-align:center; padding:26px;">Chưa có tài liệu nào được học xong.</div>`;
                }

                modal.classList.add("active");
            }

            async function cancelKnowledgeFile(encodedName) {
                const filename = decodeURIComponent(encodedName);

                const status = document.getElementById("uploadStatus");
                if (status) {
                    status.innerHTML = `<span style="color:var(--warning);">⏸ Dừng học...</span>`;
                }

                try {
                    const res = await fetch(`/cancel-knowledge?filename=${encodedName}`, {
                        method: "POST",
                        headers: { "Authorization": authToken }
                    });
                    const data = await res.json();
                    if (!res.ok || data.status !== "success") {
                        throw new Error(data.detail || data.message || "Không thể dừng học.");
                    }
                    if (status) {
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                    }
                    pollKnowledgeIndexStatus();
                    await refreshKnowledgeList();
                } catch (e) {
                    if (status) {
                        status.innerHTML = `<span style="color:var(--danger);">❌ ${e.message}</span>`;
                    }
                }
            }

            async function resumeKnowledgeFile(encodedName) {
                const filename = decodeURIComponent(encodedName);
                const status = document.getElementById("uploadStatus");
                if (status) {
                    status.innerHTML = `<span style="color:var(--success);">▶ Đang tiếp tục học...</span>`;
                }

                try {
                    const res = await fetch(`/resume-knowledge?filename=${encodedName}`, {
                        method: "POST",
                        headers: { "Authorization": authToken }
                    });
                    const data = await res.json();
                    if (!res.ok || data.status !== "success") {
                        throw new Error(data.detail || data.message || "Không thể tiếp tục học.");
                    }
                    if (status) {
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                    }
                    pollKnowledgeIndexStatus();
                    await refreshKnowledgeList();
                } catch (e) {
                    if (status) {
                        status.innerHTML = `<span style="color:var(--danger);">❌ ${e.message}</span>`;
                    }
                }
            }

            async function deleteKnowledgeFile(encodedName) {
                const filename = decodeURIComponent(encodedName);

                const status = document.getElementById("uploadStatus");
                if (status) {
                    status.innerHTML = `<span style="color:var(--text2);">🔥 Đang xóa tài liệu...</span>`;
                }

                try {
                    const res = await fetch(`/delete-knowledge?filename=${encodedName}`, {
                        method: "DELETE",
                        headers: { "Authorization": authToken }
                    });
                    const data = await res.json();
                    if (!res.ok || data.status !== "success") {
                        throw new Error(data.detail || data.message || "Không thể xóa tài liệu.");
                    }
                    if (status) {
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                    }
                    await refreshKnowledgeList();
                } catch (e) {
                    if (status) {
                        status.innerHTML = `<span style="color:var(--danger);">❌ ${e.message}</span>`;
                    }
                }
            }

            async function uploadKnowledgeFiles() {
                const input = document.getElementById("kFileInput");
                const files = Array.from(input.files || []).filter((file) =>
                    file && file.name.toLowerCase().endsWith(".pdf")
                );
                if (!files.length) return;

                const status = document.getElementById("uploadStatus");
                status.innerHTML = `<span style="color:var(--primary);">⏳ Đang tải lên ${files.length} tài liệu...</span>`;

                for (let index = 0; index < files.length; index += 1) {
                    const file = files[index];
                    status.innerHTML = `<span style="color:var(--primary);">⏳ Đang tải lên ${file.name} (${index + 1}/${files.length})...</span>`;

                    const formData = new FormData();
                    formData.append("file", file, file.name);

                    try {
                        const res = await fetch("/upload-knowledge", {
                            method: "POST",
                            headers: { "Authorization": authToken },
                            body: formData
                        });
                        const data = await res.json();
                        if (!res.ok || data.status !== "success") {
                            throw new Error(data.detail || data.message || "Không thể tải lên tài liệu.");
                        }
                        status.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ ${data.message}</span>`;
                        await refreshKnowledgeList();
                    } catch (e) {
                        status.innerHTML = `<span style="color:var(--danger);">❌ ${e.message}</span>`;
                        break;
                    }
                }

                input.value = "";
                await refreshKnowledgeList();
            }

            async function uploadKnowledgeFile() {
                return uploadKnowledgeFiles();
            }

            window.openKnowledgeModal = openKnowledgeModal;
            window.uploadKnowledgeFiles = uploadKnowledgeFiles;
            window.uploadKnowledgeFile = uploadKnowledgeFile;
            window.refreshKnowledgeList = refreshKnowledgeList;
            window.cancelKnowledgeFile = cancelKnowledgeFile;
            window.deleteKnowledgeFile = deleteKnowledgeFile;

            function toggleNotiDropdown() {
                const drop = document.getElementById('notiDropdown');
                drop.classList.toggle('hidden');
                document.getElementById('userDropdown').classList.add('hidden'); // Đóng menu user nếu đang mở
                if (!drop.classList.contains('hidden')) {
                    checkNotifications(); // Cập nhật ngay khi mở
                }
            }

            function toggleUserDropdown(event) {
                event.stopPropagation();
                const drop = document.getElementById('userDropdown');
                drop.classList.toggle('hidden');
                document.getElementById('notiDropdown').classList.add('hidden'); // Đóng menu noti nếu đang mở
            }

            // Click ra ngoài để đóng các dropdown
            document.addEventListener('click', (e) => {
                const notiDrop = document.getElementById('notiDropdown');
                const userDrop = document.getElementById('userDropdown');
                const chatMediaMenu = document.getElementById('chatMediaMenu');
                if (!e.target.closest('#notiDropdown') && !e.target.closest('.noti-btn')) {
                    if (notiDrop && !notiDrop.classList.contains('hidden')) notiDrop.classList.add('hidden');
                }
                if (!e.target.closest('#userDropdown') && !e.target.closest('.user-profile-btn')) {
                    if (userDrop && !userDrop.classList.contains('hidden')) userDrop.classList.add('hidden');
                }
                if (!e.target.closest('.chat-attach-wrap')) {
                    if (chatMediaMenu && !chatMediaMenu.classList.contains('hidden')) chatMediaMenu.classList.add('hidden');
                }
            });

            // Hiển thị Modal Hồ sơ
            let profileEditMode = false;
            function showProfileModal(editMode = false) {
                profileEditMode = editMode;
                const modal = document.getElementById('genericModal');
                document.getElementById('genericModalTitle').innerHTML = '<i class="ri-profile-line"></i> Hồ sơ của tôi';
                const fullName = currentUser ? (currentUser.full_name || '') : '';
                const phone = currentUser ? (currentUser.phone || '') : '';
                const email = currentUser ? (currentUser.email || '') : '';
                const username = currentUser ? currentUser.username : 'N/A';
                const role = currentUser ? currentUser.role : 'N/A';
                const field = (label, value, id) => editMode
                    ? `<label class="login-label">${label}</label><input class="plate-edit-input" id="${id}" value="${value || ''}">`
                    : `<div class="profile-row"><span>${label}</span><strong>${value || 'Chưa cập nhật'}</strong></div>`;
                const actions = editMode
                    ? `<div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:10px;"><button class="btn btn-primary" onclick="saveProfileInfo()"><i class="ri-save-line"></i> Lưu</button><button class="btn btn-ghost" onclick="showProfileModal(false)"><i class="ri-close-line"></i> Hủy bỏ</button></div>`
                    : `<button class="btn btn-primary" style="width:70%; margin:14px auto 0; display:flex; justify-content:center;" onclick="showProfileModal(true)"><i class="ri-edit-line"></i> Cập nhật thông tin</button>`;
                document.getElementById('genericModalBody').innerHTML = `
                    <style>
                        .profile-row { display:flex; justify-content:space-between; gap:16px; padding:10px 0; border-bottom:1px solid var(--border); align-items:flex-start; }
                        .profile-row span { color:var(--text3); font-size:0.8rem; }
                        .profile-row strong { color:var(--text); font-size:0.9rem; text-align:right; overflow-wrap:anywhere; }
                    </style>
                    <div style="width: 80px; height: 80px; background: linear-gradient(135deg, var(--primary), var(--accent)); border-radius: 50%; margin: 0 auto 16px; display: flex; align-items: center; justify-content: center; font-size: 2rem; color: white; box-shadow: 0 4px 15px var(--primary-glow);"><i class="ri-user-3-fill"></i></div>
                    <h3 style="color: var(--text); font-size: 1.2rem; margin-bottom: 4px;">${fullName || 'Người dùng'}</h3>
                    <p style="color: var(--primary); font-weight: 700; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 20px;">Vai trò: ${role}</p>
                    <div style="background: var(--surface2); border: 1px solid var(--border); border-radius: 12px; padding: 14px; text-align: left; display:grid; gap:8px;">
                        <div class="profile-row"><span>Tên đăng nhập</span><strong>${username}</strong></div>
                        ${field('Họ và tên', fullName, 'profileFullName')}
                        ${field('Số điện thoại', phone, 'profilePhone')}
                        ${field('Email', email, 'profileEmail')}
                        <div class="profile-row"><span>Trạng thái</span><strong style="color:var(--success);">Đang hoạt động</strong></div>
                        ${actions}
                    </div>
                `;
                document.getElementById('userDropdown').classList.add('hidden');
                modal.classList.add('active');
            }

            async function saveProfileInfo() {
                if (!currentUser || !currentUser.username) return;
                const fullName = document.getElementById('profileFullName').value.trim();
                const phone = document.getElementById('profilePhone').value.trim();
                const email = document.getElementById('profileEmail').value.trim();
                if (!fullName || !phone || !email) {
                    alert('Vui lòng nhập đầy đủ họ tên, số điện thoại và email.');
                    return;
                }
                const res = await fetch('/profile', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Authorization': authToken },
                    body: JSON.stringify({ username: currentUser.username, full_name: fullName, phone: phone, email: email })
                });
                const data = await res.json();
                if (data.status === 'success') {
                    currentUser = { ...currentUser, ...data.user };
                    sessionStorage.setItem('smart_traffic_session', JSON.stringify({ user: currentUser, token: authToken }));
                    document.getElementById('userFullName').innerText = currentUser.full_name;
                    showProfileModal(false);
                } else {
                    alert(data.message || 'Không cập nhật được hồ sơ.');
                }
            }
            function showSettingsModal() {
                const modal = document.getElementById('genericModal');
                const isDark = document.body.classList.contains('dark-mode');
                document.getElementById('genericModalTitle').innerHTML = '<i class="ri-settings-4-line"></i> Cài đặt Hệ thống';
                document.getElementById('genericModalBody').innerHTML = `
                    <div style="text-align: left;">
                        <div class="cam-setting-item">
                            <span>Giao diện tối (Dark Mode)</span>
                            <label class="toggle-sw"><input type="checkbox" id="settingDarkMode" ${isDark ? 'checked' : ''}><span class="slider"></span></label>
                        </div>
                        <div class="cam-setting-item">
                            <span>Thông báo âm thanh</span>
                            <label class="toggle-sw"><input type="checkbox" id="settingSound" ${_alertSoundEnabled ? 'checked' : ''}><span class="slider"></span></label>
                        </div>
                        <div class="cam-setting-item">
                            <span>Tự động cập nhật dữ liệu</span>
                            <label class="toggle-sw"><input type="checkbox" id="settingAutoUpdate" checked><span class="slider"></span></label>
                        </div>
                        <button class="btn btn-primary" style="width: 100%; margin-top: 20px;" onclick="saveSettings()">Lưu thay đổi</button>
                    </div>
                `;
                document.getElementById('userDropdown').classList.add('hidden');
                modal.classList.add('active');
            }

            // Lưu cài đặt
            function saveSettings() {
                const isDark = document.getElementById('settingDarkMode').checked;
                if (isDark) {
                    document.body.classList.add('dark-mode');
                    localStorage.setItem('smart_traffic_darkmode', 'true');
                } else {
                    document.body.classList.remove('dark-mode');
                    localStorage.setItem('smart_traffic_darkmode', 'false');
                }
                
                _alertSoundEnabled = document.getElementById('settingSound').checked;
                
                closeGenericModal();
                showToast('Hệ thống', 'Đã lưu cài đặt thành công!', new Date().toLocaleTimeString());
            }

            let notificationBoxMode = 'inbox';

            function _notificationReadStorageKey() {
                return `smart_traffic_read_notifications_${currentUser?.username || 'guest'}`;
            }

            function _notificationKey(n) {
                if (n && n._key) return n._key;
                return encodeURIComponent([
                    n.plate || '',
                    n.approved_time || n.time || '',
                    n.detected_time || '',
                    n.message || '',
                ].join('|')).replace(/'/g, '%27');
            }

            function _readNotificationKeys() {
                try {
                    return new Set(JSON.parse(localStorage.getItem(_notificationReadStorageKey()) || '[]'));
                } catch (e) {
                    return new Set();
                }
            }

            function _saveReadNotificationKeys(keys) {
                localStorage.setItem(_notificationReadStorageKey(), JSON.stringify(Array.from(keys)));
            }

            function switchNotificationBox(mode, event) {
                if (event) event.stopPropagation();
                notificationBoxMode = mode === 'read' ? 'read' : 'inbox';
                checkNotifications();
            }

            function markNotificationRead(key, event) {
                if (event) event.stopPropagation();
                const keys = _readNotificationKeys();
                keys.add(key);
                _saveReadNotificationKeys(keys);
                checkNotifications();
            }

            async function deleteNotification(key, event) {
                if (event) event.stopPropagation();
                if (!currentUser || !currentUser.username || !key) return;
                try {
                    const response = await fetch("/notifications/delete", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ username: currentUser.username, key })
                    });
                    const data = await response.json();
                    if (data.status !== 'success') {
                        alert(data.message || 'Không xóa được thông báo.');
                        return;
                    }
                    if ((data.deleted || 0) <= 0) {
                        checkNotifications();
                        return;
                    }
                    const keys = _readNotificationKeys();
                    keys.delete(key);
                    _saveReadNotificationKeys(keys);
                    checkNotifications();
                } catch (e) {
                    alert('Lỗi kết nối khi xóa thông báo.');
                }
            }

            function openNotificationDetail(encodedPlate, key, event) {
                if (event) event.stopPropagation();
                const plate = decodeURIComponent(encodedPlate || '').trim().toUpperCase();
                if (key) {
                    const keys = _readNotificationKeys();
                    keys.add(key);
                    _saveReadNotificationKeys(keys);
                }
                document.getElementById('notiDropdown')?.classList.add('hidden');
                switchTab('search');
                setTimeout(() => {
                    const input = document.getElementById('searchPlate');
                    if (input) {
                        input.value = plate;
                        lookupPlate();
                    }
                }, 80);
            }

            async function checkNotifications() {
                if (!currentUser || !currentUser.username) return;
                try {
                    const res = await fetch(`/notifications?username=${encodeURIComponent(currentUser.username)}`, {
                        headers: { "Authorization": authToken }
                    });
                    const data = await res.json();
                    
                    const badge = document.getElementById('notiBadge');
                    const list = document.getElementById('notiList');
                    const inboxTab = document.getElementById('notiInboxTab');
                    const readTab = document.getElementById('notiReadTab');
                    const readKeys = _readNotificationKeys();
                    const notifications = Array.isArray(data) ? data : [];
                    const unreadCount = notifications.filter(n => !readKeys.has(_notificationKey(n))).length;
                    if (inboxTab) inboxTab.classList.toggle('active', notificationBoxMode === 'inbox');
                    if (readTab) readTab.classList.toggle('active', notificationBoxMode === 'read');
                    
                    if (unreadCount > 0) {
                        badge.innerText = unreadCount;
                        badge.classList.remove('hidden');
                    } else {
                        badge.classList.add('hidden');
                    }

                    const visibleNotifications = notifications.filter(n => {
                        const isRead = readKeys.has(_notificationKey(n));
                        return notificationBoxMode === 'read' ? isRead : !isRead;
                    });

                    if (visibleNotifications.length > 0) {
                        list.innerHTML = "";
                        [...visibleNotifications].reverse().forEach(n => {
                            const div = document.createElement('div');
                            const key = _notificationKey(n);
                            const approvedTime = n.approved_time || '';
                            const detectedTime = n.detected_time || (!approvedTime ? (n.time || '') : '');
                            const plate = n.plate || '';
                            const encodedPlate = encodeURIComponent(plate);
                            div.className = "noti-item";
                            div.innerHTML = `
                                <button class="noti-delete-btn" onclick="deleteNotification('${key}', event)" title="Xóa thông báo"><i class="ri-close-line"></i></button>
                                <div style="font-weight:700; color:var(--danger); font-size:0.78rem;"><i class="ri-error-warning-line"></i> Cảnh báo vi phạm</div>
                                <div style="margin-top:4px; font-size:0.75rem; color:var(--text2);">${n.message}</div>
                                ${n.fine ? `<div style="margin-top:4px; font-size:0.72rem; color:var(--text); font-weight:700;">Mức phạt: ${n.fine}</div>` : ''}
                                ${n.camera_location ? `<div style="font-size:0.68rem; color:var(--text3); margin-top:4px;">Vị trí: ${n.camera_location}</div>` : ''}
                                ${n.camera_direction ? `<div style="font-size:0.68rem; color:var(--text3); margin-top:2px;">Hướng camera: ${n.camera_direction}</div>` : ''}
                                ${approvedTime ? `<div style="font-size:0.68rem; color:var(--text3); margin-top:4px;">Duyệt lúc: ${approvedTime}</div>` : ''}
                                ${detectedTime ? `<div style="font-size:0.68rem; color:var(--text3); margin-top:2px;">Phát hiện lúc: ${detectedTime}</div>` : ''}
                                <div class="noti-actions">
                                    <button class="primary" onclick="openNotificationDetail('${encodedPlate}', '${key}', event)"><i class="ri-search-eye-line"></i> Chi tiết</button>
                                    ${notificationBoxMode === 'inbox'
                                        ? `<button onclick="markNotificationRead('${key}', event)"><i class="ri-check-line"></i> Đã đọc</button>`
                                        : `<button onclick="event.stopPropagation(); switchNotificationBox('inbox', event)"><i class="ri-inbox-line"></i> Hộp thư</button>`}
                                </div>
                            `;
                            list.appendChild(div);
                        });
                    } else {
                        const emptyText = notificationBoxMode === 'read' ? 'Chưa có thông báo đã đọc' : 'Không có thông báo mới';
                        list.innerHTML = `<p style="color:var(--text3); text-align:center; padding:20px; font-size:0.8rem;">${emptyText}</p>`;
                    }
                } catch (e) {
                    console.error("Lỗi kiểm tra thông báo");
                }
            }

            // Tự động kiểm tra thông báo sau mỗi 60 giây để giảm tải log Terminal
            setInterval(checkNotifications, 60000);

            // --- KIỂM DUYỆT VI PHẠM (MODERATION) ---
            let moderationMode = 'pending';

            function setModerationMode(mode) {
                moderationMode = mode;
                const pendingBtn = document.getElementById('moderationPendingBtn');
                const monitorBtn = document.getElementById('moderationMonitorBtn');
                if (pendingBtn && monitorBtn) {
                    pendingBtn.className = mode === 'pending' ? 'btn btn-sm' : 'btn btn-ghost btn-sm';
                    monitorBtn.className = mode === 'monitoring' ? 'btn btn-sm' : 'btn btn-ghost btn-sm';
                }
                loadPendingViolations();
            }

            function mediaStaticUrl(path) {
                if (!path) return "";
                let clean = String(path).replaceAll('\\\\', '/').trim();
                if (clean.startsWith('http://') || clean.startsWith('https://')) return clean;
                clean = clean.replace(/^D:\/DATT\//i, '').replace(/^\/+/, '');
                if (clean.startsWith('violation_evidence/')) return '/static/' + clean;
                if (clean.startsWith('pending_review/')) return '/static/' + clean;
                if (clean.startsWith('Data/Camera_Inbox/')) return '/static/' + clean;
                return clean;
            }

            function evidenceThumb(path, label) {
                const url = mediaStaticUrl(path);
                if (!url) return `<span style="color:var(--text3);">Không có</span>`;
                return `<img src="${url}" alt="${label}" class="evidence-thumb" onclick="openZoomModal('${url}')" />`;
            }

            function openEvidenceImage(encodedUrl) {
                const url = decodeURIComponent(encodedUrl || '');
                if (url) openZoomModal(url);
            }

            function evidenceActionButton(path, label, icon, variant = "ghost") {
                const url = mediaStaticUrl(path);
                if (!url) return `<span style="color:var(--text3); font-size:0.78rem;">Không có</span>`;
                const safeUrl = _escapeHtml(url);
                const encodedUrl = encodeURIComponent(url);
                const safeLabel = _escapeHtml(label);
                const safeIcon = _escapeHtml(icon);
                if (variant === "image") {
                    return `<button type="button" class="btn btn-ghost btn-sm" onclick="openEvidenceImage('${encodedUrl}')"><i class="${safeIcon}"></i> ${safeLabel}</button>`;
                }
                return `<a href="${safeUrl}" target="_blank" rel="noopener" class="btn btn-danger btn-sm"><i class="${safeIcon}"></i> ${safeLabel}</a>`;
            }

            async function loadPendingViolations() {
                const listEl = document.getElementById('pendingViolationsList');
                if (!listEl) return;
                
                listEl.innerHTML = `<p style="text-align:center; color:var(--text3); padding:20px; font-size:0.85rem;">⌛ Đang tải dữ liệu...</p>`;
                try {
                    const endpoint = moderationMode === 'monitoring' ? "/monitoring-violations" : "/pending-violations";
                    const res = await fetch(endpoint, {
                        headers: { "Authorization": authToken }
                    });
                    if (!res.ok) {
                        listEl.innerHTML = `<p style="text-align:center; color:var(--danger); padding:20px;">❌ Bạn không có quyền truy cập!</p>`;
                        return;
                    }
                    const data = await res.json();

                    const dateFilter = document.getElementById('moderationDatePicker') ? document.getElementById('moderationDatePicker').value : '';
                    let filteredData = data;
                    if (dateFilter) {
                        // dateFilter is YYYY-MM-DD. v.time is HH:MM:SS DD/MM/YYYY
                        const parts = dateFilter.split('-'); // [YYYY, MM, DD]
                        if (parts.length === 3) {
                            const filterStr = `${parts[2]}/${parts[1]}/${parts[0]}`;
                            filteredData = data.filter(v => v.time && v.time.includes(filterStr));
                        }
                    }

                    const knownCount = filteredData.filter(v => v.owner && v.owner !== 'Không xác định').length;
                    const unknownCount = Math.max(filteredData.length - knownCount, 0);
                    const totalEl = document.getElementById('moderationTotalCount');
                    const knownEl = document.getElementById('moderationKnownCount');
                    const unknownEl = document.getElementById('moderationUnknownCount');
                    if (totalEl) totalEl.textContent = filteredData.length;
                    if (knownEl) knownEl.textContent = knownCount;
                    if (unknownEl) unknownEl.textContent = unknownCount;

                    if (!filteredData || filteredData.length === 0) {
                        listEl.innerHTML = `
                            <div style="background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.2); padding:24px; border-radius:12px; text-align:center;">
                                <i class="ri-checkbox-circle-line" style="font-size:2.5rem; color:var(--success); display:block; margin-bottom:8px;"></i>
                                <h3 style="color:var(--success); font-size:0.95rem;">${moderationMode === 'monitoring' ? 'Không có clip theo dõi nào cần kiểm tra.' : 'Tuyệt vời! Không có vi phạm nào đang chờ duyệt.'}</h3>
                            </div>
                        `;
                        return;
                    }
                    
                    if (moderationMode === 'monitoring') {
                        let html = `<table class="moderation-table">
                                <thead>
                                    <tr>
                                        <th>Thời gian</th>
                                        <th>Video</th>
                                        <th>Lỗi vi phạm</th>
                                        <th>Biển số AI</th>
                                        <th>Vị trí camera</th>
                                        <th>Chủ xe</th>
                                        <th>Kiểm duyệt</th>
                                    </tr>
                                </thead>
                                <tbody>`;
                        filteredData.forEach(v => {
                            const mediaUrl = mediaStaticUrl(v.media || v.path);
                            const mediaLink = mediaUrl ? `<a href="${mediaUrl}" target="_blank" class="btn btn-ghost btn-sm"><i class="ri-movie-line"></i> Xem</a>` : `<span style="color:var(--text3); font-weight:700;">Không có</span>`;
                            const ownerKnown = v.owner && v.owner !== 'Không xác định';
                            const ownerHtml = `<span class="owner-status ${ownerKnown ? 'known' : 'unknown'}"><i class="${ownerKnown ? 'ri-user-follow-line' : 'ri-error-warning-line'}"></i>${v.owner || 'Không xác định'}</span>`;
                            html += `
                                <tr data-monitor-path="${encodeURIComponent(v.path || v.media)}">
                                    <td style="font-weight:700;">${v.time}</td>
                                    <td>${mediaLink}</td>
                                    <td>${v.violation || 'Xe biến mất khỏi khung hình'}</td>
                                    <td><span class="plate-badge">${v.plate || 'UNKNOWN'}</span></td>
                                    <td style="max-width:180px; white-space:normal; line-height:1.35;">${_escapeHtml(v.camera_address || v.camera_id || 'Chưa cấu hình')}</td>
                                    <td>${ownerHtml}</td>
                                    <td>
                                        <div class="moderation-actions">
                                            <button class="btn btn-success btn-sm" onclick="promoteMonitoringViolation('${encodeURIComponent(v.path || v.media)}')"><i class="ri-arrow-right-circle-line"></i> Chuyển chờ duyệt</button>
                                            <button class="btn btn-danger btn-sm" onclick="ignoreMonitoringViolation('${encodeURIComponent(v.path || v.media)}')"><i class="ri-close-line"></i> Không vi phạm</button>
                                        </div>
                                    </td>
                                </tr>
                            `;
                        });
                        html += `</tbody></table>`;
                        listEl.innerHTML = html;
                        return;
                    }

                    let html = `<table class="moderation-table">
                                <thead>
                                    <tr>
                                        <th>Thời gian</th>
                                        <th>Video</th>
                                        <th>Ảnh toàn cảnh</th>
                                        <th>Ảnh biển số</th>
                                        <th>Lỗi vi phạm</th>
                                        <th>Biển số AI</th>
                                        <th>Vị trí camera</th>
                                        <th>Chủ xe</th>
                                        <th>Kiểm duyệt</th>
                                    </tr>
                                </thead>
                                <tbody>`;
                    filteredData.forEach(v => {
                        const mediaUrl = mediaStaticUrl(v.media);
                        const mediaLink = mediaUrl ? `<a href="${mediaUrl}" target="_blank" class="btn btn-ghost btn-sm"><i class="ri-movie-line"></i> Xem</a>` : `<span style="color:var(--text3); font-weight:700;">Đang lưu...</span>`;
                        const fullImgHtml = evidenceThumb(v.full_image_ref, 'Ảnh toàn cảnh');
                        const plateImgHtml = evidenceThumb(v.plate_image_ref, 'Ảnh biển số');
                        const ownerKnown = v.owner && v.owner !== 'Không xác định';
                        const ownerHtml = `<span class="owner-status ${ownerKnown ? 'known' : 'unknown'}"><i class="${ownerKnown ? 'ri-user-follow-line' : 'ri-error-warning-line'}"></i>${v.owner || 'Không xác định'}</span>`;

                        html += `
                            <tr id="pending_row_${v.id}" style="font-weight:700;">
                                <td>${v.time}<br><span style="color:var(--text3);">${_escapeHtml(v.camera_name || v.camera_id || '')}</span></td>
                                <td>${mediaLink}</td>
                                <td>${fullImgHtml}</td>
                                <td>${plateImgHtml}</td>
                                <td>
                                    <span class="plate-edit-wrap">
                                        <select class="plate-edit-input" id="violation_${v.id}" style="padding:4px; max-width:140px; font-weight:700;">
                                            <option value="" ${!v.violation ? 'selected' : ''}>-- Chọn lỗi --</option>
                                            <option value="Vượt đèn đỏ" ${v.violation === 'Vượt đèn đỏ' ? 'selected' : ''}>Vượt đèn đỏ</option>
                                            <option value="Đi ngược chiều" ${v.violation === 'Đi ngược chiều' ? 'selected' : ''}>Đi ngược chiều</option>
                                        </select>
                                        <button class="icon-save-btn" onclick="updatePendingViolationType('${v.id}')" title="Lưu lỗi sửa"><i class="ri-save-line"></i></button>
                                    </span>
                                </td>
                                <td>
                                    <span class="plate-edit-wrap">
                                        <input class="plate-edit-input" type="text" id="plate_${v.id}" value="${v.plate}" style="font-weight:700;">
                                        <button class="icon-save-btn" onclick="updatePendingPlate('${v.id}')" title="Lưu biển số sửa"><i class="ri-save-line"></i></button>
                                    </span>
                                </td>
                                <td style="max-width:180px; white-space:normal; line-height:1.35;">${_escapeHtml(v.camera_address || v.camera_id || 'Chưa cấu hình')}</td>
                                <td>${ownerHtml}</td>
                                <td>
                                    <div class="moderation-actions">
                                    <button class="btn btn-success btn-sm" onclick="approveViolation('${v.id}')"><i class="ri-check-line"></i> Duyệt</button>
                                    <button class="btn btn-danger btn-sm" onclick="rejectViolation('${v.id}')"><i class="ri-close-line"></i> Loại bỏ</button>
                                    </div>
                                </td>
                            </tr>
                        `;
                    });
                    html += `</tbody></table>`;
                    listEl.innerHTML = html;
                } catch (e) {
                    listEl.innerHTML = `<p style="text-align:center; color:var(--danger); padding:20px;">❌ Lỗi kết nối máy chủ!</p>`;
                }
            }
            
            async function updatePendingPlate(id) {
                const newPlate = document.getElementById('plate_' + id).value;
                try {
                    await fetch("/update-pending-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ id: id, new_plate: newPlate })
                    });
                    loadPendingViolations(); // Refresh
                } catch (e) { alert("Lỗi kết nối!"); }
            }

            async function updatePendingViolationType(id) {
                const newViolation = document.getElementById('violation_' + id).value;
                try {
                    await fetch("/update-pending-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ id: id, new_violation: newViolation })
                    });
                    loadPendingViolations(); // Refresh
                } catch (e) { alert("Lỗi kết nối!"); }
            }

            function removeModerationRow(row) {
                if (row) row.remove();
                const totalEl = document.getElementById('moderationTotalCount');
                const knownEl = document.getElementById('moderationKnownCount');
                const unknownEl = document.getElementById('moderationUnknownCount');
                const total = Math.max((parseInt(totalEl?.textContent || '0', 10) || 0) - 1, 0);
                if (totalEl) totalEl.textContent = String(total);
                if (row) {
                    const known = row.querySelector('.owner-status.known') !== null;
                    const targetEl = known ? knownEl : unknownEl;
                    if (targetEl) targetEl.textContent = String(Math.max((parseInt(targetEl.textContent || '0', 10) || 0) - 1, 0));
                }
                const listEl = document.getElementById('pendingViolationsList');
                if (listEl && !listEl.querySelector('tbody tr')) {
                    listEl.innerHTML = `
                        <div style="background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.2); padding:24px; border-radius:12px; text-align:center;">
                            <i class="ri-checkbox-circle-line" style="font-size:2.5rem; color:var(--success); display:block; margin-bottom:8px;"></i>
                            <h3 style="color:var(--success); font-size:0.95rem;">${moderationMode === 'monitoring' ? 'Không có clip theo dõi nào cần kiểm tra.' : 'Tuyệt vời! Không có vi phạm nào đang chờ duyệt.'}</h3>
                        </div>
                    `;
                }
            }

            async function promoteMonitoringViolation(encodedPath) {
                const mediaPath = decodeURIComponent(encodedPath || '');
                if (!mediaPath) return;
                try {
                    const res = await fetch("/promote-monitoring-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ media_path: mediaPath })
                    });
                    const data = await res.json();
                    if (data.status !== 'success') alert(data.message || 'Không chuyển được clip.');
                    else removeModerationRow(document.querySelector(`tr[data-monitor-path="${encodedPath}"]`));
                } catch (e) { alert("Lỗi kết nối!"); }
            }

            async function ignoreMonitoringViolation(encodedPath) {
                const mediaPath = decodeURIComponent(encodedPath || '');
                if (!mediaPath) return;
                try {
                    const res = await fetch("/ignore-monitoring-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ media_path: mediaPath })
                    });
                    const data = await res.json();
                    if (data.status !== 'success') alert(data.message || 'Không cập nhật được clip.');
                    else removeModerationRow(document.querySelector(`tr[data-monitor-path="${encodedPath}"]`));
                } catch (e) { alert("Lỗi kết nối!"); }
            }
            
            async function approveViolation(id) {
                try {
                    const res = await fetch("/approve-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ id: id })
                    });
                    const data = await res.json();
                    if(data.status === 'success') removeModerationRow(document.getElementById('pending_row_' + id));
                    else alert(data.message);
                } catch (e) { alert("Lỗi kết nối!"); }
            }
            
            async function rejectViolation(id) {
                try {
                    await fetch("/reject-violation", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "Authorization": authToken },
                        body: JSON.stringify({ id: id })
                    });
                    removeModerationRow(document.getElementById('pending_row_' + id));
                } catch (e) { alert("Lỗi kết nối!"); }
            }

            // --- Tra cứu vi phạm (kết nối Google Sheet thật) ---
            async function lookupPlate() {
                const plate = document.getElementById('searchPlate').value.trim().toUpperCase();
                const res = document.getElementById('searchResult');
                if (!plate) return;

                res.innerHTML = `<p style="color:var(--text3); text-align:center; padding:20px;">⌛ Đang tra cứu biển số <b>${plate}</b>...</p>`;

                try {
                    const response = await fetch(`/violations?plate=${encodeURIComponent(plate)}`);
                    const data = await response.json();

                    if (data.violations && data.violations.length > 0) {
                        let html = `
                            <div style="background:rgba(239,68,68,0.08); border:1px solid rgba(239,68,68,0.2); border-left:3px solid var(--danger); padding:14px 16px; border-radius:12px; margin-bottom:16px;">
                                <h3 style="color:var(--danger); font-size:0.9rem;">⚠️ Xe <b>${plate}</b> có <b>${data.violations.length}</b> lần vi phạm</h3>
                            </div>
                            <div style="width:100%; overflow-x:auto; border:1px solid var(--border2); border-radius:12px;">
                            <table style="min-width:1200px; width:100%; border-collapse:collapse; font-size:0.78rem;">
                                <thead>
                                    <tr>
                                        <th style="padding:10px 12px; text-align:left; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Thời gian</th>
                                        <th style="padding:10px 12px; text-align:left; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Biển số</th>
                                        <th style="padding:10px 12px; text-align:left; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Lỗi vi phạm</th>
                                        <th style="padding:10px 12px; text-align:left; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Chủ xe</th>
                                        <th style="padding:10px 12px; text-align:center; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Chứng cứ</th>
                                        <th style="padding:10px 12px; text-align:left; color:var(--text3); font-size:0.62rem; text-transform:uppercase; letter-spacing:0.08em; border-bottom:1px solid var(--border2);">Kiểm duyệt</th>
                                    </tr>
                                </thead>
                                <tbody>
                        `;
                        data.violations.forEach(v => {
                            const mediaBtn = evidenceActionButton(v.media, "Video", "ri-video-fill");
                            const fullImageBtn = evidenceActionButton(v.full_image, "Toàn cảnh", "ri-image-line", "image");
                            const plateImageBtn = evidenceActionButton(v.plate_image, "Biển số", "ri-gallery-view-2", "image");
                            const vehicleInfo = [
                                v.vehicle_brand,
                                v.vehicle_model,
                                v.vehicle_color,
                                v.vehicle_class
                            ].filter(Boolean).join(' · ') || '-';
                            const reviewInfo = [
                                v.status,
                                v.reviewer ? `Người duyệt: ${v.reviewer}` : '',
                                v.reviewed_time ? `Lúc: ${v.reviewed_time}` : ''
                            ].filter(Boolean).join('<br>');
                            html += `
                                <tr style="border-bottom:1px solid var(--border);">
                                    <td style="padding:10px 12px; color:var(--text2); max-width:200px; line-height:1.35;">
                                        <div style="font-weight:500; color:var(--text);">${_escapeHtml(v.time || '-')}</div>
                                        <div style="font-size:0.7rem; color:var(--text3); margin-top:4px;"><i class="ri-map-pin-line"></i> ${_escapeHtml(v.camera_location || '-')}</div>
                                        ${v.camera_direction ? `<div style="font-size:0.7rem; color:var(--text3); margin-top:2px;"><i class="ri-direction-line"></i> Hướng: ${_escapeHtml(v.camera_direction)}</div>` : ''}
                                    </td>
                                    <td style="padding:10px 12px; line-height:1.35;">
                                        <strong style="color:var(--text); font-size:0.95rem; letter-spacing:1px;">${_escapeHtml(v.plate || '-')}</strong>
                                        <div style="font-size:0.7rem; color:var(--text3); margin-top:4px;">${_escapeHtml(vehicleInfo)}</div>
                                    </td>
                                    <td style="padding:10px 12px; line-height:1.35;">
                                        <span style="color:var(--danger); font-weight:600;">${_escapeHtml(v.violation || '-')}</span>
                                        <div style="font-size:0.7rem; color:var(--text3); margin-top:4px;">Phạt: ${_escapeHtml(v.fine || '-')}</div>
                                    </td>
                                    <td style="padding:10px 12px; color:var(--text2); max-width:220px; line-height:1.35;">
                                        <div style="font-weight:600; color:var(--text); margin-bottom:4px;">${_escapeHtml(v.owner || '-')}</div>
                                        <div style="font-size:0.7rem; color:var(--text3); display:flex; flex-direction:column; gap:2px;">
                                            ${v.owner_national_id || v.owner_citizen_id ? `<span><i class="ri-id-card-line"></i> CCCD: ${_escapeHtml(v.owner_national_id || v.owner_citizen_id)}</span>` : ''}
                                            ${v.owner_licenses && v.owner_licenses.length > 0 ? `<span><i class="ri-steering-2-line"></i> GPLX: ${_escapeHtml(v.owner_licenses[0].license_no || '')}</span>` : ''}
                                        </div>
                                    </td>
                                    <td style="padding:10px 12px; text-align:center;">
                                        <div style="display:flex; gap:6px; justify-content:center;">${mediaBtn}${fullImageBtn}${plateImageBtn}</div>
                                    </td>
                                    <td style="padding:10px 12px; color:var(--text2); line-height:1.35;">${reviewInfo || '-'}</td>
                                </tr>
                            `;
                        });
                        html += `</tbody></table></div>`;
                        res.innerHTML = html;
                    } else {
                        res.innerHTML = `
                            <div style="background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.2); border-left:3px solid var(--success); padding:20px; border-radius:12px; text-align:center;">
                                <i class="ri-checkbox-circle-line" style="font-size:2.5rem; color:var(--success); display:block; margin-bottom:8px;"></i>
                                <h3 style="color:var(--success); font-size:0.9rem;">✅ Xe <b>${plate}</b> chưa có vi phạm nào trong hệ thống.</h3>
                            </div>
                        `;
                    }
                } catch (e) {
                    res.innerHTML = `<p style="color:var(--danger); padding:20px;">❌ Lỗi kết nối máy chủ!</p>`;
                }
            }

        </script>

        <script>
        // ===== CAMERA MODAL LOGIC =====

        let _hudClockTimer = null;
        let _violationCount = 0;

        // ========= MỞ / ĐÓNG MODAL =========
        function openCameraModal(card) {
            currentCameraId = card.getAttribute('data-cam-id') || null;
            const video = card.querySelector('video');
            if (!video) return;
            const camName = card.querySelector('.cam-overlay')?.textContent.trim() || 'Camera';
            const province = card.getAttribute('data-province') || '';
            const district = card.getAttribute('data-district') || '';
            const ward = card.getAttribute('data-ward') || '';
            
            let fullTitle = camName;
            let parts = [ward, district, province].filter(Boolean);
            if (parts.length > 0) {
                fullTitle += ` - ${parts.join(', ')}`;
            }

            const dirs = {
                "van_quan": "Đường Tố Hữu, chiều Hà Đông đi Thanh Xuân",
                "tan_phong": "Chiều Nguyễn Văn Linh đi cầu Phú Mỹ",
                "la_khe": "Chiều Lê Trọng Tấn đi Quang Trung",
                "trung_van": "Chiều Tố Hữu đi Lê Văn Lương",
                "thanh_xuan_trung": "Chiều Khuất Duy Tiến đi Ngã Tư Sở",
                "van_phuc": "Chiều Vạn Phúc đi Tố Hữu",
                "my_dinh": "Chiều Phạm Hùng đi Mai Dịch",
                "thanh_xuan_bac": "Chiều Khuất Duy Tiến đi Phạm Hùng",
                "me_tri": "Chiều Đại lộ Thăng Long đi Trần Duy Hưng",
                "trung_hoa": "Chiều Trần Duy Hưng đi Nguyễn Chí Thanh"
            };
            if (currentCameraId && dirs[currentCameraId]) {
                fullTitle += ` &nbsp;<span style="color:var(--text3); font-size:0.85em; font-weight:400;">(Hướng: ${dirs[currentCameraId]})</span>`;
            }

            document.getElementById('modalCamName').innerHTML = fullTitle;
            document.getElementById('modalCamClock').textContent = '';

            const modalVid = document.getElementById('modalVideo');
            modalVid.src = video.src;
            modalVid.play();

            // Đóng settings panel nếu đang mở
            document.getElementById('settingsPanel').classList.remove('open');

            // Khôi phục danh sách vi phạm đã phát hiện của camera này
            _lastVehiclePanelRender = 0;
            _lastVehiclePanelSignature = "";
            _renderViolationCache(currentCameraId);

            // Reset số xe
            ['vehCar','vehMoto','vehTruck','vehBus','vehBike'].forEach(id => document.getElementById(id).textContent = '0');

            // Đặt đèn xanh mặc định
            setTrafficLight('green');

            // Khởi động HUD clock
            _hudClockTimer = setInterval(updateHudClock, 1000);
            updateHudClock();

            // Hiện modal
            document.getElementById('cameraModal').classList.add('active');
            if (currentCameraId) checkAndUpdateAIToggle(currentCameraId);

            // Mock data: 2-3 xe vi phạm (chờ tich hop tracker thật thi xoa)
            const _fmt = d => d.getHours().toString().padStart(2,'0') + ':' + d.getMinutes().toString().padStart(2,'0') + ':' + d.getSeconds().toString().padStart(2,'0');
        }

        async function checkAndUpdateAIToggle(camId) {
            try {
                const res = await fetch('/tracker-status');
                if (!res.ok) return;
                const allStatus = await res.json();
                const camStatus = allStatus[camId];
                const checkbox = document.querySelector('.cam-settings-inner input[type="checkbox"][onchange*="toggleDetection"]');
                const modalVid = document.getElementById('modalVideo');
                const modalStr = document.getElementById('modalStream');
                if (checkbox && camStatus) {
                    checkbox.checked = !!camStatus.is_running;
                }
                const recCheckbox = document.querySelector('.cam-settings-inner input[type="checkbox"][onchange*="toggleRecording"]');
                if (recCheckbox && camStatus) {
                    recCheckbox.checked = !!camStatus.is_recording;
                }
                const lineCheckbox = document.querySelector('.cam-settings-inner input[type="checkbox"][onchange*="toggleShowLines"]');
                if (lineCheckbox) {
                    toggleShowLines(lineCheckbox);
                    if (camStatus.is_running) {
                        modalVid.style.display = 'none';
                        modalStr.src = '/video-feed/' + camId;
                        modalStr.style.display = 'block';
                    } else {
                        modalStr.style.display = 'none';
                        modalStr.src = '';
                        modalVid.style.display = 'block';
                    }
                }
                const hudFps = document.querySelector('.cam-hud-fps');
                if (hudFps && camStatus) {
                    hudFps.textContent = camStatus.is_running ? 'AI DETECT: ON' : 'AI DETECT: OFF';
                }
            } catch (err) {
                console.warn('Could not fetch tracker status:', err);
            }
        }

        function closeCameraModal() {
            document.getElementById('cameraModal').classList.remove('active');
            const v = document.getElementById('modalVideo');
            v.pause(); v.src = '';
            const stream = document.getElementById('modalStream');
            if (stream) {
                stream.onload = null;
                stream.src = '';
                stream.style.display = 'none';
            }
            currentCameraId = null;

            if (_hudClockTimer) { clearInterval(_hudClockTimer); _hudClockTimer = null; }
        }

        function closeCameraModalOnBg(e) {
            if (e.target === document.getElementById('cameraModal')) closeCameraModal();
        }

        document.addEventListener('keydown', e => { if (e.key === 'Escape') closeCameraModal(); });

        // ========= HUD CLOCK =========
        function updateHudClock() {
            const now = new Date();
            const ts = now.toLocaleDateString('vi-VN') + '  ' +
                now.toLocaleTimeString('vi-VN', {hour12:false});
            const el = document.getElementById('camHudClock');
            if (el) el.textContent = ts;
        }

        // ========= SNAPSHOT =========
        function snapshotCamera() {
            const video = document.getElementById('modalVideo');
            const canvas = document.createElement('canvas');
            canvas.width = video.videoWidth || 1280;
            canvas.height = video.videoHeight || 720;
            canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
            const link = document.createElement('a');
            const name = document.getElementById('modalCamName').textContent.trim().replace(/\s+/g,'-');
            link.download = 'SmartTraffic-' + name + '-' + Date.now() + '.png';
            link.href = canvas.toDataURL('image/png');
            link.click();
            showToast('📷 Đã lưu ảnh chụp màn hình', 'success');
        }

        // ========= FULLSCREEN =========
        function fullscreenCamera() {
            const wrap = document.getElementById('camVideoWrap');
            if (wrap.requestFullscreen) wrap.requestFullscreen();
            else if (wrap.webkitRequestFullscreen) wrap.webkitRequestFullscreen();
        }

        // ========= ĐÈN TÍN HIỆU =========
        function setTrafficLight(state) {
            // state: 'red' | 'yellow' | 'green'
            const labels = { red: 'Đèn Đỏ – Dừng lại', yellow: 'Đèn Vàng – Chú ý', green: 'Đèn Xanh – Đi thẳng' };
            ['tlRed','tlYellow','tlGreen'].forEach(id => document.getElementById(id).classList.remove('on'));
            document.getElementById('tl' + state.charAt(0).toUpperCase() + state.slice(1)).classList.add('on');
            document.getElementById('tlLabel').textContent = labels[state] || '';
        }

        // ========= THÊM CARD VI PHẠM (layout ảnh mẫu) =========
        function addViolationCard(plate, violationType, timeStr, fullImgBase64, plateImgBase64, violationKey = "", shouldCache = true) {
            const list = document.getElementById('violationList');
            const empty = document.getElementById('violEmpty');
            const stableKey = violationKey || `${plate}:${violationType}:${timeStr}`;
            if (_displayedViolationKeys.has(stableKey)) return;
            _displayedViolationKeys.add(stableKey);
            if (shouldCache && currentCameraId) {
                _rememberViolationCard(currentCameraId, {
                    key: stableKey,
                    plate: plate || 'UNKNOWN',
                    violation: violationType || 'Vi phạm',
                    time: timeStr || '',
                    fullImage: fullImgBase64 || '',
                    plateImage: plateImgBase64 || '',
                });
            }
            if (empty) empty.remove();

            _violationCount++;
            document.getElementById('violCount').textContent = String(_violationCount);

            const isViol = violationType && violationType !== 'Không vi phạm';
            const card = document.createElement('div');
            card.className = 'cam-viol-card';
            
            // Setup full image src
            let fullImgSrc = fullImgBase64 ? `data:image/jpeg;base64,${fullImgBase64}` : '';
            let plateImgSrc = plateImgBase64 ? `data:image/jpeg;base64,${plateImgBase64}` : '';
            const safePlate = _escapeHtml(plate || 'UNKNOWN');
            const safeViolation = _escapeHtml(violationType || 'Vi phạm');
            const safeTime = _escapeHtml(timeStr || '');

            card.innerHTML = `
                <div class="cam-viol-photo" ${fullImgSrc ? `onclick="openZoomModal('${fullImgSrc}')" style="cursor:zoom-in;"` : ''}>
                    ${fullImgSrc 
                        ? `<img src="${fullImgSrc}" style="width:100%; height:100%; object-fit:cover;">` 
                        : '<i class="ri-car-line cam-viol-photo-icon"></i>'}
                </div>
                <div class="cam-viol-body">
                    <div class="cam-viol-left">
                        <div class="cam-viol-col-header">Biển số</div>
                        <div class="cam-viol-plate-box" ${plateImgSrc ? `onclick="openZoomModal('${plateImgSrc}')" style="cursor:zoom-in; overflow:hidden;"` : ''}>
                            ${plateImgSrc 
                                ? `<img src="${plateImgSrc}" style="width:100%; height:100%; object-fit:contain;">` 
                                : `<span style="font-size:0.78rem; font-weight:900; color:#fde047; font-family:monospace;">${safePlate}</span>`}
                        </div>
                        <div class="cam-viol-plate-text">${safePlate}</div>
                    </div>
                    <div class="cam-viol-right">
                        <div class="cam-viol-col-header">Lỗi vi phạm</div>
                        <div class="cam-viol-badge-box ${isViol ? '' : 'ok'}">${safeViolation}</div>
                        <div class="cam-viol-time-box">${safeTime}</div>
                    </div>
                </div>
            `;
            list.insertBefore(card, list.firstChild);
        }

        function openZoomModal(src) {
            document.getElementById('zoomModalImg').src = src;
            document.getElementById('imageZoomModal').classList.add('show');
        }
        function closeZoomModal() {
            document.getElementById('imageZoomModal').classList.remove('show');
            document.getElementById('zoomModalImg').src = '';
        }

        // ========= SETTINGS TOGGLE =========
        function toggleSettings() {
            document.getElementById('settingsPanel').classList.toggle('open');
        }
        async function toggleDetection(el) {
            if (!currentCameraId) {
                alert('Camera identity unknown. Please reopen this camera.');
                el.checked = !el.checked;
                return;
            }
            if (!currentUser || currentUser.role !== 'admin') {
                alert('Only Administrators can enable/disable AI analysis.');
                el.checked = !el.checked;
                return;
            }

            const endpoint = el.checked ? '/start-ai' : '/stop-ai';
            try {
                const res = await fetch(endpoint, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': authToken,
                    },
                    body: JSON.stringify({ camera_id: currentCameraId }),
                });
                const data = await res.json();
                if (!res.ok) {
                    el.checked = !el.checked;
                    _notify(data.detail || 'Failed to change AI state.');
                    return;
                }
                const hudFps = document.querySelector('.cam-hud-fps');
                if (hudFps) hudFps.textContent = el.checked ? 'AI DETECT: ON' : 'AI DETECT: OFF';
                
                const modalVid = document.getElementById('modalVideo');
                const modalStr = document.getElementById('modalStream');
                if (el.checked) {
                    modalStr.onload = function() {
                        modalVid.style.display = 'none';
                        modalStr.style.display = 'block';
                        modalStr.onload = null;
                    };
                    modalStr.src = '/video-feed/' + currentCameraId;
                } else {
                    modalStr.onload = null;
                    modalStr.style.display = 'none';
                    modalStr.src = '';
                    modalVid.style.display = 'block';
                }
                
                _updateCameraGridBadge(currentCameraId, el.checked);
                _notify(data.message || 'AI state updated.');
            } catch (err) {
                el.checked = !el.checked;
                _notify('Network error: ' + err.message);
            }
        }

        function downloadCSV() {
            if (!currentCameraId) return;
            window.open('/download-csv/' + currentCameraId, '_blank');
        }

        function _notify(message) {
            try {
                // Notifications disabled per user request
            } catch (err) {
                alert(message);
            }
        }

        function _updateCameraGridBadge(camId, isOn) {
            const card = document.querySelector(`[data-cam-id="${camId}"]`);
            if (!card) return;
            const badge = card.querySelector('.status-badge');
            if (!badge) return;
            badge.className = 'status-badge ' + (isOn ? 'crowded' : 'normal');
            badge.innerHTML = isOn
                ? '<i class="ri-cpu-line"></i> AI Active'
                : '<i class="ri-pause-circle-line"></i> AI Off';
        }
        function toggleHUD(el) {
            const hud = document.querySelector('.cam-hud');
            if (hud) hud.style.display = el.checked ? 'flex' : 'none';
        }

        // ========= CAMERA ZONE DRAWING =========
        const DRAW_STEPS = [
            { id: 'red_roi', label: 'Bước 1: Vùng Đèn Đỏ', type: 'rect', color: '#ef4444' },
            { id: 'yellow_roi', label: 'Bước 2: Vùng Đèn Vàng', type: 'rect', color: '#f59e0b' },
            { id: 'green_roi', label: 'Bước 3: Vùng Đèn Xanh', type: 'rect', color: '#22c55e' },
            { id: 'stop_line', label: 'Bước 4: Vạch Dừng', type: 'line2', color: '#ffffff' },
            { id: 'approach_zone', label: 'Bước 5: Vùng Tiếp Cận', type: 'polygon', color: '#f59e0b' },
            { id: 'intersection_zone', label: 'Bước 6: Vùng Ngã Tư', type: 'polygon', color: '#a855f7' },
            { id: 'straight_exit_zone', label: 'Bước 7: Hướng Đi Thẳng', type: 'line2', color: '#fbbf24' },
            { id: 'left_exit_zone', label: 'Bước 8: Hướng Rẽ Trái', type: 'line2', color: '#ec4899' },
            { id: 'right_exit_zone', label: 'Bước 9: Hướng Rẽ Phải', type: 'line2', color: '#34d399' },
            { id: 'right_turn_lane', label: 'Bước 10: Làn Rẽ Phải', type: 'polygon', color: '#0ea5e9' },
            { id: 'left_turn_lane', label: 'Bước 11: Làn Rẽ Trái', type: 'polygon', color: '#c026d3' },
            { id: 'right_arrow_roi', label: 'Bước 12: Đèn Rẽ Phải', type: 'rect', color: '#0ea5e9' },
            { id: 'left_arrow_roi', label: 'Bước 13: Đèn Rẽ Trái', type: 'rect', color: '#c026d3' },
        ];

        let drawState = {
            step: 0,
            drawn: {},
            frameW: 0,
            frameH: 0,
            mouseDown: null,
            currentPoints: [],
            bgImage: null,
        };

        function toggleDrawMode() {
            if (!currentCameraId) { alert('Open a camera first.'); return; }
            if (!currentUser || currentUser.role !== 'admin') {
                alert('Only Admins can configure camera zones.');
                return;
            }
            openDrawModal(currentCameraId);
        }

        async function openDrawModal(camId) {
            let frameData;
            try {
                const res = await fetch(`/camera-preview-frame?camera_id=${encodeURIComponent(camId)}`);
                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    _notify(err.detail || 'Could not load camera frame.');
                    return;
                }
                frameData = await res.json();
            } catch (err) {
                _notify('Network error loading frame: ' + err.message);
                return;
            }

            drawState = {
                step: 0,
                drawn: {},
                frameW: frameData.width,
                frameH: frameData.height,
                mouseDown: null,
                currentPoints: [],
                bgImage: null,
            };

            try {
                const cfgRes = await fetch(`/get-camera-config?camera_id=${encodeURIComponent(camId)}`);
                const cfg = await cfgRes.json();
                if (cfg.configured) {
                    DRAW_STEPS.forEach(step => {
                        if (cfg[step.id] && cfg[step.id].length) drawState.drawn[step.id] = cfg[step.id];
                    });
                }
            } catch (err) {}

            const modal = document.getElementById('drawConfigModal');
            const canvas = document.getElementById('drawCanvas');
            const img = new Image();
            img.onload = () => {
                drawState.bgImage = img;
                canvas.width = drawState.frameW;
                canvas.height = drawState.frameH;
                const maxW = Math.min(window.innerWidth * 0.88, drawState.frameW);
                const maxH = Math.min(window.innerHeight * 0.70, drawState.frameH);
                const scale = Math.min(maxW / drawState.frameW, maxH / drawState.frameH);
                canvas.style.width = Math.round(drawState.frameW * scale) + 'px';
                canvas.style.height = Math.round(drawState.frameH * scale) + 'px';
                _setupDrawCanvas(canvas);
                _refreshCanvas();
                _updateDrawStepUI();
            };
            img.src = frameData.image;
            modal.style.display = 'flex';
        }

        function _canvasPoint(event, canvas) {
            const rect = canvas.getBoundingClientRect();
            return [
                Math.round((event.clientX - rect.left) * drawState.frameW / rect.width),
                Math.round((event.clientY - rect.top) * drawState.frameH / rect.height),
            ];
        }

        function _setupDrawCanvas(canvas) {
            canvas.onmousedown = event => {
                const step = DRAW_STEPS[drawState.step];
                const point = _canvasPoint(event, canvas);
                if (step.type === 'rect') {
                    drawState.mouseDown = point;
                    return;
                }
                drawState.currentPoints.push(point);
                if (step.type === 'line2' && drawState.currentPoints.length >= 2) {
                    drawState.drawn[step.id] = drawState.currentPoints.slice(0, 2);
                    drawState.currentPoints = [];
                    _advanceDrawStep();
                }
                _refreshCanvas();
            };
            canvas.onmousemove = event => {
                const step = DRAW_STEPS[drawState.step];
                const point = _canvasPoint(event, canvas);
                if (step.type === 'rect' && drawState.mouseDown) {
                    _refreshCanvas();
                    const ctx = canvas.getContext('2d');
                    ctx.strokeStyle = step.color;
                    ctx.lineWidth = Math.max(2, Math.round(drawState.frameW / 900));
                    ctx.strokeRect(drawState.mouseDown[0], drawState.mouseDown[1], point[0] - drawState.mouseDown[0], point[1] - drawState.mouseDown[1]);
                } else if ((step.type === 'line2' || step.type === 'polygon') && drawState.currentPoints.length > 0) {
                    _refreshCanvas();
                    const ctx = canvas.getContext('2d');
                    ctx.strokeStyle = step.color;
                    ctx.lineWidth = Math.max(2, Math.round(drawState.frameW / 900));
                    ctx.beginPath();
                    const lastPt = drawState.currentPoints[drawState.currentPoints.length - 1];
                    ctx.moveTo(lastPt[0], lastPt[1]);
                    ctx.lineTo(point[0], point[1]);
                    ctx.stroke();
                }
            };
            canvas.onmouseup = event => {
                const step = DRAW_STEPS[drawState.step];
                if (step.type !== 'rect' || !drawState.mouseDown) return;
                const end = _canvasPoint(event, canvas);
                const start = drawState.mouseDown;
                const x = Math.min(start[0], end[0]);
                const y = Math.min(start[1], end[1]);
                const w = Math.abs(end[0] - start[0]);
                const h = Math.abs(end[1] - start[1]);
                drawState.mouseDown = null;
                if (w > 5 && h > 5) {
                    drawState.drawn[step.id] = [x, y, w, h];
                    _advanceDrawStep();
                }
                _refreshCanvas();
            };
        }

        function _refreshCanvas() {
            const canvas = document.getElementById('drawCanvas');
            const ctx = canvas.getContext('2d');
            if (!drawState.bgImage) return;
            ctx.drawImage(drawState.bgImage, 0, 0, drawState.frameW, drawState.frameH);
            DRAW_STEPS.forEach(step => _drawShape(ctx, step, drawState.drawn[step.id]));
            const active = DRAW_STEPS[drawState.step];
            if (active && drawState.currentPoints.length) {
                _drawShape(ctx, active, drawState.currentPoints);
            }
        }

        function _drawShape(ctx, step, data) {
            if (!data || !data.length) return;
            ctx.strokeStyle = step.color;
            ctx.fillStyle = step.color + '44';
            ctx.lineWidth = Math.max(2, Math.round(drawState.frameW / 900));
            if (step.type === 'rect' && data.length === 4) {
                ctx.fillRect(data[0], data[1], data[2], data[3]);
                ctx.strokeRect(data[0], data[1], data[2], data[3]);
            } else if (step.type === 'line2' && data.length >= 2) {
                ctx.beginPath();
                ctx.moveTo(data[0][0], data[0][1]);
                ctx.lineTo(data[1][0], data[1][1]);
                ctx.stroke();
            } else if (step.type === 'polygon' && data.length >= 1) {
                ctx.beginPath();
                ctx.moveTo(data[0][0], data[0][1]);
                data.slice(1).forEach(point => ctx.lineTo(point[0], point[1]));
                if (data.length >= 3) {
                    ctx.closePath();
                    ctx.fill();
                }
                ctx.stroke();
            }
        }

        function _advanceDrawStep() {
            drawState.currentPoints = [];
            if (drawState.step < DRAW_STEPS.length - 1) drawState.step++;
            _updateDrawStepUI();
        }

        function _updateDrawStepUI() {
            const step = DRAW_STEPS[drawState.step];
            const title = document.getElementById('drawStepTitle');
            const hint = document.getElementById('drawStepHint');
            if (title) title.textContent = step.label;
            if (hint) {
                hint.textContent = step.type === 'rect'
                    ? 'Nhấn giữ và kéo chuột để vẽ hình chữ nhật.'
                    : step.type === 'line2'
                        ? 'Nhấn 2 điểm để vẽ đường thẳng.'
                        : 'Nhấn các điểm quanh vùng, sau đó ấn Xong Vùng.';
            }
            const nav = document.getElementById('drawStepsNav');
            if (nav) {
                nav.innerHTML = DRAW_STEPS.map((item, idx) => {
                    const done = drawState.drawn[item.id] && drawState.drawn[item.id].length;
                    const cls = idx === drawState.step ? 'draw-step active' : (done ? 'draw-step done' : 'draw-step');
                    return `<button class="${cls}" onclick="jumpDrawStep(${idx})">${idx + 1}</button>`;
                }).join('');
            }
        }

        function jumpDrawStep(idx) {
            drawState.step = idx;
            drawState.currentPoints = [];
            drawState.mouseDown = null;
            _refreshCanvas();
            _updateDrawStepUI();
        }
        function prevDrawStep() { if (drawState.step > 0) jumpDrawStep(drawState.step - 1); }
        function nextDrawStep() { if (drawState.step < DRAW_STEPS.length - 1) jumpDrawStep(drawState.step + 1); }
        function clearCurrentDrawStep() {
            const step = DRAW_STEPS[drawState.step];
            if (!step) return;
            const hasSavedShape = drawState.drawn[step.id] && drawState.drawn[step.id].length;
            const hasDraftShape = drawState.currentPoints.length || drawState.mouseDown;
            if (!hasSavedShape && !hasDraftShape) {
                _notify('Bước này chưa có dữ liệu để xóa.');
                return;
            }
            delete drawState.drawn[step.id];
            drawState.currentPoints = [];
            drawState.mouseDown = null;
            _refreshCanvas();
            _updateDrawStepUI();
            _notify(`Đã xóa ${step.label}. Bấm "Lưu Cấu Hình" để áp dụng.`);
        }
        function donePolygon() {
            const step = DRAW_STEPS[drawState.step];
            if (step.type === 'polygon' && drawState.currentPoints.length >= 3) {
                drawState.drawn[step.id] = [...drawState.currentPoints];
                _advanceDrawStep();
                _refreshCanvas();
            }
        }

        async function saveDrawConfig() {
            if (!currentCameraId) return;
            const payload = { camera_id: currentCameraId };
            DRAW_STEPS.forEach(step => payload[step.id] = drawState.drawn[step.id] || []);
            try {
                const res = await fetch('/set-camera-config', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': authToken,
                    },
                    body: JSON.stringify(payload),
                });
                const data = await res.json();
                if (!res.ok) {
                    _notify(data.detail || 'Save failed.');
                    return;
                }
                document.getElementById('drawConfigModal').style.display = 'none';
                _notify(data.message || 'Config saved.');
            } catch (err) {
                _notify('Network error: ' + err.message);
            }
        }

        let currentCamConfig = null;
        let overlayRenderInterval = null;

        async function toggleBoundingBox(el) {
            if (!currentCameraId) return;
            try {
                await fetch('/toggle-bbox', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Authorization': authToken },
                    body: JSON.stringify({ camera_id: currentCameraId, enabled: el.checked }),
                });
            } catch (err) {
                console.error('Lỗi khi đổi trạng thái Bounding Box:', err);
            }
        }

        async function toggleRecording(el) {
            if (!currentCameraId) return;
            try {
                const res = await fetch('/toggle-recording', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Authorization': authToken },
                    body: JSON.stringify({ camera_id: currentCameraId, enabled: el.checked }),
                });
                const data = await res.json();
                _notify(el.checked ? 'Đã BẬT ghi lại vi phạm.' : 'Đã TẮT ghi lại vi phạm.');
            } catch (err) {
                el.checked = !el.checked;
                _notify('Lỗi kết nối: ' + err.message);
            }
        }

        async function toggleShowLines(el) {
            const canvas = document.getElementById('overlayCanvas');
            if (!canvas) return;
            if (!el.checked) {
                const ctx = canvas.getContext('2d');
                ctx.clearRect(0, 0, canvas.width, canvas.height);
                if (overlayRenderInterval) { clearInterval(overlayRenderInterval); overlayRenderInterval = null; }
                return;
            }
            if (!currentCameraId) return;

            try {
                const res = await fetch(`/get-camera-config?camera_id=${currentCameraId}`);
                currentCamConfig = await res.json();
                
                // Fetch frame size to setup canvas properly
                const frameRes = await fetch(`/camera-preview-frame?camera_id=${currentCameraId}`);
                const frameData = await frameRes.json();
                
                canvas.width = frameData.width || 1920;
                canvas.height = frameData.height || 1080;
                
                if (overlayRenderInterval) clearInterval(overlayRenderInterval);
                overlayRenderInterval = setInterval(() => _drawOverlay(canvas, currentCamConfig), 1000);
                _drawOverlay(canvas, currentCamConfig);
            } catch (err) {
                console.error('Lỗi tải config vẽ line:', err);
            }
        }

        function _drawOverlay(canvas, cfg) {
            const ctx = canvas.getContext('2d');
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            if (!cfg || !cfg.configured) return;
            
            DRAW_STEPS.forEach(step => {
                const data = cfg[step.id];
                if (!data || !data.length) return;
                ctx.strokeStyle = step.color;
                ctx.fillStyle = step.color + '44';
                ctx.lineWidth = Math.max(2, Math.round(canvas.width / 900));
                
                if (step.type === 'rect' && data.length === 4) {
                    ctx.fillRect(data[0], data[1], data[2], data[3]);
                    ctx.strokeRect(data[0], data[1], data[2], data[3]);
                } else if (step.type === 'line2' && data.length >= 2) {
                    ctx.beginPath();
                    ctx.moveTo(data[0][0], data[0][1]);
                    ctx.lineTo(data[1][0], data[1][1]);
                    ctx.stroke();
                } else if (step.type === 'polygon' && data.length >= 1) {
                    ctx.beginPath();
                    ctx.moveTo(data[0][0], data[0][1]);
                    data.slice(1).forEach(point => ctx.lineTo(point[0], point[1]));
                    if (data.length >= 3) { ctx.closePath(); ctx.fill(); }
                    ctx.stroke();
                }
            });
        }

        // ===== WEATHER API INTEGRATION =====
        const weatherCodeMap = {
            0: { desc: 'Trời Quang', icon: 'ri-sun-fill', color: '#fde047' },
            1: { desc: 'Ít Mây', icon: 'ri-sun-cloudy-line', color: '#fde047' },
            2: { desc: 'Nhiều Mây', icon: 'ri-cloudy-line', color: '#cbd5e1' },
            3: { desc: 'Âm U', icon: 'ri-cloudy-fill', color: '#94a3b8' },
            45: { desc: 'Sương Mù', icon: 'ri-foggy-line', color: '#cbd5e1' },
            48: { desc: 'Sương Mù Dày', icon: 'ri-foggy-fill', color: '#94a3b8' },
            51: { desc: 'Mưa Phùn Nhẹ', icon: 'ri-drizzle-line', color: '#93c5fd' },
            53: { desc: 'Mưa Phùn', icon: 'ri-drizzle-fill', color: '#60a5fa' },
            55: { desc: 'Mưa Phùn Dày', icon: 'ri-showers-line', color: '#3b82f6' },
            61: { desc: 'Mưa Nhẹ', icon: 'ri-rainy-line', color: '#93c5fd' },
            63: { desc: 'Mưa Vừa', icon: 'ri-rainy-fill', color: '#60a5fa' },
            65: { desc: 'Mưa To', icon: 'ri-heavy-showers-line', color: '#3b82f6' },
            71: { desc: 'Tuyết Rơi Nhẹ', icon: 'ri-snowy-line', color: '#e0f2fe' },
            73: { desc: 'Tuyết Rơi', icon: 'ri-snowy-fill', color: '#bae6fd' },
            75: { desc: 'Tuyết Dày', icon: 'ri-snowy-fill', color: '#7dd3fc' },
            80: { desc: 'Mưa Rào Nhẹ', icon: 'ri-showers-line', color: '#60a5fa' },
            81: { desc: 'Mưa Rào', icon: 'ri-showers-fill', color: '#3b82f6' },
            82: { desc: 'Mưa Rào To', icon: 'ri-heavy-showers-fill', color: '#2563eb' },
            95: { desc: 'Sấm Sét', icon: 'ri-thunderstorms-line', color: '#fbbf24' },
            96: { desc: 'Bão Có Mưa Đá', icon: 'ri-thunderstorms-fill', color: '#f59e0b' },
            99: { desc: 'Bão Lớn', icon: 'ri-thunderstorms-fill', color: '#ea580c' }
        };

        async function fetchWeatherData() {
            try {
                // Toạ độ Hà Nội
                const lat = 21.0285;
                const lon = 105.8542;
                const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,rain,weather_code,surface_pressure,wind_speed_10m,visibility&daily=weather_code,temperature_2m_max,temperature_2m_min&timezone=Asia%2FBangkok&forecast_days=5`;
                
                const res = await fetch(url);
                const data = await res.json();
                
                const cur = data.current;
                const wc = weatherCodeMap[cur.weather_code] || { desc: 'Không xác định', icon: 'ri-question-mark', color: '#fff' };
                
                // Cập nhật Current
                document.getElementById('weather-temp').textContent = cur.temperature_2m.toFixed(1) + '°';
                document.getElementById('weather-desc').innerHTML = `<i class="${wc.icon}" style="color:${wc.color}; font-size: 1.1rem; vertical-align: middle;"></i> ${wc.desc}`;
                
                // Cập nhật Stats
                document.getElementById('weather-wind').textContent = cur.wind_speed_10m.toFixed(1);
                document.getElementById('weather-humidity').textContent = cur.relative_humidity_2m + '%';
                document.getElementById('weather-pressure').textContent = Math.round(cur.surface_pressure);
                document.getElementById('weather-vis').textContent = (cur.visibility / 1000).toFixed(1) + 'km';
                
                // Cập nhật 5 ngày
                const daily = data.daily;
                let forecastHtml = '';
                const days = ['CN', 'T.2', 'T.3', 'T.4', 'T.5', 'T.6', 'T.7'];
                
                for(let i=0; i<5; i++) {
                    const dateObj = new Date(daily.time[i]);
                    const dayName = i === 0 ? 'Hôm nay' : days[dateObj.getDay()];
                    const code = daily.weather_code[i];
                    const wcf = weatherCodeMap[code] || { icon: 'ri-cloudy-line', color: '#60a5fa' };
                    
                    forecastHtml += `
                        <div class="forecast-item">
                            <div class="f-day">${dayName}</div>
                            <i class="${wcf.icon}" style="color: ${wcf.color};"></i>
                            <div class="f-temp">${Math.round(daily.temperature_2m_max[i])}°</div>
                        </div>
                    `;
                }
                document.getElementById('forecast-list').innerHTML = forecastHtml;
                
            } catch (err) {
                console.error("Lỗi lấy thời tiết:", err);
                document.getElementById('weather-desc').textContent = 'Lỗi kết nối API!';
            }
        }
        
        // Gọi hàm khi load trang
        window.addEventListener('DOMContentLoaded', () => {
            fetchWeatherData();
            // Tự động làm mới mỗi 15 phút
            setInterval(fetchWeatherData, 15 * 60 * 1000);
            
            // Cập nhật ngày giờ mỗi giây
            setInterval(updateDateTime, 1000);
            updateDateTime();
        });
        
        // Cập nhật đồng hồ thời gian thực
        function updateDateTime() {
            const now = new Date();
            const days = ['CN', 'T.2', 'T.3', 'T.4', 'T.5', 'T.6', 'T.7'];
            const dayName = days[now.getDay()];
            const date = String(now.getDate()).padStart(2, '0');
            const month = String(now.getMonth() + 1).padStart(2, '0');
            const year = now.getFullYear();
            
            const hours = String(now.getHours()).padStart(2, '0');
            const minutes = String(now.getMinutes()).padStart(2, '0');
            const seconds = String(now.getSeconds()).padStart(2, '0');
            
            const timeStr = `${dayName}, ${date}/${month}/${year} • ${hours}:${minutes}:${seconds}`;
            const timeEl = document.getElementById('weather-time');
            if(timeEl) timeEl.textContent = timeStr;
        }
        
        // Gắn vào nút refresh
        function refreshWeather(btn) {
            btn.style.transition = 'transform 0.5s ease';
            btn.style.transform = 'rotate(180deg)';
            fetchWeatherData().then(() => {
                setTimeout(() => { btn.style.transform = 'rotate(0deg)'; }, 500);
            });
        }
        // ==========================================
        // ANALYTICS MODULE
        // ==========================================
        let lineChartInst = null, barChartInst = null, pieChartInst = null;

        // Tải Chart.js động khi cần
        function loadChartJs(cb) {
            if (window.Chart) { cb(); return; }
            const s = document.createElement('script');
            s.src = 'https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js';
            s.onload = cb;
            document.head.appendChild(s);
        }

        function getStatusBadge(total) {
            if (total >= 15) return '<span class="kpi-badge badge-red-kpi">Tắc đường</span>';
            if (total >= 5)  return '<span class="kpi-badge badge-orange-kpi">Đông vừa</span>';
            return '<span class="kpi-badge badge-green-kpi">Thông thoáng</span>';
        }

        function setYoloConfUI(value) {
            const normalized = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
            const input = document.getElementById('yoloConf');
            const label = document.getElementById('yoloConfValue');
            if (input) input.value = normalized;
            if (label) label.innerText = normalized + '%';
        }

        function formatNumber(value) {
            return Number(value || 0).toLocaleString('vi-VN');
        }

        function setProgress(id, percent) {
            const el = document.getElementById(id);
            if (!el) return;
            const safePercent = Math.max(0, Math.min(100, Number(percent) || 0));
            el.style.width = safePercent + '%';
        }

        async function loadSystemSettings() {
            if (!authToken) return;
            try {
                const res = await fetch("/api/admin/metrics", {
                    headers: { "Authorization": authToken }
                });
                const data = await res.json();
                if (!res.ok || data.status !== 'success' || !data.metrics) {
                    throw new Error(data.detail || data.message || 'Không tải được số liệu admin');
                }
                const metrics = data.metrics;
                const violations = metrics.violations || {};
                const cameras = metrics.cameras || {};
                const users = metrics.users || {};
                const resources = metrics.resources || {};
                const cpu = resources.cpu || {};
                const ram = resources.ram || {};
                const gpu = resources.gpu || {};

                document.getElementById('adminTotalViolations').textContent = formatNumber(violations.total);
                document.getElementById('adminViolationBadge').textContent = `${formatNumber(violations.pending)} chờ duyệt`;
                document.getElementById('adminCameraOnline').textContent = formatNumber(cameras.online);
                document.getElementById('adminCameraTotal').textContent = ` / ${formatNumber(cameras.total)}`;
                document.getElementById('adminCameraBadge').textContent = cameras.offline > 0 ? `${cameras.offline} Offline` : `${cameras.ai_running || 0} AI chạy`;
                document.getElementById('adminUsersOnline').textContent = formatNumber(users.online);
                document.getElementById('adminUserBadge').textContent = `${formatNumber(users.total)} tài khoản`;

                const cpuPercent = cpu.percent ?? 0;
                document.getElementById('adminCpuLabel').textContent = cpu.percent == null ? 'Không khả dụng' : `${cpuPercent}%`;
                setProgress('adminCpuBar', cpuPercent);

                if (gpu.available) {
                    document.getElementById('adminGpuLabel').textContent = `${gpu.used_gb} / ${gpu.total_gb} GB`;
                    setProgress('adminGpuBar', gpu.percent);
                } else {
                    document.getElementById('adminGpuLabel').textContent = gpu.name || 'Không khả dụng';
                    setProgress('adminGpuBar', 0);
                }

                document.getElementById('adminRamLabel').textContent = ram.used_gb == null ? 'Không khả dụng' : `${ram.used_gb} / ${ram.total_gb} GB`;
                setProgress('adminRamBar', ram.percent ?? 0);
                const settings = metrics.settings || {};
                setYoloConfUI(settings.yolo_conf ?? 0);
                const vehicleModel = document.getElementById('vehicleModelValue');
                const plateDetector = document.getElementById('plateDetectorValue');
                const plateDetectorConf = document.getElementById('plateDetectorConf');
                const ocrModel = document.getElementById('ocrModelValue');
                const ocrConf = document.getElementById('ocrConfValue');
                if (vehicleModel) vehicleModel.textContent = settings.vehicle_model || 'vehicle_yolov8s_640.pt';
                if (plateDetector) plateDetector.textContent = settings.plate_detector || 'LP_detector.pt';
                if (plateDetectorConf) plateDetectorConf.textContent = `${Math.round(Number(settings.plate_conf ?? 35))}%`;
                if (ocrModel) ocrModel.textContent = `${settings.ocr_model || 'OCR'} (${settings.ocr_device || 'N/A'})`;
                if (ocrConf) ocrConf.textContent = `${Math.round(Number(settings.ocr_conf ?? 55))}%`;
            } catch (e) {
                console.warn('Không tải được số liệu quản trị:', e);
            }
        }

        setInterval(() => {
            const adminTab = document.getElementById('tab-admin');
            if (adminTab && adminTab.classList.contains('active')) {
                loadSystemSettings();
            }
        }, 5000);

        async function loadAnalyticsData() {
            loadChartJs(async () => {
                try {
                    // 1. Live data
                    const liveRes = await fetch('/traffic-live');
                    const liveData = await liveRes.json();
                    const live = liveData.live;
                    document.getElementById('kpiLiveCount').textContent = live.total ?? '--';
                    document.getElementById('kpiLiveTime').textContent = live.timestamp ? live.timestamp.replace('T', ' ') : 'Chưa có dữ liệu';
                    const liveStatusEl = document.getElementById('kpiLiveStatus');
                    liveStatusEl.innerHTML = getStatusBadge(live.total ?? 0);

                    // 2. 24h stats -> Line chart
                    const statsRes = await fetch('/traffic-stats?hours=24');
                    const statsData = await statsRes.json();
                    const records = statsData.records || [];
                    document.getElementById('kpiTotalRecords').textContent = records.length;

                    // Tính trung bình ngày
                    const dayAvg = records.length ? Math.round(records.reduce((s,r) => s + r.total, 0) / records.length) : 0;
                    document.getElementById('kpiDayAvg').textContent = dayAvg;

                    // Vẽ Line chart
                    const labels = records.map(r => r.timestamp.substring(11, 16));
                    const totals = records.map(r => r.total);
                    const lineCtx = document.getElementById('lineChart').getContext('2d');
                    if (lineChartInst) lineChartInst.destroy();
                    const lineGradient = lineCtx.createLinearGradient(0, 0, 0, 310);
                    lineGradient.addColorStop(0, 'rgba(99,102,241,0.26)');
                    lineGradient.addColorStop(0.62, 'rgba(6,182,212,0.08)');
                    lineGradient.addColorStop(1, 'rgba(99,102,241,0)');
                    lineChartInst = new Chart(lineCtx, {
                        type: 'line',
                        data: {
                            labels,
                            datasets: [{
                                label: 'Lưu lượng qua vạch',
                                data: totals,
                                borderColor: '#6366f1',
                                backgroundColor: lineGradient,
                                borderWidth: 3,
                                fill: true,
                                tension: 0.35,
                                cubicInterpolationMode: 'monotone',
                                pointRadius: 0,
                                pointHitRadius: 12,
                                pointHoverRadius: 5,
                                pointHoverBorderWidth: 3,
                                pointHoverBackgroundColor: '#ffffff',
                                pointHoverBorderColor: '#6366f1'
                            }]
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            interaction: { mode: 'index', intersect: false },
                            plugins: {
                                legend: { display: false },
                                tooltip: {
                                    backgroundColor: 'rgba(15,23,42,0.92)',
                                    titleColor: '#ffffff',
                                    bodyColor: '#cbd5e1',
                                    borderColor: 'rgba(99,102,241,0.35)',
                                    borderWidth: 1,
                                    displayColors: false,
                                    padding: 12,
                                    cornerRadius: 10,
                                    callbacks: {
                                        label: ctx => `${ctx.parsed.y} xe qua vạch`
                                    }
                                }
                            },
                            elements: { line: { capBezierPoints: true } },
                            scales: {
                                x: {
                                    grid: { display: false },
                                    border: { display: false },
                                    ticks: {
                                        maxTicksLimit: 10,
                                        color: '#7c819d',
                                        font: { family: 'Inter', size: 11, weight: '700' }
                                    }
                                },
                                y: {
                                    beginAtZero: true,
                                    suggestedMax: Math.max(5, ...totals) + 1,
                                    grid: { color: 'rgba(99,102,241,0.10)', drawTicks: false },
                                    border: { display: false },
                                    ticks: {
                                        precision: 0,
                                        padding: 10,
                                        color: '#7c819d',
                                        font: { family: 'Inter', size: 11, weight: '700' }
                                    }
                                }
                            }
                        }
                    });

                    // Cập nhật bảng 10 records gần nhất
                    const tbody = document.getElementById('recordsTableBody');
                    const last10 = records.slice(-10).reverse();
                    if (last10.length === 0) {
                        tbody.innerHTML = '<tr><td colspan="3" style="text-align:center; color:var(--text3); padding:20px;">Chưa có dữ liệu</td></tr>';
                    } else {
                        tbody.innerHTML = last10.map(r => `
                            <tr>
                                <td>${r.timestamp.replace('T',' ')}</td>
                                <td><strong>${r.total}</strong> xe</td>
                                <td>${r.total >= 35 ? '🔴 Tắc' : r.total >= 15 ? '🟡 Đông' : '🟢 Thoáng'}</td>
                            </tr>
                        `).join('');
                    }

                    // 3. Hourly average -> Bar chart
                    const avgRes = await fetch('/traffic-hourly-avg');
                    const avgData = await avgRes.json();
                    const hourlyAvg = avgData.hourly_avg || [];
                    const barLabels = hourlyAvg.map(h => h.hour + 'h');
                    const barValues = hourlyAvg.map(h => h.avg_total);
                    const barColors = barValues.map(v => v >= 35 ? '#ef4444' : v >= 15 ? '#f59e0b' : '#10b981');
                    const barCtx = document.getElementById('barChart').getContext('2d');
                    if (barChartInst) barChartInst.destroy();
                    barChartInst = new Chart(barCtx, {
                        type: 'bar',
                        data: {
                            labels: barLabels,
                            datasets: [{ label: 'Lưu lượng TB/giờ', data: barValues, backgroundColor: barColors, borderRadius: 6 }]
                        },
                        options: {
                            responsive: true,
                            plugins: { legend: { display: false } },
                            scales: {
                                x: { grid: { display: false }, ticks: { color: '#5c5c80' } },
                                y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.04)' }, ticks: { color: '#5c5c80' } }
                            }
                        }
                    });

                    // 4. Prediction
                    const predRes = await fetch('/traffic-predict');
                    const predData = await predRes.json();
                    const pred = predData.prediction;
                    document.getElementById('kpiPredict').textContent = pred.predicted_total !== null ? pred.predicted_total.toLocaleString('vi-VN') + ' xe/h' : 'N/A';
                    document.getElementById('kpiPredictHour').textContent = `Giờ ${pred.next_hour}:00 (${pred.confidence === 'low' ? 'Chưa đủ dữ liệu' : pred.confidence === 'high' ? 'Độ tin cậy cao' : 'Độ tin cậy trung bình'})`;
                    const pStatusEl = document.getElementById('kpiPredictStatus');
                    if (pred.status === 'Thông thoáng') pStatusEl.innerHTML = '<span class="kpi-badge badge-green-kpi">Thông thoáng</span>';
                    else if (pred.status === 'Đông vừa') pStatusEl.innerHTML = '<span class="kpi-badge badge-orange-kpi">Đông vừa</span>';
                    else if (pred.status === 'Tắc đường') pStatusEl.innerHTML = '<span class="kpi-badge badge-red-kpi">Tắc đường</span>';
                    else pStatusEl.innerHTML = '<span class="kpi-badge badge-gray-kpi">' + pred.status + '</span>';

                    // 5. Class distribution -> Pie chart
                    const distRes = await fetch('/traffic-class-dist');
                    const distData = await distRes.json();
                    const dist = distData.distribution || {};
                    const pieLabels = Object.keys(dist);
                    const pieValues = Object.values(dist);
                    const pieCtx = document.getElementById('pieChart').getContext('2d');
                    if (pieChartInst) pieChartInst.destroy();
                    if (pieLabels.length > 0) {
                        document.getElementById('pieChart').style.display = 'block';
                        document.getElementById('pieNoData').style.display = 'none';
                        const pieColors = ['#6366f1','#10b981','#f59e0b','#ef4444','#8b5cf6','#06b6d4','#ec4899'];
                        const pieTotal = pieValues.reduce((sum, value) => sum + Number(value || 0), 0);
                        const donutTotalEl = document.getElementById('vehicleDonutTotal');
                        if (donutTotalEl) donutTotalEl.textContent = pieTotal.toLocaleString('vi-VN');
                        const legendEl = document.getElementById('vehicleLegend');
                        if (legendEl) {
                            legendEl.innerHTML = pieLabels.map((label, index) => {
                                const value = Number(pieValues[index] || 0);
                                const percent = pieTotal ? Math.round(value / pieTotal * 100) : 0;
                                return `
                                    <div class="vehicle-legend-item">
                                        <span class="vehicle-legend-left">
                                            <span class="vehicle-dot" style="background:${pieColors[index % pieColors.length]}"></span>
                                            <span class="vehicle-legend-name">${label}</span>
                                        </span>
                                        <span class="vehicle-legend-value">${value} • ${percent}%</span>
                                    </div>
                                `;
                            }).join('');
                        }
                        pieChartInst = new Chart(pieCtx, {
                            type: 'doughnut',
                            data: {
                                labels: pieLabels,
                                datasets: [{
                                    data: pieValues,
                                    backgroundColor: pieColors.slice(0, pieLabels.length),
                                    borderWidth: 0,
                                    hoverBorderWidth: 0,
                                    spacing: 3,
                                    borderRadius: 8
                                }]
                            },
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                cutout: '64%',
                                layout: { padding: 12 },
                                plugins: {
                                    legend: { display: false },
                                    tooltip: {
                                        backgroundColor: 'rgba(15,23,42,0.92)',
                                        titleColor: '#ffffff',
                                        bodyColor: '#cbd5e1',
                                        borderColor: 'rgba(99,102,241,0.35)',
                                        borderWidth: 1,
                                        displayColors: true,
                                        padding: 12,
                                        cornerRadius: 10,
                                        callbacks: {
                                            label: ctx => {
                                                const value = Number(ctx.parsed || 0);
                                                const percent = pieTotal ? Math.round(value / pieTotal * 100) : 0;
                                                return ` ${ctx.label}: ${value} xe (${percent}%)`;
                                            }
                                        }
                                    }
                                }
                            }
                        });
                    } else {
                        document.getElementById('pieChart').style.display = 'none';
                        document.getElementById('pieNoData').style.display = 'block';
                        const donutTotalEl = document.getElementById('vehicleDonutTotal');
                        const legendEl = document.getElementById('vehicleLegend');
                        if (donutTotalEl) donutTotalEl.textContent = '0';
                        if (legendEl) legendEl.innerHTML = '';
                    }

                } catch (e) {
                    console.error('[Analytics] Lỗi tải dữ liệu:', e);
                }
            });
        }

        // Tải dữ liệu analytics khi chuyển sang tab
        const _origSwitchTab = typeof switchTab === 'function' ? switchTab : null;
        document.addEventListener('DOMContentLoaded', () => {
            // Hook vào switchTab bằng cách override sau khi DOM load
            const origSwitch = window.switchTab;
            window.switchTab = function(tabName, el) {
                origSwitch(tabName, el);
                if (tabName === 'analytics') {
                    loadAnalyticsData();
                }
            };
        });

        // Lắng nghe WebSocket congestion alert
        const _origInitWS = window.initWebSocket;
        document.addEventListener('DOMContentLoaded', () => {
            const origInitWS = window.initWebSocket;
            if (origInitWS) {
                window.initWebSocket = function(username) {
                    origInitWS(username);
                    // Patch thêm handler sau khi WS mở
                    setTimeout(() => {
                        if (window._analyticsWsPatched) return;
                        window._analyticsWsPatched = true;
                        const origOnMsg = window.socket ? window.socket.onmessage : null;
                        if (window.socket) {
                            const origHandler = window.socket.onmessage;
                            window.socket.onmessage = function(event) {
                                if (origHandler) origHandler(event);
                                try {
                                    const data = JSON.parse(event.data);
                                    if (data.type === 'congestion') {
                                        const banner = document.getElementById('congestionBanner');
                                        document.getElementById('congestionMsg').textContent = data.message;
                                        banner.style.display = 'flex';
                                        setTimeout(() => { banner.style.display = 'none'; }, 30000);
                                    }
                                } catch(e) {}
                            };
                        }
                    }, 1000);
                };
            }
        });
        const locationData = {
            "Hà Nội": {
                "Hà Đông": ["Văn Quán", "La Khê", "Vạn Phúc"],
                "Nam Từ Liêm": ["Trung Văn", "Mỹ Đình", "Mễ Trì"],
                "Thanh Xuân": ["Thanh Xuân Trung", "Thanh Xuân Bắc"],
                "Cầu Giấy": ["Trung Hòa"]
            },
            "Hồ Chí Minh": {
                "Quận 7": ["Tân Phong"]
            }
        };

        function initLocationFilters() {
            const provSelect = document.getElementById('filterProvince');
            provSelect.innerHTML = '<option value="">-- Tỉnh/Thành --</option>';
            for (let prov in locationData) {
                provSelect.innerHTML += `<option value="${prov}">${prov}</option>`;
            }
        }

        function updateLocationFilters(level) {
            const prov = document.getElementById('filterProvince').value;
            const distSelect = document.getElementById('filterDistrict');
            const wardSelect = document.getElementById('filterWard');
            
            if (level === 'province') {
                distSelect.innerHTML = '<option value="">-- Quận/Huyện --</option>';
                wardSelect.innerHTML = '<option value="">-- Phường/Xã --</option>';
                if (prov && locationData[prov]) {
                    for (let dist in locationData[prov]) {
                        distSelect.innerHTML += `<option value="${dist}">${dist}</option>`;
                    }
                }
            } else if (level === 'district') {
                const dist = distSelect.value;
                wardSelect.innerHTML = '<option value="">-- Phường/Xã --</option>';
                if (prov && dist && locationData[prov][dist]) {
                    locationData[prov][dist].forEach(ward => {
                        wardSelect.innerHTML += `<option value="${ward}">${ward}</option>`;
                    });
                }
            }
            applyCameraFilter();
        }

        function applyCameraFilter() {
            const prov = document.getElementById('filterProvince').value;
            const dist = document.getElementById('filterDistrict').value;
            const ward = document.getElementById('filterWard').value;
            
            const cards = document.querySelectorAll('.camera-card');
            let visibleCount = 0;
            
            cards.forEach(card => {
                const cProv = card.getAttribute('data-province') || "";
                const cDist = card.getAttribute('data-district') || "";
                const cWard = card.getAttribute('data-ward') || "";
                
                let match = true;
                if (prov && cProv !== prov) match = false;
                if (dist && cDist !== dist) match = false;
                if (ward && cWard !== ward) match = false;
                
                if (match) {
                    card.style.display = 'block';
                    visibleCount++;
                } else {
                    card.style.display = 'none';
                }
            });
            
            const countBadge = document.getElementById('camOnlineCount');
            if (countBadge) {
                countBadge.innerHTML = `● ${visibleCount} Online`;
            }
        }
        
        document.addEventListener("DOMContentLoaded", function() {
            if (document.getElementById('filterProvince')) {
                initLocationFilters();
            }
        });

        </script>

</div>

<!-- ===== DRAW CONFIG MODAL - per-camera red-light zones ===== -->
<div id="drawConfigModal"
     style="display:none; position:fixed; inset:0; z-index:10000;
            background:rgba(0,0,0,0.88); align-items:center;
            justify-content:center; flex-direction:column; gap:14px;">
    <div style="background:var(--bg-card,#1e293b); border-radius:8px; padding:18px 22px;
                max-width:92vw; max-height:94vh; overflow:auto; box-shadow:0 20px 60px rgba(0,0,0,0.6);">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:14px;">
            <div>
                <h3 id="drawStepTitle" style="color:#f1f5f9; margin:0; font-size:1rem;">Bước 1: Vùng Đèn Đỏ</h3>
                <p id="drawStepHint" style="color:#94a3b8; font-size:0.78rem; margin:4px 0 0;">Nhấn giữ và kéo chuột để vẽ hình chữ nhật.</p>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
                <button onclick="prevDrawStep()" style="padding:6px 12px; border-radius:6px; background:rgba(255,255,255,0.08); color:#cbd5e1; border:1px solid rgba(255,255,255,0.12); cursor:pointer;">Trước</button>
                <button onclick="nextDrawStep()" style="padding:6px 12px; border-radius:6px; background:rgba(255,255,255,0.08); color:#cbd5e1; border:1px solid rgba(255,255,255,0.12); cursor:pointer;">Tiếp</button>
                <button onclick="clearCurrentDrawStep()" style="padding:6px 12px; border-radius:6px; background:rgba(239,68,68,0.12); color:#fca5a5; border:1px solid rgba(239,68,68,0.35); cursor:pointer;"><i class="ri-delete-bin-line"></i> Xóa bước này</button>
                <button onclick="donePolygon()" style="padding:6px 12px; border-radius:6px; background:rgba(168,85,247,0.25); color:#c084fc; border:1px solid rgba(168,85,247,0.3); cursor:pointer;">Xong Vùng</button>
                <button onclick="saveDrawConfig()" style="padding:6px 16px; border-radius:6px; background:#22c55e; color:#fff; border:none; cursor:pointer; font-weight:600;">Lưu Cấu Hình</button>
                <button onclick="document.getElementById('drawConfigModal').style.display='none'" style="padding:6px 12px; border-radius:6px; background:rgba(239,68,68,0.2); color:#f87171; border:1px solid rgba(239,68,68,0.3); cursor:pointer;">Hủy</button>
            </div>
        </div>
        <canvas id="drawCanvas" style="cursor:crosshair; display:block; border:2px solid #334155; border-radius:8px; max-width:100%;"></canvas>
        <div id="drawStepsNav" style="display:flex; gap:6px; flex-wrap:wrap; margin-top:12px;"></div>
        <style>
            .draw-step { min-width:30px; height:28px; border-radius:6px; border:1px solid rgba(148,163,184,0.3); background:rgba(15,23,42,0.8); color:#94a3b8; cursor:pointer; }
            .draw-step.active { background:#2563eb; color:white; border-color:#60a5fa; }
            .draw-step.done { background:#16a34a; color:white; border-color:#4ade80; }
        </style>
    </div>
</div>
<div id="imageZoomModal" class="image-zoom-modal" onclick="closeZoomModal()">
    <span class="close" onclick="closeZoomModal()">&times;</span>
    <img class="modal-content" id="zoomModalImg">
</div>
<style>
    .image-zoom-modal { display:none; position:fixed; z-index:20000; inset:0; background:rgba(0,0,0,0.9); align-items:center; justify-content:center; }
    .image-zoom-modal.show { display:flex; }
    .image-zoom-modal .modal-content { max-width:90%; max-height:90%; border-radius:4px; box-shadow:0 0 20px rgba(0,0,0,0.5); }
    .image-zoom-modal .close { position:absolute; top:20px; right:30px; color:white; font-size:40px; cursor:pointer; }
</style>

<!-- Leaflet JS -->
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<script>
    // =====================================================================
    // TRAFFIC MAP — Upgraded with divIcon, legend, dark-mode, bidirectional
    // =====================================================================
    window.trafficMap = null;
    let _mapLayer  = null;
    let _mapInited = false;

    const CAMERA_LOCATIONS = {
        'van_quan':         { lat: 20.987398, lng: 105.778900, name: 'Văn Quán, Hà Đông',       status: 1 },
        'tan_phong':        { lat: 10.728197, lng: 106.700629, name: 'IPC, Quận 7, TP.HCM',     status: 2 },
        'la_khe':           { lat: 20.962353, lng: 105.764547, name: 'Lê Trọng Tấn, Hà Đông',  status: 1 },
        'trung_van':        { lat: 20.996364, lng: 105.792725, name: 'Trung Văn, Nam Từ Liêm',  status: 0 },
        'thanh_xuan_trung': { lat: 20.991254, lng: 105.803139, name: 'Nguyễn Trãi, Thanh Xuân', status: 0 },
        'van_phuc':         { lat: 20.982543, lng: 105.770487, name: 'Tố Hữu, Hà Đông',         status: 1 },
        'my_dinh':          { lat: 21.028645, lng: 105.779419, name: 'Phạm Hùng, Nam Từ Liêm',  status: 0 },
        'thanh_xuan_bac':   { lat: 20.991831, lng: 105.803276, name: 'Khuất Duy Tiến',          status: 1 },
        'me_tri':           { lat: 21.006176, lng: 105.767660, name: 'Đại lộ Thăng Long',       status: 0 },
        'trung_hoa':        { lat: 21.007719, lng: 105.795974, name: 'Trần Duy Hưng',           status: 0 },
    };

    const STATUS_CFG = {
        0: { color: '#10b981', label: 'Thông thoáng', badge: 'badge-green' },
        1: { color: '#f59e0b', label: 'Đông đúc',    badge: 'badge-yellow' },
        2: { color: '#ef4444', label: 'Tắc nghẽn',   badge: 'badge-red'   },
    };

    function _tileUrl() {
        return document.body.classList.contains('dark-mode')
            ? 'https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png'
            : 'https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}';
    }

    function _makeCamIcon(status) {
        const cfg  = STATUS_CFG[status] || STATUS_CFG[0];
        const pulse = status === 2 ? ' alert-pulse' : '';
        return L.divIcon({
            className: '',
            html: `<div class="cam-map-icon${pulse}" style="background:${cfg.color};">
                       <span style="color:#fff; font-size:11px;">📷</span>
                   </div>`,
            iconSize: [28, 28],
            iconAnchor: [14, 14],
            popupAnchor: [0, -16],
        });
    }

    function _highlightCameraCard(camId) {
        const camCard = document.querySelector(`.camera-card[data-cam-id="${camId}"]`);
        if (!camCard) return;
        camCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
        setTimeout(() => {
            const prev = camCard.style.boxShadow;
            camCard.style.boxShadow = '0 0 0 4px var(--accent)';
            setTimeout(() => { camCard.style.boxShadow = prev || ''; }, 2500);
        }, 400);
    }

    function initTrafficMap() {
        if (_mapInited) return;
        const mapEl = document.getElementById('trafficMap');
        if (!mapEl) return;
        _mapInited = true;

        window.trafficMap = L.map('trafficMap', { zoomControl: false, attributionControl: false })
            .setView([21.0090, 105.7870], 12);

        // Add attribution manually (smaller/bottom-left)
        L.control.attribution({ position: 'bottomleft', prefix: false })
            .addAttribution('© <a href="https://carto.com">CARTO</a> | © <a href="https://osm.org">OSM</a>')
            .addTo(window.trafficMap);

        // Add Zoom Control to Bottom Right
        L.control.zoom({ position: 'bottomright' }).addTo(window.trafficMap);

        // Add Custom Center Map Control
        L.Control.CenterMap = L.Control.extend({
            options: { position: 'bottomright' },
            onAdd: function(map) {
                const container = L.DomUtil.create('div', 'leaflet-bar leaflet-control');
                const btn = L.DomUtil.create('a', '', container);
                btn.innerHTML = '🎯'; 
                btn.href = '#';
                btn.title = 'Đưa ra giữa màn hình';
                btn.style.fontSize = '16px';
                btn.style.lineHeight = '30px';
                btn.style.textAlign = 'center';
                btn.style.textDecoration = 'none';
                
                L.DomEvent.on(btn, 'click', function(e) {
                    L.DomEvent.stopPropagation(e);
                    L.DomEvent.preventDefault(e);
                    map.flyTo([21.0090, 105.7870], 12, { duration: 0.8 });
                });
                return container;
            }
        });
        new L.Control.CenterMap().addTo(window.trafficMap);

        _mapLayer = L.tileLayer(_tileUrl(), { maxZoom: 20 });
        _mapLayer.addTo(window.trafficMap);

        // Add upgraded markers
        Object.entries(CAMERA_LOCATIONS).forEach(([camId, loc]) => {
            const cfg  = STATUS_CFG[loc.status] || STATUS_CFG[0];
            const marker = L.marker([loc.lat, loc.lng], { icon: _makeCamIcon(loc.status) });
            marker.addTo(window.trafficMap);
            marker.bindPopup(`
                <div style="font-family:'Inter',sans-serif; min-width:160px;">
                    <div style="font-weight:700; font-size:0.85rem; margin-bottom:6px; color:#0f172a;">
                        📷 ${loc.name}
                    </div>
                    <div style="display:inline-block; padding:2px 10px; border-radius:99px; 
                                background:${cfg.color}22; color:${cfg.color}; 
                                font-size:0.72rem; font-weight:700;">
                        ● ${cfg.label}
                    </div>
                </div>
            `, { maxWidth: 220 });

            marker.on('click', () => _highlightCameraCard(camId));
            marker._camId = camId;
        });

        // Alert badge logic: show if any camera is status 2
        const hasAlert = Object.values(CAMERA_LOCATIONS).some(l => l.status === 2);
        const badge = document.getElementById('mapAlertBadge');
        if (badge) badge.style.display = hasAlert ? 'inline-flex' : 'none';
    }

    const mapSearchInput = document.getElementById('mapSearchInput');
    const mapSearchSuggestions = document.getElementById('mapSearchSuggestions');
    const mapSearchClear = document.getElementById('mapSearchClear');
    let mapSearchTimeout = null;

    if (mapSearchInput) {
        mapSearchInput.addEventListener('input', (e) => {
            const val = e.target.value.trim();
            if (val.length > 0) {
                mapSearchClear.classList.remove('hidden');
            } else {
                mapSearchClear.classList.add('hidden');
                mapSearchSuggestions.classList.add('hidden');
                return;
            }

            clearTimeout(mapSearchTimeout);
            mapSearchTimeout = setTimeout(() => {
                fetchMapSuggestions(val);
            }, 400); // 400ms debounce
        });
        // Close suggestions when clicking outside
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.map-search-container')) {
                mapSearchSuggestions?.classList.add('hidden');
            }
        });
        // Show suggestions again when focusing input if not empty
        mapSearchInput.addEventListener('focus', () => {
            if (mapSearchInput.value.trim().length > 0 && mapSearchSuggestions.children.length > 0) {
                mapSearchSuggestions.classList.remove('hidden');
            }
        });
    }

    function clearMapSearch() {
        if (!mapSearchInput) return;
        mapSearchInput.value = '';
        mapSearchClear.classList.add('hidden');
        mapSearchSuggestions.classList.add('hidden');
        mapSearchInput.focus();
    }

    async function fetchMapSuggestions(query) {
        if (!query || !window.trafficMap) return;
        try {
            // Dùng Nominatim API (OpenStreetMap) để search gợi ý
            const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query + ', Vietnam')}&limit=5`);
            const data = await res.json();
            
            mapSearchSuggestions.innerHTML = '';
            if (data && data.length > 0) {
                data.forEach(item => {
                    const parts = item.display_name.split(', ');
                    const mainText = parts[0];
                    const subText = parts.slice(1).join(', ');
                    
                    const div = document.createElement('div');
                    div.className = 'map-suggestion-item';
                    div.innerHTML = `
                        <div class="map-suggestion-icon"><i class="ri-map-pin-line"></i></div>
                        <div style="min-width:0; flex:1;">
                            <div class="map-suggestion-text">${mainText}</div>
                            <div class="map-suggestion-sub">${subText}</div>
                        </div>
                    `;
                    div.onclick = () => {
                        const lat = parseFloat(item.lat);
                        const lon = parseFloat(item.lon);
                        window.trafficMap.flyTo([lat, lon], 16, { duration: 1.5 });
                        const marker = L.circleMarker([lat, lon], { radius: 20, color: '#6366f1', fillOpacity: 0.4, weight: 2 }).addTo(window.trafficMap);
                        setTimeout(() => window.trafficMap.removeLayer(marker), 3000);
                        
                        mapSearchInput.value = mainText;
                        mapSearchSuggestions.classList.add('hidden');
                    };
                    mapSearchSuggestions.appendChild(div);
                });
                mapSearchSuggestions.classList.remove('hidden');
            } else {
                mapSearchSuggestions.innerHTML = `<div style="padding:16px; text-align:center; color:var(--text3); font-size:0.8rem;">Không tìm thấy địa điểm phù hợp</div>`;
                mapSearchSuggestions.classList.remove('hidden');
            }
        } catch (e) {
            console.error("Map search error:", e);
        }
    }

    function openGoogleMapForCamera() {
        if (!currentCameraId) return;
        const loc = CAMERA_LOCATIONS[currentCameraId];
        if (loc) {
            // Nếu bản đồ chưa bật toàn màn hình, bật nó lên
            const panel = document.querySelector('.map-panel');
            if (panel && !panel.classList.contains('is-fullscreen')) {
                fullscreenMapPanel();
            }
            
            // Đợi hiệu ứng phóng to (280ms) và invalidateSize (300ms) rồi mới bay tới vị trí camera
            setTimeout(() => {
                if (window.trafficMap) {
                    window.trafficMap.flyTo([loc.lat, loc.lng], 16, { duration: 1.5 });
                    
                    // Mở popup của camera đó
                    window.trafficMap.eachLayer((layer) => {
                        if (layer instanceof L.Marker && layer._camId === currentCameraId) {
                            layer.openPopup();
                        }
                    });
                }
            }, 350);
        }
    }

    // Update tile layer on theme toggle (hook into saveSettings)
    const _origSaveSettings = window.saveSettings;
    document.addEventListener('DOMContentLoaded', () => {
        // Init map after short delay to ensure div is sized
        setTimeout(initTrafficMap, 600);

        // Hook saveSettings to re-render tiles on theme change
        const origSave = window.saveSettings;
        if (typeof origSave === 'function') {
            window.saveSettings = function() {
                origSave.apply(this, arguments);
                setTimeout(() => {
                    if (window.trafficMap && _mapLayer) {
                        _mapLayer.setUrl(_tileUrl());
                    }
                }, 200);
            };
        }
    });
</script>
    </body>
    </html>
'''


def get_html() -> HTMLResponse:
    return HTMLResponse(_HTML)

