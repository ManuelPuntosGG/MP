import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import api from '../../api/axios';
import {
  MANTENIMIENTO_OPCIONES,
  MantenimientoEquipoOption,
  POLITICA_TRATAMIENTO_DATOS,
  SERVICIOS_ESTANDAR,
  ServiceTabKey,
  UPGRADE_COMPONENTES,
  UPGRADE_PRECIO_MINIMO,
} from './serviciosData';

export interface SolicitudExitoData {
  codigo: string;
  cliente_nombre: string;
  equipo: string;
  tipo_servicio?: string;
  costo_estimado_usd?: number | null;
}

interface SolicitudServicioModalProps {
  isOpen: boolean;
  initialTab: ServiceTabKey;
  user: {
    email?: string;
    nombre_completo?: string;
    telefono?: string;
  } | null;
  onClose: () => void;
  onSuccessRefreshUser: () => void;
  onTrackCode: (codigo: string) => void;
}

interface FormErrors {
  cliente_nombre?: string;
  cliente_email?: string;
  cliente_telefono?: string;
  equipo?: string;
  falla_reportada?: string;
  tipo_equipo?: string;
  acepta_politica_datos?: string;
  tipo_pc?: string;
  componentes?: string;
  general?: string;
}

const MODAL_TABS: { key: ServiceTabKey; shortLabel: string; icon: string }[] = [
  { key: 'DIAGNOSTICO', shortLabel: 'Diagnóstico', icon: 'bi-cpu' },
  { key: 'MANTENIMIENTO', shortLabel: 'Mantenimiento', icon: 'bi-fan' },
  { key: 'SOFTWARE', shortLabel: 'Formateo S.O.', icon: 'bi-window-stack' },
  { key: 'ARMADO_UPGRADE', shortLabel: 'Armado / Upgrade', icon: 'bi-pc-display' },
];

export default function SolicitudServicioModal({
  isOpen,
  initialTab,
  user,
  onClose,
  onSuccessRefreshUser,
  onTrackCode,
}: SolicitudServicioModalProps) {
  const [activeTab, setActiveTab] = useState<ServiceTabKey>(initialTab);

  // Campos comunes
  const [clienteNombre, setClienteNombre] = useState<string>('');
  const [clienteEmail, setClienteEmail] = useState<string>('');
  const [clienteTelefono, setClienteTelefono] = useState<string>('');

  // Diagnóstico / General
  const [equipo, setEquipo] = useState<string>('');
  const [fallaReportada, setFallaReportada] = useState<string>('');

  // Mantenimiento
  const [tipoEquipoMant, setTipoEquipoMant] = useState<MantenimientoEquipoOption['code']>('PC_BASICA');

  // Formateo / Software
  const [requiereRespaldo, setRequiereRespaldo] = useState<boolean>(false);
  const [aceptaPoliticaDatos, setAceptaPoliticaDatos] = useState<boolean>(false);
  const [showPoliticaCompleta, setShowPoliticaCompleta] = useState<boolean>(false);

  // Armado / Upgrade
  const [modoEnsamble, setModoEnsamble] = useState<'ARMADO' | 'UPGRADE'>('ARMADO');
  const [tipoPcArmado, setTipoPcArmado] = useState<'PRODUCTIVIDAD' | 'GAMER'>('GAMER');
  const [presupuestoSugerido, setPresupuestoSugerido] = useState<string>('');
  const [descripcionUso, setDescripcionUso] = useState<string>('');
  const [componentesUpgrade, setComponentesUpgrade] = useState<string[]>(['RAM']);

  // Estado envío y éxito
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [formErrors, setFormErrors] = useState<FormErrors>({});
  const [solicitudExito, setSolicitudExito] = useState<SolicitudExitoData | null>(null);
  const [copiedCode, setCopiedCode] = useState<boolean>(false);
  const [copiedShipping, setCopiedShipping] = useState<boolean>(false);
  const [deliveryMethod, setDeliveryMethod] = useState<'taller' | 'envio' | null>(null);

  // Sincronizar pestaña inicial al abrir el modal
  useEffect(() => {
    if (isOpen) {
      setActiveTab(initialTab);
      setFormErrors({});
      setSolicitudExito(null);
      setDeliveryMethod(null);
    }
  }, [isOpen, initialTab]);

  // Pre-cargar datos del usuario autenticado
  useEffect(() => {
    if (user && isOpen && !solicitudExito) {
      setClienteNombre((prev) => prev || user.nombre_completo || '');
      setClienteEmail((prev) => prev || user.email || '');
      setClienteTelefono((prev) => prev || user.telefono || '');
    }
  }, [user, isOpen, solicitudExito]);

  // Cerrar con Escape y bloquear scroll del documento
  useEffect(() => {
    if (!isOpen) return;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = originalOverflow;
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const mantSeleccionado =
    MANTENIMIENTO_OPCIONES.find((o) => o.code === tipoEquipoMant) || MANTENIMIENTO_OPCIONES[0];

  const upgradeSubtotal = UPGRADE_COMPONENTES.reduce(
    (acc, item) => (componentesUpgrade.includes(item.code) ? acc + item.precio : acc),
    0
  );
  const upgradeTotalEstimado =
    componentesUpgrade.length > 0 ? Math.max(UPGRADE_PRECIO_MINIMO, upgradeSubtotal) : 0;

  const toggleComponenteUpgrade = (code: string) => {
    setComponentesUpgrade((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const resetFormFields = () => {
    setEquipo('');
    setFallaReportada('');
    setRequiereRespaldo(false);
    setAceptaPoliticaDatos(false);
    setShowPoliticaCompleta(false);
    setPresupuestoSugerido('');
    setDescripcionUso('');
    setFormErrors({});
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setFormErrors({});

    // Validación rápida del cliente antes de enviar
    const clientErrors: FormErrors = {};
    if (!clienteNombre.trim()) clientErrors.cliente_nombre = 'Ingresa tu nombre completo.';
    if (!clienteTelefono.trim()) clientErrors.cliente_telefono = 'Ingresa un teléfono / WhatsApp de contacto.';

    if (activeTab === 'DIAGNOSTICO') {
      if (!equipo.trim()) clientErrors.equipo = 'Indica el modelo o descripción del equipo.';
      if (!fallaReportada.trim()) clientErrors.falla_reportada = 'Describe la falla o síntoma.';
    } else if (activeTab === 'SOFTWARE') {
      if (!equipo.trim()) clientErrors.equipo = 'Indica el modelo o descripción del equipo.';
      if (requiereRespaldo && !aceptaPoliticaDatos) {
        clientErrors.acepta_politica_datos =
          'Debes aceptar los Términos y Condiciones de Tratamiento de Datos para incluir respaldo.';
      }
    } else if (activeTab === 'ARMADO_UPGRADE' && modoEnsamble === 'UPGRADE') {
      if (componentesUpgrade.length === 0) {
        clientErrors.componentes = 'Selecciona al menos un componente para instalar o actualizar.';
      }
    }

    if (Object.keys(clientErrors).length > 0) {
      setFormErrors(clientErrors);
      return;
    }

    let payload: Record<string, any> = {
      cliente_nombre: clienteNombre.trim(),
      cliente_email: clienteEmail.trim(),
      cliente_telefono: clienteTelefono.trim(),
    };

    if (activeTab === 'DIAGNOSTICO') {
      payload = {
        ...payload,
        tipo_servicio: 'DIAGNOSTICO',
        equipo: equipo.trim(),
        falla_reportada: fallaReportada.trim(),
      };
    } else if (activeTab === 'MANTENIMIENTO') {
      payload = {
        ...payload,
        tipo_servicio: 'MANTENIMIENTO',
        tipo_equipo: tipoEquipoMant,
        equipo: equipo.trim(),
        falla_reportada: fallaReportada.trim(),
      };
    } else if (activeTab === 'SOFTWARE') {
      payload = {
        ...payload,
        tipo_servicio: 'SOFTWARE',
        equipo: equipo.trim(),
        requiere_respaldo: requiereRespaldo,
        acepta_politica_datos: requiereRespaldo ? aceptaPoliticaDatos : false,
        falla_reportada: fallaReportada.trim(),
      };
    } else if (activeTab === 'ARMADO_UPGRADE' && modoEnsamble === 'ARMADO') {
      payload = {
        ...payload,
        tipo_servicio: 'ARMADO',
        tipo_pc: tipoPcArmado,
        presupuesto_sugerido: presupuestoSugerido.trim(),
        descripcion_uso: descripcionUso.trim(),
        equipo: equipo.trim(),
      };
    } else {
      payload = {
        ...payload,
        tipo_servicio: 'UPGRADE',
        componentes: componentesUpgrade,
        equipo: equipo.trim(),
        falla_reportada: fallaReportada.trim(),
      };
    }

    setSubmitting(true);
    try {
      const response = await api.post('/solicitar-reparacion/', payload);
      if (response.data.success) {
        if (user) onSuccessRefreshUser();
        setSolicitudExito({
          codigo: response.data.codigo,
          cliente_nombre: response.data.cliente_nombre,
          equipo: response.data.equipo,
          tipo_servicio: response.data.tipo_servicio,
          costo_estimado_usd: response.data.costo_estimado_usd,
        });
        resetFormFields();
      }
    } catch (err: any) {
      if (err.response?.data?.errors) {
        setFormErrors(err.response.data.errors);
      } else {
        setFormErrors({
          general: err.response?.data?.error || 'Error al registrar la solicitud de servicio.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const serviceMeta = SERVICIOS_ESTANDAR.find((s) => s.key === activeTab);

  return createPortal(
    <div
      onClick={onClose}
      className="fixed inset-0 bg-black/65 backdrop-blur-sm z-[9999] flex items-center justify-center p-3 sm:p-4 animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="solicitud-modal-title"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 rounded-3xl p-5 sm:p-7 max-w-2xl w-full shadow-2xl relative max-h-[92dvh] overflow-y-auto flex flex-col animate-scale-in tabular-nums"
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Cerrar modal"
          className="absolute top-4 right-4 w-9 h-9 flex items-center justify-center text-gray-400 hover:text-gray-900 dark:hover:text-white rounded-full hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 z-10"
        >
          <i className="bi bi-x-lg text-sm" aria-hidden="true"></i>
        </button>

        {!solicitudExito ? (
          <div>
            <div className="pr-8">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-primary-600 dark:text-primary-400">
                <i className={`bi ${serviceMeta?.icono || 'bi-tools'}`} aria-hidden="true"></i>
                Solicitud de Servicio Técnico
              </span>
              <h2 id="solicitud-modal-title" className="text-xl sm:text-2xl font-black text-gray-900 dark:text-white mt-0.5">
                {serviceMeta?.titulo || 'Solicitar Servicio'}
              </h2>
              <p className="text-xs sm:text-sm text-gray-500 dark:text-gray-400 mt-1 font-medium">
                {serviceMeta?.subtitulo} · <strong className="text-primary-600 dark:text-primary-400">{serviceMeta?.precioBadge}</strong>
              </p>
            </div>

            {/* Selector rápido de tipo de servicio */}
            <div
              className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 p-1.5 bg-gray-100 dark:bg-gray-950 border border-gray-200/70 dark:border-gray-800 rounded-2xl mt-4 mb-5"
              role="tablist"
              aria-label="Tipo de servicio"
            >
              {MODAL_TABS.map((tab) => {
                const isSelected = activeTab === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => {
                      setActiveTab(tab.key);
                      setFormErrors({});
                    }}
                    className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-xl text-xs font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 ${
                      isSelected
                        ? 'bg-primary-600 text-white shadow-sm'
                        : 'text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white hover:bg-white/60 dark:hover:bg-gray-900'
                    }`}
                  >
                    <i className={`bi ${tab.icon}`} aria-hidden="true"></i>
                    <span className="truncate">{tab.shortLabel}</span>
                  </button>
                );
              })}
            </div>

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              {/* Datos de contacto del cliente */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label htmlFor="clienteNombre" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                    Nombre completo *
                  </label>
                  <input
                    id="clienteNombre"
                    type="text"
                    autoComplete="name"
                    required
                    value={clienteNombre}
                    onChange={(e) => setClienteNombre(e.target.value)}
                    className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus:border-primary-500 font-medium"
                    placeholder="Ej. Juan Pérez"
                  />
                  {formErrors.cliente_nombre && (
                    <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                      {formErrors.cliente_nombre}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="clienteTelefono" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                    WhatsApp / Teléfono *
                  </label>
                  <input
                    id="clienteTelefono"
                    type="tel"
                    autoComplete="tel"
                    required
                    value={clienteTelefono}
                    onChange={(e) => setClienteTelefono(e.target.value)}
                    className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus:border-primary-500 font-medium tabular-nums"
                    placeholder="Ej. 04241234567"
                  />
                  {formErrors.cliente_telefono && (
                    <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                      {formErrors.cliente_telefono}
                    </p>
                  )}
                </div>
              </div>

              <div>
                <label htmlFor="clienteEmail" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                  Correo electrónico <span className="font-medium normal-case text-gray-400">(opcional · para recibir notificaciones de tu orden)</span>
                </label>
                <input
                  id="clienteEmail"
                  type="email"
                  autoComplete="email"
                  value={clienteEmail}
                  onChange={(e) => setClienteEmail(e.target.value)}
                  className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus:border-primary-500 font-medium"
                  placeholder="tucorreo@ejemplo.com"
                />
                {formErrors.cliente_email && (
                  <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                    {formErrors.cliente_email}
                  </p>
                )}
              </div>

              {/* FLUJO 1: REVISIÓN Y DIAGNÓSTICO */}
              {activeTab === 'DIAGNOSTICO' && (
                <>
                  <div>
                    <label htmlFor="equipoDiag" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                      Modelo o descripción del equipo *
                    </label>
                    <input
                      id="equipoDiag"
                      type="text"
                      required
                      value={equipo}
                      onChange={(e) => setEquipo(e.target.value)}
                      className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                      placeholder="Ej. Laptop Asus ROG Strix / RTX 3070 EVGA"
                    />
                    {formErrors.equipo && (
                      <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                        {formErrors.equipo}
                      </p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="fallaDiag" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                      Falla reportada *
                    </label>
                    <textarea
                      id="fallaDiag"
                      required
                      rows={3}
                      value={fallaReportada}
                      onChange={(e) => setFallaReportada(e.target.value)}
                      className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium resize-y"
                      placeholder="Describe detalladamente los síntomas, desde cuándo ocurre o si sufrió golpes/líquidos..."
                    />
                    {formErrors.falla_reportada && (
                      <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                        {formErrors.falla_reportada}
                      </p>
                    )}
                  </div>

                  <div className="p-3.5 rounded-2xl bg-gray-50 dark:bg-gray-950/60 border border-gray-200/80 dark:border-gray-800 text-xs text-gray-600 dark:text-gray-300 flex items-start gap-2.5">
                    <i className="bi bi-info-circle-fill text-primary-600 dark:text-primary-400 mt-0.5" aria-hidden="true"></i>
                    <span>
                      Tarifa referencial de revisión: <strong className="text-gray-900 dark:text-white">Desde $0 hasta $5 (+ Reparación)</strong>. Recibirás el presupuesto formal en tu ticket para aprobar o rechazar antes de intervenir.
                    </span>
                  </div>
                </>
              )}

              {/* FLUJO 2: MANTENIMIENTO PREVENTIVO */}
              {activeTab === 'MANTENIMIENTO' && (
                <>
                  <div>
                    <span className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-2">
                      Selecciona el tipo de equipo *
                    </span>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {MANTENIMIENTO_OPCIONES.map((opt) => {
                        const selected = tipoEquipoMant === opt.code;
                        return (
                          <button
                            key={opt.code}
                            type="button"
                            onClick={() => setTipoEquipoMant(opt.code)}
                            aria-pressed={selected}
                            className={`p-3.5 rounded-2xl border text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 ${
                              selected
                                ? 'border-primary-600 bg-primary-50/60 dark:bg-primary-950/30 ring-1 ring-primary-600/40'
                                : 'border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-950 hover:border-gray-300 dark:hover:border-gray-700'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs sm:text-sm font-bold text-gray-900 dark:text-white">
                                {opt.label}
                              </span>
                              <span className="px-2 py-0.5 rounded-lg text-xs font-black bg-primary-600 text-white shrink-0">
                                ${opt.precio}
                              </span>
                            </div>
                            <p className="text-[11px] text-gray-500 dark:text-gray-400 mt-1 font-medium">
                              {opt.detalle}
                            </p>
                          </button>
                        );
                      })}
                    </div>
                    {formErrors.tipo_equipo && (
                      <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                        {formErrors.tipo_equipo}
                      </p>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label htmlFor="equipoMant" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                        Modelo específico <span className="font-medium normal-case text-gray-400">(opcional)</span>
                      </label>
                      <input
                        id="equipoMant"
                        type="text"
                        value={equipo}
                        onChange={(e) => setEquipo(e.target.value)}
                        className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                        placeholder="Ej. Lenovo Legion 5 / PS5"
                      />
                    </div>
                    <div>
                      <label htmlFor="notasMant" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                        Observación <span className="font-medium normal-case text-gray-400">(opcional)</span>
                      </label>
                      <input
                        id="notasMant"
                        type="text"
                        value={fallaReportada}
                        onChange={(e) => setFallaReportada(e.target.value)}
                        className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                        placeholder="Ej. Se calienta en juegos"
                      />
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-amber-50/80 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-xs text-amber-800 dark:text-amber-300 flex items-start gap-2.5">
                    <i className="bi bi-exclamation-triangle-fill shrink-0 mt-0.5" aria-hidden="true"></i>
                    <div>
                      <p className="font-bold">
                        Estimado base seleccionado: ${mantSeleccionado.precio}.00 USD ({mantSeleccionado.label})
                      </p>
                      <p className="mt-0.5 font-medium">
                        Nota: Existe la posibilidad de aplicar sobrecargos si se presenta alguna dificultad adicional para el correcto servicio del equipo (suciedad extrema, tornillería dañada, pads térmicos especiales o metal líquido).
                      </p>
                    </div>
                  </div>
                </>
              )}

              {/* FLUJO 3: FORMATEO DE S.O. + DRIVERS */}
              {activeTab === 'SOFTWARE' && (
                <>
                  <div>
                    <label htmlFor="equipoSoft" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                      Modelo o descripción del equipo *
                    </label>
                    <input
                      id="equipoSoft"
                      type="text"
                      required
                      value={equipo}
                      onChange={(e) => setEquipo(e.target.value)}
                      className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                      placeholder="Ej. Laptop HP 15 / PC Ryzen 5 5600G"
                    />
                    {formErrors.equipo && (
                      <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                        {formErrors.equipo}
                      </p>
                    )}
                  </div>

                  {/* Respaldo Sí / No */}
                  <div className="p-4 rounded-2xl bg-gray-50 dark:bg-gray-950/60 border border-gray-200/80 dark:border-gray-800 space-y-3">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div>
                        <span className="block text-xs font-bold uppercase tracking-wider text-gray-900 dark:text-white">
                          ¿Requiere respaldo de datos previos?
                        </span>
                        <span className="text-[11px] text-gray-500 dark:text-gray-400 font-medium">
                          Tarifa base del formateo: <strong>$12.00 USD</strong> · El respaldo tiene un costo adicional de <strong>$1 por cada 20 GB</strong>.
                        </span>
                      </div>
                      <div className="inline-flex rounded-xl p-1 bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 shrink-0 self-start sm:self-auto">
                        <button
                          type="button"
                          onClick={() => {
                            setRequiereRespaldo(false);
                            setAceptaPoliticaDatos(false);
                          }}
                          aria-pressed={!requiereRespaldo}
                          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                            !requiereRespaldo
                              ? 'bg-primary-600 text-white'
                              : 'text-gray-600 dark:text-gray-400'
                          }`}
                        >
                          No
                        </button>
                        <button
                          type="button"
                          onClick={() => setRequiereRespaldo(true)}
                          aria-pressed={requiereRespaldo}
                          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                            requiereRespaldo
                              ? 'bg-primary-600 text-white'
                              : 'text-gray-600 dark:text-gray-400'
                          }`}
                        >
                          Sí, respaldar
                        </button>
                      </div>
                    </div>

                    {requiereRespaldo && (
                      <div className="pt-3 border-t border-gray-200 dark:border-gray-800 space-y-2.5 animate-fade-in">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-gray-800 dark:text-gray-200">
                            Política de Respaldo y Tratamiento de Datos
                          </span>
                          <button
                            type="button"
                            onClick={() => setShowPoliticaCompleta((v) => !v)}
                            className="text-xs font-bold text-primary-600 dark:text-primary-400 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 rounded"
                          >
                            {showPoliticaCompleta ? 'Ocultar cláusulas' : 'Leer términos completos'}
                          </button>
                        </div>

                        {showPoliticaCompleta && (
                          <div className="p-3.5 rounded-xl bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 max-h-48 overflow-y-auto space-y-2 text-[11px] leading-relaxed text-gray-600 dark:text-gray-300">
                            <p className="font-bold text-gray-900 dark:text-white">
                              {POLITICA_TRATAMIENTO_DATOS.titulo}
                            </p>
                            {POLITICA_TRATAMIENTO_DATOS.clausulas.map((clausula, idx) => (
                              <p key={idx}>{clausula}</p>
                            ))}
                          </div>
                        )}

                        <label className="flex items-start gap-2.5 cursor-pointer select-none">
                          <input
                            type="checkbox"
                            checked={aceptaPoliticaDatos}
                            onChange={(e) => setAceptaPoliticaDatos(e.target.checked)}
                            className="mt-0.5 w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500 shrink-0"
                          />
                          <span className="text-xs text-gray-700 dark:text-gray-300 font-medium leading-snug">
                            Acepto los <strong>Términos y Condiciones de Tratamiento y Respaldo de Datos</strong> (incluyendo el recargo de $1 por cada 20 GB, custodia temporal por 7 días y exención de responsabilidad por fallas del disco, licitud o integridad previa de los archivos).
                          </span>
                        </label>
                        {formErrors.acepta_politica_datos && (
                          <p className="text-xs text-red-500 font-bold" role="alert">
                            {formErrors.acepta_politica_datos}
                          </p>
                        )}
                      </div>
                    )}
                  </div>

                  <div>
                    <label htmlFor="notasSoft" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                      Programas requeridos o detalle <span className="font-medium normal-case text-gray-400">(opcional)</span>
                    </label>
                    <input
                      id="notasSoft"
                      type="text"
                      value={fallaReportada}
                      onChange={(e) => setFallaReportada(e.target.value)}
                      className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                      placeholder="Ej. Windows 11 Pro, Office, suite Adobe o respaldo de carpeta Documentos"
                    />
                  </div>
                </>
              )}

              {/* FLUJO 4: ARMADO DE PC / UPGRADE */}
              {activeTab === 'ARMADO_UPGRADE' && (
                <>
                  {/* Toggle Armado vs Upgrade */}
                  <div className="flex rounded-2xl p-1 bg-gray-100 dark:bg-gray-950 border border-gray-200 dark:border-gray-800">
                    <button
                      type="button"
                      onClick={() => {
                        setModoEnsamble('ARMADO');
                        setFormErrors({});
                      }}
                      aria-pressed={modoEnsamble === 'ARMADO'}
                      className={`flex-1 py-2 px-3 rounded-xl text-xs font-bold transition-colors ${
                        modoEnsamble === 'ARMADO'
                          ? 'bg-white dark:bg-gray-900 text-primary-600 dark:text-primary-400 shadow-sm'
                          : 'text-gray-600 dark:text-gray-400'
                      }`}
                    >
                      <i className="bi bi-pc-display mr-1.5" aria-hidden="true"></i>
                      Armado de PC Completo
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setModoEnsamble('UPGRADE');
                        setFormErrors({});
                      }}
                      aria-pressed={modoEnsamble === 'UPGRADE'}
                      className={`flex-1 py-2 px-3 rounded-xl text-xs font-bold transition-colors ${
                        modoEnsamble === 'UPGRADE'
                          ? 'bg-white dark:bg-gray-900 text-primary-600 dark:text-primary-400 shadow-sm'
                          : 'text-gray-600 dark:text-gray-400'
                      }`}
                    >
                      <i className="bi bi-motherboard mr-1.5" aria-hidden="true"></i>
                      Upgrade / Instalación de Piezas
                    </button>
                  </div>

                  {modoEnsamble === 'ARMADO' ? (
                    <div className="space-y-3.5">
                      <div>
                        <span className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-2">
                          Tipo de PC *
                        </span>
                        <div className="grid grid-cols-2 gap-2.5">
                          {[
                            { code: 'PRODUCTIVIDAD' as const, label: 'Productividad / Oficina', icon: 'bi-briefcase' },
                            { code: 'GAMER' as const, label: 'PC Gamer / Diseño', icon: 'bi-controller' },
                          ].map((pc) => {
                            const selected = tipoPcArmado === pc.code;
                            return (
                              <button
                                key={pc.code}
                                type="button"
                                onClick={() => setTipoPcArmado(pc.code)}
                                aria-pressed={selected}
                                className={`p-3 rounded-2xl border text-left transition-colors flex items-center gap-2.5 ${
                                  selected
                                    ? 'border-primary-600 bg-primary-50/60 dark:bg-primary-950/30 text-primary-700 dark:text-primary-300'
                                    : 'border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-950 text-gray-700 dark:text-gray-300'
                                }`}
                              >
                                <i className={`bi ${pc.icon} text-base`} aria-hidden="true"></i>
                                <span className="text-xs sm:text-sm font-bold">{pc.label}</span>
                              </button>
                            );
                          })}
                        </div>
                        {formErrors.tipo_pc && (
                          <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                            {formErrors.tipo_pc}
                          </p>
                        )}
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                        <div>
                          <label htmlFor="presupuestoArmado" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                            Presupuesto sugerido <span className="font-medium normal-case text-gray-400">(opcional)</span>
                          </label>
                          <input
                            id="presupuestoArmado"
                            type="text"
                            value={presupuestoSugerido}
                            onChange={(e) => setPresupuestoSugerido(e.target.value)}
                            className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                            placeholder="Ej. $650 USD / Ya tengo las piezas"
                          />
                        </div>
                        <div>
                          <label htmlFor="equipoArmado" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                            Plataforma o referencia <span className="font-medium normal-case text-gray-400">(opcional)</span>
                          </label>
                          <input
                            id="equipoArmado"
                            type="text"
                            value={equipo}
                            onChange={(e) => setEquipo(e.target.value)}
                            className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                            placeholder="Ej. AM5 / Intel 14va Gen"
                          />
                        </div>
                      </div>

                      <div>
                        <label htmlFor="usoArmado" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                          Descripción de uso final <span className="font-medium normal-case text-gray-400">(opcional)</span>
                        </label>
                        <textarea
                          id="usoArmado"
                          rows={2}
                          value={descripcionUso}
                          onChange={(e) => setDescripcionUso(e.target.value)}
                          className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium resize-y"
                          placeholder="Ej. Edición 4K, gaming 1440p, AutoCAD, o si ya cuentas con los componentes para ensamblar..."
                        />
                      </div>

                      <div className="p-3 rounded-2xl bg-gray-50 dark:bg-gray-950/60 border border-gray-200/80 dark:border-gray-800 text-xs text-gray-600 dark:text-gray-300">
                        Tarifa base de armado: <strong className="text-gray-900 dark:text-white">Desde $7.00 USD</strong> (incluye montaje, gestión de cables, BIOS/XMP y pruebas iniciales).
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-3.5">
                      <div>
                        <span className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-2">
                          Componentes a instalar / actualizar *
                        </span>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {UPGRADE_COMPONENTES.map((comp) => {
                            const checked = componentesUpgrade.includes(comp.code);
                            return (
                              <label
                                key={comp.code}
                                className={`flex items-center justify-between gap-2 p-3 rounded-xl border cursor-pointer transition-colors ${
                                  checked
                                    ? 'border-primary-600 bg-primary-50/50 dark:bg-primary-950/30'
                                    : 'border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-950'
                                }`}
                              >
                                <span className="flex items-center gap-2.5">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => toggleComponenteUpgrade(comp.code)}
                                    className="w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                                  />
                                  <span className="text-xs sm:text-sm font-bold text-gray-800 dark:text-gray-200">
                                    {comp.label}
                                  </span>
                                </span>
                                <span className="text-xs font-black text-primary-600 dark:text-primary-400">
                                  ${comp.precio}
                                </span>
                              </label>
                            );
                          })}
                        </div>
                        {formErrors.componentes && (
                          <p className="text-xs text-red-500 mt-1 font-bold" role="alert">
                            {formErrors.componentes}
                          </p>
                        )}
                      </div>

                      <div className="p-3.5 rounded-2xl bg-primary-50/60 dark:bg-primary-950/25 border border-primary-200/70 dark:border-primary-900/50 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div className="text-xs text-gray-700 dark:text-gray-300">
                          <span className="font-bold block">Precio mínimo del servicio de Upgrade: $5.00 USD</span>
                          {componentesUpgrade.length > 0 && upgradeSubtotal < UPGRADE_PRECIO_MINIMO && (
                            <span className="text-[11px] text-primary-700 dark:text-primary-300">
                              Suma seleccionada: ${upgradeSubtotal} → se aplica tarifa mínima de $5.
                            </span>
                          )}
                        </div>
                        <div className="text-right shrink-0">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 block">
                            Estimado
                          </span>
                          <span className="text-lg font-black text-primary-600 dark:text-primary-400">
                            ${upgradeTotalEstimado.toFixed(2)} USD
                          </span>
                        </div>
                      </div>

                      <div>
                        <label htmlFor="equipoUpgrade" className="block text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400 mb-1.5">
                          Equipo / detalles adicionales <span className="font-medium normal-case text-gray-400">(opcional)</span>
                        </label>
                        <input
                          id="equipoUpgrade"
                          type="text"
                          value={equipo}
                          onChange={(e) => setEquipo(e.target.value)}
                          className="w-full bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-3.5 py-2.5 text-sm text-gray-900 dark:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 font-medium"
                          placeholder="Ej. PC Ryzen 5 / Cambio a Case Corsair 4000D"
                        />
                      </div>
                    </div>
                  )}
                </>
              )}

              {formErrors.general && (
                <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-600 dark:text-red-400 text-xs font-bold" role="alert">
                  {formErrors.general}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3.5 bg-primary-600 hover:bg-primary-500 text-white font-bold rounded-xl transition-colors shadow-sm disabled:opacity-50 flex items-center justify-center gap-2 text-sm mt-2"
              >
                {submitting ? 'Registrando solicitud...' : 'Generar Orden de Servicio'}
              </button>
            </form>
          </div>
        ) : (
          /* PANTALLA DE ÉXITO + OPCIONES DE ENTREGA */
          <div className="text-left mt-2 tabular-nums">
            <div className="text-center mb-5">
              <div className="w-14 h-14 bg-emerald-50 dark:bg-emerald-950/30 text-emerald-500 rounded-2xl flex items-center justify-center mx-auto mb-3 border border-emerald-200/60 dark:border-emerald-900/50">
                <i className="bi bi-check-lg text-2xl" aria-hidden="true"></i>
              </div>
              <h2 id="solicitud-modal-title" className="text-xl sm:text-2xl font-black text-gray-900 dark:text-white mb-1.5">
                ¡Solicitud Registrada!
              </h2>
              <p className="text-xs sm:text-sm text-gray-500 dark:text-gray-400 leading-relaxed font-medium">
                Hola <strong className="text-gray-800 dark:text-gray-200">{solicitudExito.cliente_nombre}</strong>, hemos registrado tu solicitud de{' '}
                <strong className="text-primary-600 dark:text-primary-400">{solicitudExito.tipo_servicio || 'Servicio Técnico'}</strong> para{' '}
                <strong className="text-gray-800 dark:text-gray-200">{solicitudExito.equipo}</strong>.
              </p>
              {solicitudExito.costo_estimado_usd !== null && solicitudExito.costo_estimado_usd !== undefined && (
                <p className="text-xs font-bold text-emerald-600 dark:text-emerald-400 mt-1.5">
                  Estimado inicial referencial: ${solicitudExito.costo_estimado_usd.toFixed(2)} USD
                </p>
              )}
            </div>

            {/* Código destacado */}
            <div className="text-center mb-5">
              <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500 mb-1.5">
                Código Único de Rastreo
              </p>
              <div className="flex items-center justify-center gap-2 max-w-xs mx-auto bg-primary-50/70 dark:bg-primary-950/30 border border-primary-100 dark:border-primary-900/50 rounded-2xl p-3">
                <span className="font-mono text-2xl font-black tracking-widest text-primary-600 dark:text-primary-400">
                  {solicitudExito.codigo}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard.writeText(solicitudExito.codigo);
                    setCopiedCode(true);
                    setTimeout(() => setCopiedCode(false), 2000);
                  }}
                  className="p-2 hover:bg-primary-100 dark:hover:bg-primary-900/50 rounded-xl text-primary-600 dark:text-primary-400 transition-colors"
                  title="Copiar código"
                  aria-label="Copiar código de rastreo"
                >
                  <i className={`bi ${copiedCode ? 'bi-check2 text-emerald-500' : 'bi-clipboard'}`} aria-hidden="true"></i>
                </button>
              </div>
            </div>

            {/* Opciones de Entrega */}
            <div className="bg-gray-50 dark:bg-gray-950/50 border border-gray-200/80 dark:border-gray-800 rounded-2xl p-4 mb-5">
              <div className="flex items-center gap-2 font-bold text-gray-900 dark:text-white mb-2 text-sm">
                <i className="bi bi-box-seam text-primary-600 dark:text-primary-400" aria-hidden="true"></i>
                ¿Cómo entregarás tu equipo?
              </div>

              <div className="space-y-2 mt-3">
                {/* Opción 1: Taller */}
                <div className="border border-gray-200 dark:border-gray-800 rounded-xl overflow-hidden bg-white dark:bg-gray-900">
                  <button
                    type="button"
                    onClick={() => setDeliveryMethod(deliveryMethod === 'taller' ? null : 'taller')}
                    aria-expanded={deliveryMethod === 'taller'}
                    className={`w-full flex items-center justify-between p-3 text-xs sm:text-sm font-bold text-left transition-colors ${
                      deliveryMethod === 'taller'
                        ? 'text-primary-600 dark:text-primary-400 bg-primary-50/30 dark:bg-primary-950/20'
                        : 'text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800/40'
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      <i className="bi bi-shop" aria-hidden="true"></i> Llevar personalmente al Taller (Naguanagua)
                    </span>
                    <i className={`bi bi-chevron-down transition-transform duration-200 ${deliveryMethod === 'taller' ? 'rotate-180' : ''}`} aria-hidden="true"></i>
                  </button>
                  {deliveryMethod === 'taller' && (
                    <div className="p-3.5 border-t border-gray-100 dark:border-gray-800 animate-slide-down">
                      <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed mb-3 font-medium">
                        Ubicados en Carabobo, Naguanagua, Sector Tazajal, Res. Terrazas de Monte Alegre 1.
                      </p>
                      <a
                        href="https://maps.app.goo.gl/qnHXg1ArB95j4iq4A"
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-primary-50 dark:bg-primary-950/40 text-primary-600 dark:text-primary-400 rounded-xl text-xs font-bold border border-primary-100 dark:border-primary-900/50"
                      >
                        <i className="bi bi-geo-alt-fill" aria-hidden="true"></i> Abrir ubicación en Google Maps
                      </a>
                    </div>
                  )}
                </div>

                {/* Opción 2: Envío */}
                <div className="border border-gray-200 dark:border-gray-800 rounded-xl overflow-hidden bg-white dark:bg-gray-900">
                  <button
                    type="button"
                    onClick={() => setDeliveryMethod(deliveryMethod === 'envio' ? null : 'envio')}
                    aria-expanded={deliveryMethod === 'envio'}
                    className={`w-full flex items-center justify-between p-3 text-xs sm:text-sm font-bold text-left transition-colors ${
                      deliveryMethod === 'envio'
                        ? 'text-primary-600 dark:text-primary-400 bg-primary-50/30 dark:bg-primary-950/20'
                        : 'text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800/40'
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      <i className="bi bi-truck" aria-hidden="true"></i> Envío Nacional (MRW / Tealca / Zoom)
                    </span>
                    <i className={`bi bi-chevron-down transition-transform duration-200 ${deliveryMethod === 'envio' ? 'rotate-180' : ''}`} aria-hidden="true"></i>
                  </button>
                  {deliveryMethod === 'envio' && (
                    <div className="p-3.5 border-t border-gray-100 dark:border-gray-800 space-y-3 animate-slide-down">
                      <div className="p-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-[11px] font-bold text-amber-800 dark:text-amber-300 flex items-start gap-2">
                        <i className="bi bi-info-circle-fill shrink-0 mt-0.5" aria-hidden="true"></i>
                        <span>Los gastos de envío por encomienda (ida y retorno) corren íntegramente por cuenta del cliente.</span>
                      </div>

                      <div className="bg-gray-50 dark:bg-gray-950 border border-gray-200/80 dark:border-gray-800 rounded-xl p-3 relative">
                        <span className="block text-[10px] font-bold uppercase tracking-wider text-gray-400 mb-1.5">
                          Datos del Receptor
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            const datosTexto =
                              'Receptor: Manuel García\nCédula: V-29685051\nTeléfono: 04245022292\nDestino: Valencia';
                            navigator.clipboard.writeText(datosTexto);
                            setCopiedShipping(true);
                            setTimeout(() => setCopiedShipping(false), 2000);
                          }}
                          className="absolute top-2.5 right-2.5 text-xs font-bold px-2.5 py-1 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-600 dark:text-gray-300 flex items-center gap-1"
                        >
                          <i className={`bi ${copiedShipping ? 'bi-check2 text-emerald-500' : 'bi-files'}`} aria-hidden="true"></i>
                          <span>{copiedShipping ? 'Copiado' : 'Copiar'}</span>
                        </button>
                        <div className="space-y-0.5 text-xs text-gray-700 dark:text-gray-300 font-medium">
                          <p><strong className="text-gray-900 dark:text-white">Nombre:</strong> Manuel García</p>
                          <p><strong className="text-gray-900 dark:text-white">Cédula:</strong> V-29685051</p>
                          <p><strong className="text-gray-900 dark:text-white">Teléfono:</strong> 04245022292</p>
                        </div>
                      </div>

                      <div className="space-y-1.5 text-xs text-gray-600 dark:text-gray-400">
                        <p><strong className="text-gray-900 dark:text-white">MRW (Recomendada):</strong> Cód. 0816000 — Av. Bolívar Norte, Valencia</p>
                        <p><strong className="text-gray-900 dark:text-white">Tealca:</strong> Zona Industrial Norte 5208, Valencia</p>
                        <p><strong className="text-gray-900 dark:text-white">Zoom:</strong> Aliado ZOOM Omega Colors, Valencia</p>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <a
                href={`https://wa.me/584245022292?text=${encodeURIComponent(
                  `Hola MP Tech, acabo de registrar una solicitud de ${
                    solicitudExito.tipo_servicio || 'servicio técnico'
                  }. Código: ${solicitudExito.codigo}, Cliente: ${solicitudExito.cliente_nombre}, Equipo: ${solicitudExito.equipo}`
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3.5 flex items-center justify-center gap-2 w-full py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-xl transition-colors text-xs sm:text-sm"
              >
                <i className="bi bi-whatsapp" aria-hidden="true"></i> Notificar Envío o Entrega por WhatsApp
              </a>
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <button
                type="button"
                onClick={() => {
                  const codigo = solicitudExito.codigo;
                  setSolicitudExito(null);
                  onTrackCode(codigo);
                }}
                className="flex-1 py-3 bg-primary-600 hover:bg-primary-500 text-white font-bold rounded-xl transition-colors text-xs sm:text-sm"
              >
                Ver Estado de mi Orden
              </button>
              <button
                type="button"
                onClick={() => {
                  setSolicitudExito(null);
                  onClose();
                }}
                className="py-3 px-5 border border-gray-200 dark:border-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl font-bold transition-colors text-xs sm:text-sm"
              >
                Cerrar
              </button>
            </div>
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}
