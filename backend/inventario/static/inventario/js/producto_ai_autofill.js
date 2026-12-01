/* ==========================================================================
   MP Tech Admin — Autocompletado inteligente de Producto desde Imagen (Gemini)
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

        // Crear panel de asistencia IA debajo del input de imagen
        const panel = document.createElement('div');
        panel.id = 'mp-ai-extractor-panel';
        panel.style.cssText = [
            'margin-top: 12px',
            'padding: 12px 14px',
            'border-radius: 10px',
            'border: 1px solid rgba(255, 45, 85, 0.35)',
            'background: rgba(255, 45, 85, 0.06)',
            'display: flex',
            'flex-wrap: wrap',
            'align-items: center',
            'gap: 12px',
        ].join(';');

        const previewImg = document.createElement('img');
        previewImg.alt = 'Vista previa local';
        previewImg.style.cssText = [
            'display: none',
            'width: 68px',
            'height: 68px',
            'object-fit: cover',
            'border-radius: 8px',
            'border: 1px solid rgba(255, 45, 85, 0.4)',
        ].join(';');

        const controlsWrap = document.createElement('div');
        controlsWrap.style.cssText = 'display: flex; flex-direction: column; gap: 6px; flex: 1; min-width: 220px;';

        const actionRow = document.createElement('div');
        actionRow.style.cssText = 'display: flex; flex-wrap: wrap; align-items: center; gap: 10px;';

        const extractBtn = document.createElement('button');
        extractBtn.type = 'button';
        extractBtn.textContent = '✨ Extraer datos de la imagen con IA';
        extractBtn.style.cssText = [
            'background: #ff2d55',
            'color: #ffffff',
            'border: none',
            'border-radius: 8px',
            'padding: 8px 14px',
            'font-weight: 700',
            'font-size: 0.82rem',
            'cursor: pointer',
            'transition: opacity 0.15s ease',
        ].join(';');

        const statusBadge = document.createElement('span');
        statusBadge.style.cssText = 'font-size: 0.8rem; color: #a1a1aa;';
        statusBadge.textContent = 'Sube una imagen promocional y se leerán título, descripción y precio automáticamente.';

        actionRow.appendChild(extractBtn);
        actionRow.appendChild(statusBadge);
        controlsWrap.appendChild(actionRow);

        panel.appendChild(previewImg);
        panel.appendChild(controlsWrap);

        // Insertar el panel justo después del contenedor del campo de archivo
        const fieldContainer = imagenInput.closest('.field-imagen') || imagenInput.parentElement;
        if (fieldContainer) {
            fieldContainer.appendChild(panel);
        }

        function setStatus(texto, tipo) {
            statusBadge.textContent = texto;
            if (tipo === 'success') {
                statusBadge.style.color = '#34d399';
            } else if (tipo === 'error') {
                statusBadge.style.color = '#f87171';
            } else if (tipo === 'loading') {
                statusBadge.style.color = '#fbbf24';
            } else {
                statusBadge.style.color = '#a1a1aa';
            }
        }

        function highlightField(el) {
            if (!el) return;
            const prevOutline = el.style.boxShadow;
            el.style.boxShadow = '0 0 0 3px rgba(16, 185, 129, 0.45)';
            setTimeout(function () {
                el.style.boxShadow = prevOutline;
            }, 1800);
        }

        async function ejecutarExtraccion(forzarSobreescritura) {
            const file = imagenInput.files && imagenInput.files[0];
            if (!file) {
                setStatus('Primero selecciona una imagen del producto.', 'error');
                return;
            }

            extractBtn.disabled = true;
            extractBtn.style.opacity = '0.65';
            setStatus('⏳ Analizando imagen con Gemini Vision...', 'loading');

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
                        `✅ Autocompletado: ${camposLlenados.join(', ')}. Verifica stock y guarda.`,
                        'success'
                    );
                } else {
                    setStatus(
                        'ℹ️ Lectura completada (los campos ya tenían valores; pulsa el botón para sobrescribir).',
                        'info'
                    );
                }
            } catch (err) {
                setStatus(`❌ ${err.message}`, 'error');
            } finally {
                extractBtn.disabled = false;
                extractBtn.style.opacity = '1';
            }
        }

        // Vista previa + extracción automática al seleccionar una imagen nueva
        imagenInput.addEventListener('change', function () {
            const file = imagenInput.files && imagenInput.files[0];
            if (!file) {
                previewImg.style.display = 'none';
                return;
            }
            const reader = new FileReader();
            reader.onload = function (ev) {
                previewImg.src = ev.target.result;
                previewImg.style.display = 'block';
            };
            reader.readAsDataURL(file);

            // Al subir imagen en un producto nuevo (o campos vacíos), extraer automáticamente
            ejecutarExtraccion(false);
        });

        // Al pulsar el botón manualmente, siempre permite re-extraer y sobrescribir
        extractBtn.addEventListener('click', function () {
            ejecutarExtraccion(true);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initProductoAI);
    } else {
        initProductoAI();
    }
})();
