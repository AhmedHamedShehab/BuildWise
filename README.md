# BuildWise AI MVP

BuildWise is a preliminary construction-design assistant. This version adds:
- Sketch and dimension-image input.
- Gemini vision interpretation into structured room, wall, and opening geometry.
- DXF export with wall thickness, room outlines, labels, and detected opening gaps.
- PDF review schedule.
- Interactive browser-based 3D preview generated from extracted room and wall coordinates (no image-generation API call).
- Adjustable wall, floor, and furniture colors in the 3D preview.
- Optional photorealistic AI image generation, disabled by default; this may require separate paid quota/billing.

## Important limitations
This is an early prototype. AI interpretation of hand-drawn plans can be wrong, especially scale, wall alignment, door/window positions, and room adjacency. The DXF is a draft for review, not a construction-ready architectural or structural drawing. A qualified engineer must verify all geometry, dimensions, structural walls, and building services before use. The generated interior image is a visual concept and is not guaranteed to match exact dimensions or the final CAD geometry.

The 3D preview is a conceptual geometry viewer. Furniture blocks are illustrative placeholders, and detected openings are represented as gaps only where the model returns valid wall references. It is not a photorealistic render. The app does not yet include editable wall/door handles, multi-floor coordination, structural design, BIM, bill of quantities, or reliable local cost estimation.

## Setup (Windows PowerShell)

1. Extract the ZIP.
2. Open PowerShell in the `BuildWise_AI_MVP` folder.
3. Create and activate a virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run this once in the same window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

4. Install packages:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

5. Create `.env` from the template:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set your key:

```env
GEMINI_API_KEY=your_actual_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_IMAGE_MODEL=gemini-3.1-flash-lite-image
```

Do not share `.env` or commit it to GitHub. Keep the key private.

6. Run:

```powershell
python -m streamlit run app.py
```

## Usage
1. Upload a clear top-down sketch. Add a separate dimension image if available.
2. Include notes about units, entrance location, and any dimensions that are known.
3. Analyze the sketch and inspect the extracted rooms, walls, openings, and uncertainties.
4. Download the DXF and open it in AutoCAD for review.
5. Inspect the interactive 3D preview; rotate with drag, zoom with the mouse wheel, and pan with right-drag. Change wall/floor/furniture colors.
6. If your Google AI Studio project has image-generation quota or billing enabled, optionally enable AI photorealistic image generation. It is off by default.

## API models
- Vision / geometry extraction: `gemini-3.5-flash-lite`
- Image generation (optional): `gemini-3.1-flash-lite-image` (availability and quota are separate; zero quota cannot be fixed by retrying).
- The 3D preview uses Three.js in the browser and does not call an image-generation API.

Model availability, quota, and pricing depend on the Google AI Studio project and account. Image generation may not be included in the same free quota as text/vision requests.

## Language
The UI supports Arabic and English.



## Screenshots

### Main Interface
![Main Interface](BA881_V6npRIgcMWoagxzgtOHCQMdCQ1_DomrLxFNdYJfdEDboNYKWvfHVdcOLnEHsfrf9rMRR3wy-ZU4MuGZtW2MxAE-eytgzKzU__JZPVSeYEIcAYU9IIVaFB752M4K9cDLgcfqH54PtW3NsBoRIIRFvYcrektp93RB3kePXZuKgKxo4xQKjJFF1qYXBzM.jpg)

### CAD Generation
![CAD Generation](screenshots/oHxzVIfrc8O9EYL4VbKFat3fKN3p_cZOeR4ESBe37OIJa6rqZIv1eoPCfR1pdGLFjLyacB0LivI4DHC7VO1sEX2FFC5Ikm00d_3MZoSqV1JGWM7UUAIV0058g1-95G5sSNFq6qz3tsveGGUUQMa9d6rxeBfNpOR99BhuKnU8Kcg.jpg)

### 3D Visualization
![3D Visualization](screenshots/66fT-kieHYXcRl4otEwK8WnIaas1WmOo3yT-dp0tpaiJJVBRL_j8wHWiHoe4fiIwKsLhlwJNlR8uboDlMhI2zjlYVt0TjyYcAdmlc6ZUk0oHQNN0HWTxBeP8-Tcn7DNpKTcAp-ejBTa7Es2bV7VtuCa6YVWgNTQYzhyK3cmy46I.jpg)

### Interior Design
![Interior Design](screenshots/xua1lsbm8HU_3jiA-_I69PUTRMWqBEJZGB1l98xxx48AsECBuEobeyV7uG9l-rC9rGD01DGX7i0fx5DfXiLNx2Jjry-ZahnshZ9SsHiT0n5Gu0RS7Lai_OIixGSWdmVmooPMBL0OjStlaOuJNzKtnTeHWdKBj5BNDkDiTZwOjxMX8o1xoGHtftCKBEA-BC9I.jpg)

## Demo
[Watch BuildWise Demo](https://www.tiktok.com/@_ahmedshehabb/video/7716498935765896469?is_from_webapp=1&sender_device=pc)
