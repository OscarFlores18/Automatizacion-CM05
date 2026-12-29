import { Component, Injectable, input, model, output, signal } from '@angular/core';
import Swal from 'sweetalert2';

/** Guarda un archivo que llegó de la API con el nombre que corresponde. */
export function guardarComo(archivo: Blob, nombre: string): void {
  const url = URL.createObjectURL(archivo);
  const a = document.createElement('a');
  a.href = url;
  a.download = nombre.replace(/[\\/:*?"<>|]/g, '');
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  window.dispatchEvent(new CustomEvent(DESCARGA, { detail: { nombre: a.download } }));
}

/** Se bajó un archivo en el navegador: { nombre }. */
const DESCARGA = 'cm-descarga';
interface Turno {
  clave: string;
  /** Un cartelito que se va solo; si no, una ventana que espera respuesta. */
  corto: boolean;
  abrir: () => Promise<unknown>;
}

const BOTONES = { buttonsStyling: false, reverseButtons: true, heightAuto: false, scrollbarPadding: false, topLayer: true } as const;

/**
 * Todos los avisos y las preguntas de la app, con SweetAlert2.
 * Muestra de a uno: abrir otro cierra el que está, y una pregunta cerrada así se contestaría sola. Por eso hacen cola.
 */
@Injectable({ providedIn: 'root' })
export class Avisos {
  private cola: Turno[] = [];
  private actual: Turno | null = null;

  constructor() {
    window.addEventListener(DESCARGA, (e) => this.corto(`Se descargó «${(e as CustomEvent).detail.nombre}». Está en la carpeta Descargas.`, 7000));
  }

  /** Hay una ventana esperando respuesta. */
  abierta(): boolean {
    return !!this.actual && !this.actual.corto;
  }

  listo(texto: string): void {
    this.corto(texto, 4000);
  }

  error(e: unknown): void {
    const text = e instanceof Error ? e.message : String(e);
    this.agregar({
      clave: text, corto: false,
      abrir: () => Swal.fire({ ...BOTONES, icon: 'error', titleText: 'Algo no salió bien', text, confirmButtonText: 'Entendido', customClass: { popup: 'lq-swal', confirmButton: 'mf-btn' } }),
    });
  }

  confirmar(titleText: string, text: string, boton: string): Promise<boolean> {
    const peligro = /^(Borrar|Descartar|Cortar)/.test(boton);
    return new Promise((resolver) => this.agregar({
      clave: '', corto: false,
      abrir: async () => {
        const r = await Swal.fire({
          ...BOTONES, icon: peligro ? 'warning' : 'question', titleText, text, confirmButtonText: boton, showCancelButton: true, cancelButtonText: 'Cancelar', focusCancel: true,
          customClass: { popup: 'lq-swal', confirmButton: peligro ? 'mf-btn mf-btn-rojo' : 'mf-btn', cancelButton: 'mf-btn mf-btn-suave' },
        });
        resolver(r.isConfirmed);
      },
    }));
  }

  private corto(titleText: string, timer: number): void {
    this.agregar({
      clave: titleText, corto: true,
      abrir: () => Swal.fire({ toast: true, position: 'bottom-end', icon: 'success', titleText, timer, timerProgressBar: true, showConfirmButton: false, showCloseButton: true, topLayer: true, customClass: { popup: 'lq-swal-corto' } }),
    });
  }

  private agregar(t: Turno): void {
    if (t.clave && [this.actual, ...this.cola].some((x) => x?.clave === t.clave)) return; // el mismo aviso, repetido
    // Las ventanas pasan antes que los cartelitos.
    const lugar = t.corto ? -1 : this.cola.findIndex((x) => x.corto);
    this.cola.splice(lugar < 0 ? this.cola.length : lugar, 0, t);
    if (this.actual) this.apurar();
    else void this.seguir();
  }

  /** Si hay alguien esperando, el cartelito que está a la vista le deja el lugar. */
  private apurar(): void {
    const visto = this.actual;
    if (visto?.corto && this.cola.length) setTimeout(() => this.actual === visto && Swal.close(), this.cola[0].corto ? 1500 : 0);
  }

  private async seguir(): Promise<void> {
    while ((this.actual = this.cola.shift() ?? null)) {
      const cierre = this.actual.abrir();
      this.apurar();
      await cierre;
    }
  }
}

/** Usuario y clave de un sitio, en un renglón; los campos se abren para cargarla o cambiarla. La clave guardada nunca vuelve del programa. */
@Component({
  selector: 'app-cuenta',
  template: `
    <div class="cu-fila">
      <span class="cu-icono" [class.cu-icono-ok]="cargada()" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4.5" /><path d="M11.3 11.7 20 3m-4 4 3 3m-6 0 2 2" /></svg>
      </span>
      <span class="cu-texto"><strong>{{ nombre() }}</strong>
        @if (cargada()) { <span class="cu-usuario" [title]="'Clave cargada: ' + usuario()">✓ {{ usuario() }}</span> } @else { <span class="cu-falta">Sin cargar</span> }</span>
      <button type="button" class="mf-btn-link" [attr.aria-expanded]="abierta()" [attr.aria-label]="(abierta() ? 'Cerrar ' : cargada() ? 'Cambiar ' : 'Cargar ') + nombre()" (click)="abierta.set(!abierta())">{{ abierta() ? 'Cerrar' : cargada() ? 'Cambiar' : 'Cargar' }}</button>
    </div>
    @if (abierta()) {
      <form class="cu-form" (submit)="$event.preventDefault(); enviar()">
        <input class="mf-input" type="text" autocomplete="off" [placeholder]="rotuloUsuario()" [attr.aria-label]="nombre() + ': ' + rotuloUsuario()"
          [value]="usuario()" (input)="usuario.set($any($event.target).value)" />
        <input class="mf-input" type="password" autocomplete="new-password" [placeholder]="cargada() ? 'Clave nueva' : 'Clave'" [attr.aria-label]="nombre() + ': clave'"
          [value]="clave()" (input)="clave.set($any($event.target).value)" />
        <button type="submit" class="mf-btn mf-btn-suave mf-btn-chico" [disabled]="!usuario().trim() || !clave()">Guardar</button>
      </form>
    }
  `,
})
export class CampoCuenta {
  readonly nombre = input.required<string>();
  readonly rotuloUsuario = input('CUIT de ingreso');
  readonly cargada = input(false);
  readonly usuario = model('');
  readonly guardar = output<{ usuario: string; clave: string }>();
  protected readonly clave = signal('');
  protected readonly abierta = signal(false);

  protected enviar(): void {
    this.guardar.emit({ usuario: this.usuario().trim(), clave: this.clave() });
    this.clave.set('');
    this.abierta.set(false);
  }
}
