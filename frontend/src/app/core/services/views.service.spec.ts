import { describeHttpContract } from '../../../testing/http-contract';
import { ViewsService } from './views.service';

describe('ViewsService', () => {
  describeHttpContract(ViewsService, [
    { name: 'getViews', call: s => s.getViews(), method: 'GET', url: '/api/views' },
    {
      name: 'addZoneToView',
      call: s => s.addZoneToView('internal', 'example.org.'),
      method: 'POST',
      url: '/api/views/internal',
      body: { name: 'example.org.' },
    },
    {
      name: 'removeZoneFromView',
      call: s => s.removeZoneFromView('internal', 'example.org..internal'),
      method: 'DELETE',
      url: '/api/views/internal/example.org..internal',
    },
    {
      name: 'assignNetworkView',
      call: s => s.assignNetworkView('192.0.2.0', 24, 'internal'),
      method: 'PUT',
      url: '/api/networks/192.0.2.0/24',
      body: { view: 'internal' },
    },
    {
      name: 'deleteNetwork',
      call: s => s.deleteNetwork('192.0.2.0', 24),
      method: 'DELETE',
      url: '/api/networks/192.0.2.0/24',
    },
  ]);
});
