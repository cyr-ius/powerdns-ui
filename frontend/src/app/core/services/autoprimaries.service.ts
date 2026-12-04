import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { Autoprimary, Page, PageQuery } from '../../shared/models/pdns.model';
import { getPage } from './http-page';

/** Autoprimaries: the primaries allowed to provision secondary zones. */
@Injectable({ providedIn: 'root' })
export class AutoprimariesService {
  private readonly http = inject(HttpClient);

  getAutoprimariesPage(query: PageQuery): Promise<Page<Autoprimary>> {
    return getPage<Autoprimary>(this.http, '/api/autoprimaries', query);
  }

  createAutoprimary(payload: Autoprimary): Promise<unknown> {
    return firstValueFrom(this.http.post('/api/autoprimaries', payload));
  }

  deleteAutoprimary(ip: string, nameserver: string): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/autoprimaries/${ip}/${nameserver}`));
  }
}
