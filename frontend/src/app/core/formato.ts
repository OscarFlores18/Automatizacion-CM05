import { Pipe, PipeTransform } from '@angular/core';

/** «2026-10» → «octubre de 2026». */
@Pipe({ name: 'periodo' })
export class PeriodoPipe implements PipeTransform {
  transform(valor: string): string {
    const [anio, mes] = valor.split('-').map(Number);
    return new Date(anio, mes - 1, 1).toLocaleDateString('es-AR', { month: 'long', year: 'numeric' });
  }
}

/** «2026-10» → «oct». */
@Pipe({ name: 'mesCorto' })
export class MesCortoPipe implements PipeTransform {
  transform(valor: string): string {
    return new Date(2000, Number(valor.slice(5)) - 1, 1).toLocaleDateString('es-AR', { month: 'short' }).replace('.', '');
  }
}

@Pipe({ name: 'cuit' })
export class CuitPipe implements PipeTransform {
  transform(valor: string): string {
    return valor.length === 11 ? `${valor.slice(0, 2)}-${valor.slice(2, 10)}-${valor.slice(10)}` : valor;
  }
}

/** «2026-10-31» → «31/10/2026». */
@Pipe({ name: 'fecha' })
export class FechaPipe implements PipeTransform {
  transform(valor: string | null): string {
    return valor ? valor.slice(0, 10).split('-').reverse().join('/') : '';
  }
}

/** «2025-07» + 11 → «2026-06». */
export function sumarMeses(periodo: string, meses: number): string {
  const [anio, mes] = periodo.split('-').map(Number);
  const total = anio * 12 + mes - 1 + meses;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, '0')}`;
}

export function esteMes(): string {
  const hoy = new Date();
  return `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}`;
}

/** Cómo arranca el último ejercicio que ya terminó, si empieza en ese mes. */
export function ultimoEjercicio(mesInicio: number): string {
  const actual = esteMes();
  const inicio = `${actual.slice(0, 4)}-${String(mesInicio).padStart(2, '0')}`;
  const enCurso = inicio <= actual ? inicio : sumarMeses(inicio, -12);
  return sumarMeses(enCurso, -12);
}

/** 7 → «julio a junio». */
export function nombreEjercicio(mesInicio: number): string {
  const mes = (n: number) => new Date(2000, n - 1, 1).toLocaleDateString('es-AR', { month: 'long' });
  return `${mes(mesInicio)} a ${mes(mesInicio === 1 ? 12 : mesInicio - 1)}`;
}

/** Sin acentos ni mayúsculas, para buscar. */
export const simple = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
