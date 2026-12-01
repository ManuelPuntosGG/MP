# Guía de Configuración: Gemini Vision + Instagram + WhatsApp Business (MP Tech)

Esta guía explica cómo obtener y cargar las variables de entorno en **Render** (producción) y en `backend/.env` (desarrollo local) para activar la lectura automática de flyers con IA y la publicación paralela en Instagram y Catálogo de WhatsApp Business.

---

## 1. Variables de Entorno Necesarias

Configura estas variables en tu servicio web de **Render → Environment** (o en `backend/.env` para pruebas locales):

| Variable | Descripción | Ejemplo |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | API Key de Gemini (Google AI Studio o Vertex AI Express Mode `AQ....`) | `AQ.Ab8RN6...` |
| `GEMINI_VISION_MODEL` | Modelo multimodal a usar (opcional, por defecto `gemini-3.5-flash-lite`) | `gemini-3.5-flash-lite` |
| `META_GRAPH_API_VERSION` | Versión de Graph API (opcional, por defecto `v22.0`) | `v22.0` |
| `META_ACCESS_TOKEN` | **System User Access Token permanente** de Meta Business Portfolio | `EAAGm0PX4ZCps...` |
| `INSTAGRAM_BUSINESS_ACCOUNT_ID` | ID numérico de la cuenta Profesional de Instagram (`@mp_tech_vzla`) | `17841400000000000` |
| `META_WHATSAPP_CATALOG_ID` | ID numérico del Catálogo en Meta Commerce Manager vinculado a WhatsApp | `123456789012345` |
| `META_CATALOG_FEED_TOKEN` | *(Opcional)* Token secreto para proteger `/api/feeds/meta-catalog.csv?token=...` | `mptech-feed-2026` |
| `SOCIAL_DRY_RUN` | `True` para simular sin publicar en vivo; **`False`** en producción (Render) | `False` |

> **Importante:** En producción (Render), asegúrate de tener también configuradas las variables de **Supabase S3** (`AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`), ya que Instagram y WhatsApp requieren URLs públicas HTTPS para descargar la imagen del producto.

---

## 2. Cómo Obtener los IDs y el Token Permanente en Meta

### Paso A: Verificar la vinculación de activos en Meta Business Suite
1. Entra a [business.facebook.com/settings](https://business.facebook.com/settings) con tu portafolio empresarial de MP Tech.
2. Verifica que tengas conectados bajo el mismo portafolio:
   - Tu **Página de Facebook** de MP Tech.
   - Tu cuenta profesional de **Instagram** (`@mp_tech_vzla`) vinculada a esa Página.
   - Tu cuenta de **WhatsApp Business**.

### Paso B: Crear y vincular el Catálogo de WhatsApp Business (Meta Commerce Manager)
1. Entra a [business.facebook.com/commerce](https://business.facebook.com/commerce) y crea un **Catálogo de E-commerce** (o abre el que ya tengas).
2. Copia el **ID del Catálogo** (aparece en la barra superior o en la URL) → ese valor va en `META_WHATSAPP_CATALOG_ID`.
3. Para conectarlo con tu app móvil de **WhatsApp Business**:
   - En **Meta Business Settings → Cuentas → Cuentas de WhatsApp** (o desde WhatsApp Business Manager → Catálogo), vincula este catálogo a tu número de WhatsApp Business (`0424-5022292`).
   - *Recuerda:* al vincularlo, la edición manual desde el teléfono se desactiva y **Django Admin pasa a ser tu fuente única de verdad**.
   - *(Opcional)* También puedes registrar en Commerce Manager → Orígenes de datos → **Lista programada (Data Feed)** la URL de respaldo:
     `https://<tu-backend-render>/api/feeds/meta-catalog.csv?token=<META_CATALOG_FEED_TOKEN>`

### Paso C: Crear la App en Meta Developers y el System User Token (sin expiración)
1. Entra a [developers.facebook.com/apps](https://developers.facebook.com/apps) → **Crear App** → selecciona caso de uso **Otros / Negocios (Business)** y asóciala a tu **Meta Business Portfolio**.
2. Agrega el producto **Instagram Graph API** (o Instagram / Marketing API según las opciones visibles).
3. Ve a **Meta Business Settings → Usuarios → Usuarios del sistema (System Users)**:
   - Crea un usuario del sistema con rol **Administrador** (ej. `mptech-backend`).
   - En **Asignar activos**, asígnale control total sobre:
     - Tu **App de Meta Developers**
     - Tu **Página de Facebook**
     - Tu cuenta de **Instagram**
     - Tu **Catálogo de Commerce Manager** (permiso *Administrar catálogo*)
   - Pulsa **Generar nuevo token**, selecciona tu App, marca **Nunca expira** (o larga duración) y habilita los permisos:
     - `instagram_basic`
     - `instagram_content_publish`
     - `pages_show_list`
     - `pages_read_engagement`
     - `catalog_management`
   - Copia ese token → ese valor va en `META_ACCESS_TOKEN`.

### Paso D: Obtener el `INSTAGRAM_BUSINESS_ACCOUNT_ID`
Con el token generado, haz una consulta rápida en Graph API Explorer o con `curl`:
```bash
curl "https://graph.facebook.com/v22.0/me/accounts?fields=id,name,instagram_business_account&access_token=<TU_META_ACCESS_TOKEN>"
```
El campo `instagram_business_account.id` de tu página de MP Tech es el valor exacto para `INSTAGRAM_BUSINESS_ACCOUNT_ID`.

---

## 3. Flujo Diario en Django Admin

1. Entra a `/admin/inventario/producto/add/`.
2. Selecciona la imagen promocional del producto (primer bloque del formulario).
3. En ~2 segundos, **Gemini Vision** leerá automáticamente el **Título**, el **Subtítulo (Descripción)**, el **Precio**, sugerirá la **Categoría** y prellenará el **Caption oficial de MP Tech**.
4. Verifica el precio, ingresa el **Stock** y haz clic en **Guardar** (las casillas *Publicar en Instagram* y *Sincronizar con WhatsApp Business* ya vienen marcadas por defecto).
5. Ambos canales se publican en paralelo en segundo plano y los badges en el listado de productos muestran el estado (`Publicado` / `Error`).
6. Cuando el **stock llegue a 0** (ya sea al editar en Admin o tras una venta en la tienda web), Django marcará el producto como no disponible y actualizará automáticamente el Catálogo de WhatsApp Business a `out of stock` (`inventory = 0`).
