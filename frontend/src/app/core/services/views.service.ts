import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { Network, Page, PageQuery } from '../../shared/models/pdns.model';
import { getPage } from './http-page';

/** Views and networks (LMDB backend only). */
@Injectable({ providedIn: 'root' })
export class ViewsService {
  private readonly http = inject(HttpClient);

  getViews(): Promise<string[]> {
    return firstValueFrom(this.http.get<string[]>('/api/views'));
  }

  getViewsPage(query: PageQuery): Promise<Page<string>> {
    return getPage<string>(this.http, '/api/views', query);
  }

  getViewZones(view: string): Promise<string[]> {
    return firstValueFrom(this.http.get<string[]>(`/api/views/${view}`));
  }

  getViewZonesPage(view: string, query: PageQuery): Promise<Page<string>> {
    return getPage<string>(this.http, `/api/views/${view}`, query);
  }

  addZoneToView(view: string, name: string): Promise<unknown> {
    return firstValueFrom(this.http.post(`/api/views/${view}`, { name }));
  }

  removeZoneFromView(view: string, zoneId: string): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/views/${view}/${zoneId}`));
  }

  // ── Networks ──────────────────────────────────────────────────────────────

  getNetworksPage(query: PageQuery): Promise<Page<Network>> {
    return getPage<Network>(this.http, '/api/networks', query);
  }

  assignNetworkView(ip: string, prefixlen: number, view: string): Promise<unknown> {
    return firstValueFrom(this.http.put(`/api/networks/${ip}/${prefixlen}`, { view }));
  }

  deleteNetwork(ip: string, prefixlen: number): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/networks/${ip}/${prefixlen}`));
  }
}
