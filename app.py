import streamlit as st
import pandas as pd
import io
import math
import tempfile
import google.generativeai as genai
from PIL import Image

try:
    import ezdxf
    HAS_EZDXF = True
except ImportError:
    HAS_EZDXF = False

st.set_page_config(page_title="Universal Architectural BOQ Engine", page_icon="🏗️", layout="wide")

st.title("🏗️ Architectural BOQ Take-Off Engine")
st.caption("Generate complete unpriced Bill of Quantities (Substructure to Finishes) from PDF or DXF Floor Plans")

# Sidebar Configuration
st.sidebar.header("⚙️ Building Specifications")
api_key = st.sidebar.text_input("Gemini API Key (Required for PDF Parsing)", type="password")
wall_height = st.sidebar.number_input("Floor-to-Ceiling Height (m)", value=3.0, step=0.1)
trench_depth = st.sidebar.number_input("Foundation Trench Depth (m)", value=1.0, step=0.1)
trench_width = st.sidebar.number_input("Foundation Trench Width (m)", value=0.6, step=0.05)

# ---------------------------------------------------------
# PARAMETRIC FULL-BUILDING BOQ TAKE-OFF GENERATOR (BESMM4)
# ---------------------------------------------------------
def generate_unpriced_boq(gross_wall_length, footprint_area, total_opening_deductions, door_count, win_count):
    net_wall_area = max(0.0, (gross_wall_length * wall_height) - total_opening_deductions)
    
    # Substructure Deductions
    trench_vol = gross_wall_length * trench_width * trench_depth
    footing_conc_vol = gross_wall_length * trench_width * 0.225
    hardcore_vol = footprint_area * 0.15
    slab_conc_vol = footprint_area * 0.15
    
    # Superstructure Deductions
    est_columns_count = math.ceil(gross_wall_length / 3.5)
    column_conc_vol = est_columns_count * (0.225 * 0.225) * wall_height
    rebar_weight_kg = (footing_conc_vol + slab_conc_vol + column_conc_vol) * 85.0
    roof_area = footprint_area * 1.25
    plastering_area = net_wall_area * 2.0

    boq_items = [
        # BILL 1: SUBSTRUCTURE
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.01", "Description": "Site clearance and removing topsoil 150mm deep", "Qty": round(footprint_area * 1.2, 2), "Unit": "m²"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.02", "Description": f"Excavation to foundation trenches not exceeding {trench_depth}m deep", "Qty": round(trench_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.03", "Description": "Plain concrete (1:3:6) in strip foundation footings", "Qty": round(footing_conc_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.04", "Description": "150mm thick well-compacted hardcore bed under floor slab", "Qty": round(hardcore_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.05", "Description": "Reinforced concrete (1:2:4) in 150mm ground bed slab", "Qty": round(slab_conc_vol, 2), "Unit": "m³"},

        # BILL 2: SUPERSTRUCTURE FRAME & MASONRY
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.01", "Description": "Reinforced concrete Grade 25/20 in isolated columns", "Qty": round(column_conc_vol, 2), "Unit": "m³"},
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.02", "Description": "High yield deformed bar reinforcement (Y12-Y16) cut, bent and laid", "Qty": round(rebar_weight_kg, 2), "Unit": "kg"},
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.03", "Description": "225mm sandcrete hollow blockwork bedded in cement mortar (Net Area)", "Qty": round(net_wall_area, 2), "Unit": "m²"},

        # BILL 3: ROOFING WORKS
        {"Bill": "3.0", "Element": "Roofing Works", "Item No.": "3.01", "Description": "Sawn hardwood timber roof truss structure including purlins and rafters", "Qty": round(roof_area, 2), "Unit": "m²"},
        {"Bill": "3.0", "Element": "Roofing Works", "Item No.": "3.02", "Description": "0.55mm Longspan Aluminium roofing sheets fixed to timber structure", "Qty": round(roof_area, 2), "Unit": "m²"},

        # BILL 4: ARCHITECTURAL FINISHES
        {"Bill": "4.0", "Element": "Finishes", "Item No.": "4.01", "Description": "15mm Cement plastering (1:4) to block walls internally and externally", "Qty": round(plastering_area, 2), "Unit": "m²"},
        {"Bill": "4.0", "Element": "Finishes", "Item No.": "4.02", "Description": "600x600mm Vitrified floor tiles bedded in cement mortar", "Qty": round(footprint_area, 2), "Unit": "m²"},
        {"Bill": "4.0", "Element": "Finishes", "Item No.": "4.03", "Description": "POP ceiling board finishes including cornices", "Qty": round(footprint_area, 2), "Unit": "m²"},

        # BILL 5: DOORS & WINDOWS
        {"Bill": "5.0", "Element": "Doors & Windows", "Item No.": "5.01", "Description": "Standard flush wooden/security doors fully hung with ironmongery", "Qty": max(1, door_count), "Unit": "nr"},
        {"Bill": "5.0", "Element": "Doors & Windows", "Item No.": "5.02", "Description": "Glazed aluminium sliding windows including burglar proofing", "Qty": max(1, win_count), "Unit": "nr"}
    ]
    return pd.DataFrame(boq_items)

# ---------------------------------------------------------
# FILE UPLOADER HANDLER (DXF & PDF)
# ---------------------------------------------------------
uploaded_file = st.file_uploader("Upload Architectural Floor Plan (.dxf or .pdf)", type=["dxf", "pdf"])

if uploaded_file:
    file_type = uploaded_file.name.split(".")[-1].lower()

    if file_type == "dxf":
        st.subheader("📐 DXF CAD Extraction")
        col1, col2, col3 = st.columns(3)
        with col1: wall_layer = st.text_input("Wall Layer Name", value="WALLS")
        with col2: door_layer = st.text_input("Door Layer Name", value="DOORS")
        with col3: win_layer = st.text_input("Window Layer Name", value="WINDOWS")

        if st.button("🚀 Process DXF & Generate Full BOQ", type="primary"):
            with st.spinner("Extracting vector geometry..."):
                with tempfile.NamedTemporaryFile(delete=False, suffix=".dxf") as tmp:
                    tmp.write(uploaded_file.read())
                    tmp_path = tmp.name

                doc = ezdxf.readfile(tmp_path)
                msp = doc.modelspace()

                gross_wall_len = 0.0
                x_coords, y_coords = [], []

                for entity in msp.query(f'*[layer=="{wall_layer}"]'):
                    if entity.dxftype() == 'LINE':
                        s, e = entity.dxf.start, entity.dxf.end
                        gross_wall_len += math.hypot(e.x - s.x, e.y - s.y)
                        x_coords.extend([s.x, e.x])
                        y_coords.extend([s.y, e.y])
                    elif entity.dxftype() == 'LWPOLYLINE':
                        pts = entity.get_points()
                        for i in range(len(pts) - 1):
                            p1, p2 = pts[i], pts[i+1]
                            gross_wall_len += math.hypot(p2[0] - p1[0], p2[1] - p1[1])

                footprint_area = (max(x_coords) - min(x_coords)) * (max(y_coords) - min(y_coords)) * 0.75 if x_coords else (gross_wall_len / 4)**2
                door_count = len(list(msp.query(f'INSERT[layer=="{door_layer}"]')))
                win_count = len(list(msp.query(f'INSERT[layer=="{win_layer}"]')))
                deductions = (door_count * 0.9 * 2.1) + (win_count * 1.2 * 1.5)

                df_boq = generate_unpriced_boq(gross_wall_len, footprint_area, deductions, door_count, win_count)
                
                st.success("Full BOQ Quantities Derived!")
                st.dataframe(df_boq[["Bill", "Element", "Item No.", "Description", "Qty", "Unit"]], use_container_width=True)

    elif file_type == "pdf":
        st.subheader("📄 PDF Spatial Take-Off (AI Engine)")
        
        if not api_key:
            st.warning("⚠️ Please enter your Gemini API Key in the sidebar to process PDF floor plans.")
        else:
            if st.button("🚀 Analyze PDF Plan & Generate BOQ", type="primary"):
                with st.spinner("Analyzing PDF dimensions and spatial geometry..."):
                    genai.configure(api_key=api_key)
                    model = genai.GenerativeModel("gemini-1.5-flash")

                    # Prompt Gemini Vision to extract basic dimensional quantities from PDF plan
                    prompt = """
                    You are a Quantity Surveyor. Analyze this floor plan PDF image and return JSON format with:
                    1. "total_wall_perimeter_m": estimated sum of wall lengths in meters.
                    2. "building_footprint_m2": total floor area in square meters.
                    3. "door_count": total number of doors.
                    4. "window_count": total number of windows.
                    Respond ONLY with valid JSON. Example: {"total_wall_perimeter_m": 85.0, "building_footprint_m2": 120.0, "door_count": 8, "window_count": 10}
                    """
                    
                    # Convert PDF page 1 to image or pass raw file bytes to Gemini
                    pdf_bytes = uploaded_file.read()
                    response = model.generate_content([
                        {"mime_type": "application/pdf", "data": pdf_bytes},
                        prompt
                    ])
                    
                    try:
                        import json
                        clean_json = response.text.replace("```json", "").replace("```", "").strip()
                        data = json.loads(clean_json)
                        
                        wall_len = float(data.get("total_wall_perimeter_m", 80.0))
                        fp_area = float(data.get("building_footprint_m2", 110.0))
                        doors = int(data.get("door_count", 6))
                        windows = int(data.get("window_count", 8))
                        deductions = (doors * 0.9 * 2.1) + (windows * 1.2 * 1.5)

                        df_boq = generate_unpriced_boq(wall_len, fp_area, deductions, doors, windows)
                        
                        st.success("PDF Dimensional Quantities Derived!")
                        st.dataframe(df_boq[["Bill", "Element", "Item No.", "Description", "Qty", "Unit"]], use_container_width=True)
                    except Exception as e:
                        st.error(f"Could not read dimensions from PDF. Error: {str(e)}")
