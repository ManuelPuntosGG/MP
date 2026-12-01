import base64
import decimal
import json
import logging
import re
from io import BytesIO

import requests
from PIL import Image, UnidentifiedImageError
from django.conf import settings

logger = logging.getLogger(__name__)


class ImageExtractionError(Exception):
    """Error controlado durante la extracción de datos desde una imagen."""


def _preparar_imagen_jpeg_b64(imagen_bytes: bytes, max_dim: int = 1024) -> str:
    """Valida, normaliza a JPEG comprimido y codifica en base64 una imagen."""
    try:
        img = Image.open(BytesIO(imagen_bytes))
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        img.save(buffer, format="JPEG", quality=85, optimize=True)
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageExtractionError("El archivo enviado no es una imagen válida.") from exc


def _normalizar_precio(valor_raw) -> str:
    """Convierte un valor de precio extraído ('25$', '25,50', 25) a string decimal '25.00'."""
    if valor_raw is None:
        return ""
    texto = str(valor_raw).strip()
    if not texto:
        return ""
    # Extraer el primer patrón numérico válido
    match = re.search(r'(\d+(?:[.,]\d{1,2})?)', texto)
    if not match:
        return ""
    num_str = match.group(1).replace(',', '.')
    try:
        dec = decimal.Decimal(num_str).quantize(decimal.Decimal('0.01'))
        if dec < 0:
            return ""
        return f"{dec:.2f}"
    except (decimal.InvalidOperation, ValueError):
        return ""


def _formatear_precio_caption(precio_str: str) -> str:
    """Formatea '25.00' como '$25' y '25.50' como '$25.50' para el caption fijo."""
    if not precio_str:
        return "$0"
    try:
        valor = float(precio_str)
        if valor.is_integer():
            return f"${int(valor)}"
        return f"${valor:.2f}"
    except ValueError:
        return f"${precio_str}"


GEMINI_FALLBACK_MODELS = (
    'gemini-3.5-flash-lite',
    'gemini-3.5-flash',
    'gemini-flash-latest',
    'gemini-3.1-flash-lite',
)


def _construir_endpoint_gemini(model: str) -> str:
    """Construye el endpoint de Gemini Developer API o usa un endpoint personalizado si existe."""
    custom_endpoint = getattr(settings, 'GEMINI_API_ENDPOINT', '').strip()
    if custom_endpoint:
        return custom_endpoint
    return f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _modelos_a_intentar(modelo_principal: str) -> list[str]:
    """Construye la lista ordenada sin duplicados del modelo principal y sus respaldos."""
    candidatos = [modelo_principal, *GEMINI_FALLBACK_MODELS]
    resultado = []
    for m in candidatos:
        m = (m or '').strip()
        if m and m not in resultado:
            resultado.append(m)
    return resultado


def _parsear_json_respuesta(texto: str) -> dict:
    """Limpia posibles bloques markdown y parsea el JSON devuelto por el modelo."""
    limpio = texto.strip()
    if limpio.startswith("```"):
        limpio = re.sub(r'^```(?:json)?\s*', '', limpio, flags=re.IGNORECASE)
        limpio = re.sub(r'\s*```$', '', limpio)
    try:
        data = json.loads(limpio)
        if not isinstance(data, dict):
            raise ValueError("La respuesta JSON no es un objeto.")
        return data
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("No se pudo parsear JSON de Gemini: %s", texto[:300])
        raise ImageExtractionError("La IA devolvió una respuesta inesperada. Intenta nuevamente.") from exc


def extraer_datos_producto_desde_imagen(imagen_bytes: bytes, categorias: list | None = None) -> dict:
    """
    Analiza un flyer o foto de producto usando Gemini Vision API y extrae:
    - nombre: título del producto (ej. 'Havit TW970 Gaming')
    - descripcion: únicamente el subtítulo del producto (ej. 'Auriculares Gaming de Ultra Baja Latencia')
    - precio: monto decimal en USD (ej. '25.00')
    - categoria_id: id sugerido si coincide con las categorías existentes (o None)
    - caption_instagram: plantilla fija oficial de MP Tech prellenada
    """
    api_key = getattr(settings, 'GEMINI_API_KEY', '').strip()
    if not api_key:
        raise ImageExtractionError(
            "Falta configurar la variable de entorno GEMINI_API_KEY en el servidor."
        )

    model = getattr(settings, 'GEMINI_VISION_MODEL', 'gemini-3.5-flash-lite').strip() or 'gemini-3.5-flash-lite'
    imagen_b64 = _preparar_imagen_jpeg_b64(imagen_bytes)

    categorias = categorias or []
    categorias_texto = (
        json.dumps(categorias, ensure_ascii=False)
        if categorias
        else "[]"
    )

    prompt = (
        "Eres un asistente de catálogo para la tienda de tecnología MP Tech.\n"
        "Analiza la imagen promocional del producto y devuelve ÚNICAMENTE un objeto JSON válido "
        "con exactamente estas claves: \"nombre\", \"descripcion\", \"precio\", \"categoria_id\".\n\n"
        "Reglas estrictas:\n"
        "1. \"nombre\": El título principal del producto (marca y modelo) en formato legible "
        "(Title Case respetando siglas y modelos como TW970, RGB, RTX, SSD, USB, HDMI, WiFi, PC). "
        "Ejemplo: \"Havit TW970 Gaming\".\n"
        "2. \"descripcion\": ÚNICAMENTE el subtítulo o frase descriptiva principal del producto que aparece "
        "debajo del título, en formato legible (Title Case o frase natural, sin dejar todo en mayúsculas). "
        "Ejemplo: \"Auriculares Gaming de Ultra Baja Latencia\". "
        "NO incluyas ubicación (Naguanagua, Tazajal), ni envíos/delivery/retiro, ni la palabra NUEVO, "
        "ni texto de garantía (como 'Garantía de 120 días').\n"
        "3. \"precio\": Solo el número del precio en USD con punto decimal si aplica (ejemplo: \"25.00\"), "
        "sin el símbolo '$' ni texto adicional. Si no hay precio visible, devuelve \"\".\n"
        "4. \"categoria_id\": El id numérico entero de la categoría que mejor corresponda de la siguiente lista "
        f"de categorías disponibles en la tienda: {categorias_texto}. Si ninguna coincide claramente, devuelve null.\n"
    )

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": "image/jpeg",
                            "data": imagen_b64,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "nombre": {"type": "STRING"},
                    "descripcion": {"type": "STRING"},
                    "precio": {"type": "STRING"},
                    "categoria_id": {"type": "INTEGER", "nullable": True},
                },
                "required": ["nombre", "descripcion", "precio"],
            },
        },
    }

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    custom_endpoint = getattr(settings, 'GEMINI_API_ENDPOINT', '').strip()
    modelos = [model] if custom_endpoint else _modelos_a_intentar(model)

    response = None
    ultimo_error = None
    for modelo_actual in modelos:
        url = _construir_endpoint_gemini(modelo_actual)
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=20)
        except requests.Timeout as exc:
            logger.warning("Timeout en Gemini Vision con modelo %s; probando respaldo...", modelo_actual)
            ultimo_error = "La API de Gemini tardó demasiado en responder. Intenta de nuevo."
            continue
        except requests.RequestException as exc:
            logger.error("Error de red llamando a Gemini Vision API (%s): %s", modelo_actual, exc)
            raise ImageExtractionError("No se pudo conectar con la API de Gemini Vision.") from exc

        if resp.status_code in (404, 429, 500, 503):
            logger.warning(
                "Gemini Vision (%s) respondió HTTP %s; intentando modelo de respaldo...",
                modelo_actual, resp.status_code,
            )
            ultimo_error = f"Error temporal de Gemini API (HTTP {resp.status_code})."
            continue

        response = resp
        break

    if response is None:
        raise ImageExtractionError(ultimo_error or "Los modelos de Gemini Vision no respondieron. Intenta de nuevo.")

    if response.status_code >= 400:
        detalle = response.text[:300]
        logger.error("Error Gemini Vision (%s): %s", response.status_code, detalle)
        raise ImageExtractionError(
            f"Error de Gemini API (HTTP {response.status_code}). Verifica GEMINI_API_KEY y cuota."
        )

    try:
        body = response.json()
        candidates = body.get("candidates") or []
        parts = candidates[0]["content"]["parts"]
        texto_salida = "".join(p.get("text", "") for p in parts if "text" in p)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        logger.error("Estructura inesperada de respuesta Gemini: %s", response.text[:300])
        raise ImageExtractionError("No se pudo leer el contenido devuelto por Gemini Vision.") from exc

    datos = _parsear_json_respuesta(texto_salida)

    nombre = str(datos.get("nombre") or "").strip()[:200]
    descripcion = str(datos.get("descripcion") or "").strip()
    precio = _normalizar_precio(datos.get("precio"))

    ids_validos = {int(c["id"]) for c in categorias if "id" in c}
    categoria_id = datos.get("categoria_id")
    if categoria_id is not None:
        try:
            categoria_id = int(categoria_id)
            if categoria_id not in ids_validos:
                categoria_id = None
        except (ValueError, TypeError):
            categoria_id = None

    plantilla_caption = getattr(settings, 'INSTAGRAM_CAPTION_TEMPLATE', "{nombre} ~ Precio {precio}")
    caption_instagram = plantilla_caption.format(
        nombre=nombre or "Producto",
        precio=_formatear_precio_caption(precio),
    )

    return {
        "nombre": nombre,
        "descripcion": descripcion,
        "precio": precio,
        "categoria_id": categoria_id,
        "caption_instagram": caption_instagram,
    }
