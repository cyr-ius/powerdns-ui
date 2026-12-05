import { describeHttpContract } from '../../../testing/http-contract';
import { AcmeKeysService } from './acme-keys.service';

// A zone id may hold "/" escaped by PowerDNS ("=2F") or a view suffix: it is encoded.
const ZONE = '0=2F26.2.0.192.in-addr.arpa.';
const ENCODED = encodeURIComponent(ZONE);

describe('AcmeKeysService', () => {
  describeHttpContract(AcmeKeysService, [
    { name: 'listAllKeys', call: s => s.listAllKeys(), method: 'GET', url: '/api/acme-keys/all' },
    {
      name: 'reassignOwner',
      call: s => s.reassignOwner(7, 3),
      method: 'PATCH',
      url: '/api/acme-keys/7/owner',
      body: { user_id: 3 },
    },
    {
      name: 'createZoneAcmeKey without a key of its own',
      call: s => s.createZoneAcmeKey(ZONE, 'certbot', '', ''),
      method: 'POST',
      url: `/api/zones/${ENCODED}/acme-keys`,
      body: { name: 'certbot', key: undefined, comment: undefined },
    },
    {
      name: 'deleteZoneAcmeKey',
      call: s => s.deleteZoneAcmeKey(ZONE, 7),
      method: 'DELETE',
      url: `/api/zones/${ENCODED}/acme-keys/7`,
    },
  ]);
});
