import { describeHttpContract } from '../../../testing/http-contract';
import { AutoprimariesService } from './autoprimaries.service';

describe('AutoprimariesService', () => {
  describeHttpContract(AutoprimariesService, [
    {
      name: 'getAutoprimariesPage',
      call: s => s.getAutoprimariesPage({ offset: 0, limit: 25 }),
      method: 'GET',
      url: '/api/autoprimaries',
      params: { offset: '0', limit: '25' },
    },
    {
      name: 'createAutoprimary',
      call: s => s.createAutoprimary({ ip: '192.0.2.1', nameserver: 'ns1.example.org.' }),
      method: 'POST',
      url: '/api/autoprimaries',
      body: { ip: '192.0.2.1', nameserver: 'ns1.example.org.' },
    },
    {
      name: 'deleteAutoprimary',
      call: s => s.deleteAutoprimary('192.0.2.1', 'ns1.example.org.'),
      method: 'DELETE',
      url: '/api/autoprimaries/192.0.2.1/ns1.example.org.',
    },
  ]);
});
