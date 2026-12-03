import json
import logging
import os
import secrets
import urllib.parse
from io import BytesIO

import qrcode
from PIL import Image

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.db import models
from django.db.models import Sum
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone

from .utils import obtener_tasa_bcv_euro, obtener_tasa_binance

logger = logging.getLogger(__name__)


def generar_codigo_unico():
    """Genera un código alfanumérico de 8 caracteres para seguimiento."""
    return secrets.token_hex(4).upper()


def optimizar_imagen(imagen_campo, tamaño_max=(1024, 1024), calidad=75):
    """
    Redimensiona y comprime una imagen a JPEG.
    
    Args:
        imagen_campo: Campo de imagen de Django.
        tamaño_max: Tupla (ancho, alto) máximo.
        calidad: Calidad JPEG (1-100).
    
    Returns:
        ContentFile con la imagen optimizada o None si falla.
    """
    try:
        img = Image.open(imagen_campo)

        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        img.thumbnail(tamaño_max, Image.Resampling.LANCZOS)

        buffer = BytesIO()
        img.save(buffer, format='JPEG', quality=calidad, optimize=True)

        nombre_base = os.path.basename(os.path.splitext(imagen_campo.name)[0])
        return ContentFile(buffer.getvalue(), name=f"{nombre_base}.jpg")
    except Exception as e:
        logger.error("Error al optimizar imagen %s: %s", imagen_campo.name, e)
        return None


class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name = "Categoría"
        verbose_name_plural = "Categorías"

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    ESTADOS_PUBLICACION = [
        ('NO_PUBLICADO', 'No publicado'),
        ('PENDIENTE', 'Publicando...'),
        ('PUBLICADO', 'Publicado'),
        ('ERROR', 'Error'),
    ]

    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT)
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField()
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField(default=0)
    imagen = models.ImageField(upload_to='productos/', blank=True, null=True)
    disponible = models.BooleanField(default=True, db_index=True)

    # Control de publicación omnicanal (marcados por defecto al crear en Admin)
    publicar_en_instagram = models.BooleanField(
        default=True,
        verbose_name="Publicar en Instagram",
    )
    publicar_en_whatsapp = models.BooleanField(
        default=True,
        verbose_name="Sincronizar con WhatsApp Business",
    )
    caption_instagram = models.TextField(
        blank=True,
        verbose_name="Caption para Instagram",
        help_text="Si se deja vacío, se genera automáticamente con la plantilla oficial de MP Tech.",
    )

    # Trazabilidad Instagram
    instagram_media_id = models.CharField(
        max_length=100, blank=True, editable=False, verbose_name="ID Post Instagram"
    )
    instagram_estado = models.CharField(
        max_length=20,
        choices=ESTADOS_PUBLICACION,
        default='NO_PUBLICADO',
        db_index=True,
        verbose_name="Estado Instagram",
    )
    instagram_error = models.TextField(blank=True, verbose_name="Último error Instagram")
    instagram_publicado_en = models.DateTimeField(
        null=True, blank=True, verbose_name="Publicado en Instagram"
    )

    # Trazabilidad WhatsApp Business Catalog (Meta Commerce Manager)
    whatsapp_catalog_item_id = models.CharField(
        max_length=100, blank=True, editable=False, verbose_name="ID Catálogo WhatsApp"
    )
    whatsapp_estado = models.CharField(
        max_length=20,
        choices=ESTADOS_PUBLICACION,
        default='NO_PUBLICADO',
        db_index=True,
        verbose_name="Estado WhatsApp",
    )
    whatsapp_error = models.TextField(blank=True, verbose_name="Último error WhatsApp")
    whatsapp_sincronizado_en = models.DateTimeField(
        null=True, blank=True, verbose_name="Sincronizado en WhatsApp"
    )

    @property
    def whatsapp_retailer_id(self):
        """Identificador estable del producto dentro del Catálogo de Meta / WhatsApp."""
        return f"mptech-{self.pk}"

    def formatear_precio_caption(self):
        """Formatea el precio limpiamente para el caption ($25 o $25.50)."""
        if self.precio is None:
            return "$0"
        valor = float(self.precio)
        if valor.is_integer():
            return f"${int(valor)}"
        return f"${valor:.2f}"

    def construir_caption_instagram(self):
        """Devuelve el caption personalizado o la plantilla fija oficial de MP Tech."""
        if self.caption_instagram and self.caption_instagram.strip():
            return self.caption_instagram.strip()
        plantilla = getattr(settings, 'INSTAGRAM_CAPTION_TEMPLATE', "{nombre} ~ Precio {precio}")
        return plantilla.format(
            nombre=self.nombre,
            precio=self.formatear_precio_caption(),
        )

    def obtener_url_imagen_publica(self):
        """Retorna la URL absoluta de la imagen del producto para consumo de Meta APIs."""
        if not self.imagen:
            return ''
        url = self.imagen.url
        if url.startswith('http://') or url.startswith('https://'):
            return url
        base_url = getattr(settings, 'SITE_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
        return f"{base_url}/{url.lstrip('/')}"

    def save(self, *args, **kwargs):
        obj_previo = None
        if self.pk:
            try:
                obj_previo = Producto.objects.get(pk=self.pk)
            except Producto.DoesNotExist:
                obj_previo = None

        if self.imagen:
            es_nueva = True if obj_previo is None else (obj_previo.imagen != self.imagen)
            if es_nueva:
                imagen_optimizada = optimizar_imagen(self.imagen)
                if imagen_optimizada:
                    self.imagen = imagen_optimizada

        # Si el stock llega a 0 en un producto existente, marcar no disponible automáticamente
        if obj_previo is not None and obj_previo.stock > 0 and self.stock <= 0:
            self.disponible = False

        # Detectar cambios relevantes para resincronizar WhatsApp si ya fue publicado
        debe_resincronizar_wa = False
        if (
            obj_previo is not None
            and self.publicar_en_whatsapp
            and (self.whatsapp_catalog_item_id or self.whatsapp_estado == 'PUBLICADO')
        ):
            campos_wa_cambiaron = (
                obj_previo.nombre != self.nombre
                or obj_previo.descripcion != self.descripcion
                or obj_previo.precio != self.precio
                or obj_previo.stock != self.stock
                or obj_previo.disponible != self.disponible
                or obj_previo.imagen != self.imagen
            )
            if campos_wa_cambiaron:
                debe_resincronizar_wa = True

        super().save(*args, **kwargs)

        self._wa_sync_dispatched = False
        if debe_resincronizar_wa:
            from django.db import transaction
            from .services.meta_publisher import despachar_publicacion_paralela

            self._wa_sync_dispatched = True
            producto_id = self.pk
            transaction.on_commit(
                lambda: despachar_publicacion_paralela(
                    producto_id, publicar_ig=False, publicar_wa=True
                )
            )

    class Meta:
        ordering = ['nombre']
        verbose_name = "Producto"
        verbose_name_plural = "Productos"

    def __str__(self):
        return f"{self.nombre} - Stock: {self.stock}"


class OrdenServicio(models.Model):
    ESTADOS = [
        ('ESPERANDO', 'Esperando Ingreso'),
        ('RECIBIDO', 'Recibido'),
        ('DIAGNOSTICO', 'En Diagnóstico'),
        ('REPUESTOS', 'Reparando / Esperando Repuestos'),
        ('REPARADO', 'Reparado / Listo para entrega'),
        ('ENTREGADO', 'Entregado al cliente'),
        ('CANCELADO', 'No reparable / Cancelado'),
    ]

    ESTADOS_PRESUPUESTO = [
        ('SIN_PRESUPUESTO', 'Sin Presupuesto'),
        ('PENDIENTE', 'Pendiente por Aprobar'),
        ('APROBADO', 'Aprobado por el Cliente'),
        ('RECHAZADO', 'Rechazado por el Cliente'),
    ]

    TIPOS_SERVICIO = [
        ('DIAGNOSTICO', 'Revisión y Diagnóstico Técnico'),
        ('MANTENIMIENTO', 'Mantenimiento Preventivo'),
        ('SOFTWARE', 'Formateo e Instalación de S.O. + Drivers'),
        ('ARMADO', 'Armado de PC'),
        ('UPGRADE', 'Upgrade de Componentes'),
    ]

    tipo_servicio = models.CharField(
        max_length=20,
        choices=TIPOS_SERVICIO,
        default='DIAGNOSTICO',
        verbose_name="Tipo de Servicio",
        db_index=True,
    )
    presupuesto_estado = models.CharField(
        max_length=20,
        choices=ESTADOS_PRESUPUESTO,
        default='SIN_PRESUPUESTO',
        verbose_name="Estado del Presupuesto",
        db_index=True,
    )
    usuario = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Usuario"
    )
    cliente_nombre = models.CharField(max_length=150, verbose_name="Nombre")
    cliente_email = models.EmailField(blank=True, verbose_name="Correo electrónico")
    cliente_telefono = models.CharField(max_length=20, verbose_name="Teléfono")
    equipo = models.CharField(
        max_length=200,
        help_text="Ej. RTX 3060 EVGA XC GAMING, Laptop HP Pavilion 15, etc."
    )
    falla_reportada = models.TextField(blank=True)
    costo_estimado_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Estimado Inicial ($)",
    )
    detalles_servicio_json = models.TextField(
        blank=True,
        verbose_name="Detalles del Servicio (JSON)",
    )

    codigo_rastreo = models.CharField(
        max_length=12,
        unique=True,
        default=generar_codigo_unico,
        editable=False,
    )

    qr_code = models.ImageField(upload_to='qrs/', blank=True, null=True)

    estado = models.CharField(
        max_length=20, choices=ESTADOS, default='ESPERANDO', db_index=True
    )

    fecha_ingreso = models.DateTimeField(default=timezone.now, db_index=True)
    fecha_entrega = models.DateTimeField(blank=True, null=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._estado_inicial = self.estado
        self._presupuesto_estado_inicial = self.presupuesto_estado

    def generar_qr(self):
        """Genera el código QR con la URL de seguimiento."""
        base_url = getattr(settings, 'SITE_BASE_URL', 'http://127.0.0.1:8000')
        url_seguimiento = f"{base_url}/rastreo/?codigo={self.codigo_rastreo}"

        qr = qrcode.QRCode(version=1, box_size=5, border=1)
        qr.add_data(url_seguimiento)
        qr.make(fit=True)
        img = qr.make_image(fill='black', back_color='white')

        buffer = BytesIO()
        img.save(buffer, 'PNG')
        filename = f'qr_{self.codigo_rastreo}.png'
        self.qr_code.save(filename, ContentFile(buffer.getvalue()), save=False)

    def save(self, *args, **kwargs):
        if self.estado == 'ENTREGADO' and not self.fecha_entrega:
            self.fecha_entrega = timezone.now()
        elif self.estado != 'ENTREGADO':
            self.fecha_entrega = None

        if not self.qr_code:
            try:
                self.generar_qr()
            except Exception as e:
                logger.error("Error generando QR para orden %s: %s", self.codigo_rastreo, e)

        estado_cambio = (self.pk is not None and self.estado != self._estado_inicial)
        presupuesto_cambio = (self.pk is not None and self.presupuesto_estado != self._presupuesto_estado_inicial)
        estado_previo = self._estado_inicial

        super().save(*args, **kwargs)

        # Actualizar memoria de estado
        self._estado_inicial = self.estado
        self._presupuesto_estado_inicial = self.presupuesto_estado

        # Notificaciones por email a clientes logueados
        if estado_cambio:
            try:
                from .emails import enviar_email_cambio_estado_reparacion
                enviar_email_cambio_estado_reparacion(self, estado_previo)
            except Exception as e:
                logger.error("Error al despachar email de cambio de estado en orden %s: %s", self.codigo_rastreo, e)

        if presupuesto_cambio and self.presupuesto_estado == 'PENDIENTE':
            try:
                from .emails import enviar_email_presupuesto_reparacion
                enviar_email_presupuesto_reparacion(self)
            except Exception as e:
                logger.error("Error al despachar email de presupuesto en orden %s: %s", self.codigo_rastreo, e)

    @property
    def email_notificacion(self):
        """Retorna el correo indicado en la orden o, en su defecto, el del usuario asociado."""
        email_directo = (self.cliente_email or '').strip().lower()
        if email_directo:
            return email_directo
        if self.usuario and self.usuario.email:
            return self.usuario.email.strip().lower()
        return ''

    def detalles_servicio_parsed(self):
        """Retorna el diccionario estructurado del servicio solicitado desde JSON."""
        try:
            data = json.loads(self.detalles_servicio_json) if self.detalles_servicio_json else {}
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, TypeError):
            logger.warning("Error parseando detalles_servicio_json en OrdenServicio %s", self.pk)
            return {}

    @property
    def enlace_whatsapp(self):
        """Genera enlace de WhatsApp con mensaje predefinido."""
        numero_limpio = ''.join(filter(str.isdigit, self.cliente_telefono))

        if not numero_limpio:
            return ''

        if numero_limpio.startswith('0'):
            numero_limpio = '58' + numero_limpio[1:]
        elif not numero_limpio.startswith('58'):
            numero_limpio = '58' + numero_limpio

        base_url = getattr(settings, 'SITE_BASE_URL', 'http://127.0.0.1:8000')
        mensaje = (
            f"¡Hola *{self.cliente_nombre}*! Tu equipo (*{self.equipo}*) "
            f"tiene una actualización registrada. "
            f"Consulta los detalles en: https://mp-tech-4x0a.onrender.com/rastrear?codigo={self.codigo_rastreo}"
        )
        mensaje_url = urllib.parse.quote(mensaje)
        return f"https://wa.me/{numero_limpio}?text={mensaje_url}"

    def __str__(self):
        return f"Orden {self.codigo_rastreo} - {self.cliente_nombre} ({self.equipo})"


class AvanceOrden(models.Model):
    orden = models.ForeignKey(
        OrdenServicio, related_name='avances', on_delete=models.CASCADE
    )
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    descripcion = models.TextField(help_text="Ej: Se finalizó el diagnóstico...")
    imagen = models.ImageField(upload_to='avances/', null=True, blank=True)

    class Meta:
        ordering = ['-fecha']
        verbose_name = "Avance de Orden"
        verbose_name_plural = "Avances de Órdenes"

    def save(self, *args, **kwargs):
        es_nuevo = self.pk is None
        if self.imagen:
            es_nueva = True
            if self.pk:
                try:
                    obj_previo = AvanceOrden.objects.get(pk=self.pk)
                    es_nueva = obj_previo.imagen != self.imagen
                except AvanceOrden.DoesNotExist:
                    es_nueva = True

            if es_nueva:
                imagen_optimizada = optimizar_imagen(self.imagen)
                if imagen_optimizada:
                    self.imagen = imagen_optimizada

        super().save(*args, **kwargs)

        if es_nuevo:
            try:
                from .emails import enviar_email_nuevo_avance_reparacion
                enviar_email_nuevo_avance_reparacion(self)
            except Exception as e:
                logger.error("Error al despachar email de nuevo avance en orden %s: %s", self.orden.codigo_rastreo, e)

    def __str__(self):
        return f"Avance del {self.fecha.strftime('%d/%m/%Y')} - Ticket {self.orden.codigo_rastreo}"


class LineaPresupuesto(models.Model):
    orden = models.ForeignKey(
        OrdenServicio, on_delete=models.CASCADE, related_name='lineas_presupuesto'
    )
    concepto = models.CharField(max_length=255, verbose_name="Repuesto o Concepto")
    monto = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Monto ($)")

    class Meta:
        verbose_name = "Línea de Presupuesto"
        verbose_name_plural = "Líneas de Presupuesto"

    def __str__(self):
        return f"{self.concepto} - ${self.monto}"


class UserProfile(models.Model):
    usuario = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='perfil'
    )
    telefono = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    direccion = models.TextField(blank=True, verbose_name="Dirección")
    nombre_completo = models.CharField(
        max_length=150, blank=True, verbose_name="Nombre completo"
    )

    def __str__(self):
        return f"Perfil de {self.usuario.email}"


class PedidoImportacion(models.Model):
    ESTADOS = [
        ('PENDIENTE', 'Pendiente'),
        ('CONFIRMADA', 'Confirmada'),
        ('EN_TRANSITO_EXTERIOR', 'En Tránsito Exterior'),
        ('EN_TRANSITO_VENEZUELA', 'En Tránsito a Venezuela'),
        ('LISTO_RETIRAR', 'Listo para Retirar'),
        ('ENTREGADO', 'Entregado'),
    ]

    usuario = models.ForeignKey(
        User, on_delete=models.CASCADE, verbose_name="Usuario",
        null=True, blank=True
    )
    cliente_nombre = models.CharField(max_length=150, blank=True, verbose_name="Nombre")
    cliente_telefono = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=25, choices=ESTADOS, default='PENDIENTE', db_index=True)
    total_usd = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_ves = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    productos_json = models.TextField(blank=True, verbose_name="Productos (JSON)")
    codigo_seguimiento = models.CharField(
        max_length=20, unique=True, default=generar_codigo_unico, editable=False
    )
    carrier_nombre = models.CharField(max_length=100, blank=True, verbose_name="Carrier / Courier")
    carrier_tracking = models.CharField(max_length=100, blank=True, verbose_name="N° de Seguimiento")
    nota = models.TextField(blank=True)
    tasa_confirmacion = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        verbose_name="Tasa Bs/$ al confirmar"
    )
    pago_inicial_usd = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name="Pago inicial (USD)"
    )
    pago_inicial_ves = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name="Pago inicial (Bs)"
    )
    saldo_pendiente_usd = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name="Saldo pendiente (USD)"
    )
    tasa_entrega = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        verbose_name="Tasa Bs/$ al entregar"
    )
    saldo_pendiente_ves = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        verbose_name="Saldo pendiente (Bs al entregar)"
    )

    class Meta:
        ordering = ['-fecha']
        verbose_name = "Pedido de Importación"
        verbose_name_plural = "Pedidos de Importación"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._estado_inicial = self.estado

    def productos_parsed(self):
        """Retorna la lista de productos parseada desde JSON."""
        try:
            return json.loads(self.productos_json) if self.productos_json else []
        except (json.JSONDecodeError, TypeError):
            logger.warning("Error parseando productos_json en PedidoImportacion %s", self.pk)
            return []

    @property
    def pago_inicial_usd_estimado(self):
        import decimal
        if self.pago_inicial_usd is not None:
            return self.pago_inicial_usd
        return self.total_usd / decimal.Decimal('2')

    @property
    def saldo_pendiente_usd_estimado(self):
        import decimal
        if self.saldo_pendiente_usd is not None:
            return self.saldo_pendiente_usd
        return self.total_usd / decimal.Decimal('2')

    def __str__(self):
        return f"Importación {self.codigo_seguimiento} - {self.cliente_nombre or self.usuario}"

    @property
    def saldo_pendiente_ves_actual(self):
        """Calcula el saldo pendiente en Bs a la tasa del momento si está listo para retirar."""
        import decimal
        if self.estado == 'LISTO_RETIRAR':
            try:
                tasa_actual = obtener_tasa_bcv_euro()
                if self.saldo_pendiente_usd:
                    return self.saldo_pendiente_usd * decimal.Decimal(str(tasa_actual))
            except Exception:
                pass
        if self.estado == 'ENTREGADO' and self.saldo_pendiente_ves:
            return self.saldo_pendiente_ves
        return None

    def save(self, *args, **kwargs):
        import decimal

        total_usd = decimal.Decimal(str(self.total_usd)) if self.total_usd is not None else decimal.Decimal('0')

        # Siempre calcular el pago inicial y el saldo en USD basado en el total (50/50)
        self.pago_inicial_usd = total_usd / decimal.Decimal('2')
        self.saldo_pendiente_usd = total_usd - self.pago_inicial_usd

        # 1. Congelar tasa de confirmación la primera vez que se guarda
        if not self.tasa_confirmacion:
            try:
                self.tasa_confirmacion = decimal.Decimal(str(obtener_tasa_bcv_euro()))
            except Exception:
                self.tasa_confirmacion = decimal.Decimal('1001.18')

        if self.tasa_confirmacion:
            self.total_ves = total_usd * self.tasa_confirmacion
            self.pago_inicial_ves = self.pago_inicial_usd * self.tasa_confirmacion

        # 2. Congelar tasa de entrega cuando llega a LISTO_RETIRAR o ENTREGADO
        if self.estado in ['LISTO_RETIRAR', 'ENTREGADO']:
            if not self.tasa_entrega:
                try:
                    self.tasa_entrega = decimal.Decimal(str(obtener_tasa_bcv_euro()))
                except Exception:
                    self.tasa_entrega = decimal.Decimal('1001.18')

        if self.tasa_entrega:
            self.saldo_pendiente_ves = self.saldo_pendiente_usd * self.tasa_entrega

        estado_cambio = (self.pk is not None and self.estado != self._estado_inicial)
        estado_previo = self._estado_inicial

        super().save(*args, **kwargs)

        self._estado_inicial = self.estado

        if estado_cambio:
            try:
                from .emails import enviar_email_cambio_estado_importacion
                enviar_email_cambio_estado_importacion(self, estado_previo)
            except Exception as e:
                logger.error("Error al despachar email de cambio de estado en importación %s: %s", self.codigo_seguimiento, e)


class PedidoCatalogo(models.Model):
    ESTADOS = [
        ('PENDIENTE', 'Pendiente'),
        ('ENTREGADO', 'Entregado'),
        ('CANCELADO', 'Cancelado / Rechazado'),
        ('CERRADA', 'Cerrada'),
    ]

    usuario = models.ForeignKey(
        User, on_delete=models.CASCADE, verbose_name="Usuario",
        null=True, blank=True
    )
    cliente_nombre = models.CharField(max_length=150, blank=True, verbose_name="Nombre")
    cliente_telefono = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='PENDIENTE', db_index=True)
    total_usd = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    productos_json = models.TextField(blank=True, verbose_name="Productos (JSON)")
    codigo_seguimiento = models.CharField(
        max_length=20, unique=True, default=generar_codigo_unico, editable=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._estado_inicial = self.estado

    class Meta:
        ordering = ['-fecha']
        verbose_name = "Pedido de Catálogo"
        verbose_name_plural = "Pedidos de Catálogo"

    def productos_parsed(self):
        """Retorna la lista de productos parseada desde JSON."""
        try:
            return json.loads(self.productos_json) if self.productos_json else []
        except (json.JSONDecodeError, TypeError):
            logger.warning("Error parseando productos_json en PedidoCatalogo %s", self.pk)
            return []

    def devolver_unidades_al_stock(self):
        """Devuelve las unidades reservadas en este pedido al stock de los productos."""
        productos = self.productos_parsed()
        for item in productos:
            try:
                prod_id = int(item.get('producto_id'))
                cantidad = int(item.get('cantidad', 1))
                prod = Producto.objects.filter(pk=prod_id).first()
                if prod:
                    estaba_agotado = prod.stock <= 0
                    prod.stock = prod.stock + cantidad
                    if estaba_agotado and prod.stock > 0:
                        prod.disponible = True
                    prod.save()
            except (ValueError, TypeError, KeyError) as e:
                logger.error("Error al devolver unidades al stock del producto %s: %s", item.get('producto_id'), e)

    def save(self, *args, **kwargs):
        restaurar_stock = False
        if self.pk:
            try:
                old_self = PedidoCatalogo.objects.get(pk=self.pk)
                if old_self.estado == 'PENDIENTE' and self.estado in ['CANCELADO', 'CERRADA']:
                    restaurar_stock = True
            except PedidoCatalogo.DoesNotExist:
                pass

        estado_cambio = (self.pk is not None and self.estado != self._estado_inicial)
        estado_previo = self._estado_inicial

        super().save(*args, **kwargs)

        self._estado_inicial = self.estado

        if restaurar_stock:
            self.devolver_unidades_al_stock()

        if estado_cambio:
            try:
                from .emails import enviar_email_cambio_estado_pedido_catalogo
                enviar_email_cambio_estado_pedido_catalogo(self, estado_previo)
            except Exception as e:
                logger.error("Error al despachar email de cambio de estado en pedido catálogo %s: %s", self.codigo_seguimiento, e)

    def __str__(self):
        return f"Pedido {self.codigo_seguimiento}"


# Signals para restaurar stock en eliminación (incluso masiva)
from django.db.models.signals import pre_delete
from django.dispatch import receiver

@receiver(pre_delete, sender=PedidoCatalogo)
def restaurar_stock_al_eliminar_pedido(sender, instance, **kwargs):
    """Devuelve las unidades reservadas del pedido pendiente al stock al ser eliminado (incluso en eliminación masiva)."""
    if instance.estado == 'PENDIENTE':
        instance.devolver_unidades_al_stock()


class Pago(models.Model):
    METODOS = [
        ('PAGO_MOVIL', 'Transferencia / Pago Móvil'),
        ('BINANCE', 'Binance Pay'),
        ('WALLY', 'Wally'),
        ('EFECTIVO', 'Divisas Efectivo'),
    ]

    ESTADOS = [
        ('PENDIENTE', 'Pendiente de Verificación'),
        ('VERIFICADO', 'Verificado'),
        ('RECHAZADO', 'Rechazado'),
    ]

    orden_servicio = models.ForeignKey(OrdenServicio, on_delete=models.CASCADE, null=True, blank=True, related_name='pagos', verbose_name="Orden de Servicio")
    pedido_importacion = models.ForeignKey(PedidoImportacion, on_delete=models.CASCADE, null=True, blank=True, related_name='pagos', verbose_name="Pedido de Importación")
    pedido_catalogo = models.ForeignKey(PedidoCatalogo, on_delete=models.CASCADE, null=True, blank=True, related_name='pagos', verbose_name="Pedido de Catálogo")
    
    monto_usd = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Monto (USD)")
    monto_ves = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, verbose_name="Monto (Bs)")
    
    metodo = models.CharField(max_length=20, choices=METODOS, verbose_name="Método de Pago", db_index=True)
    fecha_pago = models.DateField(null=True, blank=True, verbose_name="Fecha del Pago")
    referencia = models.CharField(max_length=100, blank=True, verbose_name="Referencia")
    
    concepto = models.CharField(max_length=150, verbose_name="Concepto")
    estado = models.CharField(max_length=20, choices=ESTADOS, default='PENDIENTE', verbose_name="Estado", db_index=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._estado_inicial = self.estado
    
    class Meta:
        ordering = ['-fecha_registro']
        verbose_name = "Pago"
        verbose_name_plural = "Pagos"

    def __str__(self):
        return f"Pago {self.pk} - {self.metodo} - ${self.monto_usd}"

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        old_estado = self._estado_inicial if not is_new else None

        super().save(*args, **kwargs)

        self._estado_inicial = self.estado

        # Automatización de estados al verificar pago
        if self.estado == 'VERIFICADO' and old_estado != 'VERIFICADO':
            try:
                from .emails import enviar_email_pago_verificado
                enviar_email_pago_verificado(self)
            except Exception as e:
                logger.error("Error al despachar email de pago verificado %s: %s", self.pk, e)

            if self.pedido_importacion:
                pi = self.pedido_importacion
                pagos_verificados = pi.pagos.filter(estado='VERIFICADO').aggregate(models.Sum('monto_usd'))['monto_usd__sum'] or 0
                if pi.estado == 'PENDIENTE' and pagos_verificados >= (pi.pago_inicial_usd or (pi.total_usd / 2)):
                    pi.estado = 'CONFIRMADA'
                    pi.save(update_fields=['estado'])
                elif pi.estado == 'LISTO_RETIRAR' and pagos_verificados >= pi.total_usd:
                    pi.estado = 'ENTREGADO'
                    pi.save(update_fields=['estado'])
            
            elif self.pedido_catalogo:
                pc = self.pedido_catalogo
                pagos_verificados = pc.pagos.filter(estado='VERIFICADO').aggregate(models.Sum('monto_usd'))['monto_usd__sum'] or 0
                if pc.estado == 'PENDIENTE' and pagos_verificados >= pc.total_usd:
                    pass
            
            elif self.orden_servicio:
                osv = self.orden_servicio
                pagos_verificados = osv.pagos.filter(estado='VERIFICADO').aggregate(models.Sum('monto_usd'))['monto_usd__sum'] or 0
                total_orden_usd = osv.lineas_presupuesto.aggregate(total=models.Sum('monto'))['total'] or 0
                if osv.estado == 'REPARADO' and pagos_verificados >= total_orden_usd:
                    osv.estado = 'ENTREGADO'
                    osv.save(update_fields=['estado'])


# =========================================================
# Señales para automatizar estados (Presupuesto)
# =========================================================
@receiver([post_save, post_delete], sender=LineaPresupuesto)
def actualizar_estado_presupuesto_orden(sender, instance, **kwargs):
    """
    Automatiza el cambio de estado del presupuesto a PENDIENTE 
    cuando se le agregan líneas de presupuesto a la orden y 
    a SIN_PRESUPUESTO si se eliminan todas.
    No interfiere si el cliente ya lo Aprobó o Rechazó.
    """
    if not hasattr(instance, 'orden'):
        return
        
    orden = instance.orden
    
    # Solo automatizamos si está en estados iniciales
    if orden.presupuesto_estado in ['SIN_PRESUPUESTO', 'PENDIENTE']:
        tiene_lineas = orden.lineas_presupuesto.exists()
        
        if tiene_lineas and orden.presupuesto_estado == 'SIN_PRESUPUESTO':
            orden.presupuesto_estado = 'PENDIENTE'
            orden.save()
        elif not tiene_lineas and orden.presupuesto_estado == 'PENDIENTE':
            orden.presupuesto_estado = 'SIN_PRESUPUESTO'
            orden.save()
