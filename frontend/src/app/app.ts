import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <header class="cf-header">
      <div class="cf-header-interior">
        <h1 class="cm-marca m-0 font-extrabold tracking-tight"><img src="favicon.svg" alt="" width="34" height="34" />Automatización CM05</h1>
        <nav class="flex flex-wrap gap-2" aria-label="Secciones">
          <a routerLink="/declaraciones" routerLinkActive="activo" ariaCurrentWhenActive="page" class="cf-tab">DDJJ de IVA</a>
          <a routerLink="/clientes" routerLinkActive="activo" ariaCurrentWhenActive="page" class="cf-tab">Clientes</a>
        </nav>
      </div>
    </header>
    <main class="mf-main">
      <router-outlet />
    </main>
  `,
})
export class App {}
