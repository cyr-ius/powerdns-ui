import { Component, inject, signal } from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { ViewsService } from '../../core/services/views.service';
import { ViewSummary } from '../../shared/models/pdns.model';
import { PaginationComponent } from '../../shared/components/pagination/pagination.component';
import { ServerPage } from '../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';
import { ModalDirective } from '../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../shared/components/table-search/table-search.component';
import { TableSort } from '../../shared/utils/table-sort';

@Component({
  selector: 'app-views',
  imports: [
    ModalDirective,
    FormField,
    TranslatePipe,
    PaginationComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './views.component.html',
  styleUrl: './views.component.css',
})
export class ViewsComponent {
  private readonly viewsApi = inject(ViewsService);

  readonly error = signal<string | null>(null);

  /** A page of views, each with its number of zones (not the zones themselves). */
  readonly viewsPage = new ServerPage<ViewSummary>(
    async query => {
      const page = await this.viewsApi.getViewsPage(query);
      const items = await Promise.all(
        page.items.map(async name => {
          // A page of one zone is enough: its X-Total-Count is the number of zones.
          const zones = await this.viewsApi.getViewZonesPage(name, { offset: 0, limit: 1 });
          return { name, zoneCount: zones.total };
        })
      );
      return { items, total: page.total };
    },
    { onError: () => this.error.set('Impossible de charger les vues.') }
  );
  readonly views = this.viewsPage.items;
  readonly isLoading = this.viewsPage.isLoading;

  /** Name of the selected view; it stays selected on another page of views. */
  readonly selectedName = signal<string | null>(null);
  /** A page of the zones of the selected view. */
  readonly zonesSort = new TableSort('view-zones', ['name'], { column: 'name', direction: 'asc' });
  readonly zonesPage = new ServerPage<string, string>(
    (query, view) => this.viewsApi.getViewZonesPage(view, query),
    {
      source: () => this.selectedName(),
      sort: this.zonesSort,
      onError: () => this.error.set('Impossible de charger les zones de la vue.'),
    }
  );
  readonly selectedZones = this.zonesPage.items;

  readonly showAddViewModal = signal(false);
  readonly showAddZoneModal = signal(false);
  readonly isSubmitting = signal(false);
  readonly modalError = signal<string | null>(null);

  readonly newViewModel = signal({ viewName: '', zoneName: '' });
  readonly newViewForm = form(this.newViewModel, s => {
    required(s.viewName, { message: 'Le nom de la vue est requis' });
    required(s.zoneName, { message: 'Le nom de la zone est requis' });
  });

  readonly addZoneModel = signal({ zoneName: '' });
  readonly addZoneForm = form(this.addZoneModel, s => {
    required(s.zoneName, { message: 'Le nom de la zone est requis' });
  });

  async loadViews(): Promise<void> {
    this.error.set(null);
    await Promise.all([this.viewsPage.reload(), this.zonesPage.reload()]);
  }

  selectView(view: ViewSummary): void {
    this.selectedName.set(view.name);
  }

  openAddViewModal(): void {
    this.newViewModel.set({ viewName: '', zoneName: '' });
    this.modalError.set(null);
    this.showAddViewModal.set(true);
  }

  closeAddViewModal(): void {
    this.showAddViewModal.set(false);
  }

  onCreateView(): void {
    submit(this.newViewForm, async () => {
      this.isSubmitting.set(true);
      this.modalError.set(null);
      try {
        const { viewName, zoneName } = this.newViewModel();
        const name = zoneName.endsWith('.') ? zoneName : `${zoneName}.`;
        await this.viewsApi.addZoneToView(viewName, name);
        this.showAddViewModal.set(false);
        await this.loadViews();
      } catch (err: unknown) {
        const httpErr = err as { error?: { detail?: string } };
        this.modalError.set(httpErr?.error?.detail ?? 'Erreur lors de la création de la vue.');
      } finally {
        this.isSubmitting.set(false);
      }
    });
  }

  openAddZoneModal(): void {
    this.addZoneModel.set({ zoneName: '' });
    this.modalError.set(null);
    this.showAddZoneModal.set(true);
  }

  closeAddZoneModal(): void {
    this.showAddZoneModal.set(false);
  }

  onAddZone(): void {
    submit(this.addZoneForm, async () => {
      this.isSubmitting.set(true);
      this.modalError.set(null);
      try {
        const view = this.selectedName();
        if (!view) return;
        const zoneName = this.addZoneModel().zoneName;
        const name = zoneName.endsWith('.') ? zoneName : `${zoneName}.`;
        await this.viewsApi.addZoneToView(view, name);
        this.showAddZoneModal.set(false);
        await this.loadViews();
      } catch (err: unknown) {
        const httpErr = err as { error?: { detail?: string } };
        this.modalError.set(httpErr?.error?.detail ?? "Erreur lors de l'ajout de la zone.");
      } finally {
        this.isSubmitting.set(false);
      }
    });
  }

  async removeZone(zone: string): Promise<void> {
    const view = this.selectedName();
    if (!view) return;
    if (!confirm(`Retirer la zone "${zone}" de la vue "${view}" ?`)) return;
    try {
      await this.viewsApi.removeZoneFromView(view, zone);
      await this.loadViews();
    } catch {
      this.error.set(`Impossible de retirer la zone "${zone}" de la vue.`);
    }
  }

  async deleteView(view: ViewSummary): Promise<void> {
    if (!confirm(`Supprimer la vue "${view.name}" et toutes ses associations de zones ?`)) return;
    try {
      // Every zone must leave the view, not only those of the page shown.
      const zones = await this.viewsApi.getViewZones(view.name);
      await Promise.all(zones.map(z => this.viewsApi.removeZoneFromView(view.name, z)));
      if (this.selectedName() === view.name) this.selectedName.set(null);
      await this.loadViews();
    } catch {
      this.error.set(`Impossible de supprimer la vue "${view.name}".`);
    }
  }

  // PDNS stores zone entries as "{zone}.{view}" (e.g. "example.org..trusted")
  // Strip ".<viewName>" suffix for display; keep full name for API calls
  displayZoneName(fullName: string, viewName: string): string {
    const suffix = `.${viewName}`;
    return fullName.endsWith(suffix) ? fullName.slice(0, -suffix.length) : fullName;
  }

  trackByName(_: number, name: string): string {
    return name;
  }

  trackByViewName(_: number, view: ViewSummary): string {
    return view.name;
  }
}
