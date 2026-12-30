from __future__ import annotations

COLORS = {
    "bg": "#1a1a2e",
    "card": "#16213e",
    "accent": "#0f3460",
    "highlight": "#e94560",
    "text": "#eee",
    "muted": "#b4bdd0",
    "low": "#2ecc71",
    "moderate": "#f39c12",
    "high": "#e74c3c",
    "grid": "#2a2a4a",
    "blue": "#3498db",
    "cyan": "#1abc9c",
    "purple": "#9b59b6",
}

CARD_STYLE = {
    "backgroundColor": COLORS["card"],
    "border": f"1px solid {COLORS['grid']}",
    "borderRadius": "8px",
}

SIDEBAR_STYLE = {
    "backgroundColor": COLORS["card"],
    "padding": "20px",
    "borderRight": f"1px solid {COLORS['grid']}",
    "height": "100vh",
    "overflowY": "auto",
    "position": "fixed",
    "width": "280px",
}

CONTENT_STYLE = {
    "marginLeft": "300px",
    "padding": "20px",
    "backgroundColor": COLORS["bg"],
    "minHeight": "100vh",
}

DROPDOWN_STYLE = {
    "backgroundColor": "#1e2d42",
    "color": "#ccc",
    "borderColor": "#2a2a4a",
}

WIZARD_STEP_ACTIVE = {
    "backgroundColor": COLORS["accent"],
    "color": COLORS["text"],
    "borderRadius": "50%",
    "width": "32px",
    "height": "32px",
    "display": "flex",
    "alignItems": "center",
    "justifyContent": "center",
    "fontWeight": "bold",
}

WIZARD_STEP_INACTIVE = {
    **WIZARD_STEP_ACTIVE,
    "backgroundColor": COLORS["grid"],
    "color": COLORS["muted"],
}

WIZARD_STEP_COMPLETE = {
    **WIZARD_STEP_ACTIVE,
    "backgroundColor": COLORS["low"],
}

INDEX_STRING = """<!DOCTYPE html>
<html>
<head>
{%metas%}
<title>{%title%}</title>
{%favicon%}
{%css%}
<style>
    body { background-color: #1a1a2e; font-family: Inter, system-ui, sans-serif; }
    .model-landscape-shell { min-height: 100vh; background-color: #1a1a2e; }
    .model-landscape-sidebar {
        background-color: #16213e;
        border-right: 1px solid #2a2a4a;
        position: fixed;
        top: 0;
        left: 0;
        width: 280px;
        min-height: 100vh;
        padding: 20px;
        display: flex;
        flex-direction: column;
        gap: 16px;
        z-index: 1000;
    }
    .model-landscape-sidebar-nav {
        flex: 1 1 auto;
        overflow-y: auto;
        padding-right: 4px;
    }
    .model-landscape-sidebar-bottom-action {
        margin-top: auto;
        padding-top: 8px;
    }
    .model-landscape-sidebar-cta {
        color: #fff !important;
        background: linear-gradient(135deg, #0f3460 0%, #e94560 100%);
        border: 1px solid rgba(233, 69, 96, 0.4);
        border-radius: 10px;
        padding: 12px 14px;
        font-weight: 600;
        box-shadow: 0 10px 24px rgba(15, 52, 96, 0.22);
    }
    .model-landscape-sidebar-cta:hover,
    .model-landscape-sidebar-cta.active {
        color: #fff !important;
        background: linear-gradient(135deg, #16497f 0%, #ee5e76 100%) !important;
        transform: translateY(-1px);
    }
    .model-landscape-sidebar-footer { margin-top: 12px; }
    .model-landscape-sidebar-description {
        display: block;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        max-width: 100%;
        line-height: 1.35;
    }
    .model-landscape-content {
        margin-left: 300px;
        padding: 20px;
        min-height: 100vh;
        background-color: #1a1a2e;
    }
    /*
     * Dash 4 dcc components (Dropdown, DatePicker, ...) read their colours from
     * --Dash-* custom properties whose defaults in dcc.css are a light palette
     * (white fill, dark text). The trigger button uses that white fill but sets
     * `color: inherit`, so under DARKLY the selected value inherits light text and
     * renders white-on-white while the clear "x" and caret stay visible.
     * Re-point the variables at the dark palette. They are set on `body` rather
     * than `:root` so they win over dcc.css, which is injected later at runtime.
     */
    body {
        --Dash-Stroke-Strong: #3a4a6a;
        --Dash-Stroke-Weak: #2a2a4a;
        --Dash-Fill-Interactive-Strong: #3498db;
        --Dash-Fill-Interactive-Weak: rgba(255, 255, 255, 0.06);
        --Dash-Fill-Inverse-Strong: #1e2d42;
        --Dash-Text-Primary: #eee;
        --Dash-Text-Strong: #eee;
        --Dash-Text-Weak: #b4bdd0;
        --Dash-Text-Disabled: #9aa4ba;
        --Dash-Fill-Primary-Hover: rgba(255, 255, 255, 0.06);
        --Dash-Fill-Primary-Active: rgba(255, 255, 255, 0.12);
        --Dash-Fill-Disabled: rgba(255, 255, 255, 0.12);
        --Dash-Shading-Strong: rgba(0, 0, 0, 0.55);
        --Dash-Shading-Weak: rgba(0, 0, 0, 0.35);
    }
    body .dash-dropdown,
    body .dash-dropdown-content {
        background: var(--Dash-Fill-Inverse-Strong);
        color: var(--Dash-Text-Primary);
    }
    body .dash-dropdown-value { color: var(--Dash-Text-Primary); }
    body .dash-dropdown-placeholder { color: var(--Dash-Text-Disabled); }
    body .dash-dropdown-content { z-index: 1050; }
    .model-landscape-sidebar-dropdown,
    .model-landscape-sidebar-dropdown .dash-dropdown-value {
        max-width: 100%;
    }
    .model-landscape-sidebar-dropdown .dash-dropdown-value {
        display: block;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }
    .DateInput_input { background-color: #1e2d42 !important; color: #ccc !important;
                       border-color: #2a2a4a !important; font-size: 0.85rem !important; }
    .DateRangePickerInput { background-color: #1e2d42 !important; }
    .DateRangePickerInput_arrow svg { fill: #b4bdd0 !important; }
    .nav-link { color: #b4bdd0 !important; padding: 10px 15px; border-radius: 6px; margin: 2px 0; }
    .nav-link:hover { color: #eee !important; background-color: #0f3460 !important; }
    .nav-link.active { color: #fff !important; background-color: #0f3460 !important; }
    @media (max-width: 991px) {
        .model-landscape-sidebar {
            position: relative;
            width: 100%;
            min-height: auto;
            border-right: none;
            border-bottom: 1px solid #2a2a4a;
        }
        .model-landscape-sidebar-nav {
            overflow-y: visible;
            padding-right: 0;
        }
        .model-landscape-sidebar-bottom-action {
            margin-top: 0;
            padding-top: 0;
        }
        .model-landscape-content {
            margin-left: 0;
            padding: 16px;
        }
    }
    @media (max-width: 575px) {
        .model-landscape-sidebar { padding: 16px; }
        .model-landscape-content { padding: 12px; }
    }
</style>
</head>
<body>
{%app_entry%}
<footer>
{%config%}
{%scripts%}
{%renderer%}
</footer>
</body>
</html>"""
