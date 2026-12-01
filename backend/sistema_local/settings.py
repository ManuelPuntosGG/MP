import os
import dj_database_url
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path):
    """Carga variables desde un archivo .env local sin sobrescribir variables del entorno."""
    if not env_path.is_file():
        return
    try:
        with env_path.open('r', encoding='utf-8') as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, value)
    except OSError:
        pass


# Cargar .env local si existe (en backend/.env o en la raíz del repo)
_load_dotenv_file(BASE_DIR / '.env')
_load_dotenv_file(BASE_DIR.parent / '.env')

# Quick-start development settings - unsuitable for production
SECRET_KEY = os.environ.get('SECRET_KEY')

# DEBUG: True por defecto localmente. Setear "False" en producción en Render.
DEBUG = os.environ.get('DEBUG', 'True') == 'True'

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-dev-key-not-for-production'
    else:
        raise ValueError("SECRET_KEY environment variable is required")

ALLOWED_HOSTS = os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# 🔒 CRÍTICO PARA RENDER: Evita que Django bloquee los formularios
CSRF_TRUSTED_ORIGINS = os.environ.get('CSRF_TRUSTED_ORIGINS', 'http://127.0.0.1:8000').split(',')

# URL base del sitio (para QR, WhatsApp, etc.)
SITE_BASE_URL = os.environ.get('SITE_BASE_URL', 'http://127.0.0.1:8000')

# Application definition
INSTALLED_APPS = [
    'unfold',             # 🎨 Admin con estilo moderno
    'django.contrib.admin', # Dejado solo aquí arriba con su coma
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',          # Para permitir peticiones desde Vite
    'rest_framework',       # Para construir la API
    'storages',             # ¡Corregido! Ya no se fusiona con admin
    'inventario',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware', # Vital para archivos estáticos
    'corsheaders.middleware.CorsMiddleware', # Habilitar CORS
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'sistema_local.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'inventario' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'sistema_local.wsgi.application'

# Autenticación con email
AUTHENTICATION_BACKENDS = ['inventario.auth_backend.EmailBackend', 'django.contrib.auth.backends.ModelBackend']

# Email (consola para desarrollo por defecto, SMTP de Gmail en producción sin costo)
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend' if DEBUG else 'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True') == 'True'
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', 'grupomptech@gmail.com')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'MP Tech <grupomptech@gmail.com>')
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL', 'grupomptech@gmail.com')

# URL del Frontend para enlaces en los correos y redirecciones
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'https://mp-tech-4x0a.onrender.com' if not DEBUG else 'http://localhost:5173')

# Redirigir login required a React (la ruta /login es manejada por el frontend)
LOGIN_URL = '/login'

# Database configuration (Switch automático entre Postgres y SQLite)
DATABASES = {
    'default': dj_database_url.config(
        default='sqlite:///' + str(BASE_DIR / 'db.sqlite3'),
        conn_max_age=600
    )
}

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-co'
TIME_ZONE = 'America/Caracas'
USE_I18N = True
USE_TZ = True


# ==============================================================================
# CONFIGURACIÓN DE ARCHIVOS ESTÁTICOS Y MULTIMEDIA (LOCAL VS SUPABASE)
# ==============================================================================

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

WHITENOISE_MANIFEST_STRICT = False

# Base por defecto para Django 4.2+ (Local)
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage", # 🛠️ CORREGIDO: Quitamos "Manifest"
    },
}
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Si estamos en Render y configuraste el Bucket de Supabase:
if 'AWS_STORAGE_BUCKET_NAME' in os.environ:
    # Cambiamos el backend de almacenamiento local a S3 de Supabase
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
    }
    
    AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_ENDPOINT_URL = os.environ.get('AWS_S3_ENDPOINT_URL') # Ej: https://xyz.supabase.co/storage/v1/s3
    
    AWS_QUERYSTRING_AUTH = False
    AWS_DEFAULT_ACL = None
    AWS_S3_FILE_OVERWRITE = False
    
    # 2. EL TRUCO MAESTRO: Forzar la URL pública nativa de Supabase
    # Si tu endpoint es: https://xyz.supabase.co/storage/v1/s3
    # Convertimos la salida a: xyz.supabase.co/storage/v1/object/public/tu-bucket
    if AWS_S3_ENDPOINT_URL:
        clean_domain = AWS_S3_ENDPOINT_URL.replace('https://', '').replace('http://', '').replace('/storage/v1/s3', '')
        AWS_S3_CUSTOM_DOMAIN = f"{clean_domain}/storage/v1/object/public/{AWS_STORAGE_BUCKET_NAME}"
        
        # Seteamos la URL final
        MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/"

# ==============================================================================
# 🔒 CONFIGURACIÓN DE SEGURIDAD HTTPS (PRODUCCIÓN)
# ==============================================================================
import sys
TESTING = 'test' in sys.argv

if not DEBUG:
    SECURE_SSL_REDIRECT = not TESTING
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'None'
    CSRF_COOKIE_SAMESITE = 'None'


# ==============================================================================
# 🎨 CONFIGURACIÓN AVANZADA DE DJANGO UNFOLD (ESTÉTICA MP TECH + UI-SKILLS)
# ==============================================================================
from django.templatetags.static import static as _static_url
from django.urls import reverse_lazy as _reverse_lazy

UNFOLD = {
    "SITE_HEADER": "MP Tech",
    "SITE_SUBHEADER": "Panel Operativo · Tienda y Taller",
    "SITE_TITLE": "MP Tech Admin",
    "INDEX_TITLE": "Centro de Operaciones",
    "SITE_URL": FRONTEND_URL,
    "SITE_SYMBOL": "memory",
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    "SHOW_BACK_BUTTON": True,
    "DASHBOARD_CALLBACK": "inventario.admin_config.dashboard_callback",
    "ENVIRONMENT": "inventario.admin_config.environment_callback",
    "STYLES": [
        lambda request: _static_url("inventario/css/custom_admin.css"),
    ],
    # Paleta primaria Rose/Cyber-Tech en formato CSS válido para Tailwind v4 (Unfold 0.99+)
    "COLORS": {
        "primary": {
            "50": "rgb(255 241 242)",
            "100": "rgb(255 228 230)",
            "200": "rgb(254 205 211)",
            "300": "rgb(253 164 175)",
            "400": "rgb(251 113 133)",
            "500": "rgb(244 63 94)",
            "600": "rgb(225 29 72)",
            "700": "rgb(190 24 74)",
            "800": "rgb(159 18 57)",
            "900": "rgb(136 19 55)",
            "950": "rgb(76 5 25)",
        },
    },
    # Paleta de comandos rápida (Ctrl+K)
    "COMMAND": {
        "search_models": True,
        "show_history": True,
    },
    # Navegación lateral agrupada por flujo operativo con badges en vivo
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "General",
                "separator": False,
                "collapsible": False,
                "items": [
                    {
                        "title": "Dashboard",
                        "icon": "dashboard",
                        "link": _reverse_lazy("admin:index"),
                    },
                ],
            },
            {
                "title": "Tienda y Redes",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Productos",
                        "icon": "inventory_2",
                        "link": _reverse_lazy("admin:inventario_producto_changelist"),
                        "badge": "inventario.admin_config.badge_productos_alerta",
                    },
                    {
                        "title": "Categorías",
                        "icon": "category",
                        "link": _reverse_lazy("admin:inventario_categoria_changelist"),
                    },
                    {
                        "title": "Pedidos de Catálogo",
                        "icon": "shopping_bag",
                        "link": _reverse_lazy("admin:inventario_pedidocatalogo_changelist"),
                        "badge": "inventario.admin_config.badge_pedidos_catalogo_pendientes",
                    },
                ],
            },
            {
                "title": "Taller Técnico",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Órdenes de Servicio",
                        "icon": "build",
                        "link": _reverse_lazy("admin:inventario_ordenservicio_changelist"),
                        "badge": "inventario.admin_config.badge_reparaciones_activas",
                    },
                ],
            },
            {
                "title": "Importaciones y Finanzas",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Importaciones",
                        "icon": "flight_takeoff",
                        "link": _reverse_lazy("admin:inventario_pedidoimportacion_changelist"),
                        "badge": "inventario.admin_config.badge_importaciones_activas",
                    },
                    {
                        "title": "Pagos",
                        "icon": "payments",
                        "link": _reverse_lazy("admin:inventario_pago_changelist"),
                        "badge": "inventario.admin_config.badge_pagos_pendientes",
                    },
                ],
            },
            {
                "title": "Clientes y Accesos",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Usuarios y Perfiles",
                        "icon": "group",
                        "link": _reverse_lazy("admin:auth_user_changelist"),
                    },
                ],
            },
        ],
    },
    # Pestañas contextuales para saltar en 1 clic entre modelos relacionados
    "TABS": [
        {
            "models": [
                "inventario.producto",
                "inventario.categoria",
            ],
            "items": [
                {
                    "title": "Productos",
                    "link": _reverse_lazy("admin:inventario_producto_changelist"),
                },
                {
                    "title": "Categorías",
                    "link": _reverse_lazy("admin:inventario_categoria_changelist"),
                },
            ],
        },
        {
            "models": [
                "inventario.pedidocatalogo",
                "inventario.pedidoimportacion",
                "inventario.pago",
            ],
            "items": [
                {
                    "title": "Pedidos de Catálogo",
                    "link": _reverse_lazy("admin:inventario_pedidocatalogo_changelist"),
                },
                {
                    "title": "Importaciones",
                    "link": _reverse_lazy("admin:inventario_pedidoimportacion_changelist"),
                },
                {
                    "title": "Pagos",
                    "link": _reverse_lazy("admin:inventario_pago_changelist"),
                },
            ],
        },
    ],
}

# ==============================================================================
# 🚀 CONFIGURACIÓN DE REACT, CORS Y API (DRF)
# ==============================================================================
env_cors = os.environ.get('CORS_ALLOWED_ORIGINS', '')
CORS_ALLOWED_ORIGINS = env_cors.split(',') if env_cors else []

# Agregar siempre los orígenes de desarrollo local de Vite
local_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

for origin in local_origins:
    if origin not in CORS_ALLOWED_ORIGINS:
        CORS_ALLOWED_ORIGINS.append(origin)

CORS_ALLOW_CREDENTIALS = True

# Agregar orígenes de Vite a CSRF si no están presentes
for origin in local_origins:
    if origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(origin)

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny', # Permite lectura pública por defecto
    ],
}

# ==============================================================================
# 🤖 IA DE VISIÓN (GEMINI) Y REDES SOCIALES (INSTAGRAM + WHATSAPP BUSINESS)
# ==============================================================================
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
GEMINI_VISION_MODEL = os.environ.get('GEMINI_VISION_MODEL', 'gemini-3.5-flash-lite')
GEMINI_API_ENDPOINT = os.environ.get('GEMINI_API_ENDPOINT', '')

META_GRAPH_API_VERSION = os.environ.get('META_GRAPH_API_VERSION', 'v22.0')
META_ACCESS_TOKEN = os.environ.get('META_ACCESS_TOKEN', '')
INSTAGRAM_BUSINESS_ACCOUNT_ID = os.environ.get('INSTAGRAM_BUSINESS_ACCOUNT_ID', '')
META_WHATSAPP_CATALOG_ID = os.environ.get('META_WHATSAPP_CATALOG_ID', '')
META_CATALOG_FEED_TOKEN = os.environ.get('META_CATALOG_FEED_TOKEN', '')

# Modo simulación en desarrollo local para probar sin publicar en cuentas reales
SOCIAL_DRY_RUN = os.environ.get('SOCIAL_DRY_RUN', 'True' if DEBUG else 'False') == 'True'

# Plantilla fija oficial de MP Tech para publicaciones en Instagram
INSTAGRAM_CAPTION_TEMPLATE = (
    "{nombre} ~ Precio {precio}\n"
    "💲Precio Publicado en USD (Tasa Euro).\n"
    "🔝Somos MP Tech - Tienda Virtual, alta calificación en Marketplace (✔️98,8%), "
    "síguenos en 📷 Instagram: @mp_tech_vzla | 📞 WS: 0️⃣4️⃣2️⃣4️⃣5️⃣0️⃣2️⃣2️⃣2️⃣9️⃣2️⃣ (SOLO MENSAJES).\n"
    "✅Garantía directa de 120 días.\n"
    "\n"
    "👍Se puede probar con antelación si lo desea.\n"
    "\n"
    "❓Para cualquier duda o inquietud no dude en preguntarnos.\n"
    "💳 Aceptamos BS (Tasa USDT), Divisas, Binance, Wally, Zinli o Zelle.\n"
    "🕑 Entregas desde las 5:00PM de Lunes a Viernes / Sábado y Domingo todo el día.\n"
    "📍 Ubicados en Naguanagua, Tazajal.\n"
    "🛵 Delivery a todo Carabobo (Coste según la zona).\n"
    "🚚 Envíos nacionales a todo el país cobro a destino."
)