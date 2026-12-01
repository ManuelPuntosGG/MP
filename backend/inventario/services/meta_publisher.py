import concurrent.futures
import json
import logging
import threading
import time

import requests
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

logger = logging.getLogger(__name__)


def _graph_base_url() -> str:
    version = getattr(settings, 'META_GRAPH_API_VERSION', 'v22.0').strip() or 'v22.0'
    return f"https://graph.facebook.com/{version}"


def _es_url_publica_https(url: str) -> bool:
    """Verifica que la URL de imagen sea HTTPS pública y no apunte a localhost."""
    if not url or not url.startswith("https://"):
        return False
    lowered = url.lower()
    if "127.0.0.1" in lowered or "localhost" in lowered:
        return False
    return True


def _extraer_error_meta(response) -> str:
    """Extrae un mensaje de error legible desde una respuesta de Meta Graph API."""
    try:
        data = response.json()
        err = data.get("error")
        if isinstance(err, dict):
            msg = err.get("message", "")
            code = err.get("code", "")
            subcode = err.get("error_subcode", "")
            partes = [p for p in [msg, f"(código {code})" if code else "", f"sub {subcode}" if subcode else ""] if p]
            return " ".join(partes) or response.text[:300]
    except ValueError:
        pass
    return f"HTTP {response.status_code}: {response.text[:300]}"


def _aplicar_actualizacion(producto_id: int, updates: dict, persistir: bool):
    """Persiste cambios de estado en BD cuando `persistir=True`."""
    if persistir and updates:
        from inventario.models import Producto
        Producto.objects.filter(pk=producto_id).update(**updates)


def publicar_en_instagram(producto, persistir: bool = True) -> dict:
    """
    Publica un producto como post de imagen única en Instagram Business mediante
    el flujo oficial de 2 pasos de la Instagram Graph API (/media -> /media_publish).
    Es idempotente: si el producto ya tiene `instagram_media_id`, no vuelve a publicar.
    """
    if producto.instagram_media_id:
        logger.info("Producto #%s ya fue publicado en Instagram (%s). Omitiendo.", producto.pk, producto.instagram_media_id)
        return {"ok": True, "skipped": True, "media_id": producto.instagram_media_id, "updates": {}}

    if not producto.imagen:
        msg = "El producto no tiene una imagen cargada para publicar en Instagram."
        updates = {"instagram_estado": 'ERROR', "instagram_error": msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": msg, "updates": updates}

    caption = producto.construir_caption_instagram()
    image_url = producto.obtener_url_imagen_publica()

    if getattr(settings, 'SOCIAL_DRY_RUN', False):
        media_id = f"dryrun-ig-{producto.pk}"
        logger.info(
            "[DRY-RUN] Publicación simulada en Instagram para Producto #%s | image_url=%s | caption=%s",
            producto.pk, image_url, caption[:120].replace("\n", " "),
        )
        updates = {
            "instagram_media_id": media_id,
            "instagram_estado": 'PUBLICADO',
            "instagram_error": '',
            "instagram_publicado_en": timezone.now(),
        }
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": True, "dry_run": True, "media_id": media_id, "updates": updates}

    access_token = getattr(settings, 'META_ACCESS_TOKEN', '').strip()
    ig_account_id = getattr(settings, 'INSTAGRAM_BUSINESS_ACCOUNT_ID', '').strip()

    if not access_token or not ig_account_id:
        msg = "Faltan credenciales de Meta (META_ACCESS_TOKEN o INSTAGRAM_BUSINESS_ACCOUNT_ID)."
        updates = {"instagram_estado": 'ERROR', "instagram_error": msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": msg, "updates": updates}

    if not _es_url_publica_https(image_url):
        msg = (
            f"La imagen debe tener una URL pública HTTPS (Supabase S3) para que Instagram pueda leerla. "
            f"URL actual: {image_url}"
        )
        updates = {"instagram_estado": 'ERROR', "instagram_error": msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": msg, "updates": updates}

    base_url = _graph_base_url()
    try:
        # Paso 1: Crear contenedor de media
        resp_container = requests.post(
            f"{base_url}/{ig_account_id}/media",
            data={
                "image_url": image_url,
                "caption": caption,
                "access_token": access_token,
            },
            timeout=25,
        )
        if resp_container.status_code >= 400:
            raise RuntimeError(f"Error creando contenedor IG: {_extraer_error_meta(resp_container)}")

        creation_id = resp_container.json().get("id")
        if not creation_id:
            raise RuntimeError("Meta no devolvió un creation_id al crear el contenedor de Instagram.")

        # Paso 2: Verificar que el contenedor esté listo (FINISHED)
        for intento in range(5):
            resp_status = requests.get(
                f"{base_url}/{creation_id}",
                params={"fields": "status_code,status", "access_token": access_token},
                timeout=15,
            )
            if resp_status.status_code < 400:
                status_data = resp_status.json()
                status_code = status_data.get("status_code")
                if status_code == "FINISHED":
                    break
                if status_code in ("ERROR", "EXPIRED"):
                    raise RuntimeError(
                        f"El contenedor de Instagram falló con estado {status_code}: {status_data.get('status', '')}"
                    )
            if intento < 4:
                time.sleep(2)

        # Paso 3: Publicar el contenedor en el feed
        resp_publish = requests.post(
            f"{base_url}/{ig_account_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": access_token,
            },
            timeout=25,
        )
        if resp_publish.status_code >= 400:
            raise RuntimeError(f"Error publicando en IG: {_extraer_error_meta(resp_publish)}")

        media_id = str(resp_publish.json().get("id", creation_id))
        updates = {
            "instagram_media_id": media_id,
            "instagram_estado": 'PUBLICADO',
            "instagram_error": '',
            "instagram_publicado_en": timezone.now(),
        }
        _aplicar_actualizacion(producto.pk, updates, persistir)
        logger.info("Producto #%s publicado en Instagram exitosamente (media_id=%s).", producto.pk, media_id)
        return {"ok": True, "media_id": media_id, "updates": updates}

    except Exception as exc:
        error_msg = str(exc)[:1000]
        logger.error("Error publicando Producto #%s en Instagram: %s", producto.pk, error_msg)
        updates = {"instagram_estado": 'ERROR', "instagram_error": error_msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": error_msg, "updates": updates}


def _construir_payload_catalogo_whatsapp(producto, eliminar: bool = False) -> dict:
    """Construye la operación de lote (items_batch) para Meta Commerce Catalog / WhatsApp Business."""
    retailer_id = producto.whatsapp_retailer_id

    if eliminar:
        return {
            "method": "DELETE",
            "data": {
                "id": retailer_id,
            },
        }

    disponible_real = bool(producto.disponible and producto.stock > 0)
    availability = "in stock" if disponible_real else "out of stock"
    inventory = max(0, int(producto.stock or 0))
    frontend_url = getattr(settings, 'FRONTEND_URL', 'https://mp-tech-4x0a.onrender.com').rstrip('/')

    data_item = {
        "id": retailer_id,
        "title": (producto.nombre or "Producto MP Tech")[:150],
        "description": (producto.descripcion or producto.nombre or "Producto disponible en MP Tech")[:5000],
        "availability": availability,
        "inventory": inventory,
        "condition": "new",
        "price": f"{producto.precio:.2f} USD",
        "link": f"{frontend_url}/catalogo",
        "brand": "MP Tech",
    }

    image_url = producto.obtener_url_imagen_publica()
    if image_url:
        data_item["image_link"] = image_url

    if producto.categoria_id:
        data_item["product_type"] = producto.categoria.nombre

    # UPDATE con allow_upsert=true crea el ítem si no existe y lo actualiza si ya existe
    return {
        "method": "UPDATE",
        "data": data_item,
    }


def sincronizar_en_whatsapp_catalog(producto, eliminar: bool = False, persistir: bool = True) -> dict:
    """
    Crea o actualiza un producto en el Catálogo de Meta Commerce Manager vinculado
    a WhatsApp Business mediante `POST /{catalog_id}/items_batch`.
    Si el stock llega a 0 (o disponible=False), actualiza automáticamente a `out of stock` / `inventory=0`.
    """
    if not eliminar and not producto.imagen:
        msg = "El producto no tiene una imagen cargada para el Catálogo de WhatsApp Business."
        updates = {"whatsapp_estado": 'ERROR', "whatsapp_error": msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": msg, "updates": updates}

    operacion = _construir_payload_catalogo_whatsapp(producto, eliminar=eliminar)
    retailer_id = producto.whatsapp_retailer_id

    if getattr(settings, 'SOCIAL_DRY_RUN', False):
        logger.info(
            "[DRY-RUN] Sincronización simulada en Catálogo WhatsApp para Producto #%s | payload=%s",
            producto.pk, json.dumps(operacion, ensure_ascii=False),
        )
        updates = {
            "whatsapp_catalog_item_id": '' if eliminar else retailer_id,
            "whatsapp_estado": 'NO_PUBLICADO' if eliminar else 'PUBLICADO',
            "whatsapp_error": '',
            "whatsapp_sincronizado_en": timezone.now(),
        }
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": True, "dry_run": True, "retailer_id": retailer_id, "operation": operacion, "updates": updates}

    access_token = getattr(settings, 'META_ACCESS_TOKEN', '').strip()
    catalog_id = getattr(settings, 'META_WHATSAPP_CATALOG_ID', '').strip()

    if not access_token or not catalog_id:
        msg = "Faltan credenciales de Meta (META_ACCESS_TOKEN o META_WHATSAPP_CATALOG_ID)."
        updates = {"whatsapp_estado": 'ERROR', "whatsapp_error": msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": msg, "updates": updates}

    if not eliminar:
        image_url = producto.obtener_url_imagen_publica()
        if not _es_url_publica_https(image_url):
            msg = (
                f"La imagen debe tener una URL pública HTTPS (Supabase S3) para el Catálogo de WhatsApp. "
                f"URL actual: {image_url}"
            )
            updates = {"whatsapp_estado": 'ERROR', "whatsapp_error": msg}
            _aplicar_actualizacion(producto.pk, updates, persistir)
            return {"ok": False, "error": msg, "updates": updates}

    base_url = _graph_base_url()
    try:
        response = requests.post(
            f"{base_url}/{catalog_id}/items_batch",
            data={
                "item_type": "PRODUCT_ITEM",
                "allow_upsert": "true",
                "requests": json.dumps([operacion], ensure_ascii=False),
                "access_token": access_token,
            },
            timeout=25,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Error en Catálogo WhatsApp: {_extraer_error_meta(response)}")

        body = response.json()
        # Meta puede devolver HTTP 200 pero reportar errores por ítem en validation_status
        validation_status = body.get("validation_status") or []
        errores_item = []
        for entry in validation_status:
            for err in entry.get("errors") or []:
                errores_item.append(err.get("message") or str(err))

        if errores_item:
            raise RuntimeError("Error de validación en Meta Catalog: " + "; ".join(errores_item))

        updates = {
            "whatsapp_catalog_item_id": '' if eliminar else retailer_id,
            "whatsapp_estado": 'NO_PUBLICADO' if eliminar else 'PUBLICADO',
            "whatsapp_error": '',
            "whatsapp_sincronizado_en": timezone.now(),
        }
        _aplicar_actualizacion(producto.pk, updates, persistir)
        logger.info("Producto #%s sincronizado en Catálogo de WhatsApp (%s).", producto.pk, retailer_id)
        return {"ok": True, "retailer_id": retailer_id, "handles": body.get("handles", []), "updates": updates}

    except Exception as exc:
        error_msg = str(exc)[:1000]
        logger.error("Error sincronizando Producto #%s en Catálogo WhatsApp: %s", producto.pk, error_msg)
        updates = {"whatsapp_estado": 'ERROR', "whatsapp_error": error_msg}
        _aplicar_actualizacion(producto.pk, updates, persistir)
        return {"ok": False, "error": error_msg, "updates": updates}


def publicar_producto_sincrono(producto_id: int, publicar_ig: bool = False, publicar_wa: bool = False) -> dict:
    """
    Ejecuta en paralelo (ThreadPoolExecutor) las llamadas de red hacia Instagram y WhatsApp,
    y persiste los estados resultantes en una sola operación UPDATE atómica (evita bloqueos en SQLite).
    """
    from inventario.models import Producto

    resultados = {}
    if not publicar_ig and not publicar_wa:
        return resultados

    close_old_connections()
    try:
        producto = Producto.objects.select_related('categoria').filter(pk=producto_id).first()
        if not producto:
            logger.warning("No se encontró Producto #%s para publicación social.", producto_id)
            return resultados

        # Pre-evaluar relación categoria antes de entrar a hilos paralelos
        _ = producto.categoria.nombre if producto.categoria_id else None

        tareas = {}
        updates_combinados = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            if publicar_ig:
                tareas["instagram"] = executor.submit(publicar_en_instagram, producto, False)
            if publicar_wa:
                tareas["whatsapp"] = executor.submit(sincronizar_en_whatsapp_catalog, producto, False, False)

            for canal, futuro in tareas.items():
                try:
                    res = futuro.result()
                    resultados[canal] = res
                    updates_combinados.update(res.get("updates") or {})
                except Exception as exc:
                    logger.error("Excepción no controlada publicando Producto #%s en %s: %s", producto_id, canal, exc)
                    resultados[canal] = {"ok": False, "error": str(exc)}

        if updates_combinados:
            Producto.objects.filter(pk=producto.pk).update(**updates_combinados)

        return resultados
    finally:
        close_old_connections()


def despachar_publicacion_paralela(producto_id: int, publicar_ig: bool = False, publicar_wa: bool = False):
    """
    Despacha la publicación en Instagram y/o WhatsApp Business en un hilo daemon
    no bloqueante, ejecutando ambos canales en paralelo real.
    """
    if not publicar_ig and not publicar_wa:
        return

    hilo = threading.Thread(
        target=publicar_producto_sincrono,
        args=(producto_id, publicar_ig, publicar_wa),
        daemon=True,
    )
    hilo.start()
