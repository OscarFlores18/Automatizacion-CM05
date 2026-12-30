import { Component, DestroyRef, computed, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { buscar } from './clientes';
import { ElegirMeses, Eleccion } from './elegir-meses';
import { Api } from './core/api';
import { CuitPipe, FechaPipe, MesCortoPipe, PeriodoPipe, esteMes, sumarMeses, ultimoEjercicio } from './core/formato';
import { Cliente, Declaracion, Descarga } from './core/modelos';
import { Avisos, CampoCuenta, guardarComo } from './core/ui';
import { Visor } from './visor';

type Nivel = 'ok' | 'aviso' | 'error' | 'nada' | 'curso';
const RECORDAR = 'cm05-cliente';

/** Un cliente, un ejercicio de doce meses y la declaración de IVA de cada mes: bajarlas y mirarlas. */
@Component({
  selector: 'app-declaraciones',
  imports: [CampoCuenta, CuitPipe, ElegirMeses, FechaPipe, MesCortoPipe, PeriodoPipe, RouterLink, Visor],
  template: `
    <div class="cm-grilla">
      <section class="mf-panel" aria-labelledby="t-cliente">
        <div class="mf-panel-titulo">
          <h2 id="t-cliente"><span class="mf-paso-num" aria-hidden="true">1</span>Cliente</h2>
          <a routerLink="/clientes" class="mf-btn mf-btn-suave mf-btn-mini ml-auto">Administrar</a>
        </div>
        <input class="mf-input w-full" type="search" placeholder="Buscar nombre o CUIT…" aria-label="Buscar cliente" [value]="busca()" (input)="busca.set($any($event.target).value)" />
        <ul class="cm-clientes" aria-label="Clientes">
          @for (c of visibles(); track c.id) {
            <li>
              <button type="button" class="mf-item" [class.mf-item-elegido]="c.id === clienteId()" [attr.aria-pressed]="c.id === clienteId()" (click)="elegir(c)">
                <span class="min-w-0 flex-1">
                  <span class="nc-nombre">{{ c.nombre }}</span>
                  <span class="mono mf-tenue block text-xs">{{ c.cuit | cuit }}</span>
                </span>
                @if (!c.clave.cargada) { <span class="mf-badge mf-badge-aviso">Falta la clave</span> }
              </button>
            </li>
          } @empty {
            <li class="mf-vacio">
              @if (!cargados()) { Cargando… } @else if (clientes().length) { Sin resultados. } @else {
                <p>Todavía no hay clientes.</p><a routerLink="/clientes" class="mf-btn mf-btn-chico">Cargar el primero</a>
              }
            </li>
          }
        </ul>
      </section>

      <div class="lq-columna">
        <section class="mf-panel" aria-labelledby="t-ejercicio">
          <div class="mf-panel-titulo">
            <h2 id="t-ejercicio"><span class="mf-paso-num" aria-hidden="true">2</span>Meses a la vista</h2>
            <span class="mf-sub">{{ desde() | periodo }} a {{ hasta() | periodo }}, 12 meses</span>
          </div>
          <div class="cm-ejercicio">
            @for (o of opciones(); track $index) {
              <button type="button" class="mf-btn mf-btn-suave mf-btn-chico" [class.mf-btn-elegido]="desde() === o" [attr.aria-pressed]="desde() === o" (click)="desde.set(o)">{{ rotulo(o) }}</button>
            }
            <label class="cm-otro"><span>Primer mes</span>
              <input class="mf-input" type="month" [value]="desde()" [max]="mesActual" (change)="cambiarDesde($any($event.target))" /></label>
          </div>
        </section>

        @for (c of elegidos(); track c.id) {
          @if (!c.clave.cargada || cambiandoClave()) {
            <section class="mf-panel" aria-labelledby="t-clave">
              <div class="mf-panel-titulo"><h2 id="t-clave">Credencial de ARCA</h2><span class="mf-sub">Con ella el bot entra a Portal IVA. Queda guardada en Windows, no en la página</span></div>
              <app-cuenta nombre="Clave fiscal" [cargada]="c.clave.cargada" [usuario]="c.clave.usuario" (guardar)="guardarClave(c, $event)" />
            </section>
          }

          <section class="mf-panel" aria-labelledby="t-meses">
            <div class="mf-panel-titulo">
              <h2 id="t-meses"><span class="mf-paso-num" aria-hidden="true">3</span>Declaraciones juradas</h2>
              <span class="mf-sub">{{ bajadas() }} de 12 bajadas</span>
              <div class="mf-filtros">
                <button type="button" class="mf-btn mf-btn-suave mf-btn-chico" [disabled]="!bajadas()" (click)="bajarZip()">Guardar todas en un ZIP</button>
                @if (descarga()?.activa) {
                  <button type="button" class="mf-btn mf-btn-rojo mf-btn-chico" [disabled]="frenando()" (click)="frenar()">{{ frenando() ? 'Frenando…' : 'Frenar' }}</button>
                } @else {
                  <button type="button" class="mf-btn mf-btn-chico" [disabled]="!c.clave.cargada || empezando()" [title]="c.clave.cargada ? '' : 'Falta la credencial de ARCA'" (click)="eligiendo.set(true)">Bajar de ARCA</button>
                }
              </div>
            </div>

            @if (descarga()?.activa && !esta()) {
              <div class="mf-aviso mf-aviso-alerta">Hay una descarga en curso de otro cliente u otro ejercicio. Cuando termine vas a poder bajar estas.</div>
            }
            @if (esta() && descarga(); as d) {
              <div class="cm-avance" aria-live="polite">
                @if (d.activa) {
                  <div class="cm-avance-texto"><span class="ej-spinner" aria-hidden="true"></span><strong>{{ d.registro.at(-1)?.texto ?? 'Arrancando…' }}</strong><span class="mf-tenue">{{ hechos() }} de {{ total() }}</span></div>
                  <div class="mf-barra" role="progressbar" aria-label="Avance de la descarga" aria-valuemin="0" aria-valuemax="100" [attr.aria-valuenow]="porcentaje()"><div class="mf-barra-relleno" [style.width.%]="porcentaje()"></div></div>
                } @else if (d.fin === 'ok') {
                  <div class="mf-aviso mf-aviso-ok">Terminó la descarga.</div>
                } @else if (d.fin === 'cancelado') {
                  <div class="mf-aviso mf-aviso-alerta">La descarga se frenó. Lo que ya se bajó quedó guardado.</div>
                }
                @if (d.problemas.length) {
                  <div class="mf-aviso mf-aviso-error" role="alert">
                    <strong>{{ d.fin === 'error' ? 'No se pudo terminar' : 'Terminó, con problemas' }}</strong>
                    <ul>@for (p of d.problemas; track $index) { <li>{{ p }}</li> }</ul>
                    @if (d.captura) { <a class="lq-link" href="/api/descarga/captura" target="_blank">Ver la pantalla de ARCA donde falló</a> }
                  </div>
                }
              </div>
            }

            <ul class="cm-meses" aria-label="Los doce meses">
              @for (m of meses(); track m.periodo) {
                <li class="cm-mes" [attr.data-nivel]="nivel(m)">
                  <span class="cm-mes-fecha" aria-hidden="true"><strong>{{ m.periodo | mesCorto }}</strong><span>{{ m.periodo.slice(0, 4) }}</span></span>
                  <div class="cm-mes-info">
                    <span class="sr-only">{{ m.periodo | periodo }}: </span>
                    <strong>{{ texto(m) }}</strong>
                    @if (m.estado === 'bajada') {
                      <span class="mf-ayuda">F. {{ m.formulario }}{{ m.presentada ? ', presentada el ' + (m.presentada | fecha) : '' }}</span>
                      @if ((m.presentaciones ?? 1) > 1) { <span class="mf-badge mf-badge-acento">Rectificativa</span> }
                    } @else if (m.estado === 'no_presentada') { <span class="mf-ayuda">Se buscó el {{ m.consultada | fecha }}</span> }
                  </div>
                  @if (m.estado === 'bajada') {
                    <div class="cm-mes-botones">
                      <button type="button" class="mf-btn mf-btn-suave mf-btn-mini" [attr.aria-label]="'Ver ' + (m.periodo | periodo)" (click)="viendo.set(m.periodo)">Ver</button>
                      <button type="button" class="mf-btn-link" [disabled]="!!descarga()?.activa || !c.clave.cargada" [attr.aria-label]="'Bajar de nuevo ' + (m.periodo | periodo)" (click)="bajar({ desde: desde(), meses: [m.periodo] }, true)">Bajar de nuevo</button>
                    </div>
                  }
                </li>
              }
            </ul>

            <div class="cm-pie">
              <label class="mf-check"><input type="checkbox" [checked]="visible()" (change)="visible.set($any($event.target).checked)" /><span>Ver Chrome mientras el bot trabaja</span></label>
              @if (c.clave.cargada) { <button type="button" class="mf-btn-link" (click)="cambiandoClave.set(!cambiandoClave())">{{ cambiandoClave() ? 'Dejar la credencial como está' : 'Cambiar la credencial de ARCA' }}</button> }
            </div>
          </section>
        } @empty {
          <section class="mf-panel mf-vacio">Elegí un cliente para ver sus declaraciones.</section>
        }
      </div>
    </div>

    @if (eligiendo()) {
      <app-elegir-meses [cliente]="elegidos()[0].nombre" (bajar)="bajar($event)" (cerrar)="eligiendo.set(false)" />
    }
    @if (viendo(); as p) {
      <app-visor [cliente]="elegidos()[0]" [meses]="conPdf()" [periodo]="p" (ir)="viendo.set($event)" (cerrar)="viendo.set('')" />
    }
  `,
})
export class PantallaDeclaraciones {
  private readonly api = inject(Api);
  private readonly avisos = inject(Avisos);

  protected readonly clientes = signal<Cliente[]>([]);
  protected readonly cargados = signal(false);
  protected readonly busca = signal('');
  protected readonly visibles = computed(() => buscar(this.clientes(), this.busca()));
  protected readonly clienteId = signal('');
  protected readonly elegidos = computed(() => this.clientes().filter((c) => c.id === this.clienteId()));
  protected readonly cambiandoClave = signal(false);

  protected readonly mesActual = esteMes();
  protected readonly desde = signal(ultimoEjercicio(1));
  protected readonly hasta = computed(() => sumarMeses(this.desde(), 11));
  /** El último ejercicio cerrado de enero a diciembre y el de julio a junio. */
  protected readonly opciones = signal([ultimoEjercicio(1), ultimoEjercicio(7)]);
  protected readonly eligiendo = signal(false);

  protected readonly meses = signal<Declaracion[]>([]);
  protected readonly conPdf = computed(() => this.meses().filter((m) => m.estado === 'bajada'));
  protected readonly bajadas = computed(() => this.conPdf().length);
  protected readonly viendo = signal('');

  protected readonly descarga = signal<Descarga | null>(null);
  protected readonly visible = signal(false);
  protected readonly empezando = signal(false);
  protected readonly frenando = signal(false);
  /** La descarga es la de este cliente y este ejercicio. */
  protected readonly esta = computed(() => !!this.descarga() && this.descarga()!.cliente_id === this.clienteId() && this.descarga()!.desde === this.desde());
  protected readonly total = computed(() => Object.keys(this.descarga()?.meses ?? {}).length);
  protected readonly hechos = computed(() => Object.values(this.descarga()?.meses ?? {}).filter((e) => e !== 'pendiente' && e !== 'procesando').length);
  protected readonly porcentaje = computed(() => Math.max(4, Math.round((this.hechos() / (this.total() || 1)) * 100)));

  private reloj: ReturnType<typeof setTimeout> | undefined;
  private salio = false;

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.salio = true;
      clearTimeout(this.reloj);
    });
    effect(() => {
      const id = this.clienteId(), desde = this.desde();
      untracked(() => {
        this.meses.set([]);
        if (!id) return;
        localStorage.setItem(`${RECORDAR}-${id}`, desde);
        void this.traer(id, desde);
      });
    });
    void this.empezar();
  }

  private async empezar(): Promise<void> {
    try {
      const [clientes, descarga] = await Promise.all([this.api.clientes(), this.api.descarga()]);
      this.clientes.set(clientes);
      this.cargados.set(true);
      // Si hay una descarga andando, se abre en esa.
      const buscado = descarga.activa ? descarga.cliente_id : localStorage.getItem(RECORDAR);
      const c = clientes.find((x) => x.id === buscado) ?? clientes[0];
      if (c) this.elegir(c);
      if (descarga.activa && descarga.desde) this.desde.set(descarga.desde);
      if (descarga.activa) {
        this.descarga.set(descarga);
        this.mirar();
      }
    } catch (e) {
      this.avisos.error(e);
    }
  }

  protected elegir(c: Cliente): void {
    if (c.id === this.clienteId()) return;
    localStorage.setItem(RECORDAR, c.id);
    this.cambiandoClave.set(false);
    this.desde.set(localStorage.getItem(`${RECORDAR}-${c.id}`) ?? ultimoEjercicio(1));
    this.clienteId.set(c.id);
  }

  /** «2025» si es el año calendario; si no, «jul 2025 a jun 2026». */
  protected rotulo(desde: string): string {
    if (desde.endsWith('-01')) return desde.slice(0, 4);
    const corto = new MesCortoPipe(), hasta = sumarMeses(desde, 11);
    return `${corto.transform(desde)} ${desde.slice(0, 4)} a ${corto.transform(hasta)} ${hasta.slice(0, 4)}`;
  }

  protected cambiarDesde(campo: HTMLInputElement): void {
    if (/^20\d\d-\d\d$/.test(campo.value)) this.desde.set(campo.value);
    else campo.value = this.desde();
  }

  private enCurso(m: Declaracion) {
    return this.esta() ? this.descarga()!.meses[m.periodo] : undefined;
  }

  protected nivel(m: Declaracion): Nivel {
    const e = this.enCurso(m);
    if (e === 'procesando') return 'curso';
    if (e === 'error') return 'error';
    if (m.estado === 'bajada') return m.copia || m.avisos?.length ? 'aviso' : 'ok';
    return m.estado === 'no_presentada' ? 'aviso' : 'nada';
  }

  protected texto(m: Declaracion): string {
    const e = this.enCurso(m);
    if (e === 'procesando') return 'Bajando…';
    if (e === 'pendiente' && m.estado !== 'bajada') return 'En espera';
    if (e === 'error') return m.estado === 'bajada' ? 'Falló: queda la anterior' : 'Falló';
    return { bajada: m.copia ? 'Copia de pantalla' : m.avisos?.length ? 'Para revisar' : 'Bajada', no_presentada: 'No figura presentada', sin_bajar: 'Sin bajar', futuro: 'Todavía no terminó' }[m.estado];
  }

  protected async bajar(que: Eleccion, deNuevo = false): Promise<void> {
    const id = this.clienteId();
    this.eligiendo.set(false);
    this.empezando.set(true);
    try {
      this.descarga.set(await this.api.bajar(id, que.desde, this.visible(), que.meses, deNuevo));
      this.desde.set(que.desde);
      this.mirar();
    } catch (e) {
      this.avisos.error(e);
    } finally {
      this.empezando.set(false);
    }
  }

  protected async frenar(): Promise<void> {
    this.frenando.set(true);
    try {
      await this.api.frenar();
    } catch (e) {
      this.frenando.set(false);
      this.avisos.error(e);
    }
  }

  /** Mientras el bot trabaja, pregunta cada segundo por dónde va. */
  private mirar(): void {
    clearTimeout(this.reloj);
    this.reloj = setTimeout(async () => {
      try {
        const antes = this.hechos(), d = await this.api.descarga();
        if (this.salio) return;
        this.descarga.set(d);
        if (this.esta() && (!d.activa || this.hechos() !== antes)) await this.traer(this.clienteId(), this.desde());
        if (!d.activa) this.frenando.set(false);
      } catch {
        // Si el programa no contestó una vez, se vuelve a preguntar.
      }
      if (!this.salio && this.descarga()?.activa) this.mirar();
    }, 1000);
  }

  private async traer(id: string, desde: string): Promise<void> {
    try {
      const meses = await this.api.declaraciones(id, desde);
      // Pudo cambiar de cliente mientras contestaba.
      if (id === this.clienteId() && desde === this.desde()) this.meses.set(meses);
    } catch (e) {
      this.avisos.error(e);
    }
  }

  protected async guardarClave(c: Cliente, cuenta: { usuario: string; clave: string }): Promise<void> {
    try {
      await this.api.guardarClave(c.id, cuenta.usuario, cuenta.clave);
      this.clientes.set(await this.api.clientes());
      this.cambiandoClave.set(false);
      this.avisos.listo('Credencial de ARCA guardada');
    } catch (e) {
      this.avisos.error(e);
    }
  }

  protected async bajarZip(): Promise<void> {
    try {
      const c = this.elegidos()[0];
      guardarComo(await this.api.zip(c.id, this.desde()), `DDJJ IVA - ${c.nombre} - ${this.desde()} a ${this.hasta()}.zip`);
    } catch (e) {
      this.avisos.error(e);
    }
  }
}
