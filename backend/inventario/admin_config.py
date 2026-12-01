import logging
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q, Sum
from django.urls import reverse

logger = logging.getLogger(__name__)

BADGE_CACHE_TTL = 15  # segundos (equilibrio entre tiempo real y bajo costo en BD)


def _cached_badge(key: str, query_fn):
    """Ejecuta un conteo cacheado brevemente y devuelve string o None si es 0."""
    try:
        valor = cache.get(key)
        if valor is None:
            valor = int(query_fn())
            cache.set(key, valor, BADGE_CACHE_TTL)
        return str(valor) if valor > 0 else None
    except Exception as exc:
        logger.debug("No se pudo calcular badge '%s': %s", key, exc)
        return None


def environment_callback(request):
    """Muestra un distintivo claro de entorno en la cabecera del admin."""
    if getattr(settings, 'DEBUG', False):
        return ["Desarrollo", "warning"]
    return ["Producción", "success"]


def badge_pagos_pendientes(request):
    from .models import Pago
    return _cached_badge(
        "admin_badge_pagos_pendientes",
        lambda: Pago.objects.filter(estado='PENDIENTE').count(),
    )


def badge_reparaciones_activas(request):
    from .models import OrdenServicio
    return _cached_badge(
        "admin_badge_reparaciones_activas",
        lambda: OrdenServicio.objects.exclude(estado__in=['ENTREGADO', 'CANCELADO']).count(),
    )


def badge_pedidos_catalogo_pendientes(request):
    from .models import PedidoCatalogo
    return _cached_badge(
        "admin_badge_pedidos_catalogo_pendientes",
        lambda: PedidoCatalogo.objects.filter(estado='PENDIENTE').count(),
    )


def badge_importaciones_activas(request):
    from .models import PedidoImportacion
    return _cached_badge(
        "admin_badge_importaciones_activas",
        lambda: PedidoImportacion.objects.filter(
            estado__in=['PENDIENTE', 'LISTO_RETIRAR']
        ).count(),
    )


def badge_productos_alerta(request):
    from .models import Producto
    return _cached_badge(
        "admin_badge_productos_alerta",
        lambda: Producto.objects.filter(
            Q(disponible=True, stock__lte=3)
            | Q(instagram_estado='ERROR')
            | Q(whatsapp_estado='ERROR')
        ).count(),
    )


def dashboard_callback(request, context):
    """
    Inyecta métricas operativas, accesos rápidos y bandejas de atención inmediata
    en el Dashboard principal de /admin/.
    """
    from .models import (
        OrdenServicio,
        Pago,
        PedidoCatalogo,
        PedidoImportacion,
        Producto,
    )
    from .utils import obtener_tasa_bcv_euro

    # 1. Taller técnico
    ordenes_activas_qs = OrdenServicio.objects.exclude(
        estado__in=['ENTREGADO', 'CANCELADO']
    )
    ordenes_activas = ordenes_activas_qs.count()
    ordenes_listas_entrega = ordenes_activas_qs.filter(estado='REPARADO').count()
    presupuestos_pendientes = ordenes_activas_qs.filter(
        presupuesto_estado='PENDIENTE'
    ).count()

    # 2. Pagos por verificar
    pagos_pendientes_qs = Pago.objects.filter(estado='PENDIENTE').select_related(
        'orden_servicio', 'pedido_importacion', 'pedido_catalogo'
    )
    pagos_pendientes_count = pagos_pendientes_qs.count()
    pagos_pendientes_usd = (
        pagos_pendientes_qs.aggregate(total=Sum('monto_usd'))['total']
        or Decimal('0.00')
    )

    # 3. Pedidos (Catálogo + Importaciones)
    pedidos_catalogo_pendientes = PedidoCatalogo.objects.filter(
        estado='PENDIENTE'
    ).count()
    importaciones_activas = PedidoImportacion.objects.exclude(
        estado='ENTREGADO'
    ).count()
    importaciones_listas = PedidoImportacion.objects.filter(
        estado='LISTO_RETIRAR'
    ).count()

    # 4. Catálogo y Redes Sociales
    productos_totales = Producto.objects.count()
    productos_disponibles = Producto.objects.filter(disponible=True, stock__gt=0).count()
    productos_stock_bajo = Producto.objects.filter(
        disponible=True, stock__gt=0, stock__lte=3
    ).count()
    productos_agotados = Producto.objects.filter(stock__lte=0).count()
    productos_error_redes = Producto.objects.filter(
        Q(instagram_estado='ERROR') | Q(whatsapp_estado='ERROR')
    ).count()

    # 5. Bandejas de atención inmediata (máximo 6 ítems cada una)
    pagos_recientes = []
    for pago in pagos_pendientes_qs[:6]:
        destino_texto = "Sin asignar"
        if pago.orden_servicio:
            destino_texto = f"Taller #{pago.orden_servicio.codigo_rastreo}"
        elif pago.pedido_importacion:
            destino_texto = f"Importación #{pago.pedido_importacion.codigo_seguimiento}"
        elif pago.pedido_catalogo:
            destino_texto = f"Catálogo #{pago.pedido_catalogo.codigo_seguimiento}"

        pagos_recientes.append({
            "id": pago.pk,
            "metodo": pago.get_metodo_display(),
            "monto_usd": f"${pago.monto_usd:.2f}",
            "referencia": pago.referencia or "Sin ref.",
            "destino": destino_texto,
            "url": reverse("admin:inventario_pago_change", args=[pago.pk]),
        })

    ordenes_recientes = []
    for orden in ordenes_activas_qs.order_by('-fecha_ingreso')[:6]:
        ordenes_recientes.append({
            "codigo": orden.codigo_rastreo,
            "cliente": orden.cliente_nombre,
            "equipo": orden.equipo,
            "estado": orden.get_estado_display(),
            "estado_code": orden.estado,
            "url": reverse("admin:inventario_ordenservicio_change", args=[orden.pk]),
        })

    try:
        tasa_bcv = f"{float(obtener_tasa_bcv_euro()):.2f}"
    except Exception:
        tasa_bcv = None

    context.update({
        "mp_dashboard": {
            "tasa_bcv": tasa_bcv,
            "frontend_url": getattr(settings, 'FRONTEND_URL', 'https://mp-tech-4x0a.onrender.com'),
            "social_dry_run": getattr(settings, 'SOCIAL_DRY_RUN', False),
            "kpis": [
                {
                    "title": "Taller Activo",
                    "value": ordenes_activas,
                    "subtitle": f"{ordenes_listas_entrega} listo(s) · {presupuestos_pendientes} presup. pend.",
                    "icon": "build",
                    "href": reverse("admin:inventario_ordenservicio_changelist") + "?filtro_taller=activas",
                    "highlight": ordenes_listas_entrega > 0,
                },
                {
                    "title": "Pagos por Verificar",
                    "value": pagos_pendientes_count,
                    "subtitle": f"${pagos_pendientes_usd:.2f} USD en espera",
                    "icon": "payments",
                    "href": reverse("admin:inventario_pago_changelist") + "?estado__exact=PENDIENTE",
                    "alert": pagos_pendientes_count > 0,
                },
                {
                    "title": "Pedidos Activos",
                    "value": pedidos_catalogo_pendientes + importaciones_activas,
                    "subtitle": f"{pedidos_catalogo_pendientes} catálogo · {importaciones_activas} import. ({importaciones_listas} listas)",
                    "icon": "shopping_bag",
                    "href": reverse("admin:inventario_pedidocatalogo_changelist") + "?estado__exact=PENDIENTE",
                    "highlight": (pedidos_catalogo_pendientes + importaciones_listas) > 0,
                },
                {
                    "title": "Catálogo y Redes",
                    "value": f"{productos_disponibles}/{productos_totales}",
                    "subtitle": (
                        f"{productos_error_redes} error redes · {productos_stock_bajo} stock bajo · {productos_agotados} agotados"
                        if productos_error_redes
                        else f"{productos_stock_bajo} stock bajo · {productos_agotados} agotados"
                    ),
                    "icon": "inventory_2",
                    "href": reverse("admin:inventario_producto_changelist"),
                    "alert": productos_error_redes > 0,
                },
            ],
            "quick_actions": [
                {
                    "label": "Nuevo Producto (IA)",
                    "icon": "auto_awesome",
                    "href": reverse("admin:inventario_producto_add"),
                    "primary": True,
                },
                {
                    "label": "Nueva Orden de Taller",
                    "icon": "add_circle",
                    "href": reverse("admin:inventario_ordenservicio_add"),
                    "primary": False,
                },
                {
                    "label": "Verificar Pagos",
                    "icon": "fact_check",
                    "href": reverse("admin:inventario_pago_changelist") + "?estado__exact=PENDIENTE",
                    "primary": False,
                },
                {
                    "label": "Ver Tienda Web",
                    "icon": "storefront",
                    "href": getattr(settings, 'FRONTEND_URL', 'https://mp-tech-4x0a.onrender.com'),
                    "external": True,
                    "primary": False,
                },
            ],
            "pagos_recientes": pagos_recientes,
            "ordenes_recientes": ordenes_recientes,
        }
    })
    return context
