import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { Page, PageQuery, Zone, ZoneCreate, ZoneDetail } from '../../shared/models/pdns.model';
import { getPage } from './http-page';

/** Catalog zones (producers) and their consumers. */
@Injectable({ providedIn: 'root' })
export class CataloguesService {
  private readonly http = inject(HttpClient);

  getCatalogues(): Promise<Zone[]> {
    return firstValueFrom(this.http.get<Zone[]>('/api/catalogues'));
  }

  getCataloguesPage(query: PageQuery): Promise<Page<Zone>> {
    return getPage<Zone>(this.http, '/api/catalogues', query);
  }

  createCatalogue(payload: ZoneCreate): Promise<ZoneDetail> {
    return firstValueFrom(this.http.post<ZoneDetail>('/api/catalogues', payload));
  }

  deleteCatalogue(zoneId: string): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/catalogues/${zoneId}`));
  }

  getCatalogueMembersPage(zoneId: string, query: PageQuery): Promise<Page<Zone>> {
    return getPage<Zone>(this.http, `/api/catalogues/${zoneId}/members`, query);
  }

  addCatalogueMember(catalogueId: string, memberZoneId: string): Promise<unknown> {
    return firstValueFrom(
      this.http.post(`/api/catalogues/${catalogueId}/members/${memberZoneId}`, null)
    );
  }

  removeCatalogueMember(catalogueId: string, memberZoneId: string): Promise<unknown> {
    return firstValueFrom(
      this.http.delete(`/api/catalogues/${catalogueId}/members/${memberZoneId}`)
    );
  }

  // ── Consumers ─────────────────────────────────────────────────────────────

  getConsumersPage(query: PageQuery): Promise<Page<Zone>> {
    return getPage<Zone>(this.http, '/api/catalogues/consumers', query);
  }

  createConsumer(payload: ZoneCreate): Promise<ZoneDetail> {
    return firstValueFrom(this.http.post<ZoneDetail>('/api/catalogues/consumers', payload));
  }

  deleteConsumer(zoneId: string): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/catalogues/consumers/${zoneId}`));
  }

  getConsumerMembersPage(zoneId: string, query: PageQuery): Promise<Page<Zone>> {
    return getPage<Zone>(this.http, `/api/catalogues/consumers/${zoneId}/members`, query);
  }
}
