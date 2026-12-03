import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import api from '../api/axios';
import PaymentModal from '../components/PaymentModal';
import SolicitudServicioModal from '../components/servicios/SolicitudServicioModal';
import { SERVICIOS_ESTANDAR, ServiceTabKey } from '../components/servicios/serviciosData';

const STEPPER_STAGES = [
  { key: 'ESPERANDO', label: 'Espera', iconClass: 'bi bi-hourglass-split' },
  { key: 'RECIBIDO', label: 'Recibido', iconClass: 'bi bi-box-seam' },
  { key: 'DIAGNOSTICO', label: 'Diagnóstico', iconClass: 'bi bi-cpu' },
  { key: 'REPUESTOS', label: 'Reparación', iconClass: 'bi bi-tools' },
  { key: 'REPARADO', label: 'Listo', iconClass: 'bi bi-check-circle' },
];

interface Avance {
  fecha: string;
  descripcion: string;
  imagen?: string;
}

interface LineaPresupuesto {
  concepto: string;
  monto: string | number;
}

interface Ticket {
  codigo: string;
  estado: string;
  estado_raw: string;
  equipo: string;
  tipo_servicio?: string;
  tipo_servicio_raw?: string;
  costo_estimado_usd?: number | null;
  detalles_servicio?: Record<string, any>;
  fecha_ingreso: string;
  falla_reportada: string;
  presupuesto_estado_raw: string;
  lineas_presupuesto: LineaPresupuesto[];
  total_usd: number;
  total_ves: number;
  tasa_ves: number;
  estado_pago?: 'PENDIENTE' | 'VERIFICADO' | null;
  avances: Avance[];
}

export default function Rastreo() {
  const { user, orders, refreshUser } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  // Search and Ticket State
  const [buscarCodigo, setBuscarCodigo] = useState<string>('');
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Modal de Solicitud de Servicios
  const [showSolicitar, setShowSolicitar] = useState<boolean>(false);
  const [selectedServiceTab, setSelectedServiceTab] = useState<ServiceTabKey>('DIAGNOSTICO');

  // Confirmación integrada de presupuesto
  const [confirmingReject, setConfirmingReject] = useState<boolean>(false);
  const [presupuestoLoading, setPresupuestoLoading] = useState<boolean>(false);
  const [presupuestoError, setPresupuestoError] = useState<string | null>(null);

  // Lightbox & Modal Pago
  const [lightboxImg, setLightboxImg] = useState<string | null>(null);
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState<boolean>(false);

  // Leer código de la URL (?codigo=XXX, ?solicitar=true, ?servicio=...) al montar
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const codeParam = params.get('codigo');
    if (codeParam) {
      const codeUpper = codeParam.toUpperCase();
      setBuscarCodigo(codeUpper);
      fetchTicket(codeUpper);
    } else {
      setTicket(null);
    }

    const servicioParam = (params.get('servicio') || '').toUpperCase();
    const mapaParam: Record<string, ServiceTabKey> = {
      DIAGNOSTICO: 'DIAGNOSTICO',
      MANTENIMIENTO: 'MANTENIMIENTO',
      SOFTWARE: 'SOFTWARE',
      FORMATEO: 'SOFTWARE',
      ARMADO: 'ARMADO_UPGRADE',
      UPGRADE: 'ARMADO_UPGRADE',
      ARMADO_UPGRADE: 'ARMADO_UPGRADE',
    };
    if (servicioParam && mapaParam[servicioParam]) {
      setSelectedServiceTab(mapaParam[servicioParam]);
    }
    if (params.get('solicitar') === 'true') {
      setShowSolicitar(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);

  // Cerrar lightbox con Escape
  useEffect(() => {
    if (!lightboxImg) return;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setLightboxImg(null);
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = originalOverflow;
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [lightboxImg]);

  // Polling de 30 segundos si el ticket está activo
  useEffect(() => {
    if (!ticket) return;
    const isTerminated = ticket.estado_raw === 'ENTREGADO' || ticket.estado_raw === 'CANCELADO';
    if (isTerminated) return;

    const interval = setInterval(() => {
      silentFetchTicket(ticket.codigo);
    }, 30000);

    return () => clearInterval(interval);
  }, [ticket]);

  const fetchTicket = async (code: string) => {
    setLoading(true);
    setError(null);
    setConfirmingReject(false);
    setPresupuestoError(null);
    try {
      const response = await api.get(`/ordenes/${code}/`);
      setTicket(response.data);
    } catch (err: any) {
      setTicket(null);
      setError(err.response?.data?.error || 'No se encontró ninguna orden con ese código.');
    } finally {
      setLoading(false);
    }
  };

  const silentFetchTicket = async (code: string) => {
    try {
      const response = await api.get(`/ordenes/${code}/`);
      setTicket(response.data);
    } catch (err) {
      console.error('Error polling ticket updates:', err);
    }
  };

  const handleBuscar = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!buscarCodigo.trim()) return;
    const codeClean = buscarCodigo.trim().toUpperCase();
    navigate(`?codigo=${codeClean}`);
  };

  const abrirModalServicio = (tab: ServiceTabKey) => {
    setSelectedServiceTab(tab);
    setShowSolicitar(true);
  };

  const handleResponderPresupuesto = async (accion: 'aprobar' | 'rechazar') => {
    if (!ticket) return;
    setPresupuestoLoading(true);
    setPresupuestoError(null);

    try {
      const response = await api.post('/responder-presupuesto/', {
        codigo: ticket.codigo,
        accion,
      });

      if (response.data.success) {
        setConfirmingReject(false);
        fetchTicket(ticket.codigo);
      }
    } catch (err: any) {
      setPresupuestoError(
        err.response?.data?.error || 'Error al procesar tu respuesta al presupuesto.'
      );
    } finally {
      setPresupuestoLoading(false);
    }
  };

  const getStageIndex = (estadoRaw: string) => {
    const list = ['ESPERANDO', 'RECIBIDO', 'DIAGNOSTICO', 'REPUESTOS', 'REPARADO', 'ENTREGADO'];
    return list.indexOf(estadoRaw);
  };

  const currentStageIndex = ticket ? getStageIndex(ticket.estado_raw) : -1;

  return (
    <div className="relative overflow-hidden pb-16">
      {/* Background glow */}
      <div
        className="absolute top-0 left-1/2 -translate-x-1/2 w-full max-w-2xl h-80 bg-primary-600/8 dark:bg-primary-600/12 blur-3xl rounded-full pointer-events-none"
        aria-hidden="true"
      />

      <div className="relative max-w-7xl mx-auto py-8 px-4 sm:px-6 lg:px-8 animate-fade-in">
        {/* Cabecera */}
        <div className="flex flex-col md:flex-row md:items-end justify-between mb-7 gap-4">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white dark:bg-gray-900 border border-gray-200/80 dark:border-gray-800 text-[11px] font-bold text-gray-600 dark:text-gray-300 shadow-xs mb-3">
              <span className="w-2 h-2 rounded-full bg-primary-600" aria-hidden="true" />
              <span>Laboratorio Técnico &amp; Soporte Especializado</span>
            </div>
            <h1 className="text-3xl md:text-4xl font-black tracking-tight text-gray-900 dark:text-white">
              Servicios y <span className="text-primary-600 dark:text-primary-400">Rastreo</span>
            </h1>
            <p className="text-gray-500 dark:text-gray-400 text-sm mt-1.5 font-medium max-w-2xl">
              Conoce nuestros servicios técnicos estándar con precios transparentes, registra tu equipo en línea o consulta el progreso en tiempo real con tu código de ticket.
            </p>
          </div>
          {!ticket && (
            <button
              type="button"
              onClick={() => abrirModalServicio('DIAGNOSTICO')}
              className="self-start md:self-auto inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-primary-600 hover:bg-primary-500 text-white shadow-sm shadow-primary-600/20 text-xs sm:text-sm font-bold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500"
            >
              <i className="bi bi-file-earmark-plus" aria-hidden="true"></i>
              Solicitar Servicio Técnico
            </button>
          )}
        </div>

        {/* 1. Vista Principal (Rastreo + Catálogo de Servicios Estándar) */}
        {!ticket && (
          <div className="space-y-10">
            {/* Buscador de Orden + Órdenes Recientes */}
            <section
              aria-label="Rastrear orden por código"
              className="bg-white dark:bg-gray-900 border border-gray-200/80 dark:border-gray-800 rounded-3xl p-5 sm:p-7 shadow-sm"
            >
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
                <div className="lg:max-w-md">
                  <div className="flex items-center gap-2.5 mb-1.5">
                    <span className="w-9 h-9 rounded-xl bg-primary-50 dark:bg-primary-950/40 text-primary-600 dark:text-primary-400 flex items-center justify-center border border-primary-100 dark:border-primary-900/50">
                      <i className="bi bi-search text-sm" aria-hidden="true"></i>
                    </span>
                    <h2 className="text-lg font-black text-gray-900 dark:text-white">
                      Rastrear Orden en Vivo
                    </h2>
                  </div>
                  <p className="text-xs sm:text-sm text-gray-500 dark:text-gray-400 font-medium">
                    ¿Ya ingresaste un equipo? Escribe el código de tu ticket para ver avances, fotos y presupuesto.
                  </p>
                </div>

                <form onSubmit={handleBuscar} className="flex flex-col sm:flex-row gap-2.5 flex-1 lg:max-w-lg">
                  <input
                    type="text"
                    required
                    aria-label="Código de rastreo"
                    value={buscarCodigo}
                    onChange={(e) => setBuscarCodigo(e.target.value.toUpperCase())}
                    className="flex-grow bg-gray-50 dark:bg-gray-950 border border-gray-200 dark:border-gray-800 rounded-xl px-4 py-3 text-gray-900 dark:text-white placeholder-gray-400 font-mono font-bold tracking-widest text-center sm:text-left uppercase tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus:border-primary-500 transition-colors"
                    placeholder="Ej. A1B2C3D4"
                  />
                  <button
                    type="submit"
                    disabled={loading || !buscarCodigo.trim()}
                    className="bg-primary-600 hover:bg-primary-500 text-white font-bold py-3 px-6 rounded-xl transition-colors flex items-center justify-center gap-2 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-primary-500 dark:focus-visible:ring-offset-gray-900 disabled:opacity-50 shrink-0"
                  >
                    {loading ? (
                      <svg className="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                      </svg>
                    ) : (
                      <i className="bi bi-search text-sm" aria-hidden="true"></i>
                    )}
                    <span>Consultar</span>
                  </button>
                </form>
              </div>

              {error && (
                <div
                  className="mt-4 p-3.5 rounded-xl bg-red-50 dark:bg-red-950/30 text-red-600 dark:text-red-400 border border-red-200 dark:border-red-900/50 text-xs sm:text-sm font-bold flex items-center gap-2 animate-fade-in"
                  role="alert"
                >
                  <i className="bi bi-exclamation-triangle-fill flex-shrink-0" aria-hidden="true"></i>
                  <span>{error}</span>
                </div>
              )}

              {/* Acceso directo a órdenes del usuario autenticado */}
              {user && orders.ordenes && orders.ordenes.length > 0 && (
                <div className="mt-5 pt-5 border-t border-gray-100 dark:border-gray-800">
                  <p className="text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500 mb-3">
                    Tus órdenes recientes ({orders.ordenes.length})
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                    {orders.ordenes.slice(0, 4).map((o) => (
                      <button
                        key={o.codigo}
                        type="button"
                        onClick={() => navigate(`?codigo=${o.codigo}`)}
                        className="flex items-center justify-between p-3 rounded-xl bg-gray-50 dark:bg-gray-950 hover:bg-primary-50/50 dark:hover:bg-primary-950/20 border border-gray-200/70 dark:border-gray-800 hover:border-primary-300 dark:hover:border-primary-800 transition-colors text-left"
                      >
                        <div className="min-w-0 pr-2">
                          <span className="font-mono text-xs font-black text-primary-600 dark:text-primary-400 block tabular-nums">
                            {o.codigo}
                          </span>
                          <span className="text-xs font-bold text-gray-800 dark:text-gray-200 truncate block">
                            {o.equipo || 'Equipo en servicio'}
                          </span>
                        </div>
                        <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-md bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 shrink-0">
                          {o.estado}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </section>

            {/* Catálogo Informativo de los 4 Servicios Estándar */}
            <section aria-label="Nuestros servicios técnicos estándar" className="space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
                <div>
                  <h2 className="text-2xl font-black text-gray-900 dark:text-white tracking-tight">
                    Nuestros <span className="text-primary-600 dark:text-primary-400">Servicios Estándar</span>
                  </h2>
                  <p className="text-xs sm:text-sm text-gray-500 dark:text-gray-400 font-medium mt-1">
                    Selecciona el procedimiento que necesitas para ver requisitos, estimar tu tarifa y generar tu orden al instante.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {SERVICIOS_ESTANDAR.map((servicio) => (
                  <article
                    key={servicio.key}
                    className="bg-white dark:bg-gray-900 border border-gray-200/80 dark:border-gray-800 rounded-3xl overflow-hidden shadow-sm hover:border-primary-300 dark:hover:border-primary-800/70 transition-colors duration-200 flex flex-col group"
                  >
                    {/* Imagen de referencia con badge de precio */}
                    <div className="relative h-48 sm:h-52 overflow-hidden bg-gray-900">
                      <img
                        src={servicio.imagen}
                        alt={servicio.imagenAlt}
                        loading="lazy"
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                      />
                      <div
                        className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/30 to-transparent"
                        aria-hidden="true"
                      />
                      <span className="absolute top-3.5 right-3.5 px-3 py-1 rounded-full bg-primary-600 text-white text-xs font-black tracking-wide shadow-md tabular-nums">
                        {servicio.precioBadge}
                      </span>
                      <div className="absolute bottom-3.5 left-4 right-4 flex items-center gap-2.5 text-white">
                        <span className="w-9 h-9 rounded-xl bg-white/15 backdrop-blur-md border border-white/20 flex items-center justify-center shrink-0">
                          <i className={`bi ${servicio.icono} text-base`} aria-hidden="true"></i>
                        </span>
                        <div className="min-w-0">
                          <h3 className="text-lg font-black leading-tight truncate">
                            {servicio.titulo}
                          </h3>
                          <p className="text-xs text-gray-200 font-medium truncate">
                            {servicio.subtitulo}
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Procedimiento, beneficios y CTA */}
                    <div className="p-5 sm:p-6 flex flex-col flex-1 justify-between gap-5">
                      <div className="space-y-4">
                        <p className="text-sm text-gray-600 dark:text-gray-300 leading-relaxed font-medium text-pretty">
                          {servicio.descripcion}
                        </p>

                        <ul className="space-y-2">
                          {servicio.beneficios.map((item, idx) => (
                            <li key={idx} className="flex items-start gap-2 text-xs text-gray-600 dark:text-gray-400 font-medium">
                              <i className="bi bi-check-circle-fill text-emerald-500 mt-0.5 shrink-0" aria-hidden="true"></i>
                              <span>{item}</span>
                            </li>
                          ))}
                        </ul>
                      </div>

                      <button
                        type="button"
                        onClick={() => abrirModalServicio(servicio.key)}
                        className="w-full py-3 px-4 rounded-xl bg-primary-50 dark:bg-primary-950/30 text-primary-600 dark:text-primary-400 border border-primary-100 dark:border-primary-900/50 hover:bg-primary-600 hover:text-white dark:hover:bg-primary-600 dark:hover:text-white font-bold text-xs sm:text-sm transition-colors flex items-center justify-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500"
                      >
                        <span>{servicio.ctaLabel}</span>
                        <i className="bi bi-arrow-right" aria-hidden="true"></i>
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          </div>
        )}

        {/* Modal Especializado de Solicitud de Servicios */}
        <SolicitudServicioModal
          isOpen={showSolicitar}
          initialTab={selectedServiceTab}
          user={user}
          onClose={() => setShowSolicitar(false)}
          onSuccessRefreshUser={() => refreshUser()}
          onTrackCode={(codigo) => {
            setBuscarCodigo(codigo);
            setShowSolicitar(false);
            navigate(`?codigo=${codigo}`);
          }}
        />

        {/* 2. Detalle del Ticket Encontrado */}
        {ticket && (
          <div className="space-y-6 max-w-5xl mx-auto animate-slide-up tabular-nums">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => {
                  setTicket(null);
                  setBuscarCodigo('');
                  navigate(location.pathname);
                }}
                className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-bold text-gray-500 hover:text-primary-600 dark:hover:text-primary-400 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 rounded-lg px-2 py-1 -ml-2"
              >
                <i className="bi bi-arrow-left" aria-hidden="true"></i>
                Volver a Servicios y Rastreo
              </button>

              {!['ENTREGADO', 'CANCELADO'].includes(ticket.estado_raw) && (
                <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-gray-500 dark:text-gray-400">
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" aria-hidden="true" />
                  Sincronización en vivo
                </span>
              )}
            </div>

            {/* Tarjeta de Progreso Principal */}
            <div className="bg-white dark:bg-gray-900 border border-gray-200/80 dark:border-gray-800 rounded-3xl p-6 sm:p-8 shadow-sm">
              {/* Header del Ticket */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-gray-100 dark:border-gray-800 mb-6 gap-3">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-primary-600 dark:text-primary-400">
                    {ticket.tipo_servicio || 'Orden de Servicio Técnico'}
                  </span>
                  <h2 className="text-2xl font-black text-gray-900 dark:text-white mt-0.5 font-mono">
                    {ticket.codigo}
                  </h2>
                </div>
                <span
                  className={`inline-flex self-start sm:self-auto px-3.5 py-1.5 rounded-full text-xs font-bold tracking-wider border uppercase ${
                    ticket.estado_raw === 'REPARADO' || ticket.estado_raw === 'ENTREGADO'
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-400 dark:border-emerald-900/50'
                      : ticket.estado_raw === 'CANCELADO'
                      ? 'bg-red-50 text-red-700 border-red-200 dark:bg-red-950/30 dark:text-red-400 dark:border-red-900/50'
                      : ticket.estado_raw === 'DIAGNOSTICO' || ticket.estado_raw === 'REPUESTOS'
                      ? 'bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/30 dark:text-blue-400 dark:border-blue-900/50'
                      : 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/30 dark:text-amber-400 dark:border-amber-900/50'
                  }`}
                  role="status"
                >
                  {ticket.estado}
                </span>
              </div>

              {/* Renderizar Stepper o Caja de Cancelación */}
              {ticket.estado_raw === 'CANCELADO' ? (
                <div className="bg-red-50/70 dark:bg-red-950/25 border border-red-200 dark:border-red-900/40 rounded-2xl p-5 mb-8 flex items-start gap-3.5">
                  <div className="w-10 h-10 bg-red-100 dark:bg-red-900/50 text-red-600 dark:text-red-400 rounded-xl flex items-center justify-center flex-shrink-0">
                    <i className="bi bi-x-octagon text-lg" aria-hidden="true"></i>
                  </div>
                  <div>
                    <h3 className="font-black text-red-800 dark:text-red-400 text-base mb-1">
                      Orden Cerrada / Sin Reparación
                    </h3>
                    <p className="text-xs sm:text-sm text-red-700 dark:text-red-300 leading-relaxed font-medium">
                      Esta orden ha sido cerrada. Revisa las observaciones técnicas detalladas en la bitácora inferior.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="relative mb-8 py-2" aria-label="Progreso de la reparación">
                  <div className="block relative">
                    <div className="absolute top-5 sm:top-6 left-[10%] right-[10%] h-0.5 bg-gray-200 dark:bg-gray-800 z-0">
                      <div
                        className="h-full bg-primary-600 transition-[width] duration-500"
                        style={{
                          width: `${Math.min(
                            100,
                            (Math.max(0, currentStageIndex) / (STEPPER_STAGES.length - 1)) * 100
                          )}%`,
                        }}
                        aria-hidden="true"
                      />
                    </div>

                    <div className="flex justify-between items-start sm:items-center relative z-10">
                      {STEPPER_STAGES.map((stage, idx) => {
                        const isCompleted = idx < currentStageIndex;
                        const isActive = idx === currentStageIndex;
                        return (
                          <div
                            key={stage.key}
                            className="flex flex-col items-center flex-1 px-0.5"
                            aria-current={isActive ? 'step' : undefined}
                          >
                            <div
                              className={`w-10 h-10 sm:w-12 sm:h-12 rounded-full flex items-center justify-center text-sm sm:text-base font-bold border transition-colors duration-200 ${
                                isCompleted
                                  ? 'bg-primary-600 border-primary-600 text-white shadow-sm'
                                  : isActive
                                  ? 'bg-white dark:bg-gray-900 border-primary-600 text-primary-600 dark:text-primary-400 ring-4 ring-primary-50 dark:ring-primary-950/40'
                                  : 'bg-gray-50 dark:bg-gray-950 border-gray-200 dark:border-gray-800 text-gray-400 dark:text-gray-600'
                              }`}
                            >
                              <i
                                className={`${stage.iconClass} ${
                                  isCompleted
                                    ? 'text-white'
                                    : isActive
                                    ? 'text-primary-600 dark:text-primary-400'
                                    : 'text-gray-400 dark:text-gray-600'
                                }`}
                                aria-hidden="true"
                              ></i>
                            </div>
                            <span
                              className={`text-[10px] sm:text-xs font-bold uppercase tracking-wider mt-2.5 text-center leading-tight ${
                                isActive
                                  ? 'text-primary-600 dark:text-primary-400'
                                  : isCompleted
                                  ? 'text-gray-700 dark:text-gray-300'
                                  : 'text-gray-400 dark:text-gray-600'
                              }`}
                            >
                              {stage.label}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}

              {/* Resumen del Dispositivo y Servicio */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 bg-gray-50 dark:bg-gray-950/50 border border-gray-200/60 dark:border-gray-800 p-5 rounded-2xl mb-6">
                <div className="flex items-start gap-3">
                  <div className="w-9 h-9 rounded-xl bg-primary-50 dark:bg-primary-950/40 text-primary-600 dark:text-primary-400 flex items-center justify-center shrink-0">
                    <i className="bi bi-cpu text-base" aria-hidden="true"></i>
                  </div>
                  <div>
                    <span className="block text-[11px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
                      Dispositivo / Hardware
                    </span>
                    <span className="text-sm font-bold text-gray-900 dark:text-white mt-0.5 block">
                      {ticket.equipo}
                    </span>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <div className="w-9 h-9 rounded-xl bg-primary-50 dark:bg-primary-950/40 text-primary-600 dark:text-primary-400 flex items-center justify-center shrink-0">
                    <i className="bi bi-calendar-event text-base" aria-hidden="true"></i>
                  </div>
                  <div>
                    <span className="block text-[11px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
                      Fecha de Ingreso
                    </span>
                    <span className="text-sm font-bold text-gray-900 dark:text-white mt-0.5 block">
                      {new Date(ticket.fecha_ingreso).toLocaleDateString('es-ES', {
                        day: 'numeric',
                        month: 'long',
                        year: 'numeric',
                      })}
                    </span>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <div className="w-9 h-9 rounded-xl bg-primary-50 dark:bg-primary-950/40 text-primary-600 dark:text-primary-400 flex items-center justify-center shrink-0">
                    <i className="bi bi-tag text-base" aria-hidden="true"></i>
                  </div>
                  <div>
                    <span className="block text-[11px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
                      Estimado Inicial Referencial
                    </span>
                    <span className="text-sm font-bold text-gray-900 dark:text-white mt-0.5 block">
                      {ticket.costo_estimado_usd !== null && ticket.costo_estimado_usd !== undefined
                        ? `$${ticket.costo_estimado_usd.toFixed(2)} USD`
                        : 'Sujeto a diagnóstico ($0–$5)'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Detalle / Falla Declarada */}
              <div className="border border-gray-200/80 dark:border-gray-800 rounded-2xl p-5 mb-6 space-y-3">
                <h3 className="flex items-center gap-2 text-xs font-bold text-gray-900 dark:text-white uppercase tracking-wider">
                  <i className="bi bi-clipboard-check text-primary-600 dark:text-primary-400 text-sm" aria-hidden="true"></i> Detalle de Solicitud / Falla Reportada
                </h3>
                <p className="text-sm text-gray-600 dark:text-gray-300 leading-relaxed font-medium">
                  {ticket.falla_reportada || 'Sin descripción adicional.'}
                </p>
                {ticket.detalles_servicio && Array.isArray(ticket.detalles_servicio.componentes) && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {ticket.detalles_servicio.componentes.map((c: any) => (
                      <span
                        key={c.code}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-primary-50 dark:bg-primary-950/30 border border-primary-100 dark:border-primary-900/50 text-xs font-bold text-primary-700 dark:text-primary-300"
                      >
                        {c.nombre} (${Number(c.precio).toFixed(2)})
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Relación de Presupuesto */}
              {ticket.presupuesto_estado_raw !== 'SIN_PRESUPUESTO' && (
                <div className="border border-gray-200/80 dark:border-gray-800 rounded-2xl p-5 sm:p-6 mb-6 bg-gray-50/30 dark:bg-gray-950/30">
                  <h3 className="flex items-center gap-2 text-xs font-bold text-gray-900 dark:text-white uppercase tracking-wider mb-4">
                    <i className="bi bi-cash-coin text-emerald-600 dark:text-emerald-400 text-base" aria-hidden="true"></i> Presupuesto de Servicio
                  </h3>

                  <div className="overflow-x-auto mb-5">
                    <table className="w-full text-left border-collapse tabular-nums">
                      <thead>
                        <tr className="border-b border-gray-200 dark:border-gray-800 text-xs font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">
                          <th className="pb-2.5">Concepto / Repuesto</th>
                          <th className="pb-2.5 text-right">Monto ($)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800/50 text-sm font-semibold">
                        {ticket.lineas_presupuesto.map((linea, idx) => (
                          <tr key={idx}>
                            <td className="py-2.5 text-gray-600 dark:text-gray-300">{linea.concepto}</td>
                            <td className="py-2.5 text-right text-gray-900 dark:text-white font-bold">
                              ${parseFloat(linea.monto.toString()).toFixed(2)}
                            </td>
                          </tr>
                        ))}
                        <tr className="font-bold text-base border-t-2 border-gray-200 dark:border-gray-800">
                          <td className="pt-3.5 text-gray-900 dark:text-white">Total Presupuestado:</td>
                          <td className="pt-3.5 text-right text-primary-600 dark:text-primary-500 font-black">
                            ${ticket.total_usd.toFixed(2)}
                            <span className="block text-xs text-gray-500 dark:text-gray-400 font-semibold mt-0.5">
                              ≈ {ticket.total_ves.toFixed(2)} Bs
                            </span>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  {presupuestoError && (
                    <div className="mb-4 p-3 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-600 dark:text-red-400 text-xs font-bold" role="alert">
                      {presupuestoError}
                    </div>
                  )}

                  {/* Acciones de Presupuesto */}
                  {ticket.presupuesto_estado_raw === 'PENDIENTE' &&
                    !['REPARADO', 'ENTREGADO', 'CANCELADO'].includes(ticket.estado_raw) && (
                      <div className="space-y-3">
                        {!confirmingReject ? (
                          <>
                            <p className="text-xs text-gray-500 dark:text-gray-400 leading-relaxed font-medium">
                              Aprueba el presupuesto para iniciar la ejecución de tu servicio, o recházalo para retirarlo sin cargos adicionales de reparación.
                            </p>
                            <div className="flex flex-col sm:flex-row gap-2.5">
                              <button
                                type="button"
                                disabled={presupuestoLoading}
                                onClick={() => handleResponderPresupuesto('aprobar')}
                                className="flex-1 py-3 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-xl transition-colors shadow-sm flex items-center justify-center gap-1.5 text-xs sm:text-sm disabled:opacity-50"
                              >
                                <i className="bi bi-check-circle-fill" aria-hidden="true"></i> Aprobar Presupuesto
                              </button>
                              <button
                                type="button"
                                disabled={presupuestoLoading}
                                onClick={() => setConfirmingReject(true)}
                                className="py-3 px-5 bg-white dark:bg-gray-900 border border-red-200 dark:border-red-900/60 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 font-bold rounded-xl transition-colors flex items-center justify-center gap-1.5 text-xs sm:text-sm disabled:opacity-50"
                              >
                                <i className="bi bi-x-circle" aria-hidden="true"></i> Rechazar
                              </button>
                            </div>
                          </>
                        ) : (
                          <div className="p-4 rounded-xl bg-red-50/80 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 space-y-3 animate-fade-in">
                            <p className="text-xs sm:text-sm font-bold text-red-800 dark:text-red-300">
                              ¿Confirmas el rechazo del presupuesto? El proceso técnico se detendrá para que retires tu equipo sin reparar.
                            </p>
                            <div className="flex flex-col sm:flex-row gap-2">
                              <button
                                type="button"
                                disabled={presupuestoLoading}
                                onClick={() => handleResponderPresupuesto('rechazar')}
                                className="px-4 py-2.5 bg-red-600 hover:bg-red-500 text-white font-bold rounded-xl text-xs sm:text-sm transition-colors"
                              >
                                {presupuestoLoading ? 'Procesando...' : 'Sí, rechazar presupuesto'}
                              </button>
                              <button
                                type="button"
                                disabled={presupuestoLoading}
                                onClick={() => setConfirmingReject(false)}
                                className="px-4 py-2.5 bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 text-gray-700 dark:text-gray-300 font-bold rounded-xl text-xs sm:text-sm transition-colors"
                              >
                                Volver atrás
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                  {ticket.presupuesto_estado_raw === 'APROBADO' &&
                    !['REPARADO', 'ENTREGADO', 'CANCELADO'].includes(ticket.estado_raw) && (
                      <div className="bg-emerald-50/70 dark:bg-emerald-950/25 border border-emerald-200/70 dark:border-emerald-900/50 p-3.5 rounded-xl text-xs sm:text-sm font-bold text-emerald-700 dark:text-emerald-400 flex items-center justify-center gap-2">
                        <i className="bi bi-check-circle-fill" aria-hidden="true"></i> Presupuesto aprobado. Tu equipo se encuentra en línea de trabajo.
                      </div>
                    )}

                  {ticket.presupuesto_estado_raw === 'RECHAZADO' &&
                    !['REPARADO', 'ENTREGADO', 'CANCELADO'].includes(ticket.estado_raw) && (
                      <div className="bg-red-50/70 dark:bg-red-950/25 border border-red-200/70 dark:border-red-900/50 p-3.5 rounded-xl text-xs sm:text-sm font-bold text-red-700 dark:text-red-400 flex items-center justify-center gap-2">
                        <i className="bi bi-x-circle-fill" aria-hidden="true"></i> Presupuesto rechazado. Comunícate para coordinar el retiro del equipo.
                      </div>
                    )}

                  {['REPARADO', 'ENTREGADO'].includes(ticket.estado_raw) && ticket.total_usd > 0 && (
                    <div className="mt-5 border-t border-gray-200/60 dark:border-gray-800 pt-5">
                      {ticket.estado_pago === 'PENDIENTE' ? (
                        <div className="w-full py-3 bg-amber-50 dark:bg-amber-950/30 text-amber-700 dark:text-amber-400 font-bold rounded-xl border border-amber-200 dark:border-amber-900/50 flex items-center justify-center gap-2 text-xs sm:text-sm">
                          <i className="bi bi-hourglass-split" aria-hidden="true"></i> Pago en verificación
                        </div>
                      ) : ticket.estado_pago === 'VERIFICADO' ? (
                        <div className="w-full py-3 bg-emerald-50 dark:bg-emerald-950/30 text-emerald-700 dark:text-emerald-400 font-bold rounded-xl border border-emerald-200 dark:border-emerald-900/50 flex items-center justify-center gap-2 text-xs sm:text-sm">
                          <i className="bi bi-check-circle-fill" aria-hidden="true"></i> Pago verificado exitosamente
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setIsPaymentModalOpen(true)}
                          className="w-full py-3.5 bg-primary-600 hover:bg-primary-500 text-white font-bold rounded-xl transition-colors shadow-sm flex items-center justify-center gap-2 text-sm"
                        >
                          <i className="bi bi-wallet2" aria-hidden="true"></i> Reportar Pago y Notificar Retiro
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Bitácora Técnica (Avances) */}
              <div>
                <h3 className="flex items-center gap-2 text-xs font-bold text-gray-900 dark:text-white uppercase tracking-wider mb-5">
                  <i className="bi bi-journal-text text-base text-primary-600 dark:text-primary-400" aria-hidden="true"></i> Bitácora de Progreso Técnico ({ticket.avances.length})
                </h3>

                {ticket.avances.length === 0 ? (
                  <div className="border border-dashed border-gray-200 dark:border-gray-800 p-8 rounded-2xl text-center text-gray-500 dark:text-gray-400 text-xs sm:text-sm">
                    <i className="bi bi-clock-history text-2xl mb-2 block text-gray-300 dark:text-gray-700" aria-hidden="true"></i>
                    Tu dispositivo está en turno de inspección inicial. Los avances y fotografías del técnico aparecerán aquí.
                  </div>
                ) : (
                  <div className="relative pl-6 border-l-2 border-gray-200 dark:border-gray-800 space-y-6">
                    {ticket.avances.map((avance, idx) => (
                      <div key={idx} className="relative group">
                        <div
                          className="absolute -left-[31px] top-1 w-3.5 h-3.5 rounded-full bg-primary-600 ring-4 ring-white dark:ring-gray-900"
                          aria-hidden="true"
                        />

                        <div className="text-xs font-bold text-gray-400 dark:text-gray-500 mb-1 flex items-center gap-1.5">
                          <i className="bi bi-clock" aria-hidden="true"></i>
                          {new Date(avance.fecha).toLocaleString('es-ES', {
                            day: 'numeric',
                            month: 'short',
                            hour: '2-digit',
                            minute: '2-digit',
                          })}
                        </div>

                        <p className="text-sm text-gray-700 dark:text-gray-200 leading-relaxed font-medium">
                          {avance.descripcion}
                        </p>

                        {avance.imagen && (
                          <div className="mt-3 max-w-xs rounded-2xl overflow-hidden border border-gray-200 dark:border-gray-800 group/img relative">
                            <button
                              type="button"
                              onClick={() => setLightboxImg(avance.imagen || null)}
                              className="block w-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 relative"
                              aria-label={`Ampliar fotografía técnica: ${avance.descripcion}`}
                            >
                              <img
                                src={avance.imagen}
                                alt="Evidencia fotográfica técnica"
                                loading="lazy"
                                className="w-full h-auto object-cover max-h-48 group-hover/img:scale-105 transition-transform duration-300"
                              />
                              <span className="absolute bottom-2 right-2 px-2 py-1 rounded-lg bg-black/70 text-white text-[10px] font-bold flex items-center gap-1">
                                <i className="bi bi-zoom-in" aria-hidden="true"></i> Ampliar
                              </span>
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* 3. Lightbox Modal */}
        {lightboxImg &&
          createPortal(
            <div
              onClick={() => setLightboxImg(null)}
              className="fixed inset-0 bg-black/90 z-[9999] flex items-center justify-center p-4 cursor-zoom-out animate-fade-in backdrop-blur-sm"
              role="dialog"
              aria-modal="true"
              aria-label="Vista ampliada de imagen técnica"
            >
              <button
                type="button"
                onClick={() => setLightboxImg(null)}
                className="absolute top-5 right-5 text-white/80 hover:text-white p-2 text-xl transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white rounded-full bg-white/10 hover:bg-white/20 w-11 h-11 flex items-center justify-center"
                title="Cerrar vista (Esc)"
                aria-label="Cerrar vista ampliada"
              >
                <i className="bi bi-x-lg" aria-hidden="true"></i>
              </button>
              <img
                src={lightboxImg}
                alt="Microfotografía de hardware ampliada"
                className="max-w-full max-h-[88dvh] object-contain rounded-xl shadow-2xl animate-scale-in"
                onClick={(e) => e.stopPropagation()}
              />
            </div>,
            document.body
          )}

        {/* 4. Modal de Pago (para tickets REPARADO) */}
        {ticket && (
          <PaymentModal
            isOpen={isPaymentModalOpen}
            onClose={() => setIsPaymentModalOpen(false)}
            amountUsd={ticket.total_usd}
            amountVes={ticket.total_ves}
            orderCode={ticket.codigo}
            clientName={user ? user.nombre_completo || 'Cliente' : 'Cliente'}
            concept="Servicio Técnico (Reparación)"
            orderType="servicio"
            onNotifyComplete={() => {
              setIsPaymentModalOpen(false);
              fetchTicket(ticket.codigo);
            }}
          />
        )}
      </div>
    </div>
  );
}
