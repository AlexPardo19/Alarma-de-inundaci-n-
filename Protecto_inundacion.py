import time
import network
import urequests
from machine import ADC, Pin
import secrets


# Umbrales de calibración
UMBRAL_LLUVIA_PORC = 25.0      # Se activa lluvia arriba del 25% de humedad
DISTANCIA_CRITICA_CM = 15.0    # Alerta crítica si el agua está a 15 cm o menos

# ==========================================
# 2. PINES DE TU PROTOBOARD
# ==========================================
trig = Pin(16, Pin.OUT)        # GP16 (Fila 22 derecha)
echo = Pin(17, Pin.IN)         # GP17 (Fila 21 derecha - vía divisor 1kΩ / 2kΩ)
sensor_lluvia = ADC(Pin(26))   # GP26 (Fila 12 derecha)

led_r = Pin(15, Pin.OUT)       # GP15 (Fila 22 izquierda)
led_g = Pin(14, Pin.OUT)       # GP14 (Fila 21 izquierda)
led_b = Pin(13, Pin.OUT)       # GP13 (Fila 19 izquierda)

# ==========================================
# 3. FUNCIONES
# ==========================================
def color_rgb(r, g, b):
    led_r.value(r)
    led_g.value(g)
    led_b.value(b)


def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Conectando a WiFi:", secrets.WIFI_SSID)
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASS)
        intentos = 0
        while not wlan.isconnected() and intentos < 20:
            color_rgb(0, 0, 1)  # Parpadeo azul mientras conecta
            time.sleep(0.25)
            color_rgb(0, 0, 0)
            time.sleep(0.25)
            intentos += 1
    if wlan.isconnected():
        print("WiFi conectado | IP:", wlan.ifconfig()[0])
        return True
    print("No se pudo conectar al WiFi. Revisa que sea red 2.4 GHz.")
    return False


def medir_distancia_cm():
    trig.low()
    time.sleep_us(2)
    trig.high()
    time.sleep_us(10)
    trig.low()

    timeout = 30000
    t0 = time.ticks_us()
    while echo.value() == 0:
        if time.ticks_diff(time.ticks_us(), t0) > timeout:
            return -1.0

    inicio = time.ticks_us()
    while echo.value() == 1:
        if time.ticks_diff(time.ticks_us(), inicio) > timeout:
            return -1.0

    duracion = time.ticks_diff(time.ticks_us(), inicio)
    return round((duracion * 0.0343) / 2, 2)


def destello_estroboscopico(ciclos=6):
    for _ in range(ciclos):
        color_rgb(1, 0, 0)  # Rojo
        time.sleep_ms(60)
        color_rgb(1, 1, 1)  # Blanco
        time.sleep_ms(60)
        color_rgb(0, 0, 0)
        time.sleep_ms(50)


def enviar_a_supabase(distancia_cm, lluvia_porc, modo, alerta):
    payload = {
        "distancia_agua_cm": float(distancia_cm),
        "nivel_lluvia_porc": float(lluvia_porc),
        "modo_muestreo": str(modo),
        "alerta_activa": bool(alerta)
    }
    headers = {
        "apikey": secrets.SUPABASE_KEY,
        "Content-Type": "application/json",
        "Prefer": "return=minimal"
    }
    res = None
    try:
        res = urequests.post(secrets.SUPABASE_URL, json=payload, headers=headers)
        print("Supabase -> HTTP", res.status_code)
    except Exception as e:
        print("Error enviando a Supabase:", e)
    finally:
        if res is not None:
            res.close()


# ==========================================
# 4. BUCLE PRINCIPAL
# ==========================================
print("=== ESTACIÓN DE MONITOREO DE INUNDACIONES INICIADA ===")
conectar_wifi()

while True:
    lectura_cruda = sensor_lluvia.read_u16()
    lluvia_porc = round((lectura_cruda / 65535) * 100, 2)
    distancia = medir_distancia_cm()

    hay_lluvia = lluvia_porc > UMBRAL_LLUVIA_PORC
    nivel_critico = (distancia > 0) and (distancia <= DISTANCIA_CRITICA_CM)
    alerta_activa = hay_lluvia and nivel_critico

    if alerta_activa:
        modo = "CRITICO"
        print(f"[{modo}] Lluvia: {lluvia_porc}% | Distancia: {distancia} cm | ALERTA ACTIVA")
        destello_estroboscopico(ciclos=6)
        enviar_a_supabase(distancia, lluvia_porc, modo, True)
        intervalo = 1
    elif hay_lluvia:
        modo = "LLUVIA"
        print(f"[{modo}] Lluvia: {lluvia_porc}% | Distancia: {distancia} cm")
        color_rgb(0, 0, 1)  # Azul
        enviar_a_supabase(distancia, lluvia_porc, modo, False)
        intervalo = 1
    else:
        modo = "NORMAL"
        print(f"[{modo}] Lluvia: {lluvia_porc}% | Distancia: {distancia} cm")
        color_rgb(0, 1, 0)  # Verde
        enviar_a_supabase(distancia, lluvia_porc, modo, False)
        intervalo = 4

    time.sleep(intervalo)