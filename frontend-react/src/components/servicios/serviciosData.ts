export type ServiceTabKey = 'DIAGNOSTICO' | 'MANTENIMIENTO' | 'SOFTWARE' | 'ARMADO_UPGRADE';

export interface ServicioCardInfo {
  key: ServiceTabKey;
  titulo: string;
  subtitulo: string;
  precioBadge: string;
  descripcion: string;
  beneficios: string[];
  imagen: string;
  imagenAlt: string;
  icono: string;
  ctaLabel: string;
}

export const SERVICIOS_ESTANDAR: ServicioCardInfo[] = [
  {
    key: 'DIAGNOSTICO',
    titulo: 'Revisión y Diagnóstico Técnico',
    subtitulo: 'Evaluación para reparación o mejora',
    precioBadge: 'Desde $0 hasta $5 (+ Rep.)',
    descripcion:
      'Revisamos y diagnosticamos tu equipo de manera profesional y transparente para entregarte un reporte técnico real y un presupuesto claro de reparación o mejoramiento.',
    beneficios: [
      'Inspección electrónica y pruebas de estrés controladas',
      'Bitácora fotográfica en línea con avances en tiempo real',
      'Presupuesto transparente para aprobar o rechazar sin presiones',
    ],
    imagen:
      'https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&w=900&q=80',
    imagenAlt: 'Placa electrónica y microcomponentes en revisión técnica de hardware',
    icono: 'bi-cpu',
    ctaLabel: 'Solicitar Diagnóstico',
  },
  {
    key: 'MANTENIMIENTO',
    titulo: 'Mantenimiento Preventivo',
    subtitulo: 'Limpieza, térmica y firmware',
    precioBadge: 'Desde $15',
    descripcion:
      'Limpieza integral interna, reemplazo de pasta térmica y componentes térmicos, corrección de flujo de disipación y actualización de Firmware/BIOS.',
    beneficios: [
      'Reducción directa de temperaturas y ruido térmico',
      'Prevención de fallas por sobrecalentamiento y polvo acumulado',
      'Optimización térmica para PC, Laptops, GPUs y Consolas',
    ],
    imagen:
      'https://images.unsplash.com/photo-1591799264318-7e6ef8ddb7ea?auto=format&fit=crop&w=900&q=80',
    imagenAlt: 'Componentes internos de computador preparados para mantenimiento preventivo',
    icono: 'bi-fan',
    ctaLabel: 'Agendar Mantenimiento',
  },
  {
    key: 'SOFTWARE',
    titulo: 'Formateo e Instalación de S.O.',
    subtitulo: 'Sistema Operativo + Drivers + Programas',
    precioBadge: 'Desde $12',
    descripcion:
      'Solución completa si tu equipo presenta lentitud, errores críticos de software, virus o un rendimiento deficiente en general.',
    beneficios: [
      'Instalación limpia de Windows / Linux + controladores oficiales',
      'Paquete de programas esenciales y optimización de arranque',
      'Opción de respaldo seguro ($1 adicional por cada 20 GB)',
    ],
    imagen:
      'https://images.unsplash.com/photo-1517694712202-14dd9538aa97?auto=format&fit=crop&w=900&q=80',
    imagenAlt: 'Laptop de trabajo tras instalación limpia de sistema operativo y software',
    icono: 'bi-window-stack',
    ctaLabel: 'Solicitar Formateo',
  },
  {
    key: 'ARMADO_UPGRADE',
    titulo: 'Armado de PC / Upgrade',
    subtitulo: 'Montaje, cableado y BIOS/XMP',
    precioBadge: 'Desde $7',
    descripcion:
      'Montaje profesional desde cero o actualización de piezas con gestión limpia de cables, configuración de BIOS/XMP y puesta en marcha verificada.',
    beneficios: [
      'Armado orientado a Productividad o Gaming con flujo de aire óptimo',
      'Instalación modular de RAM, CPU, GPU, Fuente o Case (mín. $5)',
      'Validación de temperaturas, voltajes y estabilidad antes de entregar',
    ],
    imagen:
      'https://images.unsplash.com/photo-1587202372775-e229f172b9d7?auto=format&fit=crop&w=900&q=80',
    imagenAlt: 'Estación de computador ensamblada con hardware y tarjetas de alto rendimiento',
    icono: 'bi-pc-display',
    ctaLabel: 'Cotizar Armado / Upgrade',
  },
];

export interface MantenimientoEquipoOption {
  code: 'PC_BASICA' | 'GPU' | 'GAMER' | 'CONSOLA';
  label: string;
  detalle: string;
  precio: number;
}

export const MANTENIMIENTO_OPCIONES: MantenimientoEquipoOption[] = [
  {
    code: 'PC_BASICA',
    label: 'PC Escritorio / Laptop Básica / AIO',
    detalle: 'Limpieza general, pasta térmica y ajuste de ventilación',
    precio: 15,
  },
  {
    code: 'GPU',
    label: 'Tarjeta Gráfica (GPU)',
    detalle: 'Limpieza de disipador, pasta térmica y revisión de pads',
    precio: 15,
  },
  {
    code: 'GAMER',
    label: 'PC Gamer / Laptop Gamer',
    detalle: 'Desarme complejo, pasta de alto rendimiento y firmware',
    precio: 25,
  },
  {
    code: 'CONSOLA',
    label: 'Consola (PS4 / PS5 / Xbox / Switch)',
    detalle: 'Limpieza profunda de turbina/fuente y compuesto térmico',
    precio: 20,
  },
];

export interface UpgradeComponenteOption {
  code: 'RAM' | 'CPU' | 'GPU' | 'PSU' | 'CASE';
  label: string;
  precio: number;
}

export const UPGRADE_COMPONENTES: UpgradeComponenteOption[] = [
  { code: 'RAM', label: 'Memoria RAM', precio: 3 },
  { code: 'CPU', label: 'Procesador (CPU)', precio: 5 },
  { code: 'GPU', label: 'Tarjeta de Video (GPU)', precio: 3 },
  { code: 'PSU', label: 'Fuente de Poder', precio: 4 },
  { code: 'CASE', label: 'Case / Gabinete (Trasvase)', precio: 7 },
];

export const UPGRADE_PRECIO_MINIMO = 5;

export const POLITICA_TRATAMIENTO_DATOS: { titulo: string; clausulas: string[] } = {
  titulo: 'Términos y Condiciones de Respaldo y Tratamiento de Datos — MP Tech',
  clausulas: [
    '1. Alcance técnico y riesgo de falla preexistente: El respaldo se ejecuta sobre unidades de almacenamiento cuyo estado físico o lógico puede presentar desgaste previo. MP Tech no garantiza la recuperación íntegra de todos los archivos ni asume responsabilidad por pérdida parcial o total, corrupción de datos o fallo irreversible del disco/SSD derivado de sectores defectuosos, daños electrónicos previos o bloqueos de cifrado (BitLocker, FileVault u otros) durante la lectura.',
    '2. Licitud, autenticidad y titularidad de la información: El cliente declara bajo su exclusiva responsabilidad que toda la información contenida en el dispositivo es legítima, lícita y de su titularidad o debida autorización. MP Tech queda expresamente eximido de toda responsabilidad civil, administrativa o penal frente a datos fraudulentos, ilícitos, protegidos por derechos de autor o información sensible alojada en el equipo.',
    '3. Integridad previa y software malicioso: MP Tech no se hace responsable por archivos previamente dañados, alterados o infectados por malware/ransomware antes del ingreso del equipo al laboratorio, ni por incompatibilidades posteriores derivadas del estado original de dichos archivos.',
    '4. Confidencialidad y eventos atribuibles a terceros: MP Tech accede exclusivamente a las carpetas necesarias para ejecutar la copia temporal solicitada y no divulga ni comercializa información del cliente. No obstante, MP Tech no asume responsabilidad por filtraciones, accesos no autorizados o exposición de datos ocasionados por credenciales comprometidas previamente, sesiones en la nube sincronizadas con terceros, software espía preexistente o dispositivos externos provistos por el cliente.',
    '5. Custodia temporal y eliminación definitiva (7 días): La copia de respaldo se conservará temporalmente en nuestros medios de trabajo por un plazo máximo de siete (7) días continuos posteriores a la entrega o notificación de retiro del equipo. Vencido este plazo, será eliminada de forma permanente e irreversible sin lugar a reclamo posterior.',
    '6. Tarifa del servicio de respaldo: El respaldo posee un costo adicional de $1.00 USD por cada 20 GB (o fracción) efectivamente respaldados, adicional a la tarifa base del formateo ($12.00 USD).',
  ],
};
