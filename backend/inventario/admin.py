import decimal
from django.contrib import admin, messages
from django.db import models, transaction
from django.utils.html import format_html 
from django.urls import reverse 
from django.forms import Textarea 
from django.contrib.auth.models import Group 

# SimpleListFilter se importa desde django.contrib.admin
from django.contrib.admin import SimpleListFilter 
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action

# Importación de tus modelos locales
from .models import Producto, OrdenServicio, AvanceOrden, Categoria, LineaPresupuesto, PedidoImportacion, PedidoCatalogo, UserProfile, Pago


# =========================================================
# 🎛️ FILTRO PERSONALIZADO ADAPTADO A UNFOLD
# =========================================================
class ReparacionesActivasFilter(SimpleListFilter):
    title = 'Filtro de Trabajo'
    parameter_name = 'filtro_taller'

    def lookups(self, request, model_admin):
        return (
            ('activas', '🔧 Reparaciones Activas'),
            ('historial', '✅ Historial (Entregados/Cancelados)'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'activas':
            return queryset.exclude(estado__in=['ENTREGADO', 'CANCELADO'])
        if self.value() == 'historial':
            return queryset.filter(estado__in=['ENTREGADO', 'CANCELADO'])
        return queryset


# =========================================================
# 1. Configuración de Categorías y Productos
# =========================================================
class CategoriaAdmin(ModelAdmin):
    list_display = ('nombre', 'descripcion')
    search_fields = ('nombre',)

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
    list_filter = ('categoria', 'disponible', 'instagram_estado', 'whatsapp_estado')
    search_fields = ('nombre', 'descripcion', 'instagram_media_id', 'whatsapp_catalog_item_id')
    list_editable = ('precio', 'stock', 'disponible')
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
        ('📸 Imagen del Producto (Lectura Automática con IA)', {
            'fields': ('imagen', 'vista_previa'),
        }),
        ('📦 Datos del Producto', {
            'fields': (
                ('nombre', 'categoria'),
                ('precio', 'stock', 'disponible'),
                'descripcion',
            ),
        }),
        ('🚀 Publicación Paralela (Instagram y WhatsApp Business)', {
            'fields': (
                ('publicar_en_instagram', 'publicar_en_whatsapp'),
                'caption_instagram',
            ),
        }),
        ('📊 Estado de Sincronización en Redes', {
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
        css = {
            'all': ('inventario/css/custom_admin.css',),
        }
        js = ('inventario/js/producto_ai_autofill.js',)

    def _render_social_badge(self, estado, etiqueta):
        color = 'info'
        if estado == 'PUBLICADO':
            color = 'success'
        elif estado == 'PENDIENTE':
            color = 'pending'
        elif estado == 'ERROR':
            color = 'danger'
        return format_html('<span class="badge badge-{}">{}</span>', color, etiqueta)

    @admin.display(description='Foto')
    def miniatura(self, obj):
        if obj.imagen:
            return format_html(
                '<img src="{}" style="width: 42px; height: 42px; object-fit: cover; border-radius: 8px; border: 1px solid #27272a;" />',
                obj.imagen.url,
            )
        return '-'

    @admin.display(description='Vista previa actual')
    def vista_previa(self, obj):
        if obj and obj.imagen:
            return format_html(
                '<a href="{0}" target="_blank"><img src="{0}" style="max-width: 220px; max-height: 220px; border-radius: 10px; border: 1px solid #27272a;" /></a>',
                obj.imagen.url,
            )
        return 'Sin imagen guardada aún.'

    @admin.display(description='Instagram')
    def instagram_badge(self, obj):
        return self._render_social_badge(obj.instagram_estado, obj.get_instagram_estado_display())

    @admin.display(description='WhatsApp')
    def whatsapp_badge(self, obj):
        return self._render_social_badge(obj.whatsapp_estado, obj.get_whatsapp_estado_display())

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
        # Si Producto.save() ya despachó resync de WhatsApp por cambio de campos, no duplicar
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
                f"🚀 Publicación en paralelo iniciada para '{obj.nombre}' en: {', '.join(canales)}.",
                level=messages.INFO,
            )
        elif (obj.publicar_en_instagram or obj.publicar_en_whatsapp) and not obj.imagen:
            self.message_user(
                request,
                "⚠️ El producto se guardó sin imagen, por lo que no se publicó en Instagram ni WhatsApp.",
                level=messages.WARNING,
            )

    @action(description='🚀 Publicar / Sincronizar en Instagram + WhatsApp')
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
            f"🚀 Se encoló la publicación paralela para {contador} producto(s) con imagen.",
        )

    @action(description='📸 Publicar / Reintentar solo en Instagram')
    def publicar_solo_instagram(self, request, queryset):
        contador = 0
        for prod in queryset:
            if not prod.imagen or prod.instagram_media_id:
                continue
            self._encolar_publicacion(prod, publicar_ig=True, publicar_wa=False)
            contador += 1
        self.message_user(
            request,
            f"📸 Se encoló la publicación en Instagram para {contador} producto(s) pendientes.",
        )

    @action(description='💬 Sincronizar solo con Catálogo de WhatsApp')
    def sincronizar_solo_whatsapp(self, request, queryset):
        contador = 0
        for prod in queryset:
            if not prod.imagen:
                continue
            self._encolar_publicacion(prod, publicar_ig=False, publicar_wa=True)
            contador += 1
        self.message_user(
            request,
            f"💬 Se encoló la sincronización con Catálogo de WhatsApp para {contador} producto(s).",
        )

    actions = [publicar_en_redes, publicar_solo_instagram, sincronizar_solo_whatsapp]


# =========================================================
# 2. Inlines Optimizados con Estilo Unfold
# =========================================================
class AvanceOrdenInline(TabularInline):
    """Permite gestionar la bitácora de avances de reparación"""
    model = AvanceOrden
    extra = 0 
    fields = ('descripcion', 'imagen', 'mostrar_imagen')
    readonly_fields = ('mostrar_imagen',)
    
    formfield_overrides = {
        models.TextField: {'widget': Textarea(attrs={'rows': 2, 'cols': 35, 'style': 'resize:none; font-size: 0.9rem; border-radius: 6px;'})},
    }

    def mostrar_imagen(self, obj):
        if obj.imagen:
            return format_html(
                '<a href="{0}" target="_blank">'
                '<img src="{0}" style="width: 40px; height: 40px; object-fit: cover; border-radius: 8px; border: 1px solid #e2e8f0;" />'
                '</a>', 
                obj.imagen.url
            )
        return "-"
    mostrar_imagen.short_description = 'Vista'


class LineaPresupuestoInline(TabularInline):
    """Permite añadir repuestos, conceptos y montos manuales"""
    model = LineaPresupuesto
    extra = 0 

class PagoInline(TabularInline):
    """Permite visualizar y verificar pagos anclados a esta orden o pedido"""
    model = Pago
    extra = 0
    readonly_fields = ('fecha_registro',)
    fields = ('estado', 'metodo', 'monto_usd', 'fecha_pago', 'referencia', 'concepto', 'fecha_registro')


# =========================================================
# 3. Configuración Principal del Taller
# =========================================================
class OrdenServicioAdmin(ModelAdmin):
    list_display = (
        'codigo_rastreo', 
        'cliente_nombre', 
        'equipo', 
        'estado_badge',              
        'presupuesto_badge',   
        'fecha_ingreso', 
        'notificar_cliente', 
        'imprimir_ticket_link'
    )
    
    # 🎨 CONFIGURACIÓN DE MEDIOS PARA INYECTAR EL CONTRASTE MÓVIL
    class Media:
        css = {
            'all': ('inventario/css/custom_admin.css',)
        }
        
    list_filter = (ReparacionesActivasFilter, 'estado', 'presupuesto_estado', 'fecha_ingreso')
    search_fields = ('codigo_rastreo', 'cliente_nombre', 'cliente_telefono', 'equipo')
    ordering = ('-fecha_ingreso',)
    
    inlines = [AvanceOrdenInline, LineaPresupuestoInline, PagoInline]
    readonly_fields = ('codigo_rastreo', 'fecha_ingreso', 'qr_code', 'presupuesto_estado')

    # 🚀 CONFIGURACIÓN DE DISEÑO EN REJILLA (Campos emparejados lado a lado)
    fieldsets = (
        ('Datos del Cliente', {
            'fields': (
                ('cliente_nombre', 'cliente_telefono'),  # Fila 1: Nombre y Teléfono en PC
                ('codigo_rastreo', 'equipo'),           # Fila 2: Código y Equipo en PC
                'falla_reportada',                      # Fila 3: Ocupa todo el ancho
            )
        }),
        ('Control de Estado', {
            'fields': (
                ('estado', 'presupuesto_estado'),       # Fila 1: Los dos estados juntos
            )
        }),
        ('Fechas y Sistema', {
            'fields': (
                ('fecha_ingreso', 'fecha_entrega'),     # Fila 1: Fechas organizadas
                'qr_code',                              # Fila 2: Código QR completo
            ),
            'classes': ('collapse',) 
        }),
    )

    # Decoradores de acción propios de Unfold
    @admin.display(description='Estado')
    def estado_badge(self, obj):
        color = 'info'
        if obj.estado in ['ENTREGADO', 'REPARADO', 'VERIFICADO', 'CONFIRMADA']:
            color = 'success'
        elif obj.estado in ['PENDIENTE', 'ESPERANDO']:
            color = 'pending'
        elif obj.estado in ['CANCELADO', 'RECHAZADO']:
            color = 'danger'
        return format_html('<span class="badge badge-{}">{}</span>', color, obj.get_estado_display())

    @admin.display(description='Presupuesto')
    def presupuesto_badge(self, obj):
        color = 'info'
        if obj.presupuesto_estado == 'APROBADO':
            color = 'success'
        elif obj.presupuesto_estado == 'PENDIENTE':
            color = 'pending'
        elif obj.presupuesto_estado == 'RECHAZADO':
            color = 'danger'
        elif obj.presupuesto_estado == 'SIN_PRESUPUESTO':
            color = 'purple'
        return format_html('<span class="badge badge-{}">{}</span>', color, obj.get_presupuesto_estado_display())

    @action(description='🔧 Marcar seleccionados como REPARADOS')
    def marcar_reparados(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.estado = 'REPARADO'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} órdenes actualizadas a REPARADO y notificaciones despachadas.")

    @action(description='📦 Marcar seleccionados como ENTREGADOS')
    def marcar_entregados(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.estado = 'ENTREGADO'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} órdenes actualizadas a ENTREGADO y notificaciones despachadas.")

    @action(description='🔄 Revertir Presupuesto a PENDIENTE')
    def revertir_presupuesto(self, request, queryset):
        contador = 0
        for orden in queryset:
            orden.presupuesto_estado = 'PENDIENTE'
            orden.save()
            contador += 1
        self.message_user(request, f"{contador} presupuestos revertidos a PENDIENTE por aprobar.")

    actions = [marcar_reparados, marcar_entregados, revertir_presupuesto]

    # Botón de WhatsApp estilizado para la paleta de Unfold
    def notificar_cliente(self, obj):
        url = obj.enlace_whatsapp
        return format_html(
            '<a href="{}" target="_blank" class="px-2.5 py-1 text-xs font-semibold rounded bg-green-600 hover:bg-green-700 text-white inline-block shadow-sm transition-colors text-center">💬 Enviar</a>',
            url
        )
    notificar_cliente.short_description = 'Aviso'

    # Botón de Ticket estilizado en sintonía con Tailwind (Rojo cyber-tech)
    def imprimir_ticket_link(self, obj):
        url = reverse('inventario:imprimir_ticket', args=[obj.pk])
        return format_html(
            '<a href="{}" target="_blank" class="px-2.5 py-1 text-xs font-semibold rounded bg-rose-600 hover:bg-rose-700 text-white inline-block shadow-sm transition-colors text-center">🖨️ Ticket</a>',
            url
        )
    imprimir_ticket_link.short_description = 'Imprimir'


# =========================================================
# 4. Registro de Modelos e Interfaz de Usuario
# =========================================================
admin.site.register(Categoria, CategoriaAdmin)
admin.site.register(Producto, ProductoAdmin)
admin.site.register(OrdenServicio, OrdenServicioAdmin)


class PedidoImportacionAdmin(ModelAdmin):
    list_display = ['codigo_seguimiento', 'cliente_nombre', 'total_usd', 'pago_inicial_usd', 'saldo_pendiente_usd', 'estado_badge', 'fecha']
    list_filter = ['estado', 'fecha']
    search_fields = ['codigo_seguimiento', 'cliente_nombre', 'cliente_telefono']
    readonly_fields = [
        'codigo_seguimiento', 'fecha', 'total_ves',
        'tasa_confirmacion', 'pago_inicial_usd', 'pago_inicial_ves',
        'tasa_entrega', 'saldo_pendiente_usd', 'saldo_pendiente_ves'
    ]
    fieldsets = [
        ('Información del Cliente', {'fields': ['usuario', 'cliente_nombre', 'cliente_telefono']}),
        ('Detalles del Pedido', {'fields': ['estado', 'total_usd', 'total_ves', 'productos_json', 'nota']}),
        ('Pago 50/50', {'fields': [('tasa_confirmacion', 'pago_inicial_usd', 'pago_inicial_ves'), ('tasa_entrega', 'saldo_pendiente_usd', 'saldo_pendiente_ves')]}),
        ('Seguimiento', {'fields': ['carrier_nombre', 'carrier_tracking', 'codigo_seguimiento', 'fecha']}),
    ]
    inlines = [PagoInline]

    @admin.display(description='Estado')
    def estado_badge(self, obj):
        color = 'info'
        if obj.estado in ['ENTREGADO', 'LISTO_RETIRAR', 'CONFIRMADA']:
            color = 'success'
        elif obj.estado in ['PENDIENTE']:
            color = 'pending'
        elif obj.estado in ['CANCELADO']:
            color = 'danger'
        return format_html('<span class="badge badge-{}">{}</span>', color, obj.get_estado_display())

class PedidoCatalogoAdmin(ModelAdmin):
    list_display = ['codigo_seguimiento', 'cliente_nombre', 'total_usd', 'estado_badge', 'fecha']
    list_filter = ['estado', 'fecha']
    search_fields = ['codigo_seguimiento', 'cliente_nombre']
    readonly_fields = ['codigo_seguimiento', 'fecha']
    fieldsets = [
        ('Información del Cliente', {'fields': ['usuario', 'cliente_nombre', 'cliente_telefono']}),
        ('Detalles del Pedido', {'fields': ['estado', 'total_usd', 'productos_json']}),
        ('Seguimiento', {'fields': ['codigo_seguimiento', 'fecha']}),
    ]
    inlines = [PagoInline]
    actions = ['cancelar_pedidos']

    @admin.display(description='Estado')
    def estado_badge(self, obj):
        color = 'info'
        if obj.estado in ['ENTREGADO', 'CONFIRMADA']:
            color = 'success'
        elif obj.estado in ['PENDIENTE']:
            color = 'pending'
        elif obj.estado in ['CANCELADO']:
            color = 'danger'
        return format_html('<span class="badge badge-{}">{}</span>', color, obj.get_estado_display())

    @action(description="Cancelar pedidos seleccionados (Restaurando stock)")
    def cancelar_pedidos(self, request, queryset):
        pedidos_pendientes = queryset.filter(estado='PENDIENTE')
        contador = 0
        for pedido in pedidos_pendientes:
            pedido.estado = 'CANCELADO'
            pedido.save()
            contador += 1
        
        self.message_user(request, f"Se han cancelado {contador} pedidos y se ha restaurado su stock con éxito.")


class UserProfileAdmin(ModelAdmin):
    list_display = ['usuario', 'nombre_completo', 'telefono']
    search_fields = ['usuario__email', 'nombre_completo', 'telefono']


admin.site.register(PedidoImportacion, PedidoImportacionAdmin)
admin.site.register(PedidoCatalogo, PedidoCatalogoAdmin)
admin.site.register(UserProfile, UserProfileAdmin)

class PagoAdmin(ModelAdmin):
    list_display = ('id', 'metodo', 'monto_usd', 'estado_badge', 'fecha_pago', 'referencia', 'get_orden')
    list_filter = ('estado', 'metodo', 'fecha_pago')
    search_fields = ('referencia', 'concepto', 'orden_servicio__codigo_rastreo', 'pedido_importacion__codigo_seguimiento', 'pedido_catalogo__codigo_seguimiento')
    actions = ['verificar_pagos']

    @admin.display(description='Estado')
    def estado_badge(self, obj):
        color = 'info'
        if obj.estado == 'VERIFICADO':
            color = 'success'
        elif obj.estado == 'PENDIENTE':
            color = 'pending'
        elif obj.estado == 'RECHAZADO':
            color = 'danger'
        return format_html('<span class="badge badge-{}">{}</span>', color, obj.get_estado_display())

    @action(description="✅ Verificar Pagos Seleccionados")
    def verificar_pagos(self, request, queryset):
        pagos_pendientes = queryset.filter(estado='PENDIENTE')
        contador = 0
        for pago in pagos_pendientes:
            pago.estado = 'VERIFICADO'
            pago.save()  # Usamos save() para disparar los signals
            contador += 1
        
        self.message_user(request, f"Se han verificado {contador} pagos y actualizado las órdenes correspondientes.")

    def get_orden(self, obj):
        if obj.orden_servicio: return f"Servicio: {obj.orden_servicio.codigo_rastreo}"
        if obj.pedido_importacion: return f"Importación: {obj.pedido_importacion.codigo_seguimiento}"
        if obj.pedido_catalogo: return f"Catálogo: {obj.pedido_catalogo.codigo_seguimiento}"
        return "-"
    get_orden.short_description = "Orden / Pedido"

admin.site.register(Pago, PagoAdmin)

# Eliminar la gestión de "Grupos de usuarios" de Django por defecto
admin.site.unregister(Group)

# Personalización del Panel (Unfold lo hereda y estiliza en la barra superior)
admin.site.site_header = "MP Tech • Panel de Control"
admin.site.site_title = "MP Tech Taller"
admin.site.index_title = "Gestión Interna de Reparaciones"