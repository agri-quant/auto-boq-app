import streamlit as st
import pandas as pd
import json
import io
import math
import tempfile
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
import google.generativeai as genai

# Try importing ezdxf for CAD parsing
try:
    import ezdxf
    HAS_EZDXF = True
except ImportError:
    HAS_EZDXF = False

st.set_page_config(
    page_title="Auto-BOQ Engine Pro",
    page_icon="🏗️",
    layout="wide"
)

st.title("🏗️ Auto-BOQ Generator & CAD Extraction Pro")
st.caption("AI & Spatial Quantity Surveying Engine (BESMM4 Aligned)")

# Sidebar Settings
st.sidebar.header("⚙️ Configuration")
api_key = st.sidebar.text_input("Gemini API Key", type="password")
contingency_rate = st.sidebar.slider("Contingency (%)", 0.0, 15.0, 5.0) / 100.0
vat_rate = st.sidebar.slider("VAT (%)", 0.0, 15.0, 7.5) / 100.0

# CAD Processing Helper Function
def parse_dxf_bytes(file_bytes, wall_layer, door_layer, window_layer, wall_height, door_h, win_h):
    # Save uploaded bytes to a temporary DXF file for ezdxf
    with tempfile.NamedTemporaryFile(delete=False, suffix=".dxf") as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    doc = ezdxf.readfile(tmp_path)
    msp = doc.modelspace()

    # Get available layers for user selection if needed
    all_layers = [layer.dxf.name for layer in doc.layers]

    gross_wall_length = 0.0
    openings_list = []

    # 1. Calculate Wall Lines & Polylines
    for entity in msp.query(f'*[layer=="{wall_layer}"]'):
        if entity.dxftype() == 'LINE':
            s, e = entity.dxf.start, entity.dxf.end
            gross_wall_length += math.hypot(e.x - s.x, e.y - s.y)
        elif entity.dxftype() == 'LWPOLYLINE':
            pts = entity.get_points()
            for i in range(len(pts) - 1):
                p1, p2 = pts[i], pts[i+1]
                gross_wall_length += math.hypot(p2[0] - p1[0], p2[1] - p1[1])

    # 2. Extract Opening Deductions (Doors)
    door_deductions = 0.0
    for block in msp.query(f'INSERT[layer=="{door_layer}"]'):
        sx = abs(block.dxf.xscale)
        width = 0.9 * sx  # Default 0.9m door width scaled
        area = width * door_h
        door_deductions += area
        openings_list.append({"Type": "Door", "Layer": door_layer, "Width (m)": round(width, 2), "Height (m)": door_h, "Deduction (m²)": round(area, 2)})

    # 3. Extract Opening Deductions (Windows)
    win_deductions = 0.0
    for block in msp.query(f'INSERT[layer=="{window_layer}"]'):
        sx = abs(block.dxf.xscale)
        width = 1.2 * sx  # Default 1.2m window width scaled
        area = width * win_h
        win_deductions += area
        openings_list.append({"Type": "Window", "Layer": window_layer, "Width (m)": round(width, 2), "Height (m)": win_h, "Deduction (m²)": round(area, 2)})

    gross_wall_area = gross_wall_length * wall_height
    total_deductions = door_deductions + win_deductions
    net_wall_area = max(0.0, gross_wall_area - total_deductions)

    return {
        "all_layers": all_layers,
        "gross_length": round(gross_wall_length, 2),
        "gross_area": round(gross_wall_area, 2),
        "total_deductions": round(total_deductions, 2),
        "net_area": round(net_wall_area, 2),
        "openings": openings_list
    }

# App Tabs
tab1, tab2 = st.tabs(["📁 DXF / CAD Automatic Take-Off", "📝 Text Specs to BOQ"])

with tab1:
    st.subheader("Automated CAD Drawing Extraction & Spacing Deductions")
    
    if not HAS_EZDXF:
        st.warning("⚠️ `ezdxf` library is not installed. Run `pip install ezdxf` to enable CAD ingestion.")
    
    uploaded_dxf = st.file_uploader("Upload Architectural Floor Plan (.dxf)", type=["dxf"])

    if uploaded_dxf:
        file_bytes = uploaded_dxf.read()
        
        col_c1, col_c2, col_c3 = st.columns(3)
        with col_c1:
            wall_layer = st.text_input("Wall Layer Name", value="WALLS")
            wall_h = st.number_input("Wall Height (m)", value=3.0, step=0.1)
        with col_c2:
            door_layer = st.text_input("Door Layer Name", value="DOORS")
            door_h = st.number_input("Standard Door Height (m)", value=2.1, step=0.1)
        with col_c3:
            win_layer = st.text_input("Window Layer Name", value="WINDOWS")
            win_h = st.number_input("Standard Window Height (m)", value=1.5, step=0.1)

        if st.button("📐 Extract CAD Quantities & Compute Deductions", type="primary"):
            with st.spinner("Processing CAD vector geometry and measuring wall centerlines..."):
                try:
                    cad_res = parse_dxf_bytes(file_bytes, wall_layer, door_layer, win_layer, wall_h, door_h, win_h)
                    
                    st.success("Drawing Processed Successfully!")
                    
                    # Key CAD KPI Metrics
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Gross Wall Length", f"{cad_res['gross_length']} m")
                    m2.metric("Gross Wall Area", f"{cad_res['gross_area']} m²")
                    m3.metric("Opening Deductions", f"-{cad_res['total_deductions']} m²")
                    m4.metric("Net Blockwork Area", f"{cad_res['net_area']} m²", delta=f"{cad_res['net_area'] - cad_res['gross_area']} m²")

                    # Openings Detail Table
                    if cad_res['openings']:
                        st.write("**Detected Openings (Doors/Windows):**")
                        st.dataframe(pd.DataFrame(cad_res['openings']), use_container_width=True)

                    # Auto-Generated BOQ Items from Drawing
                    st.write("### Auto-Generated BESMM4 BOQ Schedule")
                    boq_cad_items = [
                        {"Item No.": "3.01", "Description": f"225mm Sandcrete blockwork in superstructure (Net Area after deductions)", "Qty": cad_res['net_area'], "Unit": "m²", "Rate": 7800.0, "Amount": cad_res['net_area'] * 7800.0},
                        {"Item No.": "5.01", "Description": f"Internal cement plastering (1:4) to block walls both sides", "Qty": cad_res['net_area'] * 2, "Unit": "m²", "Rate": 2200.0, "Amount": (cad_res['net_area'] * 2) * 2200.0}
                    ]
                    
                    df_cad_boq = pd.DataFrame(boq_cad_items)
                    st.dataframe(df_cad_boq.style.format({"Qty": "{:,.2f}", "Rate": "₦{:,.2f}", "Amount": "₦{:,.2f}"}), use_container_width=True)

                except Exception as e:
                    st.error(f"Error parsing DXF file: {str(e)}. Please verify layer names in your CAD drawing.")

with tab2:
    st.info("Spec-to-BOQ AI extraction tab active.")
