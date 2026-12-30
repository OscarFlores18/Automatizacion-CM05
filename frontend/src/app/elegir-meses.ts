import { Component, ElementRef, computed, effect, input, output, signal, viewChild } from '@angular/core';
import { MesCortoPipe, PeriodoPipe, esteMes, sumarMeses } from './core/formato';

export interface Eleccion {
  desde: string;
  meses: string[];
}

/** Antes de bajar: desde qué mes y cuáles de los doce. No arranca con ninguno puesto, para que se elija a conciencia. */
@Component({
  selector: 'app-elegir-meses',
  imports: [MesCortoPipe, PeriodoPipe],
  template: `
    <dialog #dialogo class="mf-dialogo cm-elegir" aria-labelledby="t-elegir" (cancel)="cerrar.emit()" (click)="$event.target === dialogo ? cerrar.emit() : null">
      <form class="cm-elegir-caja" (submit)="$event.preventDefault(); confirmar()">
        <header>
          <h2 id="t-elegir">¿Qué meses bajamos?</h2>
          <p class="mf-sub">{{ cliente() }}</p>
        </header>
        <div class="cm-elegir-desde">
          <label class="mf-campo"><span>Primer mes</span>
            <select #mes class="mf-select" autofocus (change)="cambiar(+mes.value, anio())">
              <option value="0">Elegí el mes…</option>
              @for (n of numeros; track n) { <option [value]="n">{{ nombre(n) }}</option> }
            </select></label>
          <label class="mf-campo"><span>Año</span>
            <select #elAnio class="mf-select" (change)="cambiar(numero(), +elAnio.value)">
              @for (a of anios; track a) { <option [value]="a" [selected]="a === anio()">{{ a }}</option> }
            </select></label>
        </div>
        @if (desde()) {
          <div class="cm-elegir-cab">
            <span>{{ desde() | periodo }} a {{ doce()[11] | periodo }}</span>
            <button type="button" class="mf-btn-link" (click)="todos()">{{ elegidos().size === posibles().length ? 'Sacar todos' : 'Marcar todos' }}</button>
          </div>
          <div class="cm-elegir-meses" role="group" aria-label="Meses a bajar">
            @for (m of doce(); track m) {
              <button type="button" class="mf-btn mf-btn-suave mf-btn-chico" [class.mf-btn-elegido]="elegidos().has(m)" [attr.aria-pressed]="elegidos().has(m)" [attr.aria-label]="m | periodo"
                [disabled]="m >= actual" [title]="m >= actual ? 'Todavía no terminó' : ''" (click)="tocar(m)">{{ m | mesCorto }} {{ m.slice(0, 4) }}</button>
            }
          </div>
        }
        <footer>
          <button type="button" class="mf-btn mf-btn-suave mf-btn-chico" (click)="cerrar.emit()">Cancelar</button>
          <button type="submit" class="mf-btn mf-btn-chico" [disabled]="!elegidos().size">{{ !elegidos().size ? 'Bajar' : elegidos().size === 1 ? 'Bajar 1 mes' : 'Bajar ' + elegidos().size + ' meses' }}</button>
        </footer>
      </form>
    </dialog>
  `,
})
export class ElegirMeses {
  readonly cliente = input.required<string>();
  readonly bajar = output<Eleccion>();
  readonly cerrar = output<void>();

  private readonly dialogo = viewChild.required<ElementRef<HTMLDialogElement>>('dialogo');
  protected readonly actual = esteMes();
  protected readonly numeros = Array.from({ length: 12 }, (_, i) => i + 1);
  protected readonly anios = Array.from({ length: 7 }, (_, i) => Number(this.actual.slice(0, 4)) - i);
  protected readonly numero = signal(0);
  protected readonly anio = signal(this.anios[1]);
  protected readonly desde = computed(() => (this.numero() ? `${this.anio()}-${String(this.numero()).padStart(2, '0')}` : ''));
  protected readonly doce = computed(() => this.numeros.map((n) => sumarMeses(this.desde(), n - 1)));
  protected readonly posibles = computed(() => (this.desde() ? this.doce().filter((m) => m < this.actual) : []));
  protected readonly elegidos = signal<ReadonlySet<string>>(new Set());

  constructor() {
    effect(() => {
      const d = this.dialogo().nativeElement;
      if (!d.open) d.showModal();
    });
  }

  protected nombre(n: number): string {
    const mes = new Date(2000, n - 1, 1).toLocaleDateString('es-AR', { month: 'long' });
    return mes.charAt(0).toUpperCase() + mes.slice(1);
  }

  protected cambiar(numero: number, anio: number): void {
    this.numero.set(numero);
    this.anio.set(anio);
    this.elegidos.set(new Set(this.posibles()));
  }

  protected tocar(m: string): void {
    const s = new Set(this.elegidos());
    if (!s.delete(m)) s.add(m);
    this.elegidos.set(s);
  }

  protected todos(): void {
    this.elegidos.set(new Set(this.elegidos().size === this.posibles().length ? [] : this.posibles()));
  }

  protected confirmar(): void {
    if (this.elegidos().size) this.bajar.emit({ desde: this.desde(), meses: [...this.elegidos()].sort() });
  }
}
