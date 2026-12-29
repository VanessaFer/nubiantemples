"""Mappa dei templi nubiani: pop-up "notte sul Nilo" (oro e turchese) e marker coordinati."""
import base64
import io
import json
import math
import re
from html import escape

import folium
from branca.element import MacroElement, Template
import pandas as pd
import streamlit as st
from folium import plugins
from folium.plugins import MarkerCluster
from PIL import Image, ImageOps

from config import IMAGES_DIR
from db import load_table
from style import GOLD, SAND, TURQUOISE

# Chiave CARTO opzionale: va messa in .streamlit/secrets.toml (non nel codice!)
try:
    CARTO_KEY = st.secrets.get("CARTO_KEY", "")
except Exception:
    CARTO_KEY = ""

APP_URL = "https://nubiantemplesproject.streamlit.app/"
GAUTHIER_URL = "https://www.archive.org/details/letempledekalabc01gaut"
TERRACOTTA = "#b5563c"
PERIODS = {"New Kingdom": GOLD, "Ptolemaic Kingdom": TURQUOISE, "Roman Period": TERRACOTTA}

# Foto: (oggi, prima). Per gli altri templi basta aggiungere in assets/images/temples
# un file <nome-del-tempio>.jpg e, se c'è, <nome-del-tempio>_before.jpg
PHOTOS = {
    "Temple of Kalabsha": ("Kalabsha.jpg", "Kalabsha_water.jpg"),
    "Great Temple of Abu Simbel": ("abu_simbel.jpg", None),
}

# Una riga di storia per tempio. Dove manca, il testo è ricavato dai dati della tabella.
STORIES = {
    "Temple of Kalabsha": "Saved from the water: dismantled into about 13,000 blocks and rebuilt near the "
                          "Aswan High Dam, with the support of West Germany.",
    "Great Temple of Abu Simbel": "Cut into blocks in the 1960s and rebuilt about 65 m higher and 200 m further "
                                  "inland: too close to the original site to tell apart on the map.",
    "Small Temple of Abu Simbel": "Cut into blocks in the 1960s and rebuilt about 65 m higher and 200 m further "
                                  "inland: too close to the original site to tell apart on the map.",
    "Temple of Amada": "The front hall was taken apart and the rest was moved in one piece on rails, "
                       "about 2.5 km away and some 65 m higher. The original position on the map is estimated.",
    "Temple of Gerf Hussein": "Built for Ramesses II by Setau, Viceroy of Kush. The free-standing parts were moved "
                              "to New Kalabsha; most of the rock-cut temple now lies under water.",
    "Temple of Debod": "Donated by Egypt to Spain, it now stands in Madrid.",
    "Temple of Dendur": "Donated by Egypt to the United States, it is now in New York.",
    "Temple of Taffeh": "Donated by Egypt to the Netherlands, it is now in Leiden.",
    "Temple of Ellesyia": "Donated by Egypt to Italy, it is now in the Museo Egizio in Turin.",
}

# Correzioni mostrate solo nei pop-up (i dati nel database restano invariati)
LABELS = {"Merur": "Merur (Mandulis)"}
DEITIES = {
    "Temple of Gerf Hussein": [
        ("Ptah", "https://en.wikipedia.org/wiki/Ptah"),
        ("Ptah-Tatenen", "https://en.wikipedia.org/wiki/Tatenen"),
        ("Hathor", "https://en.wikipedia.org/wiki/Hathor"),
        ("Ramesses II", "https://en.wikipedia.org/wiki/Ramesses_II"),
    ],
}
KINGS = {
    "Temple of Gerf Hussein": [("Ramesses II", "https://en.wikipedia.org/wiki/Ramesses_II")],
}

# Siti originari stimati, usati solo sulla mappa al posto di quelli nel database.
# Amada: circa 2,5 km dalla posizione attuale, verso ovest perché lì c'è il lago Nasser (direzione stimata)
ORIGINAL_SITES = {"Temple of Amada": (22.73115, 32.23826)}

# Fonti mostrate in fondo alla scheda. Per aggiungerne: "Nome del tempio": [("Titolo", "link"), ...]
# (il nome deve essere identico a quello nel database; per un libro senza link scrivere None)
_UNESCO = ("UNESCO, chronology of the Nubian campaign", "https://whc.unesco.org/document/6878")
SOURCES = {
    "Great Temple of Abu Simbel": [_UNESCO],
    "Small Temple of Abu Simbel": [_UNESCO],
    "Temple of Amada": [("Egyptian Ministry of Tourism and Antiquities, Amada Temple",
                         "https://egymonuments.gov.eg/en/monuments/amada-temple")],
    "Temple of Gerf Hussein": [
        ("Wikipedia, Temple of Gerf Hussein", "https://en.wikipedia.org/wiki/Temple_of_Gerf_Hussein"),
        ("M. Ullmann, Tradition and innovation at Gerf Hussein (2017)",
         "https://archiv.ub.uni-heidelberg.de/propylaeumdok/6233/1/Ullmann_TraditionAndInnovation_2017.pdf"),
    ],
}

# Crediti delle foto, mostrati sotto l'immagine: "Nome del tempio": "Photo: autore, anno, archivio"
CREDITS = {}

POPUP_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@600&family=Inter:wght@400;600&display=swap');
.leaflet-container .leaflet-popup-content-wrapper {{ background:#0e1117; border:1px solid {GOLD}; border-radius:18px;
  padding:0; overflow:hidden; box-shadow:0 14px 34px rgba(10,10,10,.35); }}
.leaflet-popup-content {{ margin:0 !important; width:320px !important; }}
.leaflet-container .leaflet-popup-tip {{ background:#0e1117; border:1px solid {GOLD}; }}
.leaflet-container a.leaflet-popup-close-button {{ z-index:5; top:8px; left:8px; right:auto; width:26px; height:26px;
  line-height:26px; border-radius:50%; background:#0e1117; color:{SAND} !important; }}
.nt-pop {{ font-family:Inter,Segoe UI,sans-serif; color:#f3ead0; max-height:560px; overflow-y:auto; }}
.nt-media {{ position:relative; height:140px; background:linear-gradient(135deg,#2a2415,#12343a);
  display:flex; align-items:center; justify-content:center; font-size:54px; color:{GOLD}; }}
.nt-media.nt-small {{ height:74px; font-size:34px; }}
.nt-media img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }}
.nt-pop input {{ position:absolute; opacity:0; pointer-events:none; }}
.nt-switch {{ position:absolute; top:8px; right:8px; display:flex; background:#0e1117; border-radius:99px; padding:3px; }}
.nt-switch label {{ margin:0; padding:5px 13px; border-radius:99px; font-size:12px; font-weight:600;
  color:{SAND}; cursor:pointer; }}
.nt-before {{ display:none; }}
.nt-r-before:checked ~ .nt-media .nt-before {{ display:block; }}
.nt-r-today:checked ~ .nt-media .nt-lbl-today,
.nt-r-before:checked ~ .nt-media .nt-lbl-before {{ background:{GOLD}; color:#1c1406; }}
.nt-r-today:focus-visible ~ .nt-media .nt-lbl-today,
.nt-r-before:focus-visible ~ .nt-media .nt-lbl-before {{ outline:2px solid {TURQUOISE}; }}
.nt-body {{ padding:12px 18px 14px; }}
.nt-cols {{ display:flex; gap:14px; }}
.nt-pop h4 {{ font-family:Cinzel,Georgia,serif; font-size:21px; line-height:1.25; color:{SAND}; margin:0 0 4px; }}
.nt-sub {{ color:#8fd7d7; font-size:12px; }}
.nt-route {{ display:flex; gap:10px; align-items:center; margin:9px 0; font-size:13px; font-weight:600; }}
.nt-route small, .nt-label {{ display:block; font-size:10px; font-weight:400; color:#bdb6a2;
  text-transform:uppercase; letter-spacing:.08em; }}
.nt-route b {{ color:{TURQUOISE}; font-size:18px; }}
.nt-pop p {{ margin:0 0 9px !important; font-size:12.5px; line-height:1.45; }}
.nt-stats {{ display:flex; border-top:1px solid #343024; border-bottom:1px solid #343024;
  padding:7px 0; margin-bottom:9px; text-align:center; }}
.nt-stats div {{ flex:1; font-size:10px; color:#bdb6a2; }}
.nt-stats span {{ display:block; font-family:Cinzel,Georgia,serif; font-size:17px; color:#e0b452; }}
.nt-chips {{ display:flex; flex-wrap:wrap; gap:6px; margin:4px 0 10px; }}
.leaflet-container .nt-chips a {{ border:1px solid {GOLD}; border-radius:99px; padding:3px 10px;
  color:{SAND}; font-size:12px; text-decoration:none; }}
.leaflet-container .nt-chips span {{ border:1px solid #555; border-radius:99px; padding:3px 10px; font-size:12px; }}
.nt-actions {{ display:flex; gap:8px; }}
.leaflet-container .nt-actions a {{ text-align:center; border-radius:10px; padding:9px 14px; font-weight:600;
  font-size:13px; text-decoration:none; }}
.leaflet-container .nt-actions a.nt-main {{ flex:1; background:{TURQUOISE}; color:#041416; }}
.leaflet-container .nt-actions a.nt-alt {{ border:1px solid {GOLD}; color:{SAND}; }}
.nt-pin {{ width:30px; height:30px; border-radius:50%; box-sizing:border-box; border:2px solid #0e1117;
  box-shadow:0 0 0 2px #fff, 0 3px 8px rgba(0,0,0,.35); color:#0e1117; font-size:19px; line-height:25px;
  text-align:center; }}
.nt-cluster {{ width:42px; height:42px; border-radius:50%; box-sizing:border-box; background:#0e1117;
  border:3px solid {GOLD}; color:{SAND}; font:600 15px/36px Inter,sans-serif; text-align:center;
  box-shadow:0 3px 10px rgba(0,0,0,.3); }}
.nt-panel {{ position:absolute; z-index:1100; top:10px; left:10px; width:320px; max-height:calc(100% - 20px);
  display:none; flex-direction:column; background:#0e1117; border:1px solid {GOLD}; border-radius:18px;
  overflow:hidden; box-shadow:0 14px 34px rgba(10,10,10,.35); cursor:auto; text-align:left; }}
.nt-panel .nt-pop {{ max-height:none; min-height:0; }}
.nt-close {{ position:absolute; z-index:5; top:8px; left:8px; width:30px; height:30px; border-radius:50%;
  border:0; background:#0e1117; color:{SAND}; font-size:20px; line-height:30px; padding:0; cursor:pointer; }}
.nt-pin.nt-now {{ background:#0e1117; color:#fff; }}
.nt-km {{ position:absolute; transform:translate(-50%,-160%); white-space:nowrap; background:#fff; color:#0e1117;
  border:1.5px solid #0e1117; border-radius:99px; padding:3px 10px; font:600 12px Inter,sans-serif; }}
@media (max-width:640px) {{ .nt-panel {{ top:auto; bottom:8px; left:8px; right:8px; width:auto; max-height:58%; }} }}
.nt-all {{ display:block; border-bottom:1px solid #ddd; margin-bottom:4px; padding-bottom:4px; font-weight:600; }}
.nt-credit {{ padding:4px 18px 0; font-size:10px; color:#bdb6a2; text-align:right; }}
.nt-sources {{ margin-top:12px; font-size:11px; color:#bdb6a2; }}
.nt-sources summary {{ cursor:pointer; text-transform:uppercase; letter-spacing:.08em; }}
.nt-sources ul {{ margin:6px 0 0; padding-left:16px; }}
.leaflet-container .nt-sources a {{ color:#8fd7d7; }}
</style>
"""

CLUSTER_JS = """
function (cluster) {
    return L.divIcon({html: '<div class="nt-cluster">' + cluster.getChildCount() + '</div>',
                      className: '', iconSize: [42, 42]});
}
"""


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@st.cache_data(show_spinner=False)
def _data_uri(filename):
    """Foto ridimensionata e incorporata nel pop-up (None se il file non c'è)."""
    if not filename:
        return None
    path = IMAGES_DIR / "temples" / filename
    if not path.exists():
        return None
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=78)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _values(row, prefix, n):
    """Coppie (nome, link) non vuote, es. divinita1..4 o faraone1..7."""
    out = []
    for i in range(1, n + 1):
        name, link = row.get(f"{prefix}{i}"), row.get(f"link_{prefix}{i}")
        if pd.notna(name) and str(name).strip():
            out.append((str(name), str(link) if pd.notna(link) else None))
    return out


def _chips(items):
    return "".join(
        f'<a href="{escape(link)}" target="_blank" rel="noopener">{escape(name)}</a>' if link
        else f"<span>{escape(name)}</span>"
        for name, link in items
    )


def _distance_km(row):
    """Distanza in linea d'aria tra sito originario e sito attuale."""
    lat1, lon1, lat2, lon2 = map(math.radians, (
        row["latitudine_antica"], row["longitudine_antica"],
        row["latitudine_odierna"], row["longitudine_odierna"]))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def _scene_count():
    """Numero di scene di Kalabsha nel database (None se non disponibile)."""
    try:
        df = load_table("v_scene_overview")
        return int(df["codice_scena"].nunique()) or None
    except Exception:
        return None


def _app_url():
    """Indirizzo dell'app in uso: quello locale durante le prove, altrimenti quello online."""
    url = str(getattr(st.context, "url", "") or "")
    if url.startswith(("http://localhost", "http://127.0.0.1")):
        return url.split("?")[0].rstrip("/") + "/"
    return APP_URL


def _popup_html(i, row, scenes):
    name = str(row["nome"])
    estimated = name in ORIGINAL_SITES
    deities = DEITIES.get(name) or [(LABELS.get(n, n), link) for n, link in _values(row, "divinita", 4)]
    kings = KINGS.get(name) or _values(row, "faraone", 7)
    kalabsha = name == "Temple of Kalabsha"

    today, before = PHOTOS.get(name, (f"{_slug(name)}.jpg", f"{_slug(name)}_before.jpg"))
    today, before = _data_uri(today), _data_uri(before)

    switch, inner = "", "&#9765;"
    if today:
        inner = f'<img src="{today}" alt="{escape(name)} today">'
    if today and before:
        inner += (f'<img class="nt-before" src="{before}" alt="{escape(name)} before the move">'
                  f'<div class="nt-switch"><label class="nt-lbl-before" for="b{i}">Before</label>'
                  f'<label class="nt-lbl-today" for="t{i}">Today</label></div>')
        switch = (f'<input class="nt-r-before" type="radio" name="v{i}" id="b{i}" aria-label="Before">'
                  f'<input class="nt-r-today" type="radio" name="v{i}" id="t{i}" aria-label="Today" checked>')
    media_class = "nt-media" if today else "nt-media nt-small"

    distance = _distance_km(row)
    moved = f"{distance:,.0f} km" if distance >= 1 else None
    if estimated:
        moved = f"~{distance:.1f} km"
    story = STORIES.get(name) or (
        f"Moved from {row['localita_antica']} to {row['localita_odierna']} to save it from the water.")

    stats = []
    if kalabsha:
        stats = [("13,000", "blocks"), ("1962–63", "relocation")]
        if scenes:
            stats.append((f"{scenes:,}", "scenes in the database"))
    else:
        if moved:
            stats.append((moved, "as the crow flies"))
        stats.append((len(kings), "king" if len(kings) == 1 else "kings"))
        stats.append((len(deities), "deity" if len(deities) == 1 else "deities"))
    stats_html = "".join(f"<div><span>{v}</span>{label}</div>" for v, label in stats)

    period = str(row["epoca"])
    dynasty = str(row["dinastia"]) if pd.notna(row["dinastia"]) else ""
    subtitle = period if dynasty in ("", period) else f"{period} · {dynasty}"

    actions = ""
    if kalabsha:
        actions = (f'<div class="nt-actions"><a class="nt-main" href="{_app_url()}?page=Database" target="_blank" '
                   f'rel="noopener">Explore the scenes</a><a class="nt-alt" href="{GAUTHIER_URL}" '
                   f'target="_blank" rel="noopener">Gauthier</a></div>')

    credit = f'<div class="nt-credit">{escape(CREDITS[name])}</div>' if today and name in CREDITS else ""
    sources = "".join(
        f'<li><a href="{escape(link)}" target="_blank" rel="noopener">{escape(title)}</a></li>' if link
        else f"<li>{escape(title)}</li>"
        for title, link in SOURCES.get(name, []))
    if sources:
        sources = f'<details class="nt-sources"><summary>Sources</summary><ul>{sources}</ul></details>'

    return f"""
<div class="nt-pop">
  {switch}
  <div class="{media_class}">{inner}</div>
  {credit}
  <div class="nt-body">
    <h4>{escape(name)}</h4>
    <div class="nt-sub">{escape(subtitle)}</div>
    <div class="nt-route">
      <div><small>Original site</small>{escape(str(row['localita_antica']))}</div>
      <b>&rarr;</b>
      <div><small>Today</small>{escape(str(row['localita_odierna']))}</div>
    </div>
    <p>{escape(story)}</p>
    <div class="nt-stats">{stats_html}</div>
    <div class="{'nt-cols' if len(kings) + len(deities) <= 2 else ''}">
      <div><span class="nt-label">Dedicated to</span><div class="nt-chips">{_chips(deities)}</div></div>
      <div><span class="nt-label">{"King" if len(kings) == 1 else "Kings"}</span><div class="nt-chips">{_chips(kings)}</div></div>
    </div>
    {actions}
    {sources}
  </div>
</div>
"""


# Clic su un tempio: scheda a lato, percorso tratteggiato fino al sito attuale e zoom su entrambi
ROUTE_JS = """
{% macro script(this, kwargs) %}
(function () {
  var map = {{ this._parent.get_name() }};
  var temples = [{% for t in this.temples %}[{{ t[0] }}, {{ t[1] }}],{% endfor %}];
  var layer = L.layerGroup().addTo(map);
  var panel = L.DomUtil.create('div', 'nt-panel', map.getContainer());
  var previousView = null;
  L.DomEvent.disableClickPropagation(panel);
  L.DomEvent.disableScrollPropagation(panel);

  function pin(html, latlng, title) {
    return L.marker(latlng, {zIndexOffset: 1000, title: title,
      icon: L.divIcon({html: html, className: '', iconSize: [30, 30], iconAnchor: [15, 15]})});
  }
  function close() {
    layer.clearLayers();
    panel.style.display = 'none';
    if (previousView) { map.setView(previousView.center, previousView.zoom); previousView = null; }
  }
  function select(marker, data) {
    if (!previousView) { previousView = {center: map.getCenter(), zoom: map.getZoom()}; }
    layer.clearLayers();
    panel.innerHTML = '<button class="nt-close" type="button" aria-label="Close">&times;</button>' + data.card;
    panel.style.display = 'flex';
    panel.querySelector('.nt-close').onclick = close;

    var from = marker.getLatLng(), to = L.latLng(data.today);
    pin(marker.options.icon.options.html, from, data.name).addTo(layer);
    if (data.distance) {
      L.polyline([from, to], {color: '#0e1117', weight: 2.5, dashArray: '7 7'}).addTo(layer);
      pin('<div class="nt-pin nt-now">&#9765;</div>', to, data.todayName)
        .bindTooltip('Today: ' + data.todayName).addTo(layer);
      var middle = map.unproject(map.project(from, 10).add(map.project(to, 10)).divideBy(2), 10);
      L.marker(middle, {interactive: false, zIndexOffset: 1100,
        icon: L.divIcon({html: '<div class="nt-km">' + data.distance + '</div>',
                         className: '', iconSize: [0, 0]})}).addTo(layer);
    }
    // lascia libero lo spazio occupato dalla scheda (a sinistra, o in basso sul telefono)
    var narrow = window.matchMedia('(max-width:640px)').matches;
    var size = map.getSize();
    map.fitBounds(L.latLngBounds([from, data.distance ? to : from]), {
      paddingTopLeft: narrow ? [40, 40] : [390, 70],
      paddingBottomRight: narrow ? [40, size.y * 0.6] : [90, 70],
      maxZoom: data.distance ? 15 : 9
    });
  }
  temples.forEach(function (t) { t[0].on('click', function () { select(t[0], t[1]); }); });
  map.on('click', close);

  // casella "Select all" in cima alla legenda: seleziona o deseleziona tutti i periodi
  var list = map.getContainer().querySelector('.leaflet-control-layers-list');
  if (list) {
    var row = L.DomUtil.create('label', 'nt-all');
    row.innerHTML = '<span><input type="checkbox" class="leaflet-control-layers-selector" checked>' +
                    '<span> Select all</span></span>';
    list.insertBefore(row, list.firstChild);
    var all = row.querySelector('input');
    var boxes = function () {
      return Array.prototype.slice.call(list.querySelectorAll('.leaflet-control-layers-overlays input'));
    };
    var refresh = function () {
      var on = boxes().filter(function (b) { return b.checked; }).length;
      all.checked = on === boxes().length;
      all.indeterminate = on > 0 && on < boxes().length;
    };
    all.addEventListener('click', function () {
      var target = all.checked;
      boxes().forEach(function (b) { if (b.checked !== target) { b.click(); } });
      refresh();
    });
    list.addEventListener('change', function () { setTimeout(refresh, 0); });
    list.addEventListener('click', function () { setTimeout(refresh, 0); });
    map.on('overlayremove', close);
  }
})();
{% endmacro %}
"""


def _distance_label(km):
    """Testo sulla linea: metri sotto il chilometro, altrimenti km. Vuoto se i due punti coincidono."""
    if km < 0.05:
        return ""
    return f"{km * 1000:,.0f} m" if km < 1 else f"{km:,.0f} km"


def _pin(period):
    """Marker tondo col colore del periodo (metà e metà per i templi a cavallo di due periodi)."""
    colors = [c for p, c in PERIODS.items() if p in period] or [GOLD]
    bg = colors[0] if len(colors) == 1 else f"linear-gradient(90deg,{colors[0]} 50%,{colors[1]} 50%)"
    return folium.DivIcon(html=f'<div class="nt-pin" style="background:{bg}">&#9765;</div>',
                          icon_size=(30, 30), icon_anchor=(15, 15), popup_anchor=(0, -16), class_name="")


def _legend(period):
    return f'<span style="color:{PERIODS[period]};font-size:16px">&#9679;</span> {period}'


def app():

    df = load_table("mappa_templi")

    m = folium.Map(location=[22.809872815747962, 32.562480661588175], 
                   zoom_start=7, 
                   tiles=None)
    # lo stile viaggia insieme alla mappa, nell'intestazione della pagina che la contiene
    css = MacroElement()
    css._template = Template("{% macro header(this, kwargs) %}" + POPUP_CSS + "{% endmacro %}")
    m.add_child(css)

    folium.TileLayer(
        tiles='https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png' + (f'?key={CARTO_KEY}' if CARTO_KEY else ''),
        attr='© OpenStreetMap contributors © CARTO',
        name='CARTO Voyager',
        control=False
    ).add_to(m)

    mcg = MarkerCluster(control=False, icon_create_function=CLUSTER_JS)
    m.add_child(mcg)

    groups = {}
    for period in PERIODS:
        groups[period] = plugins.FeatureGroupSubGroup(mcg, _legend(period))
        m.add_child(groups[period])

    scenes = _scene_count()
    temples = []
    for i, (_, row) in enumerate(df.iterrows()):
        original = ORIGINAL_SITES.get(str(row["nome"]))
        if original:
            row = row.copy()
            row["latitudine_antica"], row["longitudine_antica"] = original
        period = str(row["epoca"])
        group = next((g for p, g in groups.items() if period.startswith(p)), mcg)
        marker = folium.Marker(
            [row["latitudine_antica"], row["longitudine_antica"]],
            tooltip=str(row["nome"]),
            icon=_pin(period),
        ).add_to(group)
        data = {
            "name": str(row["nome"]),
            "card": _popup_html(i, row, scenes),
            "today": [float(row["latitudine_odierna"]), float(row["longitudine_odierna"])],
            "todayName": str(row["localita_odierna"]),
            "distance": "about 2.5 km" if original else _distance_label(_distance_km(row)),
        }
        temples.append((marker.get_name(), json.dumps(data).replace("</", "<\\/")))

    plugins.Fullscreen(
        position="topright",
        title="Expand",
        title_cancel="Exit",
        force_separate_button=True,
    ).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    # va aggiunto per ultimo, quando i marker esistono già
    route = MacroElement()
    route._template = Template(ROUTE_JS)
    route.temples = temples
    m.add_child(route)

    st.header("Map of the submerged Nubian temples")
    st.divider()

    st.write("""
The map displays the **original location** of the Nubian temples that were relocated after the
construction of the Aswan High Dam.

Click on the icon of the temple you would like to explore: a second, black and white icon will appear
on the map, showing **where the temple stands today**, together with the distance between the original
site and the present one.
The temples of Abu Simbel were moved so little that the two places would overlap: they were rebuilt about 65 m
higher and 200 m inland, so no second icon appears and the details are in its card. The original
position of Amada, now under Lake Nasser, is an estimate.

See below the map for a few notes.
""")

    st.iframe(m.get_root().render(), width="stretch", height=660)

    st.subheader("Full screen and Legend")
    st.write("""
On the top right of the map, you can find an icon that allows you to see the map in full screen.
Beneath it, there is a legend that shows you the period of construction of the temples.
If you would like to see the temples of a specific period, you can uncheck the boxes next to 
the name of the period you are interested in.
The **Select all** box ticks or unticks every period at once: untick it, then tick only the period you want.
""")

    st.subheader("Clusters and Pop-ups")
    st.write("""
The dark circles with a gold border are clusters: the number inside tells you how many temples
they group. Zoom in (or click a cluster) until you can see the single markers. Their colours show the period:
- Gold = New Kingdom
- Turquoise = Ptolemaic Kingdom
- Terracotta = Roman Period
- Half turquoise, half terracotta = Ptolemaic Kingdom - Roman Period (listed under Ptolemaic in the legend)

If you hover your mouse over a marker, a tooltip will show you the name of the temple.

Clicking a marker zooms the map to show the original site and, with a black marker, where the temple
stands today; the dashed line between them shows the distance as the crow flies.

A card opens at the side, with the original and the present location of the temple,
the deities it was dedicated to and the kings who worked on it. Where an old photograph is available,
you can switch between **Before** and **Today**.
             
:blue-background[The pop-ups will be enriched with more content!]
""")
