import os
import re
import json
import pathlib
import requests
import feedparser
from bs4 import BeautifulSoup

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "es-ES,es;q=0.9",
}

# Expresión regular estricta: evita "MGA" suelto para no generar falsos positivos de catálogo
KEYWORDS = re.compile(
    r"bonos?\s+superiores?|bar\s+friday|mina\s+de\s+oro|gnomos\s+mix|don\s+premiote|chiquito|el\s+dioni",
    re.I
)

ESTADO_PATH = pathlib.Path("estado.json")


def cargar_estado():
    if ESTADO_PATH.exists():
        try:
            return json.loads(ESTADO_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"yc_slugs": [], "alertas_enviadas": [], "inicializado": False}


def guardar_estado(estado):
    ESTADO_PATH.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")


def enviar_telegram(mensaje):
    if not TOKEN or not CHAT_ID:
        print("Faltan credenciales de Telegram. Mensaje:", mensaje)
        return
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": mensaje,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"Error enviando a Telegram: {e}")


def revisar_yocasino_sitemap(estado):
    nuevas_alertas = []
    try:
        r = requests.get("https://www.yocasino.es/sitemap.xml", headers=UA, timeout=25)
        if r.status_code != 200:
            print(f"YoCasino sitemap devolvió {r.status_code}")
            return nuevas_alertas

        slugs_actuales = set(re.findall(r"/promociones/([^\"<\s]+)", r.text))
        slugs_previos = set(estado.get("yc_slugs", []))

        if estado.get("inicializado"):
            nuevos = slugs_actuales - slugs_previos
            for slug in sorted(nuevos):
                if KEYWORDS.search(slug):
                    nuevas_alertas.append(
                        f"🎰 <b>YoCasino (Nueva URL en Sitemap)</b>\n"
                        f"Slug detectado: <code>{slug}</code>\n"
                        f"https://www.yocasino.es/promociones/{slug}"
                    )

        estado["yc_slugs"] = sorted(slugs_actuales)
    except Exception as e:
        print(f"Error en YoCasino sitemap: {e}")
    return nuevas_alertas


def revisar_apuestasfree_rss(estado):
    nuevas_alertas = []
    try:
        feed = feedparser.parse("https://apuestasfree.com/feed/")
        enviadas = set(estado.get("alertas_enviadas", []))

        for entry in feed.entries:
            titulo = entry.get("title", "")
            enlace = entry.get("link", "")
            resumen = entry.get("summary", "")
            texto_completo = f"{titulo} {resumen}"

            if KEYWORDS.search(texto_completo) and enlace not in enviadas:
                if estado.get("inicializado"):
                    nuevas_alertas.append(
                        f"📰 <b>Agregador ApuestasFree (RSS)</b>\n"
                        f"{titulo}\n"
                        f"{enlace}"
                    )
                enviadas.add(enlace)

        estado["alertas_enviadas"] = sorted(enviadas)
    except Exception as e:
        print(f"Error en ApuestasFree RSS: {e}")
    return nuevas_alertas


def revisar_casino777(estado):
    nuevas_alertas = []
    try:
        r = requests.get("https://www.casino777.es/promociones", headers=UA, timeout=25)
        if r.status_code != 200:
            print(f"Casino777 devolvió {r.status_code}")
            return nuevas_alertas

        soup = BeautifulSoup(r.text, "html.parser")
        texto = soup.get_text(" ", strip=True)
        coincidencias = sorted({m.group(0).lower() for m in KEYWORDS.finditer(texto)})
        enviadas = set(estado.get("alertas_enviadas", []))

        for palabra in coincidencias:
            clave_unica = f"c777:{palabra}"
            if clave_unica not in enviadas:
                if estado.get("inicializado"):
                    nuevas_alertas.append(
                        f"🎲 <b>Casino777 Promociones</b>\n"
                        f"Término detectado: <b>{palabra}</b>\n"
                        f"https://www.casino777.es/promociones"
                    )
                enviadas.add(clave_unica)

        estado["alertas_enviadas"] = sorted(enviadas)
    except Exception as e:
        print(f"Error en Casino777: {e}")
    return nuevas_alertas


def main():
    estado = cargar_estado()
    primera_vez = not estado.get("inicializado", False)

    alertas = []
    alertas.extend(revisar_yocasino_sitemap(estado))
    alertas.extend(revisar_apuestasfree_rss(estado))
    alertas.extend(revisar_casino777(estado))

    estado["inicializado"] = True
    guardar_estado(estado)

    if primera_vez:
        enviar_telegram(
            "✅ <b>Radar MGA inicializado correctamente</b>\n"
            "Base de datos guardada. A partir de ahora recibirás alertas aquí cada vez que aparezca una promo nueva."
        )
    elif alertas:
        for alerta in alertas:
            enviar_telegram(alerta)
    else:
        print("Sin novedades en esta revisión.")


if __name__ == "__main__":
    main()
