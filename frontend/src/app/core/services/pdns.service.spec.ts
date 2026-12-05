import { describeHttpContract } from '../../../testing/http-contract';
import { PdnsService } from './pdns.service';

describe('PdnsService', () => {
  describeHttpContract(PdnsService, [
    {
      name: 'getZone',
      call: s => s.getZone('example.org.'),
      method: 'GET',
      url: '/api/zones/example.org.',
    },
    {
      name: 'deleteZone',
      call: s => s.deleteZone('example.org.'),
      method: 'DELETE',
      url: '/api/zones/example.org.',
    },
    {
      name: 'patchRRsets',
      call: s => s.patchRRsets('example.org.', { rrsets: [] }),
      method: 'PATCH',
      url: '/api/zones/example.org./rrsets',
      body: { rrsets: [] },
    },
    {
      name: 'notifySlaves',
      call: s => s.notifySlaves('example.org.'),
      method: 'PUT',
      url: '/api/zones/example.org./notify',
    },
    {
      name: 'setMetadata',
      call: s => s.setMetadata('example.org.', 'ALLOW-AXFR-FROM', ['192.0.2.1']),
      method: 'PUT',
      url: '/api/zones/example.org./metadata/ALLOW-AXFR-FROM',
      body: { kind: 'ALLOW-AXFR-FROM', metadata: ['192.0.2.1'] },
    },
    {
      name: 'addZoneMember',
      call: s => s.addZoneMember('example.org.', 3, 'manager'),
      method: 'POST',
      url: '/api/zones/example.org./members',
      body: { user_id: 3, role: 'manager' },
    },
    {
      name: 'search',
      call: s => s.search('www*'),
      method: 'GET',
      url: '/api/search',
      params: { q: 'www*', max: '100', object_type: 'all' },
    },
    {
      name: 'flushCache',
      call: s => s.flushCache('example.org.'),
      method: 'PUT',
      url: '/api/cache/flush',
      params: { domain: 'example.org.' },
    },
    {
      name: 'setZoneRecordTypes',
      call: s => s.setZoneRecordTypes('example.org.', ['A', 'AAAA']),
      method: 'PUT',
      url: '/api/zones/example.org./record-types',
      body: { types: ['A', 'AAAA'] },
    },
  ]);
});
