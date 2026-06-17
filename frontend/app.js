/* ============================================================
   SYS23-61 PWA - JavaScript Logic
   Florin - Diplomarbeit HFSH 2026
   ============================================================ */

// ============================================================
// KONFIGURATION
// ============================================================

const API_BASE = '';  // Same origin (FastAPI auf gleichem Host:Port)
const UPDATE_INTERVAL_MS = 5000;

// Hardware-Definitionen (gleich wie HMI)
const SHUTTERS = [
  { label: "Wohnzimmer",      key: "wz",     real: true,  group: false },
  { label: "Terrasse Klein",  key: "ter_kl", real: true,  group: false },
  { label: "Terrasse Gross",  key: "ter_gr", real: false, group: false },
  { label: "Alle",            key: "alle",   real: false, group: true  },
];

const LIGHTS_1 = [
  { label: "Gang",      key: "gang",      big: true  },
  { label: "Küche",     key: "kueche",    big: true  },
  { label: "Herd",      key: "herd",      big: false },
  { label: "Stehlampe", key: "stehlampe", big: false },
  { label: "Esstisch",  key: "esstisch",  big: false },
  { label: "Sofa",      key: "sofa",      big: false },
];

const LIGHTS_2 = [
  { label: "Schlafzimmer", key: "schlafzimmer", big: true  },
  { label: "Büro",         key: "buero",        big: true  },
  { label: "Badezimmer",   key: "badezimmer",   big: false },
  { label: "Reduit",       key: "reduit",       big: false },
  { label: "Terrasse",     key: "terrasse",     big: false },
];

// ============================================================
// STATE
// ============================================================

const state = {
  shutters:    {},   // key -> { direction: "stop"|"up"|"down", position: 0-100 }
  lights:      {},   // key -> bool (an/aus)
  sensorStatus: { "sensor-01": "unknown", "sensor-02": "unknown" },
  currentView: "overview",
};

// Initial: Storen auf 50% / Stop, Lichter aus
SHUTTERS.forEach(s => state.shutters[s.key] = { direction: "stop", position: 50 });
LIGHTS_1.forEach(l => state.lights[l.key] = false);
LIGHTS_2.forEach(l => state.lights[l.key] = false);


// ============================================================
// NAVIGATION
// ============================================================

function showView(viewKey) {
  state.currentView = viewKey;
  
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-' + viewKey).classList.add('active');
  
  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.view === viewKey);
  });
}

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => showView(btn.dataset.view));
});


// ============================================================
// CLOCK
// ============================================================

function updateClock() {
  const now = new Date();
  const t = now.toLocaleTimeString('de-CH', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  document.getElementById('clock').textContent = t;
}
setInterval(updateClock, 1000);
updateClock();


// ============================================================
// SENSOR-DATEN HOLEN
// ============================================================

async function fetchSensorData() {
  try {
    const response = await fetch(API_BASE + '/api/sensors/readings/latest?limit=10');
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const readings = await response.json();
    
    // Letzte Werte pro Sensor-Typ
    const latest = { scd30: null, bh1750: null };
    for (const r of readings) {
      if (latest[r.sensor_type] === null) {
        latest[r.sensor_type] = r;
      }
      if (latest.scd30 && latest.bh1750) break;
    }
    
    // Sensor-Status (Alter)
    const now = new Date();
    for (const r of Object.values(latest)) {
      if (r) {
        const ts = new Date(r.timestamp + 'Z');  // UTC
        const ageS = (now - ts) / 1000;
        let status;
        if (ageS < 60)       status = "online";
        else if (ageS < 300) status = "warning";
        else                 status = "offline";
        state.sensorStatus[r.node_id] = status;
      }
    }
    
    return latest;
  } catch (e) {
    console.error('Fetch error:', e);
    state.sensorStatus["sensor-01"] = "offline";
    state.sensorStatus["sensor-02"] = "offline";
    return null;
  }
}

function applySensorData(data) {
  // Sensor-Status-Punkte
  for (const [key, status] of Object.entries(state.sensorStatus)) {
    const el = document.getElementById(key === "sensor-01" ? "s1-status" : "s2-status");
    el.classList.remove("online", "warning", "offline");
    el.classList.add(status);
  }
  
  if (!data) return;
  
  // SCD30: CO2, Temp, Hum
  if (data.scd30) {
    const scd = data.scd30;
    
    const co2El = document.getElementById('val-co2');
    if (scd.co2 != null) {
      co2El.textContent = Math.round(scd.co2);
      co2El.classList.remove('ok', 'warn', 'err');
      if (scd.co2 > 1200)      co2El.classList.add('err');
      else if (scd.co2 > 800)  co2El.classList.add('warn');
      else                     co2El.classList.add('ok');
    }
    
    if (scd.temperature != null) {
      document.getElementById('val-temp').textContent = scd.temperature.toFixed(1);
    }
    if (scd.humidity != null) {
      document.getElementById('val-hum').textContent = Math.round(scd.humidity);
    }
  }
  
  // BH1750: Lux
  if (data.bh1750 && data.bh1750.lux != null) {
    document.getElementById('val-lux').textContent = Math.round(data.bh1750.lux);
  }
}

async function updateLoop() {
  const data = await fetchSensorData();
  applySensorData(data);
}

setInterval(updateLoop, UPDATE_INTERVAL_MS);
updateLoop();


// ============================================================
// STOREN-VIEW AUFBAUEN
// ============================================================

function renderShutters() {
  const container = document.getElementById('view-shutter');
  container.innerHTML = '';
  
  SHUTTERS.forEach(s => {
    const card = document.createElement('div');
    card.className = 'shutter-card';
    card.dataset.key = s.key;
    
    const realClass = s.real ? 'real' : '';
    
    card.innerHTML = `
      <div class="shutter-header">
        <span class="shutter-label">${s.label}</span>
        ${!s.real ? '<span class="demo-badge">DEMO</span>' : ''}
      </div>
      <div class="shutter-buttons">
        <button class="shutter-btn ${realClass} up"   data-action="up"  >
          <span class="btn-icon">▲</span><span>HOCH</span>
        </button>
        <button class="shutter-btn ${realClass} stop" data-action="stop">
          <span class="btn-icon">■</span><span>STOP</span>
        </button>
        <button class="shutter-btn ${realClass} down" data-action="down">
          <span class="btn-icon">▼</span><span>RUNTER</span>
        </button>
      </div>
      <div class="shutter-status" id="shutter-status-${s.key}">
        Position: 50% | Stop
      </div>
    `;
    
    container.appendChild(card);
    
    // Event-Listener für Buttons
    card.querySelectorAll('.shutter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        shutterAction(s.key, btn.dataset.action);
      });
    });
  });
}

function shutterAction(key, action) {
  const shutter = SHUTTERS.find(s => s.key === key);
  
  state.shutters[key].direction = action;
  
  if (shutter.group) {
    // Gruppen-Aktion: alle realen Storen mitnehmen
    SHUTTERS.forEach(s => {
      if (s.real && !s.group) {
        state.shutters[s.key].direction = action;
        updateShutterStatus(s.key);
      }
    });
    updateShutterStatus(key);
    console.log(`[GRUPPE] Alle Storen: ${action}`);
  } else {
    updateShutterStatus(key);
    const prefix = shutter.real ? '[REAL]' : '[DEMO]';
    console.log(`${prefix} ${shutter.label}: ${action}`);
    // TODO: spaeter echte Shelly-API ansprechen
  }
}

function updateShutterStatus(key) {
  const s = state.shutters[key];
  const el = document.getElementById('shutter-status-' + key);
  if (!el) return;
  
  const txt = { up: "Fährt hoch", down: "Fährt runter", stop: "Stop" }[s.direction];
  const color = { up: "var(--ok)", down: "var(--err)", stop: "var(--label)" }[s.direction];
  
  el.textContent = `Position: ${s.position}% | ${txt}`;
  el.style.color = color;
}


// ============================================================
// LICHT-VIEWS AUFBAUEN
// ============================================================

function renderLights(viewId, lights) {
  const container = document.getElementById(viewId);
  container.innerHTML = '';
  
  const bigLights = lights.filter(l => l.big);
  const smallLights = lights.filter(l => !l.big);
  
  // Grosse Lichter
  if (bigLights.length) {
    const bigSection = document.createElement('div');
    bigSection.className = 'light-section big';
    bigLights.forEach(l => bigSection.appendChild(createLightButton(l)));
    container.appendChild(bigSection);
  }
  
  // Kleine Lichter
  if (smallLights.length) {
    const smallSection = document.createElement('div');
    smallSection.className = 'light-section small';
    smallLights.forEach(l => smallSection.appendChild(createLightButton(l)));
    container.appendChild(smallSection);
  }
}

function createLightButton(l) {
  const btn = document.createElement('button');
  btn.className = 'light-btn' + (l.big ? ' big' : '');
  btn.dataset.key = l.key;
  btn.innerHTML = `
    <span class="light-icon">💡</span>
    <span class="light-label">${l.label}</span>
    <span class="light-state">AUS</span>
  `;
  
  btn.addEventListener('click', () => toggleLight(l.key, btn));
  return btn;
}

function toggleLight(key, btn) {
  state.lights[key] = !state.lights[key];
  const isOn = state.lights[key];
  
  btn.classList.toggle('on', isOn);
  btn.querySelector('.light-state').textContent = isOn ? 'AN' : 'AUS';
  
  // Label finden
  const all = [...LIGHTS_1, ...LIGHTS_2];
  const light = all.find(l => l.key === key);
  console.log(`[LICHT] ${light.label}: ${isOn ? 'AN' : 'AUS'}`);
  // TODO: spaeter echte Shelly-API ansprechen
}


// ============================================================
// INIT
// ============================================================

renderShutters();
renderLights('view-light1', LIGHTS_1);
renderLights('view-light2', LIGHTS_2);

console.log('SYS23-61 PWA bereit. API-Base:', API_BASE || 'same-origin');
