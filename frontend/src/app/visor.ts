import { Component, ElementRef, computed, effect, inject, input, output, signal, viewChild } from '@angular/core';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { Api } from './core/api';
import { FechaPipe, MesCortoPipe, PeriodoPipe } from './core/formato';
import { Cliente, Declaracion } from './core/modelos';
import { Avisos, guardarComo } from './core/ui';

/** Vista previa de las declaraciones: el PDF, lo que mostró ARCA y el paso de un mes a otro. */
@Component({
  selector: 'app-visor',
  imports: [FechaPipe, MesCortoPipe, PeriodoPipe],
  template: `
    <dialog #dialogo class="mf-dialogo vs" aria-labelledby="t-visor" (cancel)="cerrar.emit()" (click)="$event.target === dialogo ? cerrar.emit() : null">
      <div class="vs-caja cm-visor">
        <header class="vs-cab">
          <div>
            <h2 id="t-visor">DDJJ de IVA de {{ periodo() | periodo }}</h2>
            <p class="mf-sub">{{ cliente().nombre }}, F. {{ actual()?.formulario }}{{ actual()?.presentada ? ', presentada el ' + (actual()!.presentada | fecha) : '' }}</p>
          </div>
          <button type="button" class="mf-icono-btn" autofocus aria-label="Cerrar la vista previa" (click)="cerrar.emit()">✕</button>
        </header>

        <nav class="cm-visor-meses" aria-label="Meses bajados">
          @for (m of meses(); track m.periodo) {
            <button type="button" class="mf-btn mf-btn-suave mf-btn-mini" [class.mf-btn-elegido]="m.periodo === periodo()" [attr.aria-pressed]="m.periodo === periodo()" [attr.aria-label]="m.periodo | periodo" (click)="ir.emit(m.periodo)">{{ m.periodo | mesCorto }} {{ m.periodo.slice(2, 4) }}</button>
          }
        </nav>

        @if (actual()?.copia) { <div class="mf-aviso mf-aviso-alerta">ARCA no dio un PDF de esta declaración: esto es una copia de lo que mostró en pantalla.</div> }
        @for (a of actual()?.avisos ?? []; track $index) { <div class="mf-aviso mf-aviso-alerta">{{ a }}</div> }
        @if (falla()) { <div class="mf-aviso mf-aviso-error" role="alert">{{ falla() }}</div> }

        <div class="cm-visor-cuerpo">
          @if (pdf(); as url) { <iframe [src]="url" [title]="'PDF de ' + (periodo() | periodo)"></iframe> } @else if (!falla()) { <p class="mf-vacio">Abriendo…</p> }
          @if (actual()?.cifras?.length) {
            <div class="cm-cifras">
              <h3>Lo que mostró ARCA</h3>
              <dl>@for (c of actual()!.cifras; track $index) { <div><dt>{{ c[0] }}</dt><dd>{{ c[1] }}</dd></div> }</dl>
            </div>
          }
        </div>

        <footer class="vs-pie">
          <button type="button" class="mf-btn mf-btn-suave mf-btn-chico" [disabled]="!archivo" (click)="guardar()">Guardar el PDF</button>
        </footer>
      </div>
    </dialog>
  `,
})
export class Visor {
  readonly cliente = input.required<Cliente>();
  readonly meses = input.required<Declaracion[]>();
  readonly periodo = input.required<string>();
  readonly ir = output<string>();
  readonly cerrar = output<void>();

  private readonly api = inject(Api);
  private readonly avisos = inject(Avisos);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly dialogo = viewChild.required<ElementRef<HTMLDialogElement>>('dialogo');
  protected readonly actual = computed(() => this.meses().find((m) => m.periodo === this.periodo()));
  protected readonly pdf = signal<SafeResourceUrl | null>(null);
  protected readonly falla = signal('');
  protected archivo: Blob | null = null;

  constructor() {
    effect(() => {
      const d = this.dialogo().nativeElement;
      if (!d.open) d.showModal();
    });
    effect((alLimpiar) => {
      const id = this.cliente().id, periodo = this.periodo();
      let url = '', vigente = true;
      alLimpiar(() => {
        vigente = false;
        if (url) URL.revokeObjectURL(url);
      });
      this.archivo = null;
      this.pdf.set(null);
      this.falla.set('');
      this.api.pdf(id, periodo).then(
        (b) => {
          if (!vigente) return;
          this.archivo = b;
          url = URL.createObjectURL(b);
          // Es un blob que se acaba de crear acá: no viene de afuera.
          this.pdf.set(this.sanitizer.bypassSecurityTrustResourceUrl(`${url}#navpanes=0&view=FitH`));
        },
        (e: Error) => vigente && this.falla.set(e.message),
      );
    });
  }

  protected guardar(): void {
    if (this.archivo) guardarComo(this.archivo, `${this.periodo()} - DDJJ IVA - ${this.cliente().nombre}.pdf`);
    else this.avisos.error('Todavía no terminó de abrir.');
  }
}
