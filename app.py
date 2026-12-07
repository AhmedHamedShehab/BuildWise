import os
import io
import json
import math
import tempfile
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from PIL import Image
from dotenv import load_dotenv
from google import genai
from google.genai import types
import ezdxf
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

load_dotenv()

st.set_page_config(page_title="BuildWise AI", page_icon="🏗️", layout="wide")

LANGS = {
    "العربية": "ar",
    "English": "en",
}
if "lang" not in st.session_state:
    st.session_state.lang = "ar"

AR = st.session_state.lang == "ar"
TXT = {
    "title": "BuildWise | مساعد التصميم والبناء الذكي" if AR else "BuildWise | AI Design & Construction Assistant",
    "subtitle": "من الاسكتش إلى مخطط CAD، ثم تصور بصري للشقة بعد التشطيب." if AR else "From hand sketch to editable CAD, then a visual apartment finish concept.",
    "sketch": "صورة الاسكتش / المخطط" if AR else "Sketch / floor plan image",
    "dimensions": "صورة المقاسات (اختياري)" if AR else "Dimension reference image (optional)",
    "notes": "ملاحظاتك" if AR else "Your notes",
    "notes_hint": "مثال: المدخل من أسفل الرسم، الوحدة بالمتر، ارتفاع الحائط 3 متر..." if AR else "Example: entrance at bottom, units in meters, wall height 3 m...",
    "analyze": "حلّل الاسكتش وأنشئ مخطط CAD" if AR else "Analyze sketch and create CAD plan",
    "analyzing": "جاري فهم الرسم واستخراج الهندسة..." if AR else "Interpreting sketch geometry...",
    "missing": "أضف GEMINI_API_KEY في ملف .env أولاً." if AR else "Add GEMINI_API_KEY to .env first.",
    "result": "المخطط المستخرج" if AR else "Extracted plan",
    "download_dxf": "تحميل DXF" if AR else "Download DXF",
    "download_pdf": "تحميل تقرير الأبعاد" if AR else "Download dimension report",
    "review": "راجع كل الأبعاد والتوزيع. أي قيمة غير مؤكدة يجب مراجعتها قبل التنفيذ." if AR else "Review all dimensions and layout. Uncertain values must be checked before construction.",
    "rooms": "الغرف" if AR else "Rooms",
    "walls": "الحوائط المستخرجة" if AR else "Detected walls",
    "style": "ستايل التشطيب" if AR else "Interior style",
    "generate": "ولّد تصور 3D للشقة" if AR else "Generate apartment 3D concept",
    "generating": "جاري توليد التصور..." if AR else "Generating visual concept...",
    "render": "تصور التشطيب" if AR else "Interior concept",
    "image_missing": "لم يرجع الموديل صورة. جرّب مرة أخرى أو غيّر وصف التصميم." if AR else "The model returned no image. Try again or change the design brief.",
    "error": "حدث خطأ: " if AR else "Error: ",
    "disclaimer": "الناتج تصور مبدئي وليس رسومات تنفيذية أو إنشائية معتمدة. يجب مراجعة مهندس مختص، خصوصًا الأبعاد والحوائط الحاملة ومواقع الخدمات." if AR else "This is a preliminary concept, not approved construction or structural documentation. A qualified engineer must verify dimensions, load-bearing walls, and services.",
    "project": "اسم المشروع" if AR else "Project name",
    "wall_height": "ارتفاع الحائط (متر)" if AR else "Wall height (m)",
    "floor": "عدد الأدوار" if AR else "Number of floors",
    "design_notes": "تفاصيل التشطيب المطلوبة" if AR else "Finishing brief",
    "design_hint": "مثال: مودرن دافئ، ألوان بيج وخشب، أثاث عملي، إضاءة مخفية..." if AR else "Example: warm modern, beige and wood, practical furniture, indirect lighting...",
    "save_image": "تحميل صورة التصور" if AR else "Download concept image",
    "no_data": "حلّل الاسكتش أولاً." if AR else "Analyze a sketch first.",
}
st.sidebar.selectbox("Language / اللغة", list(LANGS.keys()), index=0 if AR else 1, key="language_choice")
if st.session_state.language_choice != ("العربية" if AR else "English"):
    st.session_state.lang = LANGS[st.session_state.language_choice]
    st.rerun()

st.title("🏗️ " + TXT["title"])
st.write(TXT["subtitle"])
st.info(TXT["disclaimer"])


def call_with_retry(operation, attempts=4):
    """Retry transient server overloads, but never retry exhausted/zero quota."""
    for attempt in range(attempts):
        try:
            return operation()
        except Exception as exc:
            message = str(exc).upper()
            quota_exhausted = (
                "RESOURCE_EXHAUSTED" in message
                or "QUOTA EXCEEDED" in message
                or "LIMIT: 0" in message
                or "FREE_TIER" in message
            )
            if quota_exhausted:
                raise RuntimeError(
                    "The selected Gemini model has no available quota for this API project. "
                    "Retrying will not fix a zero-quota limit. Use the 3D preview, or enable billing / "
                    "choose a model with available image-generation quota. Original error: " + str(exc)
                ) from exc
            transient = any(token in message for token in (
                "503", "UNAVAILABLE", "500", "502", "504", "INTERNAL SERVER ERROR"
            ))
            if not transient or attempt == attempts - 1:
                if transient:
                    raise RuntimeError(
                        "Gemini is temporarily overloaded or unavailable. "
                        "Please wait a minute and try again. Original error: " + str(exc)
                    ) from exc
                raise
            time.sleep(2 ** (attempt + 1))

def get_client():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError(TXT["missing"])
    return genai.Client(api_key=key)

def image_part(upload):
    """Convert an uploaded file, bytes buffer, or already-open PIL image to a Gemini image part."""
    if isinstance(upload, Image.Image):
        img = upload.convert("RGB")
    elif isinstance(upload, (bytes, bytearray)):
        img = Image.open(io.BytesIO(upload)).convert("RGB")
    else:
        # Streamlit UploadedFile / BytesIO / filesystem file-like object
        if hasattr(upload, "seek"):
            upload.seek(0)
        img = Image.open(upload).convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg")

def parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The model did not return valid JSON.")
    return json.loads(text[start:end + 1])

def analyze_sketch(sketch, dimensions, notes, wall_height):
    client = get_client()
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    prompt = f"""
You are an architectural sketch interpretation assistant. Inspect the attached hand sketch carefully.
Return ONLY valid JSON. Do not invent dimensions. Coordinate system: meters, origin (0,0) at bottom-left of the overall plan, x to right, y upward.
Schema:
{{
 "project_name":"Untitled",
 "units":"m",
 "wall_height_m":{wall_height},
 "overall_bounds":{{"min_x":0,"min_y":0,"max_x":null,"max_y":null}},
 "rooms":[{{"name":"Living","x_m":0,"y_m":0,"width_m":null,"length_m":null,"confidence":"low","dimension_source":"visible|user_note|estimated|unknown","notes":""}}],
 "walls":[{{"x1":0,"y1":0,"x2":4,"y2":0,"thickness_m":0.15,"confidence":"low","type":"exterior|interior"}}],
 "openings":[{{"type":"door|window","wall_index":0,"offset_m":0.5,"width_m":0.9,"height_m":2.1,"swing":"left|right|none","confidence":"low"}}],
 "uncertain_dimensions":[],
 "assumptions":[],
 "layout_notes":[]
}}
Rules:
- Read the uploaded drawing as a connected floor plan, not as separate room cards.
- Infer room positions and adjacency from the drawn layout; use shared wall coordinates for adjacent rooms.
- Create wall segments that follow the actual visible plan outline and internal partitions.
- Rooms use x_m,y_m as their bottom-left anchor, width_m along x and length_m along y only when the shape is rectangular. If irregular, include polygon_m:[[x,y],...] and set width/length if known.
- For walls, provide endpoints and thickness. Split wall segments at doors/windows; opening.wall_index refers to the wall list before splitting.
- If exact scale cannot be recovered, do not pretend coordinates are exact. Mark estimated geometry and list what needs confirmation.
- Never assume a wall is load-bearing.
- Do not fabricate doors/windows if not visible; mention uncertainty.
- Dimension values explicitly written by the user take priority over visual estimates.
- User notes: {notes}
- Wall height: {wall_height} m
"""
    contents = [prompt, image_part(sketch)]
    if dimensions is not None:
        contents.append(image_part(dimensions))
    response = call_with_retry(lambda: client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
    ))
    data = parse_json(response.text)
    data.setdefault("rooms", [])
    data.setdefault("walls", [])
    data.setdefault("openings", [])
    data.setdefault("uncertain_dimensions", [])
    data.setdefault("assumptions", [])
    data.setdefault("layout_notes", [])
    return data

def valid_point_pair(w):
    return all(k in w and w[k] is not None for k in ("x1", "y1", "x2", "y2"))

def derive_room_walls(data):
    """Fallback: derive shared wall edges from room outlines when AI omits wall segments."""
    edges = {}
    for room in data.get("rooms", []):
        poly = room.get("polygon_m")
        if poly and len(poly) >= 3:
            pts = [(float(p[0]), float(p[1])) for p in poly]
        else:
            x,y,w,h = room.get("x_m"),room.get("y_m"),room.get("width_m"),room.get("length_m")
            if None in (x,y,w,h) or float(w)<=0 or float(h)<=0:
                continue
            x,y,w,h = map(float,(x,y,w,h))
            pts = [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
        for a,b in zip(pts, pts[1:]+pts[:1]):
            # Rounded keys deduplicate shared room boundaries.
            ka=(round(a[0],3),round(a[1],3)); kb=(round(b[0],3),round(b[1],3))
            key=tuple(sorted((ka,kb)))
            edges[key]={"x1":a[0],"y1":a[1],"x2":b[0],"y2":b[1],"thickness_m":0.15,"type":"interior"}
    return list(edges.values())

def make_dxf(data, path):
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for name, color in [("WALLS",7),("ROOM_LABELS",3),("DIMENSIONS",5),("DOORS",1),("WINDOWS",4),("ROOM_AREAS",8)]:
        if name not in doc.layers:
            doc.layers.new(name, dxfattribs={"color":color})
    walls = data.get("walls", [])
    if not walls:
        walls = derive_room_walls(data)
    # Draw wall faces as parallel lines, leaving gaps where doors/windows are detected.
    for wi, wall in enumerate(walls):
        if not valid_point_pair(wall):
            continue
        x1,y1,x2,y2 = [float(wall[k]) for k in ("x1","y1","x2","y2")]
        dx,dy = x2-x1,y2-y1
        length = math.hypot(dx,dy)
        if length <= 0:
            continue
        thick = float(wall.get("thickness_m") or 0.15)
        nx,ny = -dy/length*thick/2, dx/length*thick/2
        intervals = []
        for op in data.get("openings", []):
            try:
                opening_wall_index = int(op.get("wall_index", -1))
            except (TypeError, ValueError):
                opening_wall_index = -1
            if opening_wall_index == wi:
                center = float(op.get("offset_m") or 0)
                half = float(op.get("width_m") or 0.9) / 2
                lo, hi = max(0.0, center-half), min(length, center+half)
                if hi > lo:
                    intervals.append((lo, hi))
        intervals.sort()
        merged = []
        for lo, hi in intervals:
            if merged and lo <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
            else:
                merged.append((lo, hi))
        spans, cursor = [], 0.0
        for lo, hi in merged:
            if lo > cursor: spans.append((cursor, lo))
            cursor = max(cursor, hi)
        if cursor < length: spans.append((cursor, length))
        for lo, hi in spans:
            ax,ay=x1+dx*lo/length,y1+dy*lo/length
            bx,by=x1+dx*hi/length,y1+dy*hi/length
            msp.add_line((ax+nx,ay+ny),(bx+nx,by+ny),dxfattribs={"layer":"WALLS"})
            msp.add_line((ax-nx,ay-ny),(bx-nx,by-ny),dxfattribs={"layer":"WALLS"})
    # Draw room outlines/labels as a secondary reference layer.
    for room in data.get("rooms", []):
        poly = room.get("polygon_m")
        if poly and len(poly) >= 3:
            pts = [(float(p[0]),float(p[1])) for p in poly]
        else:
            x,y,w,h = room.get("x_m"),room.get("y_m"),room.get("width_m"),room.get("length_m")
            if None in (x,y,w,h) or float(w)<=0 or float(h)<=0:
                continue
            x,y,w,h = map(float,(x,y,w,h))
            pts = [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer":"ROOM_AREAS"})
        cx = sum(p[0] for p in pts)/len(pts)
        cy = sum(p[1] for p in pts)/len(pts)
        msp.add_text(str(room.get("name","Room")), dxfattribs={"layer":"ROOM_LABELS","height":0.22}).set_placement((cx,cy))
        if room.get("width_m") and room.get("length_m"):
            msp.add_text(f'{room["width_m"]} x {room["length_m"]} m', dxfattribs={"layer":"DIMENSIONS","height":0.13}).set_placement((cx,cy-0.25))
    # Mark openings on the CAD layer as simple symbols; the wall segments should be checked.
    for op in data.get("openings", []):
        try:
            wi = int(op.get("wall_index", -1))
            wall = walls[wi]
            if not valid_point_pair(wall):
                continue
            x1,y1,x2,y2 = [float(wall[k]) for k in ("x1","y1","x2","y2")]
            dx,dy = x2-x1,y2-y1
            L = math.hypot(dx,dy)
            if L <= 0: continue
            offset = float(op.get("offset_m") or 0)
            width = float(op.get("width_m") or 0.9)
            a,b = max(0,offset-width/2), min(L,offset+width/2)
            p1=(x1+dx*a/L,y1+dy*a/L); p2=(x1+dx*b/L,y1+dy*b/L)
            layer = "DOORS" if op.get("type") == "door" else "WINDOWS"
            msp.add_line(p1,p2,dxfattribs={"layer":layer})
        except (ValueError,TypeError,IndexError):
            continue
    doc.saveas(path)

def make_pdf(data, path):
    c = canvas.Canvas(path, pagesize=landscape(A4))
    width,height = landscape(A4)
    c.setFont("Helvetica-Bold",15)
    c.drawString(38,height-42,"BuildWise AI - Preliminary Plan Review")
    c.setFont("Helvetica",9)
    c.drawString(38,height-62,f'Project: {data.get("project_name","Untitled")} | Units: {data.get("units","m")}')
    y=height-95
    c.setFont("Helvetica-Bold",10)
    c.drawString(38,y,"Room")
    c.drawString(190,y,"X")
    c.drawString(250,y,"Y")
    c.drawString(310,y,"Width")
    c.drawString(385,y,"Length")
    c.drawString(470,y,"Confidence / source")
    y-=18
    c.setFont("Helvetica",9)
    for r in data.get("rooms",[]):
        vals=[str(r.get("name","")),str(r.get("x_m","?")),str(r.get("y_m","?")),str(r.get("width_m","?")),str(r.get("length_m","?")),str(r.get("confidence","?"))+" / "+str(r.get("dimension_source","?"))]
        for x,v in zip([38,190,250,310,385,470],vals): c.drawString(x,y,v[:34])
        y-=16
        if y<70: c.showPage(); y=height-55
    y-=10
    c.setFont("Helvetica-Bold",10); c.drawString(38,y,"Uncertainties / assumptions")
    y-=15
    c.setFont("Helvetica",8)
    for item in data.get("uncertain_dimensions",[])+data.get("assumptions",[]):
        c.drawString(45,y,("- "+str(item))[:150]); y-=12
        if y<45: c.showPage(); y=height-45
    c.save()

def generate_interior_image(sketch, data, style, brief):
    client = get_client()
    model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-lite-image")
    summary = json.dumps({
        "rooms": data.get("rooms", []),
        "layout_notes": data.get("layout_notes", []),
        "wall_height_m": data.get("wall_height_m", 3)
    }, ensure_ascii=False)
    prompt = f"""
Create a photorealistic interior design concept for the apartment in the attached floor-plan sketch.
Design style: {style}.
Client brief: {brief or "Create a cohesive, practical, attractive residential finish."}
Interpreted room/layout data: {summary}
Keep the room arrangement and circulation consistent with the sketch as much as possible.
Produce a polished architectural visualization, realistic materials, natural lighting, believable furniture scale.
This is a visual concept only, not a dimensionally accurate construction drawing. Do not add text, labels, watermarks or floor-plan annotations.
"""
    response = call_with_retry(lambda: client.models.generate_content(
        model=model,
        contents=[prompt, image_part(sketch)],
        config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
    ))
    for part in response.parts:
        if getattr(part, "inline_data", None):
            return part.as_image()
    raise RuntimeError(TXT["image_missing"])

def make_3d_html(data, wall_height, wall_color, floor_color, furniture_color):
    """Build a browser-based conceptual 3D viewer from extracted plan coordinates."""
    walls = data.get("walls", []) or derive_room_walls(data)
    clean_walls = []
    for wi, wall in enumerate(walls):
        if not valid_point_pair(wall):
            continue
        try:
            x1, y1, x2, y2 = [float(wall[k]) for k in ("x1", "y1", "x2", "y2")]
            thickness = float(wall.get("thickness_m") or 0.15)
            length = math.hypot(x2-x1, y2-y1)
            if length <= 0 or thickness <= 0:
                continue
            gaps = []
            for op in data.get("openings", []):
                if int(op.get("wall_index", -1)) == wi:
                    center = float(op.get("offset_m") or 0)
                    width = float(op.get("width_m") or 0.9)
                    lo, hi = max(0.0, center-width/2), min(length, center+width/2)
                    if hi > lo:
                        gaps.append((lo, hi))
            gaps.sort()
            spans, cursor = [], 0.0
            for lo, hi in gaps:
                if lo > cursor:
                    spans.append((cursor, lo))
                cursor = max(cursor, hi)
            if cursor < length:
                spans.append((cursor, length))
            for lo, hi in spans:
                ax, ay = x1+(x2-x1)*lo/length, y1+(y2-y1)*lo/length
                bx, by = x1+(x2-x1)*hi/length, y1+(y2-y1)*hi/length
                clean_walls.append({"x1":ax,"y1":ay,"x2":bx,"y2":by,"thickness":thickness})
        except (TypeError, ValueError):
            continue

    clean_rooms = []
    for room in data.get("rooms", []):
        try:
            poly = room.get("polygon_m")
            if poly and len(poly) >= 3:
                pts = [[float(pt[0]), float(pt[1])] for pt in poly]
            else:
                x, y = float(room["x_m"]), float(room["y_m"])
                w, h = float(room["width_m"]), float(room["length_m"])
                if w <= 0 or h <= 0:
                    continue
                pts = [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]
            clean_rooms.append({"name":str(room.get("name", "Room")),"points":pts})
        except (KeyError, TypeError, ValueError, IndexError):
            continue

    payload = json.dumps({"walls":clean_walls,"rooms":clean_rooms,"height":float(wall_height)}, ensure_ascii=False)
    # The payload is JSON generated from numeric coordinates and room names; escape script terminators.
    payload = payload.replace("</", "<\\/")
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:#f3f4f6;font-family:Arial,sans-serif}}
#view{{width:100%;height:100%;position:relative}}#hint{{position:absolute;left:12px;top:10px;background:#ffffffdd;padding:7px 10px;border-radius:8px;font-size:12px;color:#374151;z-index:2}}
</style></head><body><div id="view"><div id="hint">Drag: rotate · Scroll: zoom · Right-drag: pan</div></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<script>
const plan = {payload};
const wallColor = {json.dumps(wall_color)}, floorColor = {json.dumps(floor_color)}, furnitureColor = {json.dumps(furniture_color)};
const root=document.getElementById('view');
if (!window.THREE) {{ root.innerHTML='<p style="padding:20px">3D library could not load. Check your internet connection.</p>'; }} else {{
 const scene=new THREE.Scene(); scene.background=new THREE.Color(0xf3f4f6);
 const camera=new THREE.PerspectiveCamera(45,root.clientWidth/root.clientHeight,0.1,1000);
 camera.position.set(9,9,10);
 const renderer=new THREE.WebGLRenderer({{antialias:true}}); renderer.setPixelRatio(Math.min(window.devicePixelRatio,2)); renderer.setSize(root.clientWidth,root.clientHeight); renderer.shadowMap.enabled=true; root.appendChild(renderer.domElement);
 const controls=new THREE.OrbitControls(camera,renderer.domElement); controls.enableDamping=true; controls.target.set(2,0,2);
 scene.add(new THREE.HemisphereLight(0xffffff,0x9a9a9a,2.0));
 const sun=new THREE.DirectionalLight(0xffffff,1.3); sun.position.set(5,12,7); sun.castShadow=true; scene.add(sun);
 const floorMat=new THREE.MeshStandardMaterial({{color:floorColor,roughness:0.88}});
 const wallMat=new THREE.MeshStandardMaterial({{color:wallColor,roughness:0.85}});
 const furnitureMat=new THREE.MeshStandardMaterial({{color:furnitureColor,roughness:0.8}});
 const edgeMat=new THREE.LineBasicMaterial({{color:0x777777}});
 const floorGroup=new THREE.Group(); scene.add(floorGroup);
 for (const room of plan.rooms) {{
   const shape=new THREE.Shape(); room.points.forEach((p,i)=>{{const x=p[0], y=-p[1]; if(i===0)shape.moveTo(x,y);else shape.lineTo(x,y);}}); shape.closePath();
   const geom=new THREE.ShapeGeometry(shape); geom.rotateX(-Math.PI/2);
   const mesh=new THREE.Mesh(geom,floorMat); mesh.position.y=0.015; mesh.receiveShadow=true; floorGroup.add(mesh);
   const center=room.points.reduce((a,p)=>[a[0]+p[0]/room.points.length,a[1]+p[1]/room.points.length],[0,0]);
   const canvas=document.createElement('canvas'); canvas.width=512; canvas.height=128; const ctx=canvas.getContext('2d');
   ctx.fillStyle='#263238';ctx.font='bold 42px Arial';ctx.textAlign='center';ctx.fillText(room.name,256,78);
   const tex=new THREE.CanvasTexture(canvas); const label=new THREE.Sprite(new THREE.SpriteMaterial({{map:tex,transparent:true}}));
   label.position.set(center[0],0.08,center[1]); label.scale.set(2.2,0.55,1); scene.add(label);
 }}
 // Wall segments are rendered as solid masses. Openings detected by the model are left as gaps.
 for (const w of plan.walls) {{
   const dx=w.x2-w.x1,dz=w.y2-w.y1,len=Math.hypot(dx,dz); if(len<0.01)continue;
   const mesh=new THREE.Mesh(new THREE.BoxGeometry(len,plan.height,w.thickness),wallMat);
   mesh.position.set((w.x1+w.x2)/2,plan.height/2,(w.y1+w.y2)/2); mesh.rotation.y=-Math.atan2(dz,dx); mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh);
 }}
 // Simple illustrative furniture blocks, not measured furniture layouts.
 for (const room of plan.rooms) {{
   const xs=room.points.map(p=>p[0]), zs=room.points.map(p=>p[1]);
   const minX=Math.min(...xs),maxX=Math.max(...xs),minZ=Math.min(...zs),maxZ=Math.max(...zs);
   const w=maxX-minX,d=maxZ-minZ,cx=(minX+maxX)/2,cz=(minZ+maxZ)/2;
   const name=room.name.toLowerCase(); let dims=null;
   if(/bed|نوم/.test(name)) dims=[Math.min(1.8,w*0.55),0.38,Math.min(2.0,d*0.48)];
   else if(/living|reception|معيش|ريسبشن|صالون/.test(name)) dims=[Math.min(2.2,w*0.55),0.42,Math.min(0.9,d*0.28)];
   else if(/kitchen|مطبخ/.test(name)) dims=[Math.min(1.8,w*0.65),0.9,0.58];
   else if(/dining|سفرة/.test(name)) dims=[Math.min(1.4,w*0.45),0.75,Math.min(0.9,d*0.35)];
   if(dims && dims[0]>0.25 && dims[2]>0.25) {{const obj=new THREE.Mesh(new THREE.BoxGeometry(...dims),furnitureMat);obj.position.set(cx,dims[1]/2+0.03,cz);obj.castShadow=true;scene.add(obj);}}
 }}
 const grid=new THREE.GridHelper(30,30,0xb0b8c2,0xd7dce2);grid.position.y=-0.015;scene.add(grid);
 const all=plan.rooms.flatMap(r=>r.points); if(all.length){{const xs=all.map(p=>p[0]),zs=all.map(p=>p[1]);const cx=(Math.min(...xs)+Math.max(...xs))/2,cz=(Math.min(...zs)+Math.max(...zs))/2;controls.target.set(cx,0,cz);camera.position.set(cx+8,Math.max(7,plan.height*2),cz+8);}}
 function resize(){{const w=root.clientWidth,h=root.clientHeight;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);}}
 window.addEventListener('resize',resize); function animate(){{requestAnimationFrame(animate);controls.update();renderer.render(scene,camera);}} animate();
}}
</script></body></html>"""

# Upload / input
a,b = st.columns(2)
with a:
    sketch_file = st.file_uploader(TXT["sketch"], type=["png","jpg","jpeg"])
with b:
    dimensions_file = st.file_uploader(TXT["dimensions"], type=["png","jpg","jpeg"])
notes = st.text_area(TXT["notes"], placeholder=TXT["notes_hint"])
wall_height = st.number_input(TXT["wall_height"], min_value=2.2, max_value=6.0, value=3.0, step=0.1)

if st.button(TXT["analyze"], type="primary", disabled=sketch_file is None):
    try:
        with st.spinner(TXT["analyzing"]):
            result = analyze_sketch(sketch_file, dimensions_file, notes, wall_height)
        st.session_state["plan_data"] = result
        st.session_state["source_sketch"] = sketch_file.getvalue()
        st.success(TXT["result"])
    except Exception as exc:
        st.error(TXT["error"] + str(exc))

data = st.session_state.get("plan_data")
if data:
    st.subheader(TXT["result"])
    st.caption(TXT["review"])
    rooms = data.get("rooms", [])
    if rooms:
        st.markdown("#### " + TXT["rooms"])
        st.dataframe([{
            "Room": r.get("name"),
            "X (m)": r.get("x_m"),
            "Y (m)": r.get("y_m"),
            "Width (m)": r.get("width_m"),
            "Length (m)": r.get("length_m"),
            "Confidence": r.get("confidence"),
            "Source": r.get("dimension_source"),
        } for r in rooms], use_container_width=True)
    st.markdown("#### " + TXT["walls"])
    st.write(f'{len(data.get("walls", []))} wall segments | {len(data.get("openings", []))} openings')
    with st.expander("Layout notes / uncertainties / assumptions", expanded=True):
        st.write("**Layout:**", data.get("layout_notes", []))
        st.write("**Uncertain:**", data.get("uncertain_dimensions", []))
        st.write("**Assumptions:**", data.get("assumptions", []))
    with tempfile.TemporaryDirectory() as tmp:
        dxf_path = os.path.join(tmp, "buildwise_floor_plan.dxf")
        pdf_path = os.path.join(tmp, "buildwise_plan_review.pdf")
        make_dxf(data, dxf_path)
        make_pdf(data, pdf_path)
        c1,c2 = st.columns(2)
        with open(dxf_path,"rb") as f: c1.download_button(TXT["download_dxf"],f.read(),"buildwise_floor_plan.dxf","application/dxf")
        with open(pdf_path,"rb") as f: c2.download_button(TXT["download_pdf"],f.read(),"buildwise_plan_review.pdf","application/pdf")

    st.divider()
    st.subheader("3D Preview | المعاينة ثلاثية الأبعاد")
    st.caption("نموذج 3D مبدئي من الإحداثيات المستخرجة. يمكنك تدويره وتكبيره، لكنه ليس رندرًا واقعيًا ولا توزيع أثاث تنفيذيًا.")
    c1, c2, c3 = st.columns(3)
    with c1:
        wall_color = st.selectbox("Wall finish / لون الحوائط", ["#eee9df", "#ffffff", "#d8d0c4", "#b8b0a4", "#c9d3d8"], index=0)
    with c2:
        floor_color = st.selectbox("Floor finish / لون الأرضية", ["#b58b61", "#d8c6a5", "#8b8b86", "#eeeeea", "#5c5148"], index=0)
    with c3:
        furniture_color = st.selectbox("Furniture / لون الأثاث", ["#8b6548", "#b7a18a", "#555b60", "#d0c6b8"], index=0)
    viewer_html = make_3d_html(data, wall_height, wall_color, floor_color, furniture_color)
    components.html(viewer_html, height=620, scrolling=False)

    st.divider()
    st.subheader(TXT["render"])
    st.caption("توليد صورة واقعية بالذكاء الاصطناعي خدمة منفصلة وقد تحتاج إلى تفعيل الفوترة أو توفر حصة مدفوعة. المعاينة ثلاثية الأبعاد أعلاه لا تحتاج إلى استدعاء Image API.")
    enable_ai_image = st.checkbox("Enable optional AI photorealistic image (may incur API charges)", value=False)
    styles = ["Modern", "Minimalist", "Classic", "Luxury", "Scandinavian", "Industrial", "Contemporary"]
    style = st.selectbox(TXT["style"], styles)
    brief = st.text_area(TXT["design_notes"], placeholder=TXT["design_hint"])
    if enable_ai_image and st.button(TXT["generate"], type="primary"):
        try:
            with st.spinner(TXT["generating"]):
                img = generate_interior_image(Image.open(io.BytesIO(st.session_state["source_sketch"])), data, style, brief)
            out = io.BytesIO()
            img.save(out, format="PNG")
            st.session_state["rendered_image"] = out.getvalue()
        except Exception as exc:
            st.error(TXT["error"] + str(exc))
    elif not enable_ai_image:
        st.info("AI image generation is off. Use the interactive 3D preview above without image-generation quota.")
    if st.session_state.get("rendered_image"):
        st.image(st.session_state["rendered_image"], caption=TXT["render"], use_container_width=True)
        st.download_button(TXT["save_image"], st.session_state["rendered_image"], "buildwise_interior_concept.png", "image/png")
