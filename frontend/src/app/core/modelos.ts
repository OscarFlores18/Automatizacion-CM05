export interface DatosCliente {
  nombre: string;
  cuit: string;
  /** El mes en que arranca el ejercicio: 1 es de enero a diciembre; 7, de julio a junio. */
  mes_inicio: number;
}

export interface Cliente extends DatosCliente {
  id: string;
  clave: { usuario: string; cargada: boolean };
}

export interface Declaracion {
  periodo: string;
  estado: 'bajada' | 'no_presentada' | 'sin_bajar' | 'futuro';
  /** Cuándo se buscó y no estaba. */
  consultada: string | null;
  presentada: string | null;
  formulario: string | null;
  presentaciones: number | null;
  /** ARCA no dio un PDF: es una copia de la pantalla. */
  copia: boolean | null;
  avisos: string[] | null;
  /** Lo que mostró ARCA en pantalla: rótulo e importe. */
  cifras: [string, string][] | null;
  bajada: string | null;
}

export type EstadoMes = 'pendiente' | 'procesando' | 'ok' | 'no_presentada' | 'error' | 'frenado';

export interface Descarga {
  activa: boolean;
  cliente_id: string | null;
  desde: string | null;
  fin: '' | 'ok' | 'parcial' | 'error' | 'cancelado';
  meses: Record<string, EstadoMes>;
  registro: { hora: string; texto: string }[];
  problemas: string[];
  captura: boolean;
}
