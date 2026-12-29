import { provideHttpClient } from '@angular/common/http';
import { provideBrowserGlobalErrorListeners } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import { App } from './app/app';

bootstrapApplication(App, {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideHttpClient(),
    provideRouter([
      { path: 'declaraciones', title: 'DDJJ de IVA', loadComponent: () => import('./app/declaraciones').then((m) => m.PantallaDeclaraciones) },
      { path: 'clientes', title: 'Clientes', loadComponent: () => import('./app/clientes').then((m) => m.PantallaClientes) },
      { path: '**', redirectTo: 'declaraciones' },
    ]),
  ],
}).catch((e) => console.error(e));
