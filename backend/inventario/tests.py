import decimal
import io
import json
from PIL import Image
from django.test import TestCase, Client
from unittest.mock import patch, MagicMock
from django.urls import reverse
from django.core.files.base import ContentFile
from django.contrib.auth.models import User

from .models import Categoria, Producto, OrdenServicio, AvanceOrden, LineaPresupuesto, PedidoImportacion, PedidoCatalogo, UserProfile
from .forms import SolicitudReparacionForm, EmailUserCreationForm, PerfilForm


def create_test_image():
    img = Image.new('RGB', (100, 100), color='red')
    buffer = io.BytesIO()
    img.save(buffer, format='JPEG')
    return ContentFile(buffer.getvalue(), name='test.jpg')


class CategoriaModelTest(TestCase):
    def test_create_categoria(self):
        cat = Categoria.objects.create(nombre="Procesadores", descripcion="CPUs")
        self.assertEqual(str(cat), "Procesadores")
        self.assertEqual(cat.nombre, "Procesadores")

    def test_verbose_name_plural(self):
        self.assertEqual(str(Categoria._meta.verbose_name_plural), "Categorías")


class ProductoModelTest(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Gráficas")

    def test_create_producto(self):
        prod = Producto.objects.create(
            categoria=self.categoria,
            nombre="RTX 3060",
            descripcion="Tarjeta gráfica",
            precio=299.99,
            stock=5
        )
        self.assertEqual(str(prod), "RTX 3060 - Stock: 5")
        self.assertTrue(prod.disponible)

    def test_producto_no_disponible(self):
        prod = Producto.objects.create(
            categoria=self.categoria,
            nombre="GT 710",
            descripcion="Gráfica básica",
            precio=49.99,
            disponible=False
        )
        self.assertFalse(prod.disponible)

    def test_producto_con_imagen(self):
        prod = Producto.objects.create(
            categoria=self.categoria,
            nombre="RX 6600",
            descripcion="AMD GPU",
            precio=249.99,
            imagen=create_test_image()
        )
        self.assertTrue(prod.imagen)
        self.assertIn('.jpg', prod.imagen.name)


class OrdenServicioModelTest(TestCase):
    def test_create_orden(self):
        orden = OrdenServicio.objects.create(
            cliente_nombre="Juan Pérez",
            cliente_telefono="04241234567",
            equipo="RTX 3060 EVGA",
            falla_reportada="No da video"
        )
        self.assertEqual(str(orden), f"Orden {orden.codigo_rastreo} - Juan Pérez (RTX 3060 EVGA)")
        self.assertEqual(orden.estado, "ESPERANDO")
        self.assertEqual(orden.presupuesto_estado, "SIN_PRESUPUESTO")
        self.assertIsNotNone(orden.qr_code)
        self.assertEqual(len(orden.codigo_rastreo), 8)

    def test_orden_codigo_unico(self):
        o1 = OrdenServicio.objects.create(cliente_nombre="A", cliente_telefono="04120000001", equipo="PC1", falla_reportada="F1")
        o2 = OrdenServicio.objects.create(cliente_nombre="B", cliente_telefono="04120000002", equipo="PC2", falla_reportada="F2")
        self.assertNotEqual(o1.codigo_rastreo, o2.codigo_rastreo)

    def test_orden_entregado_set_fecha(self):
        orden = OrdenServicio.objects.create(cliente_nombre="Test", cliente_telefono="04120000000", equipo="Laptop", falla_reportada="No enciende")
        self.assertIsNone(orden.fecha_entrega)
        orden.estado = "ENTREGADO"
        orden.save()
        self.assertIsNotNone(orden.fecha_entrega)

    def test_whatsapp_enlace_telefono_venezolano(self):
        orden = OrdenServicio.objects.create(cliente_nombre="María", cliente_telefono="04141234567", equipo="Monitor", falla_reportada="Pantalla rota")
        enlace = orden.enlace_whatsapp
        self.assertIn("wa.me/584141234567", enlace)
        self.assertIn("Mar%C3%ADa", enlace)
        self.assertIn(orden.codigo_rastreo, enlace)

    def test_whatsapp_enlace_telefono_58(self):
        orden = OrdenServicio.objects.create(cliente_nombre="Luis", cliente_telefono="584141234567", equipo="Teclado", falla_reportada="Teclas no responden")
        enlace = orden.enlace_whatsapp
        self.assertIn("wa.me/584141234567", enlace)


class AvanceOrdenModelTest(TestCase):
    def setUp(self):
        self.orden = OrdenServicio.objects.create(
            cliente_nombre="Test", cliente_telefono="04120000000",
            equipo="PC", falla_reportada="Fallo"
        )

    def test_create_avance(self):
        avance = AvanceOrden.objects.create(
            orden=self.orden,
            descripcion="Diagnóstico completado"
        )
        self.assertEqual(str(avance), f"Avance del {avance.fecha.strftime('%d/%m/%Y')} - Ticket {self.orden.codigo_rastreo}")
        self.assertIsNotNone(avance.fecha)

    def test_avance_ordering(self):
        a1 = AvanceOrden.objects.create(orden=self.orden, descripcion="Primero")
        a2 = AvanceOrden.objects.create(orden=self.orden, descripcion="Segundo")
        avances = self.orden.avances.all()
        self.assertEqual(avances[0], a2)
        self.assertEqual(avances[1], a1)


class LineaPresupuestoModelTest(TestCase):
    def setUp(self):
        self.orden = OrdenServicio.objects.create(
            cliente_nombre="Test", cliente_telefono="04120000000",
            equipo="Laptop", falla_reportada="No carga"
        )

    def test_create_linea(self):
        linea = LineaPresupuesto.objects.create(
            orden=self.orden,
            concepto="Fuente de poder",
            monto=45.00
        )
        self.assertIn("Fuente de poder", str(linea))
        self.assertIn("45", str(linea))
        self.assertEqual(linea.monto, 45.00)


class SolicitudReparacionFormTest(TestCase):
    def test_valid_form(self):
        data = {
            'cliente_nombre': 'juan perez',
            'cliente_telefono': '04241234567',
            'equipo': 'RTX 3060',
            'falla_reportada': 'No da video'
        }
        form = SolicitudReparacionForm(data=data)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['cliente_nombre'], 'Juan Perez')

    def test_invalid_form_empty(self):
        form = SolicitudReparacionForm(data={})
        self.assertFalse(form.is_valid())
        self.assertIn('cliente_nombre', form.errors)
        self.assertIn('cliente_telefono', form.errors)
        self.assertIn('equipo', form.errors)
        self.assertIn('falla_reportada', form.errors)








class ViewAPITest(TestCase):
    def setUp(self):
        self.client = Client()
        self.categoria = Categoria.objects.create(nombre="RAM")
        Producto.objects.create(categoria=self.categoria, nombre="DDR4", descripcion="RAM", precio=89.99, stock=10)
        self.orden = OrdenServicio.objects.create(
            cliente_nombre="Test", cliente_telefono="04120000000",
            equipo="PC", falla_reportada="Fallo"
        )

    def test_api_productos(self):
        response = self.client.get(reverse('inventario:api_productos'))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['nombre'], 'DDR4')

    def test_api_ordenes_valid(self):
        response = self.client.get(reverse('inventario:api_orden_detalle', args=[self.orden.codigo_rastreo]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['codigo'], self.orden.codigo_rastreo)

    def test_api_ordenes_invalid(self):
        response = self.client.get(reverse('inventario:api_orden_detalle', args=['INVALIDO']))
        self.assertEqual(response.status_code, 404)

    def test_api_ordenes_no_code(self):
        response = self.client.get(reverse('inventario:api_ordenes'))
        self.assertEqual(response.status_code, 400)




class PedidoImportacionModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('test@test.com', 'test@test.com', 'testpass')

    @patch('inventario.models.obtener_tasa_bcv_euro')
    def test_import_order_state_flow_and_rates(self, mock_tasa):
        # 1. Creamos un pedido en estado PENDIENTE
        mock_tasa.return_value = 40.00
        pedido = PedidoImportacion.objects.create(
            usuario=self.user,
            total_usd=100.00,
            productos_json='[{"nombre": "CPU Cooler", "precio": 100, "peso": 1}]',
            cliente_nombre='Test Importacion'
        )
        self.assertEqual(pedido.estado, 'PENDIENTE')
        self.assertEqual(pedido.tasa_confirmacion, 40.00)
        self.assertEqual(pedido.pago_inicial_usd, 50.00)
        self.assertEqual(pedido.pago_inicial_ves, 2000.00)
        self.assertEqual(pedido.saldo_pendiente_usd, 50.00)
        
        # 2. Transición a CONFIRMADA (se debe congelar el 50% abono inicial a tasa de confirmación)
        pedido.estado = 'CONFIRMADA'
        pedido.save()
        
        self.assertEqual(pedido.pago_inicial_usd, 50.00)
        self.assertEqual(pedido.saldo_pendiente_usd, 50.00)
        self.assertEqual(pedido.tasa_confirmacion, 40.00)
        self.assertEqual(pedido.pago_inicial_ves, 2000.00) # 50 * 40
        self.assertIsNone(pedido.tasa_entrega)
        self.assertIsNone(pedido.saldo_pendiente_ves)
        
        # 3. Transición a LISTO_RETIRAR (Disponible para retiro)
        # El saldo pendiente en Bs debe calcularse en base a la tasa actual (por ejemplo, si subió a 42.0)
        mock_tasa.return_value = 42.00
        pedido.estado = 'LISTO_RETIRAR'
        pedido.save()
        
        self.assertEqual(pedido.saldo_pendiente_ves_actual, 2100.00) # 50 * 42 (tasa actual)
        
        # 4. Transición a ENTREGADO
        # Se congela la tasa de entrega (42.0) y el saldo pendiente final (2100.0)
        pedido.estado = 'ENTREGADO'
        pedido.save()
        
        self.assertEqual(pedido.tasa_entrega, 42.00)
        self.assertEqual(pedido.saldo_pendiente_ves, 2100.00)
        
        # El saldo pendiente ves actual ahora retorna el congelado
        mock_tasa.return_value = 45.00
        self.assertEqual(pedido.saldo_pendiente_ves_actual, 2100.00) # No varía aunque cambie la tasa



class PedidoCatalogoModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('test@test.com', 'test@test.com', 'testpass')
        self.categoria = Categoria.objects.create(nombre="RAM")
        self.producto = Producto.objects.create(categoria=self.categoria, nombre="DDR4", descripcion="RAM", precio=89.99)

    def test_create_pedido(self):
        pedido = PedidoCatalogo.objects.create(
            usuario=self.user,
            productos_json=json.dumps([{'producto_id': self.producto.id, 'nombre': self.producto.nombre, 'precio': self.producto.precio, 'cantidad': 2}]),
            total_usd=self.producto.precio * 2
        )
        self.assertIn(pedido.codigo_seguimiento, str(pedido))
        self.assertEqual(pedido.total_usd, 179.98)





class PedidoCatalogoModelPropertyTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('test@test.com', 'test@test.com', 'testpass')

    def test_productos_parsed_empty(self):
        pedido = PedidoCatalogo.objects.create(usuario=self.user, total_usd=100)
        self.assertEqual(pedido.productos_parsed(), [])

    def test_productos_parsed_valid_json(self):
        productos = [{'nombre': 'RAM', 'precio': 50, 'cantidad': 2}]
        pedido = PedidoCatalogo.objects.create(usuario=self.user, total_usd=100, productos_json=json.dumps(productos))
        self.assertEqual(pedido.productos_parsed(), productos)

    def test_productos_parsed_invalid_json(self):
        pedido = PedidoCatalogo.objects.create(usuario=self.user, total_usd=100, productos_json='not json')
        self.assertEqual(pedido.productos_parsed(), [])


import time
from django.core import mail
from .models import Pago


class EmailNotificationsTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user('comprador@gmail.com', 'comprador@gmail.com', 'password123')
        UserProfile.objects.create(usuario=self.user, nombre_completo="Carlos Méndez", telefono="04245022292")
        self.categoria = Categoria.objects.create(nombre="Graficas")
        self.producto = Producto.objects.create(
            categoria=self.categoria,
            nombre="RTX 4060",
            descripcion="GPU Nvidia",
            precio=350.00,
            stock=10
        )

    def _esperar_emails(self, cantidad_esperada=1, timeout=2.0):
        """Espera a que los hilos de envío asíncrono completen los correos en mail.outbox."""
        start = time.time()
        while len(mail.outbox) < cantidad_esperada and (time.time() - start) < timeout:
            time.sleep(0.05)

    def test_notificacion_nuevo_pedido_catalogo_usuario_logueado(self):
        """Un usuario logueado compra en catálogo: se envía confirmación al cliente y alerta al admin."""
        self.client.force_login(self.user)
        mail.outbox.clear()

        response = self.client.post(
            reverse('inventario:api_finalizar_catalogo'),
            data=json.dumps({
                'nombre': 'Carlos Méndez',
                'telefono': '04245022292',
                'productos': [{
                    'producto_id': self.producto.id,
                    'nombre': self.producto.nombre,
                    'precio': '350.00',
                    'cantidad': 1
                }]
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self._esperar_emails(cantidad_esperada=2)

        # Se deben haber enviado 2 correos: 1 al cliente registrado y 1 al admin
        self.assertEqual(len(mail.outbox), 2)
        destinatarios = [m.to[0] for m in mail.outbox]
        self.assertIn('comprador@gmail.com', destinatarios)
        self.assertIn('grupomptech@gmail.com', destinatarios)

    def test_notificacion_nuevo_pedido_catalogo_anonimo(self):
        """Un usuario invitado compra en catálogo: NO se envía al cliente, SÍ se envía al admin."""
        mail.outbox.clear()

        response = self.client.post(
            reverse('inventario:api_finalizar_catalogo'),
            data=json.dumps({
                'nombre': 'Invitado Anónimo',
                'telefono': '04141112233',
                'productos': [{
                    'producto_id': self.producto.id,
                    'nombre': self.producto.nombre,
                    'precio': '350.00',
                    'cantidad': 1
                }]
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self._esperar_emails(cantidad_esperada=1)

        # Solo debe haber 1 correo: para el admin
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'grupomptech@gmail.com')

    def test_cambio_estado_pedido_catalogo(self):
        """Al cambiar el estado de un pedido con usuario, se le notifica por correo."""
        pedido = PedidoCatalogo.objects.create(
            usuario=self.user,
            cliente_nombre="Carlos Méndez",
            total_usd=350.00,
            productos_json=json.dumps([{'nombre': 'RTX 4060', 'precio': 350, 'cantidad': 1}])
        )
        mail.outbox.clear()

        pedido.estado = 'ENTREGADO'
        pedido.save()
        self._esperar_emails(cantidad_esperada=1)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Actualización de Pedido", mail.outbox[0].subject)

    def test_notificacion_nueva_importacion_y_cambio_estado(self):
        """Creación y actualización de importación para usuario logueado."""
        self.client.force_login(self.user)
        mail.outbox.clear()

        response = self.client.post(
            reverse('inventario:api_guardar_importacion'),
            data=json.dumps({
                'nombre': 'Carlos Méndez',
                'telefono': '04245022292',
                'total_usd': 200.00,
                'total_ves': 152000.00,
                'productos': [{'tienda': 'Amazon', 'url': 'https://amazon.com/item', 'precio': 150, 'peso': 2}],
                'nota': 'Urgente'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self._esperar_emails(cantidad_esperada=2)

        # 2 correos: 1 al cliente, 1 al admin
        self.assertEqual(len(mail.outbox), 2)
        destinatarios = [m.to[0] for m in mail.outbox]
        self.assertIn('comprador@gmail.com', destinatarios)
        self.assertIn('grupomptech@gmail.com', destinatarios)

        # Cambio de estado de importación
        mail.outbox.clear()
        pedido_import = PedidoImportacion.objects.get(usuario=self.user)
        pedido_import.estado = 'EN_TRANSITO_VENEZUELA'
        pedido_import.carrier_nombre = 'DHL'
        pedido_import.carrier_tracking = 'DHL-987654'
        pedido_import.save()
        self._esperar_emails(cantidad_esperada=1)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Estado de Importación", mail.outbox[0].subject)

    def test_notificacion_reparacion_avances_y_presupuesto(self):
        """Flujo técnico de reparación: creación, cambio de estado, bitácora y presupuesto."""
        self.client.force_login(self.user)
        mail.outbox.clear()

        # 1. Crear solicitud de reparación
        response = self.client.post(
            reverse('inventario:api_solicitar_reparacion'),
            data=json.dumps({
                'cliente_nombre': 'Carlos Méndez',
                'cliente_telefono': '04245022292',
                'equipo': 'Laptop ASUS ROG',
                'falla_reportada': 'No enciende, posible corto en línea de 19V'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self._esperar_emails(cantidad_esperada=2)

        # 2 correos: 1 al cliente, 1 al admin
        self.assertEqual(len(mail.outbox), 2)
        destinatarios = [m.to[0] for m in mail.outbox]
        self.assertIn('comprador@gmail.com', destinatarios)
        self.assertIn('grupomptech@gmail.com', destinatarios)

        orden = OrdenServicio.objects.get(usuario=self.user)

        # 2. Técnico añade avance a la bitácora
        mail.outbox.clear()
        AvanceOrden.objects.create(
            orden=orden,
            descripcion="Se identificó MOSFET en corto en la etapa de potencia principal."
        )
        self._esperar_emails(cantidad_esperada=1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Nuevo Avance Técnico", mail.outbox[0].subject)

        # 3. Se carga presupuesto detallado (pasa a PENDIENTE)
        mail.outbox.clear()
        LineaPresupuesto.objects.create(orden=orden, concepto="Reemplazo MOSFETs y reballing", monto=85.00)
        self._esperar_emails(cantidad_esperada=1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Presupuesto Disponible", mail.outbox[0].subject)

        # 4. Cambio de estado de la orden a REPARADO
        mail.outbox.clear()
        orden.estado = 'REPARADO'
        orden.save()
        self._esperar_emails(cantidad_esperada=1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Estado de Reparación", mail.outbox[0].subject)

    def test_notificacion_pago_reportado_y_verificado(self):
        """Registro de pago (alerta al admin) y verificación (alerta al cliente)."""
        orden = OrdenServicio.objects.create(
            usuario=self.user,
            cliente_nombre="Carlos Méndez",
            cliente_telefono="04245022292",
            equipo="GPU RX 6700 XT",
            falla_reportada="Artefactos en pantalla"
        )
        mail.outbox.clear()

        # 1. Cliente reporta pago
        response = self.client.post(
            reverse('inventario:api_registrar_pago'),
            data=json.dumps({
                'tipo_orden': 'servicio',
                'codigo_orden': orden.codigo_rastreo,
                'monto_usd': 85.00,
                'monto_ves': 64600.00,
                'metodo': 'PAGO_MOVIL',
                'fecha': '2026-08-18',
                'referencia': 'PM-998877',
                'concepto': 'Reparación GPU'
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self._esperar_emails(cantidad_esperada=1)

        # Debe llegarle correo al admin para verificar
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'grupomptech@gmail.com')
        self.assertIn("Nuevo Pago Reportado", mail.outbox[0].subject)

        # 2. Admin verifica el pago
        mail.outbox.clear()
        pago = Pago.objects.get(referencia='PM-998877')
        pago.estado = 'VERIFICADO'
        pago.save()
        self._esperar_emails(cantidad_esperada=1)

        # Debe llegarle confirmación al cliente logueado
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to[0], 'comprador@gmail.com')
        self.assertIn("Pago Verificado", mail.outbox[0].subject)


class TasaBcvEuroTest(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from .utils import TASA_CACHE_KEY
        cache.delete(TASA_CACHE_KEY)
        cache.delete(f"{TASA_CACHE_KEY}_stale")
        cache.delete(f"{TASA_CACHE_KEY}_updating")

    @patch('requests.get')
    def test_fetch_dolarvzla_success(self, mock_get):
        from .utils import _fetch_tasa_bcv_dolarvzla
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            'current': {'date': '2026-11-09', 'usd': 897.53, 'eur': 1001.186}
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        val = _fetch_tasa_bcv_dolarvzla()
        self.assertEqual(val, 1001.19)

    @patch('requests.get')
    def test_fetch_dolarapi_success(self, mock_get):
        from .utils import _fetch_tasa_bcv_dolarapi
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            'moneda': 'EUR',
            'fuente': 'oficial',
            'promedio': 1001.18
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        val = _fetch_tasa_bcv_dolarapi()
        self.assertEqual(val, 1001.18)

    @patch('requests.get')
    def test_fetch_bcv_directo_html_parsing(self, mock_get):
        from .utils import _fetch_tasa_bcv_directo
        mock_resp = MagicMock()
        mock_resp.text = """
        <div id="euro" class="col-sm-12">
            <strong class="strong-tb"> 1.001,18602288</strong>
        </div>
        """
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        val = _fetch_tasa_bcv_directo()
        self.assertEqual(val, 1001.19)

    @patch('inventario.utils._FUENTES_BCV_EURO', [])
    def test_obtener_tasa_fallback_when_sources_fail(self):
        from .utils import obtener_tasa_bcv_euro, TASA_FALLBACK
        tasa = obtener_tasa_bcv_euro()
        self.assertEqual(tasa, TASA_FALLBACK)

    def test_api_tasa_endpoint(self):
        with patch('inventario.views.obtener_tasa_bcv_euro', return_value=1001.18):
            response = self.client.get(reverse('inventario:api_tasa'))
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data['tasa_ves'], 1001.18)
            self.assertEqual(data['moneda'], 'EUR')
            self.assertEqual(data['fuente'], 'BCV Euro')


class ImageExtractorTest(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Audio y Auriculares")
        self.staff_user = User.objects.create_user(
            username='admin_ia', email='admin_ia@mptech.com', password='pass1234', is_staff=True
        )
        self.normal_user = User.objects.create_user(
            username='cliente_ia', email='cliente_ia@mptech.com', password='pass1234', is_staff=False
        )

    def test_endpoint_y_cadena_de_respaldo(self):
        from .services.image_extractor import _construir_endpoint_gemini, _modelos_a_intentar
        with self.settings(GEMINI_API_ENDPOINT=''):
            url = _construir_endpoint_gemini('gemini-3.5-flash-lite')
            self.assertIn('generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite', url)
        modelos = _modelos_a_intentar('gemini-3.5-flash-lite')
        self.assertEqual(modelos[0], 'gemini-3.5-flash-lite')
        self.assertGreaterEqual(len(modelos), 2)

    @patch('inventario.services.image_extractor.requests.post')
    def test_extraer_datos_producto_desde_imagen_exitoso(self, mock_post):
        from .services.image_extractor import extraer_datos_producto_desde_imagen

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "nombre": "Havit TW970 Gaming",
                                    "descripcion": "Auriculares Gaming de Ultra Baja Latencia",
                                    "precio": "25$",
                                    "categoria_id": self.categoria.id,
                                })
                            }
                        ]
                    }
                }
            ]
        }
        mock_post.return_value = mock_resp

        with self.settings(GEMINI_API_KEY='AQ.fake-key', GEMINI_VISION_MODEL='gemini-2.5-flash', GEMINI_API_ENDPOINT=''):
            datos = extraer_datos_producto_desde_imagen(
                create_test_image().read(),
                categorias=[{"id": self.categoria.id, "nombre": self.categoria.nombre}],
            )

        self.assertEqual(datos['nombre'], 'Havit TW970 Gaming')
        self.assertEqual(datos['descripcion'], 'Auriculares Gaming de Ultra Baja Latencia')
        self.assertEqual(datos['precio'], '25.00')
        self.assertEqual(datos['categoria_id'], self.categoria.id)
        self.assertIn('Havit TW970 Gaming ~ Precio $25', datos['caption_instagram'])
        self.assertIn('@mp_tech_vzla', datos['caption_instagram'])

    def test_endpoint_requiere_staff(self):
        self.client.force_login(self.normal_user)
        resp = self.client.post(
            reverse('inventario:api_admin_extraer_producto_imagen'),
            {'imagen': create_test_image()},
        )
        # staff_member_required redirige al login de admin (302)
        self.assertEqual(resp.status_code, 302)

    @patch('inventario.services.image_extractor.extraer_datos_producto_desde_imagen')
    def test_endpoint_staff_devuelve_datos_extraidos(self, mock_extract):
        mock_extract.return_value = {
            'nombre': 'Havit TW970 Gaming',
            'descripcion': 'Auriculares Gaming de Ultra Baja Latencia',
            'precio': '25.00',
            'categoria_id': self.categoria.id,
            'caption_instagram': 'Havit TW970 Gaming ~ Precio $25',
        }
        self.client.force_login(self.staff_user)
        resp = self.client.post(
            reverse('inventario:api_admin_extraer_producto_imagen'),
            {'imagen': create_test_image()},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['success'])
        self.assertEqual(body['datos']['nombre'], 'Havit TW970 Gaming')
        self.assertEqual(body['datos']['precio'], '25.00')


class MetaPublisherTest(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Audio")
        self.producto = Producto.objects.create(
            categoria=self.categoria,
            nombre="Havit TW970 Gaming",
            descripcion="Auriculares Gaming de Ultra Baja Latencia",
            precio=decimal.Decimal("25.00"),
            stock=5,
            imagen=create_test_image(),
        )

    def test_defaults_checkboxes_y_caption_fijo(self):
        self.assertTrue(self.producto.publicar_en_instagram)
        self.assertTrue(self.producto.publicar_en_whatsapp)
        caption = self.producto.construir_caption_instagram()
        self.assertTrue(caption.startswith("Havit TW970 Gaming ~ Precio $25\n"))
        self.assertIn("Naguanagua, Tazajal", caption)

    def test_publicar_paralelo_dry_run(self):
        from .services.meta_publisher import publicar_producto_sincrono

        with self.settings(SOCIAL_DRY_RUN=True):
            res = publicar_producto_sincrono(self.producto.pk, publicar_ig=True, publicar_wa=True)

        self.assertTrue(res['instagram']['ok'])
        self.assertTrue(res['whatsapp']['ok'])
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.instagram_estado, 'PUBLICADO')
        self.assertEqual(self.producto.whatsapp_estado, 'PUBLICADO')
        self.assertTrue(self.producto.instagram_media_id.startswith('dryrun-ig-'))
        self.assertEqual(self.producto.whatsapp_catalog_item_id, f'mptech-{self.producto.pk}')

    @patch('inventario.services.meta_publisher.requests.get')
    @patch('inventario.services.meta_publisher.requests.post')
    def test_instagram_flujo_dos_pasos_e_idempotencia(self, mock_post, mock_get):
        from .services.meta_publisher import publicar_en_instagram

        resp_container = MagicMock(status_code=200)
        resp_container.json.return_value = {"id": "creation_123"}

        resp_status = MagicMock(status_code=200)
        resp_status.json.return_value = {"status_code": "FINISHED"}

        resp_publish = MagicMock(status_code=200)
        resp_publish.json.return_value = {"id": "ig_post_999"}

        mock_post.side_effect = [resp_container, resp_publish]
        mock_get.return_value = resp_status

        with self.settings(
            SOCIAL_DRY_RUN=False,
            META_ACCESS_TOKEN='token-test',
            INSTAGRAM_BUSINESS_ACCOUNT_ID='178414000001',
            SITE_BASE_URL='https://mp-tech-backend.onrender.com',
        ):
            res1 = publicar_en_instagram(self.producto)
            self.assertTrue(res1['ok'])
            self.assertEqual(res1['media_id'], 'ig_post_999')

            self.producto.refresh_from_db()
            self.assertEqual(self.producto.instagram_estado, 'PUBLICADO')
            self.assertEqual(self.producto.instagram_media_id, 'ig_post_999')

            # Segunda llamada debe omitirse para evitar duplicados
            res2 = publicar_en_instagram(self.producto)
            self.assertTrue(res2['ok'])
            self.assertTrue(res2.get('skipped'))
            self.assertEqual(mock_post.call_count, 2)

    @patch('inventario.services.meta_publisher.requests.post')
    def test_whatsapp_catalog_sync_in_stock_y_out_of_stock(self, mock_post):
        from .services.meta_publisher import sincronizar_en_whatsapp_catalog

        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {"handles": ["handle_1"], "validation_status": []}
        mock_post.return_value = mock_resp

        with self.settings(
            SOCIAL_DRY_RUN=False,
            META_ACCESS_TOKEN='token-test',
            META_WHATSAPP_CATALOG_ID='cat_12345',
            SITE_BASE_URL='https://mp-tech-backend.onrender.com',
        ):
            res = sincronizar_en_whatsapp_catalog(self.producto)
            self.assertTrue(res['ok'])
            sent_requests = json.loads(mock_post.call_args.kwargs['data']['requests'])
            self.assertNotIn('retailer_id', sent_requests[0])
            self.assertEqual(sent_requests[0]['data']['id'], f'mptech-{self.producto.pk}')
            self.assertEqual(sent_requests[0]['data']['availability'], 'in stock')
            self.assertEqual(sent_requests[0]['data']['inventory'], 5)
            self.assertEqual(sent_requests[0]['data']['price'], '25.00 USD')

            # Cuando el stock llega a 0 -> disponible=False y WhatsApp recibe out of stock / inventory=0
            self.producto.stock = 0
            with patch('inventario.services.meta_publisher.despachar_publicacion_paralela'):
                self.producto.save()

            self.producto.refresh_from_db()
            self.assertFalse(self.producto.disponible)

            res_agotado = sincronizar_en_whatsapp_catalog(self.producto)
            self.assertTrue(res_agotado['ok'])
            sent_agotado = json.loads(mock_post.call_args.kwargs['data']['requests'])
            self.assertEqual(sent_agotado[0]['data']['availability'], 'out of stock')
            self.assertEqual(sent_agotado[0]['data']['inventory'], 0)

    def test_meta_catalog_csv_feed(self):
        with self.settings(META_CATALOG_FEED_TOKEN='secreto123'):
            resp_unauth = self.client.get(reverse('inventario:api_meta_catalog_feed'))
            self.assertEqual(resp_unauth.status_code, 401)

            resp_ok = self.client.get(reverse('inventario:api_meta_catalog_feed') + '?token=secreto123')
            self.assertEqual(resp_ok.status_code, 200)
            contenido = resp_ok.content.decode('utf-8')
            self.assertIn('Havit TW970 Gaming', contenido)
            self.assertIn('25.00 USD', contenido)
            self.assertIn('in stock', contenido)


class AdminUIRedesignTest(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

        self.superuser = User.objects.create_superuser(
            username='admin_ui', email='admin_ui@mptech.com', password='adminpassword123'
        )
        self.cliente = User.objects.create_user(
            username='cliente_ui', email='cliente_ui@mptech.com', password='userpassword123'
        )
        UserProfile.objects.create(
            usuario=self.cliente,
            nombre_completo='Ana Torres',
            telefono='04241112233',
            direccion='Naguanagua',
        )
        self.categoria = Categoria.objects.create(nombre='Audio', descripcion='Audífonos')
        self.producto = Producto.objects.create(
            categoria=self.categoria,
            nombre='Havit TW970 Gaming',
            descripcion='Auriculares Gaming',
            precio=decimal.Decimal('25.00'),
            stock=2,
            instagram_estado='ERROR',
            whatsapp_estado='PUBLICADO',
        )
        self.orden = OrdenServicio.objects.create(
            usuario=self.cliente,
            cliente_nombre='Ana Torres',
            cliente_telefono='04241112233',
            equipo='RTX 3070',
            falla_reportada='Sin video',
            estado='DIAGNOSTICO',
        )
        self.pedido_cat = PedidoCatalogo.objects.create(
            usuario=self.cliente,
            cliente_nombre='Ana Torres',
            cliente_telefono='04241112233',
            total_usd=decimal.Decimal('50.00'),
            productos_json=json.dumps([
                {'producto_id': self.producto.pk, 'nombre': 'Havit TW970 Gaming', 'cantidad': 2, 'precio': 25.00}
            ]),
        )
        self.pedido_imp = PedidoImportacion.objects.create(
            usuario=self.cliente,
            cliente_nombre='Ana Torres',
            cliente_telefono='04241112233',
            total_usd=decimal.Decimal('120.00'),
            tasa_confirmacion=decimal.Decimal('1000.00'),
            productos_json=json.dumps([
                {'tienda': 'Amazon', 'url': 'https://amazon.com/dp/B001', 'peso': 2, 'precio': 100.00}
            ]),
        )
        from .models import Pago
        self.pago = Pago.objects.create(
            orden_servicio=self.orden,
            monto_usd=decimal.Decimal('40.00'),
            metodo='PAGO_MOVIL',
            referencia='998877',
            concepto='Abono diagnóstico',
            estado='PENDIENTE',
        )
        self.client.force_login(self.superuser)

    @patch('inventario.utils.obtener_tasa_bcv_euro', return_value=1001.18)
    def test_admin_index_dashboard_renders_kpis_and_inboxes(self, _mock_tasa):
        resp = self.client.get(reverse('admin:index'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('Centro de Operaciones · MP Tech', html)
        self.assertIn('Pagos por Verificar', html)
        self.assertIn('Taller Activo', html)
        self.assertIn('Nuevo Producto (IA)', html)
        self.assertIn(self.orden.codigo_rastreo, html)
        self.assertIn('998877', html)

    def test_dashboard_route_redirects_to_admin_index(self):
        resp = self.client.get(reverse('inventario:dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('admin:index'))

    def test_all_admin_changelists_and_changeforms_render_200(self):
        rutas = [
            reverse('admin:inventario_producto_changelist'),
            reverse('admin:inventario_producto_changelist') + '?nivel_stock=stock_bajo',
            reverse('admin:inventario_producto_changelist') + '?estado_redes=con_error',
            reverse('admin:inventario_producto_change', args=[self.producto.pk]),
            reverse('admin:inventario_categoria_changelist'),
            reverse('admin:inventario_ordenservicio_changelist'),
            reverse('admin:inventario_ordenservicio_change', args=[self.orden.pk]),
            reverse('admin:inventario_pedidocatalogo_changelist'),
            reverse('admin:inventario_pedidocatalogo_change', args=[self.pedido_cat.pk]),
            reverse('admin:inventario_pedidoimportacion_changelist'),
            reverse('admin:inventario_pedidoimportacion_change', args=[self.pedido_imp.pk]),
            reverse('admin:inventario_pago_changelist'),
            reverse('admin:inventario_pago_change', args=[self.pago.pk]),
            reverse('admin:auth_user_changelist'),
            reverse('admin:auth_user_change', args=[self.cliente.pk]),
        ]
        for ruta in rutas:
            resp = self.client.get(ruta)
            self.assertEqual(resp.status_code, 200, f"Fallo al renderizar {ruta}")

    def test_pedidos_resumen_productos_y_pago_link_clicable(self):
        resp_cat = self.client.get(reverse('admin:inventario_pedidocatalogo_change', args=[self.pedido_cat.pk]))
        html_cat = resp_cat.content.decode('utf-8')
        self.assertIn('mp-products-table', html_cat)
        self.assertIn('Havit TW970 Gaming', html_cat)
        self.assertIn('$50.00', html_cat)

        resp_imp = self.client.get(reverse('admin:inventario_pedidoimportacion_change', args=[self.pedido_imp.pk]))
        html_imp = resp_imp.content.decode('utf-8')
        self.assertIn('Amazon', html_imp)
        self.assertIn('2 lbs', html_imp)

        resp_pagos = self.client.get(reverse('admin:inventario_pago_changelist'))
        html_pagos = resp_pagos.content.decode('utf-8')
        expected_orden_url = reverse('admin:inventario_ordenservicio_change', args=[self.orden.pk])
        self.assertIn(expected_orden_url, html_pagos)

    def test_sidebar_badge_callbacks(self):
        from .admin_config import (
            badge_importaciones_activas,
            badge_pagos_pendientes,
            badge_pedidos_catalogo_pendientes,
            badge_productos_alerta,
            badge_reparaciones_activas,
        )
        req = None
        self.assertEqual(badge_pagos_pendientes(req), '1')
        self.assertEqual(badge_reparaciones_activas(req), '1')
        self.assertEqual(badge_pedidos_catalogo_pendientes(req), '1')
        self.assertEqual(badge_importaciones_activas(req), '1')
        self.assertEqual(badge_productos_alerta(req), '1')


class ServiciosEstandarAPITest(TestCase):
    def test_mantenimiento_preventivo_calcula_tarifa_por_equipo(self):
        resp = self.client.post(
            reverse('inventario:api_solicitar_reparacion'),
            data=json.dumps({
                'tipo_servicio': 'MANTENIMIENTO',
                'cliente_nombre': 'Carlos Rivas',
                'cliente_email': 'carlos.invitado@example.com',
                'cliente_telefono': '04241234567',
                'tipo_equipo': 'GAMER',
                'equipo': 'ASUS TUF F15',
            }),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['success'])
        self.assertEqual(body['costo_estimado_usd'], 25.0)

        orden = OrdenServicio.objects.get(codigo_rastreo=body['codigo'])
        self.assertEqual(orden.tipo_servicio, 'MANTENIMIENTO')
        self.assertEqual(orden.cliente_email, 'carlos.invitado@example.com')
        self.assertEqual(orden.costo_estimado_usd, decimal.Decimal('25.00'))
        self.assertEqual(orden.presupuesto_estado, 'SIN_PRESUPUESTO')

    def test_software_con_respaldo_exige_politica_datos(self):
        url = reverse('inventario:api_solicitar_reparacion')
        resp_sin_aceptar = self.client.post(
            url,
            data=json.dumps({
                'tipo_servicio': 'SOFTWARE',
                'cliente_nombre': 'Laura Gómez',
                'cliente_telefono': '04141112233',
                'equipo': 'Lenovo IdeaPad 3',
                'requiere_respaldo': True,
                'acepta_politica_datos': False,
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_sin_aceptar.status_code, 400)
        self.assertIn('acepta_politica_datos', resp_sin_aceptar.json()['errors'])

        resp_ok = self.client.post(
            url,
            data=json.dumps({
                'tipo_servicio': 'SOFTWARE',
                'cliente_nombre': 'Laura Gómez',
                'cliente_telefono': '04141112233',
                'equipo': 'Lenovo IdeaPad 3',
                'requiere_respaldo': True,
                'acepta_politica_datos': True,
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_ok.status_code, 200)
        orden = OrdenServicio.objects.get(codigo_rastreo=resp_ok.json()['codigo'])
        self.assertEqual(orden.costo_estimado_usd, decimal.Decimal('12.00'))
        self.assertTrue(orden.detalles_servicio_parsed().get('acepta_politica_datos'))

    def test_armado_y_upgrade_minimo_cinco_dolares(self):
        url = reverse('inventario:api_solicitar_reparacion')

        # Armado PC Gamer -> base $7.00
        resp_armado = self.client.post(
            url,
            data=json.dumps({
                'tipo_servicio': 'ARMADO',
                'cliente_nombre': 'Pedro Gil',
                'cliente_telefono': '04125556677',
                'tipo_pc': 'GAMER',
                'presupuesto_sugerido': '$800',
                'descripcion_uso': 'Gaming 1440p',
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_armado.status_code, 200)
        self.assertEqual(resp_armado.json()['costo_estimado_usd'], 7.0)

        # Upgrade solo RAM ($3) -> aplica mínimo $5.00
        resp_min = self.client.post(
            url,
            data=json.dumps({
                'tipo_servicio': 'UPGRADE',
                'cliente_nombre': 'Pedro Gil',
                'cliente_telefono': '04125556677',
                'componentes': ['RAM'],
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_min.status_code, 200)
        self.assertEqual(resp_min.json()['costo_estimado_usd'], 5.0)

        # Upgrade RAM ($3) + Case ($7) -> $10.00
        resp_sum = self.client.post(
            url,
            data=json.dumps({
                'tipo_servicio': 'UPGRADE',
                'cliente_nombre': 'Pedro Gil',
                'cliente_telefono': '04125556677',
                'componentes': ['RAM', 'CASE'],
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_sum.status_code, 200)
        self.assertEqual(resp_sum.json()['costo_estimado_usd'], 10.0)

        # Consulta de ticket devuelve detalles estructurados
        with patch('inventario.views.obtener_tasa_bcv_euro', return_value=1001.18):
            resp_det = self.client.get(
                reverse('inventario:api_orden_detalle', args=[resp_sum.json()['codigo']])
            )
        self.assertEqual(resp_det.status_code, 200)
        det = resp_det.json()
        self.assertEqual(det['tipo_servicio_raw'], 'UPGRADE')
        self.assertEqual(det['costo_estimado_usd'], 10.0)
        self.assertEqual(len(det['detalles_servicio']['componentes']), 2)

    def test_email_notificacion_funciona_para_invitado_con_cliente_email(self):
        from django.core import mail
        from django.test import override_settings

        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            with patch('inventario.emails.threading.Thread') as mock_thread:
                mock_thread.side_effect = lambda target, daemon=True: type(
                    'SyncThread', (), {'start': staticmethod(target)}
                )()
                resp = self.client.post(
                    reverse('inventario:api_solicitar_reparacion'),
                    data=json.dumps({
                        'tipo_servicio': 'DIAGNOSTICO',
                        'cliente_nombre': 'Invitado Email',
                        'cliente_email': 'invitado.test@example.com',
                        'cliente_telefono': '04249998877',
                        'equipo': 'RTX 3080',
                        'falla_reportada': 'Artefactos en pantalla',
                    }),
                    content_type='application/json',
                )
                self.assertEqual(resp.status_code, 200)
                destinatarios = [addr for msg in mail.outbox for addr in msg.to]
                self.assertIn('invitado.test@example.com', destinatarios)




