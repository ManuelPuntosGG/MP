import urllib.parse

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.contrib.admin import SimpleListFilter
from django.db import models, transaction
from django.db.models import Count, Q
from django.forms import Textarea
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from unfold.admin import ModelAdmin, StackedInline, TabularInline
from unfold.decorators import action, display
from unfold.enums import ActionVariant
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from .models import (
    AvanceOrden,
    Categoria,
    LineaPresupuesto,
    OrdenServicio,
    Pago,
    PedidoCatalogo,
    PedidoImportacion,
    Producto,
    UserProfile,
)


# ==============================================================================
# 🛠️ UTILIDADES COMPARTIDAS DEL ADMIN
# ==============================================================================
def _construir_enlace_whatsapp_simple(telefono: str, mensaje: str) -> str:
    """Normaliza un teléfono venezolano y genera un enlace wa.me seguro."""
    numero_limpio = ''.join(filter(str.isdigit, telefono or ''))
    if not numero_limpio:
        return ''
    if numero_limpio.startswith('0'):
        numero_limpio = '58' + numero_limpio[1:]
    elif not numero_limpio.startswith('58'):
        numero_limpio = '58' + numero_limpio
    return f"https://wa.me/{numero_limpio}?text={urllib.parse.quote(mensaje)}"


def _render_tabla_productos(items: list, es_importacion: bool = False):
    """Renderiza el JSON de productos de un pedido como tabla HTML segura y legible."""
    if not items:
        return format_html(
            '<span class="text-xs text-font-subtle-light dark:text-font-subtle-dark">'
            'Sin productos registrados.'
            '</span>'
        )

    if es_importacion:
        filas = format_html_join(
            '',
            '<tr>'
            '<td><strong>{}</strong><div class="text-xs opacity-70">{}</div></td>'
            '<td class="mp-num">{} lbs</td>'
            '<td class="mp-num">${}</td>'
            '</tr>',
            (
                (
                    item.get('tienda') or 'Tienda Web',
                    (item.get('url') or item.get('nombre') or '-')[:65],
                    item.get('peso', 1),
                    f"{float(item.get('precio', 0) or 0):.2f}",
                )
                for item in items
                if isinstance(item, dict)
            ),
        )
        return format_html(
            '<div class="mp-products-wrap">'
            '<table class="mp-products-table">'
            '<thead><tr><th>Tienda / Artículo</th><th>Peso Est.</th><th>Precio USD</th></tr></thead>'
            '<tbody>{}</tbody>'
            '</table></div>',
            filas,
        )

    filas = format_html_join(
        '',
        '<tr>'
        '<td><strong>{}</strong></td>'
        '<td class="mp-num">{}</td>'
        '<td class="mp-num">${}</td>'
        '<td class="mp-num"><strong>${}</strong></td>'
        '</tr>',
        (
            (
                item.get('nombre') or f"Producto #{item.get('producto_id', '?')}",
                int(item.get('cantidad', 1) or 1),
                f"{float(item.get('precio', 0) or 0):.2f}",
                f"{float(item.get('precio', 0) or 0) * int(item.get('cantidad', 1) or 1):.2f}",
            )
            for item in items
            if isinstance(item, dict)
        ),
    )
    return format_html(
        '<div class="mp-products-wrap">'
        '<table class="mp-products-table">'
        '<thead><tr><th>Producto</th><th>Cant.</th><th>Unitario</th><th>Subtotal</th></tr></thead>'
        '<tbody>{}</tbody>'
        '</table></div>',
        filas,
    )


# ==============================================================================
# 🎛️ FILTROS PERSONALIZADOS (ADAPTADOS A UNFOLD)
# ==============================================================================
class ReparacionesActivasFilter(SimpleListFilter):
    title = 'Filtro de Trabajo'
    parameter_name = 'filtro_taller'

    def lookups(self, request, model_admin):
        return (
            ('activas', 'Reparaciones Activas'),
            ('historial', 'Historial (Entregados / Cancelados)'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'activas':
            return queryset.exclude(estado__in=['ENTREGADO', 'CANCELADO'])
        if self.value() == 'historial':
            return queryset.filter(estado__in=['ENTREGADO', 'CANCELADO'])
        return queryset


class StockEstadoFilter(SimpleListFilter):
    title = 'Nivel de Stock'
    parameter_name = 'nivel_stock'

    def lookups(self, request, model_admin):
        return (
            ('con_stock', 'Con stock (> 3)'),
            ('stock_bajo', 'Stock bajo (1 – 3)'),
            ('agotados', 'Agotados (0)'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'con_stock':
            return queryset.filter(stock__gt=3)
        if self.value() == 'stock_bajo':
            return queryset.filter(stock__gt=0, stock__lte=3)
        if self.value() == 'agotados':
            return queryset.filter(stock__lte=0)
        return queryset


class RedesSyncFilter(SimpleListFilter):
    title = 'Sincronización Redes'
    parameter_name = 'estado_redes'

    def lookups(self, request, model_admin):
        return (
            ('con_error', 'Con error en IG o WhatsApp'),
            ('pendientes', 'Pendientes por publicar'),
            ('publicados', 'Publicados en IG y WhatsApp'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'con_error':
            return queryset.filter(
                Q(instagram_estado='ERROR') | Q(whatsapp_estado='ERROR')
            )
        if self.value() == 'pendientes':
            return queryset.filter(
                Q(instagram_estado__in=['NO_PUBLICADO', 'PENDIENTE'])
                | Q(whatsapp_estado__in=['NO_PUBLICADO', 'PENDIENTE'])
            )
        if self.value() == 'publicados':
            return queryset.filter(
                instagram_estado='PUBLICADO', whatsapp_estado='PUBLICADO'
            )
        return queryset


# ==============================================================================
# 1. CATEGORÍAS Y PRODUCTOS (TIENDA Y REDES)
# ==============================================================================
class CategoriaAdmin(ModelAdmin):
    list_display = ('nombre', 'descripcion', 'total_productos')
    search_fields = ('nombre', 'descripcion')
    list_per_page = 25

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_productos_count=Count('producto'))

    @display(description='Productos', ordering='_productos_count')
    def total_productos(self, obj):
        return obj._productos_count


class ProductoAdmin(ModelAdmin):
    list_display = (
        'miniatura',
        'nombre',
        'categoria',
        'precio',
        'stock',
        'disponible',
        'instagram_badge',
        'whatsapp_badge',
    )
    list_display_links = ('miniatura', 'nombre')
    list_filter = ('categoria', StockEstadoFilter, RedesSyncFilter, 'disponible')
    search_fields = ('nombre', 'descripcion', 'instagram_media_id', 'whatsapp_catalog_item_id')
    list_editable = ('precio', 'stock', 'disponible')
    list_select_related = ('categoria',)
    list_per_page = 25
    warn_unsaved_form = True
    compressed_fields = True
    readonly_fields = (
        'vista_previa',
        'instagram_estado',
        'instagram_media_id',
        'instagram_publicado_en',
        'instagram_error',
        'whatsapp_estado',
        'whatsapp_catalog_item_id',
        'whatsapp_sincronizado_en',
        'whatsapp_error',
    )

    fieldsets = (
        ('Imagen del Producto (Lectura Automática con IA)', {
            'fields': ('imagen', 'vista_previa'),
        }),
        ('Datos del Producto', {
            'fields': (
                ('nombre', 'categoria'),
                ('precio', 'stock', 'disponible'),
                'descripcion',
            ),
        }),
        ('Publicación Paralela (Instagram y WhatsApp Business)', {
            'fields': (
                ('publicar_en_instagram', 'publicar_en_whatsapp'),
                'caption_instagram',
            ),
        }),
        ('Estado de Sincronización en Redes', {
            'fields': (
                ('instagram_estado', 'instagram_media_id', 'instagram_publicado_en'),
                'instagram_error',
                ('whatsapp_estado', 'whatsapp_catalog_item_id', 'whatsapp_sincronizado_en'),
                'whatsapp_error',
            ),
            'classes': ('collapse',),
        }),
    )

    class Media:
        js = ('inventario/js/producto_ai_autofill.js',)

    @display(description='Foto')
    def miniatura(self, obj):
        if obj.imagen:
            return format_html(
                '<img src="{}" alt="{}" style="width: 40px; height: 40px; object-fit: cover; border-radius: 8px;" />',
                obj.imagen.url,
                obj.nombre,
            )
        return '-'

    @display(description='Vista previa actual')
    def vista_previa(self, obj):
        if obj and obj.imagen:
            return format_html(
                '<a href="{0}" target="_blank" rel="noopener noreferrer">'
                '<img src="{0}" alt="{1}" style="max-width: 220px; max-height: 220px; border-radius: 10px;" />'
                '</a>',
                obj.imagen.url,
                obj.nombre,
            )
        return 'Sin imagen guardada aún.'

    @display(
        description='Instagram',
        label={
            'PUBLICADO': 'success',
            'PENDIENTE': 'warning',
            'ERROR': 'danger',
            'NO_PUBLICADO': 'info',
        },
    )
    def instagram_badge(self, obj):
        return obj.instagram_estado, obj.get_instagram_estado_display()

    @display(
        description='WhatsApp',
        label={
            'PUBLICADO': 'success',
            'PENDIENTE': 'warning',
            'ERROR': 'danger',
            'NO_PUBLICADO': 'info',
        },
    )
    def whatsapp_badge(self, obj):
        return obj.whatsapp_estado, obj.get_whatsapp_estado_display()

    def _encolar_publicacion(self, obj, publicar_ig=False, publicar_wa=False):
        from .services.meta_publisher import despachar_publicacion_paralela

        updates = {}
        if publicar_ig:
            updates['instagram_estado'] = 'PENDIENTE'
            updates['instagram_error'] = ''
        if publicar_wa:
            updates['whatsapp_estado'] = 'PENDIENTE'
            updates['whatsapp_error'] = ''

        if not updates:
            return

        Producto.objects.filter(pk=obj.pk).update(**updates)
        prod_id = obj.pk
        transaction.on_commit(
            lambda: despachar_publicacion_paralela(
                prod_id,
                publicar_ig=publicar_ig,
                publicar_wa=publicar_wa,
            )
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)

        debe_ig = bool(obj.publicar_en_instagram and obj.imagen and not obj.instagram_media_id)
        wa_ya_despachado = getattr(obj, '_wa_sync_dispatched', False)
        debe_wa = bool(
            obj.publicar_en_whatsapp
            and obj.imagen
            and not wa_ya_despachado
            and (not change or obj.whatsapp_estado in ('NO_PUBLICADO', 'ERROR'))
        )

        if debe_ig or debe_wa:
            self._encolar_publicacion(obj, publicar_ig=debe_ig, publicar_wa=debe_wa)
            canales = []
            if debe_ig:
                canales.append('Instagram')
            if debe_wa:
                canales.append('Catálogo de WhatsApp Business')
            self.message_user(
                request,
                f"Publicación en paralelo iniciada para '{obj.nombre}' en: {', '.join(canales)}.",
                level=messages.INFO,
            )
        elif (obj.publicar_en_instagram or obj.publicar_en_whatsapp) and not obj.imagen:
            self.message_user(
                request,
                "El producto se guardó sin imagen, por lo que no se publicó en Instagram ni WhatsApp.",
                level=messages.WARNING,
            )

    @action(description='Publicar / Sincronizar en Instagram + WhatsApp')
    def publicar_en_redes(self, request, queryset):
        contador = 0
        for prod in queryset:
            if not prod.imagen:
                continue
            debe_ig = not bool(prod.instagram_media_id)
            self._encolar_publicacion(prod, publicar_ig=debe_ig, publicar_wa=True)
            contador += 1
        self.message_user(
            request,
            f"Se encoló la publicación paralela para {contador} producto(s) con imagen.",
        )

    @action(description='Publicar / Reintentar solo en Instagram')
    def publicar_solo_instagram(self, request, queryset):
        contador = 0
        for prod in queryset:
            if not prod.imagen or prod.instagram_media_id:
                continue
            self._encolar_publicacion(prod, publicar_ig=True, publicar_wa=False)
            contador += 1
        self.message_user(
            request,
            f"Se encoló la publicación en Instagram para {contador} producto(s) pendientes.",
        )

    @action(description='Sincronizar solo con Catálogo de WhatsApp')
    def sincronizar_solo_whatsapp(self, request, queryset):
        contador = 0
        for prod in queryset:
            if not prod.imagen:
                continue
            self._encolar_publicacion(prod, publicar_ig=False, publicar_wa=True)
            contador += 1
        self.message_user(
            request,
            f"Se encoló la sincronización con Catálogo de WhatsApp para {contador} producto(s).",
        )

    @action(description='Publicar en Instagram', icon='photo_camera', variant=ActionVariant.PRIMARY)
    def publicar_instagram_detalle(self, request, object_id):
        prod = get_object_or_404(Producto, pk=object_id)
        if not prod.imagen:
            self.message_user(request, "Sube una imagen primero para publicar en Instagram.", level=messages.WARNING)
        elif prod.instagram_media_id:
            self.message_user(request, "Este producto ya está publicado en Instagram.", level=messages.INFO)
        else:
            self._encolar_publicacion(prod, publicar_ig=True, publicar_wa=False)
            self.message_user(request, f"Publicación en Instagram iniciada para '{prod.nombre}'.", level=messages.SUCCESS)
        return redirect(reverse('admin:inventario_producto_change', args=[object_id]))

    @action(description='Sincronizar WhatsApp', icon='sync', variant=ActionVariant.DEFAULT)
    def sincronizar_whatsapp_detalle(self, request, object_id):
        prod = get_object_or_404(Producto, pk=object_id)
        if not prod.imagen:
            self.message_user(request, "Sube una imagen primero para sincronizar con WhatsApp.", level=messages.WARNING)
        else:
            self._encolar_publicacion(prod, publicar_ig=False, publicar_wa=True)
            self.message_user(request, f"Sincronización con WhatsApp iniciada para '{prod.nombre}'.", level=messages.SUCCESS)
        return redirect(reverse('admin:inventario_producto_change', args=[object_id]))

    actions = [publicar_en_redes, publicar_solo_instagram, sincronizar_solo_whatsapp]
    actions_detail = ['publicar_instagram_detalle', 'sincronizar_whatsapp_detalle']


# ==============================================================================
# 2. INLINES OPTIMIZADOS CON ESTILO UNFOLD
# ==============================================================================
class AvanceOrdenInline(TabularInline):
    """Bitácora de avances de reparación."""
    model = AvanceOrden
    extra = 0
    fields = ('descripcion', 'imagen', 'mostrar_imagen')
    readonly_fields = ('mostrar_imagen',)

    formfield_overrides = {
        models.TextField: {
            'widget': Textarea(attrs={'rows': 2, 'cols': 35})
        },
    }

    @display(description='Vista')
    def mostrar_imagen(self, obj):
        if obj.imagen:
            return format_html(
                '<a href="{0}" target="_blank" rel="noopener noreferrer">'
                '<img src="{0}" alt="Avance" style="width: 40px; height: 40px; object-fit: cover; border-radius: 8px;" />'
                '</a>',
                obj.imagen.url,
            )
        return '-'


class LineaPresupuestoInline(TabularInline):
    """Repuestos, conceptos y montos manuales."""
    model = LineaPresupuesto
    extra = 0


class PagoInline(TabularInline):
    """Pagos anclados a una orden o pedido."""
    model = Pago
    extra = 0
    readonly_fields = ('fecha_registro',)
    fields = ('estado', 'metodo', 'monto_usd', 'fecha_pago', 'referencia', 'concepto', 'fecha_registro')


class UserProfileInline(StackedInline):
    """Datos de contacto y dirección integrados dentro de Usuarios."""
    model = UserProfile
    can_delete = False
    max_num = 1
    verbose_name = 'Perfil de Cliente'
    verbose_name_plural = 'Perfil de Cliente'
    fields = ('nombre_completo', 'telefono', 'direccion')


# ==============================================================================
# 3. TALLER TÉCNICO (ÓRDENES DE SERVICIO)
# ==============================================================================
class OrdenServicioAdmin(ModelAdmin):
    list_display = (
        'codigo_rastreo',
        'tipo_servicio_badge',
        'cliente_nombre',
        'equipo',
        'costo_estimado_usd',
        'estado_badge',
        'presupuesto_badge',
        'fecha_ingreso',
        'notificar_cliente',
        'imprimir_ticket_link',
    )
    list_filter = (ReparacionesActivasFilter, 'tipo_servicio', 'estado', 'presupuesto_estado', 'fecha_ingreso')
    search_fields = ('codigo_rastreo', 'cliente_nombre', 'cliente_email', 'cliente_telefono', 'equipo')
    list_select_related = ('usuario',)
    list_per_page = 25
    ordering = ('-fecha_ingreso',)
    warn_unsaved_form = True
    compressed_fields = True

    inlines = [AvanceOrdenInline, LineaPresupuestoInline, PagoInline]
    readonly_fields = ('codigo_rastreo', 'fecha_ingreso', 'qr_code', 'presupuesto_estado', 'resumen_servicio')

    fieldsets = (
        ('Datos del Cliente y Servicio', {
            'fields': (
                ('cliente_nombre', 'cliente_telefono', 'cliente_email'),
                ('codigo_rastreo', 'tipo_servicio', 'costo_estimado_usd'),
                'equipo',
                'resumen_servicio',
                'falla_reportada',
            ),
        }),
        ('Control de Estado', {
            'fields': (
                ('estado', 'presupuesto_estado'),
            ),
        }),
        ('Fechas y Sistema', {
            'fields': (
                ('fecha_ingreso', 'fecha_entrega'),
                'detalles_servicio_json',
                'qr_code',
            ),
            'classes': ('collapse',),
        }),
    )

    @display(
        description='Servicio',
        label={
            'DIAGNOSTICO': 'info',
            'MANTENIMIENTO': 'success',
            'SOFTWARE': 'warning',
            'ARMADO': 'info',
            'UPGRADE': 'info',
        },
    )
    def tipo_servicio_badge(self, obj):
        return obj.tipo_servicio, obj.get_tipo_servicio_display()

    @display(description='Resumen del Servicio Solicitado')
    def resumen_servicio(self, obj):
        detalles = obj.detalles_servicio_parsed()
        if not detalles:
            return format_html(
                '<span class="text-xs text-font-subtle-light dark:text-font-subtle-dark">'
                'Solicitud estándar ({})'
                '</span>',
                obj.get_tipo_servicio_display(),
            )

        etiquetas = {
            'modalidad': 'Modalidad',
            'rango_referencial': 'Tarifa referencial',
            'tipo_equipo': 'Tipo de equipo',
            'modelo_detalle': 'Modelo indicado',
            'nota_sobrecargos': 'Nota de sobrecargos',
            'requiere_respaldo': 'Requiere respaldo',
            'tarifa_respaldo': 'Tarifa de respaldo',
            'acepta_politica_datos': 'Política de datos aceptada',
            'politica_aceptada_en': 'Fecha aceptación política',
            'tipo_pc': 'Tipo de PC',
            'presupuesto_sugerido': 'Presupuesto sugerido',
            'descripcion_uso': 'Uso final / Notas',
            'subtotal_componentes': 'Subtotal componentes (USD)',
            'minimo_aplicado': 'Mínimo $5 aplicado',
        }
        pares = []
        for k, v in detalles.items():
            if v in (None, '', []):
                continue
            if k == 'componentes' and isinstance(v, list):
                texto_comp = ', '.join(
                    f"{c.get('nombre')} (${float(c.get('precio', 0)):.2f})"
                    for c in v if isinstance(c, dict)
                )
                pares.append(('Componentes a instalar', texto_comp))
            elif k == 'tipo_equipo_code':
                continue
            else:
                val_str = 'Sí' if v is True else ('No' if v is False else str(v))
                pares.append((etiquetas.get(k, k), val_str))

        if not pares:
            return '-'

        filas = format_html_join(
            '',
            '<tr><td style="width: 38%;"><strong>{}</strong></td><td>{}</td></tr>',
            pares,
        )
        return format_html(
            '<div class="mp-products-wrap">'
            '<table class="mp-products-table"><tbody>{}</tbody></table>'
            '</div>',
            filas,
        )

    @display(
        description='Estado',
        label={
            'ENTREGADO': 'success',
            'REPARADO': 'success',
            'ESPERANDO': 'warning',
            'REPUESTOS': 'warning',
            'CANCELADO': 'danger',
            'RECIBIDO': 'info',
            'DIAGNOSTICO': 'info',
        },
    )
    def estado_badge(self, obj):
        return obj.estado, obj.get_estado_display()

    @display(
        description='Presupuesto',
        label={
            'APROBADO': 'success',
            'PENDIENTE': 'warning',
            'RECHAZADO': 'danger',
            'SIN_PRESUPUESTO': 'info',
        },
    )
    def presupuesto_badge(self, obj):
        return obj.presupuesto_estado, obj.get_presupuesto_estado_display()

    @action(description='Marcar seleccionados como REPARADOS')
    def marcar_reparados(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.estado = 'REPARADO'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} órdenes actualizadas a REPARADO y notificaciones despachadas.")

    @action(description='Marcar seleccionados como ENTREGADOS')
    def marcar_entregados(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.estado = 'ENTREGADO'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} órdenes actualizadas a ENTREGADO y notificaciones despachadas.")

    @action(description='Revertir Presupuesto a PENDIENTE')
    def revertir_presupuesto(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.presupuesto_estado = 'PENDIENTE'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} presupuestos revertidos a PENDIENTE por aprobar.")

    @action(description='Imprimir Ticket', icon='print', variant=ActionVariant.PRIMARY)
    def abrir_ticket_detalle(self, request, object_id):
        return redirect(reverse('inventario:imprimir_ticket', args=[object_id]))

    @action(description='Avisar por WhatsApp', icon='chat', variant=ActionVariant.DEFAULT)
    def avisar_whatsapp_detalle(self, request, object_id):
        orden = get_object_or_404(OrdenServicio, pk=object_id)
        if not orden.enlace_whatsapp:
            self.message_user(request, "Esta orden no tiene teléfono válido para WhatsApp.", level=messages.WARNING)
            return redirect(reverse('admin:inventario_ordenservicio_change', args=[object_id]))
        return redirect(orden.enlace_whatsapp)

    actions = [marcar_reparados, marcar_entregados, revertir_presupuesto]
    actions_detail = ['abrir_ticket_detalle', 'avisar_whatsapp_detalle']

    @display(description='Aviso')
    def notificar_cliente(self, obj):
        url = obj.enlace_whatsapp
        if not url:
            return '-'
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" '
            'aria-label="Enviar aviso de WhatsApp a {}" '
            'class="mp-action-pill mp-action-pill--whatsapp">WhatsApp</a>',
            url,
            obj.cliente_nombre,
        )

    @display(description='Imprimir')
    def imprimir_ticket_link(self, obj):
        url = reverse('inventario:imprimir_ticket', args=[obj.pk])
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" '
            'aria-label="Imprimir ticket de orden {}" '
            'class="mp-action-pill mp-action-pill--ticket">Ticket</a>',
            url,
            obj.codigo_rastreo,
        )


# ==============================================================================
# 4. IMPORTACIONES, PEDIDOS DE CATÁLOGO Y PAGOS
# ==============================================================================
class PedidoImportacionAdmin(ModelAdmin):
    list_display = (
        'codigo_seguimiento',
        'cliente_nombre',
        'total_usd',
        'pago_inicial_usd',
        'saldo_pendiente_usd',
        'estado_badge',
        'fecha',
        'notificar_cliente',
    )
    list_filter = ('estado', 'fecha')
    search_fields = ('codigo_seguimiento', 'cliente_nombre', 'cliente_telefono', 'carrier_tracking')
    list_select_related = ('usuario',)
    list_per_page = 25
    warn_unsaved_form = True
    compressed_fields = True
    readonly_fields = (
        'codigo_seguimiento',
        'fecha',
        'resumen_productos',
        'total_ves',
        'tasa_confirmacion',
        'pago_inicial_usd',
        'pago_inicial_ves',
        'tasa_entrega',
        'saldo_pendiente_usd',
        'saldo_pendiente_ves',
    )
    fieldsets = (
        ('Información del Cliente', {'fields': (('usuario', 'cliente_nombre', 'cliente_telefono'),)}),
        ('Detalles del Pedido', {'fields': (('estado', 'total_usd', 'total_ves'), 'resumen_productos', 'nota')}),
        ('Pago 50/50', {
            'fields': (
                ('tasa_confirmacion', 'pago_inicial_usd', 'pago_inicial_ves'),
                ('tasa_entrega', 'saldo_pendiente_usd', 'saldo_pendiente_ves'),
            ),
        }),
        ('Seguimiento', {'fields': (('carrier_nombre', 'carrier_tracking'), ('codigo_seguimiento', 'fecha'))}),
        ('Datos Técnicos (JSON)', {'fields': ('productos_json',), 'classes': ('collapse',)}),
    )
    inlines = [PagoInline]

    @display(
        description='Estado',
        label={
            'ENTREGADO': 'success',
            'LISTO_RETIRAR': 'success',
            'CONFIRMADA': 'success',
            'PENDIENTE': 'warning',
            'EN_TRANSITO_EXTERIOR': 'info',
            'EN_TRANSITO_VENEZUELA': 'info',
        },
    )
    def estado_badge(self, obj):
        return obj.estado, obj.get_estado_display()

    @display(description='Artículos solicitados')
    def resumen_productos(self, obj):
        return _render_tabla_productos(obj.productos_parsed(), es_importacion=True)

    @display(description='Contacto')
    def notificar_cliente(self, obj):
        mensaje = (
            f"¡Hola {obj.cliente_nombre or 'cliente'}! Tu importación MP Tech "
            f"#{obj.codigo_seguimiento} se encuentra en estado: {obj.get_estado_display()}."
        )
        url = _construir_enlace_whatsapp_simple(obj.cliente_telefono, mensaje)
        if not url:
            return '-'
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" '
            'aria-label="Contactar por WhatsApp a {}" '
            'class="mp-action-pill mp-action-pill--whatsapp">WhatsApp</a>',
            url,
            obj.cliente_nombre or obj.codigo_seguimiento,
        )


class PedidoCatalogoAdmin(ModelAdmin):
    list_display = (
        'codigo_seguimiento',
        'cliente_nombre',
        'total_usd',
        'estado_badge',
        'fecha',
        'notificar_cliente',
    )
    list_filter = ('estado', 'fecha')
    search_fields = ('codigo_seguimiento', 'cliente_nombre', 'cliente_telefono')
    list_select_related = ('usuario',)
    list_per_page = 25
    compressed_fields = True
    readonly_fields = ('codigo_seguimiento', 'fecha', 'resumen_productos')
    fieldsets = (
        ('Información del Cliente', {'fields': (('usuario', 'cliente_nombre', 'cliente_telefono'),)}),
        ('Detalles del Pedido', {'fields': (('estado', 'total_usd'), 'resumen_productos')}),
        ('Seguimiento', {'fields': (('codigo_seguimiento', 'fecha'),)}),
        ('Datos Técnicos (JSON)', {'fields': ('productos_json',), 'classes': ('collapse',)}),
    )
    inlines = [PagoInline]
    actions = ['cancelar_pedidos']

    @display(
        description='Estado',
        label={
            'ENTREGADO': 'success',
            'PENDIENTE': 'warning',
            'CANCELADO': 'danger',
            'CERRADA': 'info',
        },
    )
    def estado_badge(self, obj):
        return obj.estado, obj.get_estado_display()

    @display(description='Resumen de productos')
    def resumen_productos(self, obj):
        return _render_tabla_productos(obj.productos_parsed(), es_importacion=False)

    @display(description='Contacto')
    def notificar_cliente(self, obj):
        mensaje = (
            f"¡Hola {obj.cliente_nombre or 'cliente'}! Respecto a tu pedido MP Tech "
            f"#{obj.codigo_seguimiento} (${obj.total_usd:.2f})..."
        )
        url = _construir_enlace_whatsapp_simple(obj.cliente_telefono, mensaje)
        if not url:
            return '-'
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" '
            'aria-label="Contactar por WhatsApp a {}" '
            'class="mp-action-pill mp-action-pill--whatsapp">WhatsApp</a>',
            url,
            obj.cliente_nombre or obj.codigo_seguimiento,
        )

    @action(description='Cancelar pedidos seleccionados (Restaurando stock)')
    def cancelar_pedidos(self, request, queryset):
        pedidos_pendientes = queryset.filter(estado='PENDIENTE')
        contador = 0
        for pedido in pedidos_pendientes:
            pedido.estado = 'CANCELADO'
            pedido.save()
            contador += 1
        self.message_user(
            request,
            f"Se han cancelado {contador} pedidos y se ha restaurado su stock con éxito.",
        )


class PagoAdmin(ModelAdmin):
    list_display = ('id', 'metodo', 'monto_usd', 'estado_badge', 'fecha_pago', 'referencia', 'get_orden')
    list_filter = ('estado', 'metodo', 'fecha_pago')
    search_fields = (
        'referencia',
        'concepto',
        'orden_servicio__codigo_rastreo',
        'pedido_importacion__codigo_seguimiento',
        'pedido_catalogo__codigo_seguimiento',
    )
    list_select_related = ('orden_servicio', 'pedido_importacion', 'pedido_catalogo')
    list_per_page = 25
    compressed_fields = True
    actions = ['verificar_pagos']
    actions_detail = ['verificar_pago_detalle']

    @display(
        description='Estado',
        label={
            'VERIFICADO': 'success',
            'PENDIENTE': 'warning',
            'RECHAZADO': 'danger',
        },
    )
    def estado_badge(self, obj):
        return obj.estado, obj.get_estado_display()

    @action(description='Verificar Pagos Seleccionados')
    def verificar_pagos(self, request, queryset):
        pagos_pendientes = queryset.filter(estado='PENDIENTE')
        contador = 0
        for pago in pagos_pendientes:
            pago.estado = 'VERIFICADO'
            pago.save()
            contador += 1
        self.message_user(
            request,
            f"Se han verificado {contador} pagos y actualizado las órdenes correspondientes.",
        )

    @action(description='Verificar este pago', icon='check_circle', variant=ActionVariant.PRIMARY)
    def verificar_pago_detalle(self, request, object_id):
        pago = get_object_or_404(Pago, pk=object_id)
        if pago.estado == 'VERIFICADO':
            self.message_user(request, "Este pago ya se encuentra verificado.", level=messages.INFO)
        else:
            pago.estado = 'VERIFICADO'
            pago.save()
            self.message_user(request, f"Pago #{pago.pk} verificado con éxito.", level=messages.SUCCESS)
        return redirect(reverse('admin:inventario_pago_change', args=[object_id]))

    @display(description='Orden / Pedido')
    def get_orden(self, obj):
        if obj.orden_servicio_id:
            url = reverse('admin:inventario_ordenservicio_change', args=[obj.orden_servicio_id])
            return format_html(
                '<a href="{}" class="font-medium text-primary-600 hover:underline dark:text-primary-400">Servicio #{}</a>',
                url,
                obj.orden_servicio.codigo_rastreo,
            )
        if obj.pedido_importacion_id:
            url = reverse('admin:inventario_pedidoimportacion_change', args=[obj.pedido_importacion_id])
            return format_html(
                '<a href="{}" class="font-medium text-primary-600 hover:underline dark:text-primary-400">Importación #{}</a>',
                url,
                obj.pedido_importacion.codigo_seguimiento,
            )
        if obj.pedido_catalogo_id:
            url = reverse('admin:inventario_pedidocatalogo_change', args=[obj.pedido_catalogo_id])
            return format_html(
                '<a href="{}" class="font-medium text-primary-600 hover:underline dark:text-primary-400">Catálogo #{}</a>',
                url,
                obj.pedido_catalogo.codigo_seguimiento,
            )
        return '-'


# ==============================================================================
# 5. CLIENTES Y ACCESOS (USUARIOS + PERFIL INTEGRADO CON ESTILO UNFOLD)
# ==============================================================================
class CustomUserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    inlines = [UserProfileInline]
    list_display = ('email', 'get_nombre_completo', 'get_telefono', 'is_staff', 'is_active', 'date_joined')
    list_filter = ('is_staff', 'is_active', 'date_joined')
    search_fields = ('email', 'username', 'first_name', 'last_name', 'perfil__nombre_completo', 'perfil__telefono')
    list_select_related = ('perfil',)
    list_per_page = 25
    ordering = ('-date_joined',)

    @display(description='Nombre completo')
    def get_nombre_completo(self, obj):
        perfil = getattr(obj, 'perfil', None)
        if perfil and perfil.nombre_completo:
            return perfil.nombre_completo
        return obj.get_full_name() or obj.username

    @display(description='Teléfono')
    def get_telefono(self, obj):
        perfil = getattr(obj, 'perfil', None)
        return perfil.telefono if perfil and perfil.telefono else '-'


# ==============================================================================
# 6. REGISTRO DE MODELOS Y PERSONALIZACIÓN DEL PANEL
# ==============================================================================
admin.site.unregister(Group)
admin.site.unregister(User)

admin.site.register(User, CustomUserAdmin)
admin.site.register(Categoria, CategoriaAdmin)
admin.site.register(Producto, ProductoAdmin)
admin.site.register(OrdenServicio, OrdenServicioAdmin)
admin.site.register(PedidoImportacion, PedidoImportacionAdmin)
admin.site.register(PedidoCatalogo, PedidoCatalogoAdmin)
admin.site.register(Pago, PagoAdmin)

admin.site.site_header = "MP Tech"
admin.site.site_title = "MP Tech Admin"
admin.site.index_title = "Centro de Operaciones"
