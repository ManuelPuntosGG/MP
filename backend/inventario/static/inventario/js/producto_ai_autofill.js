/* ==========================================================================
   MP Tech Admin — Autocompletado inteligente de Producto desde Imagen (Gemini)
   Dual Light/Dark + Accesible (role="status", aria-live="polite", aria-busy)
   ========================================================================== */
(function () {
    'use strict';

    const EXTRACT_ENDPOINT = '/api/admin/extraer-producto-imagen/';

    function getCsrfToken() {
        const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
        if (input && input.value) return input.value;
        const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : '';
    }

    function formatearPrecioCaption(precioStr) {
        const val = parseFloat(precioStr);
        if (Number.isNaN(val)) return '$0';
        return Number.isInteger(val) ? `$${val}` : `$${val.toFixed(2)}`;
    }

    function construirCaptionFijo(nombre, precioStr) {
        const precioFmt = formatearPrecioCaption(precioStr);
        const titulo = (nombre || '').trim() || 'Producto';
        return (
            `${titulo} ~ Precio ${precioFmt}\n` +
            '💲Precio Publicado en USD (Tasa Euro).\n' +
            '🔝Somos MP Tech - Tienda Virtual, alta calificación en Marketplace (✔️98,8%), ' +
            'síguenos en 📷 Instagram: @mp_tech_vzla | 📞 WS: 0️⃣4️⃣2️⃣4️⃣5️⃣0️⃣2️⃣2️⃣2️⃣9️⃣2️⃣ (SOLO MENSAJES).\n' +
            '✅Garantía directa de 120 días.\n' +
            '\n' +
            '👍Se puede probar con antelación si lo desea.\n' +
            '\n' +
            '❓Para cualquier duda o inquietud no dude en preguntarnos.\n' +
            '💳 Aceptamos BS (Tasa USDT), Divisas, Binance, Wally, Zinli o Zelle.\n' +
            '🕑 Entregas desde las 5:00PM de Lunes a Viernes / Sábado y Domingo todo el día.\n' +
            '📍 Ubicados en Naguanagua, Tazajal.\n' +
            '🛵 Delivery a todo Carabobo (Coste según la zona).\n' +
            '🚚 Envíos nacionales a todo el país cobro a destino.'
        );
    }

    function initProductoAI() {
        const imagenInput = document.getElementById('id_imagen');
        const nombreInput = document.getElementById('id_nombre');
        const descripcionInput = document.getElementById('id_descripcion');
        const precioInput = document.getElementById('id_precio');
        const categoriaSelect = document.getElementById('id_categoria');
        const captionInput = document.getElementById('id_caption_instagram');

        // Solo activar en el formulario de añadir/editar Producto
        if (!imagenInput || !nombreInput || !precioInput) return;

        let captionEditadoManualmente = Boolean(captionInput && captionInput.value.trim());

        if (captionInput) {
            captionInput.addEventListener('input', function () {
                captionEditadoManualmente = true;
            });
        }

        function refrescarCaptionSiAuto() {
            if (!captionInput || captionEditadoManualmente) return;
            if (nombreInput.value.trim() || precioInput.value.trim()) {
                captionInput.value = construirCaptionFijo(nombreInput.value, precioInput.value);
            }
        }

        nombreInput.addEventListener('input', refrescarCaptionSiAuto);
        precioInput.addEventListener('input', refrescarCaptionSiAuto);

        // Crear panel dual Light/Dark debajo del input de imagen
        const panel = document.createElement('div');
        panel.id = 'mp-ai-extractor-panel';
        panel.className = 'mp-ai-panel';

        const previewImg = document.createElement('img');
        previewImg.alt = 'Vista previa de la imagen seleccionada';
        previewImg.className = 'mp-ai-preview';

        const controlsWrap = document.createElement('div');
        controlsWrap.className = 'mp-ai-controls';

        const actionRow = document.createElement('div');
        actionRow.className = 'mp-ai-row';

        const extractBtn = document.createElement('button');
        extractBtn.type = 'button';
        extractBtn.className = 'mp-ai-btn';
        extractBtn.setAttribute('aria-label', 'Extraer título, descripción y precio de la imagen con IA');
        extractBtn.textContent = '✨ Extraer datos con IA';

        const statusBadge = document.createElement('span');
        statusBadge.className = 'mp-ai-status';
        statusBadge.setAttribute('role', 'status');
        statusBadge.setAttribute('aria-live', 'polite');
        statusBadge.textContent = 'Sube una imagen promocional y se completarán título, descripción y precio automáticamente.';

        actionRow.appendChild(extractBtn);
        actionRow.appendChild(statusBadge);
        controlsWrap.appendChild(actionRow);

        panel.appendChild(previewImg);
        panel.appendChild(controlsWrap);

        const fieldContainer = imagenInput.closest('.field-imagen') || imagenInput.parentElement;
        if (fieldContainer) {
            fieldContainer.appendChild(panel);
        }

        function setStatus(texto, tipo) {
            statusBadge.textContent = texto;
            statusBadge.dataset.state = tipo || 'idle';
        }

        function highlightField(el) {
            if (!el) return;
            el.classList.add('mp-field-highlight');
            setTimeout(function () {
                el.classList.remove('mp-field-highlight');
            }, 1800);
        }

        let cachedMemoryFile = null;
        let currentPreviewObjectUrl = null;

        /**
         * Clona el archivo seleccionado en un File respaldado 100% en memoria (ArrayBuffer)
         * y lo reasigna al <input type="file"> mediante DataTransfer.
         * Esto evita ERR_UPLOAD_FILE_CHANGED en Chrome Android cuando se edita el formulario
         * o el proveedor content:// / MediaStore invalida o modifica el descriptor original.
         */
        async function congelarArchivoEnMemoria(file) {
            if (!file) {
                cachedMemoryFile = null;
                return null;
            }
            if (file === cachedMemoryFile) {
                return file;
            }
            try {
                const buffer = await file.arrayBuffer();
                const memoryFile = new File(
                    [buffer],
                    file.name || 'producto.jpg',
                    {
                        type: file.type || 'image/jpeg',
                        lastModified: file.lastModified || Date.now(),
                    }
                );
                if (typeof DataTransfer !== 'undefined') {
                    const dt = new DataTransfer();
                    dt.items.add(memoryFile);
                    imagenInput.files = dt.files;
                }
                cachedMemoryFile = memoryFile;
                return memoryFile;
            } catch (_err) {
                cachedMemoryFile = null;
                return file;
            }
        }

        function actualizarVistaPrevia(file) {
            if (currentPreviewObjectUrl) {
                URL.revokeObjectURL(currentPreviewObjectUrl);
                currentPreviewObjectUrl = null;
            }
            if (!file) {
                previewImg.style.display = 'none';
                previewImg.removeAttribute('src');
                return;
            }
            currentPreviewObjectUrl = URL.createObjectURL(file);
            previewImg.src = currentPreviewObjectUrl;
            previewImg.style.display = 'block';
        }

        async function ejecutarExtraccion(forzarSobreescritura, fileOverride) {
            const rawFile = fileOverride || (imagenInput.files && imagenInput.files[0]);
            if (!rawFile) {
                setStatus('Primero selecciona una imagen del producto.', 'error');
                return;
            }

            const file = await congelarArchivoEnMemoria(rawFile);

            extractBtn.disabled = true;
            extractBtn.setAttribute('aria-busy', 'true');
            setStatus('Analizando imagen con Gemini Vision...', 'loading');

            const formData = new FormData();
            formData.append('imagen', file);

            try {
                const response = await fetch(EXTRACT_ENDPOINT, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': getCsrfToken(),
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: formData,
                    credentials: 'same-origin',
                });

                const payload = await response.json();
                if (!response.ok || !payload.success) {
                    throw new Error(payload.error || 'No se pudieron extraer los datos de la imagen.');
                }

                const datos = payload.datos || {};
                const camposLlenados = [];

                if (datos.nombre && (forzarSobreescritura || !nombreInput.value.trim())) {
                    nombreInput.value = datos.nombre;
                    highlightField(nombreInput);
                    camposLlenados.push('Título');
                }
                if (datos.descripcion && descripcionInput && (forzarSobreescritura || !descripcionInput.value.trim())) {
                    descripcionInput.value = datos.descripcion;
                    highlightField(descripcionInput);
                    camposLlenados.push('Descripción');
                }
                if (datos.precio && (forzarSobreescritura || !precioInput.value.trim())) {
                    precioInput.value = datos.precio;
                    highlightField(precioInput);
                    camposLlenados.push('Precio');
                }
                if (datos.categoria_id && categoriaSelect && (forzarSobreescritura || !categoriaSelect.value)) {
                    const optionExists = Array.from(categoriaSelect.options).some(
                        (opt) => String(opt.value) === String(datos.categoria_id)
                    );
                    if (optionExists) {
                        categoriaSelect.value = String(datos.categoria_id);
                        categoriaSelect.dispatchEvent(new Event('change', { bubbles: true }));
                        highlightField(categoriaSelect);
                        camposLlenados.push('Categoría');
                    }
                }
                if (captionInput && (forzarSobreescritura || !captionEditadoManualmente)) {
                    captionInput.value =
                        datos.caption_instagram || construirCaptionFijo(nombreInput.value, precioInput.value);
                    captionEditadoManualmente = false;
                    highlightField(captionInput);
                }

                if (camposLlenados.length > 0) {
                    setStatus(
                        `Autocompletado: ${camposLlenados.join(', ')}. Verifica stock y guarda.`,
                        'success'
                    );
                } else {
                    setStatus(
                        'Lectura completada (los campos ya tenían valores; pulsa el botón para sobrescribir).',
                        'idle'
                    );
                }
            } catch (err) {
                setStatus(err.message, 'error');
            } finally {
                extractBtn.disabled = false;
                extractBtn.removeAttribute('aria-busy');
            }
        }

        imagenInput.addEventListener('change', async function () {
            const rawFile = imagenInput.files && imagenInput.files[0];
            if (!rawFile) {
                cachedMemoryFile = null;
                actualizarVistaPrevia(null);
                return;
            }

            const stableFile = await congelarArchivoEnMemoria(rawFile);
            actualizarVistaPrevia(stableFile);
            ejecutarExtraccion(false, stableFile);
        });

        extractBtn.addEventListener('click', function () {
            ejecutarExtraccion(true, cachedMemoryFile);
        });

        const parentForm = imagenInput.closest('form');
        if (parentForm) {
            parentForm.addEventListener('submit', function () {
                if (
                    cachedMemoryFile &&
                    imagenInput.files &&
                    imagenInput.files.length > 0 &&
                    imagenInput.files[0] !== cachedMemoryFile &&
                    typeof DataTransfer !== 'undefined'
                ) {
                    try {
                        const dt = new DataTransfer();
                        dt.items.add(cachedMemoryFile);
                        imagenInput.files = dt.files;
                    } catch (_err) {
                        // Si no es posible reasignar, continúa el envío normal
                    }
                }
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initProductoAI);
    } else {
        initProductoAI();
    }
})();
