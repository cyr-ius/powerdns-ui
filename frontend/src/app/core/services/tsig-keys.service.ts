import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { Page, PageQuery, TsigKey, TsigKeyCreate } from '../../shared/models/pdns.model';
import { getPage } from './http-page';

/** TSIG keys of the PowerDNS server. */
@Injectable({ providedIn: 'root' })
export class TsigKeysService {
  private readonly http = inject(HttpClient);

  getTsigKeys(): Promise<TsigKey[]> {
    return firstValueFrom(this.http.get<TsigKey[]>('/api/tsigkeys'));
  }

  getTsigKeysPage(query: PageQuery): Promise<Page<TsigKey>> {
    return getPage<TsigKey>(this.http, '/api/tsigkeys', query);
  }

  getTsigKey(id: string): Promise<TsigKey> {
    return firstValueFrom(this.http.get<TsigKey>(`/api/tsigkeys/${id}`));
  }

  createTsigKey(payload: TsigKeyCreate): Promise<TsigKey> {
    return firstValueFrom(this.http.post<TsigKey>('/api/tsigkeys', payload));
  }

  deleteTsigKey(id: string): Promise<unknown> {
    return firstValueFrom(this.http.delete(`/api/tsigkeys/${id}`));
  }
}
