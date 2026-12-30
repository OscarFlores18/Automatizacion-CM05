import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, firstValueFrom } from 'rxjs';
import { Cliente, DatosCliente, Declaracion, Descarga } from './modelos';

@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);

  clientes = () => this.pedir(this.http.get<Cliente[]>('/api/clientes'));
  guardarCliente = (datos: DatosCliente, id?: string) =>
    this.pedir(id ? this.http.put<Cliente>(`/api/clientes/${id}`, datos) : this.http.post<Cliente>('/api/clientes', datos));
  borrarCliente = (id: string) => this.pedir(this.http.delete<void>(`/api/clientes/${id}`));
  guardarClave = (id: string, usuario: string, clave: string) =>
    this.pedir(this.http.put<void>(`/api/clientes/${id}/clave`, { usuario, clave }));

  declaraciones = (id: string, desde: string) =>
    this.pedir(this.http.get<Declaracion[]>(`/api/clientes/${id}/declaraciones`, { params: { desde } }));
  pdf = (id: string, periodo: string) =>
    this.pedir(this.http.get(`/api/clientes/${id}/declaraciones/${periodo}/pdf`, { responseType: 'blob' }));
  zip = (id: string, desde: string) => this.pedir(this.http.get(`/api/clientes/${id}/zip`, { params: { desde }, responseType: 'blob' }));

  /** Con `de_nuevo`, baja esos meses aunque ya estén. */
  bajar = (id: string, desde: string, visible: boolean, solo: string[], de_nuevo = false) =>
    this.pedir(this.http.post<Descarga>(`/api/clientes/${id}/bajar`, { desde, visible, solo, de_nuevo }));
  descarga = () => this.pedir(this.http.get<Descarga>('/api/descarga'));
  frenar = () => this.pedir(this.http.post<Descarga>('/api/descarga/cancelar', {}));

  /** Los errores salen como Error con un texto para mostrar. */
  private async pedir<T>(pedido: Observable<T>): Promise<T> {
    try {
      return await firstValueFrom(pedido, { defaultValue: undefined as T });
    } catch (e) {
      const r = e as HttpErrorResponse;
      const detalle: unknown = r.error?.detail;
      if (typeof detalle === 'string') throw new Error(detalle);
      throw new Error(
        r.status === 0 || r.status >= 500
          ? 'No se pudo hablar con el programa. Fijate que el backend esté prendido.'
          : 'No se pudo completar el pedido.',
      );
    }
  }
}
