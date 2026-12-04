import { HttpClient, HttpParams } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { Page, PageQuery } from '../../shared/models/pdns.model';

/** One page of a paginated list, with the total from X-Total-Count. */
export async function getPage<T>(
  http: HttpClient,
  url: string,
  query: PageQuery
): Promise<Page<T>> {
  let params = new HttpParams().set('offset', query.offset).set('limit', query.limit);
  if (query.q) params = params.set('q', query.q);
  if (query.sort) params = params.set('sort', query.sort);
  if (query.order) params = params.set('order', query.order);
  const response = await firstValueFrom(http.get<T[]>(url, { params, observe: 'response' }));
  const items = response.body ?? [];
  const total = Number(response.headers.get('X-Total-Count') ?? items.length);
  return { items, total };
}
