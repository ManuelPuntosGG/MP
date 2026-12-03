import decimal
import json
import logging

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import OrdenServicio, UserProfile

logger = logging.getLogger(__name__)

MANTENIMIENTO_TARIFAS = {
    'PC_BASICA': ('PC de Escritorio / Laptop básica / AIO', decimal.Decimal('15.00')),
    'GPU': ('Tarjeta Gráfica', decimal.Decimal('15.00')),
    'GAMER': ('PC Gamer / Laptop Gamer', decimal.Decimal('25.00')),
    'CONSOLA': ('Consola', decimal.Decimal('20.00')),
}

UPGRADE_TARIFAS = {
    'RAM': ('RAM', decimal.Decimal('3.00')),
    'CPU': ('CPU', decimal.Decimal('5.00')),
    'GPU': ('Tarjeta de Video', decimal.Decimal('3.00')),
    'PSU': ('Fuente de Poder', decimal.Decimal('4.00')),
    'CASE': ('Case', decimal.Decimal('7.00')),
}

UPGRADE_MINIMO_USD = decimal.Decimal('5.00')
SOFTWARE_BASE_USD = decimal.Decimal('12.00')
ARMADO_BASE_USD = decimal.Decimal('7.00')


class SolicitudReparacionForm(forms.ModelForm):
    """Formulario unificado para solicitar diagnóstico o servicios técnicos estándar."""

    tipo_servicio = forms.ChoiceField(
        choices=OrdenServicio.TIPOS_SERVICIO,
        required=False,
        initial='DIAGNOSTICO',
    )
    cliente_email = forms.EmailField(required=False)
    equipo = forms.CharField(required=False, max_length=200)
    falla_reportada = forms.CharField(required=False, widget=forms.Textarea)
    tipo_equipo = forms.CharField(required=False)
    requiere_respaldo = forms.BooleanField(required=False)
    acepta_politica_datos = forms.BooleanField(required=False)
    tipo_pc = forms.CharField(required=False)
    componentes = forms.CharField(required=False)

    class Meta:
        model = OrdenServicio
        fields = [
            'tipo_servicio',
            'cliente_nombre',
            'cliente_email',
            'cliente_telefono',
            'equipo',
            'falla_reportada',
        ]
        widgets = {
            'cliente_nombre': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ej. Juan Perez',
            }),
            'cliente_telefono': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ej. 04241234567',
            }),
            'equipo': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ej. Laptop HP Pavilion / RTX 3060 EVGA XC GAMING',
            }),
            'falla_reportada': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 4,
                'placeholder': 'Describe detalladamente el problema...',
            }),
        }

    def __init__(self, data=None, *args, **kwargs):
        self._raw_payload = data if isinstance(data, dict) else {}
        super().__init__(data, *args, **kwargs)
        self._costo_estimado_calculado = None
        self._detalles_servicio = {}

    def clean_cliente_nombre(self):
        nombre = self.cleaned_data.get('cliente_nombre')
        return nombre.strip().title() if nombre else nombre

    def clean_cliente_email(self):
        email = self.cleaned_data.get('cliente_email')
        return email.strip().lower() if email else ''

    def clean_tipo_servicio(self):
        tipo = (self.cleaned_data.get('tipo_servicio') or 'DIAGNOSTICO').strip().upper()
        validos = {code for code, _ in OrdenServicio.TIPOS_SERVICIO}
        if tipo not in validos:
            raise forms.ValidationError("Tipo de servicio no válido.")
        return tipo

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get('tipo_servicio') or 'DIAGNOSTICO'
        equipo = (cleaned.get('equipo') or '').strip()
        falla = (cleaned.get('falla_reportada') or '').strip()
        raw = self._raw_payload

        if tipo == 'DIAGNOSTICO':
            if not equipo:
                self.add_error('equipo', "Indica el modelo o descripción del equipo.")
            if not falla:
                self.add_error('falla_reportada', "Describe el síntoma o falla reportada.")
            self._costo_estimado_calculado = None
            self._detalles_servicio = {
                'modalidad': 'Revisión y Diagnóstico Técnico',
                'rango_referencial': 'Desde $0 hasta $5 (+ Reparación)',
            }

        elif tipo == 'MANTENIMIENTO':
            tipo_equipo = str(raw.get('tipo_equipo') or '').strip().upper()
            if tipo_equipo not in MANTENIMIENTO_TARIFAS:
                self.add_error('tipo_equipo', "Selecciona el tipo de equipo para el mantenimiento.")
                return cleaned
            label_equipo, tarifa = MANTENIMIENTO_TARIFAS[tipo_equipo]
            cleaned['equipo'] = f"{label_equipo} — {equipo}" if equipo else label_equipo
            cleaned['falla_reportada'] = (
                falla
                or f"Mantenimiento preventivo para {label_equipo}. Limpieza, pasta térmica y firmware."
            )
            self._costo_estimado_calculado = tarifa
            self._detalles_servicio = {
                'tipo_equipo': label_equipo,
                'tipo_equipo_code': tipo_equipo,
                'modelo_detalle': equipo,
                'nota_sobrecargos': 'Sujeto a evaluación por dificultad adicional o insumos térmicos especiales.',
            }

        elif tipo == 'SOFTWARE':
            if not equipo:
                self.add_error('equipo', "Indica el modelo o descripción del equipo.")
            requiere_respaldo = bool(raw.get('requiere_respaldo', False))
            acepta_politica = bool(raw.get('acepta_politica_datos', False))
            if requiere_respaldo and not acepta_politica:
                self.add_error(
                    'acepta_politica_datos',
                    "Debes aceptar los Términos y Condiciones de Tratamiento de Datos para solicitar respaldo.",
                )
            respaldo_texto = (
                "Con respaldo de datos ($1 adicional por cada 20 GB). Política de datos aceptada."
                if requiere_respaldo
                else "Sin respaldo de datos."
            )
            cleaned['falla_reportada'] = (
                f"Formateo e instalación de S.O. + Drivers + Programas. {respaldo_texto}"
                + (f" Notas: {falla}" if falla else "")
            )
            self._costo_estimado_calculado = SOFTWARE_BASE_USD
            self._detalles_servicio = {
                'requiere_respaldo': requiere_respaldo,
                'tarifa_respaldo': '$1 por cada 20 GB' if requiere_respaldo else None,
                'acepta_politica_datos': acepta_politica if requiere_respaldo else False,
                'politica_aceptada_en': timezone.now().isoformat() if (requiere_respaldo and acepta_politica) else None,
            }

        elif tipo == 'ARMADO':
            tipo_pc = str(raw.get('tipo_pc') or '').strip().upper()
            tipos_pc_validos = {'PRODUCTIVIDAD': 'Productividad', 'GAMER': 'Gamer'}
            if tipo_pc not in tipos_pc_validos:
                self.add_error('tipo_pc', "Selecciona si el armado es para Productividad o Gamer.")
                return cleaned
            tipo_pc_label = tipos_pc_validos[tipo_pc]
            presupuesto_sugerido = str(raw.get('presupuesto_sugerido') or '').strip()[:50]
            descripcion_uso = str(raw.get('descripcion_uso') or '').strip()[:600]

            cleaned['equipo'] = f"Armado PC {tipo_pc_label}" + (f" ({equipo})" if equipo else "")
            resumen_partes = [f"Armado completo de PC ({tipo_pc_label})."]
            if presupuesto_sugerido:
                resumen_partes.append(f"Presupuesto sugerido: {presupuesto_sugerido}.")
            if descripcion_uso:
                resumen_partes.append(f"Uso final: {descripcion_uso}")
            cleaned['falla_reportada'] = " ".join(resumen_partes)
            self._costo_estimado_calculado = ARMADO_BASE_USD
            self._detalles_servicio = {
                'modalidad': 'Armado de PC Completo',
                'tipo_pc': tipo_pc_label,
                'presupuesto_sugerido': presupuesto_sugerido,
                'descripcion_uso': descripcion_uso,
            }

        elif tipo == 'UPGRADE':
            componentes_raw = raw.get('componentes') or []
            if not isinstance(componentes_raw, list):
                componentes_raw = []
            seleccionados = []
            subtotal = decimal.Decimal('0.00')
            seen = set()
            for comp in componentes_raw:
                code = str(comp).strip().upper()
                if code in UPGRADE_TARIFAS and code not in seen:
                    seen.add(code)
                    label, precio = UPGRADE_TARIFAS[code]
                    subtotal += precio
                    seleccionados.append({'code': code, 'nombre': label, 'precio': float(precio)})

            if not seleccionados:
                self.add_error('componentes', "Selecciona al menos un componente para instalar o actualizar.")
                return cleaned

            total_estimado = max(UPGRADE_MINIMO_USD, subtotal)
            nombres_comp = ", ".join(c['nombre'] for c in seleccionados)
            cleaned['equipo'] = equipo or f"Upgrade PC ({nombres_comp})"[:200]
            cleaned['falla_reportada'] = (
                f"Upgrade / instalación de componentes: {nombres_comp}."
                + (f" Notas: {falla}" if falla else "")
            )
            self._costo_estimado_calculado = total_estimado
            self._detalles_servicio = {
                'modalidad': 'Upgrade de Componentes',
                'componentes': seleccionados,
                'subtotal_componentes': float(subtotal),
                'minimo_aplicado': subtotal < UPGRADE_MINIMO_USD,
            }

        return cleaned

    def save(self, commit=True):
        orden = super().save(commit=False)
        orden.tipo_servicio = self.cleaned_data.get('tipo_servicio') or 'DIAGNOSTICO'
        orden.cliente_email = self.cleaned_data.get('cliente_email') or ''
        orden.costo_estimado_usd = self._costo_estimado_calculado
        orden.detalles_servicio_json = json.dumps(self._detalles_servicio, ensure_ascii=False)
        if commit:
            orden.save()
        return orden


class EmailUserCreationForm(UserCreationForm):
    """Formulario de registro de usuarios con email y teléfono opcional."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'tu@correo.com',
        }),
    )
    telefono = forms.CharField(
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Ej. 04241234567',
        }),
    )

    class Meta:
        model = User
        fields = ('email', 'telefono', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'class': 'form-input',
            'placeholder': 'Contraseña',
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-input',
            'placeholder': 'Confirmar contraseña',
        })
        self.fields['email'].label = 'Correo electrónico'
        self.fields['telefono'].label = 'Teléfono (opcional)'

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            email = email.strip().lower()
            if User.objects.filter(email=email).exists():
                raise forms.ValidationError("Este correo ya está registrado.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        email_normalized = self.cleaned_data['email'].strip().lower()
        user.username = email_normalized
        user.email = email_normalized
        if commit:
            user.save()
            UserProfile.objects.get_or_create(
                usuario=user,
                defaults={'telefono': self.cleaned_data.get('telefono', '')},
            )
        return user


class EmailAuthenticationForm(forms.Form):
    """Formulario de login que usa email en lugar de username."""

    email = forms.EmailField(
        label='Correo electrónico',
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'tu@correo.com',
            'autofocus': True,
        }),
    )
    password = forms.CharField(
        label='Contraseña',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Contraseña',
            'autocomplete': 'current-password',
        }),
    )

    error_messages = {
        'invalid_login': "Correo o contraseña incorrectos.",
        'inactive': "Esta cuenta está inactiva.",
    }

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        email = self.cleaned_data.get('email')
        password = self.cleaned_data.get('password')

        if email is not None and password:
            email = email.strip().lower()
            self.cleaned_data['email'] = email
            self.user_cache = authenticate(
                self.request, username=email, password=password
            )
            if self.user_cache is None:
                raise forms.ValidationError(self.error_messages['invalid_login'])
            self._confirm_login_allowed(self.user_cache)

        return self.cleaned_data

    def _confirm_login_allowed(self, user):
        if not user.is_active:
            raise forms.ValidationError(self.error_messages['inactive'])

    def get_user(self):
        return self.user_cache


class PerfilForm(forms.ModelForm):
    """Formulario para editar el perfil del usuario."""

    telefono = forms.CharField(
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Ej. +584241234567',
        }),
    )
    nombre_completo = forms.CharField(
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Tu nombre completo',
        }),
    )

    class Meta:
        model = User
        fields = ['email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({'class': 'form-input'})
        self.fields['email'].label = 'Correo electrónico'

        if self.instance and self.instance.pk:
            try:
                perfil = self.instance.perfil
                self.fields['telefono'].initial = perfil.telefono
                self.fields['nombre_completo'].initial = perfil.nombre_completo
            except UserProfile.DoesNotExist:
                pass

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save()
            perfil, _ = UserProfile.objects.get_or_create(usuario=user)
            perfil.telefono = self.cleaned_data.get('telefono', '')
            perfil.nombre_completo = self.cleaned_data.get('nombre_completo', '')
            perfil.save()
        return user
