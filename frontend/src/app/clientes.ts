import { Component, computed, inject, signal } from '@angular/core';
import { Api } from './core/api';
import { CuitPipe, nombreEjercicio, simple } from './core/formato';
import { Cliente, DatosCliente } from './core/modelos';
import { Avisos, CampoCuenta } from './core/ui';

const NUEVO: DatosCliente = { nombre: '', cuit: '', mes_inicio: 1 };

/** Las dos letras del redondel: «EMPRESA INVENTADA» es EI. */
const iniciales = (nombre: string) => nombre.split(/\s+/).filter((p) => p.length > 1).slice(0, 2).map((p) => p[0]).join('').toUpperCase();

/** Siempre el mismo color para el mismo cliente. */
const tono = (nombre: string) => [...nombre].reduce((s, l) => s + l.charCodeAt(0), 0) % 5;

/** Datos de cada cliente y su clave de ARCA. */
@Component({
  selector: 'app-clientes',
  imports: [CampoCuenta, CuitPipe],
  template: `
    <div class="ej-cab-fila">
      <div class="ej-cab-info"><h2 class="mf-titulo-pantalla">Clientes</h2></div>
      <button type="button" class="mf-btn mf-btn-chico" (click)="elegir(null)">Nuevo cliente</button>
    </div>

    <div class="lq-clientes">
      <section class="mf-panel" aria-label="Listado">
        <input class="mf-input w-full" type="search" placeholder="Buscar nombre o CUIT…" aria-label="Buscar cliente" [value]="busca()" (input)="busca.set($any($event.target).value)" />
        <div class="cl-lista mt-2">
          @for (c of visibles(); track c.id) {
            <div class="cl-fila">
              <button type="button" class="cl-item" [class.cl-item-elegido]="c.id === elegidoId()" [attr.aria-pressed]="c.id === elegidoId()" (click)="elegir(c)">
                <span [class]="'cl-avatar cl-tono-' + tono(c.nombre)" aria-hidden="true">{{ iniciales(c.nombre) }}</span>
                <span class="cl-item-texto"><strong>{{ c.nombre }}</strong><span class="mf-ayuda">{{ c.cuit | cuit }}</span></span>
                @if (!c.clave.cargada) { <span class="mf-badge mf-badge-aviso">Falta la clave</span> }
              </button>
              <button type="button" class="mf-icono-btn mf-icono-btn-peligro cl-borrar" title="Borrar" [attr.aria-label]="'Borrar ' + c.nombre" (click)="borrar(c)">✕</button>
            </div>
          } @empty {
            <p class="mf-vacio">{{ !cargados() ? 'Cargando…' : clientes().length ? 'Ningún cliente coincide.' : 'Todavía no hay clientes. Cargá el primero.' }}</p>
          }
        </div>
      </section>

      <div class="lq-columna">
        <form class="mf-panel mf-panel-acento" (submit)="$event.preventDefault(); guardar()">
          <header class="cl-portada">
            <span class="cl-avatar cl-avatar-grande" aria-hidden="true">{{ iniciales(datos().nombre) || '+' }}</span>
            <div class="cl-portada-texto">
              <h2>{{ datos().nombre || 'Cliente nuevo' }}</h2>
              <p>{{ datos().cuit ? (datos().cuit | cuit) : 'Completá los datos y guardá' }}</p>
            </div>
          </header>
          <div class="cl-datos">
            <label class="mf-campo"><span>Nombre</span>
              <input class="mf-input" type="text" maxlength="120" [value]="datos().nombre" (input)="cambiar({ nombre: $any($event.target).value })" /></label>
            <label class="mf-campo"><span>CUIT</span>
              <input class="mf-input" type="text" inputmode="numeric" placeholder="30-12345678-9" [value]="datos().cuit | cuit" (input)="cambiar({ cuit: $any($event.target).value.replace(noDigitos, '') })" /></label>
            <label class="mf-campo"><span>Ejercicio de 12 meses</span>
              <select #mes class="mf-select" (change)="cambiar({ mes_inicio: +mes.value })">
                @for (m of meses; track m) { <option [value]="m" [selected]="m === datos().mes_inicio">De {{ nombreEjercicio(m) }}</option> }
              </select></label>
          </div>
          <div class="lq-pie-form">
            <span class="flex-1"></span>
            @if (elegidoId() && sinGuardar()) { <span class="cl-ojo">Cambios sin guardar</span> }
            <button type="submit" class="mf-btn mf-btn-chico" [disabled]="ocupado() || !datos().nombre.trim() || !datos().cuit || !sinGuardar()">Guardar</button>
          </div>
        </form>

        <!-- Con @for y el id, al cambiar de cliente no queda escrita la clave del anterior. -->
        @for (c of elegidos(); track c.id) {
          <section class="mf-panel" aria-labelledby="t-clave">
            <h2 id="t-clave" class="cl-titulo">Credencial de ARCA</h2>
            <app-cuenta nombre="Clave fiscal" [cargada]="c.clave.cargada" [usuario]="c.clave.usuario" (guardar)="guardarClave(c, $event)" />
            <p class="mf-ayuda mt-2 mb-0">Es la del usuario que entra a Portal IVA. Queda guardada en el Administrador de credenciales de Windows y esta página nunca la muestra.</p>
          </section>
        }
      </div>
    </div>
  `,
})
export class PantallaClientes {
  private readonly api = inject(Api);
  private readonly avisos = inject(Avisos);
  protected readonly noDigitos = /\D/g;
  protected readonly meses = [1, 7, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12];
  protected readonly nombreEjercicio = nombreEjercicio;
  protected readonly iniciales = iniciales;
  protected readonly tono = tono;
  protected readonly clientes = signal<Cliente[]>([]);
  protected readonly cargados = signal(false);
  protected readonly ocupado = signal(false);
  protected readonly busca = signal('');
  protected readonly elegidoId = signal<string | null>(null);
  protected readonly datos = signal<DatosCliente>(NUEVO);
  private readonly original = signal<DatosCliente>(NUEVO);
  protected readonly elegidos = computed(() => this.clientes().filter((c) => c.id === this.elegidoId()));
  protected readonly sinGuardar = computed(() => JSON.stringify(this.datos()) !== JSON.stringify(this.original()));
  protected readonly visibles = computed(() => buscar(this.clientes(), this.busca()));

  constructor() {
    void this.hacer(async () => {
      await this.traer();
      this.abrir(this.clientes()[0] ?? null);
    });
  }

  protected async elegir(c: Cliente | null): Promise<void> {
    if (this.sinGuardar() && !(await this.avisos.confirmar('¿Descartar los cambios?', 'Hay cambios sin guardar en este cliente.', 'Descartar'))) return;
    this.abrir(c);
  }

  private abrir(c: Cliente | null): void {
    const datos = c ? { nombre: c.nombre, cuit: c.cuit, mes_inicio: c.mes_inicio } : NUEVO;
    this.elegidoId.set(c?.id ?? null);
    this.datos.set(datos);
    this.original.set(datos);
  }

  protected cambiar(parte: Partial<DatosCliente>): void {
    this.datos.update((d) => ({ ...d, ...parte }));
  }

  protected guardar(): Promise<void> {
    return this.hacer(async () => {
      const c = await this.api.guardarCliente(this.datos(), this.elegidoId() ?? undefined);
      await this.traer();
      this.abrir(c);
      this.avisos.listo(c.clave.cargada ? 'Cliente guardado' : 'Cliente guardado. Falta la credencial de ARCA');
    });
  }

  protected async borrar(c: Cliente): Promise<void> {
    if (!(await this.avisos.confirmar('¿Borrar el cliente?', `Se borran los datos, la clave y las declaraciones bajadas de ${c.nombre}. No se puede deshacer.`, 'Borrar'))) return;
    await this.hacer(async () => {
      await this.api.borrarCliente(c.id);
      await this.traer();
      // Si se borró otro, el que está abierto queda como estaba, con lo que se le estaba cambiando.
      if (c.id === this.elegidoId()) this.abrir(this.clientes()[0] ?? null);
    });
  }

  protected guardarClave(c: Cliente, cuenta: { usuario: string; clave: string }): Promise<void> {
    return this.hacer(async () => {
      await this.api.guardarClave(c.id, cuenta.usuario, cuenta.clave);
      await this.traer();
      this.avisos.listo('Credencial de ARCA guardada');
    });
  }

  private async traer(): Promise<void> {
    this.clientes.set(await this.api.clientes());
    this.cargados.set(true);
  }

  private async hacer(tarea: () => Promise<void>): Promise<void> {
    this.ocupado.set(true);
    try {
      await tarea();
    } catch (e) {
      this.avisos.error(e);
    } finally {
      this.ocupado.set(false);
    }
  }
}

export function buscar(clientes: Cliente[], texto: string): Cliente[] {
  const t = simple(texto), numeros = /^[\d-]+$/.test(t) ? t.replace(/-/g, '') : '';
  return clientes.filter((c) => !t || simple(c.nombre).includes(t) || (!!numeros && c.cuit.includes(numeros)));
}
