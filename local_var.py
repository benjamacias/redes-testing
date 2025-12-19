import subprocess
import time
import re
import statistics
import sys

# ========================
# CONFIGURACIÓN
# ========================
LOCAL_ROUTER = "192.168.1.254" 
EXTERNAL_HOST = "8.8.8.8"
INTERVAL = 0.3
TIMEOUT_MS = 800

PING_SPIKE_THRESHOLD = 80
JITTER_SPIKE_THRESHOLD = 20


# ========================
# FUNCIONES
# ========================
def run_ping(target: str, timeout_ms: int) -> float | None:
    cmd = ["ping", target, "-n", "1", "-w", str(timeout_ms)]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
    except Exception:
        return None

    if result.returncode != 0:
        return None

    output = result.stdout
    match = re.search(r"(tiempo|time)[=<]\s*(\d+)\s*ms", output, re.IGNORECASE)
    if not match:
        return None

    try:
        return float(match.group(2))
    except:
        return None


def percentile(data, p):
    if not data:
        return 0
    d = sorted(data)
    k = (len(d) - 1) * p / 100
    f = int(k)
    c = f + 1
    if c >= len(d):
        return d[-1]
    return d[f] * (c - k) + d[c] * (k - f)


def print_block(title, data):
    if not data:
        print(f"{title}: Sin datos.")
        return
    print(f"{title}:")
    print(f"  Min: {min(data):.2f} ms")
    print(f"  Max: {max(data):.2f} ms")
    print(f"  Promedio: {statistics.mean(data):.2f} ms")
    print(f"  p95: {percentile(data, 95):.2f} ms")
    print()


def summary(local_lat, ext_lat, local_jit, ext_jit, local_loss, ext_loss):
    total_local = len(local_lat) + local_loss
    total_ext = len(ext_lat) + ext_loss

    print("\n========== RESUMEN NETMONITOR DUAL ==========\n")

    print(f"Router local: {LOCAL_ROUTER}")
    print(f"Host externo: {EXTERNAL_HOST}")
    print()

    # PACKET LOSS
    local_loss_pct = (local_loss / max(1, total_local)) * 100
    ext_loss_pct = (ext_loss / max(1, total_ext)) * 100

    print("---- PACKET LOSS ----")
    print(f"Local   : {local_loss} perdidos ({local_loss_pct:.2f}%)")
    print(f"Externo : {ext_loss} perdidos ({ext_loss_pct:.2f}%)")
    print()

    # LATENCIA
    print("---- LATENCIA LOCAL ----")
    print_block("Router", local_lat)

    print("---- LATENCIA EXTERNA ----")
    print_block("Internet", ext_lat)

    # JITTER
    print("---- JITTER LOCAL ----")
    print_block("Jitter Router", local_jit)

    print("---- JITTER EXTERNO ----")
    print_block("Jitter Internet", ext_jit)

    # SPIKES
    local_ping_spikes = sum(1 for l in local_lat if l >= PING_SPIKE_THRESHOLD)
    ext_ping_spikes = sum(1 for l in ext_lat if l >= PING_SPIKE_THRESHOLD)
    local_jitter_spikes = sum(1 for j in local_jit if j >= JITTER_SPIKE_THRESHOLD)
    ext_jitter_spikes = sum(1 for j in ext_jit if j >= JITTER_SPIKE_THRESHOLD)

    print("---- SPIKES ----")
    print(f"Spikes ping local    (> {PING_SPIKE_THRESHOLD} ms): {local_ping_spikes}")
    print(f"Spikes ping externo  (> {PING_SPIKE_THRESHOLD} ms): {ext_ping_spikes}")
    print(f"Spikes jitter local  (> {JITTER_SPIKE_THRESHOLD} ms): {local_jitter_spikes}")
    print(f"Spikes jitter externo(> {JITTER_SPIKE_THRESHOLD} ms): {ext_jitter_spikes}")
    print()

    # ========================
    # DIAGNÓSTICO AUTOMÁTICO
    # ========================
    print("---- DIAGNÓSTICO ----")

    diagnosis = []

    if local_loss_pct > 0.5 or local_jitter_spikes > 5:
        diagnosis.append("Problema en tu red interna (Wi-Fi o router).")

    if ext_loss_pct > 0.5 and local_loss_pct <= 0.5:
        diagnosis.append("El ISP tiene pérdida de paquetes después del router.")

    if ext_jitter_spikes > 10 and local_jitter_spikes < ext_jitter_spikes:
        diagnosis.append("Tu router está bien, el ISP está metiendo jitter.")

    if not diagnosis:
        diagnosis.append("No se detectaron fallas extremas, pero hay inestabilidad moderada.")

    for d in diagnosis:
        print("•", d)

    print("\n============================================\n")


# ========================
# MAIN LOOP
# ========================
def main():
    print(f"Monitoreando con intervalo de {INTERVAL} segundos... ")
    print(f"Router: {LOCAL_ROUTER} | Externo: {EXTERNAL_HOST}")
    print()

    local_lat = []
    ext_lat = []
    local_jit = []
    ext_jit = []

    ll = None
    le = None

    lost_local = 0
    lost_ext = 0

    try:
        while True:
            # LOCAL
            l = run_ping(LOCAL_ROUTER, TIMEOUT_MS)
            if l is None:
                lost_local += 1
            else:
                local_lat.append(l)
                jitter_local = 0 if ll is None else abs(l - ll)
                local_jit.append(jitter_local)
                ll = l

            time.sleep(INTERVAL)

            # EXTERNAL
            e = run_ping(EXTERNAL_HOST, TIMEOUT_MS)
            if e is None:
                lost_ext += 1
            else:
                ext_lat.append(e)
                jitter_ext = 0 if le is None else abs(e - le)
                ext_jit.append(jitter_ext)
                le = e

            time.sleep(INTERVAL)

    except KeyboardInterrupt:
        print("\nGenerando resumen...\n")
        summary(local_lat, ext_lat, local_jit, ext_jit, lost_local, lost_ext)
        sys.exit(0)


if __name__ == "__main__":
    main()
