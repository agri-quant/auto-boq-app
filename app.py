import streamlit as st
import pandas as pd
import io
import math
import tempfile

try:
    import ezdxf
    HAS_EZDXF = True
except ImportError:
    HAS_EZDXF = False

st.set_page_config(page_title="Auto-BOQ Engine (Quantities Only)", page_icon="🏗️", layout="wide")

st.title("🏗️ Pure Take-Off & BOQ Engine")
st.caption("Automated Measurement Schedule (Substructure to Finishes) from DXF Floor Plans")

# Configuration Sidebar
st.sidebar.header("⚙️ Take-Off Assumptions")
wall_height = st.sidebar.number_input("Floor-to-Ceiling Height (m)", value=3.0, step=0.1)
trench_depth = st.sidebar.number_input("Foundation Trench Depth (m)", value=1.0, step=0.1)
trench_width = st.sidebar.number_input("Foundation Trench Width (m)", value=0.6, step=0.05)

def extract_pure_boq_from_dxf(file_bytes, wall_layer, door_layer, win_layer):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".dxf") as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    doc = ezdxf.readfile(tmp_path)
    msp = doc.modelspace()

    gross_wall_length = 0.0
    x_coords, y_coords = [], []

    # 1. Parse Wall Lines & Geometry
    for entity in msp.query(f'*[layer=="{wall_layer}"]'):
        if entity.dxftype() == 'LINE':
            s, e = entity.dxf.start, entity.dxf.end
            gross_wall_length += math.hypot(e.x - s.x, e.y - s.y)
            x_coords.extend([s.x, e.x])
            y_coords.extend([s.y, e.y])
        elif entity.dxftype() == 'LWPOLYLINE':
            pts = entity.get_points()
            for i in range(len(pts) - 1):
                p1, p2 = pts[i], pts[i+1]
                gross_wall_length += math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                x_coords.append(p1[0])
                y_coords.append(p1[1])

    # 2. Footprint Area Calculation
    if x_coords and y_coords:
        building_width = max(x_coords) - min(x_coords)
        building_length = max(y_coords) - min(y_coords)
        footprint_area = building_width * building_length * 0.75
    else:
        footprint_area = (gross_wall_length / 4) ** 2

    # 3. Openings & Deductions
    door_deductions = 0.0
    door_count = 0
    for block in msp.query(f'INSERT[layer=="{door_layer}"]'):
        width = 0.9 * abs(block.dxf.xscale)
        door_deductions += (width * 2.1)
        door_count += 1

    win_deductions = 0.0
    win_count = 0
    for block in msp.query(f'INSERT[layer=="{win_layer}"]'):
        width = 1.2 * abs(block.dxf.xscale)
        win_deductions += (width * 1.5)
        win_count += 1

    total_opening_deductions = door_deductions + win_deductions
    gross_wall_area = gross_wall_length * wall_height
    net_wall_area = max(0.0, gross_wall_area - total_opening_deductions)

    # 4. Quantity Derivations
    trench_vol = gross_wall_length * trench_width * trench_depth
    footing_conc_vol = gross_wall_length * trench_width * 0.225
    hardcore_vol = footprint_area * 0.15
    slab_conc_vol = footprint_area * 0.15
    est_columns_count = math.ceil(gross_wall_length / 3.5)
    column_conc_vol = est_columns_count * (0.225 * 0.225) * wall_height
    rebar_weight_kg = (footing_conc_vol + slab_conc_vol + column_conc_vol) * 85.0
    roof_area = footprint_area * 1.25
    plastering_area = net_wall_area * 2.0

    # 5. Pure Bill of Quantities Schedule
    boq_items = [
        # BILL 1: SUBSTRUCTURE
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.01", "Description": "Site clearance and removing topsoil 150mm deep", "Qty": round(footprint_area * 1.2, 2), "Unit": "m²"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.02", "Description": f"Excavation to foundation trenches not exceeding {trench_depth}m deep", "Qty": round(trench_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.03", "Description": "Plain concrete (1:3:6) in strip foundation footings", "Qty": round(footing_conc_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.04", "Description": "150mm thick well-compacted hardcore bed under floor slab", "Qty": round(hardcore_vol, 2), "Unit": "m³"},
        {"Bill": "1.0", "Element": "Substructure", "Item No.": "1.05", "Description": "Reinforced concrete (1:2:4) in 150mm ground bed slab", "Qty": round(slab_conc_vol, 2), "Unit": "m³"},

        # BILL 2: SUPERSTRUCTURE FRAME & WALLS
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.01", "Description": "Reinforced concrete Grade 25/20 in isolated columns", "Qty": round(column_conc_vol, 2), "Unit": "m³"},
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.02", "Description": "High yield deformed bar reinforcement (Y12-Y16) cut, bent and laid", "Qty": round(rebar_weight_kg, 2), "Unit": "kg"},
        {"Bill": "2.0", "Element": "Frame & Masonry", "Item No.": "2.03", "Description": "225mm sandcrete hollow blockwork bedded in cement mortar (Net Area)", "Qty": round(net_wall_area, 2), "Unit": "m²"},

        # BILL 3: ROOFING & COVERING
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

# UI Layout
uploaded_file = st.file_uploader("Upload Floor Plan (.dxf)", type=["dxf"])

if uploaded_file and HAS_EZDXF:
    col1, col2, col3 = st.columns(3)
    with col1: wall_layer = st.text_input("Wall Layer Name", value="WALLS")
    with col2: door_layer = st.text_input("Door Layer Name", value="DOORS")
    with col3: win_layer = st.text_input("Window Layer Name", value="WINDOWS")

    if st.button("🚀 Extract Full Building BOQ Schedule", type="primary"):
        with st.spinner("Processing drawing and computing quantities..."):
            df_boq = extract_pure_boq_from_dxf(uploaded_file.read(), wall_layer, door_layer, win_layer)
            
            st.success("Complete Bill of Quantities Schedule Generated!")
            
            # Display Clean Table
            st.dataframe(
                df_boq[["Bill", "Element", "Item No.", "Description", "Qty", "Unit"]].style.format({"Qty": "{:,.2f}"}),
                use_container_width=True
            )
