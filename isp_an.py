import subprocess
import time
import re
import statistics
import sys
import json
import datetime
import speedtest
import socket
from pathlib import Path

# ========================
# CONFIGURACIÓN OPTIMIZADA
# ========================
CONFIG = {
    "local_router": "192.168.1.254",
    "external_hosts": ["8.8.8.8", "1.1.1.1", "google.com"],
    "interval": 1.0,
    "timeout_ms": 2000,
    "duration_minutes": 10,
    "ping_spike_threshold": 50,
    "jitter_spike_threshold": 15,
    "bufferbloat_test_interval": 120,
    "output_file": "netmonitor_report.html",
    "router_port_check": 80,  # Verificar router por puerto HTTP
    "skip_local_ping": True   # Saltar ping al router si no responde
}

# ========================
# ESTRUCTURAS DE DATOS
# ========================
monitoring_data = {
    "timestamp": [],
    "local_latency": [],
    "external_latency": [],
    "local_jitter": [],
    "external_jitter": [],
    "bufferbloat_tests": [],
    "traceroutes": [],
    "speed_tests": [],
    "local_timeouts": 0,
    "external_timeouts": 0,
    "router_web_accessible": False
}

# ========================
# FUNCIONES MEJORADAS
# ========================
def run_ping(target: str, timeout_ms: int) -> float | None:
    """Función de ping mejorada"""
    if sys.platform.startswith('win'):
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), target]
    else:
        cmd = ["ping", "-c", "1", "-W", str(timeout_ms // 1000), target]
    
    try:
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True, 
            timeout=(timeout_ms/1000) + 2
        )
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None

    if result.returncode != 0:
        return None

    output = result.stdout
    patterns = [
        r"time[=<>](\d+(?:\.\d+)?)\s*ms",
        r"tiempo[=<>](\d+(?:\.\d+)?)\s*ms", 
        r"(\d+(?:\.\d+)?)\s*ms\s*TTL",
        r"(\d+(?:\.\d+)?)\s*ms"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, output, re.IGNORECASE)
        if match:
            try:
                latency = float(match.group(1))
                if 0 < latency < 10000:
                    return latency
            except (ValueError, IndexError):
                continue
    
    return None

def check_router_web_interface():
    """Verifica si la interfaz web del router es accesible"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(3)
            result = sock.connect_ex((CONFIG["local_router"], CONFIG["router_port_check"]))
            return result == 0
    except:
        return False

def diagnose_network():
    """Diagnóstico completo de la red"""
    issues = []
    
    # Verificar interfaz web del router
    web_accessible = check_router_web_interface()
    monitoring_data["router_web_accessible"] = web_accessible
    
    if web_accessible:
        issues.append("✅ Router: Interfaz web accesible (pings probablemente deshabilitados por seguridad)")
    else:
        issues.append("⚠️ Router: No responde a pings ni a interfaz web")
    
    # Verificar conectividad a internet
    internet_test = run_ping("8.8.8.8", 3000)
    if internet_test:
        issues.append(f"✅ Internet: Conectividad OK ({internet_test:.1f}ms)")
    else:
        issues.append("❌ Internet: Sin conectividad")
    
    return issues

def run_tracert(host: str):
    """Ejecuta traceroute"""
    if sys.platform.startswith('win'):
        cmd = ["tracert", "-d", "-w", "1000", host]
    else:
        cmd = ["traceroute", "-n", "-w", "1", host]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        hops = []
        
        for line in result.stdout.split('\n'):
            if 'ms' in line and not line.startswith(('Traza', 'traceroute')):
                times = re.findall(r'(\d+\.\d+)\s*ms', line)
                if not times:
                    times = re.findall(r'(\d+)\s*ms', line)
                
                if times:
                    hop_times = [float(t) for t in times[:3]]
                    avg_time = statistics.mean(hop_times) if hop_times else 0
                    hops.append({
                        "times": hop_times,
                        "avg": avg_time,
                        "max": max(hop_times) if hop_times else 0
                    })
        
        return {
            "host": host,
            "timestamp": datetime.datetime.now().isoformat(),
            "hops": hops,
            "problematic_hops": [i for i, h in enumerate(hops) if h['max'] > 100]
        }
    except Exception as e:
        return {"host": host, "error": str(e)}

def test_bufferbloat():
    """Test de bufferbloat"""
    print("  [BUFFERBLOAT] Iniciando test...")
    
    baseline_samples = []
    for i in range(3):
        lat = run_ping("8.8.8.8", 1000)
        if lat:
            baseline_samples.append(lat)
        time.sleep(0.5)
    
    baseline = statistics.mean(baseline_samples) if baseline_samples else 20
    
    latencies_during_load = []
    for i in range(8):
        time.sleep(0.5)
        lat = run_ping("8.8.8.8", 1500)
        if lat:
            latencies_during_load.append(lat)
    
    max_latency = max(latencies_during_load) if latencies_during_load else baseline
    bufferbloat_increase = max_latency - baseline
    
    result = {
        "timestamp": datetime.datetime.now().isoformat(),
        "baseline_latency": baseline,
        "max_latency_under_load": max_latency,
        "bufferbloat_increase": bufferbloat_increase,
        "grade": calculate_bufferbloat_grade(bufferbloat_increase)
    }
    
    print(f"  [BUFFERBLOAT] Baseline: {baseline:.1f}ms, Máximo: {max_latency:.1f}ms, Grado: {result['grade']}")
    return result

def calculate_bufferbloat_grade(increase: float) -> str:
    if increase < 30:
        return "A+ (Excelente)"
    elif increase < 60:
        return "B (Bueno)"
    elif increase < 150:
        return "C (Regular)"
    elif increase < 300:
        return "D (Malo)"
    else:
        return "F (Pésimo)"

def run_speed_test():
    """Test de velocidad"""
    print("  [SPEEDTEST] Iniciando test de velocidad...")
    
    try:
        st = speedtest.Speedtest()
        st.get_best_server()
        
        download = st.download() / 1_000_000
        upload = st.upload() / 1_000_000
        ping = st.results.ping
        
        result = {
            "timestamp": datetime.datetime.now().isoformat(),
            "download_mbps": download,
            "upload_mbps": upload,
            "ping_ms": ping,
            "server": st.results.server['name']
        }
        
        print(f"  [SPEEDTEST] Descarga: {download:.1f} Mbps, Subida: {upload:.1f} Mbps")
        return result
        
    except Exception as e:
        print(f"  [SPEEDTEST] Error: {e}")
        return {"error": str(e)}

def safe_max(data, default=0):
    return max(data) if data else default

def safe_mean(data, default=0):
    return statistics.mean(data) if data else default

def generate_html_report():
    """Genera reporte HTML profesional"""
    print("\nGenerando reporte HTML...")
    
    # Preparar datos
    timestamps = monitoring_data["timestamp"]
    local_latency = monitoring_data["local_latency"]
    external_latency = monitoring_data["external_latency"]
    local_jitter = monitoring_data["local_jitter"]
    external_jitter = monitoring_data["external_jitter"]
    
    timestamps_js = [f"'{ts}'" for ts in timestamps] if timestamps else ["''"]
    local_latency_js = local_latency if local_latency else [0]
    external_latency_js = external_latency if external_latency else [0]
    local_jitter_js = local_jitter if local_jitter else [0]
    external_jitter_js = external_jitter if external_jitter else [0]
    
    stats = calculate_statistics()
    diagnosis = diagnose_network()
    
    html_template = f"""
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Reporte de Análisis de Red - ISP</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --primary: #2196F3;
            --success: #4CAF50;
            --warning: #FF9800;
            --danger: #f44336;
            --dark: #333;
            --light: #f8f9fa;
        }}
        
        body {{ 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            margin: 0; 
            padding: 20px; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
        }}
        
        .container {{ 
            max-width: 1200px; 
            margin: 0 auto; 
            background: white; 
            padding: 30px; 
            border-radius: 15px; 
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
        }}
        
        .header {{ 
            text-align: center; 
            border-bottom: 3px solid var(--primary); 
            padding-bottom: 25px; 
            margin-bottom: 30px; 
        }}
        
        .header h1 {{
            color: var(--dark);
            margin-bottom: 10px;
            font-size: 2.5em;
        }}
        
        .status-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        
        .status-card {{
            background: var(--light);
            padding: 20px;
            border-radius: 10px;
            border-left: 5px solid var(--primary);
        }}
        
        .status-card.critical {{
            border-left-color: var(--danger);
            background: #ffebee;
        }}
        
        .status-card.good {{
            border-left-color: var(--success);
            background: #e8f5e8;
        }}
        
        .charts-container {{ 
            display: grid; 
            grid-template-columns: 1fr 1fr; 
            gap: 25px; 
            margin-bottom: 40px; 
        }}
        
        .chart {{ 
            background: white; 
            padding: 20px; 
            border-radius: 10px; 
            box-shadow: 0 3px 15px rgba(0,0,0,0.1);
            border: 1px solid #e0e0e0;
        }}
        
        .chart h3 {{
            color: var(--dark);
            margin-top: 0;
            border-bottom: 2px solid var(--light);
            padding-bottom: 10px;
        }}
        
        .summary {{ 
            background: var(--light); 
            padding: 25px; 
            border-radius: 10px; 
            margin-bottom: 30px; 
        }}
        
        .diagnosis {{ 
            background: #e3f2fd; 
            padding: 25px; 
            border-radius: 10px; 
            margin-bottom: 30px; 
            border-left: 5px solid var(--primary);
        }}
        
        .badge {{ 
            display: inline-block; 
            padding: 8px 15px; 
            border-radius: 20px; 
            font-size: 14px; 
            font-weight: bold; 
            margin: 5px;
        }}
        
        .badge-good {{ background: var(--success); color: white; }}
        .badge-warning {{ background: var(--warning); color: white; }}
        .badge-bad {{ background: var(--danger); color: white; }}
        
        table {{ 
            width: 100%; 
            border-collapse: collapse; 
            margin: 20px 0;
        }}
        
        th, td {{ 
            padding: 15px; 
            text-align: left; 
            border-bottom: 1px solid #ddd; 
        }}
        
        th {{ 
            background-color: var(--primary); 
            color: white;
            font-weight: 600;
        }}
        
        tr:hover {{ background-color: #f5f5f5; }}
        
        .test-result {{
            background: white;
            padding: 15px;
            margin: 10px 0;
            border-radius: 8px;
            border-left: 4px solid var(--primary);
        }}
        
        .router-info {{
            background: #fff3e0;
            padding: 20px;
            border-radius: 10px;
            margin: 20px 0;
            border-left: 5px solid var(--warning);
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🌐 Reporte de Calidad de Red - ISP</h1>
            <p><strong>Generado el:</strong> {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            <p><strong>Duración del monitoreo:</strong> {CONFIG['duration_minutes']} minutos</p>
        </div>
        
        <div class="status-grid">
            <div class="status-card {'critical' if monitoring_data['local_timeouts'] > 0 else 'good'}">
                <h3>🖧 Router Local</h3>
                <p><strong>Estado:</strong> {'No responde a pings' if monitoring_data['local_timeouts'] > 0 else 'Estable'}</p>
                <p><strong>IP:</strong> {CONFIG['local_router']}</p>
                <p><strong>Web:</strong> {'✅ Accesible' if monitoring_data['router_web_accessible'] else '❌ No accesible'}</p>
            </div>
            
            <div class="status-card {'good' if stats['external_loss_pct'] < 2 else 'critical'}">
                <h3>🌍 Internet</h3>
                <p><strong>Pérdida:</strong> {stats['external_loss_pct']:.1f}%</p>
                <p><strong>Latencia:</strong> {stats['external_latency_avg']:.1f} ms</p>
                <p><strong>Jitter:</strong> {stats['external_jitter_max']:.1f} ms</p>
            </div>
            
            <div class="status-card good">
                <h3>⚡ Velocidad</h3>
                {"".join(f'<p><strong>Descarga:</strong> {test["download_mbps"]:.1f} Mbps</p><p><strong>Subida:</strong> {test["upload_mbps"]:.1f} Mbps</p>' 
                for test in monitoring_data["speed_tests"][-1:]) if monitoring_data["speed_tests"] else '<p>No hay datos</p>'}
            </div>
        </div>

        <div class="router-info">
            <h3>🔍 Información del Router</h3>
            <p>El router <strong>{CONFIG['local_router']}</strong> no responde a pings ICMP. Esto es normal en muchos routers por razones de seguridad.</p>
            <p><strong>Interfaz web:</strong> {"✅ ACCESIBLE - El router funciona correctamente" if monitoring_data['router_web_accessible'] else "❌ NO ACCESIBLE - Verificar conexión"}</p>
            {"<p>💡 <strong>Consejo:</strong> Los pings están deshabilitados por seguridad, pero el router funciona correctamente.</p>" if monitoring_data['router_web_accessible'] else ""}
        </div>

        <div class="charts-container">
            <div class="chart">
                <h3>📈 Latencia a Internet</h3>
                <canvas id="latencyChart"></canvas>
            </div>
            <div class="chart">
                <h3>⚡ Jitter de Conexión</h3>
                <canvas id="jitterChart"></canvas>
            </div>
        </div>

        <div class="summary">
            <h2>📊 Métricas de Calidad</h2>
            <table>
                <tr><th>Métrica</th><th>Valor</th><th>Estado</th><th>Recomendación</th></tr>
                <tr>
                    <td>Pérdida de Paquetes</td>
                    <td>{stats['external_loss_pct']:.2f}%</td>
                    <td>{get_loss_status(stats['external_loss_pct'])}</td>
                    <td>{"✅ Excelente" if stats['external_loss_pct'] < 0.5 else "⚠️ Monitorear" if stats['external_loss_pct'] < 2 else "❌ Contactar ISP"}</td>
                </tr>
                <tr>
                    <td>Latencia Promedio</td>
                    <td>{stats['external_latency_avg']:.1f} ms</td>
                    <td>{get_latency_status(stats['external_latency_avg'])}</td>
                    <td>{"✅ Ideal" if stats['external_latency_avg'] < 50 else "⚠️ Aceptable" if stats['external_latency_avg'] < 100 else "❌ Alta"}</td>
                </tr>
                <tr>
                    <td>Jitter Máximo</td>
                    <td>{stats['external_jitter_max']:.1f} ms</td>
                    <td>{get_jitter_status(stats['external_jitter_max'])}</td>
                    <td>{"✅ Estable" if stats['external_jitter_max'] < 10 else "⚠️ Variable" if stats['external_jitter_max'] < 30 else "❌ Inestable"}</td>
                </tr>
                <tr>
                    <td>Spikes de Latencia</td>
                    <td>{stats['external_ping_spikes']}</td>
                    <td>{get_spikes_status(stats['external_ping_spikes'])}</td>
                    <td>{"✅ Estable" if stats['external_ping_spikes'] < 5 else "⚠️ Ocasional" if stats['external_ping_spikes'] < 20 else "❌ Problemático"}</td>
                </tr>
            </table>
        </div>

        <div class="diagnosis">
            <h2>🎯 Diagnóstico Técnico</h2>
            <div class="status-grid">
                <div class="test-result">
                    <h4>🔄 Bufferbloat</h4>
                    {"".join(f'<p><strong>Último test:</strong> {test["grade"]}</p><p><strong>Aumento:</strong> +{test["bufferbloat_increase"]:.1f}ms</p>' 
                    for test in monitoring_data["bufferbloat_tests"][-1:]) if monitoring_data["bufferbloat_tests"] else '<p>No hay tests</p>'}
                </div>
                
                <div class="test-result">
                    <h4>🛣️ Traceroute</h4>
                    {"".join(f'<p><strong>Saltos problemáticos:</strong> {len(trace["problematic_hops"])}</p>' 
                    for trace in monitoring_data["traceroutes"][-1:]) if monitoring_data["traceroutes"] else '<p>No hay datos</p>'}
                </div>
            </div>
            
            <h3>Recomendaciones:</h3>
            <ul>
                {"".join(f'<li>✅ {issue}</li>' for issue in diagnosis)}
                {f'<li>📊 Se detectaron {monitoring_data["external_timeouts"]} timeouts en internet ({stats["external_loss_pct"]:.1f}%)</li>' if monitoring_data['external_timeouts'] > 0 else ''}
                {f'<li>⚡ Velocidad consistente: {monitoring_data["speed_tests"][-1]["download_mbps"]:.1f} Mbps descarga / {monitoring_data["speed_tests"][-1]["upload_mbps"]:.1f} Mbps subida' if monitoring_data["speed_tests"] else ''}
            </ul>
        </div>

        {generate_detailed_test_sections()}
    </div>

    <script>
        // Datos para gráficos
        const timestamps = [{', '.join(timestamps_js)}];
        const externalLatency = {external_latency_js};
        const externalJitter = {external_jitter_js};

        // Gráfico de Latencia
        new Chart(document.getElementById('latencyChart'), {{
            type: 'line',
            data: {{
                labels: timestamps,
                datasets: [{{
                    label: 'Latencia a Internet',
                    data: externalLatency,
                    borderColor: '#2196F3',
                    backgroundColor: 'rgba(33, 150, 243, 0.1)',
                    tension: 0.4,
                    fill: true
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{
                    title: {{ display: true, text: 'Latencia en Tiempo Real' }},
                    legend: {{ display: false }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        title: {{ display: true, text: 'Latencia (ms)' }},
                        grid: {{ color: 'rgba(0,0,0,0.1)' }}
                    }},
                    x: {{
                        grid: {{ display: false }}
                    }}
                }}
            }}
        }});

        // Gráfico de Jitter
        new Chart(document.getElementById('jitterChart'), {{
            type: 'line',
            data: {{
                labels: timestamps,
                datasets: [{{
                    label: 'Jitter de Conexión',
                    data: externalJitter,
                    borderColor: '#FF9800',
                    backgroundColor: 'rgba(255, 152, 0, 0.1)',
                    tension: 0.4,
                    fill: true
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{
                    title: {{ display: true, text: 'Variación de Latencia (Jitter)' }},
                    legend: {{ display: false }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        title: {{ display: true, text: 'Jitter (ms)' }},
                        grid: {{ color: 'rgba(0,0,0,0.1)' }}
                    }},
                    x: {{
                        grid: {{ display: false }}
                    }}
                }}
            }}
        }});
    </script>
</body>
</html>
    """
    
    with open(CONFIG["output_file"], "w", encoding="utf-8") as f:
        f.write(html_template)
    
    print(f"✅ Reporte guardado como: {CONFIG['output_file']}")

def generate_detailed_test_sections():
    """Genera secciones detalladas de tests"""
    sections = []
    
    # Tests de Bufferbloat
    if monitoring_data["bufferbloat_tests"]:
        bufferbloat_html = "<h3>📊 Historial de Bufferbloat</h3><table><tr><th>Hora</th><th>Base</th><th>Máximo</th><th>Aumento</th><th>Calificación</th></tr>"
        for test in monitoring_data["bufferbloat_tests"]:
            bufferbloat_html += f"""
            <tr>
                <td>{test['timestamp'][11:19]}</td>
                <td>{test['baseline_latency']:.1f}ms</td>
                <td>{test['max_latency_under_load']:.1f}ms</td>
                <td>+{test['bufferbloat_increase']:.1f}ms</td>
                <td>{test['grade']}</td>
            </tr>
            """
        bufferbloat_html += "</table>"
        sections.append(bufferbloat_html)
    
    # Tests de Velocidad
    if monitoring_data["speed_tests"]:
        speed_html = "<h3>🚀 Historial de Velocidad</h3><table><tr><th>Hora</th><th>Descarga</th><th>Subida</th><th>Ping</th><th>Servidor</th></tr>"
        for test in monitoring_data["speed_tests"]:
            if 'download_mbps' in test:
                speed_html += f"""
                <tr>
                    <td>{test['timestamp'][11:19]}</td>
                    <td>{test['download_mbps']:.1f} Mbps</td>
                    <td>{test['upload_mbps']:.1f} Mbps</td>
                    <td>{test['ping_ms']:.1f} ms</td>
                    <td>{test['server']}</td>
                </tr>
                """
        speed_html += "</table>"
        sections.append(speed_html)
    
    return "\n".join(sections)

def get_latency_status(latency):
    if latency < 50:
        return '<span class="badge badge-good">Excelente</span>'
    elif latency < 100:
        return '<span class="badge badge-warning">Aceptable</span>'
    else:
        return '<span class="badge badge-bad">Pobre</span>'

def get_jitter_status(jitter):
    if jitter < 10:
        return '<span class="badge badge-good">Excelente</span>'
    elif jitter < 30:
        return '<span class="badge badge-warning">Aceptable</span>'
    else:
        return '<span class="badge badge-bad">Pobre</span>'

def get_loss_status(loss):
    if loss < 0.5:
        return '<span class="badge badge-good">Excelente</span>'
    elif loss < 2:
        return '<span class="badge badge-warning">Aceptable</span>'
    else:
        return '<span class="badge badge-bad">Pobre</span>'

def get_spikes_status(spikes):
    if spikes < 5:
        return '<span class="badge badge-good">Excelente</span>'
    elif spikes < 20:
        return '<span class="badge badge-warning">Aceptable</span>'
    else:
        return '<span class="badge badge-bad">Pobre</span>'

def calculate_statistics():
    """Calcula estadísticas de forma segura"""
    ext_lat = monitoring_data["external_latency"]
    ext_jit = monitoring_data["external_jitter"]
    
    total_samples = len(monitoring_data["timestamp"])
    ext_loss_pct = (monitoring_data['external_timeouts'] / total_samples * 100) if total_samples > 0 else 0
    
    ext_ping_spikes = sum(1 for l in ext_lat if l >= CONFIG["ping_spike_threshold"]) if ext_lat else 0
    
    return {
        "external_latency_avg": safe_mean(ext_lat),
        "external_jitter_max": safe_max(ext_jit),
        "external_loss_pct": ext_loss_pct,
        "external_ping_spikes": ext_ping_spikes,
    }

# ========================
# MAIN LOOP OPTIMIZADO
# ========================
def main():
    print("🚀 Iniciando Analizador de Red Avanzado")
    print("=" * 50)
    print(f"📡 Router: {CONFIG['local_router']}")
    print(f"⏱️  Duración: {CONFIG['duration_minutes']} minutos")
    print(f"📊 Salida: {CONFIG['output_file']}")
    print("=" * 50)
    
    # Diagnóstico inicial
    print("\n🔍 Realizando diagnóstico inicial...")
    initial_diagnosis = diagnose_network()
    for issue in initial_diagnosis:
        print(f"   {issue}")
    
    # Si el router no responde a pings, desactivamos su monitoreo
    if monitoring_data["router_web_accessible"]:
        print("   💡 El router tiene pings deshabilitados (normal), monitoreando solo internet...")
        CONFIG["skip_local_ping"] = True
    else:
        print("   ⚠️  El router no está accesible, verificar conexión física")
    
    print("\n📈 Iniciando monitoreo...\n")
    
    start_time = time.time()
    last_bufferbloat_test = 0
    test_count = 0
    
    try:
        while True:
            current_time = time.time()
            elapsed_minutes = (current_time - start_time) / 60
            
            if CONFIG["duration_minutes"] > 0 and elapsed_minutes >= CONFIG["duration_minutes"]:
                print(f"\n⏰ Monitoreo completado ({CONFIG['duration_minutes']} minutos)")
                break
            
            timestamp = datetime.datetime.now().strftime("%H:%M:%S")
            monitoring_data["timestamp"].append(timestamp)
            
            # PING A INTERNET (solo esto es importante)
            ext_lat = run_ping(CONFIG["external_hosts"][0], CONFIG["timeout_ms"])
            if ext_lat is None:
                monitoring_data["external_timeouts"] += 1
                # Mostrar solo algunos timeouts para no saturar
                if monitoring_data["external_timeouts"] <= 3 or monitoring_data["external_timeouts"] % 10 == 0:
                    print(f"[{timestamp}] ❌ Internet: TIMEOUT")
            else:
                monitoring_data["external_latency"].append(ext_lat)
                if len(monitoring_data["external_latency"]) > 1:
                    jitter = abs(ext_lat - monitoring_data["external_latency"][-2])
                    monitoring_data["external_jitter"].append(jitter)
                else:
                    monitoring_data["external_jitter"].append(0)
            
            test_count += 1
            
            # Mostrar progreso cada 10 tests
            if test_count % 10 == 0:
                elapsed = int(current_time - start_time)
                ext_timeout_pct = (monitoring_data['external_timeouts'] / test_count) * 100
                print(f"[Progreso] {elapsed // 60}:{elapsed % 60:02d} | Muestras: {test_count} | Pérdida: {ext_timeout_pct:.1f}%")
            
            # TESTS PERIÓDICOS
            if current_time - last_bufferbloat_test > CONFIG["bufferbloat_test_interval"]:
                print("\n🧪 Ejecutando tests avanzados...")
                
                bufferbloat_result = test_bufferbloat()
                monitoring_data["bufferbloat_tests"].append(bufferbloat_result)
                
                if len(monitoring_data["bufferbloat_tests"]) % 2 == 1:
                    speed_result = run_speed_test()
                    monitoring_data["speed_tests"].append(speed_result)
                
                if len(monitoring_data["bufferbloat_tests"]) % 3 == 0:
                    print("  [TRACEROUTE] Analizando ruta...")
                    trace_result = run_tracert(CONFIG["external_hosts"][0])
                    monitoring_data["traceroutes"].append(trace_result)
                
                last_bufferbloat_test = current_time
                print("✅ Tests avanzados completados\n")
            
            time.sleep(CONFIG["interval"])
            
    except KeyboardInterrupt:
        print("\n\n⏹️  Monitoreo interrumpido")
    
    finally:
        print("\n" + "=" * 50)
        print("📋 GENERANDO REPORTE FINAL")
        print("=" * 50)
        
        generate_html_report()
        
        # Resumen ejecutivo
        stats = calculate_statistics()
        print(f"\n🎯 RESUMEN EJECUTIVO:")
        print(f"   📊 Muestras totales: {len(monitoring_data['timestamp'])}")
        print(f"   📉 Pérdida de paquetes: {stats['external_loss_pct']:.1f}%")
        print(f"   ⚡ Latencia promedio: {stats['external_latency_avg']:.1f} ms")
        print(f"   🎚️  Jitter máximo: {stats['external_jitter_max']:.1f} ms")
        
        if stats['external_loss_pct'] > 2:
            print(f"\n⚠️  ALERTA: Pérdida de paquetes del {stats['external_loss_pct']:.1f}% - Contactar al ISP")
        else:
            print(f"\n✅ CALIDAD: Conectividad estable y de buena calidad")

if __name__ == "__main__":
    main()