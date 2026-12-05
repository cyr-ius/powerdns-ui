import { describeHttpContract } from '../../../testing/http-contract';
import { CataloguesService } from './catalogues.service';

describe('CataloguesService', () => {
  describeHttpContract(CataloguesService, [
    { name: 'getCatalogues', call: s => s.getCatalogues(), method: 'GET', url: '/api/catalogues' },
    {
      name: 'addCatalogueMember',
      call: s => s.addCatalogueMember('catalog.example.', 'example.org.'),
      method: 'POST',
      url: '/api/catalogues/catalog.example./members/example.org.',
    },
    {
      name: 'removeCatalogueMember',
      call: s => s.removeCatalogueMember('catalog.example.', 'example.org.'),
      method: 'DELETE',
      url: '/api/catalogues/catalog.example./members/example.org.',
    },
    {
      name: 'deleteConsumer',
      call: s => s.deleteConsumer('catalog.example.'),
      method: 'DELETE',
      url: '/api/catalogues/consumers/catalog.example.',
    },
  ]);
});
